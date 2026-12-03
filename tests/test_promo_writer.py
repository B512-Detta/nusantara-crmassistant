import json

import pandas as pd

from ai.tools.promo_writer import FALLBACK_TEMPLATE, build_drafts, fill_template, map_promo, write_templates

ALASAN = [
    "Memilih brand lain", "Menunda pembelian", "Angsuran tidak sesuai budget", "Pengajuan kredit ditolak leasing",
    "DP terlalu besar", "Tidak bisa dihubungi", "Unit/warna inden terlalu lama", "Harga OTR tidak cocok",
]
PROMOS = {
    a: {"promo_id": f"PRM{i:02d}", "nama_promo": f"Promo {i}", "alasan_drop_sasaran": a,
        "deskripsi": f"deskripsi {i}", "berlaku_sampai": "2026-12-30"}
    for i, a in enumerate(ALASAN, start=1)
}


class FakeLLM:
    def __init__(self, content):
        self.content = content

    def invoke(self, _prompt):
        return type("R", (), {"content": self.content})()


def test_semua_alasan_drop_punya_promo_tepat_satu():
    for a in ALASAN:
        assert map_promo(a, PROMOS)["alasan_drop_sasaran"] == a
    assert len({p["promo_id"] for p in PROMOS.values()}) == 8


def test_tidak_bisa_dihubungi_tetap_dapat_promo():
    assert map_promo("Tidak bisa dihubungi", PROMOS) is not None  # di data asli = PRM08 (voucher via WA)


def test_alasan_tidak_dikenal_atau_kosong_tanpa_promo():
    assert map_promo("alasan baru", PROMOS) is None
    assert map_promo(None, PROMOS) is None


def test_fill_template_mengisi_semua_placeholder():
    msg = fill_template(FALLBACK_TEMPLATE, {"nama": "Budi {x}", "model_diminati": "ARKA 125"}, PROMOS["DP terlalu besar"])
    assert "Budi {x}" in msg and "ARKA 125" in msg and "Promo 5" in msg and "30 Desember 2026" in msg
    assert "{nama}" not in msg and "{promo}" not in msg


def test_build_drafts_tiap_lead_dapat_promo_sesuai_alasan():
    leads = pd.DataFrame({
        "lead_id": ["L1", "L2", "L3"], "nama": ["A", "B", "C"], "model_diminati": ["X", "Y", "Z"],
        "alasan_drop": ["DP terlalu besar", "Menunda pembelian", "alasan asing"],
    })
    out = build_drafts(leads, PROMOS, llm=None)
    assert out.loc[0, "promo_id"] == PROMOS["DP terlalu besar"]["promo_id"]
    assert out.loc[1, "promo_id"] == PROMOS["Menunda pembelian"]["promo_id"]
    assert pd.isna(out.loc[2, "promo_id"]) and pd.isna(out.loc[2, "pesan_wa"])
    assert "Promo 5" in out.loc[0, "pesan_wa"]


def test_templat_llm_valid_dipakai():
    t = "Hai {nama}, soal {model}: {promo} sampai {berlaku_sampai}."
    out = write_templates([PROMOS["DP terlalu besar"]], FakeLLM(json.dumps({"PRM05": t})))
    assert out["PRM05"] == t


def test_templat_llm_tanpa_placeholder_wajib_ditolak():
    out = write_templates([PROMOS["DP terlalu besar"]], FakeLLM(json.dumps({"PRM05": "Promo murah sekali!"})))
    assert out["PRM05"] == FALLBACK_TEMPLATE


def test_llm_error_atau_bukan_json_pakai_fallback():
    class Boom:
        def invoke(self, _):
            raise RuntimeError("429")
    assert write_templates([PROMOS["DP terlalu besar"]], Boom())["PRM05"] == FALLBACK_TEMPLATE
    assert write_templates([PROMOS["DP terlalu besar"]], FakeLLM("bukan json"))["PRM05"] == FALLBACK_TEMPLATE
