import inspect
from google.genai import types


def _safe_gemini_model(model_name: str | None) -> str:
    name = (model_name or "").strip()
    if name.startswith("models/"):
        name = name.removeprefix("models/")
    if not name or name == "gemini-2.5-flash":
        return "gemini-3.5-flash-lite"
    return name


def _build_contents(history: list[dict]) -> list[types.Content]:
    contents: list[types.Content] = []
    for item in history[-20:]:
        text = (item.get("content") or "").strip()
        if not text:
            continue
        role = "model" if item.get("role") == "assistant" else "user"
        contents.append(
            types.Content(
                role=role,
                parts=[types.Part.from_text(text=text)],
            )
        )
    return contents


async def chat_with_owner(history: list[dict], tools: dict | None = None) -> str:
    """
    Loyiha egasi bilan erkin muloqot qiladi va matematika bo'yicha post, misol, test
    hamda rejalashtirish vazifalarida tegishli tool'larni chaqiradi.
    """
    system = (
        "Sen loyiha egasining shaxsiy AI yordamchisi va matematika o'qituvchisi-dasturlash sherigisan. "
        "Javoblarni har doim o'zbek tilida, aniq va tushunarli yoz. "
        "Matematika materiallarida formulalarni o'qishga qulay (Unicode belgilar bilan: x², √, π, ≥, ≤, ≠, →) yoz. "
        "Qoidalar:\n"
        "1. Salomlashsa ('salom', 'qalaysan', 'assalomu alaykum' va h.k.), samimiy salomlashib, qanday yordam kerakligini so'ra.\n"
        "2. Kod, xato tuzatish yoki matematika mavzusi (nazariya, misol, test) so'ralsa, to'liq va tartibli javob ber.\n"
        "3. Oddiy suhbatni o'zboshimchalik bilan kanal postiga aylantirma.\n"
        "4. Aniq buyruq berilsa (masalan: 'kanalga post chiqar', 'mavzuni jadvalga qo'sh', 'reel yasab joyla'), "
        "mavjud tool'lardan foydalan va bajarilgan ish natijasini ayt."
    )

    if getattr(settings, "ai_provider", "gemini") == "gemini":
        contents = _build_contents(history)
        if not contents:
            return "Assalomu alaykum! Bugun matematika yoki kod bo‘yicha qanday yordam bera olaman?"

        model_name = _safe_gemini_model(getattr(settings, "gemini_model", None))
        tool_list = list(tools.values()) if tools else None
        gemini_client = _get_gemini()

        for _ in range(5):
            r = await gemini_client.aio.models.generate_content(
                model=model_name,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    tools=tool_list,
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
                model_parts = [
                    types.Part.from_function_call(name=fc.name, args=fc.args or {})
                    for fc in calls
                ]
                contents.append(types.Content(role="model", parts=model_parts))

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
                    types.Part.from_function_response(
                        name=fc.name,
                        response={"result": result_str},
                    )
                )

            contents.append(types.Content(role="user", parts=response_parts))

        return "Vazifa bajarildi."

    return await _ask(system, history[-20:], max_tokens=2500)
