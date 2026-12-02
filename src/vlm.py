from __future__ import annotations

import base64
import logging
import time
from typing import Iterable

import cv2
import numpy as np
import requests

from .config import Config
from .detector import Detection

log = logging.getLogger("vlm")


class BaseVLM:
    def describe(self, frame: np.ndarray, context: str) -> str | None:
        raise NotImplementedError


def encode_frame(frame: np.ndarray) -> str:
    ok, buffer = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
    if not ok:
        raise RuntimeError("Gagal encoding frame ke JPEG")
    return base64.b64encode(buffer.tobytes()).decode("ascii")


def build_context(
    config: Config, detections: Iterable[Detection], reason: str, timestamp: float
) -> str:
    labels = [f"{d.label} ({d.confidence:.2f})" for d in detections]
    local = time.localtime(timestamp)
    objek = ", ".join(labels) if labels else "tidak ada objek terdeteksi"
    fokus = f" Fokus khusus: {config.vlm_prompt_hint}" if config.vlm_prompt_hint else ""
    return (
        "Kamu adalah asisten analisis CCTV. Amati SATU frame berikut. "
        "Jangan mengarang objek/aktivitas yang tidak terlihat."
        f"{fokus} "
        f"Kamera: {config.camera_name}. "
        f"Waktu lokal: {time.strftime('%Y-%m-%d %H:%M', local)}. "
        f"Aturan yang picu alert: {reason} "
        f"Hasil deteksi otomatis: {objek}. "
        "Tulis SATU kalimat ringkas maksimal 20 kata, tanpa nama kamera dan tanpa jam, "
        "misalnya: 'Seorang pria di depan kamera sambil berpose metal.' Bahasa Indonesia."
    )


class GeminiVLM(BaseVLM):
    FALLBACK_MODELS = (
        "gemini-3.8-flash",
        "gemini-flash-latest",
    )

    def __init__(self, config: Config):
        if not config.gemini_api_key:
            raise ValueError("GEMINI_API_KEY kosong saat VLM_PROVIDER=gemini")
        self.api_key = config.gemini_api_key
        candidates = [config.vlm_model, *self.FALLBACK_MODELS]
        self.models = tuple(dict.fromkeys(candidates))
        self.max_tokens = config.vlm_max_tokens
        self.thinking_budget = config.vlm_thinking_budget

    def describe(self, frame: np.ndarray, context: str) -> str | None:
        generation: dict = {
            "temperature": 0.2,
            "maxOutputTokens": self.max_tokens,
        }
        if self.thinking_budget >= 0:
            generation["thinkingConfig"] = {
                "thinkingBudget": self.thinking_budget
            }
        payload = {
            "contents": [{
                "parts": [
                    {"text": context},
                    {
                        "inline_data": {
                            "mime_type": "image/jpeg",
                            "data": encode_frame(frame),
                        }
                    },
                ]
            }],
            "generationConfig": generation,
        }
        for model in self.models:
            url = (
                "https://generativelanguage.googleapis.com/v1beta/models/"
                f"{model}:generateContent?key={self.api_key}"
            )
            try:
                response = requests.post(url, json=payload, timeout=45)
                if response.status_code == 404:
                    log.warning("Model Gemini '%s' tidak tersedia, coba fallback", model)
                    continue
                response.raise_for_status()
                data = response.json()
                texts = [
                    part.get("text", "")
                    for candidate in data.get("candidates", [])
                    for part in candidate.get("content", {}).get("parts", [])
                    if part.get("text")
                ]
                text = " ".join(texts).strip()
                if text:
                    log.info("Gemini aktif memakai model %s", model)
                    log.debug("Narasi VLM (%d char): %s", len(text), text[:120])
                else:
                    candidates_data = data.get("candidates", [])
                    finish = (
                        candidates_data[0].get("finishReason")
                        if candidates_data
                        else data.get("promptFeedback", {}).get("blockReason")
                    )
                    log.warning(
                        "Gemini model %s mengembalikan teks kosong (finishReason=%s)",
                        model,
                        finish,
                    )
                return text or None
            except requests.HTTPError as exc:
                status = exc.response.status_code if exc.response is not None else "?"
                if status == 429:
                    log.error(
                        "Gemini QUOTA/RATE LIMIT (429). Narasi dilewati, "
                        "alert dasar tetap jalan. Cek AI Studio > Rate Limit."
                    )
                elif status == 403:
                    log.error(
                        "Gemini 403: API key/API/region bermasalah. Narasi dilewati."
                    )
                else:
                    log.error("Gemini model %s gagal: HTTP %s", model, status)
                return None
            except (requests.RequestException, ValueError) as exc:
                log.error("Gemini model %s gagal: %s", model, type(exc).__name__)
                return None
        log.error("Semua model Gemini tidak tersedia")
        return None


class OllamaVLM(BaseVLM):
    def __init__(self, config: Config):
        self.host = config.ollama_host
        self.model = config.vlm_model

    def describe(self, frame: np.ndarray, context: str) -> str | None:
        payload = {
            "model": self.model,
            "prompt": context,
            "images": [encode_frame(frame)],
            "stream": False,
        }
        try:
            response = requests.post(
                f"{self.host}/api/generate", json=payload, timeout=120
            )
            response.raise_for_status()
            text = response.json().get("response", "").strip()
            return text or None
        except (requests.RequestException, ValueError) as exc:
            log.error(
                "Ollama gagal. Pastikan model '%s' sudah di-pull (ollama pull %s): %s",
                self.model, self.model, exc,
            )
            return None


def build_vlm(config: Config) -> BaseVLM | None:
    if not config.vlm_enabled:
        log.info("VLM dimatikan (tahap 1: aturan + YOLO saja)")
        return None
    try:
        if config.vlm_provider == "gemini":
            vlm: BaseVLM = GeminiVLM(config)
        elif config.vlm_provider == "ollama":
            vlm = OllamaVLM(config)
        else:
            raise ValueError("VLM_PROVIDER harus 'gemini' atau 'ollama'")
        log.info("VLM aktif: %s (%s)", config.vlm_provider, config.vlm_model)
        return vlm
    except ValueError as exc:
        log.error("VLM tidak diaktifkan: %s", exc)
        return None
