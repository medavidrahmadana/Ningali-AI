from __future__ import annotations

import logging
import re
import threading
import time
from pathlib import Path

import cv2
import numpy as np

from .capture import FrameSource
from .config import Config
from .detector import BaseDetector, Detection, build_detector, draw_detections
from .motion import MotionTracker
from .notifier import BaseNotifier, build_notifier
from .rules import RuleEngine, RuleResult
from .vlm import BaseVLM, build_context, build_vlm

log = logging.getLogger("pipeline")


class Pipeline:
    def __init__(self, config: Config, dry_run: bool = False):
        self.config = config
        self.source = FrameSource(config)
        self.detector: BaseDetector = build_detector(config, dry_run=dry_run)
        self.rules = RuleEngine(config)
        self.motion = MotionTracker(
            config.motion_min_area, hold_seconds=config.motion_hold_seconds
        )
        self.notifier: BaseNotifier = build_notifier(config)
        self.vlm: BaseVLM | None = build_vlm(config)
        self.last_narration: str = ""
        self._banner_until = 0.0
        self._snapshot_busy = False
        self._vlm_started_at = 0.0
        self._process_done_until = 0.0
        self._vlm_lock = threading.Lock()
        self._vlm_busy = False
        self._vlm_result: str = ""
        self._vlm_meta: dict = {}
        self._vlm_request_id = 0
        self._vlm_ready_id = 0
        self._vlm_delivered_id = 0
        self._last_detections: list[Detection] = []
        self._last_matched: set[int] = set()
        self._last_result = RuleResult(False, "", ())
        self.frame_count = 0

    def run(self, max_frames: int | None = None) -> None:
        log.info("Pipeline mulai. Tekan Ctrl+C atau ESC untuk berhenti.")
        try:
            while max_frames is None or self.frame_count < max_frames:
                frame = self.source.read()
                if frame is None:
                    if max_frames is not None:
                        break
                    time.sleep(0.1)
                    continue

                self.frame_count += 1
                self._drain_vlm()
                now_loop = time.time()
                paused = (
                    self._snapshot_busy
                    or now_loop < self._process_done_until
                )

                scale = self.config.target_width / max(1, frame.shape[1])
                if scale < 1:
                    frame = cv2.resize(
                        frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA
                    )

                if paused:
                    self._draw_hud(
                        frame,
                        self._last_detections,
                        self._last_matched,
                        self._last_result,
                        now_loop,
                        force_banner=True,
                    )
                    if self.config.show_preview and not self._preview(frame):
                        break
                    continue

                if self.frame_count % self.config.process_every != 0:
                    self._draw_hud(
                        frame,
                        self._last_detections,
                        self._last_matched,
                        self._last_result,
                        now_loop,
                    )
                    if self.config.show_preview and not self._preview(frame):
                        break
                    continue

                raw_frame = frame.copy()
                moving = self.motion.update(frame)
                detections = self.detector.detect(frame)
                now = time.time()
                result = self.rules.evaluate(
                    detections, frame.shape, now, moving=moving
                )
                matched = set(result.matched_indices)
                self._last_detections = detections
                self._last_matched = matched
                self._last_result = result

                caption = (
                    self._build_caption(raw_frame, detections, result, now)
                    if result.triggered and self.rules.ready(now)
                    else None
                )
                if caption is not None:
                    self.last_narration = ""
                self._draw_hud(frame, detections, matched, result, now)

                if caption is not None:
                    self.rules.mark_triggered(now)
                    self._banner_until = now + 4.0
                    self._vlm_started_at = now
                    self._process_done_until = 0.0
                    snapshot = self._save_snapshot(frame, now)
                    self.notifier.send_alert(caption, snapshot)
                    if self.vlm is not None:
                        self._snapshot_busy = True
                        context = build_context(
                            self.config, detections, result.reason, now
                        )
                        self._start_vlm(
                            raw_frame, context, snapshot, now,
                            detections, matched, result,
                        )

                if self.config.show_preview and not self._preview(frame):
                    break
        except KeyboardInterrupt:
            log.info("Pipeline dihentikan pengguna")
        finally:
            if self._vlm_busy:
                log.info(
                    "Menunggu narasi VLM maksimal %ss sebelum keluar...",
                    self.config.vlm_shutdown_wait,
                )
                deadline = time.monotonic() + self.config.vlm_shutdown_wait
                while self._vlm_busy and time.monotonic() < deadline:
                    time.sleep(0.1)
                self._drain_vlm()
            self._snapshot_busy = False
            self.source.close()
            log.info("Selesai. Total frame dibaca: %d", self.frame_count)

    def _build_caption(
        self,
        frame: np.ndarray,
        detections: list[Detection],
        result: RuleResult,
        timestamp: float,
    ) -> str:
        lines = [
            f"🚨 {self.config.camera_name}",
            result.reason,
            f"🕐 {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(timestamp))}",
        ]
        if detections:
            summary = ", ".join(f"{d.label} {d.confidence:.0%}" for d in detections)
            lines.append(f"🔍 Terdeteksi: {summary}")
        return "\n".join(lines)

    def _summary(self, timestamp: float, narration: str | None = None) -> str:
        source = narration if narration is not None else self.last_narration
        detail = source.strip().rstrip(".") if source else ""
        if not detail:
            detail = self.config.activity_label or "aktivitas terdeteksi"
        if detail and detail[0].isupper():
            detail = detail[0].lower() + detail[1:]
        clock = time.strftime("%H.%M", time.localtime(timestamp))
        return f"Terpantau pada {self.config.camera_name} pukul {clock}, {detail}."

    def _start_vlm(
        self,
        frame: np.ndarray,
        context: str,
        snapshot_path: Path | None,
        timestamp: float,
        detections: list[Detection],
        matched: set[int],
        result: RuleResult,
    ) -> None:
        if self.vlm is None:
            return
        with self._vlm_lock:
            if self._vlm_busy:
                log.warning("[AI] Request narasi sebelumnya masih berjalan, dilewati")
                return
            self._vlm_request_id += 1
            request_id = self._vlm_request_id
            self._vlm_busy = True

        clean = frame.copy()
        meta = {
            "snapshot_path": snapshot_path,
            "timestamp": timestamp,
            "clean_frame": clean,
            "detections": list(detections),
            "matched": set(matched),
            "result": result,
        }

        def worker() -> None:
            try:
                text = self.vlm.describe(clean, context) if self.vlm else None
            except Exception as exc:  # pelindung thread, jangan sampai mati diam-diam
                log.error("VLM thread gagal: %s", exc)
                text = None
            with self._vlm_lock:
                self._vlm_result = text or ""
                self._vlm_meta = meta
                self._vlm_ready_id = request_id
                self._vlm_busy = False

        threading.Thread(target=worker, daemon=True, name="vlm-worker").start()
        log.info("[AI] Meminta narasi ke Gemini (background)...")

    def _drain_vlm(self) -> None:
        with self._vlm_lock:
            if self._vlm_busy or self._vlm_ready_id == self._vlm_delivered_id:
                return
            text = self._vlm_result
            meta = dict(self._vlm_meta)
            self._vlm_delivered_id = self._vlm_ready_id

        self._snapshot_busy = False
        self._process_done_until = (
            time.time() + self.config.vlm_done_display_seconds
        )
        self.rules.reset_screening()
        self.last_narration = text
        if not text:
            return

        log.info("[AI] %s", text)
        self.notifier.send_text(f"🧠 {text}")

        path = meta.get("snapshot_path")
        clean = meta.get("clean_frame")
        timestamp = meta.get("timestamp")
        if path and clean is not None and timestamp is not None:
            updated = clean.copy()
            self._draw_hud(
                updated,
                meta.get("detections", []),
                meta.get("matched", set()),
                meta.get("result", RuleResult(False, "", ())),
                timestamp,
                force_banner=True,
                show_loading=False,
            )
            if cv2.imwrite(str(path), updated):
                log.info("Snapshot diperbarui dengan teks AI: %s", path)

    def _save_snapshot(self, frame: np.ndarray, timestamp: float) -> Path | None:
        if not self.config.save_snapshot:
            return None
        slug = re.sub(r"[^A-Za-z0-9]+", "_", self.config.camera_name).strip("_") or "cam"
        name = f"{slug}_{time.strftime('%Y%m%d-%H%M%S', time.localtime(timestamp))}.jpg"
        path = self.config.snapshot_dir / name
        if cv2.imwrite(str(path), frame):
            log.info("Snapshot disimpan (dengan HUD): %s", path)
            return path
        log.error("Gagal menyimpan snapshot: %s", path)
        return None

    @staticmethod
    def _draw_summary_strip(frame: np.ndarray, text: str) -> None:
        height, width = frame.shape[:2]
        font = cv2.FONT_HERSHEY_SIMPLEX
        scale = 0.5
        max_width = width - 30

        lines: list[str] = []
        current = ""
        for word in text.split():
            candidate = f"{current} {word}".strip()
            (tw, _), _ = cv2.getTextSize(candidate, font, scale, 1)
            if tw <= max_width or not current:
                current = candidate
            else:
                lines.append(current)
                current = word
        if current:
            lines.append(current)
        if len(lines) > 2:
            lines = lines[:2]
            lines[1] = lines[1].rstrip() + " …"

        line_height = 18
        strip_height = 14 + len(lines) * line_height
        top = height - strip_height
        cv2.rectangle(frame, (0, top), (width, height), (10, 10, 14), -1)
        cv2.rectangle(frame, (0, top), (5, height), (180, 140, 255), -1)
        for index, line in enumerate(lines):
            cv2.putText(
                frame, line, (14, top + 15 + index * line_height),
                font, scale, (235, 235, 235), 1, cv2.LINE_AA,
            )

    def _draw_hud(
        self,
        frame: np.ndarray,
        detections: list[Detection],
        matched: set[int],
        result: RuleResult,
        timestamp: float,
        force_banner: bool = False,
        show_loading: bool = True,
    ) -> None:
        height, width = frame.shape[:2]

        # Header digambar lebih dulu supaya box deteksi tidak tertutup.
        cv2.rectangle(frame, (0, 0), (width, 42), (15, 15, 15), -1)
        cv2.putText(
            frame, self.config.camera_name, (14, 28),
            cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2, cv2.LINE_AA,
        )
        clock = time.strftime("%H:%M:%S", time.localtime(timestamp))
        (tw, _), _ = cv2.getTextSize(clock, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
        cv2.putText(
            frame, clock, (width - tw - 14, 28),
            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2, cv2.LINE_AA,
        )
        rec_x = max(width - tw - 112, width // 2)
        cv2.circle(frame, (rec_x, 24), 6, (0, 0, 255), -1)
        cv2.putText(
            frame, "REC", (rec_x + 12, 29),
            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA,
        )

        roi = np.array(self.config.roi_polygon, dtype=np.float32)
        roi[:, 0] *= width
        roi[:, 1] *= height
        cv2.polylines(
            frame, [roi.astype(np.int32)], True, (0, 200, 255), 2, cv2.LINE_AA
        )
        draw_detections(frame, detections, matched)

        show_banner = (
            force_banner or result.triggered or timestamp < self._banner_until
        )
        if result.waiting and not show_banner:
            bar_width = 240
            filled = int(bar_width * result.progress)
            cv2.rectangle(frame, (14, 56), (14 + bar_width, 84), (20, 20, 20), -1)
            cv2.rectangle(frame, (14, 56), (14 + filled, 84), (0, 200, 255), -1)
            elapsed = int(self.config.dwell_seconds * result.progress)
            cv2.putText(
                frame,
                f"MENUNGGU {elapsed}/{self.config.dwell_seconds} dtk",
                (20, 76),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (255, 255, 255),
                1,
                cv2.LINE_AA,
            )

        if show_banner:
            (banner_width, _), _ = cv2.getTextSize(
                self.config.alert_banner, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2
            )
            cv2.rectangle(
                frame, (14, 54), (14 + banner_width + 20, 92), (0, 165, 255), -1
            )
            cv2.putText(
                frame, self.config.alert_banner, (24, 79),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 2, cv2.LINE_AA,
            )
        if show_loading and self._snapshot_busy:
            elapsed = max(0.0, time.time() - self._vlm_started_at)
            percent = min(95, int(elapsed / self.config.vlm_expected_seconds * 100))
            loading = f"sedang menunggu proses snapshot selesai  {percent}%"
            box_width = min(380, width - 28)
            x1 = max(14, (width - box_width) // 2)
            x2 = x1 + box_width
            y1, y2 = 100, 146
            cv2.rectangle(frame, (x1, y1), (x2, y2), (18, 18, 24), -1)
            cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 200, 255), 1)
            cv2.putText(
                frame, loading, (x1 + 10, y1 + 20),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA,
            )
            cv2.rectangle(
                frame, (x1 + 10, y1 + 31), (x2 - 10, y1 + 40), (40, 40, 45), -1
            )
            filled = int((box_width - 20) * percent / 100)
            cv2.rectangle(
                frame, (x1 + 10, y1 + 31), (x1 + 10 + filled, y1 + 40),
                (0, 200, 255), -1,
            )
        elif show_loading and timestamp < self._process_done_until:
            box_width = min(300, width - 28)
            x1 = max(14, (width - box_width) // 2)
            x2 = x1 + box_width
            cv2.rectangle(frame, (x1, 100), (x2, 140), (18, 30, 24), -1)
            cv2.rectangle(frame, (x1, 100), (x2, 140), (0, 200, 120), 1)
            cv2.putText(
                frame, "proses selesai", (x1 + 12, 124),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (180, 255, 210), 2, cv2.LINE_AA,
            )

        self._draw_narration_panel(frame)

    def _draw_narration_panel(self, frame: np.ndarray) -> None:
        text = self.last_narration.strip()
        if not text:
            return

        height, width = frame.shape[:2]
        max_width = min(width - 28, 560)
        font = cv2.FONT_HERSHEY_SIMPLEX
        scale = 0.5
        line_height = 19

        lines: list[str] = []
        current = ""
        for word in text.split():
            candidate = f"{current} {word}".strip()
            (tw, _), _ = cv2.getTextSize(candidate, font, scale, 1)
            if tw <= max_width - 28 or not current:
                current = candidate
            else:
                lines.append(current)
                current = word
        if current:
            lines.append(current)
        lines = lines[:4]

        panel_height = 48 + len(lines) * line_height
        top = max(96, height - panel_height - 8)
        right = 14 + max_width

        cv2.rectangle(frame, (14, top), (right, top + panel_height), (18, 18, 24), -1)
        cv2.rectangle(frame, (14, top), (right, top + panel_height), (100, 75, 170), 1)
        cv2.rectangle(frame, (14, top), (19, top + panel_height), (180, 140, 255), -1)

        cv2.putText(
            frame, "AI", (30, top + 21), font, 0.6, (190, 150, 255), 2, cv2.LINE_AA
        )
        cv2.putText(
            frame, "MEMBACA KAMERA", (62, top + 21), font, 0.5,
            (150, 130, 200), 1, cv2.LINE_AA,
        )
        for index, line in enumerate(lines):
            cv2.putText(
                frame, line, (30, top + 44 + index * line_height),
                font, scale, (240, 240, 240), 1, cv2.LINE_AA,
            )

    def _preview(self, frame: np.ndarray) -> bool:
        try:
            cv2.imshow("Ningali-AI", frame)
            return cv2.waitKey(1) & 0xFF != 27
        except cv2.error as exc:
            log.warning("Preview tidak tersedia (%s). Dimatikan.", exc)
            self.config = Config(**{**self.config.__dict__, "show_preview": False})
            return True
