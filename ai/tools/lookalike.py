"""Fitur 2: analisis kemiripan lead Drop terhadap profil lead Deal (TANPA ML, aturan sederhana & transparan).

1. Baseline = lead Deal pada periode yang sama dengan Drop (default) atau periode pembanding dari user.
2. Bandingkan distribusi atribut demografis Deal vs Drop (persentase dihitung kode).
3. Profil dominan Deal = nilai paling sering di tiap atribut.
4. Skor kemiripan lead Drop = (jumlah atribut yang cocok dengan profil dominan Deal) / (jumlah atribut yang dipakai).
Angka dan skor selalu dihitung di sini; LLM hanya menjelaskan hasilnya.
"""
from datetime import date

import pandas as pd

from ai.tools.drop_filter import REFERENCE_DATE, DropFilter, fetch_leads, resolve_period

# atribut demografis yang dibandingkan (nama kolom di tabel leads)
ATTRS = ["rentang_umur", "pekerjaan", "pengeluaran_range", "ring_area", "kota", "model_diminati", "rencana_bayar"]
LABEL = {
    "rentang_umur": "Rentang umur", "pekerjaan": "Pekerjaan", "pengeluaran_range": "Rentang pengeluaran",
    "ring_area": "Ring area", "kota": "Kota", "model_diminati": "Model diminati", "rencana_bayar": "Rencana bayar",
}
TOP_VALUES = 5  # nilai teratas per atribut yang dikirim ke tampilan


def baseline_filter(f: DropFilter, date_from: date | None = None, date_to: date | None = None,
                    ref: date = REFERENCE_DATE) -> tuple[DropFilter, bool]:
    """Filter untuk lead Deal pembanding. Return (filter, pakai_periode_drop).

    Periode: dari user bila diberikan, jika tidak sama dengan periode Drop. Cakupan wilayah (kota, dealer) ikut filter Drop;
    filter demografi dan alasan drop TIDAK ikut, karena profil Deal harus utuh untuk dibandingkan.
    """
    same_period = date_from is None and date_to is None
    if same_period:
        date_from, date_to, _ = resolve_period(f, ref)
    bf = DropFilter(date_from=date_from, date_to=date_to, kota=f.kota, dealer_code=f.dealer_code)
    return bf, same_period


def usable_attrs(drop: pd.DataFrame, attrs: list[str] = ATTRS) -> list[str]:
    """Atribut yang ada di data dan membedakan lead (bukan konstan di lead Drop, mis. kota saat filter 1 kota)."""
    return [a for a in attrs if a in drop.columns and drop[a].nunique(dropna=True) > 1]


def _pct(s: pd.Series) -> pd.Series:
    s = s.dropna()
    return (s.value_counts(normalize=True) * 100) if len(s) else pd.Series(dtype=float)


def compare_distributions(deal: pd.DataFrame, drop: pd.DataFrame, attrs: list[str]) -> dict:
    """attr -> {label, gap, nilai:[{nilai, pct_deal, pct_drop, selisih}]}. Persentase 1 desimal; `gap` = selisih terbesar (poin %)."""
    out = {}
    for a in attrs:
        pd_, pr_ = _pct(deal[a]), _pct(drop[a])
        values = list(pd_.sort_values(ascending=False).head(TOP_VALUES).index)
        values += [v for v in pr_.sort_values(ascending=False).head(TOP_VALUES).index if v not in values]
        rows = [{"nilai": v, "pct_deal": round(float(pd_.get(v, 0)), 1), "pct_drop": round(float(pr_.get(v, 0)), 1),
                 "selisih": round(float(pd_.get(v, 0) - pr_.get(v, 0)), 1)} for v in values]
        out[a] = {"label": LABEL.get(a, a), "gap": max((abs(r["selisih"]) for r in rows), default=0.0), "nilai": rows}
    return out


def dominant_profile(deal: pd.DataFrame, attrs: list[str]) -> dict:
    """attr -> {nilai, pct}: nilai paling sering di lead Deal. Seri dengan jumlah sama -> urut abjad (hasil stabil)."""
    prof = {}
    for a in attrs:
        p = _pct(deal[a])
        if p.empty:
            continue
        p = p.sort_index().sort_values(ascending=False, kind="stable")
        prof[a] = {"nilai": p.index[0], "pct": round(float(p.iloc[0]), 1)}
    return prof


