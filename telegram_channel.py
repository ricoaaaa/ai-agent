"""Telegram kanalga post chiqarish."""
import httpx

import brain
import store
from config import settings


async def publish_post() -> str:
    post = await brain.make_channel_post(store.recent_topics("channel"))
    text, topic = post["text"], post.get("topic", "")

    if settings.dry_run:
        print(f"[DRY_RUN] Kanal posti ({topic}):\n{text}\n")
        return text

    async with httpx.AsyncClient(timeout=30) as http:
        r = await http.post(
            f"https://api.telegram.org/bot{settings.bot_token}/sendMessage",
            json={
                "chat_id": settings.channel_id,
                "text": text,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            },
        )
        r.raise_for_status()
    store.add_post("channel", topic)
    return text
