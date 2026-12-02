"""Fitur 2 (lead drop): filter terstruktur dari prompt -> SQL aman (read-only, whitelist, bind parameter) -> lead drop.

Aturan keamanan:
- Hanya SELECT dari tabel `leads` dengan `status = 'Drop'` (konstanta, bukan dari LLM).
- Nama kolom diambil dari daftar tetap di file ini; semua nilai dari user/LLM lewat bind parameter.
- LLM tidak pernah menulis SQL; ia hanya mengisi field `DropFilter`.
"""
from datetime import date
from functools import lru_cache
from typing import List, Optional

import pandas as pd
from pydantic import BaseModel, Field
from sqlalchemy import bindparam, text

from ai.db import SCHEMA, get_engine

REFERENCE_DATE = date(2026, 11, 30)  # "hari ini" di dataset (data/DATA_DICTIONARY.md)
DEFAULT_MONTHS = 3                   # dipakai bila user tidak menyebut periode (dinyatakan eksplisit di jawaban)
PERIOD_COL = "tanggal_update"        # tanggal lead di-drop (selalu setelah tanggal_lead); dipakai untuk filter periode
MAX_LIMIT = 500

# kolom yang diambil dari tabel leads (whitelist)
SELECT_COLS = [
    "lead_id", "nama", "umur", "pekerjaan", "kota", "model_diminati", "sumber_lead",
    "rencana_bayar", "tahap_terakhir", "alasan_drop", "tanggal_lead", "tanggal_update", "no_hp",
    "dealer_code", "catatan_sales",
    "rentang_umur", "pengeluaran_range", "ring_area",  # dipakai analisis kemiripan (tidak ditampilkan di tabel)
]
# kolom yang dikirim ke frontend (catatan_sales terlalu panjang; kolom demografi hanya untuk analisis)
_NOT_DISPLAYED = {"catatan_sales", "rentang_umur", "pengeluaran_range", "ring_area"}
DISPLAY_COLS = [c for c in SELECT_COLS if c not in _NOT_DISPLAYED]
# nilai kategorikal yang dikirim ke LLM supaya filter tidak mengarang nilai
CATEGORICAL_COLS = ("kota", "model_diminati", "alasan_drop", "sumber_lead", "pekerjaan", "rencana_bayar")


class DropFilter(BaseModel):
    """Filter hasil terjemahan prompt user. Field kosong (None / []) = tidak difilter."""
    last_n_months: Optional[int] = Field(None, description="Periode relatif: N bulan terakhir (mis. '3 bulan terakhir' -> 3)")
    date_from: Optional[date] = Field(None, description="Periode absolut: tanggal awal (YYYY-MM-DD)")
    date_to: Optional[date] = Field(None, description="Periode absolut: tanggal akhir (YYYY-MM-DD)")
    kota: List[str] = Field(default_factory=list, description="Kota/kabupaten")
    dealer_code: List[str] = Field(default_factory=list, description="Kode dealer")
    model_diminati: List[str] = Field(default_factory=list, description="Model motor yang diminati")
    alasan_drop: List[str] = Field(default_factory=list, description="Alasan drop")
    sumber_lead: List[str] = Field(default_factory=list, description="Sumber lead")
    pekerjaan: List[str] = Field(default_factory=list, description="Pekerjaan")
    age_min: Optional[int] = Field(None, description="Umur minimum")
    age_max: Optional[int] = Field(None, description="Umur maksimum")
    rencana_bayar: Optional[str] = Field(None, description="'Kredit' atau 'Tunai'")
    limit: int = Field(100, description="Jumlah lead yang ditampilkan di tabel (default 100, maks 500)")


def resolve_period(f: DropFilter, ref: date = REFERENCE_DATE) -> tuple[date, date, bool]:
    """Return (mulai, akhir, is_default). Prioritas: tanggal absolut > N bulan terakhir > default 3 bulan."""
    if f.date_from or f.date_to:
        start = f.date_from or date(2000, 1, 1)
        end = f.date_to or ref
        if start > end:
            start, end = end, start
        return start, end, False
    months, is_default = (f.last_n_months, False) if f.last_n_months and f.last_n_months > 0 else (DEFAULT_MONTHS, True)
    start = (pd.Timestamp(ref) - pd.DateOffset(months=months)).date()
    return start, ref, is_default


