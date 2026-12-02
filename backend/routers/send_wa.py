"""Router kirim promo via WhatsApp (MOCK / simulasi)."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from backend.services.security import require_internal_key
from backend.services.wa_sender import read_log, send_wa

router = APIRouter(prefix="/api/drop", tags=["lead-drop"], dependencies=[Depends(require_internal_key)])


class WaItem(BaseModel):
    lead_id: str
    promo_id: str
    pesan: str


class SendWaIn(BaseModel):
    items: list[WaItem]


@router.post("/send-wa")
def send_wa_endpoint(body: SendWaIn):
    """-> {results: [{lead_id, promo_id, waktu, status}], sent}. Simulasi: tidak ada WA sungguhan."""
    if not body.items:
        raise HTTPException(400, "Tidak ada pesan untuk dikirim")
    if len(body.items) > 500:
        raise HTTPException(400, "Maksimal 500 pesan per kirim")
    results = [send_wa(i.lead_id, i.promo_id, i.pesan) for i in body.items]
    return {"sent": len(results), "mode": "simulasi", "results": results}


@router.get("/wa-log")
def wa_log(limit: int = 50):
    return {"log": read_log(max(1, min(limit, 500)))}
