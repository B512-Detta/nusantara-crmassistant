# Frontend (sementara: Flask + HTML/JS biasa)

Rencana Next.js **ditunda**. UI saat ini:
- `app.py` : entry point (Flask)
- `web.py` : login (tabel app_users lewat backend), sidebar per role (admin/sales), halaman, dan **proxy** ke backend (`/crm-assistant/api/...` -> `BACKEND_URL`).
  `session_id` diambil dari sesi login, bukan dari browser.
- `templates/` : HTML (Jinja). `chatbot.html` dipakai untuk dua chatbot.
- `static/js/chat.js` : logika chat (kirim pesan, riwayat, grafik Plotly.js, tabel, download Excel)
- `static/css/style.css`

Jalankan dari root repo (backend harus jalan dulu):
```bash
uvicorn backend.main:app --port 8000
python frontend/app.py     # http://localhost:5000/crm-assistant/  (login: ADMIN_USERNAME / ADMIN_PASSWORD di .env)
```

Kalau nanti pindah ke Next.js, cukup panggil endpoint backend yang sama
(`/api/retargeting/chat`, `/api/retargeting/history`, `/api/retargeting/reset`, `/api/export/excel`).
