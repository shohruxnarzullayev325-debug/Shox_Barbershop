# SHOH BARBERSHOP — Veb-sayt + Telegram Bot + Render.com (24/7)

Barbershop uchun to'liq tayyor, zamonaviy **veb-sayt** va **Telegram Bot** integratsiyasi. Sayt ham, Telegram bot ham bitta **FastAPI** serverida ishlaydi va **Render.com** da Webhook orqali 24/7 uzluksiz faoliyat yuritadi.

## Loyiha imkoniyatlari

### 1. Barbershop Veb-sayti
- **Zamonaviy Dark & Gold dizayn** (telefon va kompyuter ekranlariga to'liq mos).
- **Xizmatlar va Ustalar katalogi** — ma'lumotlar bazasidan dinamik yuklanadi.
- **Jonli onlayn navbat (Real-time Booking)** — band qilingan soatlar avtomatik yopiladi, dublikat bronlarning oldi olinadi.
- **Bron holatini tekshirish** — mijoz bron kodi (`BR-1001`) yoki telefon raqami orqali navbati holatini ko'ra oladi.

### 2. Telegram Bot integratsiyasi
- **Yangi bron haqida adminga tezkor xabar**: Saytdan navbat olinishi bilan Telegram bot administratorga barcha ma'lumotlarni va inline tugmalarni (`✅ Tasdiqlash`, `❌ Bekor qilish`, `✔️ Bajarildi`) yuboradi.
- **Mijozni Telegramga bog'lash (Deep-link)**: Bron qilgandan so'ng mijoz `Telegram Botda kuzatish` tugmasini bosadi va admin bronni tasdiqlasa yoki bekor qilsa, mijozga **avtomatik Telegram xabarnoma** boradi.
- **Telegram Mini App tugmasi**: Bot menyusidan to'g'ridan-to'g'ri saytni Telegram ichida ochish mumkin.
- **Admin buyruqlari**: `/today` (bugungi navbatlar), `/pending` (kutilayotgan bronlar), `/stats` (kunlik va umumiy statistika).

### 3. Render.com da 24/7 uzluksiz ishlash arxitekturasi
- **Webhook rejimi**: Render.com da `RENDER_EXTERNAL_URL` avtomatik aniqlanadi va bot Webhook orqali ishlaydi (alohida pullik Background Worker kerak emas).
- **Lokal Polling rejimi**: O'z kompyuteringizda sinab ko'rganingizda `PUBLIC_URL` bo'sh bo'lsa, bot avtomatik Polling rejimida ishlaydi.
- **`/health` endpoint + Keep-Alive**: Render health-check va UptimeRobot monitoringi uchun tayyor.

---

## Loyiha tuzilishi

```text
barbershop_project/
├── main.py              # FastAPI server, REST API, Webhook endpoint, Keep-Alive
├── bot.py               # Telegram Bot (Webhook + Polling, admin & mijoz funksiyalari)
├── database.py          # SQLite ma'lumotlar bazasi va bronlar logikasi
├── config.py            # Muhit o'zgaruvchilari (.env)
├── render.yaml          # Render.com Blueprint konfiguratsiyasi
├── requirements.txt     # Python kutubxonalari
├── .env.example         # Sozlamalar namunasi
├── static/
│   ├── index.html       # Veb-sayt sahifasi
│   ├── style.css        # Responsive Dark & Gold dizayn
│   └── app.js           # Onlayn navbat va API integratsiyasi
└── tests/
    └── test_app.py      # Avtomatik testlar
```

---

## 1-qadam: Telegram Bot yaratish

1. Telegramda **[@BotFather](https://t.me/BotFather)** ga kiring va `/newbot` buyrug'ini yuboring.
2. Bot nomini va username ini kiriting (masalan: `shoh_barbershop_bot`).
3. Olingan **`BOT_TOKEN`** ni saqlab qo'ying.
4. O'zingizning (adminning) Telegram ID raqamingizni bilish uchun **[@userinfobot](https://t.me/userinfobot)** ga `/start` yuboring va **`Id`** raqamini (`ADMIN_CHAT_ID`) saqlab oling.

---

## 2-qadam: Lokal kompyuterda sinab ko'rish

```bash
python -m venv venv
# Windows:
venv\Scripts\activate
# macOS / Linux:
source venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
```

`.env` faylini ochib `BOT_TOKEN`, `BOT_USERNAME` va `ADMIN_CHAT_ID` qiymatlarini kiriting, so'ng serverni ishga tushiring:

```bash
uvicorn main:app --reload
```

Brauzerda `http://127.0.0.1:8000` ni oching. API hujjatlari `http://127.0.0.1:8000/docs` manzilida ko'rinadi.

---

## 3-qadam: Render.com ga joylash (Deploy)

1. Loyihani **GitHub** dagi yangi repozitoriyga yuklang.
2. [Render.com](https://render.com) ga kiring -> **New +** -> **Blueprint** (yoki **Web Service**) ni tanlang va GitHub repozitoriyingizni ulang.
3. Agar **Web Service** ni qo'lda yaratayotgan bo'lsangiz:
   - **Runtime**: `Python 3`
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `uvicorn main:app --host 0.0.0.0 --port $PORT`
   - **Health Check Path**: `/health`
4. **Environment Variables** bo'limiga quyidagilarni kiriting:
   - `BOT_TOKEN` — BotFather tokeni
   - `BOT_USERNAME` — Bot username (`@` belgisiz)
   - `ADMIN_CHAT_ID` — Admin Telegram ID raqami
   - `WEBHOOK_SECRET` — Istalgan uzun tasodifiy kalit (masalan: `shoh-secret-2026-xyz`)
   - `SHOP_NAME`, `SHOP_PHONE`, `SHOP_ADDRESS` — Barbershop ma'lumotlaringiz
5. **Deploy** tugmasini bosing. Render avtomatik HTTPS havola beradi (masalan: `https://barbershop-telegram-app.onrender.com`) va server yoqilishi bilan Telegram Webhook avtomatik ulanadi!

---

## 4-qadam: Render Free rejada bot 24/7 uzluksiz ishlashi uchun

Render Free rejasi 15 daqiqa so'rov kelmasa serverni uyqu rejimiga o'tkazadi. Bot va sayt **hech qachon uxlab qolmasligi** uchun quyidagi bepul usulni yoqing:

1. [UptimeRobot.com](https://uptimerobot.com) (yoki [cron-job.org](https://cron-job.org)) da bepul akkaunt oching.
2. **Add New Monitor** -> **HTTP(s)** ni tanlang.
3. **URL** ga Render havolangizning health manzilini yozing:
   `https://<sizning-loyihangiz>.onrender.com/health`
4. **Monitoring Interval**: `5 minutes` qilib belgilang va saqlang.

Shundan so'ng serveringiz har 5 daqiqada ping olib turadi, Telegram Webhook esa 24/7 to'xtovsiz va kechikishsiz ishlaydi.

> **Eslatma (Ma'lumotlar saqlanishi):** Render Free rejada konteyner qayta yuklanganda lokal SQLite fayli tozalanishi mumkin. Doimiy ishlab chiqarish (production) uchun Render **Persistent Disk** ulang (`DATABASE_PATH=/var/data/barbershop.db`) yoki bepul PostgreSQL (Neon / Supabase / Render Postgres) ga o'tkazish tavsiya etiladi.
