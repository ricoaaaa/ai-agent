"""Ishga tushirish.

  python main.py                 -> hammasi: Telegram javoblari + jadval + media server
  python main.py channel         -> bitta kanal postini hozir chiqarish (sinov)
  python main.py reel            -> bitta reelni hozir yasash/joylash (sinov)
"""

import asyncio
import inspect
import sys

import uvicorn
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

import instagram
import telegram_channel
import telegram_replies
from config import MEDIA_DIR, settings

app = FastAPI(title="Math AI Agent")
app.mount("/media", StaticFiles(directory=MEDIA_DIR), name="media")


@app.get("/")
def root():
    return {
        "status": "running",
        "domain": "mathematics",
        "dry_run": settings.dry_run,
    }


@app.get("/health")
def health():
    return {"ok": True, "dry_run": settings.dry_run}


async def safe(name: str, coro_fn):
    try:
        res = coro_fn()
        if inspect.isawaitable(res):
            await res
        print(f"[ok] {name}")
    except Exception as e:
        print(f"[xato] {name}: {e!r}")


def _add_time_jobs(sch: AsyncIOScheduler, times: list[str] | None, label: str, coro_fn):
    if not times:
        return
    for raw in times:
        t = (raw or "").strip()
        if not t or ":" not in t:
            print(f"[ogohlantirish] Noto'g'ri vaqt formati ({label}): {raw!r}")
            continue
        parts = t.split(":", 1)
        try:
            hour = int(parts[0].strip())
            minute = int(parts[1].strip())
        except ValueError:
            print(f"[ogohlantirish] Raqam emas ({label}): {raw!r}")
            continue
        sch.add_job(
            safe,
            CronTrigger(hour=hour, minute=minute),
            args=[f"{label} ({hour:02d}:{minute:02d})", coro_fn],
        )


def setup_scheduler() -> AsyncIOScheduler:
    sch = AsyncIOScheduler(timezone=settings.timezone)
    _add_time_jobs(sch, getattr(settings, "channel_times", None), "matematika kanal posti", telegram_channel.publish_post)
    _add_time_jobs(sch, getattr(settings, "reel_times", None), "reel", instagram.publish_reel)

    # Agar telegram_channel modulida rejalashtirilgan mavzularni tekshiruvchi funksiya bo'lsa, har 30 soniyada tekshiradi
    due_fn = getattr(telegram_channel, "check_scheduled_topics", None)
    if callable(due_fn):
        sch.add_job(safe, "interval", seconds=30, args=["rejalashtirilgan mavzu", due_fn])

    return sch


async def run_all():
    sch = setup_scheduler()
    sch.start()

    config = uvicorn.Config(
        app,
        host="0.0.0.0",
        port=int(getattr(settings, "port", 8000)),
        log_level="warning",
    )
    server = uvicorn.Server(config)

    tasks = [server.serve()]
    if getattr(settings, "bot_token", None):
        tasks.append(telegram_replies.run_polling())

    print(f"Matematika AI Agent ishga tushdi. DRY_RUN={settings.dry_run}")
    await asyncio.gather(*tasks)


async def _run_cli_cmd(cmd: str):
    if cmd == "channel":
        res = telegram_channel.publish_post()
        if inspect.isawaitable(res):
            await res
    elif cmd == "reel":
        res = instagram.publish_reel()
        if inspect.isawaitable(res):
            await res
    else:
        await run_all()


if __name__ == "__main__":
    cmd = sys.argv[1].strip().lower() if len(sys.argv) > 1 else "run"
    asyncio.run(_run_cli_cmd(cmd))
