"""Tabel app_users: user aplikasi + role (admin / sales)."""
import os

from sqlalchemy import text

from ai.db import SCHEMA, get_engine
from backend.services.security import hash_password, verify_password

ROLES = ("admin", "sales")
_PUBLIC_COLS = "username, nama, role, is_active, created_at"

DDL = f"""
CREATE TABLE IF NOT EXISTS {SCHEMA}.app_users (
    username      TEXT PRIMARY KEY,
    nama          TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('admin', 'sales')),
    password_hash TEXT NOT NULL,
    is_active     BOOLEAN NOT NULL DEFAULT TRUE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
)
"""


def init_table():
    """Buat tabel bila belum ada, dan admin awal (ADMIN_USERNAME / ADMIN_PASSWORD di .env) bila belum ada admin."""
    with get_engine().begin() as con:
        con.execute(text(DDL))
        has_admin = con.execute(text(f"SELECT 1 FROM {SCHEMA}.app_users WHERE role = 'admin' LIMIT 1")).first()
    if not has_admin:
        username = os.getenv("ADMIN_USERNAME", "admin")
        password = os.getenv("ADMIN_PASSWORD")
        if not password:
            print("[users] Belum ada admin. Isi ADMIN_PASSWORD di .env lalu restart backend untuk membuat admin awal.")
            return
        create_user(username, "Administrator", "admin", password)
        print(f"[users] Admin awal '{username}' dibuat.")


def _row(r) -> dict:
    d = dict(r._mapping)
    if d.get("created_at"):
        d["created_at"] = d["created_at"].isoformat()
    return d


def list_users() -> list[dict]:
    with get_engine().connect() as con:
        rows = con.execute(text(f"SELECT {_PUBLIC_COLS} FROM {SCHEMA}.app_users ORDER BY role, username"))
        return [_row(r) for r in rows]


def get_user(username: str) -> dict | None:
    with get_engine().connect() as con:
        r = con.execute(text(f"SELECT {_PUBLIC_COLS} FROM {SCHEMA}.app_users WHERE username = :u"),
                        {"u": username}).first()
        return _row(r) if r else None


def authenticate(username: str, password: str) -> dict | None:
    with get_engine().connect() as con:
        r = con.execute(text(f"SELECT {_PUBLIC_COLS}, password_hash FROM {SCHEMA}.app_users WHERE username = :u"),
                        {"u": username}).first()
    if not r or not r.is_active or not verify_password(password, r.password_hash):
        return None
    user = _row(r)
    user.pop("password_hash")
    return user


def create_user(username: str, nama: str, role: str, password: str) -> dict:
    with get_engine().begin() as con:
        con.execute(text(f"""INSERT INTO {SCHEMA}.app_users (username, nama, role, password_hash)
                             VALUES (:u, :n, :r, :p)"""),
                    {"u": username, "n": nama, "r": role, "p": hash_password(password)})
    return get_user(username)


def update_user(username: str, nama: str | None = None, role: str | None = None,
                password: str | None = None, is_active: bool | None = None) -> dict | None:
    sets, params = [], {"u": username}
    if nama is not None:
        sets.append("nama = :n"); params["n"] = nama
    if role is not None:
        sets.append("role = :r"); params["r"] = role
    if password:
        sets.append("password_hash = :p"); params["p"] = hash_password(password)
    if is_active is not None:
        sets.append("is_active = :a"); params["a"] = is_active
    if sets:
        with get_engine().begin() as con:
            con.execute(text(f"UPDATE {SCHEMA}.app_users SET {', '.join(sets)} WHERE username = :u"), params)
    return get_user(username)


def delete_user(username: str) -> bool:
    with get_engine().begin() as con:
        return con.execute(text(f"DELETE FROM {SCHEMA}.app_users WHERE username = :u"), {"u": username}).rowcount > 0


def count_active_admins(exclude: str | None = None) -> int:
    with get_engine().connect() as con:
        return con.execute(text(f"""SELECT COUNT(*) FROM {SCHEMA}.app_users
                                    WHERE role = 'admin' AND is_active AND username <> :x"""),
                           {"x": exclude or ""}).scalar()
