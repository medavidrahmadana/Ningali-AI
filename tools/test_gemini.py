"""Cek status API key + model Gemini. API key tidak pernah dicetak."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import load_dotenv  # noqa: E402

BASE = "https://generativelanguage.googleapis.com/v1beta"


def error_info(response: requests.Response) -> tuple[str, str]:
    try:
        payload = response.json()
    except ValueError:
        return "", response.text[:180]
    err = payload.get("error", {}) if isinstance(payload, dict) else {}
    return str(err.get("status", "")), str(err.get("message", ""))[:180]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Diagnostik Gemini API")
    parser.add_argument("--env", default=".env.webcam")
    parser.add_argument("--model", help="Override model, misal gemini-2.5-flash")
    parser.add_argument("--timeout", type=int, default=60)
    args = parser.parse_args(argv)

    env_path = Path(args.env)
    if not env_path.is_absolute():
        env_path = ROOT / env_path
    load_dotenv(env_path)

    key = __import__("os").getenv("GEMINI_API_KEY", "").strip()
    model = (
        args.model
        or __import__("os").getenv("VLM_MODEL", "gemini-3.6-flash").strip()
    )
    print(f"File config : {env_path.name}")
    print(f"Model       : {model}")
    print("API key     : " + ("terisi (disamarkan)" if key else "KOSONG"))
    if not key:
        print("KESIMPULAN: GEMINI_API_KEY belum diisi.")
        return 1

    try:
        listed = requests.get(f"{BASE}/models", params={"key": key}, timeout=20)
    except requests.RequestException as exc:
        print("Models endpoint: gagal network:", type(exc).__name__)
        listed = None

    if listed is not None:
        print(f"Models endpoint: HTTP {listed.status_code}")
        if listed.status_code == 200:
            names = [
                item.get("name", "").replace("models/", "")
                for item in listed.json().get("models", [])
            ]
            print(f"Model tersedia: {len(names)} | model ini ada: {model in names}")
        else:
            status, message = error_info(listed)
            print(f"  error: {status} {message}")

    payload = {
        "contents": [{"parts": [{"text": "Balas dengan satu kata: OK"}]}],
        "generationConfig": {
            "temperature": 0,
            "maxOutputTokens": 32,
            "thinkingConfig": {"thinkingBudget": 0},
        },
    }
    started = time.time()
    try:
        response = requests.post(
            f"{BASE}/models/{model}:generateContent",
            params={"key": key},
            json=payload,
            timeout=args.timeout,
        )
    except requests.RequestException as exc:
        print("Generate endpoint: gagal network:", type(exc).__name__)
        return 1

    elapsed = time.time() - started
    print(f"Generate endpoint: HTTP {response.status_code} ({elapsed:.1f}s)")
    if response.status_code == 200:
        data = response.json()
        text = " ".join(
            part.get("text", "")
            for candidate in data.get("candidates", [])
            for part in candidate.get("content", {}).get("parts", [])
            if part.get("text")
        ).strip()
        print(f"Balasan model: {text[:80] or '(kosong)'}")
        print("KESIMPULAN: Gemini AKTIF, bukan limit.")
        return 0

    status, message = error_info(response)
    print(f"Error status : {status}")
    print(f"Error pesan  : {message}")
    if response.status_code == 429:
        print("KESIMPULAN: RATE LIMIT / QUOTA. Cek AI Studio > Rate Limit / Quota.")
    elif response.status_code == 403:
        print("KESIMPULAN: API key tidak valid / API belum aktif / region terblokir.")
    elif response.status_code == 404:
        print("KESIMPULAN: Model tidak tersedia. Coba gemini-2.5-flash.")
    else:
        print("KESIMPULAN: Gemini gagal dengan kode di atas.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
