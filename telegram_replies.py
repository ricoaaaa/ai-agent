import asyncio

from aiogram import Bot, Dispatcher, F
from aiogram.enums import ChatAction
from aiogram.types import Message

import brain
import owner_agent  # Yangi modul: faqat egasi uchun aqlli agent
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
    await asyncio.sleep(2)
    await bot.send_message(chat_id, reply, business_connection_id=business_connection_id)


async def _answer_owner(m: Message):
    """Egasi (siz) botga yozganda ishlaydigan aqlli agent rejimi."""
    chat_id = m.chat.id
    await bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)

    # Egasi bilan suhbat tarixini alohida kalit ostida saqlaymiz
    owner_session = f"owner_{chat_id}"
    store.add_message(owner_session, "user", m.text)

    reply = await owner_agent.ask(store.history(owner_session))
    store.add_message(owner_session, "assistant", reply)

    await m.answer(reply)


@dp.business_message(F.text)
async def on_business_message(m: Message):
    chat_id = m.chat.id

    if m.from_user and m.from_user.id == settings.owner_id:
        store.mark_owner_reply(chat_id)
        return

    h = store.hours_since_owner_reply(chat_id)
    if h is not None and h < settings.pause_hours:
        return

    await _answer(chat_id, m.text, m.business_connection_id)


@dp.message(F.text & (F.chat.type == "private"))
async def on_direct(m: Message):
    # Agar xabar sizdan (egasi) kelgan bo'lsa -> Shaxsiy AI Agent ishga tushadi!
    if m.from_user and m.from_user.id == settings.owner_id:
        await _answer_owner(m)
        return

    # Boshqalar yozsa -> odatiy mijozlarga javob rejimi
    await _answer(m.chat.id, m.text)


async def run_polling():
    await dp.start_polling(
        bot,
        allowed_updates=["message", "business_message", "business_connection"],
    )
