from __future__ import annotations

import logging
import time
from dataclasses import dataclass

import cv2
import numpy as np

from .config import Config
from .detector import Detection

log = logging.getLogger("rules")


@dataclass(frozen=True)
class RuleResult:
    triggered: bool
    reason: str
    matched_indices: tuple[int, ...]
    progress: float = 0.0
    waiting: bool = False


class RuleEngine:
    """Aturan: jam tertentu + objek masuk ke zone -> alert."""

    def __init__(self, config: Config):
        self.config = config
        self.last_triggered: float | None = None
        self._candidate_since: float | None = None

    def in_schedule(self, timestamp: float | None = None) -> bool:
        if self.config.ignore_schedule:
            return True
        hour = time.localtime(timestamp).tm_hour if timestamp else time.localtime().tm_hour
        start, end = self.config.start_hour, self.config.end_hour
        if start <= end:
            return start <= hour < end
        return hour >= start or hour < end

    def _inside_roi(self, det: Detection, width: int, height: int) -> bool:
        points = np.array(self.config.roi_polygon, dtype=np.float32)
        points[:, 0] *= width
        points[:, 1] *= height
        cx, cy = det.center
        return cv2.pointPolygonTest(points.astype(np.int32), (cx, cy), False) >= 0

    def evaluate(
        self,
        detections: list[Detection],
        frame_shape: tuple[int, ...],
        timestamp: float | None = None,
        moving: bool = True,
    ) -> RuleResult:
        height, width = frame_shape[:2]
        matches = tuple(
            index
            for index, det in enumerate(detections)
            if self._inside_roi(det, width, height)
        )
        if not matches or not self.in_schedule(timestamp):
            self._candidate_since = None
            return RuleResult(False, "", ())

        if self.config.require_motion and not moving:
            self._candidate_since = None
            return RuleResult(False, "", matches, 0.0, False)

        now = timestamp if timestamp is not None else time.time()
        if self._candidate_since is None:
            self._candidate_since = now
            return RuleResult(False, "", matches, 0.0, True)

        elapsed = now - self._candidate_since
        dwell = self.config.dwell_seconds
        if dwell <= 0 or elapsed >= dwell:
            labels = sorted({detections[i].label for i in matches})
            label_text = self.config.activity_label or ", ".join(labels)
            local = time.localtime(now)
            reason = (
                f"Aktivitas {label_text} terdeteksi di zona "
                f"{self.config.camera_name} selama {dwell:.0f} detik "
                f"pada jam {local.tm_hour:02d}:{local.tm_min:02d}."
            )
            return RuleResult(True, reason, matches, 1.0, False)

        return RuleResult(False, "", matches, min(1.0, elapsed / dwell), True)

    def ready(self, timestamp: float | None = None) -> bool:
        """Cooldown: cegah Telegram spam untuk kejadian yang sama."""
        now = timestamp if timestamp is not None else time.time()
        if self.last_triggered is None:
            return True
        return now - self.last_triggered >= self.config.cooldown_seconds

    def mark_triggered(self, timestamp: float | None = None) -> None:
        self.last_triggered = timestamp if timestamp is not None else time.time()
        self._candidate_since = None
        log.debug(
            "Alert terkirim. Cooldown %ss, timer dwell di-reset.",
            self.config.cooldown_seconds,
        )

    def reset_screening(self) -> None:
        """Mulai lagi hitungan dwell dari 0 setelah proses AI selesai."""
        self._candidate_since = None
