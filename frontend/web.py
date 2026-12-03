"""Halaman web (Flask): login, sidebar per role, halaman, dan proxy API ke backend FastAPI.

Role:
- admin : semua menu (maintenance user, 2 chatbot, 2 history)
- sales : 2 chatbot saja
"""
import os
from functools import wraps

import requests
from dotenv import load_dotenv
from flask import (
    Flask, Response, abort, render_template, request, jsonify, redirect, url_for, session
)

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")
INTERNAL_API_KEY = os.getenv("INTERNAL_API_KEY", "")

PREFIX = "/crm-assistant"

app = Flask(
    __name__,
    static_folder="static",
    static_url_path=f"{PREFIX}/static",
)
app.secret_key = os.getenv("FRONTEND_SECRET_KEY", "crm-assistant-dev-secret")

# id = path halaman; roles = siapa yang boleh
MENU = [
    {"id": "dashboard/drop-leads", "name": "Dashboard Drop Leads", "icon": "bi-speedometer2", "roles": ("admin",)},
    {"id": "users", "name": "Maintenance User", "icon": "bi-people-fill", "roles": ("admin",)},
    {"id": "retargeting", "name": "Chatbot Retargeting", "icon": "bi-envelope-paper-fill", "roles": ("admin", "sales")},
    {"id": "approach", "name": "Chatbot Approach Drop", "icon": "bi-bar-chart-line-fill", "roles": ("admin", "sales")},
    {"id": "history/retargeting", "name": "History Retargeting", "icon": "bi-clock-history", "roles": ("admin",)},
    {"id": "history/approach", "name": "History Approach Drop", "icon": "bi-journal-text", "roles": ("admin",)},
]

CHATBOTS = {
    "retargeting": {
        "title": "Chatbot Retargeting",
        "hero": "Retargeting Customer. Lebih Tepat Sasaran.",
        "subtitle": "Tampilkan data customer yang berpotensi membeli lagi dengan kriteria yang kamu tentukan.",
        "placeholder": "Contoh: Tampilkan customer ARKA usia 30-40 tahun, pegawai swasta, pengeluaran > Rp6.000.000",
    },
    "approach": {
        "title": "Chatbot Approach Drop",
        "hero": "Approach Prospect Drop. Lebih Mudah Dibaca.",
        "subtitle": "Lihat chart prospect yang drop dan samakan karakteristiknya dengan buyer historis yang mirip.",
        "placeholder": "Contoh: Tampilkan prospect yang drop dan bandingkan dengan buyer historis berdasarkan demografi",
    },
}
HISTORY_TITLES = {"retargeting": "History Retargeting", "approach": "History Approach Drop"}


def current_user() -> dict | None:
    return session.get("user")


@app.context_processor
def inject_globals():
    user = current_user()
    menu = [m for m in MENU if user and user["role"] in m["roles"]]
    return {"sidebar_items": menu, "prefix": PREFIX, "current_user": user}


