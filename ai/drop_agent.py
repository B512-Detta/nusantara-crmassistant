"""Orkestrasi chatbot lead drop (fitur 2): prompt sales -> agent -> tool cari_lead_drop / analisis_kemiripan / siapkan_promo.

Mengikuti pola agent fitur 1: riwayat percakapan TIDAK disimpan di agent; konteks terakhir (`prev`) dibaca pemanggil
dari tabel chat_history dan hasilnya disimpan lagi oleh pemanggil (backend/routers/drop_chat.py).
Satu-satunya yang di RAM: daftar hasil analisis kemiripan terakhir per user (agar "yang paling mirip" konsisten).
"""
import json
import re
from datetime import date
from pathlib import Path
from typing import Optional

import pandas as pd
from langchain.agents import create_agent
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from ai.llm import get_llm, is_retryable, model_names
from ai.tools.drop_filter import (
    DISPLAY_COLS, REFERENCE_DATE, DropFilter, describe_filter, search_drop_leads, valid_values,
)
from ai.tools.lookalike import LABEL, apply_ranking, make_ranking, run_lookalike, top_rows_for_llm
from ai.tools.promo_writer import build_drafts, load_promos

PROMPT_PATH = Path(__file__).parent / "prompts" / "drop_analysis.md"
PROMO_ROW_LIMIT = 100
ANALYSIS_ROW_LIMIT = 20


class LookalikeArgs(BaseModel):
    """Argumen analisis kemiripan. Kosong semua = baseline Deal di periode yang sama dengan lead drop."""
    baseline_date_from: Optional[date] = Field(None, description="Periode pembanding Deal: tanggal awal (YYYY-MM-DD), hanya bila user menyebut periode pembanding")
    baseline_date_to: Optional[date] = Field(None, description="Periode pembanding Deal: tanggal akhir (YYYY-MM-DD)")
    top_n: int = Field(ANALYSIS_ROW_LIMIT, description="Jumlah lead drop paling mirip yang ditampilkan (default 20)")


class PromoArgs(BaseModel):
    """Argumen siapkan_promo."""
    hanya_top_mirip: Optional[int] = Field(None, description="Bila diisi N: buat draf hanya untuk N lead drop yang paling mirip dengan profil pembeli (Deal). Kosong = semua lead hasil pencarian.")


def _rows(df: pd.DataFrame, cols: list[str]) -> list[dict]:
    """DataFrame -> list dict siap JSON (tanggal jadi teks, NaN jadi None)."""
    out = df[[c for c in cols if c in df.columns]].copy()
    for c in ("tanggal_lead", "tanggal_update"):
        if c in out.columns:
            out[c] = pd.to_datetime(out[c]).dt.strftime("%Y-%m-%d")
    return out.astype(object).where(out.notna(), None).to_dict("records")


