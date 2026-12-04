import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).parent
MEDIA_DIR = BASE_DIR / "media"
MEDIA_DIR.mkdir(exist_ok=True)
DB_PATH = BASE_DIR / "store.db"


def _env_first(*names: str, default: str = "") -> str:
    for name in names:
        val = os.getenv(name)
        if val is not None and val.strip() != "":
            return val.strip()
    return default


def _bool(name: str, default: str = "false") -> bool:
    return _env_first(name, default=default).lower() in ("1", "true", "yes", "on")


def _times(*names: str) -> tuple[str, ...]:
    raw = _env_first(*names, default="")
    return tuple(t.strip() for t in raw.split(",") if t.strip())


def _safe_int(val: str, default: int = 0) -> int:
    try:
        return int(val.strip())
    except (ValueError, AttributeError):
        return default


def _normalize_gemini_model(name: str) -> str:
    cleaned = (name or "").strip()
    if cleaned.startswith("models/"):
        cleaned = cleaned.removeprefix("models/")
    if not cleaned or cleaned == "gemini-2.5-flash":
        return "gemini-3.8-flash-lite"
    return cleaned


@dataclass(frozen=True)
class Settings:
    ai_provider: str = _env_first("AI_PROVIDER", default="gemini").lower()

    anthropic_api_key: str = _env_first("ANTHROPIC_API_KEY", default="")
    model: str = _env_first("CLAUDE_MODEL", default="claude-sonnet-5-5")

    gemini_api_key: str = _env_first("GEMINI_API_KEY", default="")
    gemini_model: str = _normalize_gemini_model(
        _env_first("GEMINI_MODEL", default="gemini-3.5-flash-lite")
    )

    bot_token: str = _env_first("TELEGRAM_BOT_TOKEN", "BOT_TOKEN", default="")
    channel_id: str = _env_first("TELEGRAM_CHANNEL_ID", "CHANNEL_ID", default="")
    owner_id: int = _safe_int(_env_first("OWNER_TELEGRAM_ID", "OWNER_ID", default="0"), 0)

    ig_user_id: str = _env_first("IG_USER_ID", default="")
    ig_token: str = _env_first("IG_ACCESS_TOKEN", default="")
    public_base_url: str = _env_first("PUBLIC_BASE_URL", default="").rstrip("/")

    timezone: str = _env_first("TIMEZONE", "TZ", default="Asia/Tashkent")
    channel_times: tuple[str, ...] = _times("CHANNEL_POST_TIMES", "CHANNEL_TIMES")
    reel_times: tuple[str, ...] = _times("REEL_POST_TIMES", "REEL_TIMES")

    dry_run: bool = _bool("DRY_RUN", default="false")
    pause_hours: float = float(_env_first("PAUSE_HOURS_AFTER_OWNER_REPLY", default="6") or "6")
    font_path: str = _env_first("FONT_PATH", default="")
    port: int = _safe_int(_env_first("PORT", default="8080"), 8080)

    subject_name: str = "Matematika"
    schedule_db_path: str = str(BASE_DIR / "schedule.db")


settings = Settings()


def business_info() -> str:
    p = BASE_DIR / "business.md"
    return p.read_text(encoding="utf-8") if p.exists() else ""
