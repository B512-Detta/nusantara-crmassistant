#!/usr/bin/env python3
"""
Generator dataset sintetis "Nusantara Motor" untuk demo CRM Assistant (NextBuy).

Semua data FIKTIF: nama, NIK, nomor HP, alamat jalan, dealer, sales, dan leasing.
- NIK diawali "99" (kode provinsi yang tidak ada) -> tidak mungkin NIK asli.
- No HP diawali "0800" (bukan prefix seluler) -> lolos filter "awalan 08" tapi tidak
  akan terkirim ke orang sungguhan. Ganti beberapa baris dengan nomor tim untuk demo WA.
- Email cabang memakai domain .example -> ganti dengan inbox uji tim untuk demo email.

Output (folder ./output):
  dealers.csv, salespeople.csv, transactions.csv (H1), services.csv (H2),
  customers.csv (customer view per KTP, mengikuti F3), leads.csv (funnel + alasan drop),
  promos.csv, market_monthly.csv (penjualan bulanan per kota x segmen),
  external_factors.csv (faktor musim per kota per bulan, format mirip F1)

Kolom propensity diperlakukan sebagai skor dari sistem lain (seperti "Ability to Buy" di F3);
aplikasi tidak perlu membangun ML sendiri.

Pemakaian:
  python generate_dataset.py --customers 20000 --seed 42
  python generate_dataset.py --with-religion   # tambahkan kolom agama (default: tidak)
"""
import argparse
import os

import numpy as np
import pandas as pd
from faker import Faker
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import train_test_split

# ---------------------------------------------------------------------------
# Konfigurasi (silakan ubah nama model, harga, wilayah, dealer di sini)
# ---------------------------------------------------------------------------
REF_DATE = pd.Timestamp("2026-11-30")             # "hari ini" dataset
SNAPSHOT_DATE = REF_DATE - pd.DateOffset(years=1)  # titik potong data latih model
HISTORY_START_YEARS = 12                           # pembelian pertama paling lama 12 th lalu

# (series, segment, unit_type, unit_code, OTR Rp). Nama model fiktif.
CATALOG = [
    ("LINCAH 110", "AT Low", "LINCAH 110 CBS", "LC11", 18_500_000),
    ("SKUTA 125", "AT Low", "SKUTA 125 ISS", "SK12", 20_900_000),
    ("FREERIDE 125", "AT Mid", "FREERIDE 125 CONNECTED", "FR12", 24_800_000),
    ("CITRA 125", "AT Mid", "CITRA 125 DELUXE", "CT12", 26_300_000),
    ("NUSA MAX 155", "AT High", "NUSA MAX 155 ABS", "NM15", 34_500_000),
    ("ARKA 160", "AT High", "ARKA 160 ROADSYNC", "AR16", 38_900_000),
    ("RAKYAT 110", "Cub", "RAKYAT 110 SPOKE", "RK11", 17_200_000),
    ("GARUDA 150", "Sport", "GARUDA 150 STANDARD", "GR15", 31_700_000),
    ("RAJAWALI 250", "Sport", "RAJAWALI 250 ABS", "RJ25", 62_000_000),
]
SEGMENTS = ["Cub", "AT Low", "AT Mid", "AT High", "Sport"]
SEG_RANK = {s: i for i, s in enumerate(SEGMENTS)}

# provinsi -> kota -> kecamatan -> kelurahan
GEO = {
    ("31", "DKI Jakarta"): {
        ("3171", "Jakarta Selatan"): {"Kebayoran Baru": ["Senayan", "Gandaria Utara"],
                                      "Tebet": ["Tebet Barat", "Manggarai"],
                                      "Pasar Minggu": ["Pejaten Timur", "Jati Padang"]},
        ("3172", "Jakarta Timur"): {"Duren Sawit": ["Pondok Kelapa", "Klender"],
                                    "Cakung": ["Pulo Gebang", "Cakung Barat"],
                                    "Kramat Jati": ["Cililitan", "Batu Ampar"]},
        ("3173", "Jakarta Pusat"): {"Tanah Abang": ["Bendungan Hilir", "Kebon Melati"],
                                    "Kemayoran": ["Harapan Mulya", "Sumur Batu"]},
        ("3174", "Jakarta Barat"): {"Cengkareng": ["Cengkareng Timur", "Kapuk"],
                                    "Kebon Jeruk": ["Kedoya Utara", "Sukabumi Utara"],
                                    "Kalideres": ["Kalideres", "Pegadungan"]},
        ("3175", "Jakarta Utara"): {"Tanjung Priok": ["Sunter Agung", "Papanggo"],
                                    "Koja": ["Tugu Utara", "Lagoa"]},
    },
    ("32", "Jawa Barat"): {
        ("3271", "Kota Bogor"): {"Bogor Barat": ["Curug Mekar", "Sindang Barang"],
                                 "Tanah Sareal": ["Kedung Badak", "Kebon Pedes"]},
        ("3201", "Kabupaten Bogor"): {"Cibinong": ["Pakansari", "Nanggewer"],
                                      "Gunung Putri": ["Wanaherang", "Bojong Nangka"]},
        ("3276", "Kota Depok"): {"Beji": ["Kemiri Muka", "Pondok Cina"],
                                 "Sukmajaya": ["Mekarjaya", "Abadijaya"],
                                 "Cimanggis": ["Tugu", "Mekarsari"]},
        ("3275", "Kota Bekasi"): {"Bekasi Barat": ["Kranji", "Bintara"],
                                  "Bekasi Timur": ["Margahayu", "Aren Jaya"],
                                  "Medan Satria": ["Pejuang", "Kalibaru"]},
        ("3216", "Kabupaten Bekasi"): {"Cikarang Utara": ["Karangasih", "Simpangan"],
                                       "Tambun Selatan": ["Mangunjaya", "Tridayasakti"]},
        ("3273", "Kota Bandung"): {"Sukasari": ["Gegerkalong", "Isola"],
                                   "Coblong": ["Dago", "Lebakgede"],
                                   "Antapani": ["Antapani Kidul", "Antapani Tengah"]},
        ("3204", "Kabupaten Bandung"): {"Baleendah": ["Andir", "Manggahang"],
                                        "Dayeuhkolot": ["Citeureup", "Pasawahan"]},
    },
    ("36", "Banten"): {
        ("3671", "Kota Tangerang"): {"Cipondoh": ["Poris Plawad", "Kenanga"],
                                     "Karawaci": ["Bugel", "Nusa Jaya"]},
        ("3603", "Kabupaten Tangerang"): {"Kelapa Dua": ["Bencongan", "Curug Sangereng"],
                                          "Cikupa": ["Cikupa", "Talaga"]},
        ("3674", "Kota Tangerang Selatan"): {"Pamulang": ["Pamulang Barat", "Pondok Benda"],
                                             "Ciputat": ["Cipayung", "Serua"],
                                             "Serpong": ["Lengkong Gudang", "Rawa Mekar Jaya"]},
    },
}
# bobot jumlah customer per kota/kab (dinormalisasi otomatis)
KOTA_WEIGHT = {"Jakarta Selatan": 0.07, "Jakarta Timur": 0.09, "Jakarta Pusat": 0.03, "Jakarta Barat": 0.08,
               "Jakarta Utara": 0.05, "Kota Bogor": 0.03, "Kabupaten Bogor": 0.15, "Kota Depok": 0.06,
               "Kota Bekasi": 0.07, "Kabupaten Bekasi": 0.08, "Kota Tangerang": 0.05,
               "Kabupaten Tangerang": 0.09, "Kota Tangerang Selatan": 0.04, "Kota Bandung": 0.06,
               "Kabupaten Bandung": 0.10}
