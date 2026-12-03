"""Prioritas retargeting + offering berdasarkan tenor, umur motor, promo, dan estimasi gaji.

Baseline (permintaan tim sales):
1. Kredit: diutamakan yang sisa tenornya hampir habis (<= TENOR_HAMPIR_LUNAS bulan) atau sudah lunas.
2. Tunai: umur motor minimal 4 tahun, paling diutamakan yang mendekati / lewat 5 tahun.
3. Tampilkan promo yang dipakai di pembelian sebelumnya + promo yang masih berlaku untuk ditawarkan.
4. Offering disesuaikan dengan estimasi gaji sekarang (gaji saat beli dinaikkan sesuai kenaikan gaji tahunan).

Rumus estimasi gaji (dataset tidak punya kolom gaji, dipakai pengeluaran_value sebagai proxy pendapatan bulanan):
    kenaikan_gaji_per_tahun = INFLASI + KENAIKAN_RIIL           (default 3% + 2% = 5%/tahun)
    gaji_sekarang          = pengeluaran_value x (1 + kenaikan_gaji_per_tahun) ^ tahun_sejak_beli
    cicilan_maks           = RASIO_CICILAN x gaji_sekarang      (default 30%, batas aman cicilan)
Semua konstanta bisa diatur lewat .env.
"""
import os
import time
from datetime import date

import pandas as pd
from sqlalchemy import bindparam, text

from ai.db import SCHEMA, get_engine

INFLASI = float(os.getenv("ASUMSI_INFLASI", "0.03"))
KENAIKAN_RIIL = float(os.getenv("ASUMSI_KENAIKAN_GAJI_RIIL", "0.02"))
RASIO_CICILAN = float(os.getenv("RASIO_CICILAN_MAKS", "0.30"))
TENOR_HAMPIR_LUNAS = 6     # bulan
CASH_MIN_TAHUN = 4         # umur motor minimal untuk customer tunai
CASH_TARGET_TAHUN = 5

SEGMENT_NAIK = {"Cub": "AT Low", "AT Low": "AT Mid", "AT Mid": "AT High", "AT High": "Sport", "Sport": "Sport"}


_PROMO_CACHE = {"at": 0.0, "rows": None}
_PROMO_TTL = 600  # detik; tabel promos kecil & jarang berubah


def _active_promos(ref: date) -> dict:
    if _PROMO_CACHE["rows"] is None or time.time() - _PROMO_CACHE["at"] > _PROMO_TTL:
        with get_engine().connect() as c:
            _PROMO_CACHE["rows"] = c.execute(text(
                f"SELECT promo_id, nama_promo, berlaku_sampai FROM {SCHEMA}.promos")).mappings().all()
        _PROMO_CACHE["at"] = time.time()
    return {r["promo_id"]: r["nama_promo"] for r in _PROMO_CACHE["rows"]
            if not r["berlaku_sampai"] or pd.to_datetime(r["berlaku_sampai"]).date() >= ref}


def _last_promo(customer_ids: list) -> dict:
    """Promo yang dipakai di transaksi terakhir tiap customer (transactions.promo_id)."""
    if not customer_ids:
        return {}
    sql = text(f"""SELECT DISTINCT ON (t.customer_id) t.customer_id, t.promo_id, p.nama_promo
                   FROM {SCHEMA}.transactions t LEFT JOIN {SCHEMA}.promos p ON p.promo_id = t.promo_id
                   WHERE t.customer_id IN :ids
                   ORDER BY t.customer_id, t.purchase_date DESC""").bindparams(bindparam("ids", expanding=True))
    with get_engine().connect() as c:
        rows = c.execute(sql, {"ids": list(customer_ids)}).mappings().all()
    return {r["customer_id"]: (r["nama_promo"] or r["promo_id"]) for r in rows if r["promo_id"]}


