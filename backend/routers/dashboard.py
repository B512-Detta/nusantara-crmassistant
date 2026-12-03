"""Dashboard Drop Leads: semua angka untuk satu halaman, bandingkan Bulan A vs Bulan B."""
import re
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text

from ai.db import SCHEMA, get_engine
from backend.services.security import require_internal_key

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"], dependencies=[Depends(require_internal_key)])
MONTH_RE = re.compile(r"^\d{4}-\d{2}$")
STAGES = ["Prospek", "Test Ride", "Simulasi Kredit", "Pengajuan Leasing", "SPK"]


def _where(dealer: Optional[str], kota: Optional[str]):
    sql, params = "", {}
    if dealer:
        sql += " AND l.dealer_code = :dealer"
        params["dealer"] = dealer
    if kota:
        sql += " AND l.kota = :kota"
        params["kota"] = kota
    return sql, params


_OPTIONS_CACHE = {"at": 0.0, "data": None}


@router.get("/drop-leads/options")
def options():
    if _OPTIONS_CACHE["data"] and time.time() - _OPTIONS_CACHE["at"] < 600:  # cache 10 menit
        return _OPTIONS_CACHE["data"]

    def col(sql):
        with get_engine().connect() as c:
            return [dict(r._mapping) for r in c.execute(text(sql))]

    with ThreadPoolExecutor(max_workers=3) as pool:
        m = pool.submit(col, f"SELECT DISTINCT to_char(tanggal_lead::date, 'YYYY-MM') m FROM {SCHEMA}.leads ORDER BY m")
        d = pool.submit(col, f"SELECT dealer_code, dealer_name FROM {SCHEMA}.dealers ORDER BY dealer_name")
        k = pool.submit(col, f"SELECT DISTINCT kota FROM {SCHEMA}.leads ORDER BY kota")
        data = {"months": [r["m"] for r in m.result()], "dealers": d.result(), "kota": [r["kota"] for r in k.result()]}
    _OPTIONS_CACHE.update(at=time.time(), data=data)
    return data


@router.get("/drop-leads")
def drop_leads(month_a: str, month_b: str, dealer: Optional[str] = None, kota: Optional[str] = None):
    if not (MONTH_RE.match(month_a) and MONTH_RE.match(month_b)):
        raise HTTPException(400, "Format bulan harus YYYY-MM")
    flt, params = _where(dealer, kota)
    params.update(a=month_a, b=month_b)
    base = (f"FROM {SCHEMA}.leads l WHERE to_char(l.tanggal_lead::date, 'YYYY-MM') IN (:a, :b){flt}")
    per = "to_char(l.tanggal_lead::date, 'YYYY-MM') AS bulan"

    # SATU query (1x bolak-balik ke Supabase): filter leads sekali, lalu semua agregasi di-UNION.
    sql = f"""
    WITH f AS (
        SELECT to_char(l.tanggal_lead::date, 'YYYY-MM') AS bulan, l.status, l.alasan_drop, l.tahap_terakhir,
               l.rentang_umur, COALESCE(d.dealer_name, l.dealer_code) AS dealer
        FROM {SCHEMA}.leads l LEFT JOIN {SCHEMA}.dealers d ON d.dealer_code = l.dealer_code
        WHERE to_char(l.tanggal_lead::date, 'YYYY-MM') IN (:a, :b){flt}
    )
    SELECT 'summary' AS kind, bulan, NULL AS label, COUNT(*) AS n,
           SUM((status='Drop')::int) AS drop_, SUM((status='Deal')::int) AS deal,
           SUM((status='Follow Up')::int) AS follow_up FROM f GROUP BY bulan
    UNION ALL SELECT 'reasons', bulan, alasan_drop, COUNT(*), 0, 0, 0 FROM f WHERE status='Drop' GROUP BY 2, 3
    UNION ALL SELECT 'funnel', bulan, tahap_terakhir, COUNT(*), 0, 0, 0 FROM f WHERE status='Drop' GROUP BY 2, 3
    UNION ALL SELECT 'dealers', bulan, dealer, COUNT(*), 0, 0, 0 FROM f WHERE status='Drop' GROUP BY 2, 3
    UNION ALL SELECT 'ages', bulan, rentang_umur, COUNT(*), 0, 0, 0 FROM f WHERE status='Drop' GROUP BY 2, 3
    UNION ALL SELECT 'promo', NULL, alasan_drop_sasaran || '|' || nama_promo, 0, 0, 0, 0 FROM {SCHEMA}.promos
    """
    with get_engine().connect() as c:
        rows = [dict(r._mapping) for r in c.execute(text(sql), params)]

    def part(kind, key):
        return [{"bulan": r["bulan"], key: r["label"], "n": r["n"]} for r in rows if r["kind"] == kind]

    summary = [{"bulan": r["bulan"], "total": r["n"], "drop_": r["drop_"], "deal": r["deal"],
                "follow_up": r["follow_up"]} for r in rows if r["kind"] == "summary"]
    reasons, funnel = part("reasons", "alasan_drop"), part("funnel", "tahap_terakhir")
    dealers, ages = part("dealers", "dealer"), part("ages", "rentang_umur")
    promos = dict(r["label"].split("|", 1) for r in rows if r["kind"] == "promo" and r["label"])

    def pivot(rows, key):
        out = {}
        for r in rows:
            k = r[key] or "(kosong)"
            out.setdefault(k, {"a": 0, "b": 0})
            if r["bulan"] == month_a:
                out[k]["a"] += r["n"]
            if r["bulan"] == month_b:
                out[k]["b"] += r["n"]
        return [{"label": k, **v} for k, v in out.items()]

    def card(m):
        s = next((r for r in summary if r["bulan"] == m), None) or {"total": 0, "drop_": 0, "deal": 0, "follow_up": 0}
        t = s["total"] or 0
        return {"total": t, "drop": s["drop_"] or 0, "deal": s["deal"] or 0, "follow_up": s["follow_up"] or 0,
                "drop_rate": round(100 * (s["drop_"] or 0) / t, 1) if t else 0,
                "conversion": round(100 * (s["deal"] or 0) / t, 1) if t else 0}

    reason_rows = pivot(reasons, "alasan_drop")
    for r in reason_rows:
        r["promo"] = promos.get(r["label"])
    reason_rows.sort(key=lambda r: r["a"] + r["b"], reverse=True)

    funnel_rows = pivot(funnel, "tahap_terakhir")
    funnel_rows.sort(key=lambda r: STAGES.index(r["label"]) if r["label"] in STAGES else 99)
    dealer_rows = sorted(pivot(dealers, "dealer"), key=lambda r: r["a"] + r["b"], reverse=True)
    age_rows = sorted(pivot(ages, "rentang_umur"), key=lambda r: r["label"])

    return {"month_a": month_a, "month_b": month_b, "cards": {"a": card(month_a), "b": card(month_b)},
            "reasons": reason_rows, "funnel": funnel_rows, "dealers": dealer_rows, "ages": age_rows}
