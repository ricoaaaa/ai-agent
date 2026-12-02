import asyncio
from google import genai
from google.genai import types

import instagram
import store
import telegram_channel
from config import settings

# Gemini mijozini yaratamiz (API kalitingiz config.py da bo'lsa o'shani bering)
client = genai.Client(api_key=settings.gemini_api_key)

SYSTEM_PROMPT = """
Sen foydalanuvchining shaxsiy AI yordamchisi va biznes agentisan (huddi Gemini kabi).
Foydalanuvchi bilan samimiy, aqlli va aniq muloqot qil.
Senda quyidagi real tizim funksiyalari (tools) bor:
- publish_channel_post: Telegram kanalga hozir post chiqarish.
- publish_instagram_reel: Instagramga hozir yangi reel yasab joylash.
- get_system_status: Tizim holati, DRY_RUN rejimi va jadvallarni ko'rish.

Agar foydalanuvchi biror ishni bajarishni so'rasa, avval tegishli funksiyani chaqir,
natijasini ol va unga tushunarli qilib hisobot ber. Oddiy savol bersa, aqlli suhbatdoshdek javob ber.
"""


# --- Agent ishlata oladigan funksiyalar (Tools) ---

async def publish_channel_post() -> str:
    """Telegram kanalga bitta yangi post tayyorlab joylaydi."""
    try:
        await telegram_channel.publish_post()
        return "Muvaffaqiyatli: Telegram kanalga post chiqarildi."
    except Exception as e:
        return f"Xatolik yuz berdi: {e}"


async def publish_instagram_reel() -> str:
    """Instagram uchun yangi video reel yasaydi va joylaydi."""
    try:
        await instagram.publish_reel()
        return "Muvaffaqiyatli: Instagram reel tayyorlandi va joylandi."
    except Exception as e:
        return f"Xatolik yuz berdi: {e}"


def get_system_status() -> dict:
    """Bot sozlamalari, dry_run holati va jadval vaqtlarini qaytaradi."""
    return {
        "dry_run": settings.dry_run,
        "timezone": str(settings.timezone),
        "channel_times": settings.channel_times,
        "reel_times": settings.reel_times,
    }


TOOLS = [publish_channel_post, publish_instagram_reel, get_system_status]


# --- Asosiy muloqot va qaror qabul qilish sikli ---

async def ask(history: list[dict]) -> str:
    """Suhbat tarixini oladi, kerak bo'lsa tool chaqiradi va yakuniy javob qaytaradi."""
    # store.history formatini Gemini formatiga o'tkazamiz
    contents = []
    for msg in history[-15:]:  # Oxirgi 15 ta xabarni eslab qoladi
        role = "model" if msg["role"] == "assistant" else "user"
        contents.append(types.Content(role=role, parts=[types.Part.from_text(text=msg["content"])]))

    response = await client.aio.models.generate_content(
        model="gemini-2.5-flash",
        contents=contents,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            tools=TOOLS,
            temperature=0.7,
        ),
    )

    return response.text or "Vazifa bajarildi."
