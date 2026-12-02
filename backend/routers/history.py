"""Router riwayat chat untuk halaman History (admin), dikelompokkan per user."""
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends

from backend.services import chat_store
from backend.services.security import require_internal_key

router = APIRouter(prefix="/api/history", tags=["history"], dependencies=[Depends(require_internal_key)])


@router.get("/{kind}")
def grouped(kind: str, q: Optional[str] = None, date_from: Optional[date] = None, date_to: Optional[date] = None):
    """kind = 'retargeting' / 'approach'. -> {groups: [{username, nama, role, count, last_at, items[]}]}"""
    return {"groups": chat_store.grouped_by_user(kind, q=q, date_from=date_from, date_to=date_to)}
