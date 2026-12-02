"""Cek apakah server Ollama aktif dan model yang dipakai sudah terpasang."""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import load_dotenv  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Diagnostik Ollama")
    parser.add_argument("--env", default=".env.webcam")
    args = parser.parse_args(argv)

    env_path = Path(args.env)
    if not env_path.is_absolute():
        env_path = ROOT / env_path
    load_dotenv(env_path)

    host = os.getenv("OLLAMA_HOST", "http://localhost:11434").strip().rstrip("/")
    model = os.getenv("VLM_MODEL", "llava:7b").strip()
    print(f"File config : {env_path.name}")
    print(f"Host        : {host}")
    print(f"Model       : {model}")

    try:
        tags = requests.get(f"{host}/api/tags", timeout=10)
    except requests.RequestException as exc:
        print("KESIMPULAN: server Ollama tidak jalan:", type(exc).__name__)
        print("Jalankan aplikasi Ollama dulu, lalu coba lagi.")
        return 1

    print(f"GET /api/tags : HTTP {tags.status_code}")
    if tags.status_code == 200:
        names = [item.get("name", "") for item in tags.json().get("models", [])]
        print(f"Model terpasang: {len(names)} | model ini ada: {model in names}")
        if names:
            print("Daftar:", ", ".join(names[:8]))

    started = time.time()
    payload = {"model": model, "prompt": "Balas dengan satu kata: OK", "stream": False}
    try:
        response = requests.post(
            f"{host}/api/generate", json=payload, timeout=180
        )
    except requests.RequestException as exc:
        print("POST /api/generate gagal:", type(exc).__name__)
        return 1

    elapsed = time.time() - started
    print(f"POST /api/generate : HTTP {response.status_code} ({elapsed:.1f}s)")
    if response.status_code == 200:
        text = response.json().get("response", "").strip()
        print(f"Balasan model: {text[:80] or '(kosong)'}")
        print("KESIMPULAN: Ollama AKTIF.")
        return 0

    print("Error:", response.text[:200])
    print("KESIMPULAN: Ollama belum siap. Cek model/host.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
