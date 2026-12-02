"""Halaman web (Flask): login, sidebar, halaman chat, dan proxy API ke backend FastAPI."""
import os

import requests
from dotenv import load_dotenv
from flask import (
    Flask, Response, render_template, request, jsonify, redirect, url_for, session
)

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")

PREFIX = "/crm-assistant"

app = Flask(
    __name__,
    static_folder="static",
    static_url_path=f"{PREFIX}/static",
)
app.secret_key = os.getenv("FRONTEND_SECRET_KEY", "crm-assistant-dev-secret")

# ── Data statis (login demo, belum pakai DB) ─────────────────
USERS = {"admin": "admin123"}

SIDEBAR = [
    {"id": "retargeting", "name": "Retargeting Customer", "icon": "bi-envelope-paper-fill"},
    {"id": "approach", "name": "Approach Prospect Drop", "icon": "bi-bar-chart-line-fill"},
]


@app.context_processor
def inject_globals():
    return {"sidebar_items": SIDEBAR, "prefix": PREFIX, "current_user": session.get("user")}


# ── Auth ──────────────────────────────────────────────────────
@app.route(f"{PREFIX}/login")
def page_login():
    if session.get("user"):
        return redirect(url_for("page_retargeting"))
    return render_template("login.html")


@app.route(f"{PREFIX}/api/login", methods=["POST"])
def api_login():
    data = request.get_json(silent=True) or {}
    username, password = data.get("username", ""), data.get("password", "")
    if USERS.get(username) != password or not password:
        return jsonify({"success": False, "error": "Username atau password salah"}), 401
    session["user"] = username
    return jsonify({"success": True, "username": username})


@app.route(f"{PREFIX}/api/logout", methods=["POST"])
def api_logout():
    try:  # hapus memori chat di backend
        requests.post(f"{BACKEND_URL}/api/retargeting/reset",
                      json={"session_id": session.get("user", "default")}, timeout=5)
    except Exception:
        pass
    try:  # hapus memori chat fitur 2
        requests.post(f"{BACKEND_URL}/api/drop/reset",
                      json={"session_id": session.get("user", "default")}, timeout=5)
    except Exception:
        pass
    session.clear()
    return jsonify({"success": True})


# ── Pages ─────────────────────────────────────────────────────
@app.route("/")
@app.route(f"{PREFIX}/")
def index():
    return redirect(url_for("page_retargeting"))


CHATBOTS = {
    "retargeting": {
        "title": "Retargeting Customer",
        "hero": "Retargeting Customer. Lebih Tepat Sasaran.",
        "subtitle": "Tampilkan data customer yang berpotensi membeli lagi dengan kriteria yang kamu tentukan.",
        "placeholder": "Contoh: Tampilkan customer ARKA usia 30-40 tahun, pegawai swasta, pengeluaran > Rp6.000.000",
    },
    "approach": {
        "title": "Approach Prospect Drop",
        "hero": "Approach Prospect Drop. Lebih Mudah Dibaca.",
        "subtitle": "Lihat chart prospect yang drop dan samakan karakteristiknya dengan buyer historis yang mirip.",
        "placeholder": "Contoh: Tampilkan prospect yang drop dan bandingkan dengan buyer historis berdasarkan demografi",
    },
}


@app.route(f"{PREFIX}/retargeting")
def page_retargeting():
    return render_template("chatbot.html", active="retargeting", kind="retargeting", bot=CHATBOTS["retargeting"])


@app.route(f"{PREFIX}/approach")
def page_approach():
    return render_template("chatbot.html", active="approach", kind="approach", bot=CHATBOTS["approach"])


# ── Proxy ke backend FastAPI ─────────────────────────────────
# Browser hanya bicara ke Flask; session_id diambil dari sesi login (tidak bisa dipalsukan dari browser).
def _backend(method: str, path: str, **kwargs):
    try:
        resp = requests.request(method, f"{BACKEND_URL}{path}", **kwargs)
    except requests.RequestException as e:
        return jsonify({"error": f"Tidak bisa menghubungi backend ({BACKEND_URL}): {e}"}), 502
    if resp.headers.get("content-type", "").startswith("application/json"):
        data = resp.json()
        if resp.status_code >= 400:  # FastAPI mengirim {"detail": ...}
            return jsonify({"error": data.get("detail", "Terjadi kesalahan")}), resp.status_code
        return jsonify(data), resp.status_code
    return Response(resp.content, status=resp.status_code, headers={
        k: v for k, v in resp.headers.items() if k.lower() in ("content-type", "content-disposition")
    })


@app.route(f"{PREFIX}/api/retargeting/chat", methods=["POST"])
def api_retargeting_chat():
    message = ((request.get_json(silent=True) or {}).get("message") or "").strip()
    return _backend("POST", "/api/retargeting/chat",
                    json={"message": message, "session_id": session["user"]}, timeout=180)


@app.route(f"{PREFIX}/api/retargeting/history")
def api_retargeting_history():
    return _backend("GET", "/api/retargeting/history", params={"session_id": session["user"]}, timeout=15)


# ── Fitur 2: lead drop ───────────────────────────────────────
@app.route(f"{PREFIX}/api/drop/chat", methods=["POST"])
def api_drop_chat():
    message = ((request.get_json(silent=True) or {}).get("message") or "").strip()
    return _backend("POST", "/api/drop/chat",
                    json={"message": message, "session_id": session["user"]}, timeout=180)


@app.route(f"{PREFIX}/api/drop/history")
def api_drop_history():
    return _backend("GET", "/api/drop/history", params={"session_id": session["user"]}, timeout=15)


@app.route(f"{PREFIX}/api/drop/send-wa", methods=["POST"])
def api_drop_send_wa():
    return _backend("POST", "/api/drop/send-wa", json=request.get_json(silent=True) or {}, timeout=60)


@app.route(f"{PREFIX}/api/export/excel", methods=["POST"])
def api_export_excel():
    return _backend("POST", "/api/export/excel", json=request.get_json(silent=True) or {}, timeout=60)


@app.before_request
def require_login():
    if request.endpoint in ("page_login", "api_login", "static"):
        return
    if not session.get("user"):
        if request.path.startswith(f"{PREFIX}/api/"):
            return jsonify({"error": "Unauthorized"}), 401
        return redirect(url_for("page_login"))
