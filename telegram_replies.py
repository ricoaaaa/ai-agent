"""Telegram'da yozganlarga avtomatik javob.

Asosiy yo'l: Telegram Business rejimi (Premium kerak).
Sozlash: Telegram -> Settings -> Telegram Business -> Chatbots -> botingizni qo'shing
va "Reply to messages" ruxsatini bering. Bot sizning nomingizdan javob yuboradi.

Qo'shimcha: botga to'g'ridan-to'g'ri yozganlarga ham javob beradi.
"""
import asyncio

from aiogram import Bot, Dispatcher, F
from aiogram.types import Message

import brain
import store
from config import settings

bot = Bot(settings.bot_token) if settings.bot_token else None
dp = Dispatcher()


async def _answer(chat_id, text: str, business_connection_id: str | None = None):
    store.add_message(chat_id, "user", text)
    reply = await brain.make_reply(store.history(chat_id))
    store.add_message(chat_id, "assistant", reply)

    if settings.dry_run:
        print(f"[DRY_RUN] {chat_id} ga javob: {reply}")
        return
    await asyncio.sleep(2)  # tabiiy ko'rinishi uchun qisqa pauza
    await bot.send_message(chat_id, reply, business_connection_id=business_connection_id)


@dp.business_message(F.text)
async def on_business_message(m: Message):
    chat_id = m.chat.id

    # Egasi o'zi yozgan bo'lsa: chatni belgilab qo'yamiz va jim turamiz
    if m.from_user and m.from_user.id == settings.owner_id:
        store.mark_owner_reply(chat_id)
        return

    h = store.hours_since_owner_reply(chat_id)
    if h is not None and h < settings.pause_hours:
        return  # egasi yaqinda o'zi javob bergan

    await _answer(chat_id, m.text, m.business_connection_id)


@dp.message(F.text & (F.chat.type == "private"))
async def on_direct(m: Message):
    if m.from_user and m.from_user.id == settings.owner_id:
        return
    await _answer(m.chat.id, m.text)


async def run_polling():
    await dp.start_polling(
        bot,
        allowed_updates=["message", "business_message", "business_connection"],
    )
