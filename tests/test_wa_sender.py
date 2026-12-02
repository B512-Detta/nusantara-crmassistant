import json

from backend.services import wa_sender


def test_send_wa_hanya_mencatat_dan_status_simulasi(tmp_path, monkeypatch):
    monkeypatch.setattr(wa_sender, "LOG_PATH", tmp_path / "wa_log.jsonl")
    res = wa_sender.send_wa("L1", "PRM01", "halo")
    assert res["status"] == "terkirim (simulasi)" and res["lead_id"] == "L1" and res["promo_id"] == "PRM01" and res["waktu"]
    rec = json.loads((tmp_path / "wa_log.jsonl").read_text().splitlines()[0])
    assert rec["pesan"] == "halo"
    assert wa_sender.read_log() == [{k: v for k, v in rec.items() if k != "pesan"}]


def test_tidak_ada_import_layanan_http():
    src = open(wa_sender.__file__, encoding="utf-8").read()
    assert "requests" not in src and "httpx" not in src
