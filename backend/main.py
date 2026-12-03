"""API Nusantara CRM Assistant.

Jalankan dari root repo:  uvicorn backend.main:app --port 8000 --reload
Dokumentasi API:          http://localhost:8000/docs
"""
import asyncio
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError, OperationalError

from backend.routers import chat, dashboard, export_excel, history, send_email, users, drop_chat, send_wa
from backend.services import bootstrap
from backend.services.security import require_internal_key


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Coba siapkan tabel di thread terpisah. Kalau database belum terjangkau backend TETAP start,
    # dan persiapan diulang otomatis pada request berikutnya.
    asyncio.get_running_loop().run_in_executor(None, bootstrap.ensure_ready)
    yield


def db_ready():
    """Dependency semua endpoint: pastikan tabel siap; kalau database tidak terjangkau -> 503 yang jelas."""
    if not bootstrap.ensure_ready(retries=1, wait=0):
        from fastapi import HTTPException
        raise HTTPException(503, "Database tidak terjangkau. Cek koneksi Supabase (proyek aktif / VPN / jaringan).")


app = FastAPI(title="Nusantara CRM Assistant", lifespan=lifespan)


@app.exception_handler(OperationalError)
@app.exception_handler(DBAPIError)
async def db_error_handler(request: Request, exc: Exception):
    return JSONResponse(status_code=503, content={"detail": "Database tidak terjangkau. Coba lagi sebentar."})


app.include_router(users.router, dependencies=[Depends(db_ready)])
app.include_router(chat.router, dependencies=[Depends(db_ready)])
app.include_router(history.router, dependencies=[Depends(db_ready)])
app.include_router(dashboard.router, dependencies=[Depends(db_ready)])
app.include_router(export_excel.router, dependencies=[Depends(require_internal_key)])
app.include_router(send_email.router, dependencies=[Depends(require_internal_key)])
app.include_router(drop_chat.router, dependencies=[Depends(db_ready)])
app.include_router(send_wa.router)  # simulasi, tidak butuh database (API key dicek di router)


@app.get("/health")
def health():
    return {"status": "ok", "db_ready": bootstrap._ready}
