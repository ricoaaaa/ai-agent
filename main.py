"""Ishga tushirish.

  python main.py                 -> hammasi: Telegram javoblari + reja scheduler + media server
  python main.py channel         -> bitta kanal postini hozir chiqarish (sinov)
"""

import asyncio
import inspect
import sys

import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

import math_scheduler
import plan_store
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
        "pending_posts": len(plan_store.list_items(only_pending=True)),
    }


@app.get("/health")
def health():
    return {"ok": True, "dry_run": settings.dry_run}


async def run_all():
    config = uvicorn.Config(
        app,
        host="0.0.0.0",
        port=int(getattr(settings, "port", 8000)),
        log_level="warning",
    )
    server = uvicorn.Server(config)

    tasks = [
        server.serve(),
        math_scheduler.scheduler_loop(),  # ustoz rejasi bo'yicha avtomatik postlar
    ]
    if getattr(settings, "bot_token", None):
        tasks.append(telegram_replies.run_polling())

    print(f"Matematika AI Agent ishga tushdi. DRY_RUN={settings.dry_run}")
    await asyncio.gather(*tasks)


async def _run_cli_cmd(cmd: str):
    if cmd == "channel":
        res = telegram_channel.publish_post()
        if inspect.isawaitable(res):
            await res
    else:
        await run_all()


if __name__ == "__main__":
    cmd = sys.argv[1].strip().lower() if len(sys.argv) > 1 else "run"
    asyncio.run(_run_cli_cmd(cmd))
