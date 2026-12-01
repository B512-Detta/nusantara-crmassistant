"""Skor urgensi F4: 40% siklus beli, 30% segment_macro_level, 20% segment_micro_level, 10% propensity.
Status siklus beli: Hot +-14 hari, Medium +-28 hari, Low selebihnya.
Level segmen kecil = prioritas tinggi.
"""
from datetime import date

import pandas as pd

# rentang level di dataset (lihat data/DATA_DICTIONARY.md); konstan supaya skor tidak bergantung hasil filter
MACRO_LEVEL_MAX = 12
MICRO_LEVEL_MAX = 10
CYCLE_WEIGHT = {"Hot": 1.0, "Medium": 0.5, "Low": 0.0}


def buying_cycle_status(next_purchase_date: pd.Series, ref: date) -> pd.Series:
    days = (pd.to_datetime(next_purchase_date) - pd.Timestamp(ref)).dt.days.abs()
    return pd.cut(days, [-1, 14, 28, float("inf")], labels=["Hot", "Medium", "Low"]).astype(str)


def add_urgency(df: pd.DataFrame, ref: date) -> pd.DataFrame:
    """Tambah kolom buying_cycle_status dan urgency_score (0-1)."""
    df = df.copy()
    df["buying_cycle_status"] = buying_cycle_status(df["next_purchase_date"], ref)
    cycle = df["buying_cycle_status"].map(CYCLE_WEIGHT)
    macro = 1 - (df["segment_macro_level"] - 1) / (MACRO_LEVEL_MAX - 1)
    micro = 1 - (df["segment_micro_level"] - 1) / (MICRO_LEVEL_MAX - 1)
    df["urgency_score"] = (0.4 * cycle + 0.3 * macro + 0.2 * micro + 0.1 * df["propensity"]).round(3)
    return df
