import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    # Barbershop branding (o'zingiznikiga moslab o'zgartiring)
    shop_name: str = os.getenv("SHOP_NAME", "SHOH BARBERSHOP")
    shop_tagline: str = os.getenv(
        "SHOP_TAGLINE",
        "Klassik an'ana va zamonaviy uslub uyg'unligi",
    )
    shop_phone: str = os.getenv("SHOP_PHONE", "+998 90 000 00 00")
    shop_address: str = os.getenv(
        "SHOP_ADDRESS",
        "[Manzilingizni kiriting, masalan: Toshkent sh., Chilonzor tumani]",
    )
    work_hours: str = os.getenv("WORK_HOURS", "09:00 - 21:00")
    open_hour: int = int(os.getenv("OPEN_HOUR", "9"))
    close_hour: int = int(os.getenv("CLOSE_HOUR", "21"))

    # Telegram Bot sozlamalari
    bot_token: str = os.getenv("BOT_TOKEN", "").strip()
    bot_username: str = os.getenv("BOT_USERNAME", "").strip().lstrip("@")
    admin_chat_id: str = os.getenv("ADMIN_CHAT_ID", "").strip()
    webhook_secret: str = os.getenv("WEBHOOK_SECRET", "barbershop-secret-token").strip()

    # Render / Server sozlamalari
    # Render.com avtomatik ravishda RENDER_EXTERNAL_URL ni beradi
    external_url: str = os.getenv(
        "RENDER_EXTERNAL_URL",
        os.getenv("PUBLIC_URL", ""),
    ).strip().rstrip("/")
    database_path: str = os.getenv("DATABASE_PATH", "data/barbershop.db")
    keep_alive_enabled: bool = os.getenv("KEEP_ALIVE_ENABLED", "true").lower() == "true"
    keep_alive_interval: int = int(os.getenv("KEEP_ALIVE_INTERVAL", "600"))
    port: int = int(os.getenv("PORT", "8000"))


settings = Settings()
