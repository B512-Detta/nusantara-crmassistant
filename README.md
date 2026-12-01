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
| `frontend/` | Next.js (chat UI, tabel, tombol kirim) | |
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

## Aturan tim
- Semua data **sintetis**. Jangan taruh data, kode, atau nama merek/perusahaan asli kantor di repo ini.
- Jangan commit `.env`, password, atau API key.
- Kerja di branch (`feat/...`), gabung lewat Pull Request, jangan push langsung ke `main`.
