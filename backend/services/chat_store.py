"""Tabel chat_history: riwayat chat semua chatbot (kind = 'retargeting', 'approach', ...).

Yang disimpan: pertanyaan, jawaban, filter (JSON), jumlah hasil. Baris tabel customer TIDAK disimpan;
tabel ditampilkan ulang dengan menjalankan filternya lagi.
"""
import json
from datetime import date, timedelta

from sqlalchemy import text

from ai.db import SCHEMA, get_engine

DDL = [
    f"""CREATE TABLE IF NOT EXISTS {SCHEMA}.chat_history (
        id          BIGSERIAL PRIMARY KEY,
        username    TEXT NOT NULL,
        kind        TEXT NOT NULL,
        question    TEXT NOT NULL,
        answer      TEXT NOT NULL,
        filter      JSONB,
        total       INTEGER,
        shown       INTEGER,
        created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
    )""",
    f"CREATE INDEX IF NOT EXISTS ix_chat_history_user_kind ON {SCHEMA}.chat_history (username, kind, created_at)",
]


def init_table():
    with get_engine().begin() as con:
        for stmt in DDL:
            con.execute(text(stmt))


def _row(r) -> dict:
    d = dict(r._mapping)
    d["created_at"] = d["created_at"].isoformat()
    return d


def save(username: str, kind: str, question: str, answer: str,
         filter_: dict | None = None, total: int | None = None, shown: int | None = None) -> int:
    with get_engine().begin() as con:
        return con.execute(text(f"""
            INSERT INTO {SCHEMA}.chat_history (username, kind, question, answer, filter, total, shown)
            VALUES (:u, :k, :q, :a, CAST(:f AS JSONB), :t, :s) RETURNING id"""),
            {"u": username, "k": kind, "q": question, "a": answer,
             "f": json.dumps(filter_) if filter_ is not None else None, "t": total, "s": shown}).scalar()


def list_for_user(username: str, kind: str, limit: int = 100) -> list[dict]:
    """Chat milik satu user (urut lama -> baru), untuk ditampilkan di halaman chatbot."""
    with get_engine().connect() as con:
        rows = con.execute(text(f"""
            SELECT * FROM (
                SELECT id, question, answer, filter, total, shown, created_at
                FROM {SCHEMA}.chat_history WHERE username = :u AND kind = :k
                ORDER BY created_at DESC LIMIT :n
            ) t ORDER BY created_at"""), {"u": username, "k": kind, "n": limit})
        return [_row(r) for r in rows]


def last_turn(username: str, kind: str) -> dict | None:
    """Percakapan terakhir + filter terakhir yang pernah dipakai (konteks untuk LLM)."""
    with get_engine().connect() as con:
        last = con.execute(text(f"""SELECT question, answer FROM {SCHEMA}.chat_history
                                    WHERE username = :u AND kind = :k ORDER BY created_at DESC LIMIT 1"""),
                           {"u": username, "k": kind}).first()
        if not last:
            return None
        f = con.execute(text(f"""SELECT filter FROM {SCHEMA}.chat_history
                                 WHERE username = :u AND kind = :k AND filter IS NOT NULL
                                 ORDER BY created_at DESC LIMIT 1"""), {"u": username, "k": kind}).scalar()
    return {"question": last.question, "answer": last.answer, "filter": f}


def grouped_by_user(kind: str, q: str | None = None, date_from: date | None = None,
                    date_to: date | None = None, limit_per_user: int = 200) -> list[dict]:
    """Riwayat untuk halaman History admin, dikelompokkan per user (user dengan chat terbaru di atas)."""
    where, params = ["h.kind = :k"], {"k": kind, "n": limit_per_user}
    if q:
        where.append("(h.question ILIKE :q OR h.answer ILIKE :q OR h.username ILIKE :q)")
        params["q"] = f"%{q}%"
    if date_from:
        where.append("h.created_at >= :df"); params["df"] = date_from
    if date_to:
        where.append("h.created_at < :dt"); params["dt"] = date_to + timedelta(days=1)
    sql = f"""
        SELECT * FROM (
            SELECT h.id, h.username, COALESCE(u.nama, h.username) AS nama, u.role,
                   h.question, h.answer, h.filter, h.total, h.shown, h.created_at,
                   ROW_NUMBER() OVER (PARTITION BY h.username ORDER BY h.created_at DESC) AS rn
            FROM {SCHEMA}.chat_history h
            LEFT JOIN {SCHEMA}.app_users u ON u.username = h.username
            WHERE {' AND '.join(where)}
        ) t WHERE rn <= :n ORDER BY created_at DESC"""
    groups: dict[str, dict] = {}
    with get_engine().connect() as con:
        for r in con.execute(text(sql), params):
            d = _row(r)
            g = groups.setdefault(d["username"], {
                "username": d["username"], "nama": d["nama"], "role": d["role"],
                "count": 0, "last_at": d["created_at"], "items": [],
            })
            g["count"] += 1
            g["items"].append({k: d[k] for k in ("id", "question", "answer", "filter", "total", "shown", "created_at")})
    return list(groups.values())
