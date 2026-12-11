import asyncio
import logging
import time
from contextlib import asynccontextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Optional

import httpx
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from bot import bot_service
from config import settings
import database as db

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("barbershop.app")

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
START_TIME = time.time()


async def _keep_alive_loop() -> None:
    """Render Free Web Service uxlab qolmasligi uchun ixtiyoriy o'z-o'zini ping qilish."""
    if not settings.external_url or not settings.keep_alive_enabled:
        return
    health_url = f"{settings.external_url}/health"
    async with httpx.AsyncClient(timeout=10.0) as client:
        while True:
            await asyncio.sleep(max(120, settings.keep_alive_interval))
            try:
                resp = await client.get(health_url)
                logger.info("Keep-alive ping -> %s (%s)", health_url, resp.status_code)
            except Exception as exc:
                logger.warning("Keep-alive ping xatoligi: %s", exc)


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.init_db()
    await bot_service.start()
    keep_alive_task = asyncio.create_task(_keep_alive_loop())
    logger.info("%s serveri ishga tushdi.", settings.shop_name)
    try:
        yield
    finally:
        keep_alive_task.cancel()
        try:
            await keep_alive_task
        except asyncio.CancelledError:
            pass
        await bot_service.stop()


app = FastAPI(
    title=f"{settings.shop_name} API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class BookingCreateRequest(BaseModel):
    service_id: int = Field(..., ge=1)
    barber_id: int = Field(..., ge=1)
    customer_name: str = Field(..., min_length=2, max_length=80)
    customer_phone: str = Field(..., min_length=9, max_length=25)
    booking_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    booking_time: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    telegram_username: Optional[str] = Field(default="", max_length=64)
    notes: Optional[str] = Field(default="", max_length=300)

    @field_validator("booking_date")
    @classmethod
    def validate_date(cls, value: str) -> str:
        parsed = datetime.strptime(value, "%Y-%m-%d").date()
        if parsed < date.today():
            raise ValueError("O'tgan sanani tanlab bo'lmaydi.")
        return value


@app.get("/health")
async def health_check():
    uptime_seconds = int(time.time() - START_TIME)
    return {
        "status": "ok",
        "shop": settings.shop_name,
        "bot_enabled": bot_service.enabled,
        "bot_mode": bot_service.mode,
        "uptime_seconds": uptime_seconds,
    }


@app.get("/api/config")
async def public_config():
    return {
        "shop_name": settings.shop_name,
        "shop_tagline": settings.shop_tagline,
        "shop_phone": settings.shop_phone,
        "shop_address": settings.shop_address,
        "work_hours": settings.work_hours,
        "bot_username": settings.bot_username,
        "bot_enabled": bot_service.enabled,
    }


@app.get("/api/services")
async def list_services():
    return {"services": db.get_services()}


@app.get("/api/barbers")
async def list_barbers():
    return {"barbers": db.get_barbers()}


@app.get("/api/slots")
async def list_slots(
    barber_id: int = Query(..., ge=1),
    booking_date: str = Query(..., alias="date", pattern=r"^\d{4}-\d{2}-\d{2}$"),
):
    return {"slots": db.get_available_slots(barber_id, booking_date)}


@app.post("/api/bookings", status_code=201)
async def create_booking_endpoint(payload: BookingCreateRequest):
    try:
        booking = db.create_booking(
            service_id=payload.service_id,
            barber_id=payload.barber_id,
            customer_name=payload.customer_name,
            customer_phone=payload.customer_phone,
            booking_date=payload.booking_date,
            booking_time=payload.booking_time,
            telegram_username=payload.telegram_username or "",
            notes=payload.notes or "",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    # Telegram adminga darhol xabar yuborish
    await bot_service.notify_admin_new_booking(booking)

    telegram_deep_link = ""
    if settings.bot_username:
        telegram_deep_link = f"https://t.me/{settings.bot_username}?start=booking_{booking['booking_code']}"

    return {
        "booking": booking,
        "telegram_deep_link": telegram_deep_link,
    }


@app.get("/api/bookings/lookup")
async def lookup_booking_endpoint(query: str = Query(..., min_length=3, max_length=40)):
    results = db.lookup_bookings(query)
    return {"bookings": results}


@app.post("/telegram/webhook/{secret}")
async def telegram_webhook(secret: str, request: Request):
    if secret != settings.webhook_secret:
        raise HTTPException(status_code=403, detail="Ruxsat berilmagan webhook so'rovi.")
    update = await request.json()
    await bot_service.handle_update(update)
    return JSONResponse({"ok": True})


# Frontend statik fayllar
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
async def serve_frontend():
    return FileResponse(STATIC_DIR / "index.html")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=settings.port, reload=True)
