"""Cek cepat apakah URL RTSP CCTV bisa dibuka dan menghasilkan frame."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import load_dotenv  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Tes koneksi RTSP CCTV")
    parser.add_argument("url", nargs="?", help="RTSP URL; kosongkan untuk baca dari .env")
    parser.add_argument("--env", default=".env", help="File konfigurasi")
    parser.add_argument("--output", default="outputs/rtsp_test.jpg")
    args = parser.parse_args(argv)

    load_dotenv(args.env)
    url = args.url or os.getenv("RTSP_URL", "").strip()
    if not url:
        print("RTSP_URL belum diisi. Isi di .env atau kirim sebagai argumen.")
        return 1

    print("Mencoba membuka stream RTSP...")
    cap = cv2.VideoCapture(url)
    if not cap.isOpened():
        print("Gagal membuka stream. Cek URL, username/password, port, dan firewall.")
        cap.release()
        return 1

    ok, frame = cap.read()
    if not ok or frame is None:
        print("Stream terbuka tapi belum ada frame. Coba tunggu beberapa detik atau cek substream.")
        cap.release()
        return 1

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(output), frame)
    height, width = frame.shape[:2]
    fps = cap.get(cv2.CAP_PROP_FPS)
    print(f"OK. Resolusi {width}x{height}, FPS {fps:.2f}")
    print(f"Frame uji tersimpan: {output}")
    cap.release()
    return 0


if __name__ == "__main__":
    sys.exit(main())