# penyesuaian daya beli dan porsi buruh pabrik per wilayah (asumsi simulasi)
KOTA_WEALTH = {"Jakarta Selatan": 0.45, "Jakarta Pusat": 0.25, "Kota Tangerang Selatan": 0.35,
               "Jakarta Barat": 0.15, "Jakarta Utara": 0.05, "Jakarta Timur": 0.05, "Kota Bekasi": 0.1,
               "Kota Depok": 0.1, "Kota Bandung": 0.1, "Kota Bogor": 0.0, "Kota Tangerang": 0.05,
               "Kabupaten Bekasi": -0.05, "Kabupaten Tangerang": -0.15, "Kabupaten Bogor": -0.25,
               "Kabupaten Bandung": -0.3}
INDUSTRIAL = {"Kabupaten Bekasi": 2.2, "Kabupaten Tangerang": 1.8, "Kabupaten Bogor": 1.4,
              "Kota Tangerang": 1.3, "Kabupaten Bandung": 1.4, "Jakarta Utara": 1.2}

DEALERS = [  # code, name, wilayah yang dilayani, region
    ("NM-JKS01", "Nusantara Motor Jakarta Selatan", ["Jakarta Selatan", "Jakarta Pusat"], "Region Jakarta"),
    ("NM-JKT01", "Nusantara Motor Jakarta Timur", ["Jakarta Timur", "Jakarta Pusat"], "Region Jakarta"),
    ("NM-JKB01", "Nusantara Motor Jakarta Barat", ["Jakarta Barat"], "Region Jakarta"),
    ("NM-JKU01", "Nusantara Motor Jakarta Utara", ["Jakarta Utara"], "Region Jakarta"),
    ("NM-BGR01", "Nusantara Motor Bogor", ["Kota Bogor", "Kabupaten Bogor"], "Region Bodetabek"),
    ("NM-CBN01", "Nusantara Motor Cibinong", ["Kabupaten Bogor"], "Region Bodetabek"),
    ("NM-DPK01", "Nusantara Motor Depok", ["Kota Depok"], "Region Bodetabek"),
    ("NM-BKS01", "Nusantara Motor Bekasi", ["Kota Bekasi"], "Region Bodetabek"),
    ("NM-CKR01", "Nusantara Motor Cikarang", ["Kabupaten Bekasi"], "Region Bodetabek"),
    ("NM-TGR01", "Nusantara Motor Tangerang", ["Kota Tangerang", "Kabupaten Tangerang"], "Region Bodetabek"),
    ("NM-TGS01", "Nusantara Motor Tangerang Selatan", ["Kota Tangerang Selatan"], "Region Bodetabek"),
    ("NM-BDG01", "Nusantara Motor Bandung Dago", ["Kota Bandung"], "Region Bandung"),
    ("NM-BDG02", "Nusantara Motor Bandung Antapani", ["Kota Bandung", "Kabupaten Bandung"], "Region Bandung"),
    ("NM-BLE01", "Nusantara Motor Baleendah", ["Kabupaten Bandung"], "Region Bandung"),
]

# ---------------------------------------------------------------------------
# Musiman: Idul Fitri per tahun (pembelian naik ~6 minggu sebelum, turun ~4 minggu sesudah)
# ---------------------------------------------------------------------------
IDUL_FITRI = ["2014-07-28", "2015-07-17", "2016-07-06", "2017-06-25", "2018-06-15", "2019-06-05",
              "2020-05-24", "2021-05-13", "2022-05-02", "2023-04-22", "2024-04-10", "2025-03-31",
              "2026-03-20"]
SEASON_START = pd.Timestamp("2013-01-01")
SEASON_END = pd.Timestamp("2027-12-31")


def build_season_weights():
    days = pd.date_range(SEASON_START, SEASON_END, freq="D")
    w = np.ones(len(days))
    m = days.month.values
    w[m == 12] *= 1.35              # bonus akhir tahun & promo tutup tahun
    w[(m == 1) | (m == 2)] *= 0.85  # awal tahun sepi
    w[(m == 6) | (m == 7)] *= 1.08  # tahun ajaran baru
    for d in pd.to_datetime(IDUL_FITRI):
        pre = (days >= d - pd.Timedelta(days=42)) & (days < d - pd.Timedelta(days=3))
        post = (days >= d) & (days < d + pd.Timedelta(days=28))
        w[pre] *= 1.6
        w[post] *= 0.6
    covid = (days >= "2020-04-01") & (days <= "2020-08-31")
    w[covid] *= 0.4
    return days, w


SEASON_DAYS, SEASON_W = build_season_weights()


def season_weight(ts):
    i = (pd.Timestamp(ts) - SEASON_START).days
    return SEASON_W[min(max(i, 0), len(SEASON_W) - 1)]


def seasonal_shift(rng, ts, window=45):
    """Geser tanggal target ke tanggal di sekitarnya, dengan peluang mengikuti bobot musiman."""
    i0 = (pd.Timestamp(ts) - SEASON_START).days
    if i0 < 0 or i0 >= len(SEASON_W):
        return pd.Timestamp(ts)
    hi = min(i0 + window + 1, len(SEASON_W))
    i_ref = (REF_DATE - SEASON_START).days
    if i0 <= i_ref:  # jangan dorong transaksi yang sudah terjadi ke masa depan (efek tepi data)
        hi = min(hi, i_ref + 1)
    idx = np.arange(max(i0 - window, 0), hi)
    p = SEASON_W[idx] / SEASON_W[idx].sum()
    return SEASON_START + pd.Timedelta(days=int(rng.choice(idx, p=p)))
SALES_PER_DEALER = 5
SALES_INACTIVE_RATE = 0.12  # sales yang sudah tidak aktif -> assignment NULL (rules 2)

LEASINGS = [("LS01", "PT Kredit Mitra Nusantara"), ("LS02", "PT Dana Motor Sejahtera"),
            ("LS03", "PT Arta Pembiayaan Indonesia"), ("LS04", "PT Multi Finansial Rakyat")]

OCCUPATIONS = ["Pegawai Swasta", "Wiraswasta/Pedagang", "PNS", "TNI/Polri", "Guru/Dosen",
               "Pelajar/Mahasiswa", "Ibu Rumah Tangga", "Petani/Nelayan", "Buruh Pabrik",
               "Driver/Ojek Online", "Profesional"]
