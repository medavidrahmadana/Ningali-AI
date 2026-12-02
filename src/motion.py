from __future__ import annotations

import time

import cv2
import numpy as np


class MotionTracker:
    """Mendeteksi gerakan dengan hold supaya tidak kedip karena noise."""

    def __init__(
        self, min_area: int = 150, diff_threshold: int = 25, hold_seconds: float = 2.0
    ):
        self.min_area = max(50, min_area)
        self.diff_threshold = diff_threshold
        self.hold_seconds = max(0.0, hold_seconds)
        self.previous: np.ndarray | None = None
        self._last_moving = 0.0

    def update(self, frame: np.ndarray) -> bool:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        if self.previous is None:
            self.previous = gray
            return False

        diff = cv2.absdiff(self.previous, gray)
        self.previous = gray
        mask = cv2.threshold(
            diff, self.diff_threshold, 255, cv2.THRESH_BINARY
        )[1]
        mask = cv2.dilate(mask, np.ones((5, 5), np.uint8), iterations=2)
        contours, _ = cv2.findContours(
            mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )

        height, width = frame.shape[:2]
        detected = any(
            self.min_area <= cv2.contourArea(contour) <= width * height * 0.4
            for contour in contours
        )
        now = time.monotonic()
        if detected:
            self._last_moving = now
            return True
        return (now - self._last_moving) <= self.hold_seconds