def role_required(*roles):
    """Halaman / API hanya untuk role tertentu (dicek di server, bukan cuma disembunyikan di sidebar)."""
    def deco(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if current_user()["role"] not in roles:
                if request.path.startswith(f"{PREFIX}/api/"):
                    return jsonify({"error": "Tidak punya akses"}), 403
                abort(403)
            return fn(*args, **kwargs)
        return wrapper
    return deco


# ── Proxy ke backend FastAPI ─────────────────────────────────
def _backend(method: str, path: str, **kwargs):
    headers = kwargs.pop("headers", {})
    if INTERNAL_API_KEY:
        headers["X-API-Key"] = INTERNAL_API_KEY
    try:
        resp = requests.request(method, f"{BACKEND_URL}{path}", headers=headers, **kwargs)
    except requests.RequestException as e:
        return jsonify({"error": f"Tidak bisa menghubungi backend ({BACKEND_URL}): {e}"}), 502
    if resp.headers.get("content-type", "").startswith("application/json"):
        data = resp.json()
        if resp.status_code >= 400:  # FastAPI mengirim {"detail": ...}
            detail = data.get("detail", "Terjadi kesalahan")
            if isinstance(detail, list):  # error validasi Pydantic
                detail = "; ".join(f"{'.'.join(map(str, d.get('loc', [])[1:]))}: {d.get('msg')}" for d in detail)
            return jsonify({"error": detail}), resp.status_code
        return jsonify(data), resp.status_code
    return Response(resp.content, status=resp.status_code, headers={
        k: v for k, v in resp.headers.items() if k.lower() in ("content-type", "content-disposition")
    })


# ── Auth ──────────────────────────────────────────────────────
def _home():
    return url_for("page_retargeting")


@app.route(f"{PREFIX}/login")
def page_login():
    if current_user():
        return redirect(_home())
    return render_template("login.html")


@app.route(f"{PREFIX}/api/login", methods=["POST"])
def api_login():
    data = request.get_json(silent=True) or {}
    try:
        resp = requests.post(f"{BACKEND_URL}/api/auth/login",
                             json={"username": data.get("username", ""), "password": data.get("password", "")},
                             headers={"X-API-Key": INTERNAL_API_KEY} if INTERNAL_API_KEY else {}, timeout=15)
    except requests.RequestException:
        return jsonify({"success": False, "error": "Backend tidak bisa dihubungi"}), 502
    if resp.status_code != 200:
        detail = resp.json().get("detail", "Login gagal")
        # 401 = kredensial salah; 503 = database tidak terjangkau (pesan dari backend ditampilkan apa adanya)
        return jsonify({"success": False, "error": detail}), (503 if resp.status_code == 503 else 401)
    user = resp.json()
    session["user"] = {"username": user["username"], "nama": user["nama"], "role": user["role"]}
    return jsonify({"success": True, "redirect": _home()})


@app.route(f"{PREFIX}/api/logout", methods=["POST"])
def api_logout():
    session.clear()
    return jsonify({"success": True})


# ── Pages ─────────────────────────────────────────────────────
@app.route("/")
@app.route(f"{PREFIX}/")
def index():
    return redirect(_home())


@app.route(f"{PREFIX}/retargeting")
def page_retargeting():
    return render_template("chatbot.html", active="retargeting", kind="retargeting", bot=CHATBOTS["retargeting"])


@app.route(f"{PREFIX}/approach")
def page_approach():
    return render_template("chatbot.html", active="approach", kind="approach", bot=CHATBOTS["approach"])


@app.route(f"{PREFIX}/users")
@role_required("admin")
def page_users():
    return render_template("users.html", active="users")


@app.route(f"{PREFIX}/history/<kind>")
@role_required("admin")
def page_history(kind):
    if kind not in HISTORY_TITLES:
        abort(404)
    return render_template("history.html", active=f"history/{kind}", kind=kind, title=HISTORY_TITLES[kind])


@app.route(f"{PREFIX}/dashboard/drop-leads")
@role_required("admin")
def page_dashboard_drop():
    return render_template("dashboard_drop.html", active="dashboard/drop-leads")


@app.errorhandler(403)
def forbidden(_):
    return render_template("error.html", code=403, message="Kamu tidak punya akses ke halaman ini."), 403


@app.errorhandler(404)
def not_found(_):
    return render_template("error.html", code=404, message="Halaman tidak ditemukan."), 404


# ── API: chatbot retargeting (semua role) ─────────────────────
@app.route(f"{PREFIX}/api/retargeting/chat", methods=["POST"])
def api_retargeting_chat():
    message = ((request.get_json(silent=True) or {}).get("message") or "").strip()
    return _backend("POST", "/api/retargeting/chat",
                    json={"message": message, "username": current_user()["username"]}, timeout=180)


@app.route(f"{PREFIX}/api/retargeting/history")
def api_retargeting_history():
    return _backend("GET", "/api/retargeting/history", params={"username": current_user()["username"]}, timeout=15)


@app.route(f"{PREFIX}/api/retargeting/rerun", methods=["POST"])
def api_retargeting_rerun():
    return _backend("POST", "/api/retargeting/rerun", json=request.get_json(silent=True) or {}, timeout=60)


@app.route(f"{PREFIX}/api/export/excel", methods=["POST"])
def api_export_excel():
    return _backend("POST", "/api/export/excel", json=request.get_json(silent=True) or {}, timeout=60)


@app.route(f"{PREFIX}/api/export/email", methods=["POST"])
def api_export_email():
    return _backend("POST", "/api/export/email", json=request.get_json(silent=True) or {}, timeout=60)
# ── API: chatbot lead drop / approach (semua role) ────────────
@app.route(f"{PREFIX}/api/drop/chat", methods=["POST"])
def api_drop_chat():
    message = ((request.get_json(silent=True) or {}).get("message") or "").strip()
    return _backend("POST", "/api/drop/chat",
                    json={"message": message, "username": current_user()["username"]}, timeout=180)


@app.route(f"{PREFIX}/api/drop/history")
def api_drop_history():
    return _backend("GET", "/api/drop/history", params={"username": current_user()["username"]}, timeout=15)


@app.route(f"{PREFIX}/api/drop/rerun", methods=["POST"])
def api_drop_rerun():
    return _backend("POST", "/api/drop/rerun", json=request.get_json(silent=True) or {}, timeout=60)


@app.route(f"{PREFIX}/api/drop/send-wa", methods=["POST"])
def api_drop_send_wa():
    return _backend("POST", "/api/drop/send-wa", json=request.get_json(silent=True) or {}, timeout=60)


# ── API: admin ────────────────────────────────────────────────
@app.route(f"{PREFIX}/api/users", methods=["GET", "POST"])
@role_required("admin")
def api_users():
    if request.method == "GET":
        return _backend("GET", "/api/users", timeout=15)
    return _backend("POST", "/api/users", json=request.get_json(silent=True) or {}, timeout=15)


@app.route(f"{PREFIX}/api/users/<username>", methods=["PUT", "DELETE"])
@role_required("admin")
def api_user(username):
    if request.method == "DELETE" and username == current_user()["username"]:
        return jsonify({"error": "Tidak bisa menghapus akun sendiri"}), 400
    return _backend(request.method, f"/api/users/{username}", json=request.get_json(silent=True), timeout=15)


@app.route(f"{PREFIX}/api/history/<kind>")
@role_required("admin")
def api_history(kind):
    return _backend("GET", f"/api/history/{kind}", params=request.args.to_dict(), timeout=30)


@app.route(f"{PREFIX}/api/dashboard/drop-leads")
@role_required("admin")
def api_dashboard_drop():
    return _backend("GET", "/api/dashboard/drop-leads", params=request.args.to_dict(), timeout=60)


@app.route(f"{PREFIX}/api/dashboard/drop-leads/options")
@role_required("admin")
def api_dashboard_drop_options():
    return _backend("GET", "/api/dashboard/drop-leads/options", timeout=30)


@app.before_request
def require_login():
    if request.endpoint in ("page_login", "api_login", "static"):
        return
    if not current_user():
        if request.path.startswith(f"{PREFIX}/api/"):
            return jsonify({"error": "Unauthorized"}), 401
        return redirect(url_for("page_login"))
