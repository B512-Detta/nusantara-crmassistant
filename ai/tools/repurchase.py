"""Fitur 1 (retargeting re-purchase): filter SQL -> skor urgensi -> urutkan -> potong limit."""
from datetime import date

import pandas as pd

from ai.tools.filter_to_sql import RetargetingFilter, fetch_customers
from ai.tools.urgency_score import add_urgency

REFERENCE_DATE = date(2026, 11, 30)  # "hari ini" di dataset (data/DATA_DICTIONARY.md)

DISPLAY_COLS = [
    "customer_id", "nama", "gender", "umur", "pekerjaan", "kota", "last_series",
    "last_purchase_date", "next_purchase_date", "buying_cycle_status", "propensity",
    "urgency_score", "no_hp", "dealer_name",
]


def search_customers(f: RetargetingFilter, ref: date = REFERENCE_DATE) -> tuple[pd.DataFrame, int]:
    """Return (top-N customer terurut skor urgensi, total yang cocok sebelum dipotong limit)."""
    df = add_urgency(fetch_customers(f), ref)
    if f.buying_cycle_status:
        df = df[df["buying_cycle_status"].isin(f.buying_cycle_status)]
    total = len(df)
    limit = max(1, min(f.limit or 100, 500))
    out = df.sort_values("urgency_score", ascending=False).head(limit)[DISPLAY_COLS].copy()
    for c in ("last_purchase_date", "next_purchase_date"):
        out[c] = pd.to_datetime(out[c]).dt.strftime("%Y-%m-%d")
    return out.reset_index(drop=True), total


def summarize_for_llm(rows: pd.DataFrame, total: int) -> dict:
    """Ringkasan hasil yang dikirim ke LLM (bukan seluruh baris, supaya hemat token)."""
    if rows.empty:
        return {"total_cocok": total, "ditampilkan": 0}
    return {
        "total_cocok": total,
        "ditampilkan": len(rows),
        "gender": rows["gender"].value_counts().to_dict(),
        "rentang_umur": {"min": int(rows["umur"].min()), "max": int(rows["umur"].max()), "rata2": round(float(rows["umur"].mean()), 1)},
        "pekerjaan_terbanyak": rows["pekerjaan"].value_counts().head(3).to_dict(),
        "series_terbanyak": rows["last_series"].value_counts().head(3).to_dict(),
        "kota_terbanyak": rows["kota"].value_counts().head(3).to_dict(),
        "status_buying_cycle": rows["buying_cycle_status"].value_counts().to_dict(),
        "contoh_teratas": rows.head(3)[["nama", "umur", "kota", "last_series", "urgency_score"]].to_dict("records"),
    }
