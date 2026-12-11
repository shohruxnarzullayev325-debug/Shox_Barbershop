import asyncio
import logging
from datetime import date
from typing import Any, Dict, Optional

import httpx

from config import settings
import database as db

logger = logging.getLogger("barbershop.bot")

STATUS_LABELS = {
    "pending": "⏳ Tasdiqlanishini kutmoqda",
    "confirmed": "✅ Tasdiqlangan",
    "completed": "✔️ Bajarilgan",
    "cancelled": "❌ Bekor qilingan",
}


def format_price(amount: int) -> str:
    return f"{amount:,}".replace(",", " ") + " so'm"


class TelegramBotService:
    """Render.com da Webhook (24/7) va lokalda Polling rejimida ishlaydigan Telegram Bot."""

    def __init__(self) -> None:
        self.token = settings.bot_token
        self.base_url = f"https://api.telegram.org/bot{self.token}" if self.token else ""
        self._client: Optional[httpx.AsyncClient] = None
        self._polling_task: Optional[asyncio.Task] = None
        self._running = False
        self.mode = "disabled"

    @property
    def enabled(self) -> bool:
        return bool(self.token)

    async def start(self) -> None:
        if not self.enabled:
            logger.warning("BOT_TOKEN kiritilmagan — Telegram bot o'chirilgan rejimda.")
            self.mode = "disabled"
            return

        self._client = httpx.AsyncClient(timeout=20.0)
        self._running = True

        # Bot buyruqlarini o'rnatish
        await self._call_api(
            "setMyCommands",
            {
                "commands": [
                    {"command": "start", "description": "Asosiy menyu"},
                    {"command": "services", "description": "Xizmatlar va narxlar"},
                    {"command": "barbers", "description": "Ustalar ro'yxati"},
                    {"command": "check", "description": "Bronni tekshirish (masalan: /check BR-1001)"},
                    {"command": "today", "description": "Admin: Bugungi navbatlar"},
                    {"command": "pending", "description": "Admin: Kutilayotgan bronlar"},
                    {"command": "stats", "description": "Admin: Statistika"},
                ]
            },
        )

        # Render.com da EXTERNAL_URL mavjud bo'lsa — Webhook o'rnatiladi
        if settings.external_url:
            webhook_url = f"{settings.external_url}/telegram/webhook/{settings.webhook_secret}"
            res = await self._call_api(
                "setWebhook",
                {
                    "url": webhook_url,
                    "drop_pending_updates": False,
                    "allowed_updates": ["message", "callback_query"],
                },
            )
            if res and res.get("ok"):
                self.mode = "webhook"
                logger.info("Telegram Webhook muvaffaqiyatli o'rnatildi: %s", webhook_url)
            else:
                logger.error("Webhook o'rnatishda xatolik: %s", res)
                self.mode = "webhook_error"
        else:
            # Lokal ishga tushirishda polling rejimi
            await self._call_api("deleteWebhook", {"drop_pending_updates": False})
            self.mode = "polling"
            self._polling_task = asyncio.create_task(self._polling_loop())
            logger.info("Telegram Bot lokal Polling rejimida ishga tushdi.")

    async def stop(self) -> None:
        self._running = False
        if self._polling_task:
            self._polling_task.cancel()
            try:
                await self._polling_task
            except asyncio.CancelledError:
                pass
        if self._client:
            await self._client.aclose()

    async def _call_api(self, method: str, payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if not self.enabled or not self._client:
            return None
        try:
            resp = await self._client.post(f"{self.base_url}/{method}", json=payload)
            return resp.json()
        except Exception as exc:
            logger.error("Telegram API xatolik (%s): %s", method, exc)
            return None

    async def send_message(
        self,
        chat_id: str | int,
        text: str,
        reply_markup: Optional[Dict[str, Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        payload: Dict[str, Any] = {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        if reply_markup:
            payload["reply_markup"] = reply_markup
        return await self._call_api("sendMessage", payload)

    async def edit_message_text(
        self,
        chat_id: str | int,
        message_id: int,
        text: str,
        reply_markup: Optional[Dict[str, Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        payload: Dict[str, Any] = {
            "chat_id": chat_id,
            "message_id": message_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        if reply_markup:
            payload["reply_markup"] = reply_markup
        return await self._call_api("editMessageText", payload)

    async def answer_callback(self, callback_query_id: str, text: str = "") -> None:
        await self._call_api(
            "answerCallbackQuery",
            {"callback_query_id": callback_query_id, "text": text, "show_alert": False},
        )

    async def _polling_loop(self) -> None:
        offset = 0
        while self._running:
            try:
                res = await self._call_api(
                    "getUpdates",
                    {"offset": offset, "timeout": 15, "allowed_updates": ["message", "callback_query"]},
                )
                if res and res.get("ok"):
                    for update in res.get("result", []):
                        offset = update["update_id"] + 1
                        await self.handle_update(update)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.error("Polling xatolik: %s", exc)
                await asyncio.sleep(3)

    # ---------- Saytdan bron kelganda adminga yuborish ----------
    def _format_booking_card(self, booking: Dict[str, Any], header: str = "🆕 <b>YANGI ONLAYN BRON!</b>") -> str:
        status_text = STATUS_LABELS.get(booking["status"], booking["status"])
        tg_line = f"\n💬 Telegram: @{booking['telegram_username']}" if booking.get("telegram_username") else ""
        note_line = f"\n📝 Izoh: {booking['notes']}" if booking.get("notes") else ""
        return (
            f"{header}\n\n"
            f"🔖 Kod: <code>{booking['booking_code']}</code>\n"
            f"👤 Mijoz: <b>{booking['customer_name']}</b>\n"
            f"📞 Telefon: <code>{booking['customer_phone']}</code>{tg_line}\n"
            f"✂️ Xizmat: {booking['service_name']} ({format_price(booking['service_price'])})\n"
            f"💈 Usta: {booking['barber_name']}\n"
            f"📅 Sana va vaqt: <b>{booking['booking_date']} | {booking['booking_time']}</b>{note_line}\n\n"
            f"Holat: {status_text}"
        )

    def _admin_keyboard(self, booking_code: str, status: str) -> Dict[str, Any]:
        buttons = []
        if status == "pending":
            buttons.append(
                [
                    {"text": "✅ Tasdiqlash", "callback_data": f"adm:confirmed:{booking_code}"},
                    {"text": "❌ Bekor qilish", "callback_data": f"adm:cancelled:{booking_code}"},
                ]
            )
        elif status == "confirmed":
            buttons.append(
                [
                    {"text": "✔️ Bajarildi", "callback_data": f"adm:completed:{booking_code}"},
                    {"text": "❌ Bekor qilish", "callback_data": f"adm:cancelled:{booking_code}"},
                ]
            )
        return {"inline_keyboard": buttons}

    async def notify_admin_new_booking(self, booking: Dict[str, Any]) -> None:
        if not self.enabled or not settings.admin_chat_id:
            return
        text = self._format_booking_card(booking)
        kb = self._admin_keyboard(booking["booking_code"], booking["status"])
        await self.send_message(settings.admin_chat_id, text, reply_markup=kb)

    async def notify_customer_status_change(self, booking: Dict[str, Any]) -> None:
        chat_id = booking.get("telegram_chat_id")
        if not self.enabled or not chat_id:
            return
        status = booking["status"]
        if status == "confirmed":
            msg = (
                f"✅ <b>Sizning broningiz tasdiqlandi!</b>\n\n"
                f"🔖 Kod: <code>{booking['booking_code']}</code>\n"
                f"✂️ Xizmat: {booking['service_name']}\n"
                f"💈 Usta: {booking['barber_name']}\n"
                f"📅 Sana: <b>{booking['booking_date']} soat {booking['booking_time']}</b>\n\n"
                f"📍 Manzil: {settings.shop_address}\n"
                f"Sizni kutib qolamiz!"
            )
        elif status == "cancelled":
            msg = (
                f"❌ <b>Broningiz bekor qilindi</b>\n\n"
                f"🔖 Kod: <code>{booking['booking_code']}</code>\n"
                f"📅 Sana: {booking['booking_date']} | {booking['booking_time']}\n\n"
                f"Boshqa qulay vaqt tanlash uchun saytimizga tashrif buyuring."
            )
        elif status == "completed":
            msg = (
                f"💈 <b>Tashrifingiz uchun rahmat!</b>\n\n"
                f"🔖 Kod: <code>{booking['booking_code']}</code> bajarildi.\n"
                f"Keyingi safar ham sizni {settings.shop_name} da kutib qolamiz!"
            )
        else:
            return
        await self.send_message(chat_id, msg)

    # ---------- Kiruvchi Telegram xabarlarini qayta ishlash ----------
    def _is_admin(self, chat_id: str | int) -> bool:
        return bool(settings.admin_chat_id) and str(chat_id) == str(settings.admin_chat_id)

    def _main_menu_keyboard(self) -> Dict[str, Any]:
        rows = []
        if settings.external_url:
            rows.append(
                [
                    {
                        "text": "📅 Onlayn navbat olish (Sayt / Mini App)",
                        "web_app": {"url": settings.external_url},
                    }
                ]
            )
        rows.extend(
            [
                [
                    {"text": "✂️ Xizmatlar va narxlar", "callback_data": "menu:services"},
                    {"text": "💈 Ustalar", "callback_data": "menu:barbers"},
                ],
                [
                    {"text": "🔎 Bronni tekshirish", "callback_data": "menu:check_help"},
                    {"text": "📍 Manzil va aloqa", "callback_data": "menu:contact"},
                ],
            ]
        )
        return {"inline_keyboard": rows}

    async def handle_update(self, update: Dict[str, Any]) -> None:
        if "message" in update:
            await self._handle_message(update["message"])
        elif "callback_query" in update:
            await self._handle_callback(update["callback_query"])

    async def _handle_message(self, message: Dict[str, Any]) -> None:
        chat_id = message["chat"]["id"]
        text = (message.get("text") or "").strip()
        if not text:
            return

        # 1) /start yoki deep-link /start booking_BR-1001
        if text.startswith("/start"):
            parts = text.split(maxsplit=1)
            if len(parts) == 2 and parts[1].startswith("booking_"):
                code = parts[1].replace("booking_", "", 1).strip()
                booking = db.link_telegram_chat(code, str(chat_id))
                if booking:
                    card = self._format_booking_card(
                        booking,
                        header="🔔 <b>Broningiz Telegramga muvaffaqiyatli ulandi!</b>",
                    )
                    card += "\n\nAdmin bron holatini o'zgartirishi bilan sizga shu yerda xabar keladi."
                    kb = None
                    if booking["status"] in ("pending", "confirmed"):
                        kb = {
                            "inline_keyboard": [
                                [
                                    {
                                        "text": "❌ Bronni bekor qilish",
                                        "callback_data": f"usr:cancel:{booking['booking_code']}",
                                    }
                                ]
                            ]
                        }
                    await self.send_message(chat_id, card, reply_markup=kb)
                    return

            welcome = (
                f"💈 <b>{settings.shop_name}</b> rasmiy botiga xush kelibsiz!\n\n"
                f"{settings.shop_tagline}.\n"
                f"Quyidagi menyudan kerakli bo'limni tanlang yoki bron kodingizni yuboring (masalan: <code>BR-1001</code>)."
            )
            await self.send_message(chat_id, welcome, reply_markup=self._main_menu_keyboard())
            return

        if text.startswith("/services"):
            await self._send_services(chat_id)
            return

        if text.startswith("/barbers"):
            await self._send_barbers(chat_id)
            return

        if text.startswith("/check"):
            parts = text.split(maxsplit=1)
            if len(parts) < 2:
                await self.send_message(
                    chat_id,
                    "🔎 Bronni tekshirish uchun kodni kiriting.\nMisol: <code>/check BR-1001</code>",
                )
                return
            await self._send_booking_lookup(chat_id, parts[1])
            return

        # Admin buyruqlari
        if text.startswith("/today"):
            if not self._is_admin(chat_id):
                await self.send_message(chat_id, "⛔ Bu buyruq faqat administrator uchun.")
                return
            today_str = date.today().isoformat()
            items = db.get_bookings_by_date(today_str)
            if not items:
                await self.send_message(chat_id, f"📅 Bugun ({today_str}) uchun navbatlar yo'q.")
                return
            lines = [f"📅 <b>Bugungi navbatlar ({today_str}):</b>\n"]
            for b in items:
                lines.append(
                    f"• <b>{b['booking_time']}</b> — {b['customer_name']} ({b['customer_phone']})\n"
                    f"  ✂️ {b['service_name']} | 💈 {b['barber_name']} | <code>{b['booking_code']}</code>\n"
                    f"  {STATUS_LABELS.get(b['status'], b['status'])}"
                )
            await self.send_message(chat_id, "\n".join(lines))
            return

        if text.startswith("/pending"):
            if not self._is_admin(chat_id):
                await self.send_message(chat_id, "⛔ Bu buyruq faqat administrator uchun.")
                return
            items = db.get_pending_bookings()
            if not items:
                await self.send_message(chat_id, "✅ Tasdiqlashni kutayotgan bronlar yo'q.")
                return
            for b in items[:10]:
                await self.send_message(
                    chat_id,
                    self._format_booking_card(b, header="⏳ <b>Kutilayotgan bron</b>"),
                    reply_markup=self._admin_keyboard(b["booking_code"], b["status"]),
                )
            return

        if text.startswith("/stats"):
            if not self._is_admin(chat_id):
                await self.send_message(chat_id, "⛔ Bu buyruq faqat administrator uchun.")
                return
            today_str = date.today().isoformat()
            st = db.get_stats(today_str)
            msg = (
                f"📊 <b>{settings.shop_name} — Statistika</b>\n\n"
                f"📅 Bugungi navbatlar: <b>{st['today_count']}</b>\n"
                f"💰 Bugungi kutilayotgan tushum: <b>{format_price(st['today_revenue'])}</b>\n\n"
                f"📦 Jami bronlar: {st['total']}\n"
                f"⏳ Kutilmoqda: {st['pending']}\n"
                f"✅ Tasdiqlangan: {st['confirmed']}\n"
                f"✔️ Bajarilgan: {st['completed']}"
            )
            await self.send_message(chat_id, msg)
            return

        # Agar mijoz to'g'ridan-to'g'ri BR-1001 deb yozsa
        if text.upper().startswith("BR-"):
            await self._send_booking_lookup(chat_id, text)
            return

        await self.send_message(
            chat_id,
            "Menyudan foydalaning yoki bron kodingizni (masalan: <code>BR-1001</code>) yuboring.",
            reply_markup=self._main_menu_keyboard(),
        )

    async def _handle_callback(self, callback: Dict[str, Any]) -> None:
        cb_id = callback["id"]
        data = callback.get("data", "")
        msg = callback.get("message", {})
        chat_id = msg.get("chat", {}).get("id")
        message_id = msg.get("message_id")

        if not chat_id:
            return

        if data == "menu:services":
            await self.answer_callback(cb_id)
            await self._send_services(chat_id)
        elif data == "menu:barbers":
            await self.answer_callback(cb_id)
            await self._send_barbers(chat_id)
        elif data == "menu:contact":
            await self.answer_callback(cb_id)
            await self.send_message(
                chat_id,
                f"📍 <b>{settings.shop_name}</b>\n\n"
                f"🏢 Manzil: {settings.shop_address}\n"
                f"📞 Telefon: <code>{settings.shop_phone}</code>\n"
                f"🕒 Ish vaqti: {settings.work_hours}",
            )
        elif data == "menu:check_help":
            await self.answer_callback(cb_id)
            await self.send_message(
                chat_id,
                "🔎 Bron holatini ko'rish uchun bron kodingizni yuboring.\nMisol: <code>BR-1001</code>",
            )
        elif data.startswith("adm:"):
            if not self._is_admin(chat_id):
                await self.answer_callback(cb_id, "Faqat admin uchun!")
                return
            _, new_status, code = data.split(":", 2)
            booking = db.update_booking_status(code, new_status)
            if not booking:
                await self.answer_callback(cb_id, "Bron topilmadi.")
                return
            await self.answer_callback(cb_id, f"Holat yangilandi: {STATUS_LABELS.get(new_status, new_status)}")
            updated_text = self._format_booking_card(booking, header="📋 <b>BRON HOLATI YANGILANDI</b>")
            await self.edit_message_text(
                chat_id,
                message_id,
                updated_text,
                reply_markup=self._admin_keyboard(code, new_status),
            )
            await self.notify_customer_status_change(booking)
        elif data.startswith("usr:cancel:"):
            code = data.split(":", 2)[2]
            booking = db.get_booking_by_code(code)
            if not booking or str(booking.get("telegram_chat_id")) != str(chat_id):
                await self.answer_callback(cb_id, "Bron topilmadi yoki ruxsat yo'q.")
                return
            booking = db.update_booking_status(code, "cancelled")
            await self.answer_callback(cb_id, "Broningiz bekor qilindi.")
            if booking:
                await self.edit_message_text(
                    chat_id,
                    message_id,
                    self._format_booking_card(booking, header="❌ <b>Bron bekor qilindi</b>"),
                )
                if settings.admin_chat_id:
                    await self.send_message(
                        settings.admin_chat_id,
                        f"⚠️ Mijoz <b>{booking['customer_name']}</b> o'z bronini (<code>{code}</code> — {booking['booking_date']} {booking['booking_time']}) Telegram bot orqali bekor qildi.",
                    )

    async def _send_services(self, chat_id: int) -> None:
        services = db.get_services()
        lines = ["✂️ <b>Xizmatlar va narxlar:</b>\n"]
        for s in services:
            lines.append(
                f"• <b>{s['name']}</b> — {format_price(s['price'])} ({s['duration_min']} daq.)\n"
                f"  <i>{s['description']}</i>"
            )
        await self.send_message(chat_id, "\n".join(lines), reply_markup=self._main_menu_keyboard())

    async def _send_barbers(self, chat_id: int) -> None:
        barbers = db.get_barbers()
        lines = ["💈 <b>Bizning ustalarimiz:</b>\n"]
        for b in barbers:
            lines.append(
                f"• <b>{b['name']}</b> — {b['role']} (⭐ {b['rating']})\n"
                f"  Tajriba: {b['experience_years']} yil | {b['specialty']}"
            )
        await self.send_message(chat_id, "\n".join(lines), reply_markup=self._main_menu_keyboard())

    async def _send_booking_lookup(self, chat_id: int, code: str) -> None:
        booking = db.get_booking_by_code(code)
        if not booking:
            await self.send_message(chat_id, f"❌ <code>{code}</code> kodi bo'yicha bron topilmadi.")
            return
        # Mijoz chat_id ni bog'lab qo'yish (agar bo'sh bo'lsa)
        if not booking.get("telegram_chat_id"):
            booking = db.link_telegram_chat(booking["booking_code"], str(chat_id)) or booking
        await self.send_message(
            chat_id,
            self._format_booking_card(booking, header="🔎 <b>Bron ma'lumotlari</b>"),
        )


bot_service = TelegramBotService()
