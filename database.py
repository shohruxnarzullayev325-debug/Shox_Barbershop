import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Dict, List, Optional

from config import settings


DEFAULT_SERVICES = [
    (
        "Klassik soch olish",
        "Bosh shakliga mos zamonaviy yoki klassik soch turmagi, yuvish va ukladka",
        80000,
        45,
        "scissors",
    ),
    (
        "Soqol tekislash va modellashtirish",
        "Ustara va issiq sochiq yordamida soqolga aniq shakl berish",
        50000,
        30,
        "beard",
    ),
    (
        "VIP Kompleks (Soch + Soqol)",
        "To'liq soch olish, soqol modellashtirish, yuvish va parvarishlash",
        120000,
        60,
        "crown",
    ),
    (
        "Qirollik qirqimi (Issiq sochiq)",
        "An'anaviy xavfli ustara, efir moyli issiq sochiq va yuz massaji",
        70000,
        40,
        "razor",
    ),
    (
        "Bolalar soch olishi (12 yoshgacha)",
        "Ehtiyotkorlik bilan bajariladigan zamonaviy bolalar turmagi",
        55000,
        30,
        "child",
    ),
    (
        "Qora niqob va yuz tozalash",
        "Terini chuqur tozalovchi Black Mask va namlantiruvchi parvarish",
        60000,
        30,
        "sparkle",
    ),
]

DEFAULT_BARBERS = [
    (
        "Azizbek Karimov",
        "Top Barber",
        "Fade, Crop va klassik soch turmaklari bo'yicha mutaxassis",
        6,
        4.9,
        "AK",
    ),
    (
        "Sardor Rustamov",
        "Senior Barber",
        "Soqol modellashtirish va qirollik qirqimi ustasi",
        5,
        4.8,
        "SR",
    ),
    (
        "Jasur Alimov",
        "Master Barber",
        "Zamonaviy teksturali turmaklar va VIP parvarish",
        4,
        4.9,
        "JA",
    ),
]


def _ensure_db_dir() -> None:
    db_dir = os.path.dirname(settings.database_path)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)


@contextmanager
def get_connection():
    _ensure_db_dir()
    conn = sqlite3.connect(settings.database_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS services (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                description TEXT NOT NULL,
                price INTEGER NOT NULL,
                duration_min INTEGER NOT NULL,
                icon TEXT DEFAULT 'scissors',
                active INTEGER DEFAULT 1
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS barbers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                role TEXT NOT NULL,
                specialty TEXT NOT NULL,
                experience_years INTEGER NOT NULL,
                rating REAL DEFAULT 4.9,
                initials TEXT NOT NULL,
                active INTEGER DEFAULT 1
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS bookings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                booking_code TEXT UNIQUE NOT NULL,
                service_id INTEGER NOT NULL,
                barber_id INTEGER NOT NULL,
                customer_name TEXT NOT NULL,
                customer_phone TEXT NOT NULL,
                telegram_username TEXT DEFAULT '',
                telegram_chat_id TEXT DEFAULT '',
                booking_date TEXT NOT NULL,
                booking_time TEXT NOT NULL,
                notes TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL,
                FOREIGN KEY (service_id) REFERENCES services(id),
                FOREIGN KEY (barber_id) REFERENCES barbers(id)
            )
            """
        )
        cur.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_bookings_slot
            ON bookings (barber_id, booking_date, booking_time, status)
            """
        )

        # Boshlang'ich ma'lumotlarni faqat bo'sh bo'lsa kiritish
        if cur.execute("SELECT COUNT(*) FROM services").fetchone()[0] == 0:
            cur.executemany(
                "INSERT INTO services (name, description, price, duration_min, icon) VALUES (?, ?, ?, ?, ?)",
                DEFAULT_SERVICES,
            )

        if cur.execute("SELECT COUNT(*) FROM barbers").fetchone()[0] == 0:
            cur.executemany(
                "INSERT INTO barbers (name, role, specialty, experience_years, rating, initials) VALUES (?, ?, ?, ?, ?, ?)",
                DEFAULT_BARBERS,
            )


def get_services() -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM services WHERE active = 1 ORDER BY id ASC"
        ).fetchall()
        return [dict(r) for r in rows]


def get_barbers() -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM barbers WHERE active = 1 ORDER BY id ASC"
        ).fetchall()
        return [dict(r) for r in rows]


