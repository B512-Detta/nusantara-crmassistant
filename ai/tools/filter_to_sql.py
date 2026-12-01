"""Ubah prompt sales jadi filter terstruktur (tool calling) lalu SQL aman.

SQL selalu memakai bind parameter (tidak ada nilai user yang ditempel ke string SQL),
dan nama kolom diambil dari daftar tetap di file ini.
"""
from functools import lru_cache
from typing import List, Optional

import pandas as pd
from pydantic import BaseModel, Field
from sqlalchemy import bindparam, text

from ai.db import SCHEMA, get_engine

# kolom yang diambil dari tabel customers
SELECT_COLS = [
    "customer_id", "nama", "gender", "umur", "pekerjaan", "kota", "last_series",
    "last_purchase_date", "next_purchase_date", "propensity", "no_hp", "dealer_name",
    "segment_macro_level", "segment_micro_level",
]
# nilai kategorikal yang dikirim ke LLM supaya filter tidak mengarang nilai
CATEGORICAL_COLS = ("pekerjaan", "last_segment", "last_series", "kota", "region")


class RetargetingFilter(BaseModel):
    """Filter hasil terjemahan prompt user. Field kosong (None / []) = tidak difilter."""
    gender: Optional[str] = Field(None, description="'Laki Laki' atau 'Perempuan'")
    age_min: Optional[int] = Field(None, description="Umur minimum (tahun)")
    age_max: Optional[int] = Field(None, description="Umur maksimum (tahun)")
    pekerjaan: List[str] = Field(default_factory=list, description="Daftar pekerjaan")
    pengeluaran_min: Optional[int] = Field(None, description="Batas bawah pengeluaran bulanan (Rupiah)")
    last_segment: List[str] = Field(default_factory=list, description="Segmen motor terakhir: Cub, AT Low, AT Mid, AT High, Sport")
    last_series: List[str] = Field(default_factory=list, description="Series motor terakhir")
    kota: List[str] = Field(default_factory=list, description="Kota/kabupaten")
    region: List[str] = Field(default_factory=list, description="Region dealer")
    payment_method: Optional[str] = Field(None, description="'Kredit' atau 'Tunai'")
    lunas_only: Optional[bool] = Field(None, description="True jika hanya yang cicilannya sudah lunas")
    buying_cycle_status: List[str] = Field(default_factory=list, description="Hot, Medium, Low")
    propensity_min: Optional[float] = Field(None, description="Skor propensity minimum 0-1")
    limit: int = Field(100, description="Jumlah customer yang diminta (default 100, maks 500)")


# field filter -> (kondisi SQL, apakah list)
_CONDITIONS = {
    "gender": ('"gender" = :gender', False),
    "age_min": ('"umur" >= :age_min', False),
    "age_max": ('"umur" <= :age_max', False),
    "pekerjaan": ('"pekerjaan" IN :pekerjaan', True),
    "pengeluaran_min": ('"pengeluaran_value" > :pengeluaran_min', False),
    "last_segment": ('"last_segment" IN :last_segment', True),
    "last_series": ('"last_series" IN :last_series', True),
    "kota": ('"kota" IN :kota', True),
    "region": ('"region" IN :region', True),
    "payment_method": ('"last_payment_method" = :payment_method', False),
    "propensity_min": ('"propensity" >= :propensity_min', False),
}


def build_query(f: RetargetingFilter):
    """RetargetingFilter -> (statement SQLAlchemy, params). buying_cycle_status & limit diproses setelah skor."""
    where, params, expanding = [], {}, []
    for field, (cond, is_list) in _CONDITIONS.items():
        value = getattr(f, field)
        if value is None or (is_list and not value):
            continue
        where.append(cond)
        params[field] = list(value) if is_list else value
        if is_list:
            expanding.append(bindparam(field, expanding=True))
    if f.lunas_only:
        where.append('"sisa_tenor_bulan" = 0')

    cols = ", ".join(f'"{c}"' for c in SELECT_COLS)
    sql = f"SELECT {cols} FROM {SCHEMA}.customers"
    if where:
        sql += " WHERE " + " AND ".join(where)
    return text(sql).bindparams(*expanding), params


def fetch_customers(f: RetargetingFilter) -> pd.DataFrame:
    stmt, params = build_query(f)
    with get_engine().connect() as con:
        return pd.read_sql(stmt, con, params=params)


@lru_cache(maxsize=1)
def valid_values() -> dict:
    """Nilai unik kolom kategorikal (di-cache sekali per proses)."""
    out = {}
    with get_engine().connect() as con:
        for c in CATEGORICAL_COLS:
            rows = con.execute(text(f'SELECT DISTINCT "{c}" FROM {SCHEMA}.customers WHERE "{c}" IS NOT NULL ORDER BY 1'))
            out[c] = [r[0] for r in rows]
    return out
