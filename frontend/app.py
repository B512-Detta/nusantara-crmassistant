"""Entry point frontend (Flask + HTML/JS biasa).

Jalankan dari root repo:  python frontend/app.py   ->  http://localhost:5000/crm-assistant/
Backend harus jalan juga: uvicorn backend.main:app --port 8000
"""
from web import PREFIX, app

if __name__ == "__main__":
    print(f"Buka: http://localhost:5000{PREFIX}/")
    app.run(host="0.0.0.0", port=5000, debug=True, threaded=True)
