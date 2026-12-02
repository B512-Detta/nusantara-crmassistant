"""Router chat lead drop (fitur 2). Riwayat disimpan di Postgres (tabel chat_history, kind='approach')."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ai.drop_agent import drop_agent
from backend.services import chat_store
from backend.services.security import require_internal_key

KIND = "approach"  # sama dengan menu "History Approach Drop"
router = APIRouter(prefix="/api/drop", tags=["lead-drop"], dependencies=[Depends(require_internal_key)])


class ChatIn(BaseModel):
    message: str
    username: str  # dikirim frontend dari sesi login


class RerunIn(BaseModel):
    filter: dict


@router.post("/chat")
def chat(body: ChatIn):
    """-> {id, answer, filter, total, shown, rows[], summary, analysis, has_promo}"""
    message = body.message.strip()
    if not message:
        raise HTTPException(400, "Pesan kosong")
    try:
        res = drop_agent.ask(message, username=body.username, prev=chat_store.last_turn(body.username, KIND))
    except Exception as e:  # key LLM salah / kuota habis / DB tidak terjangkau
        raise HTTPException(500, f"Gagal memproses: {e}")
    saved = res.pop("saved_filter")  # None bila tidak ada tool dipanggil (filter terakhir tetap diambil dari riwayat)
    shown = len(res["rows"])
    chat_id = chat_store.save(body.username, KIND, message, res["answer"], filter_=saved,
                              total=res["total"] if saved is not None else None,
                              shown=shown if saved is not None else None)
    return {"id": chat_id, **res, "shown": shown}


@router.get("/history")
def history(username: str):
    """Semua chat lead drop milik user ini."""
    return {"history": chat_store.list_for_user(username, KIND)}


@router.post("/rerun")
def rerun(body: RerunIn):
    """Jalankan ulang filter tersimpan -> tabel + ringkasan."""
    try:
        res = drop_agent.rerun(body.filter)
    except Exception as e:
        raise HTTPException(400, f"Filter tidak valid: {e}")
    return {**res, "shown": len(res["rows"])}
