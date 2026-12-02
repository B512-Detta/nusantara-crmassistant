"""Router chat retargeting (fitur 1)."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ai.agent import retargeting_agent

router = APIRouter(prefix="/api/retargeting", tags=["retargeting"])


class ChatIn(BaseModel):
    message: str
    session_id: str = "default"  # dikirim frontend (username yang login)


class SessionIn(BaseModel):
    session_id: str = "default"


@router.post("/chat")
def chat(body: ChatIn):
    """-> {answer, filter, total, shown, rows[]}"""
    message = body.message.strip()
    if not message:
        raise HTTPException(400, "Pesan kosong")
    try:
        res = retargeting_agent.ask(message, session_id=body.session_id)
    except Exception as e:  # key LLM salah / kuota habis / DB tidak terjangkau
        raise HTTPException(500, f"Gagal memproses: {e}")
    rows = res["rows"]
    return {
        "answer": res["answer"],
        "filter": res["filter"].model_dump(exclude_defaults=True) if res["filter"] else None,
        "total": res["total"],
        "shown": 0 if rows is None else len(rows),
        "rows": [] if rows is None else rows.to_dict(orient="records"),
    }


@router.get("/history")
def history(session_id: str = "default"):
    """Riwayat tampilan chat (dipakai frontend saat halaman dibuka lagi)."""
    return {"history": retargeting_agent.get_display(session_id)}


@router.post("/reset")
def reset(body: SessionIn):
    """Hapus memori chat user ini (dipanggil saat logout)."""
    retargeting_agent.clear_history(body.session_id)
    return {"success": True}
