"""AI miya: matematika postlari, testlar va ustoz bilan muloqot (Gemini)."""

import asyncio
import html
import inspect
import json
import random
import re
from pathlib import Path

from google import genai
from google.genai import types

from config import settings

# ---------------------------------------------------------------- umumiy yordamchilar

_client: genai.Client | None = None


def _get_gemini() -> genai.Client:
    global _client
    if _client is None:
        _client = genai.Client(api_key=settings.gemini_api_key)
    return _client


def _safe_gemini_model(model_name: str | None) -> str:
    name = (model_name or "").strip()
    if name.startswith("models/"):
        name = name.removeprefix("models/")
    if not name or name == "gemini-2.5-flash":
        return "gemini-3.5-flash-lite"
    return name


def _chat_model() -> str:
    return _safe_gemini_model(getattr(settings, "gemini_model", None))


def _math_model() -> str:
    """Post va test yozish uchun. .env da GEMINI_MATH_MODEL berilsa, kuchliroq model ishlatiladi."""
    custom = getattr(settings, "gemini_math_model", None)
    return _safe_gemini_model(custom) if custom else _chat_model()


def _business_text() -> str:
    p = Path("business.md")
    return p.read_text("utf-8") if p.exists() else ""


def _build_contents(history: list[dict]) -> list[types.Content]:
    contents: list[types.Content] = []
    for item in history[-20:]:
        text = (item.get("content") or "").strip()
        if not text:
            continue
        role = "model" if item.get("role") == "assistant" else "user"
        contents.append(types.Content(role=role, parts=[types.Part.from_text(text=text)]))
    return contents


async def _ask(system: str, history: list[dict], max_tokens: int = 2500) -> str:
    """Oddiy matnli so'rov (tool'siz)."""
    contents = _build_contents(history)
    if not contents:
        return ""
    r = await _get_gemini().aio.models.generate_content(
        model=_chat_model(),
        contents=contents,
        config=types.GenerateContentConfig(
            system_instruction=system, max_output_tokens=max_tokens, temperature=0.4
        ),
    )
    return (getattr(r, "text", None) or "").strip()


def _parse_json(text: str):
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.S).strip()
    return json.loads(text)


async def _ask_json(prompt: str, system: str, model: str, temperature: float = 0.4, retries: int = 2):
    last_err: Exception | None = None
    for _ in range(retries):
        try:
            r = await _get_gemini().aio.models.generate_content(
                model=model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    response_mime_type="application/json",
                    max_output_tokens=8000,
                    temperature=temperature,
                ),
            )
            return _parse_json(getattr(r, "text", "") or "")
        except Exception as e:  # noto'g'ri JSON yoki tarmoq xatosi: qayta urinamiz
            last_err = e
            await asyncio.sleep(1)
    raise RuntimeError(f"AI javobi o'qilmadi: {last_err!r}")


# ---------------------------------------------------------------- Telegram HTML xavfsizligi

_ALLOWED_TAGS = ("b", "i", "u", "code", "pre")


def safe_html(text: str) -> str:
    """AI matnini Telegram HTML uchun xavfsiz qiladi.
    '<', '>' va '&' belgilari (masalan x < 5) escape qilinadi, faqat <b> <i> <u> <code> <pre> qoladi."""
    text = html.escape(html.unescape(text or ""), quote=False)
    text = re.sub(r"&lt;(/?)(" + "|".join(_ALLOWED_TAGS) + r")&gt;", r"<\1\2>", text)
    for tag in _ALLOWED_TAGS:  # teglar juftlanmagan bo'lsa, hammasini olib tashlaymiz
        if len(re.findall(rf"<{tag}>", text)) != len(re.findall(rf"</{tag}>", text)):
            text = re.sub(rf"</?{tag}>", "", text)
    return text.strip()


def plain(text: str) -> str:
    """Poll matnlari uchun: teglarsiz oddiy matn."""
    return html.unescape(re.sub(r"</?[a-z]+>", "", text or "")).strip()


# ---------------------------------------------------------------- matematika paketi

_HINT_RE = re.compile(r"\((\d+)\s*ta masala/test,\s*qiyinlik:\s*([^)]+)\)\s*$")


def _parse_hint(topic: str | None) -> tuple[str | None, int, str]:
    """math_scheduler yuboradigan 'Mavzu (10 ta masala/test, qiyinlik: o'rta)' matnini ajratadi."""
    if not topic:
        return None, 5, "o'rta"
    m = _HINT_RE.search(topic)
    if m:
        return topic[: m.start()].strip(), int(m.group(1)), m.group(2).strip()
    return topic.strip(), 5, "o'rta"


