"""API Nusantara CRM Assistant.

Jalankan dari root repo:  uvicorn backend.main:app --port 8000 --reload
Dokumentasi API:          http://localhost:8000/docs
"""
from fastapi import FastAPI

from backend.routers import chat, drop_chat, export_excel, send_wa

app = FastAPI(title="Nusantara CRM Assistant")
app.include_router(chat.router)
app.include_router(export_excel.router)
app.include_router(drop_chat.router)
app.include_router(send_wa.router)


@app.get("/health")
def health():
    return {"status": "ok"}
