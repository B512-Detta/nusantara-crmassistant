"""Router chat retargeting (fitur 1). Riwayat disimpan di Postgres (tabel chat_history, kind='retargeting')."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ai.agent import retargeting_agent
from ai.tools.filter_to_sql import RetargetingFilter
from ai.tools.repurchase import search_customers
from backend.services import chat_store
from backend.services.security import require_internal_key

KIND = "retargeting"
router = APIRouter(prefix="/api/retargeting", tags=["retargeting"], dependencies=[Depends(require_internal_key)])


class ChatIn(BaseModel):
    message: str
    username: str  # dikirim frontend dari sesi login


@router.post("/chat")
def chat(body: ChatIn):
    """-> {id, answer, filter, total, shown, rows[]}"""
    message = body.message.strip()
    if not message:
        raise HTTPException(400, "Pesan kosong")
    try:
        prev = chat_store.last_turn(body.username, KIND)
        res = retargeting_agent.ask(message, prev=prev)
    except Exception as e:  # key LLM salah / kuota habis / DB tidak terjangkau
        raise HTTPException(500, f"Gagal memproses: {e}")

    rows = res["rows"]
    # filter baru dipakai bila agent memanggil tool; kalau tidak (mis. sapaan), filter terakhir dibawa terus
    f = res["filter"].model_dump(exclude_defaults=True) if res["filter"] else (prev or {}).get("filter")
    shown = 0 if rows is None else len(rows)
    chat_id = chat_store.save(body.username, KIND, message, res["answer"],
                              filter_=f if res["filter"] else None,
                              total=res["total"] if res["filter"] else None,
                              shown=shown if res["filter"] else None)
    return {
        "id": chat_id,
        "answer": res["answer"],
        "filter": f,
        "total": res["total"],
        "shown": shown,
        "rows": [] if rows is None else rows.to_dict(orient="records"),
    }


@router.get("/history")
def history(username: str):
    """Semua chat retargeting milik user ini (dipakai halaman chatbot saat dibuka)."""
    return {"history": chat_store.list_for_user(username, KIND)}


class RerunIn(BaseModel):
    filter: dict


@router.post("/rerun")
def rerun(body: RerunIn):
    """Jalankan ulang filter tersimpan -> baris tabel (untuk menampilkan tabel di riwayat)."""
    try:
        rows, total = search_customers(RetargetingFilter(**body.filter))
    except Exception as e:
        raise HTTPException(400, f"Filter tidak valid: {e}")
    return {"total": total, "shown": len(rows), "rows": rows.to_dict(orient="records")}