OCC_WEALTH = {"Pegawai Swasta": 0.3, "Wiraswasta/Pedagang": 0.35, "PNS": 0.5, "TNI/Polri": 0.45,
              "Guru/Dosen": 0.35, "Pelajar/Mahasiswa": -0.6, "Ibu Rumah Tangga": -0.2,
              "Petani/Nelayan": -0.5, "Buruh Pabrik": -0.35, "Driver/Ojek Online": -0.2,
              "Profesional": 1.0}
OCC_USAGE = {"Driver/Ojek Online": 2.6, "Wiraswasta/Pedagang": 1.4, "Petani/Nelayan": 1.2}
EDUCATIONS = ["SD", "SLTP/SMP", "SLTA/SMU", "Diploma", "S1", "S2/S3"]

# Rentang pengeluaran (SES). Nilai = batas atas rentang (sesuai F3), rentang teratas = 12 jt.
EXPENSE = [("< Rp 900.000", 900_000), ("Rp 900.001 - Rp 1.250.000", 1_250_000),
           ("Rp 1.250.001 - Rp 1.750.000", 1_750_000), ("Rp 1.750.001 - Rp 2.500.000", 2_500_000),
           ("Rp 2.500.001 - Rp 4.000.000", 4_000_000), ("Rp 4.000.001 - Rp 6.000.000", 6_000_000),
           ("Rp 6.000.001 - Rp 9.000.000", 9_000_000), ("> Rp 9.000.000", 12_000_000)]
RELIGIONS = (["Islam", "Kristen", "Katolik", "Hindu", "Buddha", "Konghucu"],
             [0.86, 0.07, 0.04, 0.01, 0.015, 0.005])

SERVICE_JOBS = [("Servis Lengkap", 0.30, (85_000, 160_000)), ("Ganti Oli", 0.30, (50_000, 85_000)),
                ("Ganti Kampas Rem", 0.12, (90_000, 160_000)), ("Ganti Ban", 0.10, (250_000, 420_000)),
                ("Perbaikan CVT", 0.08, (300_000, 850_000)), ("Pekerjaan Luar", 0.10, (100_000, 600_000))]

DROP_REASONS = ["DP terlalu besar", "Angsuran tidak sesuai budget", "Pengajuan kredit ditolak leasing",
                "Memilih brand lain", "Menunda pembelian", "Unit/warna inden terlalu lama",
                "Harga OTR tidak cocok", "Tidak bisa dihubungi"]
REASON_STAGE = {"DP terlalu besar": "Simulasi Kredit", "Angsuran tidak sesuai budget": "Simulasi Kredit",
                "Pengajuan kredit ditolak leasing": "Pengajuan Leasing", "Memilih brand lain": "Test Ride",
                "Menunda pembelian": "Simulasi Kredit", "Unit/warna inden terlalu lama": "SPK (batal)",
                "Harga OTR tidak cocok": "Prospek", "Tidak bisa dihubungi": "Prospek"}
NOTE_TEMPLATES = {
    "DP terlalu besar": ["Customer cuma siap DP sekitar {dp} jt, minta DP lebih ringan.",
                         "Tertarik {model}, tapi DP standar kemahalan. Tunggu promo DP.",
                         "Budget DP belum cukup, minta dikabari kalau ada program DP murah."],
    "Angsuran tidak sesuai budget": ["Maksimal cicilan {cicilan} rb/bulan, simulasi kita masih di atas.",
                                     "Minta tenor lebih panjang biar angsuran turun.",
                                     "Angsuran {model} terasa berat, mau bandingkan dulu."],
    "Pengajuan kredit ditolak leasing": ["Pengajuan ditolak leasing, BI checking kurang bagus.",
                                         "Ditolak karena dokumen penghasilan kurang. Masih minat.",
                                         "Leasing tolak, customer tanya ada opsi leasing lain?"],
    "Memilih brand lain": ["Customer akhirnya ambil merek lain, katanya fiturnya lebih lengkap.",
                           "Bandingkan dengan kompetitor, kompetitor kasih bonus lebih besar.",
                           "Setelah test ride, lebih pilih motor merek lain."],
    "Menunda pembelian": ["Mau beli setelah THR/bonus akhir tahun.", "Nunggu motor lama laku dulu.",
                          "Belum urgent, mungkin {bulan} bulan lagi."],
    "Unit/warna inden terlalu lama": ["Warna yang diminta inden {minggu} minggu, customer batal SPK.",
                                      "Unit {model} kosong, customer tidak mau nunggu."],
    "Harga OTR tidak cocok": ["Harga OTR {model} dianggap kemahalan.", "Minta diskon lebih besar, belum deal."],
    "Tidak bisa dihubungi": ["Sudah ditelepon 3x tidak diangkat.", "WA tidak dibalas sejak minggu lalu."],
}
PROMOS = [
    ("PRM01", "DP Ringan mulai Rp 1 juta", "DP terlalu besar", "Program DP mulai Rp 1 juta untuk semua tipe AT.", 3),
    ("PRM02", "Tenor Panjang 47 Bulan", "Angsuran tidak sesuai budget", "Tenor hingga 47 bulan agar angsuran lebih ringan.", 3),
    ("PRM03", "Kredit Mudah Leasing Alternatif", "Pengajuan kredit ditolak leasing", "Pengajuan ulang lewat mitra leasing lain dengan syarat lebih fleksibel.", 2),
    ("PRM04", "Bonus Trade-in Rp 1,5 juta", "Memilih brand lain", "Tukar tambah motor merek apa pun, bonus Rp 1,5 juta.", 2),
    ("PRM05", "Cashback Akhir Tahun Rp 1 juta", "Menunda pembelian", "Cashback untuk SPK sebelum akhir periode.", 1),
    ("PRM06", "Unit Ready + Gratis Aksesoris", "Unit/warna inden terlalu lama", "Prioritas unit ready stock dan gratis aksesoris.", 2),
    ("PRM07", "Diskon OTR + Gratis Servis 1 Tahun", "Harga OTR tidak cocok", "Potongan harga dan gratis jasa servis 1 tahun.", 2),
    ("PRM08", "Voucher Rp 200 ribu via WhatsApp", "Tidak bisa dihubungi", "Voucher aksesoris untuk customer yang membalas WA.", 1),
]
LEAD_SOURCES = ["Walk-in", "Pameran/Event", "WhatsApp", "Iklan Digital", "Referral", "Telepon", "Repeat Order"]


def sigmoid(x):
    return 1 / (1 + np.exp(-x))


# ---------------------------------------------------------------------------
# Master data
# ---------------------------------------------------------------------------
def build_geo_table():
    rows = []
    for (pcode, prov), kotas in GEO.items():
        for (kcode, kota), kecs in kotas.items():
            for i, (kec, kels) in enumerate(kecs.items(), 1):
                kec_code = f"{kcode}{i:02d}"
                for j, kel in enumerate(kels, 1):
                    rows.append(dict(provinsi_code=pcode, provinsi=prov, kota_code=kcode, kota=kota,
                                     kecamatan_code=kec_code, kecamatan=kec,
                                     kelurahan_code=f"{kec_code}{j:04d}", kelurahan=kel))
    return pd.DataFrame(rows)


