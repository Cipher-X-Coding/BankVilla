#!/usr/bin/env python3
"""Small SQLite/API server for Bank Villa's single-property app."""
from __future__ import annotations

import datetime as dt
import html
import io
import json
import math
import mimetypes
import os
import re
import secrets
import sqlite3
import threading
import time
import warnings
from PIL import Image, ImageOps, UnidentifiedImageError
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "kaja.sqlite3"
MAX_JSON_BYTES = 256 * 1024
MAX_UPLOAD_BYTES = 12 * 1024 * 1024
SESSION_SECONDS = 12 * 60 * 60
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")
SESSIONS: dict[str, float] = {}
SESSIONS_LOCK = threading.Lock()
LOGIN_ATTEMPTS: dict[str, list[float]] = {}
LOGIN_LOCK = threading.Lock()
BOOKING_ATTEMPTS: dict[str, list[float]] = {}
BOOKING_LOCK = threading.Lock()

SEED_PROPERTIES = [
    {
        "slug": "forest-house", "title": "خانه‌ی جنگل‌نشین", "city": "رامسر", "province": "مازندران", "kind": "ویلای دوبلکس", "tag": "منتخب بانک ویلا",
        "price": "۱۸٫۶ میلیارد", "price_note": "تومان · قیمت کل", "area": "۳۲۰", "land": "۶۰۰", "rooms": "۳", "baths": "۲", "year": "۱۴۰۲",
        "description": "ویلایی آرام در دل شیب سبز رامسر؛ با پنجره‌هایی رو به درخت‌ها و فضای باز برای روزهایی که قرار نیست جایی بروید. معماری ساده و نور فراوان، خانه را برای زندگی چهارفصل آماده کرده است.",
        "amenities": ["سند تک‌برگ", "استخر روباز", "چشم‌انداز جنگل", "پارکینگ", "آب و برق و گاز"], "address": "رامسر، مازندران", "note": "موقعیت دقیق پس از هماهنگی بازدید ارسال می‌شود.", "type": "villa", "cover": "villa-forest.webp", "photos": ["villa-forest.webp", "villa-pool.webp", "villa-wide.webp"]
    },
    {
        "slug": "ridge-villa", "title": "ویلای خط تپه", "city": "نوشهر", "province": "مازندران", "kind": "ویلای مدرن", "tag": "تازه‌رسیده",
        "price": "۲۲٫۴ میلیارد", "price_note": "تومان · قیمت کل", "area": "۲۸۰", "land": "۵۲۰", "rooms": "۴", "baths": "۳", "year": "۱۴۰۳",
        "description": "خانه‌ای چندپله‌ای که با خط زمین بالا می‌رود؛ تراس‌های باز، نور عصرگاهی و فاصله‌ای کوتاه تا شهر. انتخابی برای کسانی که خلوت می‌خواهند، نه دوری از زندگی.",
        "amenities": ["سند تک‌برگ", "استخر", "تراس سبز", "پارکینگ مسقف", "نگهبانی شهرک"], "address": "نوشهر، مازندران", "note": "موقعیت دقیق پس از هماهنگی بازدید ارسال می‌شود.", "type": "villa", "cover": "villa-ridge.webp", "photos": ["villa-ridge.webp", "villa-evening.webp", "villa-pool.webp"]
    },
    {
        "slug": "evening-villa", "title": "خانه‌ی روشن عصر", "city": "کلاردشت", "province": "مازندران", "kind": "ویلای جنگلی", "tag": "هوای کوهستان",
        "price": "۱۴٫۸ میلیارد", "price_note": "تومان · قیمت کل", "area": "۲۱۰", "land": "۴۸۰", "rooms": "۳", "baths": "۲", "year": "۱۴۰۱",
        "description": "در ارتفاعی آرام‌تر از شهر، میان هوای خنک و درخت‌های بلند. نور گرم خانه با غروب کوهستان همراه می‌شود و آخر هفته را به فرصتی برای نفس کشیدن تبدیل می‌کند.",
        "amenities": ["سند شش‌دانگ", "شومینه", "حیاط درخت‌کاری‌شده", "آب چشمه", "پارکینگ"], "address": "کلاردشت، مازندران", "note": "موقعیت دقیق پس از هماهنگی بازدید ارسال می‌شود.", "type": "villa", "cover": "villa-evening.webp", "photos": ["villa-evening.webp", "villa-wide.webp", "villa-ridge.webp"]
    },
    {
        "slug": "pool-villa", "title": "خانه‌ی آب و آفتاب", "city": "چالوس", "province": "مازندران", "kind": "ویلای استخردار", "tag": "برای روزهای بلند",
        "price": "۲۶ میلیارد", "price_note": "تومان · قیمت کل", "area": "۳۶۰", "land": "۷۰۰", "rooms": "۴", "baths": "۳", "year": "۱۴۰۳",
        "description": "فضای باز و استخر، مرکز این خانه‌اند؛ جایی که می‌توانید صبح را آرام شروع کنید و عصر را با جمع خانواده بگذرانید. دسترسی مناسبی به جاده و امکانات شهر دارد.",
        "amenities": ["سند تک‌برگ", "استخر چهارفصل", "آلاچیق", "سیستم گرمایش", "پارکینگ"], "address": "چالوس، مازندران", "note": "موقعیت دقیق پس از هماهنگی بازدید ارسال می‌شود.", "type": "villa", "cover": "villa-pool.webp", "photos": ["villa-pool.webp", "villa-forest.webp", "villa-ridge.webp"]
    },
    {
        "slug": "forest-land", "title": "قطعه‌ی سبز بالادست", "city": "رامسر", "province": "مازندران", "kind": "زمین جنگلی", "tag": "فرصت ساخت", "type": "land",
        "price": "۶٫۲ میلیارد", "price_note": "تومان · قیمت کل", "area": "۸۰۰", "land": "۸۰۰", "rooms": "—", "baths": "—", "year": "—",
        "description": "زمین خوش‌دست در بافت بالادست رامسر با دسترسی آسفالته و منظره‌ای باز از پوشش سبز منطقه. پیش از تصمیم، وضعیت کاربری و ضوابط ساخت را با کارشناس بررسی می‌کنیم.",
        "amenities": ["سند رسمی", "دسترسی آسفالته", "آب و برق نزدیک", "منظره‌ی جنگل", "امکان استعلام کاربری"], "address": "رامسر، مازندران", "note": "موقعیت دقیق پس از هماهنگی بازدید ارسال می‌شود.", "cover": "villa-wide.webp", "photos": ["villa-wide.webp", "villa-forest.webp", "villa-evening.webp"]
    },
    {
        "slug": "garden-land", "title": "زمین باغ و باران", "city": "نوشهر", "province": "مازندران", "kind": "زمین باغی", "tag": "هوای باز", "type": "land",
        "price": "۴٫۹ میلیارد", "price_note": "تومان · قیمت کل", "area": "۶۲۰", "land": "۶۲۰", "rooms": "—", "baths": "—", "year": "—",
        "description": "قطعه‌ای سبز و خوش‌منظره در اطراف نوشهر، مناسب برای ساخت خانه‌ای مطابق سلیقه خودتان. حدود ملک، مسیر دسترسی و مدارک در بازدید حضوری با شما مرور می‌شوند.",
        "amenities": ["مدارک قابل‌بررسی", "مسیر دسترسی", "انشعاب نزدیک", "بافت آرام", "استعلام‌پذیر"], "address": "نوشهر، مازندران", "note": "موقعیت دقیق پس از هماهنگی بازدید ارسال می‌شود.", "cover": "villa-ridge.webp", "photos": ["villa-ridge.webp", "villa-wide.webp", "villa-evening.webp"]
    },
]

