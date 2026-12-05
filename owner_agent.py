import inspect
import json

from google import genai
from google.genai import types

import plan_store
import telegram_channel
from config import settings

client = genai.Client(api_key=settings.gemini_api_key)

SYSTEM_PROMPT = """
Sen matematika o'qituvchisining shaxsiy yordamchisi va Telegram kanal agentisan.
Bugungi sana: {today} ({weekday}). Vaqt zonasi: Asia/Tashkent.

Funksiyalaring:
- save_month_plan: ustoz yuborgan oylik rejani yoki bitta/bir nechta mavzu rejasini saqlaydi.
- show_plan: saqlangan reja va holatlarni ko'rsatadi.
- cancel_post: bitta rejalashtirilgan postni bekor qiladi.
- publish_channel_post: kanalga hozir post chiqaradi (ixtiyoriy mavzu bilan).
- get_system_status: tizim holati.

QOIDALAR:
1. Ustoz reja yuborsa (sanalar, mavzular, masalalar soni), uni o'zing tahlil qilib
   save_month_plan ga JSON qilib ber. Ruxsat so'rama, darhol saqla.
2. Har element: {{"date": "YYYY-MM-DD", "time": "HH:MM", "topic": "...", "count": 5, "level": "oson|o'rta|qiyin"}}.
3. Agar ustoz sana/vaqt aytmasdan shunchaki bitta mavzu yozsa (masalan: "Logarifmlar" yoki
   "Kvadrat tenglamalar"), mavzuni o'zgartirma: bugungi sana ({today}) va 09:00 bilan
   save_month_plan orqali saqla yoki ustoz "hozir tashla/chiqar" desa publish_channel_post(topic=...) chaqir.
4. "6-dekabr" kabi sanalarni bugungi sanaga qarab to'g'ri yilga o'tkaz. O'tib ketgan oyni keyingi yilga qo'yma, avval so'ra.
5. Vaqt aytilmasa 09:00, soni aytilmasa 5, qiyinlik aytilmasa "o'rta" ishlat.
6. Saqlagach, jadvalni qisqa ro'yxat qilib ko'rsat va "Belgilangan vaqtlarda o'zim joylayman" de.
   Xato bo'lsa ustoz tuzatadi: cancel_post va qayta save_month_plan bilan tuzat.
7. Faqat sana ham, mavzu ham umuman yo'q bo'lsagina ustozdan so'ra. Hech qachon ustoz aytmagan
   boshqa mavzuni o'zboshimchalik bilan qo'yma.
"""


async def save_month_plan(plan_json: str) -> str:
    """Oylik rejani saqlaydi. plan_json: elementlar ro'yxati (JSON matn),
    har biri date (YYYY-MM-DD), time (HH:MM), topic, count, level maydonlariga ega."""
    try:
        raw = json.loads(plan_json)
        items = raw if isinstance(raw, list) else [raw]
        added = plan_store.add_items(items)
    except Exception as e:
        return f"Xatolik: reja saqlanmadi ({e})"
    lines = [
        f"{i['id']} | {i['date']} {i['time']} | {i['topic']} | {i['count']} ta | {i['level']}"
        for i in added
    ]
    return f"{len(added)} ta post saqlandi:\n" + "\n".join(lines)


def show_plan() -> str:
    """Barcha rejalashtirilgan postlar va ularning holatini qaytaradi."""
    items = plan_store.list_items()
    if not items:
        return "Reja bo'sh."
    return "\n".join(
        f"{i['id']} | {i['date']} {i['time']} | {i['topic']} | {i['count']} ta | {i['status']}"
        for i in items
    )


def cancel_post(post_id: str) -> str:
    """Rejadagi bitta postni id bo'yicha bekor qiladi."""
    return "Bekor qilindi." if plan_store.set_status(post_id, "cancelled") else "Bunday id topilmadi."


async def publish_channel_post(topic: str | None = None) -> str:
    """Kanalga hozir bitta post chiqaradi. Agar mavzu berilsa, shu mavzu bo'yicha chiqaradi."""
    try:
        sig = inspect.signature(telegram_channel.publish_post)
        if topic and "topic" in sig.parameters:
            await telegram_channel.publish_post(topic=topic)
        elif topic and len(sig.parameters) >= 1:
            await telegram_channel.publish_post(topic)
        else:
            await telegram_channel.publish_post()
        return "Muvaffaqiyatli: kanalga post chiqarildi."
    except Exception as e:
        return f"Xatolik yuz berdi: {e}"


def get_system_status() -> dict:
    """Tizim holati."""
    return {
        "dry_run": settings.dry_run,
        "timezone": str(settings.timezone),
        "pending_posts": len(plan_store.list_items(only_pending=True)),
    }


TOOL_MAP = {
    "save_month_plan": save_month_plan,
    "show_plan": show_plan,
    "cancel_post": cancel_post,
    "publish_channel_post": publish_channel_post,
    "get_system_status": get_system_status,
}

TOOLS = list(TOOL_MAP.values())


async def _call_tool(name: str, args: dict | None) -> object:
    fn = TOOL_MAP.get(name)
    if not fn:
        return f"Noma'lum funksiya: {name}"
    kwargs = args or {}
    result = fn(**kwargs)
    if inspect.isawaitable(result):
        return await result
    return result


async def ask(history: list[dict]) -> str:
    contents: list[types.Content] = []
    for msg in history[-15:]:
        role = "model" if msg["role"] == "assistant" else "user"
        contents.append(types.Content(role=role, parts=[types.Part.from_text(text=msg["content"])]))

    now = plan_store.now_local()
    system = SYSTEM_PROMPT.format(today=now.strftime("%Y-%m-%d"), weekday=now.strftime("%A"))
    config = types.GenerateContentConfig(
        system_instruction=system,
        tools=TOOLS,
        temperature=0.2,
    )

    for _ in range(5):
        response = await client.aio.models.generate_content(
            model="gemini-2.5-flash",
            contents=contents,
            config=config,
        )

        function_calls = response.function_calls or []
        if not function_calls:
            return response.text or "Vazifa bajarildi."

        if response.candidates and response.candidates[0].content:
            contents.append(response.candidates[0].content)

        response_parts: list[types.Part] = []
        for fc in function_calls:
            tool_result = await _call_tool(fc.name, dict(fc.args or {}))
            payload = tool_result if isinstance(tool_result, dict) else {"result": tool_result}
            response_parts.append(
                types.Part.from_function_response(
                    name=fc.name,
                    response=payload,
                )
            )

        contents.append(types.Content(role="user", parts=response_parts))

    return "Vazifa bajarildi."
