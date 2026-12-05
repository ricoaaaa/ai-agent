"""Oylik reja saqlash. Alohida plan.json faylda, store.py ga tegmaydi."""
import json
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from config import settings

FILE = Path("plan.json")
MAX_LATE = timedelta(hours=6)  # bot o'chib turgan bo'lsa, 6 soatgacha kechikkan postni hali joylaydi


def _load() -> list[dict]:
    if FILE.exists():
        return json.loads(FILE.read_text("utf-8"))
    return []


def _save(items: list[dict]) -> None:
    FILE.write_text(json.dumps(items, ensure_ascii=False, indent=2), "utf-8")


def _tz() -> ZoneInfo:
    """settings.timezone matn ('Asia/Tashkent') yoki tayyor tzinfo bo'lishi mumkin."""
    tz = getattr(settings, "timezone", None)
    if tz is not None and not isinstance(tz, str):
        return tz
    try:
        return ZoneInfo(tz or "Asia/Tashkent")
    except Exception:
        return ZoneInfo("Asia/Tashkent")


def now_local() -> datetime:
    return datetime.now(_tz()).replace(tzinfo=None)


def add_items(raw: list[dict]) -> list[dict]:
    items = _load()
    added = []
    for r in raw:
        time = r.get("time") or "09:00"
        datetime.strptime(f"{r['date']} {time}", "%Y-%m-%d %H:%M")  # noto'g'ri sana bo'lsa xato beradi
        item = {
            "id": uuid.uuid4().hex[:6],
            "date": r["date"],
            "time": time,
            "topic": r["topic"],
            "count": int(r.get("count") or 5),
            "level": r.get("level") or "o'rta",
            "status": "pending",
        }
        items.append(item)
        added.append(item)
    _save(items)
    return added


def list_items(only_pending: bool = False) -> list[dict]:
    items = _load()
    if only_pending:
        items = [i for i in items if i["status"] == "pending"]
    return sorted(items, key=lambda i: (i["date"], i["time"]))


def get_due() -> list[dict]:
    now = now_local()
    due = []
    items = _load()
    changed = False
    for i in items:
        if i["status"] != "pending":
            continue
        when = datetime.strptime(f"{i['date']} {i['time']}", "%Y-%m-%d %H:%M")
        if when > now:
            continue
        if now - when > MAX_LATE:
            i["status"] = "missed"
            changed = True
        else:
            due.append(i)
    if changed:
        _save(items)
    return due


def set_status(item_id: str, status: str) -> bool:
    items = _load()
    for i in items:
        if i["id"] == item_id:
            i["status"] = status
            _save(items)
            return True
    return False
