"""Fitur 2: petakan alasan drop -> promo (tabel promos) dan susun draf pesan WA.

Pendekatan hemat panggilan LLM: LLM menulis 1 templat pesan per promo (maks 8) dengan placeholder
{nama}, {model}, {promo}, {berlaku_sampai}; nilai personal diisi oleh kode. Jika LLM gagal -> templat bawaan.
"""
import json
from functools import lru_cache
from pathlib import Path

import pandas as pd
from sqlalchemy import text

from ai.db import SCHEMA, get_engine

PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "promo_by_reason.md"
PLACEHOLDERS = ("{nama}", "{model}", "{promo}", "{berlaku_sampai}")

FALLBACK_TEMPLATE = (
    "Halo Kak {nama}, kami dari Nusantara Motor. Terima kasih sudah tertarik dengan {model}. "
    "Saat ini ada promo {promo} yang berlaku sampai {berlaku_sampai}. "
    "Bila berkenan, kami siap membantu informasi lebih lanjut. Terima kasih."
)


@lru_cache(maxsize=1)
def load_promos() -> dict:
    """alasan_drop_sasaran -> dict promo (dari tabel promos)."""
    with get_engine().connect() as con:
        df = pd.read_sql(text(f"SELECT * FROM {SCHEMA}.promos"), con)
    return {r["alasan_drop_sasaran"]: r for r in df.to_dict("records")}


def map_promo(alasan_drop: str | None, promos: dict) -> dict | None:
    """Satu alasan drop -> tepat satu promo. 'Tidak bisa dihubungi' juga dapat promo (PRM08, lewat WA)."""
    return promos.get(alasan_drop)


BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus",
         "September", "Oktober", "November", "Desember"]


def format_tanggal(value) -> str:
    """'2026-12-30' -> '30 Desember 2026' (tidak bergantung locale sistem)."""
    d = pd.to_datetime(value)
    return f"{d.day} {BULAN[d.month - 1]} {d.year}"


def fill_template(template: str, lead: dict, promo: dict) -> str:
    """Isi placeholder dengan data lead + promo. Nilai tidak diproses sebagai format string (aman dari '{' di data)."""
    values = {
        "{nama}": str(lead.get("nama") or "Kak"),
        "{model}": str(lead.get("model_diminati") or "motor Nusantara Motor"),
        "{promo}": str(promo["nama_promo"]),
        "{berlaku_sampai}": format_tanggal(promo["berlaku_sampai"]),
    }
    out = template
    for k, v in values.items():
        out = out.replace(k, v)
    return out


def _template_ok(t: str) -> bool:
    return all(p in t for p in ("{nama}", "{promo}", "{berlaku_sampai}"))


def write_templates(promos_needed: list[dict], llm=None) -> dict[str, str]:
    """promo_id -> templat pesan WA. LLM bila tersedia dan hasilnya valid, selain itu FALLBACK_TEMPLATE."""
    templates = {p["promo_id"]: FALLBACK_TEMPLATE for p in promos_needed}
    if llm is None or not promos_needed:
        return templates
    try:
        brief = [{k: str(p[k]) for k in ("promo_id", "nama_promo", "alasan_drop_sasaran", "deskripsi")} for p in promos_needed]
        reply = llm.invoke(PROMPT_PATH.read_text(encoding="utf-8").replace("{promos}", json.dumps(brief, ensure_ascii=False)))
        content = reply.content
        raw = (content[0].get("text", "") if isinstance(content, list) else content).strip()
        raw = raw.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        for pid, t in json.loads(raw).items():
            if pid in templates and isinstance(t, str) and _template_ok(t):
                templates[pid] = t
    except Exception as e:  # LLM gagal/kuota habis -> tetap jalan dengan templat bawaan
        print(f"[promo_writer] LLM gagal, pakai templat bawaan: {str(e)[:150]}")
    return templates


def build_drafts(leads: pd.DataFrame, promos: dict, llm=None) -> pd.DataFrame:
    """Tambah kolom promo_id, nama_promo, pesan_wa ke tiap lead drop. Lead tanpa promo cocok diberi nilai kosong."""
    if leads.empty:
        return leads.assign(promo_id=None, nama_promo=None, pesan_wa=None)
    needed = {a: promos[a] for a in leads["alasan_drop"].dropna().unique() if a in promos}
    templates = write_templates(list(needed.values()), llm)
    rows = []
    for lead in leads.to_dict("records"):
        promo = map_promo(lead.get("alasan_drop"), promos)
        if promo is None:
            rows.append({**lead, "promo_id": None, "nama_promo": None, "pesan_wa": None})
            continue
        msg = fill_template(templates[promo["promo_id"]], lead, promo)
        rows.append({**lead, "promo_id": promo["promo_id"], "nama_promo": promo["nama_promo"], "pesan_wa": msg})
    return pd.DataFrame(rows)
