import asyncio
import re
from datetime import datetime

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.types import Message

import brain
import owner_agent
import plan_store
import store
import telegram_channel
from config import settings

dp = Dispatcher()
_bot_instance: Bot | None = None

# AI ustoz bilan suhbatda ishlata oladigan vositalar: save_month_plan, show_plan, cancel_post, ...
OWNER_TOOLS = {fn.__name__: fn for fn in owner_agent.TOOLS}

SCHEDULE_PATTERN = re.compile(
    r"^\s*(\d{4}-\d{2}-\d{2})\s+(\d{2}:\d{2})\s*[|\-–]\s*(.+?)\s*$"
)


def _get_bot() -> Bot:
    global _bot_instance
    if _bot_instance is None:
        _bot_instance = Bot(token=settings.bot_token)
    return _bot_instance


def _owner_id() -> int | None:
    value = getattr(settings, "owner_id", None)
    return int(value) if value else None


def _is_authorized(message: Message) -> bool:
    """OWNER_ID berilmagan bo'lsa, hech kimga ruxsat yo'q (xavfsizlik uchun)."""
    oid = _owner_id()
    if oid is None:
        return False
    user_id = message.from_user.id if message.from_user else None
    return user_id == oid


async def _deny(message: Message) -> None:
    if _owner_id() is None:
        uid = message.from_user.id if message.from_user else "noma'lum"
        await message.answer(
            "Bot hali sozlanmagan.\n"
            f"Sizning Telegram ID: {uid}\n"
            "Shuni .env fayliga OWNER_ID=... qilib yozing va botni qayta ishga tushiring."
        )
    else:
        await message.answer("Kechirasiz, bu bot faqat egasi uchun ishlaydi.")


def parse_schedule_lines(text: str) -> list[dict]:
    """'YYYY-MM-DD HH:MM | Mavzu' qatorlaridan reja elementlarini ajratadi."""
    result: list[dict] = []
    for raw_line in (text or "").strip().splitlines():
        line = raw_line.strip()
        if not line:
            continue
        match = SCHEDULE_PATTERN.match(line)
        if not match:
            continue
        date_s, time_s, topic = match.groups()
        datetime.strptime(f"{date_s} {time_s}", "%Y-%m-%d %H:%M")  # noto'g'ri sana bo'lsa ValueError
        result.append({"date": date_s, "time": time_s, "topic": topic, "count": 5, "level": "o'rta"})
    return result


def _is_schedule_text(text: str) -> bool:
    """Matnning barcha bo'sh bo'lmagan qatorlari reja formatida bo'lsagina True."""
    lines = [ln for ln in (text or "").splitlines() if ln.strip()]
    return bool(lines) and all(SCHEDULE_PATTERN.match(ln) for ln in lines)


def _store_message(chat_id: int, role: str, content: str) -> None:
    if hasattr(store, "append_message"):
        store.append_message(chat_id, role, content)
    elif hasattr(store, "add_message"):
        store.add_message(chat_id, role, content)


async def _answer(chat_id: int, user_text: str) -> str:
    _store_message(chat_id, "user", user_text)
    history = store.history(chat_id) if hasattr(store, "history") else [{"role": "user", "content": user_text}]
    reply = await brain.chat_with_owner(history, tools=OWNER_TOOLS)
    _store_message(chat_id, "assistant", reply)
    return reply


@dp.message(CommandStart())
async def cmd_start(message: Message):
    if not _is_authorized(message):
        await _deny(message)
        return

    await message.answer(
        "Assalomu alaykum, domla! Matematika AI agenti tayyor.\n\n"
        "1 oylik rejani oddiy matn bilan yozing, masalan:\n"
        "\"Dekabr: 6-dekabr chiziqli tenglamalar 5 ta oson, 9-dekabr kvadrat tenglamalar "
        "10 ta o'rta, 13-dekabr nazorat ishi 15 ta qiyin\"\n"
        "Men o'zim jadvalga aylantiraman va vaqti kelganda ruxsatsiz kanalga joylayman.\n\n"
        "Yoki aniq format (tezroq):\n"
        "2026-12-06 18:00 | Kvadrat tenglamalar va Viyet teoremasi\n"
        "2026-12-08 18:30 | Arifmetik va geometrik progressiya\n\n"
        "Buyruqlar:\n"
        "/list — kutilayotgan postlar\n"
        "/del <id> — postni jadvaldan o'chirish\n"
        "/now <mavzu> — mavzuni hozir kanalga yuborish"
    )


@dp.message(Command("list"))
async def cmd_list(message: Message):
    if not _is_authorized(message):
        await _deny(message)
        return

    items = plan_store.list_items(only_pending=True)
    if not items:
        await message.answer("Hozircha kutilayotgan postlar yo'q.")
        return

    lines = ["Kutilayotgan postlar:\n"]
    for i in items:
        lines.append(f"#{i['id']} | {i['date']} {i['time']} | {i['topic']} | {i['count']} ta, {i['level']}")
    await message.answer("\n".join(lines)[:4000])


@dp.message(Command("del"))
async def cmd_del(message: Message):
    if not _is_authorized(message):
        await _deny(message)
        return

    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip():
        await message.answer("Namuna: /del a1b2c3  (id ni /list dan oling)")
        return

    item_id = parts[1].strip().lstrip("#")
    if plan_store.set_status(item_id, "cancelled"):
        await message.answer(f"#{item_id} jadvaldan o'chirildi.")
    else:
        await message.answer(f"#{item_id} topilmadi.")


@dp.message(Command("now"))
async def cmd_now(message: Message):
    if not _is_authorized(message):
        await _deny(message)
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
        await _deny(message)
        return

    text = (message.text or "").strip()
    if not text:
        return

    # 1) Aniq format: "YYYY-MM-DD HH:MM | Mavzu" qatorlari AI siz saqlanadi
    if _is_schedule_text(text):
        try:
            items = plan_store.add_items(parse_schedule_lines(text))
        except ValueError:
            await message.answer(
                "Sana yoki vaqt noto'g'ri kiritilgan. Namuna:\n"
                "2026-12-06 18:00 | Logarifmlar va uning xossalari"
            )
            return
        added = "\n".join(f"• {i['date']} {i['time']} — {i['topic']}" for i in items)
        await message.answer(
            f"{len(items)} ta post rejaga qo'shildi:\n\n{added}\n\n"
            "Vaqti kelganda ruxsatsiz kanalga yuboriladi. "
            "Masalalar soni 5 ta, qiyinlik o'rta qilib qo'yildi."
        )
        return

    # 2) Qolgan hamma narsa: AI (erkin matnli reja, savol, suhbat). Reja vositalari ulangan.
    try:
        reply = await _answer(message.chat.id, text)
        for start in range(0, len(reply), 4000):
            await message.answer(reply[start : start + 4000])
    except Exception as e:
        await message.answer(f"Xatolik yuz berdi: {e}")


async def run_polling():
    bot = _get_bot()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(run_polling())