def dealer_map():
    m = {}
    for code, _, kotas, _ in DEALERS:
        for k in kotas:
            m.setdefault(k, []).append(code)
    return m


def build_dealers_and_sales(rng, fake):
    dealers = pd.DataFrame(DEALERS, columns=["dealer_code", "dealer_name", "wilayah_layanan", "region"])
    dealers["wilayah_layanan"] = dealers["wilayah_layanan"].str.join("; ")
    dealers["email_cabang"] = (dealers["dealer_code"].str.lower().str.replace("-", ".")
                               + "@nusantaramotor.example")
    sales = []
    for d in dealers.itertuples():
        for i in range(1, SALES_PER_DEALER + 1):
            sales.append(dict(sales_id=f"{d.dealer_code.replace('NM-', 'S')}{i:02d}",
                              sales_name=f"{fake.first_name()} {fake.last_name()}",
                              dealer_code=d.dealer_code,
                              is_active=bool(rng.random() > SALES_INACTIVE_RATE)))
    return dealers, pd.DataFrame(sales)


def sample_person(rng, fake, n, geo, with_religion):
    """Profil demografi dasar (dipakai untuk customer dan prospek baru)."""
    gender = rng.choice(["Laki Laki", "Perempuan"], n, p=[0.58, 0.42])
    age = np.clip(rng.gamma(4.5, 4.6, n) + 16, 17, 65).astype(int)
    kota_names = list(KOTA_WEIGHT)
    kw = np.array(list(KOTA_WEIGHT.values()))
    kota = rng.choice(kota_names, n, p=kw / kw.sum())
    occ = []
    for g, a, k in zip(gender, age, kota):
        w = np.array([0.24, 0.17, 0.05, 0.03, 0.04, 0.0, 0.0, 0.06, 0.12, 0.07, 0.03])
        w[8] *= INDUSTRIAL.get(k, 1.0)
        if k.startswith("Jakarta") or k.startswith("Kota"):
            w[7] *= 0.15  # petani/nelayan jarang di kota
        if a <= 23:
            w[5] = 0.55
        if g == "Perempuan":
            w[6] = 0.20
            w[3] *= 0.3
            w[9] *= 0.3
        occ.append(rng.choice(OCCUPATIONS, p=w / w.sum()))
    occ = np.array(occ)

    edu_base = np.array([OCC_WEALTH[o] for o in occ]) + rng.normal(0, 0.6, n)
    edu_idx = np.clip(np.digitize(edu_base, [-0.9, -0.4, 0.45, 0.8, 1.5]), 0, 5)
    wealth = (np.array([OCC_WEALTH[o] for o in occ]) + 0.25 * (edu_idx - 2)
              + 0.015 * (np.clip(age, 17, 50) - 30) + np.array([KOTA_WEALTH.get(k, 0) for k in kota])
              + rng.normal(0, 0.55, n))
    exp_idx = np.clip(np.digitize(wealth, [-0.8, -0.4, -0.05, 0.35, 0.75, 1.15, 1.55]), 0, 7)

    geo_rows = []
    for k in kota:
        sub = geo[geo["kota"] == k]
        geo_rows.append(sub.iloc[rng.integers(len(sub))])
    geo_df = pd.DataFrame(geo_rows).reset_index(drop=True)

    birth = [REF_DATE - pd.DateOffset(years=int(a)) - pd.Timedelta(days=int(rng.integers(0, 365)))
             for a in age]
    df = pd.DataFrame({
        "nama": [f"{fake.first_name_male() if g == 'Laki Laki' else fake.first_name_female()} {fake.last_name()}"
                 for g in gender],
        "gender": gender,
        "tanggal_lahir": pd.to_datetime(birth).date,
        "pekerjaan": occ,
        "pendidikan": [EDUCATIONS[i] for i in edu_idx],
        "pengeluaran_range": [EXPENSE[i][0] for i in exp_idx],
        "pengeluaran_value": [EXPENSE[i][1] for i in exp_idx],
        "ring_area": rng.choice(["Ring 1", "Ring 2", "Ring 3"], n, p=[0.45, 0.35, 0.20]),
        "no_hp": ["0800" + "".join(map(str, rng.integers(0, 10, int(rng.integers(7, 9))))) for _ in range(n)],
        "alamat": [fake.street_address() for _ in range(n)],
    })
    if with_religion:
        df["agama"] = rng.choice(RELIGIONS[0], n, p=RELIGIONS[1])
    df = pd.concat([df, geo_df], axis=1)
    df["_wealth"] = wealth
    df["_usage_km_month"] = (rng.lognormal(np.log(800), 0.35, n)
                             * np.array([OCC_USAGE.get(o, 1.0) for o in occ]))
    return df


def choose_series(rng, gender, age, wealth, prev_segment=None):
    w = {"Cub": 0.10, "AT Low": 0.35, "AT Mid": 0.28, "AT High": 0.15, "Sport": 0.12}
    if gender == "Perempuan":
        w["Sport"] *= 0.2
        w["AT Low"] *= 1.4
    if age < 25 and gender == "Laki Laki":
        w["Sport"] *= 2.0
    if age > 45:
        w["Cub"] *= 2.0
        w["Sport"] *= 0.4
    w["AT High"] *= np.exp(0.8 * wealth)
    w["Sport"] *= np.exp(0.4 * wealth)
    w["Cub"] *= np.exp(-0.6 * wealth)
    if prev_segment is not None and rng.random() < 0.6:  # kecenderungan upgrade / tetap
        for s in w:
            if SEG_RANK[s] < SEG_RANK[prev_segment]:
                w[s] *= 0.25
    segs = list(w)
    p = np.array([w[s] for s in segs])
    seg = rng.choice(segs, p=p / p.sum())
    options = [c for c in CATALOG if c[1] == seg]
    return options[rng.integers(len(options))]


