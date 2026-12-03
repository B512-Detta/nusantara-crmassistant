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
    "last_segment", "last_payment_method", "sisa_tenor_bulan", "last_installment", "pengeluaran_value",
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
    prioritas: List[str] = Field(default_factory=list, description=(
        "Kategori prioritas: 'Tenor hampir lunas', 'Kredit sudah lunas', 'Tunai >= 4 tahun', 'Lainnya'. "
        "Isi hanya jika user meminta kelompok tertentu"))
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


def fetch_ranked(f: RetargetingFilter, ref, limit: int) -> tuple[pd.DataFrame, int]:
    """Urutkan & potong di database (tidak menarik semua baris ke Python).
    Rumus sama dengan ai/tools/urgency_score.py dan ai/tools/offering.py (add_priority).
    Return (top-N baris, total yang cocok)."""
    from ai.tools.offering import CASH_MIN_TAHUN, CASH_TARGET_TAHUN, TENOR_HAMPIR_LUNAS
    from ai.tools.urgency_score import MACRO_LEVEL_MAX, MICRO_LEVEL_MAX

    inner, params = build_query(f)
    params.update(ref=ref, lim=limit, tl=TENOR_HAMPIR_LUNAS, cmin=CASH_MIN_TAHUN, ctgt=CASH_TARGET_TAHUN)
    outer_where, extra = [], []
    if f.buying_cycle_status:
        outer_where.append("buying_cycle_status IN :bcs")
        params["bcs"] = list(f.buying_cycle_status)
        extra.append(bindparam("bcs", expanding=True))
    if f.prioritas:
        outer_where.append("kategori_prioritas IN :prio")
        params["prio"] = list(f.prioritas)
        extra.append(bindparam("prio", expanding=True))

    sql = f"""
    WITH b AS (
        SELECT c.*,
               ROUND(((CAST(:ref AS date) - CAST(c.last_purchase_date AS date)) / 365.25)::numeric, 1) AS umur_motor,
               ABS(CAST(c.next_purchase_date AS date) - CAST(:ref AS date)) AS cycle_days,
               COALESCE(c.sisa_tenor_bulan, 0) AS sisa
        FROM ({inner.text}) c
    ), k AS (
        SELECT b.*,
            CASE WHEN last_payment_method = 'Tunai' AND umur_motor >= :cmin THEN 'Tunai >= 4 tahun'
                 WHEN last_payment_method <> 'Tunai' AND sisa BETWEEN 1 AND :tl THEN 'Tenor hampir lunas'
                 WHEN last_payment_method <> 'Tunai' AND sisa = 0 THEN 'Kredit sudah lunas'
                 ELSE 'Lainnya' END AS kategori_prioritas,
            CASE WHEN cycle_days <= 14 THEN 'Hot' WHEN cycle_days <= 28 THEN 'Medium' ELSE 'Low' END AS buying_cycle_status,
            ROUND((0.4 * CASE WHEN cycle_days <= 14 THEN 1 WHEN cycle_days <= 28 THEN 0.5 ELSE 0 END
                 + 0.3 * (1 - (segment_macro_level - 1) / {MACRO_LEVEL_MAX - 1}.0)
                 + 0.2 * (1 - (segment_micro_level - 1) / {MICRO_LEVEL_MAX - 1}.0)
                 + 0.1 * propensity)::numeric, 3) AS urgency_sql,
            CASE WHEN last_payment_method = 'Tunai' THEN ABS(:ctgt - umur_motor) * 12 ELSE sisa END AS jarak
        FROM b
    )
    , top AS (
        SELECT *, COUNT(*) OVER () AS total_cocok,
               ROW_NUMBER() OVER (ORDER BY
                   CASE kategori_prioritas WHEN 'Lainnya' THEN 2 WHEN 'Kredit sudah lunas' THEN 1 ELSE 0 END,
                   jarak, urgency_sql DESC, customer_id) AS urutan
        FROM k
        {"WHERE " + " AND ".join(outer_where) if outer_where else ""}
        ORDER BY urutan
        LIMIT :lim
    )
    -- promo transaksi terakhir, sekalian di query yang sama (hemat 1x bolak-balik ke database)
    SELECT top.*, lp.promo_sebelumnya
    FROM top
    LEFT JOIN LATERAL (
        SELECT COALESCE(p.nama_promo, t.promo_id) AS promo_sebelumnya
        FROM {SCHEMA}.transactions t LEFT JOIN {SCHEMA}.promos p ON p.promo_id = t.promo_id
        WHERE t.customer_id = top.customer_id
        ORDER BY t.purchase_date DESC LIMIT 1
    ) lp ON TRUE
    ORDER BY top.urutan"""
    stmt = text(sql).bindparams(*inner._bindparams.values(), *extra)
    with get_engine().connect() as con:
        df = pd.read_sql(stmt, con, params=params)
    total = int(df["total_cocok"].iloc[0]) if len(df) else 0
    return df[SELECT_COLS + ["promo_sebelumnya"]], total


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
