"""Fitur 1 (retargeting re-purchase): filter SQL -> prioritas (tenor / umur motor tunai) + skor urgensi
-> urutkan -> potong limit -> offering (gaji & inflasi) + promo."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pandas as pd

from ai.tools.filter_to_sql import RetargetingFilter, fetch_ranked
from ai.tools.offering import _active_promos, add_offering, add_priority
from ai.tools.urgency_score import add_urgency

REFERENCE_DATE = date(2026, 11, 30)  # "hari ini" di dataset (data/DATA_DICTIONARY.md)

DISPLAY_COLS = [
    "kategori_prioritas", "tujuan_approach", "customer_id", "nama", "gender", "umur", "pekerjaan", "kota",
    "last_series", "last_payment_method", "last_purchase_date", "umur_motor_tahun", "sisa_tenor_bulan",
    "last_installment", "promo_sebelumnya", "estimasi_gaji", "cicilan_maks", "offering", "promo_disarankan",
    "buying_cycle_status", "urgency_score", "no_hp", "dealer_name",
]


def search_customers(f: RetargetingFilter, ref: date = REFERENCE_DATE) -> tuple[pd.DataFrame, int]:
    """Return (top-N customer terurut prioritas lalu skor urgensi, total yang cocok sebelum dipotong limit)."""
    limit = max(1, min(f.limit or 100, 500))
    # urutkan + potong di database (cepat), lalu hitung kolom tampilan hanya untuk <= 500 baris
    # threading: daftar promo aktif diambil paralel dengan query utama
    with ThreadPoolExecutor(max_workers=2) as pool:
        promo_job = pool.submit(_active_promos, ref)
        raw, total = fetch_ranked(f, ref, limit)   # urutan sudah final dari database
        promos = promo_job.result()
    df = add_priority(add_urgency(raw, ref), ref)
    out = add_offering(df, ref, promos)[DISPLAY_COLS].copy()
    out["last_purchase_date"] = pd.to_datetime(out["last_purchase_date"]).dt.strftime("%Y-%m-%d")
    out["sisa_tenor_bulan"] = out["sisa_tenor_bulan"].fillna(0).astype(int)
    out = out.reset_index(drop=True)
    out.insert(0, "ranking", range(1, len(out) + 1))  # urutan prioritas, ikut ke tabel & Excel
    return out, total


def summarize_for_llm(rows: pd.DataFrame, total: int) -> dict:
    """Ringkasan hasil yang dikirim ke LLM (bukan seluruh baris, supaya hemat token)."""
    if rows.empty:
        return {"total_cocok": total, "ditampilkan": 0}
    return {
        "total_cocok": total,
        "ditampilkan": len(rows),
        "kategori_prioritas": rows["kategori_prioritas"].value_counts().to_dict(),
        "metode_bayar": rows["last_payment_method"].value_counts().to_dict(),
        "gender": rows["gender"].value_counts().to_dict(),
        "rentang_umur": {"min": int(rows["umur"].min()), "max": int(rows["umur"].max()), "rata2": round(float(rows["umur"].mean()), 1)},
        "series_terbanyak": rows["last_series"].value_counts().head(3).to_dict(),
        "kota_terbanyak": rows["kota"].value_counts().head(3).to_dict(),
        "promo_disarankan": rows["promo_disarankan"].value_counts().head(3).to_dict(),
        "pernah_pakai_promo": int((rows["promo_sebelumnya"] != "-").sum()),
        "contoh_teratas": rows.head(3)[["nama", "kategori_prioritas", "last_series", "sisa_tenor_bulan",
                                         "umur_motor_tahun", "offering", "promo_disarankan"]].to_dict("records"),
    }