def describe_filter(f: DropFilter, ref: date = REFERENCE_DATE) -> dict:
    """Ringkasan filter yang benar-benar dipakai (disebut di jawaban)."""
    start, end, is_default = resolve_period(f, ref)
    used = {k: v for k, v in f.model_dump(exclude={"limit", "last_n_months", "date_from", "date_to"}).items() if v not in (None, [])}
    return {"periode": f"{start} s/d {end}", "periode_default": is_default, **used}


# field filter -> (kondisi SQL, apakah list)
_CONDITIONS = {
    "kota": ('"kota" IN :kota', True),
    "dealer_code": ('"dealer_code" IN :dealer_code', True),
    "model_diminati": ('"model_diminati" IN :model_diminati', True),
    "alasan_drop": ('"alasan_drop" IN :alasan_drop', True),
    "sumber_lead": ('"sumber_lead" IN :sumber_lead', True),
    "pekerjaan": ('"pekerjaan" IN :pekerjaan', True),
    "age_min": ('"umur" >= :age_min', False),
    "age_max": ('"umur" <= :age_max', False),
    "rencana_bayar": ('"rencana_bayar" = :rencana_bayar', False),
}


def build_query(f: DropFilter, status: str = "Drop", ref: date = REFERENCE_DATE):
    """DropFilter -> (statement SQLAlchemy, params). Selalu SELECT, selalu difilter status + periode."""
    start, end, _ = resolve_period(f, ref)
    where = ['"status" = :status', f'"{PERIOD_COL}" >= :period_start', f'"{PERIOD_COL}" <= :period_end']
    params: dict = {"status": status, "period_start": start, "period_end": end}
    expanding = []
    for field, (cond, is_list) in _CONDITIONS.items():
        value = getattr(f, field)
        if value is None or (is_list and not value):
            continue
        where.append(cond)
        params[field] = list(value) if is_list else value
        if is_list:
            expanding.append(bindparam(field, expanding=True))
    cols = ", ".join(f'"{c}"' for c in SELECT_COLS)
    sql = f'SELECT {cols} FROM {SCHEMA}.leads WHERE ' + " AND ".join(where) + f' ORDER BY "{PERIOD_COL}" DESC, "lead_id"'
    return text(sql).bindparams(*expanding), params


def fetch_leads(f: DropFilter, status: str = "Drop", ref: date = REFERENCE_DATE) -> pd.DataFrame:
    stmt, params = build_query(f, status, ref)
    with get_engine().connect() as con:
        return pd.read_sql(stmt, con, params=params)


def summarize(df: pd.DataFrame) -> dict:
    """Hitungan per alasan drop, kota, sumber lead, dan tren bulanan. Angka selalu dihitung kode, bukan LLM."""
    if df.empty:
        return {"total": 0}
    month = pd.to_datetime(df[PERIOD_COL]).dt.strftime("%Y-%m")
    return {
        "total": int(len(df)),
        "per_alasan_drop": df["alasan_drop"].value_counts().to_dict(),
        "per_kota": df["kota"].value_counts().to_dict(),
        "per_sumber_lead": df["sumber_lead"].value_counts().to_dict(),
        "per_model": df["model_diminati"].value_counts().head(5).to_dict(),
        "tren_bulanan": month.value_counts().sort_index().to_dict(),
    }


def search_drop_leads(f: DropFilter, ref: date = REFERENCE_DATE) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Return (semua lead cocok, baris untuk tabel [dipotong limit], ringkasan)."""
    df = fetch_leads(f, "Drop", ref)
    limit = max(1, min(f.limit or 100, MAX_LIMIT))
    shown = df.head(limit)[DISPLAY_COLS].copy()
    for c in ("tanggal_lead", "tanggal_update"):
        shown[c] = pd.to_datetime(shown[c]).dt.strftime("%Y-%m-%d")
    return df, shown.reset_index(drop=True), summarize(df)


@lru_cache(maxsize=1)
def valid_values() -> dict:
    """Nilai unik kolom kategorikal leads (di-cache sekali per proses)."""
    out = {}
    with get_engine().connect() as con:
        for c in CATEGORICAL_COLS:
            rows = con.execute(text(f'SELECT DISTINCT "{c}" FROM {SCHEMA}.leads WHERE "{c}" IS NOT NULL ORDER BY 1'))
            out[c] = [r[0] for r in rows]
    return out
