import asyncio

from aiogram import Bot, Dispatcher, F
from aiogram.enums import ChatAction
from aiogram.types import Message

import brain
import instagram
import store
import telegram_channel
from config import settings

bot = Bot(settings.bot_token) if settings.bot_token else None
dp = Dispatcher()


# Agent chaqira oladigan buyruqlar (tools)
async def publish_channel_post_now() -> str:
    """Telegram kanalga hozir yangi post yozib chiqaradi."""
    return await telegram_channel.publish_post()


async def draft_channel_post(mavzu: str = "") -> str:
    """Kanalga chiqarmasdan, faqat post matnini tayyorlab ko'rsatadi."""
    post = await telegram_channel.draft_post(mavzu)
    return f"Mavzu: {post['topic']}\n\n{post['text']}"


async def publish_reel_now() -> str:
    """Instagram uchun yangi reel yasaydi va joylaydi."""
    await instagram.publish_reel()
    return "Instagram reel muvaffaqiyatli tayyorlandi va joylandi."


OWNER_TOOLS = {
    "publish_channel_post_now": publish_channel_post_now,
    "draft_channel_post": draft_channel_post,
    "publish_reel_now": publish_reel_now,
}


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
    """Siz (egasi) botga yozganda xuddi Gemini kabi javob beradi."""
    await bot.send_chat_action(chat_id=m.chat.id, action=ChatAction.TYPING)

    session_key = f"owner_{m.chat.id}"
    store.add_message(session_key, "user", m.text)
    reply = await brain.chat_with_owner(store.history(session_key), OWNER_TOOLS)
    store.add_message(session_key, "assistant", reply)

    # Telegram 4096 belgidan uzun xabarni bo'lib yuboradi (masalan katta kod yozsa)
    for i in range(0, len(reply), 4000):
        await m.answer(reply[i : i + 4000])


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
    # Agar siz yozsangiz -> Gemini kabi shaxsiy agent ishlaydi
    if m.from_user and m.from_user.id == settings.owner_id:
        await _answer_owner(m)
        return

    # Boshqalar yozsa -> oddiy mijozlarga javob rejimi
    await _answer(m.chat.id, m.text)


async def run_polling():
    await dp.start_polling(
        bot,
        allowed_updates=["message", "business_message", "business_connection"],
    )
