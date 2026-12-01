# Dataset "Nusantara Motor" — Data Dictionary

Wilayah: **Jabodetabek + Bandung** (15 kota/kabupaten, 14 dealer). Tanggal acuan ("hari ini") = **2026-11-30**.

- **Folder `output/`: data internal SINTETIS** (customer, transaksi, servis, leads, penjualan bulanan, faktor musim). Regenerasi: `python generate_dataset.py --customers 30000 --seed 42` (tambahkan `--with-religion` bila kolom agama dibutuhkan).
- **Folder `reference/`: data wilayah ASLI** (`city_profile.csv`), lengkap dengan sumber. Lihat bagian Sumber di bawah.

## Keamanan data demo
- **NIK** diawali `99` (kode provinsi tidak ada).
- **No HP** diawali `0800` (bukan prefix seluler, tidak akan sampai ke orang sungguhan). Untuk demo WhatsApp, ganti beberapa baris dengan nomor HP tim.
- **Email cabang** memakai domain `.example`. Untuk demo kirim Excel, ganti dengan inbox uji tim.
- Baca `no_hp` dan `nik` sebagai **teks** (`dtype=str`).

## Relasi tabel
```
dealers (dealer_code) ─┬─ salespeople (dealer_code)
                       ├─ customers (dealer_code, sales_id)
                       └─ leads (dealer_code, sales_id)
customers (customer_id) ─┬─ transactions  [riwayat pembelian, setara H1]
                         ├─ services      [riwayat servis, setara H2]
                         └─ leads         [customer_id kosong = prospek baru]
promos (alasan_drop_sasaran) ── leads (alasan_drop)
kota ── market_monthly, external_factors, city_profile, customers, leads
```

## File
| File | Baris | Isi |
|---|---|---|
| `customers.csv` | ~30.000 | Satu baris per customer (per KTP), mengikuti field F3. Sumber fitur 1 (retargeting / re-purchase). |
| `transactions.csv` | ~51.000 | Semua pembelian motor 12 tahun terakhir, dengan pola musiman. |
| `services.csv` | ~328.000 | Semua servis per unit. |
| `leads.csv` | 8.000 | Prospek Jun 2025 – Nov 2026: Deal / Drop / Follow Up, alasan drop, catatan sales. Sumber fitur 2. |
| `promos.csv` | 8 | Promo yang dipetakan ke tiap alasan drop. |
| `market_monthly.csv` | ~9.800 | Unit terjual per bulan × kota × segmen (2016–Nov 2026), plus unit periode sama tahun lalu dan faktor musim. |
| `external_factors.csv` | ~700 | Per bulan × kota (2023–2026), format mirip F1: growth YoY, faktor eksternal, % pengaruh musim, pekerjaan pembeli dominan. **Kolom `sumber` = simulasi.** |
| `dealers.csv`, `salespeople.csv` | 14 / 70 | Dealer fiktif (beserta wilayah layanan dan email cabang) dan sales (12% tidak aktif). |
| `reference/city_profile.csv` | 15 | **Data asli:** penduduk, UMK 2026, rata-rata lama sekolah per kota/kab. |

## Pola musiman (di transactions, leads, market_monthly)
- **Menjelang Lebaran (THR):** sekitar 6 minggu sebelum Idul Fitri, penjualan ±1,6×.
- **Pasca Lebaran:** sekitar 4 minggu setelahnya, ±0,6×.
- **Desember:** ±1,35×. **Januari–Februari:** ±0,85×. **Juni–Juli:** ±1,08×.
- **Pandemi:** Apr–Agu 2020, ±0,4×.

Contoh hasil: Maret 2025 (menjelang Lebaran 31 Mar) ±690 unit, April 2025 ±290 unit, Desember ±600 unit, bulan normal ±450 unit.

