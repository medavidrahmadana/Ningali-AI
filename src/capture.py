from __future__ import annotations

import logging
import time
from pathlib import Path

import cv2

from .config import Config

log = logging.getLogger("capture")


class FrameSource:
    """Pembaca frame dari file video, RTSP, atau webcam dengan reconnect sederhana."""

    def __init__(self, config: Config):
        self.config = config
        if config.source_type == "rtsp":
            self.path: str | int = config.rtsp_url
        elif config.source_type == "webcam":
            self.path = config.camera_index
        else:
            self.path = config.video_path
        self.cap: cv2.VideoCapture | None = None
        self._open()

    def _open(self) -> None:
        if self.config.source_type == "file" and not Path(self.path).exists():
            raise FileNotFoundError(
                f"Video tidak ditemukan: {self.path}. "
                "Jalankan: python tools/make_sample_video.py"
            )
        if self.config.source_type == "webcam":
            backend = cv2.CAP_DSHOW if hasattr(cv2, "CAP_DSHOW") else 0
            cap = cv2.VideoCapture(int(self.path), backend)
        else:
            cap = cv2.VideoCapture(self.path)
        if not cap.isOpened():
            raise RuntimeError(f"Gagal membuka sumber video: {self.path}")
        self.cap = cap
        log.info("Sumber video terbuka: %s", self.path)

    def read(self):
        if self.cap is None:
            return None
        ok, frame = self.cap.read()
        if ok:
            return frame

        if self.config.source_type == "file" and self.config.loop_video:
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, frame = self.cap.read()
            if ok:
                log.debug("Video file di-loop dari awal")
                return frame
            return None

        # RTSP/webcam putus atau file tanpa loop: coba reconnect.
        log.warning("Stream terputus, mencoba reconnect dalam %ss", self.config.reconnect_seconds)
        self.close()
        time.sleep(self.config.reconnect_seconds)
        try:
            self._open()
            ok, frame = self.cap.read() if self.cap else (False, None)
            if ok:
                return frame
        except (RuntimeError, FileNotFoundError) as exc:
            log.error("Reconnect gagal: %s", exc)
        return None

    def close(self) -> None:
        if self.cap is not None:
            self.cap.release()
            self.cap = None
