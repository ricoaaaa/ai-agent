# Ijtimoiy tarmoq AI agenti

Claude yordamida: Telegram kanalga post chiqaradi, Telegram'da yozganlarga javob beradi,
Instagram'ga o'zi yasagan reels joylaydi.

## 1. O'rnatish

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
sudo apt install ffmpeg fonts-dejavu      # Mac: brew install ffmpeg
cp .env.example .env                       # va to'ldiring
```

`business.md` faylini o'z biznesingiz bo'yicha to'ldiring: agent hamma narsani shundan oladi.

## 2. Kalitlar qayerdan olinadi

- **ANTHROPIC_API_KEY**: console.anthropic.com
- **TELEGRAM_BOT_TOKEN**: Telegram'da @BotFather -> /newbot
- **TELEGRAM_CHANNEL_ID**: kanalingiz @username'i. Botni kanalga admin qiling (post yuborish huquqi bilan)
- **OWNER_TELEGRAM_ID**: @userinfobot ga yozing
- **Telegram profilingizdan javob**: Telegram Premium kerak. Settings -> Telegram Business -> Chatbots -> botingizni qo'shing
- **Instagram**: akkaunt Business/Creator va Facebook Page'ga ulangan bo'lsin. developers.facebook.com'da app oching,
  `instagram_business_content_publish` ruxsati bilan token oling. IG_USER_ID va IG_ACCESS_TOKEN'ni .env'ga yozing
- **PUBLIC_BASE_URL**: Instagram videoni ochiq https manzildan yuklab oladi, shuning uchun server internetda bo'lishi kerak
  (VPS + domen, yoki sinov uchun `cloudflared tunnel --url http://localhost:8080`)

## 3. Sinov (DRY_RUN=true holatida hech narsa chiqmaydi)

```bash
python main.py channel     # post matni konsolga chiqadi
python main.py reel        # media/ papkasida video paydo bo'ladi
```

Natija yoqsa, `.env`da `DRY_RUN=false` qiling va `python main.py` bilan ishga tushiring.
Server 24/7 ishlashi uchun VPS'da `systemd` yoki `docker` ishlating.

## 4. Muhim

- Telegram javoblarida egasi chatga o'zi yozsa, bot `PAUSE_HOURS_AFTER_OWNER_REPLY` soat jim turadi.
- Birinchi kunlarda postlarni ko'zdan kechirib turing, kerak bo'lsa `business.md`dagi qoidalarni aniqlashtiring.
- Instagram'da oddiy akkaunt parolidan foydalanadigan noofitsial kutubxonalar akkauntni bloklatishi mumkin, shuning uchun rasmiy API ishlatilgan.