def _clean_tests(raw_tests) -> list[dict]:
    out = []
    for t in raw_tests or []:
        q = plain(t.get("question", ""))[:300]
        opts = [plain(str(o))[:100] for o in (t.get("options") or []) if str(o).strip()][:4]
        try:
            ci = int(t.get("correct_index", -1))
        except (TypeError, ValueError):
            continue
        if not q or len(opts) < 2 or not (0 <= ci < len(opts)):
            continue
        if len(set(opts)) != len(opts):  # bir xil variantlar bo'lsa, savol yaroqsiz
            continue
        out.append(
            {"question": q, "options": opts, "correct_index": ci,
             "explanation": plain(t.get("explanation", ""))[:200]}
        )
    return out


async def _verify_tests(tests: list[dict]) -> list[dict]:
    """Javoblarni 2-bosqichda mustaqil tekshiradi: to'g'ri javobni ko'rsatmasdan qayta yechtiradi.
    Mos kelmagan savollar tashlab yuboriladi (ruxsatsiz joylanadigan post uchun xavfsizlik)."""
    if not tests:
        return tests
    payload = [{"i": i, "question": t["question"], "options": t["options"]} for i, t in enumerate(tests)]
    prompt = (
        "Quyidagi test savollarining har birini o'zing mustaqil, ehtiyotkorlik bilan yech. "
        "Faqat JSON qaytar: {\"answers\": [{\"i\": 0, \"index\": 2}, ...]}. "
        "index: to'g'ri variantning 0 dan boshlanadigan raqami. Hech bir variant to'g'ri bo'lmasa, index = -1.\n\n"
        + json.dumps(payload, ensure_ascii=False)
    )
    try:
        data = await _ask_json(prompt, "Sen aniq matematik-tekshiruvchisan.", _math_model(), temperature=0.0)
        answers = {int(a["i"]): int(a["index"]) for a in data.get("answers", [])}
    except Exception as e:
        print(f"[ogohlantirish] Javoblarni tekshirish ishlamadi: {e!r}")
        return tests  # tekshiruv o'zi ishlamasa, savollarni saqlab qolamiz
    kept = [t for i, t in enumerate(tests) if answers.get(i) == t["correct_index"]]
    if len(kept) < len(tests):
        print(f"[tekshiruv] {len(tests) - len(kept)} ta shubhali savol olib tashlandi")
    return kept


def _shuffle_options(tests: list[dict]) -> list[dict]:
    """AI to'g'ri javobni ko'pincha bir xil joyga qo'yadi, shuning uchun aralashtiramiz."""
    for t in tests:
        correct = t["options"][t["correct_index"]]
        random.shuffle(t["options"])
        t["correct_index"] = t["options"].index(correct)
    return tests


async def make_math_package(topic: str | None = None, recent_topics: list | None = None) -> dict:
    """Kanal uchun to'plam: mavzu posti, yechimli misollar va quiz testlar.
    topic: 'Kvadrat tenglamalar (10 ta masala/test, qiyinlik: o'rta)' ko'rinishida ham kelishi mumkin."""
    base_topic, count, level = _parse_hint(topic)
    n_tests = max(1, min(count, 10))  # Telegram kanalida ortiqcha spam bo'lmasin
    recent = [str(x) for x in (recent_topics or [])][:15]

    topic_line = (
        f"Mavzu: {base_topic}" if base_topic
        else "Mavzuni o'zing tanla (business.md dagi mavzulardan), lekin bu oxirgi mavzular bo'lmasin: "
             + (", ".join(recent) or "yo'q")
    )
    prompt = f"""{topic_line}
Qiyinlik: {level}
Test savollari soni: {n_tests}

Telegram kanal uchun to'plam tayyorla va FAQAT JSON qaytar:
{{
  "topic": "mavzu nomi",
  "topic_post": "mavzu posti",
  "example_post": "yechimli misollar posti",
  "tests": [
    {{"question": "...", "options": ["...", "...", "...", "..."], "correct_index": 0, "explanation": "..."}}
  ]
}}

Talablar:
- topic_post: sarlavha, 1-2 jumlada qoida, 1-2 oddiy misol. 1500 belgidan oshmasin.
- example_post: {2 if n_tests >= 2 else 1} ta masala to'liq qadam-baqadam yechimi bilan. 2500 belgidan oshmasin.
- tests: aynan {n_tests} ta, har birida 4 variant, bittasi to'g'ri. savol 250 belgigacha,
  variant 90 belgigacha, explanation 180 belgigacha. Variantlar bir-biridan farq qilsin,
  xato variantlar o'quvchilar odatda qiladigan xatolardan olinsin.
- Matnda faqat <b>, <i>, <code> teglarini ishlat. Boshqa HTML ishlatma.
- Formulalar: x², √, π, ≤, ≥, ≠, ×, ÷ kabi oddiy belgilar. LaTeX yozma.
- Har bir javobni yozishdan oldin hisobla va tekshir. Ishonching komil bo'lmagan masalani berma.
- Faqat o'zbek tilida (lotin).
"""
    data = await _ask_json(prompt, _business_text(), _math_model())

    tests = _clean_tests(data.get("tests"))
    tests = await _verify_tests(tests)
    tests = _shuffle_options(tests)

    return {
        "topic": plain(data.get("topic") or base_topic or "Matematika")[:100],
        "topic_post": safe_html(data.get("topic_post", "")),
        "example_post": safe_html(data.get("example_post", "")),
        "tests": tests,
    }


