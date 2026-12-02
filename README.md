# Nusantara CRM Assistant

Asisten CRM berbasis AI untuk tim sales dealer motor (data sintetis, merek fiktif "Nusantara Motor", wilayah Jabodetabek + Bandung).
Dibuat untuk demo day *Innovation in AIction*.

## Dua fitur
1. **Retargeting re-purchase** — sales mengetik kriteria (model, periode beli, umur, pekerjaan, pengeluaran) → AI menyaring pelanggan, menghitung skor urgensi → tabel → Excel → email ke cabang.
2. **Lead drop** — sales menanyakan lead yang drop dalam periode tertentu → tabel/grafik → AI menganalisis kemiripan dengan pelanggan yang akhirnya beli → promo per alasan drop → kirim via WhatsApp.

## Alur
`prompt sales → LLM (filter terstruktur) → SQL ke Postgres → skor urgensi → LLM menjelaskan/menyusun promo → Excel/Email/WA`

## Struktur folder
| Folder | Isi | Pemilik |
|---|---|---|
| `data/` | generator dataset sintetis, kamus data, data referensi | |
| `db/` | loader ke Postgres, catatan skema | |
| `ai/` | prompt, tools (filter→SQL, skor urgensi, lookalike, promo), agent | |
| `backend/` | API FastAPI (chat, export Excel, email, WA) | |
| `frontend/` | UI sementara: Flask + HTML/JS biasa (login, sidebar, chat). Rencana Next.js ditunda | |
| `tests/` | tes skor urgensi dan filter | |
| `docs/` | draf submission, diagram, catatan tim | |

## Setup lokal
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # isi DATABASE_URL dan GOOGLE_API_KEY
python3 data/generate_dataset.py      # opsional: buat ulang CSV (seed 42)
python3 db/load_to_postgres.py        # muat CSV ke Postgres
```

## Menjalankan (2 terminal, dari root repo)
```bash
uvicorn backend.main:app --port 8000 --reload   # backend API  -> http://localhost:8000/docs
python frontend/app.py                          # frontend     -> http://localhost:5000/crm-assistant/  (login: ADMIN_USERNAME / ADMIN_PASSWORD di .env)
pytest                                          # tes skor urgensi & builder SQL
```

## Login & role
Login memakai tabel `app_users` di Postgres. Saat backend start pertama kali, admin awal dibuat otomatis
dari `ADMIN_USERNAME` / `ADMIN_PASSWORD` di `.env` (ganti password setelah login lewat menu Maintenance User).

| Menu | admin | sales |
|---|---|---|
| Maintenance User (CRUD user + role) | ✅ | ❌ |
| Chatbot Retargeting | ✅ | ✅ |
| Chatbot Approach Drop | ✅ | ✅ |
| History Retargeting (dikelompokkan per user) | ✅ | ❌ |
| History Approach Drop | ✅ | ❌ |

Akses dicek di server (Flask), bukan hanya disembunyikan di sidebar. Frontend -> backend dilindungi header
`X-API-Key` (`INTERNAL_API_KEY` di `.env`).

## Status fitur
| Fitur | Status |
|---|---|
| 1. Retargeting re-purchase | Jalan: agent LangChain (`ai/agent.py`) -> filter -> SQL Postgres -> skor urgensi -> ringkasan + grafik + tabel + Excel |
| Riwayat chat | Disimpan di Postgres (`chat_history`): pertanyaan, jawaban, filter, jumlah hasil. Tabel lama ditampilkan ulang dengan menjalankan filternya lagi. LLM menerima 1 percakapan terakhir sebagai konteks |
| 2. Lead drop | UI masih data statis (dikerjakan anggota tim lain). Menu History Approach membaca `chat_history` dengan `kind='approach'` |
| Kirim email / WA | Belum (`backend/services/mailer.py`, `wa_sender.py` masih TODO) |

## Tabel aplikasi (dibuat otomatis oleh backend)
| Tabel | Isi |
|---|---|
| `app_users` | username, nama, role (`admin`/`sales`), password_hash (PBKDF2), is_active, created_at |
| `chat_history` | id, username, kind (`retargeting`/`approach`), question, answer, filter (JSONB), total, shown, created_at |

Untuk menyimpan chat dari chatbot lain cukup panggil `backend.services.chat_store.save(username, kind, question, answer, ...)`.

## Endpoint backend
| Method | Path | Fungsi |
|---|---|---|
| POST | `/api/auth/login` | `{username, password}` -> data user |
| GET / POST | `/api/users` | daftar user / tambah user |
| PUT / DELETE | `/api/users/{username}` | ubah / hapus user (minimal 1 admin aktif tetap ada) |
| POST | `/api/retargeting/chat` | `{message, username}` -> `{id, answer, filter, total, shown, rows}` (otomatis tersimpan) |
| GET | `/api/retargeting/history?username=` | semua chat retargeting milik user |
| POST | `/api/retargeting/rerun` | `{filter}` -> baris tabel (untuk riwayat) |
| GET | `/api/history/{kind}?q=&date_from=&date_to=` | riwayat dikelompokkan per user |
| POST | `/api/export/excel` | `{rows}` -> file .xlsx |

## Aturan tim
- Semua data **sintetis**. Jangan taruh data, kode, atau nama merek/perusahaan asli kantor di repo ini.
- Jangan commit `.env`, password, atau API key.
- Kerja di branch (`feat/...`), gabung lewat Pull Request, jangan push langsung ke `main`.