PROPERTY_COLUMNS = ("slug", "title", "city", "province", "kind", "tag", "price", "price_note", "area", "land", "rooms", "baths", "year", "description", "amenities", "address", "note", "latitude", "longitude", "google_maps_url", "neshan_url", "type", "cover", "images", "og_image", "active")


def connect_db(path: Path | str | None = None) -> sqlite3.Connection:
    if path is None:
        path = DB_PATH
    conn = sqlite3.connect(path, timeout=10, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 10000")
    return conn


def init_db(path: Path | str = DB_PATH) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with connect_db(path) as conn:
        conn.executescript("""
            PRAGMA journal_mode = WAL;
            CREATE TABLE IF NOT EXISTS properties (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                city TEXT NOT NULL,
                province TEXT NOT NULL DEFAULT '',
                kind TEXT NOT NULL DEFAULT '',
                tag TEXT NOT NULL DEFAULT 'معرفی بانک ویلا',
                price TEXT NOT NULL DEFAULT 'تماس بگیرید',
                price_note TEXT NOT NULL DEFAULT '',
                area TEXT NOT NULL DEFAULT '',
                land TEXT NOT NULL DEFAULT '',
                rooms TEXT NOT NULL DEFAULT '',
                baths TEXT NOT NULL DEFAULT '',
                year TEXT NOT NULL DEFAULT '',
                description TEXT NOT NULL DEFAULT '',
                amenities TEXT NOT NULL DEFAULT '[]',
                address TEXT NOT NULL DEFAULT '',
                note TEXT NOT NULL DEFAULT '',
                latitude TEXT NOT NULL DEFAULT '',
                longitude TEXT NOT NULL DEFAULT '',
                google_maps_url TEXT NOT NULL DEFAULT '',
                neshan_url TEXT NOT NULL DEFAULT '',
                type TEXT NOT NULL DEFAULT 'villa',
                cover TEXT NOT NULL DEFAULT '',
                images TEXT NOT NULL DEFAULT '[]',
                og_image TEXT NOT NULL DEFAULT '',
                active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS availability_slots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                property_id INTEGER NOT NULL REFERENCES properties(id),
                visit_date TEXT NOT NULL,
                visit_time TEXT NOT NULL,
                is_open INTEGER NOT NULL DEFAULT 1,
                UNIQUE(property_id, visit_date, visit_time)
            );
            CREATE TABLE IF NOT EXISTS bookings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                property_id INTEGER NOT NULL REFERENCES properties(id),
                name TEXT NOT NULL,
                phone TEXT NOT NULL,
                visit_date TEXT NOT NULL,
                visit_time TEXT NOT NULL,
                appointment_type TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'new' CHECK(status IN ('new','confirmed','cancelled')),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE UNIQUE INDEX IF NOT EXISTS bookings_active_slot ON bookings(property_id, visit_date, visit_time) WHERE status IN ('new','confirmed');
            CREATE INDEX IF NOT EXISTS bookings_status_created ON bookings(status, created_at DESC);
            CREATE INDEX IF NOT EXISTS slots_property_date ON availability_slots(property_id, visit_date, is_open);
        """)
        existing_columns = {row["name"] for row in conn.execute("PRAGMA table_info(properties)")}
        for column in ("latitude", "longitude", "google_maps_url", "neshan_url"):
            if column not in existing_columns:
                conn.execute(f"ALTER TABLE properties ADD COLUMN {column} TEXT NOT NULL DEFAULT ''")
        conn.execute("UPDATE properties SET tag='منتخب بانک ویلا' WHERE tag='منتخب کاجا'")
        conn.execute("UPDATE properties SET tag='معرفی بانک ویلا' WHERE tag='معرفی کاجا'")
        count = conn.execute("SELECT COUNT(*) FROM properties").fetchone()[0]
        if count == 0:
            now = dt.date.today()
            for seed in SEED_PROPERTIES:
                images = [f"/assets/images/{name}" for name in seed["photos"]]
                values = {
                    **seed,
                    "amenities": json.dumps(seed["amenities"], ensure_ascii=False),
                    "cover": f"/assets/images/{seed['cover']}",
                    "images": json.dumps(images, ensure_ascii=False),
                    "og_image": f"/assets/og/{seed['slug']}.jpg",
                    "active": 1,
                }
                columns = [column for column in PROPERTY_COLUMNS if column in values]
                marks = ",".join("?" for _ in columns)
                conn.execute(f"INSERT INTO properties ({','.join(columns)}) VALUES ({marks})", [values[column] for column in columns])
            property_ids = [row[0] for row in conn.execute("SELECT id FROM properties WHERE active=1")]
            for offset in range(1, 61):
                day = now + dt.timedelta(days=offset)
                if day.weekday() == 4:  # Friday is the default non-working day.
                    continue
                for property_id in property_ids:
                    for visit_time in ("10:00", "12:00", "15:00", "17:00"):
                        conn.execute("INSERT OR IGNORE INTO availability_slots(property_id, visit_date, visit_time) VALUES(?,?,?)", (property_id, day.isoformat(), visit_time))


def property_dict(row: sqlite3.Row, admin: bool = False) -> dict:
    item = dict(row)
    item["amenities"] = json.loads(item.get("amenities") or "[]")
    item["images"] = json.loads(item.get("images") or "[]")
    item["active"] = bool(item.get("active", 1))
    if not admin:
        item.pop("id", None)
        item.pop("active", None)
        item.pop("created_at", None)
        item.pop("updated_at", None)
    return item


def normalize_digits(value: str) -> str:
    translation = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
    return value.translate(translation)


def normalize_phone(value: str) -> str:
    phone = normalize_digits(str(value).strip())
    phone = re.sub(r"[\s()-]", "", phone)
    if not re.fullmatch(r"(?:09\d{9}|\+989\d{9})", phone):
        raise ValueError("شماره را به شکل 09123456789 یا ‎+989123456789 وارد کنید.")
    return phone


def validate_property(payload: dict) -> dict:
    allowed = set(PROPERTY_COLUMNS) - {"id", "images", "og_image", "amenities", "active"}
    result: dict = {}
    for key in allowed:
        value = payload.get(key, "")
        if not isinstance(value, (str, int, float, bool)):
            raise ValueError(f"فیلد {key} مقدار معتبری ندارد.")
        result[key] = str(value).strip()
    result["slug"] = result["slug"].lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{2,62}", result["slug"]):
        raise ValueError("شناسه‌ی لینک باید ۳ تا ۶۳ حرف انگلیسی، عدد یا خط تیره باشد.")
    required = {"title": "عنوان", "city": "شهر", "kind": "نوع ملک"}
    for key, label in required.items():
        if not result[key]:
            raise ValueError(f"{label} را وارد کنید.")
    limits = {"title": 140, "city": 80, "province": 80, "kind": 80, "tag": 80, "price": 80, "price_note": 80, "area": 30, "land": 30, "rooms": 20, "baths": 20, "year": 20, "description": 4000, "address": 250, "note": 500, "latitude": 24, "longitude": 24, "google_maps_url": 500, "neshan_url": 500}
    for key, limit in limits.items():
        if len(result[key]) > limit:
            raise ValueError(f"طول فیلد {key} بیش از حد مجاز است.")
    has_latitude = bool(result["latitude"])
    has_longitude = bool(result["longitude"])
    if has_latitude != has_longitude:
        raise ValueError("برای نمایش نقشه، طول و عرض جغرافیایی را هر دو وارد کنید.")
    if has_latitude:
        try:
            latitude = float(result["latitude"])
            longitude = float(result["longitude"])
        except ValueError as exc:
            raise ValueError("مختصات جغرافیایی معتبر نیست.") from exc
        if not math.isfinite(latitude) or not math.isfinite(longitude) or not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
            raise ValueError("عرض یا طول جغرافیایی خارج از محدوده‌ی معتبر است.")
        result["latitude"] = f"{latitude:.7f}".rstrip("0").rstrip(".")
        result["longitude"] = f"{longitude:.7f}".rstrip("0").rstrip(".")
    for key, label in (("google_maps_url", "Google Maps"), ("neshan_url", "نشان")):
        value = result[key]
        if not value:
            continue
        try:
            parsed_url = urlparse(value)
            host = (parsed_url.hostname or "").lower().rstrip(".")
            port = parsed_url.port
        except ValueError as exc:
            raise ValueError(f"لینک {label} معتبر نیست.") from exc
        if parsed_url.scheme != "https" or parsed_url.username or parsed_url.password or (port is not None and port != 443):
            raise ValueError(f"لینک {label} باید یک نشانی امن و معتبر باشد.")
        if key == "google_maps_url":
            allowed_host = host == "google.com" or host.endswith(".google.com") or host in {"goo.gl", "maps.app.goo.gl"}
        else:
            allowed_host = host == "neshan.org" or host.endswith(".neshan.org")
        if not allowed_host:
            raise ValueError(f"برای {label} فقط لینک رسمی همان سرویس را وارد کنید.")
    result["type"] = "land" if payload.get("type") == "land" else "villa"
    amenities = payload.get("amenities", [])
    images = payload.get("images", [])
    if not isinstance(amenities, list) or len(amenities) > 30 or any(not isinstance(value, str) or len(value) > 100 for value in amenities):
        raise ValueError("امکانات واردشده معتبر نیستند.")
    if not isinstance(images, list) or not 1 <= len(images) <= 12:
        raise ValueError("برای هر ملک یک تا ۱۲ تصویر انتخاب کنید.")
    for image in images:
        if not isinstance(image, str) or not re.fullmatch(r"/assets/(?:images|uploads)/[a-zA-Z0-9._-]+\.(?:webp|jpg|jpeg|png)", image):
            raise ValueError("مسیر یکی از تصاویر مجاز نیست.")
    og_image = payload.get("og_image") or images[0]
    if not isinstance(og_image, str) or not re.fullmatch(r"/assets/(?:og|uploads)/[a-zA-Z0-9._-]+\.(?:webp|jpg|jpeg|png)", og_image):
        # Keep the Open Graph card compatible with major sharing platforms when available.
        og_image = images[0]
    result["amenities"] = json.dumps(amenities, ensure_ascii=False)
    result["images"] = json.dumps(images, ensure_ascii=False)
    result["cover"] = images[0]
    result["og_image"] = og_image
    result["active"] = int(bool(payload.get("active", True)))
    return result


def create_booking(payload: dict, path: Path | str | None = None) -> dict:
    if path is None:
        path = DB_PATH
    slug = str(payload.get("slug", ""))
    name = re.sub(r"\s+", " ", str(payload.get("name", "")).strip())
    phone = normalize_phone(str(payload.get("phone", "")))
    visit_date = str(payload.get("date", ""))
    visit_time = str(payload.get("time", ""))
    appointment_type = str(payload.get("appointment", "visit"))
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{2,62}", slug):
        raise ValueError("شناسه‌ی ملک معتبر نیست.")
    if not 2 <= len(name) <= 100:
        raise ValueError("نام و نام خانوادگی را کامل وارد کنید.")
    try:
        requested_day = dt.date.fromisoformat(visit_date)
    except ValueError as exc:
        raise ValueError("تاریخ انتخاب‌شده معتبر نیست.") from exc
    if requested_day <= dt.date.today() or requested_day > dt.date.today() + dt.timedelta(days=365):
        raise ValueError("تاریخ بازدید باید از فردا تا یک سال آینده باشد.")
    if not re.fullmatch(r"(?:09|10|11|12|13|14|15|16|17):00", visit_time):
        raise ValueError("ساعت انتخاب‌شده معتبر نیست.")
    if appointment_type not in ("visit", "consult"):
        raise ValueError("نوع قرار معتبر نیست.")
    with connect_db(path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        prop = conn.execute("SELECT id,title FROM properties WHERE slug=? AND active=1", (slug,)).fetchone()
        if not prop:
            conn.rollback()
            raise LookupError("این ملک دیگر برای بازدید در دسترس نیست.")
        slot = conn.execute("SELECT id FROM availability_slots WHERE property_id=? AND visit_date=? AND visit_time=? AND is_open=1", (prop["id"], visit_date, visit_time)).fetchone()
        if not slot:
            conn.rollback()
            raise FileExistsError("این ساعت دیگر آزاد نیست؛ لطفاً زمان دیگری انتخاب کنید.")
        try:
            cursor = conn.execute("INSERT INTO bookings(property_id,name,phone,visit_date,visit_time,appointment_type) VALUES(?,?,?,?,?,?)", (prop["id"], name, phone, visit_date, visit_time, appointment_type))
        except sqlite3.IntegrityError as exc:
            conn.rollback()
            raise FileExistsError("این زمان هم‌اکنون توسط فرد دیگری رزرو شده است.") from exc
        conn.execute("UPDATE availability_slots SET is_open=0 WHERE id=?", (slot["id"],))
        conn.commit()
        return {"id": cursor.lastrowid, "property": prop["title"], "status": "new"}


class BankVillaHandler(BaseHTTPRequestHandler):
    server_version = "BankVilla/1.0"
    sys_version = ""

    def log_message(self, fmt: str, *args) -> None:
        # Keep personal booking data and authorization headers out of logs.
        if self.path.startswith("/api/admin") or self.path.startswith("/api/bookings"):
            print(f"{self.log_date_time_string()} {self.command} {urlparse(self.path).path} {args[1] if len(args) > 1 else ''}")
        else:
            super().log_message(fmt, *args)

    def _send_headers(self, status: int, content_type: str, length: int | None = None, cache: str = "no-store", extra: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data: blob:; style-src 'self'; script-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'")
        self.send_header("Cache-Control", cache)
        if length is not None:
            self.send_header("Content-Length", str(length))
        if extra:
            for key, value in extra.items():
                self.send_header(key, value)
        self.end_headers()

    def _send_bytes(self, status: int, data: bytes, content_type: str, cache: str = "no-store", extra: dict | None = None) -> None:
        self._send_headers(status, content_type, len(data), cache, extra)
        if self.command != "HEAD":
            self.wfile.write(data)

    def _json(self, status: int, payload: dict, extra: dict | None = None) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_bytes(status, data, "application/json; charset=utf-8", extra=extra)

    def _read_body(self, limit: int = MAX_JSON_BYTES) -> bytes:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise ValueError("اندازه‌ی درخواست معتبر نیست.")
        if length < 0 or length > limit:
            raise OverflowError("حجم درخواست بیش از حد مجاز است.")
        return self.rfile.read(length)

    def _read_json(self) -> dict:
        raw = self._read_body()
        try:
            result = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("بدنه‌ی درخواست JSON معتبر نیست.") from exc
        if not isinstance(result, dict):
            raise ValueError("ساختار درخواست معتبر نیست.")
        return result

    def _secure_request(self) -> bool:
        origin = self.headers.get("Origin")
        if not origin:
            return False
        parsed = urlparse(origin)
        forwarded_host = self.headers.get("X-Forwarded-Host", "").split(",", 1)[0].strip()
        expected_host = forwarded_host or self.headers.get("Host", "")
        forwarded_proto = self.headers.get("X-Forwarded-Proto", "").split(",", 1)[0].strip().lower()
        try:
            expected = urlparse(f"//{expected_host}")
            origin_port = parsed.port or (443 if parsed.scheme == "https" else 80)
            expected_scheme = forwarded_proto or parsed.scheme
            expected_port = expected.port or (443 if expected_scheme == "https" else 80)
        except ValueError:
            return False
        if parsed.scheme not in ("http", "https") or expected_scheme not in ("http", "https"):
            return False
        return bool(
            parsed.hostname and expected.hostname
            and parsed.hostname.lower() == expected.hostname.lower()
            and origin_port == expected_port
            and parsed.scheme == expected_scheme
        )

    def _client_key(self) -> str:
        return self.client_address[0]

    def _is_admin(self) -> bool:
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
            token = cookie.get("kaja_session").value if cookie.get("kaja_session") else ""
        except Exception:
            token = ""
        if not token:
            return False
        with SESSIONS_LOCK:
            expires = SESSIONS.get(token)
            if not expires or expires < time.time():
                SESSIONS.pop(token, None)
                return False
            SESSIONS[token] = time.time() + SESSION_SECONDS
            return True

    def _require_admin(self) -> bool:
        if self._is_admin():
            return True
        self._json(HTTPStatus.UNAUTHORIZED, {"error": "برای ادامه وارد پنل مدیریت شوید."})
        return False

    def _property_by_slug(self, slug: str, active_only: bool = True):
        with connect_db() as conn:
            query = "SELECT * FROM properties WHERE slug=?" + (" AND active=1" if active_only else "")
            return conn.execute(query, (slug,)).fetchone()

    def _public_html(self, prop: sqlite3.Row) -> None:
        source = (ROOT / "index.html").read_text(encoding="utf-8")
        title = f"{prop['title']} در {prop['city']} — بانک ویلا"
        description = f"عکس‌ها، مشخصات و درخواست بازدید از {prop['title']} در {prop['city']}، {prop['province']}."
        scheme = self.headers.get("X-Forwarded-Proto", "http").split(",", 1)[0].strip()
        if scheme not in ("http", "https"):
            scheme = "https"
        host = self.headers.get("X-Forwarded-Host", "").split(",", 1)[0].strip() or self.headers.get("Host", "")
        if not re.fullmatch(r"[A-Za-z0-9.\-:\[\]]{1,255}", host):
            host = "localhost"
        base = f"{scheme}://{host}"
        canonical = f"{base}/villa/{quote(prop['slug'])}"
        social_image = prop["og_image"] or prop["cover"]
        if social_image.startswith("/"):
            social_image = base + social_image
        social_path = urlparse(social_image).path.lower()
        social_type = "image/jpeg" if social_path.endswith((".jpg", ".jpeg")) else "image/webp" if social_path.endswith(".webp") else "image/png"
        preload_image = prop["cover"] or ""
        image_alt = html.escape(prop["title"], quote=True)
        preload_tag = f'<link rel="preload" as="image" href="{html.escape(preload_image, quote=True)}">' if preload_image.startswith("/assets/") else ""
        tags = (
            f'<meta property="og:type" content="website">'
            f'<meta property="og:locale" content="fa_IR">'
            f'<meta property="og:title" content="{html.escape(title, quote=True)}">'
            f'<meta property="og:description" content="{html.escape(description, quote=True)}">'
            f'<meta property="og:image" content="{html.escape(social_image, quote=True)}">'
            f'<meta property="og:image:type" content="{social_type}">'
            f'<meta property="og:image:alt" content="{image_alt}">'
            f'<meta property="og:site_name" content="بانک ویلا">'
            f'<meta property="og:url" content="{html.escape(canonical, quote=True)}">'
            f'<meta name="twitter:card" content="summary_large_image">'
            f'<meta name="twitter:title" content="{html.escape(title, quote=True)}">'
            f'<meta name="twitter:description" content="{html.escape(description, quote=True)}">'
            f'<meta name="twitter:image" content="{html.escape(social_image, quote=True)}">'
            f'<link rel="canonical" href="{html.escape(canonical, quote=True)}">'
        )
        source = re.sub(r"<title>.*?</title>", f"<title>{html.escape(title)}</title>", source, count=1, flags=re.S)
        source = re.sub(r'<meta name="description" content="[^"]*"\s*/?>', f'<meta name="description" content="{html.escape(description, quote=True)}">', source, count=1)
        source = source.replace("</head>", preload_tag + tags + "</head>", 1)
        data = source.encode("utf-8")
        self._send_bytes(HTTPStatus.OK, data, "text/html; charset=utf-8", cache="no-cache")

    def _static(self, path: str) -> None:
        path = unquote(path)
        if path in ("", "/"):
            path = "/index.html"
        allowed = path in {"/index.html", "/admin.html", "/app.js", "/styles.css", "/admin.js", "/admin.css"}
        allowed = allowed or path.startswith(("/assets/images/", "/assets/og/", "/assets/uploads/"))
        if not allowed:
            self._json(HTTPStatus.NOT_FOUND, {"error": "صفحه پیدا نشد."})
            return
        target = (ROOT / path.lstrip("/")).resolve()
        if ROOT not in target.parents or not target.is_file():
            self._json(HTTPStatus.NOT_FOUND, {"error": "فایل پیدا نشد."})
            return
        if target.stat().st_size > 20 * 1024 * 1024:
            self._json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "فایل بیش از حد بزرگ است."})
            return
        content_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if target.suffix == ".js":
            content_type = "text/javascript; charset=utf-8"
        elif content_type.startswith("text/"):
            content_type += "; charset=utf-8"
        cache = "public, max-age=31536000, immutable" if path.startswith("/assets/") else "no-cache"
        data = target.read_bytes()
        self._send_bytes(HTTPStatus.OK, data, content_type, cache=cache)

    def do_HEAD(self) -> None:
        self.do_GET()

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        if path.startswith("/api/"):
            self._get_api(path, parse_qs(parsed.query))
            return
        if path == "/admin" or path == "/admin/":
            self._static("/admin.html")
            return
        if path == "/" or path.startswith("/villa/"):
            slug = ""
            if path.startswith("/villa/"):
                slug = unquote(path[len("/villa/"):].split("/", 1)[0])
            else:
                query_slug = parse_qs(parsed.query).get("villa", [""])[0]
                if query_slug:
                    slug = query_slug
                else:
                    with connect_db() as conn:
                        first = conn.execute("SELECT slug FROM properties WHERE active=1 ORDER BY id LIMIT 1").fetchone()
                    slug = first["slug"] if first else ""
            prop = self._property_by_slug(slug)
            if prop:
                canonical = f"/villa/{quote(slug)}"
                if path != canonical:
                    self.send_response(HTTPStatus.FOUND)
                    self.send_header("Location", canonical)
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    return
                self._public_html(prop)
            else:
                self._send_bytes(HTTPStatus.NOT_FOUND, "این ملک پیدا نشد یا دیگر منتشر نیست.".encode(), "text/plain; charset=utf-8")
            return
        self._static(path)

    def _get_api(self, path: str, query: dict[str, list[str]]) -> None:
        if path.startswith("/api/properties/"):
            slug = unquote(path.rsplit("/", 1)[-1])
            prop = self._property_by_slug(slug)
            if not prop:
                self._json(HTTPStatus.NOT_FOUND, {"error": "این ملک پیدا نشد."})
                return
            self._json(HTTPStatus.OK, property_dict(prop))
            return
        if path == "/api/availability":
            slug = query.get("slug", [""])[0]
            date_text = query.get("date", [""])[0]
            try:
                requested = dt.date.fromisoformat(date_text)
            except ValueError:
                self._json(HTTPStatus.BAD_REQUEST, {"error": "تاریخ معتبر نیست."})
                return
            with connect_db() as conn:
                prop = conn.execute("SELECT id FROM properties WHERE slug=? AND active=1", (slug,)).fetchone()
                if not prop:
                    self._json(HTTPStatus.NOT_FOUND, {"error": "ملک پیدا نشد."})
                    return
                rows = conn.execute("""
                    SELECT s.visit_time FROM availability_slots s
                    WHERE s.property_id=? AND s.visit_date=? AND s.is_open=1
                    AND NOT EXISTS (SELECT 1 FROM bookings b WHERE b.property_id=s.property_id AND b.visit_date=s.visit_date AND b.visit_time=s.visit_time AND b.status IN ('new','confirmed'))
                    ORDER BY s.visit_time
                """, (prop["id"], requested.isoformat())).fetchall()
            self._json(HTTPStatus.OK, {"date": requested.isoformat(), "slots": [row["visit_time"] for row in rows]})
            return
        if path == "/api/admin/me":
            if not ADMIN_PASSWORD:
                self._json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": "برای فعال‌کردن پنل، متغیر ADMIN_PASSWORD را تنظیم کنید."})
                return
            self._json(HTTPStatus.OK if self._is_admin() else HTTPStatus.UNAUTHORIZED, {"authenticated": self._is_admin()})
            return
        if path.startswith("/api/admin/"):
            if not self._require_admin():
                return
            self._get_admin_api(path, query)
            return
        self._json(HTTPStatus.NOT_FOUND, {"error": "API پیدا نشد."})

    def _get_admin_api(self, path: str, query: dict[str, list[str]]) -> None:
        with connect_db() as conn:
            if path == "/api/admin/properties":
                rows = conn.execute("SELECT * FROM properties ORDER BY active DESC, updated_at DESC").fetchall()
                self._json(HTTPStatus.OK, {"properties": [property_dict(row, admin=True) for row in rows]})
                return
            if path == "/api/admin/bookings":
                rows = conn.execute("""
                    SELECT b.*, p.slug, p.title AS property_title FROM bookings b
                    JOIN properties p ON p.id=b.property_id ORDER BY CASE b.status WHEN 'new' THEN 0 WHEN 'confirmed' THEN 1 ELSE 2 END, b.created_at DESC
                """).fetchall()
                self._json(HTTPStatus.OK, {"bookings": [dict(row) for row in rows]})
                return
            if path == "/api/admin/availability":
                slug = query.get("slug", [""])[0]
                date_text = query.get("date", [""])[0]
                prop = conn.execute("SELECT id FROM properties WHERE slug=?", (slug,)).fetchone()
                if not prop:
                    self._json(HTTPStatus.NOT_FOUND, {"error": "ملک پیدا نشد."})
                    return
                rows = conn.execute("""
                    SELECT s.id, s.visit_time, s.is_open, b.id AS booking_id
                    FROM availability_slots s LEFT JOIN bookings b
                    ON b.property_id=s.property_id AND b.visit_date=s.visit_date AND b.visit_time=s.visit_time AND b.status IN ('new','confirmed')
                    WHERE s.property_id=? AND s.visit_date=? ORDER BY s.visit_time
                """, (prop["id"], date_text)).fetchall()
                self._json(HTTPStatus.OK, {"slots": [dict(row) for row in rows]})
                return
        self._json(HTTPStatus.NOT_FOUND, {"error": "مسیر مدیریت پیدا نشد."})

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/api/admin/login":
            if not self._secure_request():
                self._json(HTTPStatus.FORBIDDEN, {"error": "درخواست ورود باید از همین صفحه ارسال شود."})
                return
            self._login()
            return
        if path == "/api/bookings" and not self._secure_request():
            self._json(HTTPStatus.FORBIDDEN, {"error": "درخواست رزرو باید از همین صفحه ارسال شود."})
            return
        if path.startswith("/api/admin/") and not self._secure_request():
            self._json(HTTPStatus.FORBIDDEN, {"error": "درخواست باید از همین صفحه ارسال شود."})
            return
        if path.startswith("/api/admin/") and not self._require_admin():
            return
        if path == "/api/bookings":
            self._create_booking()
        elif path == "/api/admin/property":
            self._save_property()
        elif path == "/api/admin/availability":
            self._change_availability(add=True)
        elif path == "/api/admin/upload":
            self._upload()
        elif path == "/api/admin/logout":
            self._logout()
        else:
            self._json(HTTPStatus.NOT_FOUND, {"error": "مسیر پیدا نشد."})

    def do_PUT(self) -> None:
        path = urlparse(self.path).path
        if not path.startswith("/api/admin/") or not self._secure_request():
            self._json(HTTPStatus.FORBIDDEN, {"error": "درخواست معتبر نیست."})
            return
        if not self._require_admin():
            return
        if path.startswith("/api/admin/property/"):
            self._save_property(int(path.rsplit("/", 1)[-1]))
        elif path.startswith("/api/admin/booking/"):
            self._update_booking(int(path.rsplit("/", 1)[-1]))
        else:
            self._json(HTTPStatus.NOT_FOUND, {"error": "مسیر پیدا نشد."})

    def do_DELETE(self) -> None:
        parsed = urlparse(self.path)
        if not parsed.path.startswith("/api/admin/") or not self._secure_request():
            self._json(HTTPStatus.FORBIDDEN, {"error": "درخواست معتبر نیست."})
            return
        if not self._require_admin():
            return
        if parsed.path == "/api/admin/availability":
            self._change_availability(add=False, query=parse_qs(parsed.query))
            return
        if parsed.path.startswith("/api/admin/property/"):
            self._deactivate_property(int(parsed.path.rsplit("/", 1)[-1]))
            return
        self._json(HTTPStatus.NOT_FOUND, {"error": "مسیر پیدا نشد."})

    def _login(self) -> None:
        if not ADMIN_PASSWORD:
            self._json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": "متغیر ADMIN_PASSWORD روی سرور تنظیم نشده است."})
            return
        key = self._client_key()
        now = time.time()
        with LOGIN_LOCK:
            attempts = [stamp for stamp in LOGIN_ATTEMPTS.get(key, []) if now - stamp < 900]
            LOGIN_ATTEMPTS[key] = attempts
            if len(attempts) >= 8:
                self._json(HTTPStatus.TOO_MANY_REQUESTS, {"error": "تلاش‌های ورود زیاد بود؛ ۱۵ دقیقه بعد دوباره امتحان کنید."})
                return
        try:
            payload = self._read_json()
        except (ValueError, OverflowError) as exc:
            self._json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return
        provided = str(payload.get("password", ""))
        if not secrets.compare_digest(provided.encode("utf-8"), ADMIN_PASSWORD.encode("utf-8")):
            with LOGIN_LOCK:
                LOGIN_ATTEMPTS[key].append(now)
            self._json(HTTPStatus.UNAUTHORIZED, {"error": "گذرواژه درست نیست."})
            return
        with LOGIN_LOCK:
            LOGIN_ATTEMPTS.pop(key, None)
        token = secrets.token_urlsafe(36)
        with SESSIONS_LOCK:
            SESSIONS[token] = now + SESSION_SECONDS
        secure = self.headers.get("X-Forwarded-Proto", "").split(",", 1)[0].strip().lower() == "https"
        cookie = f"kaja_session={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={SESSION_SECONDS}" + ("; Secure" if secure else "")
        self._json(HTTPStatus.OK, {"authenticated": True}, {"Set-Cookie": cookie})

    def _logout(self) -> None:
        cookie = SimpleCookie()
        cookie.load(self.headers.get("Cookie", ""))
        token = cookie.get("kaja_session").value if cookie.get("kaja_session") else ""
        with SESSIONS_LOCK:
            SESSIONS.pop(token, None)
        self._json(HTTPStatus.OK, {"authenticated": False}, {"Set-Cookie": "kaja_session=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"})

    def _create_booking(self) -> None:
        key = self._client_key()
        now = time.time()
        with BOOKING_LOCK:
            attempts = [stamp for stamp in BOOKING_ATTEMPTS.get(key, []) if now - stamp < 3600]
            if len(attempts) >= 12:
                self._json(HTTPStatus.TOO_MANY_REQUESTS, {"error": "درخواست‌های زیادی ثبت شده؛ کمی بعد دوباره تلاش کنید."})
                return
            BOOKING_ATTEMPTS[key] = attempts + [now]
        try:
            result = create_booking(self._read_json())
        except OverflowError as exc:
            self._json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": str(exc)})
        except FileExistsError as exc:
            self._json(HTTPStatus.CONFLICT, {"error": str(exc)})
        except LookupError as exc:
            self._json(HTTPStatus.NOT_FOUND, {"error": str(exc)})
        except ValueError as exc:
            self._json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        else:
            self._json(HTTPStatus.CREATED, result)

    def _save_property(self, property_id: int | None = None) -> None:
        try:
            payload = validate_property(self._read_json())
        except OverflowError as exc:
            self._json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": str(exc)})
            return
        except ValueError as exc:
            self._json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return
        now = dt.datetime.now(dt.timezone.utc).isoformat()
        payload["updated_at"] = now
        with connect_db() as conn:
            try:
                if property_id is None:
                    columns = [column for column in PROPERTY_COLUMNS if column in payload]
                    marks = ",".join("?" for _ in columns)
                    cursor = conn.execute(f"INSERT INTO properties ({','.join(columns)},created_at,updated_at) VALUES ({marks},?,?)", [payload[column] for column in columns] + [now, now])
                    property_id = cursor.lastrowid
                else:
                    existing = conn.execute("SELECT id FROM properties WHERE id=?", (property_id,)).fetchone()
                    if not existing:
                        self._json(HTTPStatus.NOT_FOUND, {"error": "ملک پیدا نشد."})
                        return
                    columns = [column for column in PROPERTY_COLUMNS if column in payload and column != "slug"]
                    columns.append("slug")
                    updates = ",".join(f"{column}=?" for column in columns) + ",updated_at=?"
                    conn.execute(f"UPDATE properties SET {updates} WHERE id=?", [payload[column] for column in columns] + [now, property_id])
            except sqlite3.IntegrityError as exc:
                self._json(HTTPStatus.CONFLICT, {"error": "این شناسه‌ی لینک قبلاً استفاده شده است."})
                return
            row = conn.execute("SELECT * FROM properties WHERE id=?", (property_id,)).fetchone()
        self._json(HTTPStatus.CREATED if self.command == "POST" else HTTPStatus.OK, {"property": property_dict(row, admin=True), "url": f"/villa/{quote(row['slug'])}"})

    def _deactivate_property(self, property_id: int) -> None:
        with connect_db() as conn:
            row = conn.execute("SELECT id FROM properties WHERE id=?", (property_id,)).fetchone()
            if not row:
                self._json(HTTPStatus.NOT_FOUND, {"error": "ملک پیدا نشد."})
                return
            conn.execute("UPDATE properties SET active=0,updated_at=CURRENT_TIMESTAMP WHERE id=?", (property_id,))
            conn.execute("UPDATE availability_slots SET is_open=0 WHERE property_id=?", (property_id,))
        self._json(HTTPStatus.OK, {"ok": True})

    def _change_availability(self, add: bool, query: dict[str, list[str]] | None = None) -> None:
        query = query or {}
        try:
            payload = self._read_json() if add else {}
        except (ValueError, OverflowError) as exc:
            self._json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return
        slug = str(payload.get("slug", "") if add else query.get("slug", [""])[0])
        day_text = str(payload.get("date", "") if add else query.get("date", [""])[0])
        time_text = str(payload.get("time", "") if add else query.get("time", [""])[0])
        try:
            day = dt.date.fromisoformat(day_text)
        except ValueError:
            self._json(HTTPStatus.BAD_REQUEST, {"error": "تاریخ معتبر نیست."})
            return
        if day <= dt.date.today() or day > dt.date.today() + dt.timedelta(days=365) or not re.fullmatch(r"(?:09|10|11|12|13|14|15|16|17):00", time_text):
            self._json(HTTPStatus.BAD_REQUEST, {"error": "تاریخ یا ساعت خارج از بازه‌ی مجاز است."})
            return
        with connect_db() as conn:
            prop = conn.execute("SELECT id FROM properties WHERE slug=? AND active=1", (slug,)).fetchone()
            if not prop:
                self._json(HTTPStatus.NOT_FOUND, {"error": "ملک پیدا نشد یا غیرفعال است."})
                return
            existing_booking = conn.execute("SELECT id FROM bookings WHERE property_id=? AND visit_date=? AND visit_time=? AND status IN ('new','confirmed')", (prop["id"], day_text, time_text)).fetchone()
            if existing_booking:
                self._json(HTTPStatus.CONFLICT, {"error": "این زمان رزرو شده و قابل تغییر نیست."})
                return
            if add:
                conn.execute("INSERT INTO availability_slots(property_id,visit_date,visit_time,is_open) VALUES(?,?,?,1) ON CONFLICT(property_id,visit_date,visit_time) DO UPDATE SET is_open=1", (prop["id"], day_text, time_text))
            else:
                conn.execute("UPDATE availability_slots SET is_open=0 WHERE property_id=? AND visit_date=? AND visit_time=?", (prop["id"], day_text, time_text))
        self._json(HTTPStatus.OK, {"ok": True})

    def _update_booking(self, booking_id: int) -> None:
        try:
            payload = self._read_json()
        except (ValueError, OverflowError) as exc:
            self._json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return
        status = payload.get("status")
        if status not in ("confirmed", "cancelled"):
            self._json(HTTPStatus.BAD_REQUEST, {"error": "وضعیت انتخاب‌شده معتبر نیست."})
            return
        with connect_db() as conn:
            row = conn.execute("SELECT * FROM bookings WHERE id=?", (booking_id,)).fetchone()
            if not row:
                self._json(HTTPStatus.NOT_FOUND, {"error": "درخواست پیدا نشد."})
                return
            conn.execute("UPDATE bookings SET status=? WHERE id=?", (status, booking_id))
            if status == "cancelled":
                conn.execute("UPDATE availability_slots SET is_open=1 WHERE property_id=? AND visit_date=? AND visit_time=? AND visit_date>?", (row["property_id"], row["visit_date"], row["visit_time"], dt.date.today().isoformat()))
            else:
                conn.execute("UPDATE availability_slots SET is_open=0 WHERE property_id=? AND visit_date=? AND visit_time=?", (row["property_id"], row["visit_date"], row["visit_time"]))
        self._json(HTTPStatus.OK, {"ok": True})

    def _upload(self) -> None:
        content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
        expected_formats = {"image/webp": "WEBP", "image/jpeg": "JPEG", "image/png": "PNG"}
        expected_format = expected_formats.get(content_type)
        if not expected_format:
            self._json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "فقط تصویر WebP، JPEG یا PNG پذیرفته می‌شود."})
            return
        try:
            data = self._read_body(MAX_UPLOAD_BYTES)
        except OverflowError as exc:
            self._json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": str(exc)})
            return

        create_og_preview = self.headers.get("X-Create-Og-Preview", "").strip().lower() == "true"
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(io.BytesIO(data)) as source:
                    if source.format != expected_format:
                        raise ValueError("پسوند و محتوای فایل تصویر با هم مطابقت ندارند.")
                    if source.width * source.height > 40_000_000:
                        raise ValueError("ابعاد تصویر بیش از حد بزرگ است.")
                    source.seek(0)
                    source.load()
                    image = ImageOps.exif_transpose(source).copy()
            has_alpha = "A" in image.getbands() or "transparency" in image.info
            image = image.convert("RGBA" if has_alpha else "RGB")
            image.thumbnail((1800, 1800), Image.Resampling.LANCZOS)
            webp_buffer = io.BytesIO()
            image.save(webp_buffer, format="WEBP", quality=82, method=6)
            webp_data = webp_buffer.getvalue()
            og_data = b""
            if create_og_preview:
                preview = ImageOps.fit(image.convert("RGB"), (1200, 630), method=Image.Resampling.LANCZOS)
                og_buffer = io.BytesIO()
                preview.save(og_buffer, format="JPEG", quality=84, optimize=True, progressive=True)
                og_data = og_buffer.getvalue()
        except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
            self._json(HTTPStatus.BAD_REQUEST, {"error": f"تصویر قابل‌خواندن نیست یا ابعاد نامعتبر دارد: {exc}"})
            return

        DATA_DIR.mkdir(parents=True, exist_ok=True)
        uploads_dir = ROOT / "assets" / "uploads"
        uploads_dir.mkdir(parents=True, exist_ok=True)
        filename = f"{secrets.token_hex(16)}.webp"
        (uploads_dir / filename).write_bytes(webp_data)
        response = {"url": f"/assets/uploads/{filename}", "bytes": len(webp_data), "format": "image/webp"}
        if og_data:
            og_filename = f"{filename[:-5]}-og.jpg"
            (uploads_dir / og_filename).write_bytes(og_data)
            response["og_url"] = f"/assets/uploads/{og_filename}"
        self._json(HTTPStatus.CREATED, response)


def main() -> None:
    if ADMIN_PASSWORD and len(ADMIN_PASSWORD) < 12:
        raise SystemExit("ADMIN_PASSWORD must be at least 12 characters.")
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    init_db()
    if not ADMIN_PASSWORD:
        print("WARNING: Admin panel disabled. Set ADMIN_PASSWORD in the server environment.")
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "4175"))
    server = ThreadingHTTPServer((host, port), BankVillaHandler)
    print(f"Bank Villa app listening on http://{host}:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
