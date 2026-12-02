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
python frontend/app.py                          # frontend     -> http://localhost:5000/crm-assistant/  (login demo: admin / admin123)
pytest                                          # tes skor urgensi & builder SQL
```

## Status fitur
| Fitur | Status |
|---|---|
| 1. Retargeting re-purchase | Jalan: agent LangChain (`ai/agent.py`) -> filter -> SQL Postgres -> skor urgensi -> ringkasan + grafik + tabel + Excel. Memori chat sementara di RAM backend (1 percakapan terakhir; hilang saat server mati / logout) |
| 2. Lead drop | UI masih data statis; backend belum dibuat |
| Kirim email / WA | Belum (`backend/services/mailer.py`, `wa_sender.py` masih TODO) |

## Endpoint backend
| Method | Path | Fungsi |
|---|---|---|
| POST | `/api/retargeting/chat` | `{message, session_id}` -> `{answer, filter, total, shown, rows}` |
| GET | `/api/retargeting/history?session_id=` | riwayat chat untuk ditampilkan ulang |
| POST | `/api/retargeting/reset` | hapus memori chat user |
| POST | `/api/export/excel` | `{rows}` -> file .xlsx |

## Aturan tim
- Semua data **sintetis**. Jangan taruh data, kode, atau nama merek/perusahaan asli kantor di repo ini.
- Jangan commit `.env`, password, atau API key.
- Kerja di branch (`feat/...`), gabung lewat Pull Request, jangan push langsung ke `main`.
