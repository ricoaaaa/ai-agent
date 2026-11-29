"""Claude bilan ishlash: post matni, reel ssenariysi, suhbat javobi."""
import json
import re

from anthropic import AsyncAnthropic

from config import business_info, settings

client = AsyncAnthropic(api_key=settings.anthropic_api_key)


def _system(extra: str) -> str:
    return f"{extra}\n\n--- BIZNES HAQIDA MA'LUMOT ---\n{business_info()}"


async def _ask(system: str, messages: list[dict], max_tokens: int = 1200) -> str:
    r = await client.messages.create(
        model=settings.model,
        max_tokens=max_tokens,
        system=system,
        messages=messages,
    )
    return "".join(b.text for b in r.content if b.type == "text").strip()


def _avoid(topics: list[str]) -> str:
    if not topics:
        return ""
    return "Quyidagi mavzular yaqinda ishlatilgan, takrorlama:\n- " + "\n- ".join(topics)


def _json(text: str) -> dict:
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    return json.loads(text)


async def make_channel_post(recent: list[str]) -> dict:
    """Qaytaradi: {"topic": str, "text": str}. Matn Telegram HTML formatida."""
    system = _system(
        "Sen Telegram kanal muharririsan. Biznes ma'lumotiga mos, qiziqarli, qisqa post yoz "
        "(500-900 belgi). Telegram HTML teglaridan foydalan (<b>, <i>), boshqa teg ishlatma. "
        "Boshida e'tiborni tortadigan jumla, oxirida kichik chaqiriq bo'lsin. "
        "Faqat JSON qaytar: {\"topic\": \"qisqa mavzu\", \"text\": \"post matni\"}."
    )
    out = await _ask(system, [{"role": "user", "content": "Yangi post yoz.\n" + _avoid(recent)}])
    return _json(out)


async def make_reel_plan(recent: list[str]) -> dict:
    """Qaytaradi: {"topic","slides":[str],"caption","hashtags":[str]}."""
    system = _system(
        "Sen Instagram Reels ssenaristisan. 15-25 soniyalik matnli video uchun 5-7 ta slayd yoz: "
        "1-slayd kuchli hook, oxirgisi chaqiriq (obuna bo'ling / yozing). "
        "Har slayd 12 so'zdan oshmasin. Caption 1-3 jumla. 5-8 ta hashtag. "
        "Faqat JSON qaytar: {\"topic\":\"...\",\"slides\":[\"...\"],\"caption\":\"...\",\"hashtags\":[\"#...\"]}."
    )
    out = await _ask(system, [{"role": "user", "content": "Yangi reel yarat.\n" + _avoid(recent)}])
    return _json(out)


async def make_reply(history: list[dict]) -> str:
    """history: [{"role": "user"|"assistant", "content": str}], oxirgisi user."""
    system = _system(
        "Sen egasining nomidan Telegram'da yozganlarga javob beruvchi yordamchisan. "
        "Qisqa (1-4 jumla), samimiy va aniq yoz. Ma'lumot yetmasa, o'ylab topma: "
        "egasi tez orada javob berishini ayt. Odamning tilida javob ber."
    )
    return await _ask(system, history, max_tokens=500)