def add_priority(df: pd.DataFrame, ref: date) -> pd.DataFrame:
    """Tambah umur_motor_tahun, kategori_prioritas, dan prioritas_rank (kecil = didahulukan)."""
    df = df.copy()
    beli = pd.to_datetime(df["last_purchase_date"])
    df["umur_motor_tahun"] = ((pd.Timestamp(ref) - beli).dt.days / 365.25).round(1)
    tunai = df["last_payment_method"].eq("Tunai")
    sisa = df["sisa_tenor_bulan"].fillna(0)

    kat = pd.Series("Lainnya", index=df.index)
    kat[~tunai & sisa.between(1, TENOR_HAMPIR_LUNAS)] = "Tenor hampir lunas"
    kat[~tunai & sisa.eq(0)] = "Kredit sudah lunas"
    kat[tunai & df["umur_motor_tahun"].ge(CASH_MIN_TAHUN)] = "Tunai >= 4 tahun"
    df["kategori_prioritas"] = kat

    rank = kat.map({"Tenor hampir lunas": 0, "Tunai >= 4 tahun": 0, "Kredit sudah lunas": 1, "Lainnya": 2})
    # di dalam kelompok, satuan sama ("bulan lagi menuju waktu ideal ganti motor"):
    # kredit -> sisa tenor (bulan); tunai -> jarak umur motor ke 5 tahun (bulan)
    jarak = pd.Series(999.0, index=df.index)
    jarak[~tunai] = sisa[~tunai]
    jarak[tunai] = (CASH_TARGET_TAHUN - df["umur_motor_tahun"][tunai]).abs() * 12
    df["_rank"], df["_jarak"] = rank, jarak
    return df


def add_offering(df: pd.DataFrame, ref: date, promos: dict | None = None) -> pd.DataFrame:
    """Tambah promo_sebelumnya, estimasi gaji, cicilan_maks, offering, promo_disarankan, tujuan_approach."""
    df = df.copy()
    if promos is None:
        promos = _active_promos(ref)
    if "promo_sebelumnya" not in df:
        df["promo_sebelumnya"] = df["customer_id"].map(_last_promo(df["customer_id"].tolist()))
    df["promo_sebelumnya"] = df["promo_sebelumnya"].fillna("-")

    naik = (1 + INFLASI + KENAIKAN_RIIL) ** df["umur_motor_tahun"].clip(lower=0)
    df["estimasi_gaji"] = (df["pengeluaran_value"] * naik).round(-3)
    df["cicilan_maks"] = (df["estimasi_gaji"] * RASIO_CICILAN).round(-3)

    def rp(x):
        return "Rp" + f"{int(x):,}".replace(",", ".")

    def pick(r):
        cicilan_lama = r["last_installment"] or 0
        kat, seg = r["kategori_prioritas"], r["last_segment"]
        if kat == "Tunai >= 4 tahun":
            tujuan = f"Motor tunai sudah {r['umur_motor_tahun']} th, saatnya ganti unit"
            if r["cicilan_maks"] >= 1_000_000:
                offer = f"Upgrade ke {SEGMENT_NAIK.get(seg, seg)}: tunai atau kredit ringan (cicilan s/d {rp(r['cicilan_maks'])}/bln)"
            else:
                offer = f"Ganti unit {seg} tunai dengan potongan harga"
            promo = "PRM07" if "PRM07" in promos else "PRM04"
        elif kat in ("Tenor hampir lunas", "Kredit sudah lunas"):
            tujuan = ("Cicilan tinggal " + str(int(r["sisa_tenor_bulan"])) + " bln, tawarkan unit baru setelah lunas"
                      if kat == "Tenor hampir lunas" else "Cicilan sudah lunas, siap kredit baru")
            if cicilan_lama and r["cicilan_maks"] >= cicilan_lama * 1.2:
                offer = (f"Upgrade ke {SEGMENT_NAIK.get(seg, seg)}, cicilan s/d {rp(r['cicilan_maks'])}/bln "
                         f"(sebelumnya {rp(cicilan_lama)})")
                promo = "PRM04"
            elif cicilan_lama and r["cicilan_maks"] < cicilan_lama:
                offer = f"Tetap di {seg}, tenor panjang agar cicilan <= {rp(r['cicilan_maks'])}/bln"
                promo = "PRM02"
            else:
                offer = f"Unit {seg} terbaru dengan cicilan setara sebelumnya (~{rp(cicilan_lama)}/bln)"
                promo = "PRM01"
        else:
            tujuan = "Belum masuk prioritas utama, jaga hubungan"
            offer = "Info produk & promo terbaru"
            promo = "PRM05"
        if promo not in promos:
            promo = next(iter(promos), None)
        return pd.Series({"tujuan_approach": tujuan, "offering": offer,
                          "promo_disarankan": promos.get(promo, "-")})

    if df.empty:
        for c in ("tujuan_approach", "offering", "promo_disarankan"):
            df[c] = pd.Series(dtype=str)
        return df
    return pd.concat([df, df.apply(pick, axis=1)], axis=1)
