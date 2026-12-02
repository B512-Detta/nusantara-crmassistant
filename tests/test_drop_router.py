"""Router fitur 2 mengikuti pola fitur 1: API key internal + riwayat chat_history (tanpa DB/LLM sungguhan)."""
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import drop_chat, send_wa
from backend.services import wa_sender

app = FastAPI()
app.include_router(drop_chat.router)
app.include_router(send_wa.router)
client = TestClient(app)


def _fake_agent(saved_filter):
    def ask(question, username, prev=None):
        return {"answer": "ok", "filter": None, "saved_filter": saved_filter, "total": 2, "rows": [{"lead_id": "A"}],
                "summary": None, "analysis": None, "has_promo": False}
    return ask


def _patch_store(monkeypatch, saved):
    monkeypatch.setattr(drop_chat.chat_store, "last_turn", lambda u, k: None)
    monkeypatch.setattr(drop_chat.chat_store, "save", lambda *a, **kw: saved.append((a, kw)) or 7)


def test_endpoint_menolak_tanpa_api_key(monkeypatch):
    monkeypatch.setenv("INTERNAL_API_KEY", "rahasia-uji")
    assert client.post("/api/drop/chat", json={"message": "x", "username": "a"}).status_code == 401
    assert client.post("/api/drop/send-wa", json={"items": []}).status_code == 401
    assert client.get("/api/drop/wa-log").status_code == 401
    assert client.get("/api/drop/history", params={"username": "a"}).status_code == 401


def test_chat_disimpan_dengan_kind_approach(monkeypatch):
    monkeypatch.delenv("INTERNAL_API_KEY", raising=False)
    saved = []
    _patch_store(monkeypatch, saved)
    monkeypatch.setattr(drop_chat.drop_agent, "ask", _fake_agent({"last_n_months": 3}))
    res = client.post("/api/drop/chat", json={"message": "lead drop", "username": "sales1"}).json()
    args, kw = saved[0]
    assert args[:3] == ("sales1", "approach", "lead drop")
    assert kw == {"filter_": {"last_n_months": 3}, "total": 2, "shown": 1}
    assert res["id"] == 7 and "saved_filter" not in res


def test_sapaan_tanpa_tool_tidak_menyimpan_filter(monkeypatch):
    monkeypatch.delenv("INTERNAL_API_KEY", raising=False)
    saved = []
    _patch_store(monkeypatch, saved)
    monkeypatch.setattr(drop_chat.drop_agent, "ask", _fake_agent(None))
    client.post("/api/drop/chat", json={"message": "halo", "username": "sales1"})
    assert saved[0][1] == {"filter_": None, "total": None, "shown": None}


def test_kirim_wa_dengan_api_key(monkeypatch, tmp_path):
    monkeypatch.setenv("INTERNAL_API_KEY", "rahasia-uji")
    monkeypatch.setattr(wa_sender, "LOG_PATH", tmp_path / "wa.jsonl")
    res = client.post("/api/drop/send-wa", headers={"X-API-Key": "rahasia-uji"},
                      json={"items": [{"lead_id": "A", "promo_id": "PRM01", "pesan": "halo"}]})
    assert res.status_code == 200 and res.json()["mode"] == "simulasi"
