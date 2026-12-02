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
| `tests/` | tes skor urgensi dan filter (fitur 1); filter lead drop, promo, kemiripan, WA mock (fitur 2) | |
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
pytest                                          # tes fitur 1 & 2 (tanpa DB/LLM)
```
> Di macOS port 5000 sering dipakai *AirPlay Receiver*. Bila frontend gagal start ("Address already in use"): matikan AirPlay Receiver di
> System Settings → General → AirDrop & Handoff, atau jalankan `cd frontend && python -c "from web import app; app.run(port=5001, debug=True)"`.

## Status fitur
| Fitur | Status |
|---|---|
| 1. Retargeting re-purchase | Jalan: agent LangChain (`ai/agent.py`) -> filter -> SQL Postgres -> skor urgensi -> ringkasan + grafik + tabel + Excel. Memori chat sementara di RAM backend (1 percakapan terakhir; hilang saat server mati / logout) |
| 2. Lead drop | Jalan: agent LangChain (`ai/drop_agent.py`) dengan 3 tool -> cari lead Drop (filter periode/kota/alasan/dll -> SQL aman) -> ringkasan + 4 grafik + tabel + Excel; analisis kemiripan Deal vs Drop (skor aturan sederhana, tanpa ML); promo per alasan drop + draf pesan WA; tombol kirim WA (**simulasi**). Detail di bagian *Fitur 2* di bawah |
| Kirim WA | **Simulasi saja**: dicatat ke `data/output/wa_log.jsonl` (`backend/services/wa_sender.py`), tidak ada WhatsApp sungguhan |
| Kirim email | Belum (`backend/services/mailer.py` masih TODO) |

## Endpoint backend
| Method | Path | Fungsi |
|---|---|---|
| POST | `/api/retargeting/chat` | `{message, session_id}` -> `{answer, filter, total, shown, rows}` |
| GET | `/api/retargeting/history?session_id=` | riwayat chat untuk ditampilkan ulang |
| POST | `/api/retargeting/reset` | hapus memori chat user |
| POST | `/api/export/excel` | `{rows}` -> file .xlsx |
| POST | `/api/drop/chat` | `{message, session_id}` -> `{answer, filter, total, shown, rows, summary, analysis, has_promo}` |
| GET | `/api/drop/history?session_id=` | riwayat chat lead drop (respons lengkap) |
| POST | `/api/drop/reset` | hapus memori chat lead drop |
| POST | `/api/drop/send-wa` | `{items:[{lead_id, promo_id, pesan}]}` -> catat pengiriman **simulasi** |
| GET | `/api/drop/wa-log?limit=` | riwayat kirim simulasi terakhir |

## Fitur 2: Lead drop (cara kerja)
Prompt sales -> LLM mengisi filter (`DropFilter`) -> kode menyusun SQL (SELECT saja, kolom whitelist, bind parameter, `status = 'Drop'` terkunci) -> angka dihitung kode -> LLM menjelaskan.

| File | Fungsi |
|---|---|
| `ai/tools/drop_filter.py` | filter terstruktur, resolusi periode (relatif/absolut; default 3 bulan bila tidak disebut), SQL aman, ringkasan per alasan/kota/sumber/bulan |
| `ai/tools/lookalike.py` | bandingkan distribusi demografi Deal vs Drop, profil dominan Deal, skor kemiripan = jumlah atribut cocok / jumlah atribut |
| `ai/tools/promo_writer.py` | alasan drop -> promo (tabel `promos`), templat pesan WA oleh LLM (1 per promo), isi data per lead oleh kode |
| `ai/drop_agent.py` | agent 3 tool: `cari_lead_drop`, `analisis_kemiripan`, `siapkan_promo`; memori filter + daftar hasil analisis per sesi |
| `backend/routers/drop_chat.py`, `send_wa.py`, `backend/services/wa_sender.py` | endpoint chat, kirim WA simulasi, pencatatan |
| `frontend/static/js/drop.js` | tampilan grafik, tabel, draf pesan, tombol kirim (dimuat sebelum `chat.js`) |

Catatan penting:
- **Periode** memakai kolom `tanggal_update` (tanggal lead di-drop). "Hari ini" = 2026-11-30 (`REFERENCE_DATE`), bukan tanggal sistem.
- **Baseline kemiripan** = lead Deal pada periode yang sama dengan Drop; periode pembanding lain hanya dipakai bila user menyebutnya. Wilayah (kota/dealer) ikut filter Drop, filter demografi tidak.
- **Promo per lead** dipilih dari alasan drop (1 alasan = 1 promo). "Tidak bisa dihubungi" tetap dikirim lewat WA (PRM08).
- **Kirim WA = simulasi.** `no_hp` data sintetis berawalan 0800 (tidak valid); tidak ada integrasi WhatsApp.
- **Promo untuk yang mirip:** `siapkan_promo` memakai daftar hasil analisis terakhir (sama persis dengan yang tampil di layar) selama filter tidak berubah.

## Aturan tim
- Semua data **sintetis**. Jangan taruh data, kode, atau nama merek/perusahaan asli kantor di repo ini.
- Jangan commit `.env`, password, atau API key.
- Kerja di branch (`feat/...`), gabung lewat Pull Request, jangan push langsung ke `main`.
