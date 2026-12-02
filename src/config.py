from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import List, Tuple


def load_dotenv(path: str | Path = ".env") -> None:
    """Pembaca .env sederhana tanpa dependency python-dotenv."""
    file = Path(path)
    if not file.exists():
        return
    for raw in file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        os.environ.setdefault(key, value)


def _get_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "y", "on")


def _get_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)).strip())
    except ValueError:
        return default


def _get_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)).strip())
    except ValueError:
        return default


def _get_csv(name: str, default: str = "") -> List[str]:
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


def _get_polygon(name: str, default: str) -> Tuple[Tuple[float, float], ...]:
    values = _get_csv(name, default)
    if len(values) < 6 or len(values) % 2 != 0:
        raise ValueError(f"{name} harus berisi pasangan x,y (minimal 3 titik)")
    nums = [float(v) for v in values]
    if any(v < 0 or v > 1 for v in nums):
        raise ValueError(f"{name} harus berupa koordinat normalisasi 0..1")
    return tuple((nums[i], nums[i + 1]) for i in range(0, len(nums), 2))


@dataclass(frozen=True)
class Config:
    source_type: str
    video_path: str
    rtsp_url: str
    camera_index: int
    camera_name: str
    alert_banner: str
    activity_label: str
    loop_video: bool
    reconnect_seconds: int

    yolo_model: str
    conf_threshold: float
    detect_classes: Tuple[str, ...]
    process_every: int
    target_width: int
    motion_min_area: int
    motion_hold_seconds: float
    roi_polygon: Tuple[Tuple[float, float], ...]

    start_hour: int
    end_hour: int
    cooldown_seconds: int
    ignore_schedule: bool
    dwell_seconds: int
    require_motion: bool

    telegram_bot_token: str
    telegram_chat_id: str
    save_snapshot: bool
    snapshot_dir: Path

    vlm_enabled: bool
    vlm_provider: str
    vlm_model: str
    gemini_api_key: str
    ollama_host: str
    vlm_prompt_hint: str
    vlm_max_tokens: int
    vlm_thinking_budget: int
    vlm_shutdown_wait: int
    vlm_expected_seconds: int
    vlm_done_display_seconds: int

    show_preview: bool
    log_level: str

    @classmethod
    def load(cls, env_path: str | Path = ".env") -> "Config":
        load_dotenv(env_path)
        source_type = os.getenv("SOURCE_TYPE", "file").strip().lower()
        rtsp_url = os.getenv("RTSP_URL", "").strip()
        video_path = os.getenv("VIDEO_PATH", "data/sample_yard.mp4").strip()
        if source_type not in ("file", "rtsp", "webcam"):
            raise ValueError("SOURCE_TYPE harus 'file', 'rtsp', atau 'webcam'")
        if source_type == "rtsp" and not rtsp_url:
            raise ValueError("RTSP_URL wajib diisi saat SOURCE_TYPE=rtsp")

        snapshot_dir = Path(os.getenv("SNAPSHOT_DIR", "outputs").strip())
        snapshot_dir.mkdir(parents=True, exist_ok=True)

        return cls(
            source_type=source_type,
            video_path=video_path,
            rtsp_url=rtsp_url,
            camera_index=max(0, _get_int("CAMERA_INDEX", 0)),
            camera_name=os.getenv("CAMERA_NAME", "CAM 01").strip(),
            alert_banner=os.getenv("ALERT_BANNER", "LOADING AFTER HOURS").strip(),
            activity_label=os.getenv("ACTIVITY_LABEL", "").strip(),
            loop_video=_get_bool("LOOP_VIDEO", True),
            reconnect_seconds=max(1, _get_int("RECONNECT_SECONDS", 5)),
            yolo_model=os.getenv("YOLO_MODEL", "yolov8n.pt").strip(),
            conf_threshold=min(1.0, max(0.0, _get_float("CONF_THRESHOLD", 0.45))),
            detect_classes=tuple(_get_csv("DETECT_CLASSES", "person,truck,car")),
            process_every=max(1, _get_int("PROCESS_EVERY", 2)),
            target_width=max(320, _get_int("TARGET_WIDTH", 640)),
            motion_min_area=max(50, _get_int("MOTION_MIN_AREA", 150)),
            motion_hold_seconds=max(0.0, _get_float("MOTION_HOLD_SECONDS", 2.0)),
            roi_polygon=_get_polygon(
                "ROI_POLYGON", "0.15,0.52,0.85,0.52,0.85,0.88,0.15,0.88"
            ),
            start_hour=max(0, min(23, _get_int("START_HOUR", 22))),
            end_hour=max(0, min(23, _get_int("END_HOUR", 5))),
            cooldown_seconds=max(0, _get_int("COOLDOWN_SECONDS", 180)),
            ignore_schedule=_get_bool("IGNORE_SCHEDULE", False),
            dwell_seconds=max(0, _get_int("DWELL_SECONDS", 10)),
            require_motion=_get_bool("REQUIRE_MOTION", True),
            telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
            telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID", "").strip(),
            save_snapshot=_get_bool("SAVE_SNAPSHOT", True),
            snapshot_dir=snapshot_dir,
            vlm_enabled=_get_bool("VLM_ENABLED", False),
            vlm_provider=os.getenv("VLM_PROVIDER", "gemini").strip().lower(),
            vlm_model=os.getenv("VLM_MODEL", "gemini-3.6-flash").strip(),
            gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
            ollama_host=os.getenv("OLLAMA_HOST", "http://localhost:11434").strip().rstrip("/"),
            vlm_prompt_hint=os.getenv("VLM_PROMPT_HINT", "").strip(),
            vlm_max_tokens=max(256, _get_int("VLM_MAX_TOKENS", 2048)),
            vlm_thinking_budget=_get_int("VLM_THINKING_BUDGET", -1),
            vlm_shutdown_wait=max(0, _get_int("VLM_SHUTDOWN_WAIT", 30)),
            vlm_expected_seconds=max(1, _get_int("VLM_EXPECTED_SECONDS", 20)),
            vlm_done_display_seconds=max(0, _get_int("VLM_DONE_DISPLAY_SECONDS", 2)),
            show_preview=_get_bool("SHOW_PREVIEW", False),
            log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper(),
        )

    def roi_in_pixels(self, width: int, height: int) -> Tuple[Tuple[int, int], ...]:
        return tuple((int(x * width), int(y * height)) for x, y in self.roi_polygon)

    @property
    def telegram_ready(self) -> bool:
        return bool(self.telegram_bot_token and self.telegram_chat_id)