def score_leads(drop: pd.DataFrame, profile: dict) -> pd.DataFrame:
    """Tambah `skor_kemiripan` (0-100) dan `atribut_cocok` ke lead Drop, urut skor tertinggi (lalu tanggal drop terbaru)."""
    out = drop.copy()
    if not profile:
        return out.assign(skor_kemiripan=0.0, atribut_cocok="")
    match = pd.DataFrame({a: out[a] == v["nilai"] for a, v in profile.items()})
    out["skor_kemiripan"] = (match.sum(axis=1) / len(profile) * 100).round(0)
    out["atribut_cocok"] = match.apply(lambda r: ", ".join(LABEL.get(a, a) for a in profile if r[a]), axis=1)
    sort_cols = ["skor_kemiripan"] + (["tanggal_update"] if "tanggal_update" in out.columns else [])
    return out.sort_values(sort_cols, ascending=False, kind="stable").reset_index(drop=True)


def analyze(drop: pd.DataFrame, deal: pd.DataFrame) -> dict:
    """Return {error?} atau {scored (DataFrame), profile, comparison, attrs, total_drop, total_deal}."""
    if drop.empty:
        return {"error": "Tidak ada lead drop pada filter ini."}
    if deal.empty:
        return {"error": "Tidak ada lead Deal pada periode pembanding, jadi profil pembeli tidak bisa dibuat."}
    attrs = usable_attrs(drop)
    profile = dominant_profile(deal, attrs)
    return {
        "scored": score_leads(drop, profile), "profile": profile, "attrs": attrs,
        "comparison": compare_distributions(deal, drop, attrs),
        "total_drop": int(len(drop)), "total_deal": int(len(deal)),
    }


def run_lookalike(f: DropFilter, date_from: date | None = None, date_to: date | None = None,
                  ref: date = REFERENCE_DATE) -> dict:
    """Ambil Drop (sesuai filter) dan Deal baseline dari DB, lalu analisis. Hasil ditambah info periode baseline."""
    drop = fetch_leads(f, "Drop", ref)
    bf, same = baseline_filter(f, date_from, date_to, ref)
    res = analyze(drop, fetch_leads(bf, "Deal", ref))
    start, end, _ = resolve_period(bf, ref)
    res["baseline"] = {"periode": f"{start} s/d {end}", "sama_dengan_periode_drop": same,
                       "cakupan": {k: v for k, v in (("kota", bf.kota), ("dealer_code", bf.dealer_code)) if v}}
    return res


def top_rows_for_llm(res: dict, n: int = 5) -> list[dict]:
    """Contoh lead paling mirip untuk dijelaskan LLM (termasuk catatan sales sebagai konteks)."""
    cols = [c for c in ("lead_id", "nama", "umur", "pekerjaan", "kota", "model_diminati", "alasan_drop",
                        "skor_kemiripan", "atribut_cocok", "catatan_sales") if c in res["scored"].columns]
    return res["scored"].head(n)[cols].to_dict("records")


def make_ranking(scored: pd.DataFrame) -> list[dict]:
    """Urutan lead hasil analisis (id, skor, atribut cocok) untuk disimpan per sesi dan dipakai lagi oleh tool lanjutan."""
    return scored[["lead_id", "skor_kemiripan", "atribut_cocok"]].to_dict("records")


def apply_ranking(leads: pd.DataFrame, ranking: list[dict], n: int) -> pd.DataFrame:
    """N lead teratas dari `ranking`, diambil dari `leads` (baris lengkap), urutan SAMA dengan yang ditampilkan saat analisis.
    Lead yang sudah tidak ada di `leads` (data berubah) dilewati."""
    top = pd.DataFrame(ranking[:n])
    base = leads.drop(columns=[c for c in ("skor_kemiripan", "atribut_cocok") if c in leads.columns])
    out = base.merge(top, on="lead_id", how="inner")
    order = {lid: i for i, lid in enumerate(top["lead_id"])}
    return out.sort_values("lead_id", key=lambda s: s.map(order), kind="stable").reset_index(drop=True)
