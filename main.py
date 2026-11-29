"""Ishga tushirish.

  python main.py                 -> hammasi: Telegram javoblari + jadval + media server
  python main.py channel         -> bitta kanal postini hozir chiqarish (sinov)
  python main.py reel            -> bitta reelni hozir yasash/joylash (sinov)
"""
import asyncio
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

app = FastAPI()
app.mount("/media", StaticFiles(directory=MEDIA_DIR), name="media")


@app.get("/health")
def health():
    return {"ok": True, "dry_run": settings.dry_run}


async def safe(name, coro_fn):
    try:
        await coro_fn()
        print(f"[ok] {name}")
    except Exception as e:  # jadval to'xtab qolmasligi uchun
        print(f"[xato] {name}: {e!r}")


def setup_scheduler() -> AsyncIOScheduler:
    sch = AsyncIOScheduler(timezone=settings.timezone)
    for t in settings.channel_times:
        h, m = t.split(":")
        sch.add_job(safe, CronTrigger(hour=int(h), minute=int(m)),
                    args=["kanal posti", telegram_channel.publish_post])
    for t in settings.reel_times:
        h, m = t.split(":")
        sch.add_job(safe, CronTrigger(hour=int(h), minute=int(m)),
                    args=["reel", instagram.publish_reel])
    return sch


async def run_all():
    sch = setup_scheduler()
    sch.start()
    server = uvicorn.Server(uvicorn.Config(app, host="0.0.0.0", port=settings.port, log_level="warning"))
    tasks = [server.serve()]
    if settings.bot_token:
        tasks.append(telegram_replies.run_polling())
    print(f"Agent ishga tushdi. DRY_RUN={settings.dry_run}")
    await asyncio.gather(*tasks)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "run"
    if cmd == "channel":
        asyncio.run(telegram_channel.publish_post())
    elif cmd == "reel":
        asyncio.run(instagram.publish_reel())
    else:
        asyncio.run(run_all())