## customers.csv
| Kolom | Keterangan | Bisa jadi filter prompt |
|---|---|---|
| customer_id, nik, nama | Identitas | Tidak |
| gender | Laki Laki / Perempuan | Ya |
| tanggal_lahir, umur, rentang_umur | 17-20 … > 50 Tahun | Ya |
| pekerjaan, pendidikan | 11 kategori pekerjaan, 6 jenjang pendidikan | Ya |
| pengeluaran_range, pengeluaran_value | Rentang SES; value = batas atas (rentang teratas = 12 jt) | Ya |
| agama | Hanya jika `--with-religion` | Ya |
| ring_area, sales_type | Ring 1/2/3; Regular / Fleet | Ya |
| no_hp, alamat, kelurahan…provinsi (+ kode) | Kontak dan wilayah | Wilayah: Ya |
| jumlah_pembelian, first_purchase_date, last_purchase_date | Ringkasan riwayat beli | Ya |
| last_segment, last_series, last_unit_type, last_unit_code, last_otr, last_qty_unit | Unit terakhir. Segmen: Cub, AT Low, AT Mid, AT High, Sport | Ya |
| last_payment_method, last_leasing_*, last_dp, last_installment, last_tenor_bulan, last_tenor_range | Pembayaran terakhir | Ya |
| sisa_tenor_bulan | Sisa cicilan per tanggal acuan; 0 = lunas | Ya |
| avg_buying_cycle_years, buying_cycle_basis | Rata-rata jarak beli per KTP; jika baru 1x beli dipakai rata-rata segmen | Tidak |
| next_purchase_date | last_purchase_date + avg_buying_cycle (bisa overdue) | Ya |
| segment_macro(_level), segment_micro(_level) | Sesuai definisi F3 (persentil 33/66) | Ya |
| last_service_* , service_count_12m | Servis terakhir (kosong = tidak pernah servis) | Ya |
| dealer_code, dealer_name, region, email_cabang | Dealer dan email tujuan Excel | Ya (dealer) |
| sales_id, sales_name | Kosong jika sales tidak aktif (aturan F6 rules 2) | Tidak |
| propensity | Skor peluang beli 0–1. **Anggap sebagai data dari sistem lain** (seperti "Ability to Buy" di F3); aplikasi tidak perlu ML | Ya |

## leads.csv
| Kolom | Keterangan |
|---|---|
| lead_id, customer_id, lead_type | customer_id kosong = prospek baru |
| nama … kecamatan | Demografi (untuk analisis lookalike Drop vs Deal) |
| series_dimiliki | Motor yang dimiliki (customer existing) |
| tanggal_lead, tanggal_update, sumber_lead | Jun 2025 – Nov 2026, ikut pola musiman |
| model_diminati, rencana_bayar | Kredit / Tunai |
| status, tahap_terakhir | Deal / Drop / Follow Up; Prospek → Test Ride → Simulasi Kredit → Pengajuan Leasing → SPK |
| alasan_drop | 8 alasan; berkorelasi dengan profil |
| catatan_sales | Teks bebas untuk dibaca LLM |
| dealer_code, sales_id | Assignment |

## market_monthly.csv / external_factors.csv
| Kolom | Keterangan |
|---|---|
| periode, tahun, bulan, provinsi, kota | Kunci waktu dan wilayah |
| segment (market_monthly saja) | Cub / AT Low / AT Mid / AT High / Sport |
| unit_terjual, unit_tahun_lalu, nilai_otr | Penjualan internal Nusantara Motor |
| growth_yoy_pct (external_factors) | Pertumbuhan dibanding bulan yang sama tahun lalu |
| faktor_musim / faktor_eksternal | Menjelang Lebaran (THR), Pasca Lebaran, Bonus & promo akhir tahun, Awal tahun, Tahun ajaran baru, Pandemi, Normal |
| pengaruh_musim_pct | Besar efek musim yang dipakai simulasi (misalnya +60%). **Simulasi, bukan hasil riset** |
| pekerjaan_dominan | 3 pekerjaan pembeli terbanyak bulan itu (format "A;B;C" seperti kolom Worker di F1) |

Catatan: angka per kota per bulan kecil (puluhan unit) karena ini data satu jaringan dealer, bukan pasar total. Wajar jika growth YoY per kota naik-turun tajam.

## Yang dihitung di aplikasi (bergantung waktu input user)
- **Buying cycle status (F4):** selisih hari antara tanggal acuan user dan `next_purchase_date`. Hot = ±14 hari, Medium = ±28 hari, Low = di luar itu.
- **Skor urgensi (F4):** 40% buying cycle + 30% segment_macro_level + 20% segment_micro_level + 10% propensity (normalisasi 0–1; level kecil = prioritas tinggi).

