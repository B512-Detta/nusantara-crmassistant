"""Koneksi Postgres (DATABASE_URL di .env)."""
import os
from functools import lru_cache

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

load_dotenv()

SCHEMA = os.getenv("DB_SCHEMA", "public")


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL belum di-set di .env")
    return create_engine(
        url,
        pool_pre_ping=True,   # cek koneksi sebelum dipakai (buang koneksi mati)
        pool_recycle=300,     # pooler Supabase memutus koneksi idle -> perbarui tiap 5 menit
        connect_args={
            "connect_timeout": 10,
            "keepalives": 1, "keepalives_idle": 30, "keepalives_interval": 10, "keepalives_count": 3,
        },
    )
