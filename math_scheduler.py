"""Vaqti kelgan postlarni tayyorlab, kanalga ruxsat so'ramasdan joylaydi."""
import asyncio
import logging
from pathlib import Path

from google import genai
from google.genai import types

import plan_store
import telegram_channel
from config import settings

log = logging.getLogger(__name__)
client = genai.Client(api_key=settings.gemini_api_key)


async def make_math_post(item: dict) -> str:
    business = Path("business.md").read_text("utf-8")
    prompt = (
        f"Sana: {item['date']}\n"
        f"Mavzu: {item['topic']}\n"
        f"Masalalar soni: {item['count']}\n"
        f"Qiyinlik: {item['level']}\n\n"
        "business.md dagi post formatiga amal qilib, kanal uchun tayyor post yoz. "
        "Har bir masalaning javobini ichki tekshirib chiq, xato javob yozma. "
        "Faqat post matnini qaytar, boshqa izoh yozma."
    )
    resp = await client.aio.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config=types.GenerateContentConfig(system_instruction=business, temperature=0.4),
    )
    return resp.text.strip()


async def scheduler_loop() -> None:
    log.info("Matematika scheduler ishga tushdi")
    while True:
        try:
            for item in plan_store.get_due():
                text = await make_math_post(item)
                # MUHIM: telegram_channel.py da matn yuboradigan funksiya nomiga moslang
                await telegram_channel.send_text(text)
                plan_store.set_status(item["id"], "posted")
                log.info("Joylandi: %s %s", item["date"], item["topic"])
        except Exception:
            log.exception("Scheduler xatosi")
        await asyncio.sleep(60)