# ---------------------------------------------------------------------------
# Simulasi transaksi pembelian (H1) dan servis (H2)
# ---------------------------------------------------------------------------
def simulate_history(rng, people, dealers_by_kota):
    trx, svc = [], []
    first_start = REF_DATE - pd.DateOffset(years=HISTORY_START_YEARS)
    span_days = (REF_DATE - first_start).days
    tid = sid = 0
    for p in people.itertuples():
        wealth, usage = people.at[p.Index, "_wealth"], people.at[p.Index, "_usage_km_month"]
        compliance = 0.0 if rng.random() < 0.10 else float(np.clip(rng.beta(4, 2.5), 0.05, 1))
        dealer = dealers_by_kota[p.kota][rng.integers(len(dealers_by_kota[p.kota]))]
        t = seasonal_shift(rng, first_start + pd.Timedelta(days=int(rng.integers(0, span_days))))
        prev_seg = None
        purchases = []
        age_now = (REF_DATE - pd.Timestamp(p.tanggal_lahir)).days / 365.25
        while t <= REF_DATE:
            age_at = age_now - (REF_DATE - t).days / 365.25
            if age_at < 17:
                t += pd.DateOffset(years=int(np.ceil(17 - age_at)))
                continue
            series, seg, unit, code, otr = choose_series(rng, p.gender, age_at, wealth, prev_seg)
            otr = int(round(otr * (1 + rng.normal(0, 0.02)) * (1 - 0.025 * (REF_DATE - t).days / 365.25), -3))
            credit = rng.random() < sigmoid(1.3 - 0.7 * wealth)
            if credit:
                tenor = int(rng.choice([11, 17, 23, 29, 35], p=[0.07, 0.13, 0.25, 0.20, 0.35]))
                dp = int(round(otr * rng.uniform(0.08, 0.25), -5))
                rate = rng.uniform(0.016, 0.021)
                inst = int(round((otr - dp) * (1 + rate * tenor) / tenor, -3))
                leasing = LEASINGS[rng.integers(len(LEASINGS))]
            else:
                tenor, dp, inst, leasing = 0, otr, 0, (None, None)
            tid += 1
            purchases.append(t)
            trx.append(dict(trx_id=f"TRX{tid:07d}", customer_id=p.customer_id, purchase_date=t.date(),
                            series=series, segment=seg, unit_type=unit, unit_code=code, otr=otr,
                            qty_unit=2 if rng.random() < 0.03 else 1,
                            payment_method="Kredit" if credit else "Tunai",
                            leasing_code=leasing[0], leasing_name=leasing[1], dp=dp,
                            installment=inst, tenor_bulan=tenor, dealer_code=dealer))
            # Kapan beli lagi: setelah cicilan lunas + jeda; orang mampu & pemakai berat lebih cepat.
            p_continue = sigmoid(0.2 + 0.5 * wealth + 1.2 * (compliance - 0.5) - 0.03 * max(age_at - 40, 0))
            extra_mean = 20 * np.exp(-0.3 * wealth) * (800 / usage) ** 0.35
            gap_months = (tenor * rng.uniform(0.8, 1.1) if credit else 0) + rng.gamma(2.0, extra_mean / 2)
            gap_months = max(gap_months, 8)
            next_t = seasonal_shift(rng, t + pd.Timedelta(days=int(gap_months * 30.4)))
            # servis selama unit ini dipakai
            end = min(next_t + pd.Timedelta(days=180), REF_DATE)
            if compliance > 0:
                s_t, k = t + pd.Timedelta(days=int(rng.integers(25, 60))), 0
                while s_t <= end:
                    k += 1
                    if k <= 4 or rng.random() < compliance:
                        months_used = (s_t - t).days / 30.4
                        if k <= 4:
                            job, amount = f"Servis Berkala Gratis (KPB {k})", int(rng.integers(0, 4)) * 25_000
                        else:
                            j = rng.choice(len(SERVICE_JOBS), p=[x[1] for x in SERVICE_JOBS])
                            job, amount = SERVICE_JOBS[j][0], int(round(rng.uniform(*SERVICE_JOBS[j][2]), -3))
                        sid += 1
                        svc.append(dict(service_id=f"SVC{sid:08d}", customer_id=p.customer_id,
                                        trx_id=f"TRX{tid:07d}", service_date=s_t.date(), dealer_code=dealer,
                                        km=int(months_used * usage * rng.uniform(0.9, 1.1)),
                                        job_service=job, amount=amount))
                    s_t += pd.Timedelta(days=int(rng.integers(60, 75) if k < 4 else rng.integers(75, 200)))
            prev_seg = seg
            if rng.random() > p_continue:
                break
            t = next_t
    return pd.DataFrame(trx), pd.DataFrame(svc)


# ---------------------------------------------------------------------------
# Customer view per tanggal potong (dipakai untuk "hari ini" dan snapshot latih)
# ---------------------------------------------------------------------------
AGE_BINS = [16, 20, 25, 30, 35, 40, 45, 50, 120]
AGE_LABELS = ["17-20 Tahun", "21-25 Tahun", "26-30 Tahun", "31-35 Tahun", "36-40 Tahun",
              "41-45 Tahun", "46-50 Tahun", "> 50 Tahun"]
MACRO_LEVEL = {"High Spender - Loyal": 1, "High Spender - New joiners": 2, "High Spender - Need Attention": 3,
               "High Spender - Dormant": 4, "Med Spender - New joiners": 5, "Med Spender - Loyal": 6,
               "Med Spender - Need Attention": 7, "Med Spender - Dormant": 8, "Low Spender - New joiners": 9,
               "Low Spender - Loyal": 10, "Low Spender - Need Attention": 11, "Low Spender - Dormant": 12}
MICRO_ORDER = ["Rhigh_Fhigh", "Rhigh_Fmed", "Rhigh_Flow", "Rmed_Fhigh", "Rmed_Fmed", "Rmed_Flow",
               "Rlow_Fhigh", "Rlow_Fmed", "Rlow_Flow", "No Service Record"]


def tier(values, high_is_low_value):
    """Persentil 33/66 -> high/med/low."""
    q33, q66 = np.nanpercentile(values, [33, 66])
    if high_is_low_value:
        return np.where(values <= q33, "high", np.where(values <= q66, "med", "low"))
    return np.where(values >= q66, "high", np.where(values >= q33, "med", "low"))


