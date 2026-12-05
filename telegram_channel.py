"""Telegram kanalga matematika postlari, misollari va testlarini yuborish."""

import inspect
import sqlite3
from datetime import datetime
import httpx

import brain
import plan_store
import store
from config import DB_PATH, settings

SCHEDULE_DB_PATH = getattr(settings, "schedule_db_path", None) or str(DB_PATH).replace("store.db", "schedule.db")


def init_schedule_db() -> None:
    conn = sqlite3.connect(SCHEDULE_DB_PATH)
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS scheduled_topics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_at TEXT NOT NULL,
            topic TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending'
        )
        """
    )
    conn.commit()
    conn.close()


def add_scheduled_topic(run_at: str, topic: str) -> None:
    init_schedule_db()
    conn = sqlite3.connect(SCHEDULE_DB_PATH)
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO scheduled_topics (run_at, topic, status) VALUES (?, ?, 'pending')",
        (run_at, topic.strip()),
    )
    conn.commit()
    conn.close()


def get_pending_topics() -> list[tuple[int, str, str]]:
    init_schedule_db()
    conn = sqlite3.connect(SCHEDULE_DB_PATH)
    cur = conn.cursor()
    cur.execute(
        "SELECT id, run_at, topic FROM scheduled_topics WHERE status = 'pending' ORDER BY run_at ASC"
    )
    rows = cur.fetchall()
    conn.close()
    return rows


def delete_scheduled_topic(item_id: int) -> bool:
    init_schedule_db()
    conn = sqlite3.connect(SCHEDULE_DB_PATH)
    cur = conn.cursor()
    cur.execute("DELETE FROM scheduled_topics WHERE id = ?", (item_id,))
    deleted = cur.rowcount > 0
    conn.commit()
    conn.close()
    return deleted


def _mark_sent(item_id: int) -> None:
    init_schedule_db()
    conn = sqlite3.connect(SCHEDULE_DB_PATH)
    cur = conn.cursor()
    cur.execute("UPDATE scheduled_topics SET status = 'sent' WHERE id = ?", (item_id,))
    conn.commit()
    conn.close()


def _pop_due_plan_topic(now_str: str) -> tuple[str | None, str | None]:
    """Agar plan_store ichida vaqti kelgan pending reja bo'lsa, (item_id, topic) qaytaradi."""
    if not hasattr(plan_store, "list_items"):
        return None, None
    try:
        items = plan_store.list_items(only_pending=True)
    except TypeError:
        items = plan_store.list_items()

    for item in items or []:
        if not isinstance(item, dict):
            continue
        if item.get("status") not in (None, "pending"):
            continue
        date_str = str(item.get("date") or "").strip()
        time_str = str(item.get("time") or "09:00").strip()
        topic_str = str(item.get("topic") or "").strip()
        if not topic_str:
            continue
        run_at = f"{date_str} {time_str}".strip() if date_str else now_str
        if not date_str or run_at <= now_str:
            return str(item.get("id") or ""), topic_str
    return None, None


def _mark_plan_sent(plan_id: str | None) -> None:
    if not plan_id:
        return
    if hasattr(plan_store, "set_status"):
        try:
            plan_store.set_status(plan_id, "sent")
        except Exception:
            pass


async def _send_text(http: httpx.AsyncClient, text: str) -> None:
    if not text or not text.strip():
        return
    r = await http.post(
        f"https://api.telegram.org/bot{settings.bot_token}/sendMessage",
        json={
            "chat_id": settings.channel_id,
            "text": text[:4096],
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        },
    )
    r.raise_for_status()


async def _send_quiz_poll(http: httpx.AsyncClient, item: dict) -> None:
    question = (item.get("question") or "").strip()[:300]
    raw_options = item.get("options") or []
    options = [(str(opt) or "").strip()[:100] for opt in raw_options[:4] if str(opt).strip()]
    if not question or len(options) < 2:
        return

    correct_idx = int(item.get("correct_index", 0))
    correct_idx = min(max(correct_idx, 0), len(options) - 1)
    explanation = (item.get("explanation") or "").strip()[:200]

    payload = {
        "chat_id": settings.channel_id,
        "question": question,
        "options": options,
        "is_anonymous": True,
        "type": "quiz",
        "correct_option_id": correct_idx,
    }
    if explanation:
        payload["explanation"] = explanation

    r = await http.post(
        f"https://api.telegram.org/bot{settings.bot_token}/sendPoll",
        json=payload,
    )
    r.raise_for_status()


async def _build_package(topic: str | None, recent: list[str]) -> dict:
    clean_topic = topic.strip() if topic and topic.strip() else None

    if hasattr(brain, "make_math_package"):
        sig = inspect.signature(brain.make_math_package)
        kwargs = {}
        if "recent_topics" in sig.parameters:
            kwargs["recent_topics"] = recent
        if clean_topic:
            # Agar strict/force yoki shunga o'xshash parametr bo'lsa ham qo'llab-quvvatlash
            for param_name in ("strict_topic", "exact_topic", "force_topic"):
                if param_name in sig.parameters:
                    kwargs[param_name] = True
            return await brain.make_math_package(clean_topic, **kwargs)
        return await brain.make_math_package(None, **kwargs)

    if clean_topic:
        post = await brain.make_channel_post(recent, topic_hint=clean_topic)
        return {
            "topic": clean_topic,
            "topic_post": post.get("text", ""),
            "example_post": "",
            "tests": [],
        }

    post = await brain.make_channel_post(recent)
    return {
        "topic": post.get("topic", "Matematika"),
        "topic_post": post.get("text", ""),
        "example_post": "",
        "tests": [],
    }


async def publish_post(topic: str | None = None) -> str:
    """
    Matematika mavzusi bo'yicha post, yechimli misol va testlarni kanalga chiqaradi.
    Agar `topic` berilsa, QAT'IY shu mavzu bo'yicha tayyorlaydi; berilmasa, oxirgi mavzularni hisobga olib yangisini tanlaydi.
    """
    recent = store.recent_topics("channel")
    clean_topic = topic.strip() if topic and topic.strip() else None

    pkg = await _build_package(clean_topic, recent)

    # Ustoz yoki reja aniq mavzu bergan bo'lsa, LLM uni o'zgartirmasligi uchun ustuvorlik beramiz
    resolved_topic = clean_topic or (pkg.get("topic") or "Matematika").strip()
    topic_post = pkg.get("topic_post") or ""
    example_post = pkg.get("example_post") or ""
    tests = pkg.get("tests") or []

    if settings.dry_run:
        print(f"[DRY_RUN] Matematika mavzusi: {resolved_topic}\n{topic_post}\n\n{example_post}\nTestlar: {len(tests)} ta")
        return topic_post

    async with httpx.AsyncClient(timeout=30) as http:
        await _send_text(http, topic_post)
        await _send_text(http, example_post)
        for item in tests:
            await _send_quiz_poll(http, item)

    store.add_post("channel", resolved_topic)
    return topic_post


async def check_scheduled_topics() -> None:
    """Vaqti kelgan rejalashtirilgan matematika mavzularini avtomatik kanalga yuboradi."""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

    # 1. schedule.db dagi mavzular
    for item_id, run_at, topic in get_pending_topics():
        if run_at <= now_str:
            await publish_post(topic=topic)
            _mark_sent(item_id)

    # 2. plan_store dagi vaqti kelgan mavzu
    plan_id, plan_topic = _pop_due_plan_topic(now_str)
    if plan_topic:
        await publish_post(topic=plan_topic)
        _mark_plan_sent(plan_id)
