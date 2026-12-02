"""Bangun file Excel (.xlsx) dari list baris."""
from io import BytesIO

import pandas as pd
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter


def build_excel(rows: list[dict], sheet_name: str = "Data") -> bytes:
    """rows (list of dict, urutan kolom mengikuti dict pertama) -> bytes .xlsx dengan header tebal & lebar kolom pas."""
    df = pd.DataFrame(rows)
    buf = BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name=sheet_name)
        ws = writer.sheets[sheet_name]
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="4361EE")
        for i, col in enumerate(df.columns, start=1):
            width = max([len(str(col))] + [len(str(v)) for v in df[col].head(200)])
            ws.column_dimensions[get_column_letter(i)].width = min(width + 2, 40)
        ws.freeze_panes = "A2"
    return buf.getvalue()