def customer_view(people, trx, svc, cutoff):
    t = trx[pd.to_datetime(trx["purchase_date"]) <= cutoff].copy()
    t["purchase_date"] = pd.to_datetime(t["purchase_date"])
    t = t.sort_values(["customer_id", "purchase_date", "otr"])
    if t.empty:
        return pd.DataFrame()

    g = t.groupby("customer_id")
    last = g.tail(1).set_index("customer_id")
    first = g["purchase_date"].min()
    count = g.size()
    gaps = t.groupby("customer_id")["purchase_date"].apply(
        lambda s: s.diff().dt.days.dropna().mean() / 365.25 if len(s) > 1 else np.nan)

    v = pd.DataFrame(index=last.index)
    v["jumlah_pembelian"] = count
    v["first_purchase_date"] = first
    v["last_purchase_date"] = last["purchase_date"]
    for c_src, c_dst in [("segment", "last_segment"), ("series", "last_series"), ("unit_type", "last_unit_type"),
                         ("unit_code", "last_unit_code"), ("otr", "last_otr"), ("qty_unit", "last_qty_unit"),
                         ("payment_method", "last_payment_method"), ("leasing_code", "last_leasing_code"),
                         ("leasing_name", "last_leasing_name"), ("dp", "last_dp"),
                         ("installment", "last_installment"), ("tenor_bulan", "last_tenor_bulan"),
                         ("dealer_code", "dealer_code")]:
        v[c_dst] = last[c_src]
    v["last_tenor_range"] = pd.cut(v["last_tenor_bulan"], [-1, 0, 12, 24, 36, 60],
                                   labels=["Tunai", "1-12 bulan", "13-24 bulan", "25-36 bulan", "> 36 bulan"])
    months_since = (cutoff - v["last_purchase_date"]).dt.days / 30.4
    v["sisa_tenor_bulan"] = np.clip(v["last_tenor_bulan"] - months_since, 0, None).round().astype(int)

    # buying cycle: rata-rata jarak beli per KTP; jika baru 1x beli pakai rata-rata segmen
    v["avg_buying_cycle_years"] = gaps
    seg_avg = v.groupby("last_segment")["avg_buying_cycle_years"].mean()
    overall = v["avg_buying_cycle_years"].mean()
    v["buying_cycle_basis"] = np.where(v["avg_buying_cycle_years"].notna(), "personal", "rata-rata segmen")
    v["avg_buying_cycle_years"] = v["avg_buying_cycle_years"].fillna(
        v["last_segment"].map(seg_avg)).fillna(overall).round(2)
    v["next_purchase_date"] = v["last_purchase_date"] + pd.to_timedelta(v["avg_buying_cycle_years"] * 365.25, unit="D")
    v["next_purchase_date"] = v["next_purchase_date"].dt.normalize()

    # segment macro (frekuensi beli x recency)
    freq_tier = np.where(count.loc[v.index] > 2, "High", np.where(count.loc[v.index] == 2, "Med", "Low"))
    rec_days = (cutoff - v["last_purchase_date"]).dt.days.values
    q33, q66 = np.percentile(rec_days, [33, 66])
    rec = np.where(rec_days <= q33, np.where(v["jumlah_pembelian"] > 1, "Loyal", "New joiners"),
                   np.where(rec_days <= q66, "Need Attention", "Dormant"))
    v["segment_macro"] = [f"{f} Spender - {r}" for f, r in zip(freq_tier, rec)]
    v["segment_macro_level"] = v["segment_macro"].map(MACRO_LEVEL)

    # servis (H2) sampai cutoff
    s = svc[pd.to_datetime(svc["service_date"]) <= cutoff].copy()
    s["service_date"] = pd.to_datetime(s["service_date"])
    s = s.sort_values(["customer_id", "service_date"])
    sl = s.groupby("customer_id").tail(1).set_index("customer_id")
    v["last_service_date"] = sl["service_date"]
    v["last_service_km"] = sl["km"]
    v["last_service_job"] = sl["job_service"]
    v["last_service_amount"] = sl["amount"]
    win24 = s[s["service_date"] > cutoff - pd.DateOffset(months=36)].groupby("customer_id").size()
    win12 = s[s["service_date"] > cutoff - pd.DateOffset(months=12)].groupby("customer_id").size()
    v["service_count_12m"] = win12.reindex(v.index).fillna(0).astype(int)
    has = v["last_service_date"].notna()
    srec = (cutoff - v.loc[has, "last_service_date"]).dt.days.values.astype(float)
    sfreq = win24.reindex(v.index[has]).fillna(0).values.astype(float)
    r_t, f_t = tier(srec, True), tier(sfreq, False)
    v["segment_micro"] = "No Service Record"
    v.loc[has, "segment_micro"] = [f"R{r}_F{f}" for r, f in zip(r_t, f_t)]
    v["segment_micro_level"] = v["segment_micro"].map({m: i + 1 for i, m in enumerate(MICRO_ORDER)})

    v = v.join(people.set_index("customer_id"), how="left")
    v["umur"] = ((cutoff - pd.to_datetime(v["tanggal_lahir"])).dt.days / 365.25).astype(int)
    v["rentang_umur"] = pd.cut(v["umur"], AGE_BINS, labels=AGE_LABELS)
    v["sales_type"] = np.where(v["last_qty_unit"] > 1, "Individual Customer (Fleet)", "Individual Customer (Regular)")
    return v.reset_index()


def features(v, cutoff):
    X = pd.DataFrame(index=v.index)
    X["umur"] = v["umur"]
    X["pengeluaran_value"] = v["pengeluaran_value"]
    X["jumlah_pembelian"] = v["jumlah_pembelian"]
    X["bulan_sejak_beli_terakhir"] = (cutoff - v["last_purchase_date"]).dt.days / 30.4
    X["avg_buying_cycle_years"] = v["avg_buying_cycle_years"]
    X["hari_menuju_next_purchase"] = (v["next_purchase_date"] - cutoff).dt.days
    X["sisa_tenor_bulan"] = v["sisa_tenor_bulan"]
    X["kredit"] = (v["last_payment_method"] == "Kredit").astype(int)
    X["last_otr"] = v["last_otr"]
    X["bulan_sejak_servis"] = ((cutoff - v["last_service_date"]).dt.days / 30.4).fillna(999)
    X["service_count_12m"] = v["service_count_12m"]
    X["km_per_bulan"] = (v["last_service_km"] / ((v["last_service_date"] - v["last_purchase_date"]).dt.days / 30.4)
                         ).replace([np.inf, -np.inf], np.nan).fillna(0).clip(0, 6000)
    for col in ["gender", "pekerjaan", "pendidikan", "ring_area", "last_segment"]:
        X = X.join(pd.get_dummies(v[col], prefix=col, dtype=int))
    return X


