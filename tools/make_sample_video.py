"""Buat video sample sintetis supaya pipeline bisa diuji tanpa CCTV fisik."""

from pathlib import Path

import cv2
import numpy as np

WIDTH, HEIGHT, FPS, SECONDS = 640, 480, 10, 12


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    data_dir = root / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    target_mp4 = data_dir / "sample_yard.mp4"
    writer = cv2.VideoWriter(
        str(target_mp4),
        cv2.VideoWriter_fourcc(*"mp4v"),
        FPS,
        (WIDTH, HEIGHT),
    )
    output = target_mp4
    if not writer.isOpened():
        output = data_dir / "sample_yard.avi"
        writer = cv2.VideoWriter(
            str(output),
            cv2.VideoWriter_fourcc(*"XVID"),
            FPS,
            (WIDTH, HEIGHT),
        )
    if not writer.isOpened():
        raise RuntimeError("Tidak bisa membuat VideoWriter. Cek codec OpenCV.")

    total = FPS * SECONDS
    for frame_index in range(total):
        frame = np.full((HEIGHT, WIDTH, 3), 28, dtype=np.uint8)
        # lantai dan garasi
        cv2.rectangle(frame, (0, 250), (WIDTH, HEIGHT), (45, 45, 45), -1)
        for x in range(0, WIDTH, 40):
            cv2.line(frame, (x, 250), (x, HEIGHT), (35, 35, 35), 1)
        # truk statis
        cv2.rectangle(frame, (390, 200), (545, 315), (120, 120, 120), -1)
        cv2.rectangle(frame, (455, 220), (545, 270), (80, 80, 80), -1)
        cv2.putText(
            frame, "MATERIAL YARD", (20, 190),
            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (200, 200, 200), 2, cv2.LINE_AA,
        )
        # orang bergerak melintasi ROI
        if 15 <= frame_index <= total - 15:
            progress = (frame_index - 15) / (total - 30)
            px = int(110 + progress * 420)
            py = 340 + (5 if frame_index % 4 < 2 else -5)
            cv2.rectangle(frame, (px, py), (px + 26, py + 70), (230, 230, 230), -1)
            cv2.circle(frame, (px + 13, py - 10), 12, (230, 230, 230), -1)
        cv2.putText(
            frame, f"t={frame_index / FPS:04.1f}s", (20, 35),
            cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2, cv2.LINE_AA,
        )
        writer.write(frame)

    writer.release()
    print(f"Video sample dibuat: {output}")


if __name__ == "__main__":
    main()
