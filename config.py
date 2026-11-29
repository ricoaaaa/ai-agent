import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).parent
MEDIA_DIR = BASE_DIR / "media"
MEDIA_DIR.mkdir(exist_ok=True)


def _bool(name: str, default: str = "false") -> bool:
    return os.getenv(name, default).strip().lower() in ("1", "true", "yes")


def _times(name: str) -> list[str]:
    return [t.strip() for t in os.getenv(name, "").split(",") if t.strip()]


@dataclass(frozen=True)
class Settings:
    ai_provider: str = os.getenv("AI_PROVIDER", "claude").strip().lower()

    anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", "")
    model: str = os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5")

    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

    bot_token: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
    channel_id: str = os.getenv("TELEGRAM_CHANNEL_ID", "")
    owner_id: int = int(os.getenv("OWNER_TELEGRAM_ID", "0") or 0)

    ig_user_id: str = os.getenv("IG_USER_ID", "")
    ig_token: str = os.getenv("IG_ACCESS_TOKEN", "")
    public_base_url: str = os.getenv("PUBLIC_BASE_URL", "").rstrip("/")

    timezone: str = os.getenv("TIMEZONE", "Asia/Tashkent")
    channel_times: tuple = tuple(_times("CHANNEL_POST_TIMES"))
    reel_times: tuple = tuple(_times("REEL_POST_TIMES"))

    dry_run: bool = _bool("DRY_RUN", "true")
    pause_hours: float = float(os.getenv("PAUSE_HOURS_AFTER_OWNER_REPLY", "6"))
    font_path: str = os.getenv("FONT_PATH", "")
    port: int = int(os.getenv("PORT", "8080"))


settings = Settings()


def business_info() -> str:
    p = BASE_DIR / "business.md"
    return p.read_text(encoding="utf-8") if p.exists() else ""
