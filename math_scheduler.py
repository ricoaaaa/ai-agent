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


async def notify_owner(text: str) -> None:
    """Ustozga qisqa xabar yuboradi (OWNER_ID berilgan bo'lsa)."""
    owner_id = getattr(settings, "owner_id", None)
    if not owner_id:
        return
    try:
        import telegram_replies  # kech import: aylanma importdan saqlanish uchun

        await telegram_replies._get_bot().send_message(int(owner_id), text)
    except Exception:
        log.exception("Ustozga xabar yuborilmadi")


async def run_item(item: dict) -> None:
    # Avval holatni o'zgartiramiz: post yarim yo'lda xato bersa ham qayta-qayta yuborilmasin
    plan_store.set_status(item["id"], "sending")
    try:
        await telegram_channel.publish_post(topic=build_topic_hint(item))
    except Exception:
        plan_store.set_status(item["id"], "failed")
        log.exception("Post joylanmadi: %s %s", item["date"], item["topic"])
        await notify_owner(f"⚠️ Post joylanmadi: {item['date']} {item['time']} — {item['topic']}\nSabab server logida.")
        return
    plan_store.set_status(item["id"], "dry_run" if settings.dry_run else "posted")
    log.info("Tayyor: %s %s", item["date"], item["topic"])
    mark = "🧪 (DRY_RUN, kanalga yuborilmadi)" if settings.dry_run else "✅"
    await notify_owner(f"{mark} Post joylandi: {item['date']} {item['time']} — {item['topic']}")


async def scheduler_loop() -> None:
    log.info("Matematika scheduler ishga tushdi")
    while True:
        try:
            for item in plan_store.get_due():
                await run_item(item)
        except Exception:
            log.exception("Scheduler xatosi")
        await asyncio.sleep(60)
