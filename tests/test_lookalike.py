from datetime import date

import pandas as pd

from ai.tools.drop_filter import DropFilter
from ai.tools.lookalike import (
    analyze, baseline_filter, compare_distributions, dominant_profile, score_leads, usable_attrs,
)

REF = date(2026, 11, 30)


def _deal():
    return pd.DataFrame({
        "rentang_umur": ["31-35 Tahun"] * 3 + ["26-30 Tahun"],
        "pekerjaan": ["Pegawai Swasta"] * 3 + ["PNS"],
        "rencana_bayar": ["Kredit"] * 4,
    })


def _drop():
    return pd.DataFrame({
        "lead_id": ["A", "B", "C", "D"],
        "rentang_umur": ["31-35 Tahun", "31-35 Tahun", "26-30 Tahun", "41-45 Tahun"],
        "pekerjaan": ["Pegawai Swasta", "PNS", "PNS", "Buruh Pabrik"],
        "rencana_bayar": ["Kredit", "Kredit", "Tunai", "Tunai"],
        "tanggal_update": ["2026-10-01", "2026-10-02", "2026-10-03", "2026-10-04"],
    })


def test_profil_dominan_deal():
    p = dominant_profile(_deal(), ["rentang_umur", "pekerjaan", "rencana_bayar"])
    assert p["rentang_umur"] == {"nilai": "31-35 Tahun", "pct": 75.0}
    assert p["pekerjaan"]["nilai"] == "Pegawai Swasta" and p["rencana_bayar"]["pct"] == 100.0


def test_profil_seri_urut_abjad_stabil():
    deal = pd.DataFrame({"pekerjaan": ["PNS", "Buruh Pabrik"]})
    assert dominant_profile(deal, ["pekerjaan"])["pekerjaan"]["nilai"] == "Buruh Pabrik"


def test_skor_kemiripan_jumlah_atribut_cocok():
    profile = dominant_profile(_deal(), ["rentang_umur", "pekerjaan", "rencana_bayar"])
    out = score_leads(_drop(), profile).set_index("lead_id")
    assert out.loc["A", "skor_kemiripan"] == 100  # 3 dari 3 cocok
    assert out.loc["B", "skor_kemiripan"] == 67   # umur + rencana bayar
    assert out.loc["C", "skor_kemiripan"] == 0
    assert out.loc["B", "atribut_cocok"] == "Rentang umur, Rencana bayar"
    assert list(score_leads(_drop(), profile)["lead_id"])[0] == "A"  # urut skor tertinggi


def test_skor_tanpa_profil_nol():
    assert (score_leads(_drop(), {})["skor_kemiripan"] == 0).all()


def test_perbandingan_distribusi_persen_dan_selisih():
    c = compare_distributions(_deal(), _drop(), ["pekerjaan"])["pekerjaan"]
    pns = next(r for r in c["nilai"] if r["nilai"] == "PNS")
    assert pns == {"nilai": "PNS", "pct_deal": 25.0, "pct_drop": 50.0, "selisih": -25.0}
    swasta = next(r for r in c["nilai"] if r["nilai"] == "Pegawai Swasta")
    assert swasta["pct_deal"] == 75.0 and swasta["pct_drop"] == 25.0 and c["gap"] == 50.0


def test_atribut_konstan_tidak_dipakai():
    d = _drop().assign(kota="Kota Bandung")
    assert "kota" not in usable_attrs(d, ["kota", "pekerjaan"]) and "pekerjaan" in usable_attrs(d, ["kota", "pekerjaan"])


def test_baseline_default_sama_dengan_periode_drop():
    f = DropFilter(last_n_months=3, kota=["Kota Bandung"], pekerjaan=["PNS"], alasan_drop=["DP terlalu besar"])
    bf, same = baseline_filter(f, ref=REF)
    assert same and (bf.date_from, bf.date_to) == (date(2026, 8, 30), REF)
    assert bf.kota == ["Kota Bandung"] and bf.pekerjaan == [] and bf.alasan_drop == []  # hanya cakupan wilayah ikut


def test_baseline_periode_dari_user():
    bf, same = baseline_filter(DropFilter(last_n_months=3), date(2026, 1, 1), date(2026, 3, 31), ref=REF)
    assert not same and (bf.date_from, bf.date_to) == (date(2026, 1, 1), date(2026, 3, 31))


def test_analyze_error_bila_data_kosong():
    assert "error" in analyze(pd.DataFrame(), _deal())
    assert "error" in analyze(_drop(), pd.DataFrame())


def test_analyze_utuh():
    res = analyze(_drop(), _deal())
    assert res["total_drop"] == 4 and res["total_deal"] == 4
    assert res["scored"].iloc[0]["lead_id"] == "A" and set(res["profile"]) == set(res["attrs"])


def test_ranking_dan_apply_ranking_urutan_sama_dengan_tampilan():
    from ai.tools.lookalike import apply_ranking, make_ranking
    scored = score_leads(_drop(), dominant_profile(_deal(), ["rentang_umur", "pekerjaan", "rencana_bayar"]))
    ranking = make_ranking(scored)
    shuffled = _drop().sample(frac=1, random_state=1)  # urutan data mentah berbeda dari urutan skor
    out = apply_ranking(shuffled, ranking, 2)
    assert list(out["lead_id"]) == list(scored["lead_id"].head(2))  # persis 2 teratas yang tampil, urutan sama
    assert list(out["skor_kemiripan"]) == list(scored["skor_kemiripan"].head(2))
    assert "atribut_cocok" in out.columns


def test_apply_ranking_lewati_lead_yang_hilang():
    from ai.tools.lookalike import apply_ranking, make_ranking
    scored = score_leads(_drop(), dominant_profile(_deal(), ["pekerjaan"]))
    out = apply_ranking(_drop().iloc[[0, 1]], make_ranking(scored), 4)  # hanya A dan B yang masih ada
    assert set(out["lead_id"]) <= {"A", "B"} and len(out) <= 2
