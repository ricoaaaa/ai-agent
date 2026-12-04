import os
from pathlib import Path
from dotenv import load_dotenv
from pydantic import BaseModel, Field

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
MEDIA_DIR = BASE_DIR / "media"
MEDIA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = BASE_DIR / "store.db"


def _parse_int_or_str(val: str | None) -> int | str:
    s = (val or "").strip()
    if not s:
        return ""
    try:
        return int(s)
    except ValueError:
        return s


def _parse_optional_int(val: str | None) -> int | None:
    s = (val or "").strip()
    if not s:
        return None
    try:
        return int(s)
    except ValueError:
        return None


def _parse_csv_list(val: str | None, default: list[str]) -> list[str]:
    if val is None:
        return list(default)
    items = [x.strip() for x in val.split(",") if x.strip()]
    return items


def _normalize_model(val: str | None) -> str:
    name = (val or "").strip()
    if name.startswith("models/"):
        name = name.removeprefix("models/")
    if not name or name == "gemini-2.5-flash":
        return "gemini-3.5-flash-lite"
    return name


class Settings(BaseModel):
    bot_token: str = Field(default_factory=lambda: os.getenv("BOT_TOKEN", "").strip())
    channel_id: int | str = Field(default_factory=lambda: _parse_int_or_str(os.getenv("CHANNEL_ID", "")))
    owner_id: int | None = Field(default_factory=lambda: _parse_optional_int(os.getenv("OWNER_ID")))

    ai_provider: str = Field(default_factory=lambda: os.getenv("AI_PROVIDER", "gemini").strip().lower())
    gemini_api_key: str = Field(default_factory=lambda: os.getenv("GEMINI_API_KEY", "").strip())
    gemini_model: str = Field(default_factory=lambda: _normalize_model(os.getenv("GEMINI_MODEL")))

    timezone: str = Field(default_factory=lambda: os.getenv("TZ", "Asia/Tashkent").strip() or "Asia/Tashkent")
    port: int = Field(default_factory=lambda: int(os.getenv("PORT", "8000")))
    dry_run: bool = Field(
        default_factory=lambda: os.getenv("DRY_RUN", "false").strip().lower() in ("1", "true", "yes", "on")
    )

    # Avtomatik vaqtlar (ixtiyoriy, agar qo'shimcha kunlik post kerak bo'lsa)
    channel_times: list[str] = Field(
        default_factory=lambda: _parse_csv_list(os.getenv("CHANNEL_TIMES"), [])
    )
    reel_times: list[str] = Field(
        default_factory=lambda: _parse_csv_list(os.getenv("REEL_TIMES"), [])
    )

    subject_name: str = Field(default="Matematika")
    schedule_db_path: str = Field(default_factory=lambda: str(BASE_DIR / "schedule.db"))


settings = Settings()
