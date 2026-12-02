from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

from .config import Config
from .pipeline import Pipeline


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Ningali-AI - detektor CCTV gratis (YOLO + aturan + Telegram)"
    )
    parser.add_argument("--env", default=".env", help="File konfigurasi .env")
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Pakai deteksi gerak sederhana (tanpa unduh weight YOLO)",
    )
    parser.add_argument("--video", help="Override VIDEO_PATH dan paksa SOURCE_TYPE=file")
    parser.add_argument("--rtsp", help="Override RTSP_URL dan paksa SOURCE_TYPE=rtsp")
    parser.add_argument(
        "--webcam", nargs="?", const=0, type=int, metavar="INDEX",
        help="Pakai webcam (default index 0, misal --webcam 1)",
    )
    parser.add_argument("--max-frames", type=int, help="Batasi frame (berguna untuk tes)")
    parser.add_argument("--preview", action="store_true", help="Tampilkan jendela preview")
    parser.add_argument("--no-preview", action="store_true", help="Matikan preview")
    parser.add_argument("--ignore-schedule", action="store_true", help="Abaikan jam (tes)")
    parser.add_argument("--conf", type=float, help="Override CONF_THRESHOLD")
    parser.add_argument("--vlm", choices=["on", "off"], help="Aktif/matikan VLM")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    root = Path(__file__).resolve().parents[1]
    os.chdir(root)

    env_path = Path(args.env)
    if not env_path.is_absolute():
        env_path = root / env_path

    if args.video:
        os.environ["SOURCE_TYPE"] = "file"
        os.environ["VIDEO_PATH"] = args.video
    if args.rtsp:
        os.environ["SOURCE_TYPE"] = "rtsp"
        os.environ["RTSP_URL"] = args.rtsp
    if args.webcam is not None:
        os.environ["SOURCE_TYPE"] = "webcam"
        os.environ["CAMERA_INDEX"] = str(args.webcam)
    if args.ignore_schedule:
        os.environ["IGNORE_SCHEDULE"] = "true"
    if args.preview:
        os.environ["SHOW_PREVIEW"] = "true"
    if args.no_preview:
        os.environ["SHOW_PREVIEW"] = "false"
    if args.vlm:
        os.environ["VLM_ENABLED"] = "true" if args.vlm == "on" else "false"
    if args.conf is not None:
        os.environ["CONF_THRESHOLD"] = str(args.conf)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    try:
        config = Config.load(env_path)
        logging.getLogger().setLevel(getattr(logging, config.log_level, logging.INFO))
        Pipeline(config, dry_run=args.dry_run).run(max_frames=args.max_frames)
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        logging.error("Gagal menjalankan pipeline: %s", exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
