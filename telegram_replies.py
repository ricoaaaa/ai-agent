import asyncio
import re
from datetime import datetime
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.types import Message

import brain
import store
import telegram_channel
from config import settings

dp = Dispatcher()
_bot_instance: Bot | None = None

SCHEDULE_PATTERN = re.compile(
    r"^\s*(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2})\s*[|\-–]\s*(.+?)\s*$"
)


def _get_bot() -> Bot:
    global _bot_instance
    if _bot_instance is None:
        _bot_instance = Bot(token=settings.bot_token)
    return _bot_instance


def _is_authorized(message: Message) -> bool:
    if settings.owner_id is None:
        return True
    user_id = message.from_user.id if message.from_user else None
    return user_id == settings.owner_id


def parse_schedule_lines(text: str) -> list[tuple[str, str]]:
    """Har bir qatordan (YYYY-MM-DD HH:MM, Mavzu) ajratib oladi."""
    result: list[tuple[str, str]] = []
    for raw_line in (text or "").strip().splitlines():
        line = raw_line.strip()
        if not line:
            continue
        match = SCHEDULE_PATTERN.match(line)
        if not match:
            continue
        dt_str = match.group(1).strip()
        topic = match.group(2).strip()
        datetime.strptime(dt_str, "%Y-%m-%d %H:%M")
        result.append((dt_str, topic))
    return result


async def _answer(chat_id: int, user_text: str) -> str:
    if hasattr(store, "append_message"):
        store.append_message(chat_id, "user", user_text)
    elif hasattr(store, "add_message"):
        store.add_message(chat_id, "user", user_text)

    history = store.history(chat_id) if hasattr(store, "history") else [{"role": "user", "content": user_text}]

    if hasattr(brain, "make_reply"):
        reply = await brain.make_reply(history)
    elif hasattr(brain, "chat_with_owner"):
        reply = await brain.chat_with_owner(history)
    else:
        reply = "AI modulida javob funksiyasi topilmadi."

    if hasattr(store, "append_message"):
        store.append_message(chat_id, "assistant", reply)
    elif hasattr(store, "add_message"):
        store.add_message(chat_id, "assistant", reply)

    return reply


@dp.message(CommandStart())
async def cmd_start(message: Message):
    if not _is_authorized(message):
        await message.answer("Kechirasiz, bu bot faqat egasi uchun ishlaydi.")
        return

    await message.answer(
        "Assalomu alaykum, domla! Matematika AI agenti tayyor.\n\n"
        "1 oylik mavzularni va qaysi vaqtda chiqishini tashlang — ruxsatingizsiz "
        "vaqti kelganda kanalga post, misol va testlarni o'zi yuboradi.\n\n"
        "Format:\n"
        "2026-12-05 18:00 | Kvadrat tenglamalar va Viyet teoremasi\n"
        "2026-12-07 18:30 | Arifmetik va geometrik progressiya\n\n"
        "Buyruqlar:\n"
        "/list — kutilayotgan mavzular ro'yxati\n"
        "/del <id> — mavzuni jadvaldan o'chirish\n"
        "/now <mavzu> — bitta mavzuni hozir kanalga yuborish"
    )


@dp.message(Command("list"))
async def cmd_list(message: Message):
    if not _is_authorized(message):
        return

    telegram_channel.init_schedule_db()
    rows = telegram_channel.get_pending_topics()
    if not rows:
        await message.answer("Hozircha kutilayotgan rejalashtirilgan matematika mavzulari yo'q.")
        return

    lines = ["Kutilayotgan matematika mavzulari:\n"]
    for item_id, run_at, topic in rows:
        lines.append(f"#{item_id} | {run_at} — {topic}")
    await message.answer("\n".join(lines))


@dp.message(Command("del"))
async def cmd_del(message: Message):
    if not _is_authorized(message):
        return

    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip().isdigit():
        await message.answer("Namuna: /del 3")
        return

    item_id = int(parts[1].strip())
    ok = telegram_channel.delete_scheduled_topic(item_id)
    if ok:
        await message.answer(f"#{item_id} - mavzu jadvaldan o'chirildi.")
    else:
        await message.answer(f"#{item_id} - raqamli kutilayotgan mavzu topilmadi.")


@dp.message(Command("now"))
async def cmd_now(message: Message):
    if not _is_authorized(message):
        return

    parts = (message.text or "").split(maxsplit=1)
    topic = parts[1].strip() if len(parts) > 1 else ""
    if not topic:
        await message.answer("Namuna: /now Kvadrat tenglamalar")
        return

    await message.answer(f"«{topic}» mavzusi tayyorlanib, kanalga yuborilmoqda...")
    try:
        await telegram_channel.publish_post(topic=topic)
        await message.answer("Kanalga muvaffaqiyatli yuborildi.")
    except Exception as e:
        await message.answer(f"Yuborishda xatolik: {e}")


@dp.message(F.text)
async def on_direct(message: Message):
    if not _is_authorized(message):
        await message.answer("Kechirasiz, bu bot faqat egasi uchun ishlaydi.")
        return

    text = (message.text or "").strip()
    if not text:
        return

    # Agar matn jadval formatida (YYYY-MM-DD HH:MM | Mavzu) bo'lsa, bazaga saqlaymiz
    try:
        items = parse_schedule_lines(text)
    except ValueError:
        await message.answer(
            "Sana yoki vaqt noto'g'ri kiritilgan. Namuna:\n"
            "2026-12-06 18:00 | Logarifmlar va uning xossalari"
        )
        return

    if items:
        telegram_channel.init_schedule_db()
        for run_at, topic in items:
            telegram_channel.add_scheduled_topic(run_at, topic)

        added_list = "\n".join([f"• {dt} — {tp}" for dt, tp in items])
        await message.answer(
            f"{len(items)} ta matematika mavzusi rejaga qo'shildi:\n\n{added_list}\n\n"
            "Vaqti kelganda qo'shimcha ruxsatsiz kanalga yuboriladi."
        )
        return

    # Aks holda oddiy suhbat / savol / kod sifatida AI ga yuboramiz
    try:
        reply = await _answer(message.chat.id, text)
        for chunk_start in range(0, len(reply), 4000):
            await message.answer(reply[chunk_start : chunk_start + 4000])
    except Exception as e:
        await message.answer(f"Xatolik yuz berdi: {e}")


async def run_polling():
    telegram_channel.init_schedule_db()
    bot = _get_bot()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(run_polling())
