from __future__ import annotations

import logging
from dataclasses import dataclass

import cv2
import numpy as np

from .config import Config

log = logging.getLogger("detector")


@dataclass(frozen=True)
class Detection:
    label: str
    confidence: float
    x1: int
    y1: int
    x2: int
    y2: int

    @property
    def center(self) -> tuple[int, int]:
        return ((self.x1 + self.x2) // 2, (self.y1 + self.y2) // 2)


class BaseDetector:
    def detect(self, frame: np.ndarray) -> list[Detection]:
        raise NotImplementedError


class YoloDetector(BaseDetector):
    """Deteksi memakai Ultralytics YOLO. Gratis untuk penggunaan pribadi."""

    def __init__(self, config: Config):
        from ultralytics import YOLO  # import di sini supaya --dry-run tetap jalan

        self.config = config
        self.model = YOLO(config.yolo_model)
        names = self.model.names
        self.class_ids = [
            idx for idx, name in names.items() if name in config.detect_classes
        ]
        if not self.class_ids:
            raise ValueError(
                f"Tidak ada kelas {config.detect_classes} di model. "
                f"Kelas tersedia: {sorted(names.values())}"
            )
        log.info(
            "YOLO siap: %s | kelas: %s",
            config.yolo_model,
            [names[i] for i in self.class_ids],
        )

    def detect(self, frame: np.ndarray) -> list[Detection]:
        results = self.model(
            frame,
            conf=self.config.conf_threshold,
            classes=self.class_ids,
            verbose=False,
        )
        result = results[0]
        detections: list[Detection] = []
        for box in result.boxes:
            x1, y1, x2, y2 = (int(v) for v in box.xyxy[0].tolist())
            cls_idx = int(box.cls[0])
            detections.append(
                Detection(
                    label=self.model.names[cls_idx],
                    confidence=float(box.conf[0]),
                    x1=x1,
                    y1=y1,
                    x2=x2,
                    y2=y2,
                )
            )
        return detections


class MotionTestDetector(BaseDetector):
    """
    Detector berbasis selisih frame HANYA untuk validasi scaffold tanpa YOLO.
    Dipakai lewat flag --dry-run. Menghasilkan SATU kotak gerakan terbesar,
    bukan kotak orang. Jangan dipakai untuk produksi.
    """

    def __init__(self, min_area: int = 150):
        self.min_area = min_area
        self.previous: np.ndarray | None = None

    def detect(self, frame: np.ndarray) -> list[Detection]:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        if self.previous is None:
            self.previous = gray
            return []
        diff = cv2.absdiff(self.previous, gray)
        self.previous = gray
        mask = cv2.threshold(diff, 25, 255, cv2.THRESH_BINARY)[1]
        mask = cv2.dilate(mask, np.ones((5, 5), np.uint8), iterations=2)
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        height, width = frame.shape[:2]
        best: tuple[float, int, int, int, int] | None = None
        for contour in contours:
            area = cv2.contourArea(contour)
            if area < self.min_area or area > width * height * 0.4:
                continue
            if best is None or area > best[0]:
                x, y, w, h = cv2.boundingRect(contour)
                best = (area, x, y, w, h)

        if best is None:
            return []
        _, x, y, w, h = best
        return [Detection("gerakan (test)", 0.99, x, y, x + w, y + h)]


def build_detector(config: Config, dry_run: bool = False) -> BaseDetector:
    if dry_run:
        log.warning("Mode dry-run: memakai MotionTestDetector, bukan YOLO")
        return MotionTestDetector(config.motion_min_area)
    return YoloDetector(config)


def draw_detections(
    frame: np.ndarray,
    detections: list[Detection],
    matched: set[int] | None = None,
) -> np.ndarray:
    matched = matched or set()
    for index, det in enumerate(detections):
        color = (0, 220, 0) if index in matched else (255, 170, 0)
        cv2.rectangle(frame, (det.x1, det.y1), (det.x2, det.y2), color, 2)
        text = f"{det.label} {det.confidence:.2f}"
        (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        cv2.rectangle(frame, (det.x1, det.y1 - th - 8), (det.x1 + tw + 6, det.y1), color, -1)
        cv2.putText(
            frame, text, (det.x1 + 3, det.y1 - 4),
            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 1, cv2.LINE_AA,
        )
    return frame
