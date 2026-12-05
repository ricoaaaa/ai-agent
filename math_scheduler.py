"""Ustoz rejasidagi vaqti kelgan postlarni ruxsat so'ramasdan kanalga joylaydi."""
import asyncio
import logging

import plan_store
import telegram_channel
from config import settings

log = logging.getLogger(__name__)


def build_topic_hint(item: dict) -> str:
    """brain ga beriladigan mavzu matni: mavzu + masalalar soni + qiyinlik."""
    return f"{item['topic']} ({item['count']} ta masala/test, qiyinlik: {item['level']})"


async def run_item(item: dict) -> None:
    # Avval holatni o'zgartiramiz: post yarim yo'lda xato bersa ham qayta-qayta yuborilmasin
    plan_store.set_status(item["id"], "sending")
    try:
        await telegram_channel.publish_post(topic=build_topic_hint(item))
    except Exception:
        plan_store.set_status(item["id"], "failed")
        log.exception("Post joylanmadi: %s %s", item["date"], item["topic"])
        return
    plan_store.set_status(item["id"], "dry_run" if settings.dry_run else "posted")
    log.info("Tayyor: %s %s", item["date"], item["topic"])


async def scheduler_loop() -> None:
    log.info("Matematika scheduler ishga tushdi")
    while True:
        try:
            for item in plan_store.get_due():
                await run_item(item)
        except Exception:
            log.exception("Scheduler xatosi")
        await asyncio.sleep(60)