async def make_channel_post(recent_topics: list | None = None, topic_hint: str | None = None) -> dict:
    """Eski kod bilan moslik uchun."""
    pkg = await make_math_package(topic_hint, recent_topics=recent_topics)
    return {"topic": pkg["topic"], "text": pkg["topic_post"]}


# ---------------------------------------------------------------- ustoz bilan muloqot

def _owner_system_prompt() -> str:
    from plan_store import now_local

    now = now_local()
    return (
        "Sen matematika o'qituvchisining shaxsiy AI yordamchisi va kanal agentisan. "
        "Javoblarni o'zbek tilida, aniq va tushunarli yoz. "
        "Formulalarni Unicode belgilar bilan yoz (x², √, π, ≥, ≤, ≠, →).\n"
        f"Bugungi sana: {now:%Y-%m-%d} ({now:%A}). Vaqt zonasi: Asia/Tashkent.\n"
        "Qoidalar:\n"
        "1. Salomlashsa, samimiy salomlashib, qanday yordam kerakligini so'ra.\n"
        "2. Matematika mavzusi, misol yoki kod so'ralsa, to'liq va tartibli javob ber.\n"
        "3. Ustoz oylik reja yuborsa (sanalar, mavzular, masalalar soni), ruxsat so'ramasdan "
        "save_month_plan ni chaqir. plan_json: ro'yxat, har elementi "
        '{"date":"YYYY-MM-DD","time":"HH:MM","topic":"...","count":5,"level":"oson|o\'rta|qiyin"}. '
        "Vaqt aytilmasa 09:00, soni aytilmasa 5, qiyinlik aytilmasa o'rta. "
        "O'tib ketgan oyni keyingi yilga qo'yma, avval ustozdan so'ra. "
        "Saqlagach jadvalni qisqa ko'rsat va belgilangan vaqtlarda o'zing joylashingni ayt.\n"
        "4. Reja noto'g'ri bo'lsa, cancel_post va save_month_plan bilan tuzat. "
        "Rejani ko'rsatish uchun show_plan.\n"
        "5. 'Hozir post chiqar' desa, publish_channel_post.\n"
        "6. Oddiy suhbatni o'zboshimchalik bilan kanal postiga aylantirma."
    )


async def chat_with_owner(history: list[dict], tools: dict | None = None) -> str:
    """Ustoz bilan erkin muloqot; kerak bo'lsa reja va post tool'larini chaqiradi."""
    contents = _build_contents(history)
    if not contents:
        return "Assalomu alaykum! Bugun matematika bo'yicha qanday yordam bera olaman?"

    system = _owner_system_prompt()
    tool_list = list(tools.values()) if tools else None
    client = _get_gemini()

    for _ in range(5):
        r = await client.aio.models.generate_content(
            model=_chat_model(),
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=system,
                tools=tool_list,
                # Tool'larni faqat pastdagi siklimiz chaqirsin, aks holda bir funksiya ikki marta ishlashi mumkin
                automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
                max_output_tokens=4000,
                temperature=0.4,
            ),
        )

        calls = getattr(r, "function_calls", None) or []
        if not calls or not tools:
            text = (getattr(r, "text", None) or "").strip()
            return text or "Javob shakllantirib bo'lmadi, qayta urinib ko'ring."

        candidates = getattr(r, "candidates", None) or []
        if candidates and getattr(candidates[0], "content", None):
            contents.append(candidates[0].content)
        else:
            contents.append(
                types.Content(
                    role="model",
                    parts=[types.Part.from_function_call(name=fc.name, args=fc.args or {}) for fc in calls],
                )
            )

        response_parts: list[types.Part] = []
        for fc in calls:
            fn = tools.get(fc.name)
            try:
                if not callable(fn):
                    result_str = f"Noma'lum funksiya: {fc.name}"
                else:
                    res = fn(**(fc.args or {}))
                    if inspect.isawaitable(res):
                        res = await res
                    result_str = str(res)
            except Exception as e:
                result_str = f"Xatolik ({fc.name}): {e}"
            response_parts.append(
                types.Part.from_function_response(name=fc.name, response={"result": result_str})
            )
        contents.append(types.Content(role="user", parts=response_parts))

    return "Vazifa bajarildi."
