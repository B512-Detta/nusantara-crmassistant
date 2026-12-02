"""Router export Excel."""
from datetime import datetime

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

from backend.services.excel_builder import build_excel

router = APIRouter(prefix="/api/export", tags=["export"])

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class ExcelIn(BaseModel):
    rows: list[dict]
    filename: str = "retargeting"
    sheet_name: str = "Retargeting"


@router.post("/excel")
def export_excel(body: ExcelIn):
    if not body.rows:
        raise HTTPException(400, "Tidak ada data untuk diekspor")
    name = f"{body.filename}_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
    return Response(
        content=build_excel(body.rows, body.sheet_name),
        media_type=XLSX,
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )
