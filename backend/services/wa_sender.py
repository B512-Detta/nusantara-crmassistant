"""Pengirim WhatsApp MOCK (simulasi). TIDAK pernah memanggil layanan WA sungguhan.

Setiap "pengiriman" hanya dicatat (log + file JSONL) dengan status "terkirim (simulasi)".
Catatan: no_hp di data sintetis berawalan 0800 (tidak valid), jadi pengiriman sungguhan memang mustahil.
"""
import json
import threading
from datetime import datetime
from pathlib import Path

LOG_PATH = Path(__file__).resolve().parents[2] / "data" / "output" / "wa_log.jsonl"  # data/output/* di-gitignore
STATUS_OK = "terkirim (simulasi)"
_lock = threading.Lock()


def send_wa(lead_id: str, promo_id: str, pesan: str) -> dict:
    """Catat satu pengiriman simulasi. Return {lead_id, promo_id, waktu, status}."""
    record = {
        "lead_id": lead_id,
        "promo_id": promo_id,
        "waktu": datetime.now().isoformat(timespec="seconds"),
        "status": STATUS_OK,
        "pesan": pesan,
    }
    with _lock:
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with LOG_PATH.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(f"[WA-SIMULASI] {lead_id} <- {promo_id}")
    return {k: record[k] for k in ("lead_id", "promo_id", "waktu", "status")}


def read_log(limit: int = 50) -> list[dict]:
    """Riwayat kirim terakhir (tanpa isi pesan)."""
    if not LOG_PATH.exists():
        return []
    lines = LOG_PATH.read_text(encoding="utf-8").splitlines()[-limit:]
    return [{k: v for k, v in json.loads(x).items() if k != "pesan"} for x in lines]