## Pemetaan ke kolom Excel F5
| Kolom Excel | Kolom dataset |
|---|---|
| Nama, Gender, Alamat, Kelurahan, Kecamatan, Kota/Kabupaten, Propinsi | nama, gender, alamat, kelurahan_code, kecamatan_code, kota_code, provinsi_code |
| No HP | no_hp |
| Sales Date | last_purchase_date |
| Varian Motor Sebelumnya | last_unit_code |
| Assign Dealer Code | dealer_code |
| Propensity | propensity |
| Pendidikan, Pengeluaran, Tanggal Lahir | pendidikan, pengeluaran_value, tanggal_lahir |
| Jenis Penjualan | last_payment_method |
| Sales ID, Nama Salesman | sales_id, sales_name |
| Nama Leasing Sebelumnya | last_leasing_code |
| Remarks / Deskripsi Event | diisi aplikasi (misalnya "Gen AI") |

Field kode internal (kode MD, Source Leads, Platform Data, nama sistem sumber data) sengaja tidak dibuat.

## Sumber data asli (reference/city_profile.csv)
- UMP DKI Jakarta 2026 Rp5.729.876 (Kepgub DKI 1142/2025): [Metrotvnews](https://www.metrotvnews.com/read/NleC9MRe-ump-jakarta-2026-naik-rp333-ribu-berlaku-1-januari)
- UMK Jawa Barat 2026 (Kepgub 561/Kep.862-Kesra/2025): [GoodStats](https://data.goodstats.id/statistic/simak-daftar-umk-jawa-barat-2026-xGgha), [Bisnis.com](https://ekonomi.bisnis.com/read/20251228/12/1939966/daftar-umk-jabar-2026-di-27-wilayah-bekasi-nyaris-tembus-rp6-juta)
- UMK Banten 2026 (Kepgub Banten 703/2025): [PPID Banten (PDF)](https://ppid.bantenprov.go.id/storage/document/kepgub-banten-upah-minimum-kabupaten-dan-kota-tahun-2026-202512241557.pdf)
- Penduduk DKI per kota, Semester I 2025 (Dukcapil): [Metrotvnews](https://www.metrotvnews.com/read/N0BC1W71-dukcapil-tetapkan-data-resmi-penduduk-dki-jakarta-semester-i-2025-berapa-jumlahnya)
- Proyeksi penduduk Jawa Barat 2025 (BPS): [Databoks](https://databoks.katadata.co.id/en/demographics/statistics/684044dfb1707/west-java-population-projection-for-2025)
- Penduduk Kabupaten Tangerang 2024 (BPS): [Databoks](https://databoks.katadata.co.id/en/demographics/statistics/87438a17602c519/the-population-of-tangerang-regency-is-337-million-people-data-as-of-2024); Kota Tangerang dan Tangerang Selatan 2024 (BPS, dibulatkan): [TVRI News](https://nasional.tvrinews.com/berita/tzzcsv0-pemekaran-banten-tangerang-raya-diproyeksi-jadi-provinsi-berkekuatan-ekonomi-besar)
- Rata-rata lama sekolah 2025 (BPS): [Jabar](https://databoks.katadata.co.id/layanan-konsumen-kesehatan/statistik/5346a0210a98ff9/ratarata-lama-sekolah-penduduk-kabupaten-bogor-capai-872-tahun-pada-2025), [DKI](https://databoks.katadata.co.id/layanan-konsumen-kesehatan/statistik/4a7a5b2ef152a24/ratarata-lama-sekolah-penduduk-kota-jakarta-timur-capai-1201-tahun-pada-2025), [Banten](https://databoks.katadata.co.id/pendidikan/statistik/043e4440a6cbc76/ratarata-lama-sekolah-penduduk-kota-tangerang-selatan-naik-menjadi-121-tahun). Kosong untuk Jakarta Utara, Kab. Bandung, Kab. Bekasi (belum ditemukan).

Catatan: sumber penduduk tidak seragam (Dukcapil untuk DKI, proyeksi BPS untuk Jabar, BPS 2024 untuk Banten), jadi angka penduduk antarprovinsi sebaiknya dipakai sebagai gambaran skala, bukan perbandingan presisi.
