import re
from datetime import date

import pandas as pd
import pytest

from ai.tools.drop_filter import DropFilter, build_query, describe_filter, resolve_period, summarize

REF = date(2026, 11, 30)


def test_periode_relatif_3_bulan():
    assert resolve_period(DropFilter(last_n_months=3), REF) == (date(2026, 8, 30), REF, False)


def test_periode_relatif_6_bulan_lintas_tahun():
    assert resolve_period(DropFilter(last_n_months=6), REF)[0] == date(2026, 5, 30)


def test_periode_absolut_menang_atas_relatif():
    f = DropFilter(last_n_months=3, date_from=date(2026, 1, 1), date_to=date(2026, 3, 31))
    assert resolve_period(f, REF) == (date(2026, 1, 1), date(2026, 3, 31), False)


def test_periode_terbalik_ditukar():
    assert resolve_period(DropFilter(date_from=date(2026, 5, 1), date_to=date(2026, 2, 1)), REF)[:2] == (date(2026, 2, 1), date(2026, 5, 1))


def test_periode_tidak_disebut_pakai_default_dan_ditandai():
    start, end, is_default = resolve_period(DropFilter(), REF)
    assert is_default and end == REF and start == date(2026, 8, 30)
    assert describe_filter(DropFilter(), REF)["periode_default"] is True


def test_periode_tidak_valid_jatuh_ke_default():
    assert resolve_period(DropFilter(last_n_months=0), REF)[2] is True
    assert resolve_period(DropFilter(last_n_months=-2), REF)[2] is True


def test_query_hanya_select_dan_status_drop_terkunci():
    stmt, params = build_query(DropFilter(kota=["Kota Bandung"]), ref=REF)
    sql = str(stmt)
    assert sql.startswith("SELECT ")
    for kata in ("INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "TRUNCATE", "CREATE", "GRANT"):
        assert not re.search(rf"\b{kata}\b", sql, re.IGNORECASE)  # kata utuh; "tanggal_update" bukan perintah UPDATE
    assert ";" not in sql
    assert '"status" = :status' in sql and params["status"] == "Drop"
    assert params["kota"] == ["Kota Bandung"]


def test_query_nilai_user_tidak_masuk_string_sql():
    f = DropFilter(kota=["Bandung'; DROP TABLE leads;--"], rencana_bayar="x' OR '1'='1")
    stmt, params = build_query(f, ref=REF)
    assert "DROP TABLE" not in str(stmt) and "OR '1'" not in str(stmt)
    assert params["kota"] == ["Bandung'; DROP TABLE leads;--"]


def test_query_tanpa_filter_tetap_ada_status_dan_periode():
    stmt, params = build_query(DropFilter(), ref=REF)
    assert set(params) == {"status", "period_start", "period_end"}
    assert '"tanggal_update" >= :period_start' in str(stmt)


def test_query_filter_lengkap():
    f = DropFilter(last_n_months=3, kota=["Kota Bandung"], alasan_drop=["DP terlalu besar"], age_min=25, age_max=35, sumber_lead=["WhatsApp"])
    sql = str(build_query(f, ref=REF)[0])
    for frag in ('"kota" IN', '"alasan_drop" IN', '"umur" >= :age_min', '"umur" <= :age_max', '"sumber_lead" IN'):
        assert frag in sql


def test_status_lain_hanya_lewat_argumen_kode_bukan_filter():
    assert "status" not in DropFilter.model_fields  # LLM tidak bisa mengubah status


def test_summarize_hitungan_benar():
    df = pd.DataFrame({
        "alasan_drop": ["DP terlalu besar", "DP terlalu besar", "Menunda pembelian"],
        "kota": ["Kota Bandung"] * 3,
        "sumber_lead": ["WhatsApp", "Walk-in", "WhatsApp"],
        "model_diminati": ["A", "A", "B"],
        "tanggal_update": ["2026-09-01", "2026-09-15", "2026-10-02"],
    })
    s = summarize(df)
    assert s["total"] == 3
    assert s["per_alasan_drop"] == {"DP terlalu besar": 2, "Menunda pembelian": 1}
    assert s["tren_bulanan"] == {"2026-09": 2, "2026-10": 1}


def test_summarize_kosong():
    assert summarize(pd.DataFrame()) == {"total": 0}
