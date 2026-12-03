"""Kirim hasil retargeting (lampiran Excel) lewat email.

Kalau SMTP_HOST belum diisi di .env -> mode PILOT: email tidak benar-benar dikirim,
hanya disimulasikan dan dicatat di log backend.
"""
import logging
import os
import re
import smtplib
from datetime import datetime
from email.message import EmailMessage

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.services.excel_builder import build_excel

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/export", tags=["export"])
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class EmailRequest(BaseModel):
    to: str
    subject: str = ""
    message: str = ""
    rows: list[dict]


@router.post("/email")
def send_email(req: EmailRequest):
    recipients = [e.strip() for e in req.to.replace(";", ",").split(",") if e.strip()]
    if not recipients or not all(EMAIL_RE.match(e) for e in recipients):
        raise HTTPException(400, "Alamat email tidak valid")
    if not req.rows:
        raise HTTPException(400, "Tidak ada data untuk dikirim")

    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    filename = f"retargeting_{stamp}.xlsx"
    subject = req.subject.strip() or f"Data Retargeting Customer ({len(req.rows)} customer)"
    body = req.message.strip() or (
        f"Halo,\n\nTerlampir data retargeting sebanyak {len(req.rows)} customer.\n\nSalam,\nNusantara CRM Assistant"
    )

    host = os.getenv("SMTP_HOST", "").strip()
    if not host:
        log.info("[PILOT] Email ke %s | %s | %d baris", recipients, subject, len(req.rows))
        return {"ok": True, "pilot": True, "to": recipients,
                "info": f"Mode pilot: email ke {', '.join(recipients)} disimulasikan (SMTP belum diatur)."}

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = os.getenv("SMTP_FROM") or os.getenv("SMTP_USER", "")
    msg["To"] = ", ".join(recipients)
    msg.set_content(body)
    msg.add_attachment(build_excel(req.rows, sheet_name="Retargeting"),
                       maintype="application",
                       subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       filename=filename)
    try:
        with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587")), timeout=30) as s:
            s.starttls()
            if os.getenv("SMTP_USER"):
                s.login(os.getenv("SMTP_USER"), os.getenv("SMTP_PASSWORD", ""))
            s.send_message(msg)
    except Exception as e:
        log.exception("Gagal kirim email")
        raise HTTPException(502, f"Gagal kirim email: {e}")
    return {"ok": True, "pilot": False, "to": recipients, "info": f"Email terkirim ke {', '.join(recipients)}."}
