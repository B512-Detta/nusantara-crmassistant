from datetime import date

import pandas as pd

from ai.tools.filter_to_sql import RetargetingFilter, build_query
from ai.tools.urgency_score import add_urgency, buying_cycle_status

REF = date(2026, 11, 30)


def test_buying_cycle_status_batas_hari():
    s = pd.Series(["2026-11-30", "2026-12-14", "2026-12-15", "2026-11-02", "2026-10-31"])
    assert buying_cycle_status(s, REF).tolist() == ["Hot", "Hot", "Medium", "Medium", "Low"]


def test_urgency_score_bobot():
    df = pd.DataFrame({
        "next_purchase_date": ["2026-11-30", "2025-01-01"],
        "segment_macro_level": [1, 12],
        "segment_micro_level": [1, 10],
        "propensity": [1.0, 0.0],
    })
    out = add_urgency(df, REF)
    assert out["urgency_score"].tolist() == [1.0, 0.0]  # paling prioritas vs paling rendah


def test_build_query_pakai_bind_parameter():
    f = RetargetingFilter(age_min=30, pekerjaan=["Pegawai Swasta"], kota=["Kota Bekasi'; DROP TABLE x;--"], lunas_only=True)
    stmt, params = build_query(f)
    sql = str(stmt)
    assert "DROP TABLE" not in sql  # nilai user tidak masuk ke string SQL
    assert params["kota"] == ["Kota Bekasi'; DROP TABLE x;--"]
    assert '"umur" >= :age_min' in sql and '"sisa_tenor_bulan" = 0' in sql


def test_build_query_tanpa_filter():
    stmt, params = build_query(RetargetingFilter())
    assert "WHERE" not in str(stmt) and params == {}
