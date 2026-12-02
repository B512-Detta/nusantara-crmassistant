"""Router chat lead drop (fitur 2)."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ai.drop_agent import drop_agent

router = APIRouter(prefix="/api/drop", tags=["lead-drop"])


class ChatIn(BaseModel):
    message: str
    session_id: str = "default"  # dikirim frontend (username yang login)


class SessionIn(BaseModel):
    session_id: str = "default"


@router.post("/chat")
def chat(body: ChatIn):
    """-> {answer, filter, total, shown, rows[], summary, has_promo}"""
    message = body.message.strip()
    if not message:
        raise HTTPException(400, "Pesan kosong")
    try:
        res = drop_agent.ask(message, session_id=body.session_id)
    except Exception as e:  # key LLM salah / kuota habis / DB tidak terjangkau
        raise HTTPException(500, f"Gagal memproses: {e}")
    return {**res, "shown": len(res["rows"])}


@router.get("/history")
def history(session_id: str = "default"):
    return {"history": drop_agent.get_display(session_id)}


@router.post("/reset")
def reset(body: SessionIn):
    drop_agent.clear_history(body.session_id)
    return {"success": True}
