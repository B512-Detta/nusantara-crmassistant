"""API Nusantara CRM Assistant.

Jalankan dari root repo:  uvicorn backend.main:app --port 8000 --reload
Dokumentasi API:          http://localhost:8000/docs
"""
from fastapi import FastAPI

from backend.routers import chat, export_excel

app = FastAPI(title="Nusantara CRM Assistant")
app.include_router(chat.router)
app.include_router(export_excel.router)


@app.get("/health")
def health():
    return {"status": "ok"}