class DropAgent:
    def __init__(self):
        # hasil analisis kemiripan terakhir per user: {"filter": json, "ranking": [{lead_id, skor_kemiripan, atribut_cocok}]}
        self._rankings: dict[str, dict] = {}

    def _system_prompt(self, last_filter: dict | None) -> str:
        return PROMPT_PATH.read_text(encoding="utf-8").format(
            today=REFERENCE_DATE.isoformat(),
            valid=json.dumps(valid_values(), ensure_ascii=False),
            last_filter=json.dumps(last_filter, ensure_ascii=False) if last_filter else "(belum ada)",
        )

    def ask(self, question: str, username: str, prev: dict | None = None) -> dict:
        """prev = {question, answer, filter} percakapan terakhir (boleh None).
        Return {answer, filter, saved_filter, total, rows, summary, analysis, has_promo}."""
        last_filter = prev.get("filter") if prev else None
        state = {"filter": DropFilter(**last_filter) if last_filter is not None else None,
                 "fresh": False, "summary": None, "analysis": None, "rows": [], "total": 0, "has_promo": False,
                 "ranking": self._rankings.get(username)}

        def no_search() -> str:
            return json.dumps({"error": "Belum ada pencarian lead drop. Panggil cari_lead_drop dulu."}, ensure_ascii=False)

        def cari_lead_drop(**kwargs) -> str:
            f = DropFilter(**kwargs)
            _, shown, summary = search_drop_leads(f)
            state.update(filter=f, fresh=True, summary=summary, analysis=None, rows=_rows(shown, DISPLAY_COLS),
                         total=summary.get("total", 0), has_promo=False, ranking=None)  # pencarian baru -> daftar lama tidak berlaku
            return json.dumps({"filter_dipakai": describe_filter(f), "ditampilkan": len(shown), **summary},
                              ensure_ascii=False, default=str)

        def analisis_kemiripan(baseline_date_from=None, baseline_date_to=None, top_n=ANALYSIS_ROW_LIMIT) -> str:
            f = state["filter"]
            if f is None:
                return no_search()
            res = run_lookalike(f, baseline_date_from, baseline_date_to)
            if "error" in res:
                return json.dumps({"filter_dipakai": describe_filter(f), "error": res["error"]}, ensure_ascii=False)
            n = max(1, min(top_n or ANALYSIS_ROW_LIMIT, 100))
            summary = {"total": res["total_drop"]}
            analysis = {
                "baseline": {**res["baseline"], "total_deal": res["total_deal"], "total_drop": res["total_drop"]},
                "profil_dominan": {LABEL.get(a, a): v for a, v in res["profile"].items()},
                "perbandingan": res["comparison"],
            }
            state.update(filter=f, fresh=True, summary=summary, analysis=analysis, has_promo=False,
                         total=res["total_drop"],
                         ranking={"filter": f.model_dump_json(exclude={"limit"}), "ranking": make_ranking(res["scored"])},
                         rows=_rows(res["scored"].head(n), DISPLAY_COLS + ["skor_kemiripan", "atribut_cocok"]))
            return json.dumps({
                "filter_dipakai": describe_filter(f), "baseline": analysis["baseline"],
                "atribut_dibandingkan": [LABEL.get(a, a) for a in res["attrs"]],
                "profil_dominan_deal": analysis["profil_dominan"],
                "perbedaan_terbesar": {v["label"]: [x for x in v["nilai"] if abs(x["selisih"]) >= 5][:3]
                                       for v in sorted(res["comparison"].values(), key=lambda v: -v["gap"])[:3]},
                "sebaran_skor": res["scored"]["skor_kemiripan"].value_counts().sort_index(ascending=False).head(5).to_dict(),
                "ditampilkan": n, "lead_paling_mirip": top_rows_for_llm(res, 5),
            }, ensure_ascii=False, default=str)

        def siapkan_promo(hanya_top_mirip=None) -> str:
            f = state["filter"]
            if f is None:
                return no_search()
            f = f.model_copy(update={"limit": min(f.limit, PROMO_ROW_LIMIT)})
            extra, dari_analisis = [], False
            if hanya_top_mirip:
                n = max(1, min(hanya_top_mirip, PROMO_ROW_LIMIT))
                saved = state["ranking"]
                extra = ["skor_kemiripan", "atribut_cocok"]
                if saved and saved["filter"] == state["filter"].model_dump_json(exclude={"limit"}):  # limit tidak memengaruhi isi daftar
                    # pakai daftar dari analisis sebelumnya: persis sama dengan yang tampil di layar
                    all_leads, _, summary = search_drop_leads(f)
                    leads, dari_analisis = apply_ranking(all_leads, saved["ranking"], n), True
                else:  # belum pernah dianalisis untuk filter ini -> hitung dengan baseline default
                    res = run_lookalike(f)
                    if "error" in res:
                        return json.dumps({"error": res["error"]}, ensure_ascii=False)
                    leads, summary = res["scored"].head(n), {"total": res["total_drop"]}
            else:
                all_leads, _, summary = search_drop_leads(f)
                leads = all_leads.head(f.limit)
            drafts = build_drafts(leads, load_promos(), get_llm())
            cols = [c for c in DISPLAY_COLS if c != "no_hp"] + extra + ["promo_id", "nama_promo", "pesan_wa"]
            state.update(filter=f, fresh=True, summary=summary, analysis=None, rows=_rows(drafts, cols),
                         total=summary.get("total", 0), has_promo=True)
            return json.dumps({
                "filter_dipakai": describe_filter(f), "total_cocok": summary.get("total", 0), "lead_dengan_draf": len(drafts),
                "hanya_top_mirip": hanya_top_mirip, "memakai_daftar_analisis_sebelumnya": dari_analisis, "promo_dipakai": drafts["nama_promo"].value_counts().to_dict(),
                "contoh_pesan": drafts["pesan_wa"].dropna().head(1).tolist(),
            }, ensure_ascii=False, default=str)

        tools = [
            StructuredTool.from_function(func=cari_lead_drop, name="cari_lead_drop", args_schema=DropFilter,
                                         description="Cari lead berstatus Drop berdasarkan filter (periode, kota, alasan drop, dll)."),
            StructuredTool.from_function(func=analisis_kemiripan, name="analisis_kemiripan", args_schema=LookalikeArgs,
                                         description="Bandingkan lead Drop hasil pencarian terakhir dengan profil lead Deal (demografi) dan beri skor kemiripan."),
            StructuredTool.from_function(func=siapkan_promo, name="siapkan_promo", args_schema=PromoArgs,
                                         description="Cocokkan promo sesuai alasan drop dan buat draf pesan WA untuk lead hasil pencarian terakhir."),
        ]

        messages = []
        if prev:
            messages += [HumanMessage(content=prev["question"]), AIMessage(content=prev["answer"])]
        messages.append(HumanMessage(content=question))

        result = self._run_agent_tools(tools, self._system_prompt(last_filter), messages)
        content = result["messages"][-1].content
        answer = (content[0].get("text", "") if isinstance(content, list) else content).strip()
        answer = re.sub(r"\s*\[filter:.*?\]\s*$", "", answer, flags=re.S).strip()

        if state["ranking"]:
            self._rankings[username] = state["ranking"]
        else:
            self._rankings.pop(username, None)
        f, fresh = state["filter"], state["fresh"]
        return {
            "answer": answer,
            "filter": describe_filter(f) if (f and fresh) else None,
            "saved_filter": f.model_dump(mode="json", exclude_defaults=True) if (f and fresh) else None,
            "total": state["total"] if fresh else 0,
            "rows": state["rows"] if fresh else [],
            "summary": state["summary"] if fresh else None,
            "analysis": state["analysis"] if fresh else None,
            "has_promo": state["has_promo"] if fresh else False,
        }

    def _run_agent_tools(self, tools: list, system_prompt: str, messages: list):
        """Jalankan agent dengan beberapa tool; pindah ke model cadangan bila kena kuota/server penuh."""
        last_err = None
        for name in model_names():
            try:
                agent = create_agent(model=get_llm(name), tools=tools, system_prompt=system_prompt)
                return agent.invoke({"messages": messages}, config={"recursion_limit": 10})
            except Exception as e:
                last_err = e
                print(f"[DropAgent] model {name} gagal: {str(e)[:150]}")
                if not is_retryable(e):
                    raise
        raise last_err

    def rerun(self, filter_: dict) -> dict:
        """Jalankan ulang filter tersimpan -> baris tabel + ringkasan (untuk menampilkan riwayat), tanpa LLM."""
        f = DropFilter(**filter_)
        _, shown, summary = search_drop_leads(f)
        return {"filter": describe_filter(f), "total": summary.get("total", 0),
                "rows": _rows(shown, DISPLAY_COLS), "summary": summary}


drop_agent = DropAgent()