# ---------------------------------------------------------------------------
# Leads (funnel prospek) untuk fitur "approach yang drop"
# ---------------------------------------------------------------------------
def build_leads(rng, fake, cust_now, geo, dealers, sales, n_leads, with_religion):
    start = REF_DATE - pd.DateOffset(months=18)
    n_exist = int(n_leads * 0.55)
    w = cust_now["propensity"].values + 0.05
    idx = rng.choice(len(cust_now), n_exist, replace=False, p=w / w.sum())
    exist = cust_now.iloc[idx].copy()
    exist["lead_type"] = "Customer existing (repeat order)"
    new = sample_person(rng, fake, n_leads - n_exist, geo, with_religion)
    new["customer_id"] = None
    new["lead_type"] = "Prospek baru"
    new["umur"] = ((REF_DATE - pd.to_datetime(new["tanggal_lahir"])).dt.days / 365.25).astype(int)
    new["last_series"] = None
    new["last_segment"] = None

    demo_cols = ["customer_id", "lead_type", "nama", "gender", "tanggal_lahir", "umur", "pekerjaan",
                 "pendidikan", "pengeluaran_range", "pengeluaran_value", "ring_area", "no_hp", "kota",
                 "kecamatan", "last_series", "last_segment", "_wealth"] + (["agama"] if with_religion else [])
    leads = pd.concat([exist[demo_cols], new[demo_cols]], ignore_index=True)
    leads = leads.sample(frac=1, random_state=int(rng.integers(1e9))).reset_index(drop=True)
    n = len(leads)

    leads.insert(0, "lead_id", [f"LD{i:06d}" for i in range(1, n + 1)])
    leads["tanggal_lead"] = [min(seasonal_shift(rng, start + pd.Timedelta(days=int(d)), 30), REF_DATE)
                             for d in rng.integers(0, (REF_DATE - start).days, n)]
    leads["sumber_lead"] = [("Repeat Order" if (t.startswith("Customer") and rng.random() < 0.5)
                             else rng.choice(LEAD_SOURCES[:-1])) for t in leads["lead_type"]]
    models, plans = [], []
    for _, r in leads.iterrows():
        prev = r["last_segment"] if isinstance(r["last_segment"], str) else None
        models.append(choose_series(rng, r["gender"], r["umur"], r["_wealth"], prev)[0])
        plans.append("Kredit" if rng.random() < sigmoid(1.3 - 0.7 * r["_wealth"]) else "Tunai")
    leads["model_diminati"] = models
    leads["rencana_bayar"] = plans
    leads["rentang_umur"] = pd.cut(leads["umur"], AGE_BINS, labels=AGE_LABELS)

    # hasil funnel
    age_days = (REF_DATE - leads["tanggal_lead"]).dt.days
    p_deal = sigmoid(-0.9 + 0.7 * leads["_wealth"] + 0.6 * leads["lead_type"].str.startswith("Customer")
                     - 0.5 * (leads["pekerjaan"] == "Pelajar/Mahasiswa") + 0.3 * (leads["rencana_bayar"] == "Tunai"))
    status, reasons, stages, notes, upd = [], [], [], [], []
    for i, r in leads.iterrows():
        if age_days[i] < 21 and rng.random() < 0.7:
            st, rs, sg = "Follow Up", None, rng.choice(["Prospek", "Test Ride", "Simulasi Kredit"])
        elif rng.random() < p_deal[i]:
            st, rs, sg = "Deal", None, "SPK/Deal"
        else:
            st = "Drop"
            wr = np.array([1.0, 1.0, 0.6, 0.8, 1.0, 0.4, 0.6, 0.8])
            low = r["_wealth"] < 0
            if r["rencana_bayar"] == "Kredit":
                wr[[0, 1, 2]] *= 2.2 if low else 0.8
            else:
                wr[[0, 1, 2]] *= 0.05
            if r["pekerjaan"] in ("Pelajar/Mahasiswa", "Driver/Ojek Online", "Buruh Pabrik"):
                wr[2] *= 2.5
            if not low:
                wr[[3, 5]] *= 2.0
            rs = DROP_REASONS[rng.choice(len(DROP_REASONS), p=wr / wr.sum())]
            sg = REASON_STAGE[rs]
        note = ""
        if rs:
            note = rng.choice(NOTE_TEMPLATES[rs]).format(
                dp=round(rng.uniform(0.5, 2.0), 1), cicilan=int(rng.integers(5, 10)) * 100,
                model=r["model_diminati"].title(), bulan=int(rng.integers(2, 7)), minggu=int(rng.integers(3, 9)))
        elif st == "Deal":
            note = "Customer SPK, unit diambil " + rng.choice(["minggu ini.", "setelah DP lunas.", "akhir bulan."])
        else:
            note = rng.choice(["Masih pertimbangan, follow up lagi minggu depan.", "Minta brosur & simulasi via WA.",
                               "Jadwalkan test ride hari Sabtu."])
        status.append(st)
        reasons.append(rs)
        stages.append(sg)
        notes.append(note)
        upd.append(min(r["tanggal_lead"] + pd.Timedelta(days=int(rng.integers(1, 30))), REF_DATE))
    leads["status"] = status
    leads["tahap_terakhir"] = stages
    leads["alasan_drop"] = reasons
    leads["catatan_sales"] = notes
    leads["tanggal_update"] = pd.to_datetime(upd)

    # dealer & sales
    d_by_kota = dealer_map()
    leads["dealer_code"] = [d_by_kota[k][rng.integers(len(d_by_kota[k]))] for k in leads["kota"]]
    act = sales[sales["is_active"]].groupby("dealer_code")["sales_id"].apply(list).to_dict()
    leads["sales_id"] = [act[d][rng.integers(len(act[d]))] for d in leads["dealer_code"]]
    leads = leads.drop(columns=["_wealth", "last_segment"]).rename(columns={"last_series": "series_dimiliki"})
    leads["tanggal_lead"] = leads["tanggal_lead"].dt.date
    leads["tanggal_update"] = leads["tanggal_update"].dt.date
    return leads


# ---------------------------------------------------------------------------
# Penjualan bulanan & faktor eksternal (format mirip F1 MIG)
# ---------------------------------------------------------------------------
def month_factor(year, month):
    days = pd.date_range(pd.Timestamp(year=year, month=month, day=1), periods=1, freq="MS")[0]
    days = pd.date_range(days, days + pd.offsets.MonthEnd(0), freq="D")
    if ((days >= "2020-04-01") & (days <= "2020-08-31")).sum() >= 15:
        return "Pandemi (PSBB)"
    for d in pd.to_datetime(IDUL_FITRI):
        if ((days >= d - pd.Timedelta(days=42)) & (days < d - pd.Timedelta(days=3))).sum() >= 14:
            return "Menjelang Lebaran (THR)"
        if ((days >= d) & (days < d + pd.Timedelta(days=28))).sum() >= 14:
            return "Pasca Lebaran"
    if month == 12:
        return "Bonus & promo akhir tahun"
    if month in (1, 2):
        return "Awal tahun (permintaan rendah)"
    if month in (6, 7):
        return "Tahun ajaran baru"
    return "Normal"


def build_market_tables(trx, people):
    t = trx.merge(people[["customer_id", "provinsi", "kota", "pekerjaan"]], on="customer_id")
    t["purchase_date"] = pd.to_datetime(t["purchase_date"])
    t["tahun"], t["bulan"] = t["purchase_date"].dt.year, t["purchase_date"].dt.month
    t = t[t["purchase_date"] >= "2016-01-01"]

    mm = (t.groupby(["tahun", "bulan", "provinsi", "kota", "segment"])
          .agg(unit_terjual=("qty_unit", "sum"), nilai_otr=("otr", "sum")).reset_index())
    full = pd.MultiIndex.from_product(
        [sorted(t["tahun"].unique()), range(1, 13), sorted(t["kota"].unique()), SEGMENTS],
        names=["tahun", "bulan", "kota", "segment"]).to_frame(index=False)
    full = full[pd.to_datetime(dict(year=full.tahun, month=full.bulan, day=1)) <= REF_DATE]
    prov = people.drop_duplicates("kota").set_index("kota")["provinsi"]
    full["provinsi"] = full["kota"].map(prov)
    mm = full.merge(mm, on=["tahun", "bulan", "provinsi", "kota", "segment"], how="left").fillna(
        {"unit_terjual": 0, "nilai_otr": 0})
    prev = mm[["tahun", "bulan", "kota", "segment", "unit_terjual"]].copy()
    prev["tahun"] += 1
    mm = mm.merge(prev.rename(columns={"unit_terjual": "unit_tahun_lalu"}),
                  on=["tahun", "bulan", "kota", "segment"], how="left")
    mm["periode"] = mm["tahun"].astype(str) + "-" + mm["bulan"].astype(str).str.zfill(2)
    mm["faktor_musim"] = [month_factor(y, m) for y, m in zip(mm["tahun"], mm["bulan"])]
    mm = mm[["periode", "tahun", "bulan", "provinsi", "kota", "segment", "unit_terjual", "unit_tahun_lalu",
             "nilai_otr", "faktor_musim"]].astype({"unit_terjual": int, "nilai_otr": "int64"})

    # faktor eksternal per kota per bulan (2023 ke atas)
    tot = mm.groupby(["periode", "tahun", "bulan", "provinsi", "kota"])[["unit_terjual", "unit_tahun_lalu"]].sum(
        min_count=1).reset_index()
    tot = tot[tot["tahun"] >= 2023]
    tot["growth_yoy_pct"] = ((tot["unit_terjual"] / tot["unit_tahun_lalu"] - 1) * 100).round(1)
    tot["faktor_eksternal"] = [month_factor(y, m) for y, m in zip(tot["tahun"], tot["bulan"])]
    tot["pengaruh_musim_pct"] = [
        round((SEASON_W[(SEASON_DAYS.year == y) & (SEASON_DAYS.month == m)].mean() - 1) * 100, 1)
        for y, m in zip(tot["tahun"], tot["bulan"])]
    top_occ = (t.groupby(["tahun", "bulan", "kota"])["pekerjaan"]
               .agg(lambda s: ";".join(s.value_counts().head(3).index)).rename("pekerjaan_dominan").reset_index())
    ext = tot.merge(top_occ, on=["tahun", "bulan", "kota"], how="left")
    ext["sumber"] = "simulasi"
    ext = ext[["periode", "tahun", "bulan", "provinsi", "kota", "unit_terjual", "growth_yoy_pct",
               "faktor_eksternal", "pengaruh_musim_pct", "pekerjaan_dominan", "sumber"]]
    return mm, ext


# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--customers", type=int, default=30000)
    ap.add_argument("--leads", type=int, default=8000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--with-religion", action="store_true")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "output"))
    a = ap.parse_args()

    rng = np.random.default_rng(a.seed)
    fake = Faker("id_ID")
    Faker.seed(a.seed)
    os.makedirs(a.out, exist_ok=True)

    geo = build_geo_table()
    dealers, sales = build_dealers_and_sales(rng, fake)
    people = sample_person(rng, fake, a.customers, geo, a.with_religion)
    people.insert(0, "customer_id", [f"C{i:06d}" for i in range(1, a.customers + 1)])
    people.insert(1, "nik", ["99" + "".join(map(str, rng.integers(0, 10, 14))) for _ in range(a.customers)])
    d_by_kota = dealer_map()

    print("Simulasi riwayat pembelian & servis ...")
    trx, svc = simulate_history(rng, people, d_by_kota)

    print("Membangun snapshot latih & model propensity ...")
    snap = customer_view(people, trx, svc, SNAPSHOT_DATE)
    tdates = pd.to_datetime(trx["purchase_date"])
    bought = set(trx.loc[(tdates > SNAPSHOT_DATE) & (tdates <= SNAPSHOT_DATE + pd.DateOffset(years=1)), "customer_id"])
    snap["label_beli_12_bulan"] = snap["customer_id"].isin(bought).astype(int)
    Xs = features(snap, SNAPSHOT_DATE)
    ys = snap["label_beli_12_bulan"]
    Xtr, Xte, ytr, yte = train_test_split(Xs, ys, test_size=0.25, random_state=a.seed, stratify=ys)
    model = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, random_state=a.seed)
    model.fit(Xtr, ytr)
    auc = roc_auc_score(yte, model.predict_proba(Xte)[:, 1])
    print(f"  label rate={ys.mean():.1%}  AUC holdout={auc:.3f}")

    now = customer_view(people, trx, svc, REF_DATE)
    Xn = features(now, REF_DATE).reindex(columns=Xs.columns, fill_value=0)
    now["propensity"] = model.predict_proba(Xn)[:, 1].round(3)

    # assignment dealer & sales (rules: sales tidak aktif -> NULL)
    sales_pick = sales.groupby("dealer_code")["sales_id"].apply(list).to_dict()
    now["sales_id"] = [sales_pick[d][rng.integers(len(sales_pick[d]))] for d in now["dealer_code"]]
    active = sales.set_index("sales_id")["is_active"]
    now.loc[~now["sales_id"].map(active), "sales_id"] = None
    now = now.merge(sales[["sales_id", "sales_name"]], on="sales_id", how="left")
    now = now.merge(dealers[["dealer_code", "dealer_name", "region", "email_cabang"]], on="dealer_code", how="left")

    cols = (["customer_id", "nik", "nama", "gender", "tanggal_lahir", "umur", "rentang_umur", "pekerjaan",
             "pendidikan", "pengeluaran_range", "pengeluaran_value"]
            + (["agama"] if a.with_religion else [])
            + ["ring_area", "sales_type", "no_hp", "alamat", "kelurahan_code", "kelurahan", "kecamatan_code",
               "kecamatan", "kota_code", "kota", "provinsi_code", "provinsi", "jumlah_pembelian",
               "first_purchase_date", "last_purchase_date", "last_segment", "last_series", "last_unit_type",
               "last_unit_code", "last_otr", "last_qty_unit", "last_payment_method", "last_leasing_code",
               "last_leasing_name", "last_dp", "last_installment", "last_tenor_bulan", "last_tenor_range",
               "sisa_tenor_bulan", "avg_buying_cycle_years", "buying_cycle_basis", "next_purchase_date",
               "segment_macro", "segment_macro_level", "segment_micro", "segment_micro_level",
               "last_service_date", "last_service_km", "last_service_job", "last_service_amount",
               "service_count_12m", "dealer_code", "dealer_name", "region", "email_cabang", "sales_id",
               "sales_name", "propensity"])
    out = now[cols].copy()
    for c in ["first_purchase_date", "last_purchase_date", "next_purchase_date", "last_service_date"]:
        out[c] = pd.to_datetime(out[c]).dt.date

    snap_out = pd.concat([snap[["customer_id"]], Xs, ys], axis=1)

    print("Membangun leads ...")
    leads = build_leads(rng, fake, now.assign(_wealth=now["customer_id"].map(people.set_index("customer_id")["_wealth"])),
                        geo, dealers, sales, a.leads, a.with_religion)
    promos = pd.DataFrame(PROMOS, columns=["promo_id", "nama_promo", "alasan_drop_sasaran", "deskripsi", "durasi_bulan"])
    promos["berlaku_sampai"] = [(REF_DATE + pd.DateOffset(months=m)).date() for m in promos["durasi_bulan"]]
    promos = promos.drop(columns="durasi_bulan")

    market_monthly, external_factors = build_market_tables(trx, people)

    files = {"dealers.csv": dealers, "salespeople.csv": sales, "transactions.csv": trx, "services.csv": svc,
             "customers.csv": out, "leads.csv": leads, "promos.csv": promos,
             "market_monthly.csv": market_monthly, "external_factors.csv": external_factors}
    for name, df in files.items():
        df.to_csv(os.path.join(a.out, name), index=False)
        print(f"  {name:<22} {len(df):>8,} baris")


if __name__ == "__main__":
    main()
