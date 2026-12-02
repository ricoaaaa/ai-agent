async def chat_with_owner(history: list[dict], tools: dict | None = None) -> str:
    """
    Egasi (siz) bilan xuddi Gemini kabi erkin muloqot qiladi:
    - Salomlashsangiz: samimiy javob beradi.
    - Kod yoki savol so'rasangiz: to'liq tushuntiradi va kod yozib beradi.
    - Vazifa buyursangiz (kanalga post, reel): tegishli funksiyani chaqirib bajaradi.
    """
    system = (
        "Sen loyiha egasining shaxsiy AI yordamchisi va dasturlash sherigisan (xuddi Gemini kabi). "
        "Foydalanuvchi bilan tabiiy, samimiy va aqlli muloqot qil. "
        "Qoidalar:\n"
        "1. Agar foydalanuvchi salomlashsa ('salom', 'qalaysan' va h.k.), samimiy salomlashib ('Assalomu alaykum! ...'), qanday yordam kerakligini so'ra.\n"
        "2. Agar kod yozishni, xatoni tuzatishni yoki biror mavzuni tushuntirishni so'rasa, to'liq va aniq kod/javob ber.\n"
        "3. Oddiy suhbatni hech qachon o'zboshimchalik bilan 'kanal postiga' aylantirma.\n"
        "4. Agar foydalanuvchi aniq buyruq bersa (masalan: 'kanalga post chiqar' yoki 'reel yasab joyla'), "
        "mavjud tool'lardan foydalan va natijasini ayt."
    )

    if settings.ai_provider == "gemini":
        from google.genai import types

        contents = [
            types.Content(
                role="model" if m["role"] == "assistant" else "user",
                parts=[types.Part(text=m["content"])],
            )
            for m in history[-20:]
        ]

        tool_list = list(tools.values()) if tools else None

        for _ in range(5):
            r = await _get_gemini().aio.models.generate_content(
                model=settings.gemini_model,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    tools=tool_list,
                    max_output_tokens=4000,
                ),
            )

            calls = r.function_calls or []
            if not calls or not tools:
                return (r.text or "").strip()

            contents.append(r.candidates[0].content)
            parts = []
            for fc in calls:
                fn = tools.get(fc.name)
                try:
                    res = fn(**(fc.args or {})) if fn else f"Noma'lum funksiya: {fc.name}"
                    if hasattr(res, "__await__"):
                        res = await res
                    out_str = str(res)
                except Exception as e:
                    out_str = f"Xatolik: {e}"

                parts.append(
                    types.Part.from_function_response(
                        name=fc.name,
                        response={"result": out_str},
                    )
                )
            contents.append(types.Content(role="user", parts=parts))

        return "Vazifa bajarildi."

    return await _ask(system, history[-20:], max_tokens=2500)
