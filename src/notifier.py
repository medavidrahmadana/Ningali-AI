from __future__ import annotations

import logging
from pathlib import Path

import requests

from .config import Config

log = logging.getLogger("notifier")
TELEGRAM_API = "https://api.telegram.org/bot{token}/{method}"


class BaseNotifier:
    def send_alert(self, caption: str, image_path: Path | None = None) -> bool:
        raise NotImplementedError

    def send_text(self, text: str) -> bool:
        raise NotImplementedError


class LogNotifier(BaseNotifier):
    """Fallback tanpa kredensial: alert tampil di terminal."""

    def send_alert(self, caption: str, image_path: Path | None = None) -> bool:
        log.info("[ALERT] %s | snapshot=%s", caption, image_path or "-")
        return True

    def send_text(self, text: str) -> bool:
        log.info("[INFO] %s", text)
        return True


class TelegramNotifier(BaseNotifier):
    def __init__(self, config: Config):
        self.token = config.telegram_bot_token
        self.chat_id = config.telegram_chat_id

    def _post(self, method: str, data: dict, files: dict | None = None) -> bool:
        url = TELEGRAM_API.format(token=self.token, method=method)
        try:
            response = requests.post(url, data=data, files=files, timeout=20)
            response.raise_for_status()
            payload = response.json()
            if not payload.get("ok"):
                log.error("Telegram menolak request: %s", payload.get("description"))
                return False
            return True
        except (requests.RequestException, ValueError) as exc:
            log.error("Gagal kirim ke Telegram: %s", exc)
            return False

    def send_alert(self, caption: str, image_path: Path | None = None) -> bool:
        caption = caption[:1000]
        if image_path and image_path.exists():
            with image_path.open("rb") as photo:
                return self._post(
                    "sendPhoto",
                    {"chat_id": self.chat_id, "caption": caption},
                    files={"photo": (image_path.name, photo, "image/jpeg")},
                )
        return self.send_text(caption)

    def send_text(self, text: str) -> bool:
        return self._post("sendMessage", {"chat_id": self.chat_id, "text": text[:4000]})


def build_notifier(config: Config) -> BaseNotifier:
    if config.telegram_ready:
        log.info("Notifikasi: Telegram aktif")
        return TelegramNotifier(config)
    log.warning(
        "TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID kosong -> mode log saja. "
        "Alert tetap muncul di terminal."
    )
    return LogNotifier()