def get_booked_times(barber_id: int, booking_date: str) -> List[str]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT booking_time FROM bookings
            WHERE barber_id = ? AND booking_date = ? AND status IN ('pending', 'confirmed')
            """,
            (barber_id, booking_date),
        ).fetchall()
        return [r["booking_time"] for r in rows]


def get_available_slots(barber_id: int, booking_date: str) -> List[Dict[str, Any]]:
    booked = set(get_booked_times(barber_id, booking_date))
    slots = []
    for hour in range(settings.open_hour, settings.close_hour):
        time_str = f"{hour:02d}:00"
        slots.append({"time": time_str, "available": time_str not in booked})
    return slots


def create_booking(
    service_id: int,
    barber_id: int,
    customer_name: str,
    customer_phone: str,
    booking_date: str,
    booking_time: str,
    telegram_username: str = "",
    notes: str = "",
) -> Dict[str, Any]:
    with get_connection() as conn:
        cur = conn.cursor()

        # Band vaqtni tekshirish
        existing = cur.execute(
            """
            SELECT id FROM bookings
            WHERE barber_id = ? AND booking_date = ? AND booking_time = ?
              AND status IN ('pending', 'confirmed')
            """,
            (barber_id, booking_date, booking_time),
        ).fetchone()
        if existing:
            raise ValueError("Tanlangan vaqt allaqachon band qilingan. Iltimos, boshqa vaqt tanlang.")

        service = cur.execute(
            "SELECT * FROM services WHERE id = ? AND active = 1", (service_id,)
        ).fetchone()
        if not service:
            raise ValueError("Tanlangan xizmat topilmadi.")

        barber = cur.execute(
            "SELECT * FROM barbers WHERE id = ? AND active = 1", (barber_id,)
        ).fetchone()
        if not barber:
            raise ValueError("Tanlangan usta topilmadi.")

        created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        temp_code = f"TMP-{int(datetime.now().timestamp() * 1000)}"

        cur.execute(
            """
            INSERT INTO bookings (
                booking_code, service_id, barber_id, customer_name, customer_phone,
                telegram_username, booking_date, booking_time, notes, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)
            """,
            (
                temp_code,
                service_id,
                barber_id,
                customer_name.strip(),
                customer_phone.strip(),
                telegram_username.strip().lstrip("@"),
                booking_date,
                booking_time,
                notes.strip(),
                created_at,
            ),
        )
        booking_id = cur.lastrowid
        booking_code = f"BR-{1000 + booking_id}"
        cur.execute(
            "UPDATE bookings SET booking_code = ? WHERE id = ?",
            (booking_code, booking_id),
        )

    return get_booking_by_code(booking_code)  # type: ignore


def _booking_select_sql(where_clause: str) -> str:
    return f"""
        SELECT
            b.*,
            s.name AS service_name,
            s.price AS service_price,
            s.duration_min AS service_duration,
            br.name AS barber_name,
            br.role AS barber_role
        FROM bookings b
        JOIN services s ON b.service_id = s.id
        JOIN barbers br ON b.barber_id = br.id
        {where_clause}
    """


def get_booking_by_code(booking_code: str) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute(
            _booking_select_sql("WHERE UPPER(b.booking_code) = UPPER(?)"),
            (booking_code.strip(),),
        ).fetchone()
        return dict(row) if row else None


def lookup_bookings(query: str) -> List[Dict[str, Any]]:
    q = query.strip()
    if not q:
        return []
    digits = "".join(ch for ch in q if ch.isdigit())
    with get_connection() as conn:
        if q.upper().startswith("BR-"):
            rows = conn.execute(
                _booking_select_sql("WHERE UPPER(b.booking_code) = UPPER(?) ORDER BY b.id DESC"),
                (q,),
            ).fetchall()
        elif len(digits) >= 7:
            rows = conn.execute(
                _booking_select_sql(
                    "WHERE REPLACE(REPLACE(REPLACE(b.customer_phone, ' ', ''), '-', ''), '+', '') LIKE ? ORDER BY b.id DESC LIMIT 10"
                ),
                (f"%{digits[-9:]}%",),
            ).fetchall()
        else:
            rows = conn.execute(
                _booking_select_sql("WHERE UPPER(b.booking_code) LIKE UPPER(?) ORDER BY b.id DESC LIMIT 10"),
                (f"%{q}%",),
            ).fetchall()
        return [dict(r) for r in rows]


def link_telegram_chat(booking_code: str, chat_id: str) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        conn.execute(
            "UPDATE bookings SET telegram_chat_id = ? WHERE UPPER(booking_code) = UPPER(?)",
            (str(chat_id), booking_code.strip()),
        )
    return get_booking_by_code(booking_code)


def update_booking_status(booking_code: str, status: str) -> Optional[Dict[str, Any]]:
    valid_statuses = {"pending", "confirmed", "completed", "cancelled"}
    if status not in valid_statuses:
        raise ValueError(f"Noto'g'ri status: {status}")
    with get_connection() as conn:
        conn.execute(
            "UPDATE bookings SET status = ? WHERE UPPER(booking_code) = UPPER(?)",
            (status, booking_code.strip()),
        )
    return get_booking_by_code(booking_code)


def get_bookings_by_date(target_date: str) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            _booking_select_sql("WHERE b.booking_date = ? ORDER BY b.booking_time ASC"),
            (target_date,),
        ).fetchall()
        return [dict(r) for r in rows]


def get_pending_bookings() -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            _booking_select_sql("WHERE b.status = 'pending' ORDER BY b.booking_date ASC, b.booking_time ASC")
        ).fetchall()
        return [dict(r) for r in rows]


def get_stats(today_str: str) -> Dict[str, Any]:
    with get_connection() as conn:
        total = conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0]
        pending = conn.execute("SELECT COUNT(*) FROM bookings WHERE status = 'pending'").fetchone()[0]
        confirmed = conn.execute("SELECT COUNT(*) FROM bookings WHERE status = 'confirmed'").fetchone()[0]
        completed = conn.execute("SELECT COUNT(*) FROM bookings WHERE status = 'completed'").fetchone()[0]
        today_count = conn.execute(
            "SELECT COUNT(*) FROM bookings WHERE booking_date = ? AND status != 'cancelled'",
            (today_str,),
        ).fetchone()[0]
        today_revenue = conn.execute(
            """
            SELECT COALESCE(SUM(s.price), 0)
            FROM bookings b
            JOIN services s ON b.service_id = s.id
            WHERE b.booking_date = ? AND b.status IN ('confirmed', 'completed')
            """,
            (today_str,),
        ).fetchone()[0]
    return {
        "total": total,
        "pending": pending,
        "confirmed": confirmed,
        "completed": completed,
        "today_count": today_count,
        "today_revenue": today_revenue,
    }
