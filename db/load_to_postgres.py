#!/usr/bin/env python3
"""
Load semua CSV dataset Nusantara Motor ke PostgreSQL (Supabase / Neon / lokal).

Pemakaian:
  1. pip install sqlalchemy psycopg2-binary pandas python-dotenv
  2. Buat file .env di folder yang sama, isi 1 baris:
       DATABASE_URL=postgresql://postgres.xxxx:PASSWORD@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres
     (ambil dari tombol Connect -> Session pooler di dashboard Supabase)
  3. python load_to_postgres.py

Opsi:
  --dir output            folder CSV data internal (default: output)
  --reference reference   folder CSV data wilayah asli (default: reference)
  --schema nusantara      schema tujuan (default: public)
  --readonly-user ai_bot  buat juga user read-only untuk chatbot (akan diminta passwordnya)

Setelah selesai, script memverifikasi jumlah baris tiap tabel.
JANGAN commit file .env ke GitHub.
"""
import argparse
import getpass
import os
import sys

import pandas as pd
from sqlalchemy import create_engine, text

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Nama file CSV -> nama tabel, plus kolom yang harus dibaca sebagai teks (jaga angka 0 di depan)
TABLES = {
    "dealers": {},
    "salespeople": {},
    "promos": {},
    "customers": {"dtype": {"no_hp": str, "nik": str, "kelurahan_code": str, "kecamatan_code": str,
                            "kota_code": str, "provinsi_code": str}},
    "transactions": {"parse_dates": ["purchase_date"]},
    "services": {"parse_dates": ["service_date"]},
    "leads": {"dtype": {"no_hp": str}, "parse_dates": ["tanggal_lead", "tanggal_update"]},
    "market_monthly": {},
    "external_factors": {},
}
REFERENCE_TABLES = {"city_profile": {"dtype": {"penduduk_jiwa": "Int64", "umk_2026_rp": "Int64"}}}

# index untuk kolom yang sering difilter chatbot
INDEXES = {
    "customers": ["kota", "pekerjaan", "last_segment", "last_unit_code", "next_purchase_date",
                  "segment_macro_level", "propensity", "dealer_code"],
    "leads": ["kota", "status", "alasan_drop", "tanggal_lead", "dealer_code"],
    "transactions": ["customer_id", "purchase_date", "segment", "dealer_code"],
    "services": ["customer_id", "service_date"],
    "market_monthly": ["kota", "periode", "segment"],
    "external_factors": ["kota", "periode"],
}
PRIMARY_KEYS = {
    "dealers": "dealer_code", "salespeople": "sales_id", "customers": "customer_id",
    "transactions": "trx_id", "services": "service_id", "leads": "lead_id", "promos": "promo_id",
}


def load_folder(engine, folder, tables, schema):
    for name, opts in tables.items():
        path = os.path.join(folder, f"{name}.csv")
        if not os.path.exists(path):
            print(f"  ! lewati {name}: {path} tidak ada")
            continue
        df = pd.read_csv(path, **opts)
        # Postgres membatasi 65.535 parameter per query -> baris per batch = 60000 // jumlah kolom
        rows_per_batch = max(1, min(5000, 60000 // len(df.columns)))
        df.to_sql(name, engine, schema=schema, if_exists="replace", index=False,
                  chunksize=rows_per_batch, method="multi")
        print(f"  {name:<18} {len(df):>8,} baris")


def add_keys_and_indexes(engine, schema):
    with engine.begin() as con:
        for table, pk in PRIMARY_KEYS.items():
            try:
                con.execute(text(f'ALTER TABLE {schema}.{table} ADD PRIMARY KEY ("{pk}")'))
            except Exception as e:
                print(f"  ! PK {table}: {str(e)[:60]}")
        for table, cols in INDEXES.items():
            for col in cols:
                idx = f"ix_{table}_{col}"
                try:
                    con.execute(text(f'CREATE INDEX IF NOT EXISTS {idx} '
                                     f'ON {schema}.{table} ("{col}")'))
                except Exception as e:
                    print(f"  ! index {idx}: {str(e)[:60]}")
    print("  primary key & index selesai")


def create_readonly_user(engine, schema, username):
    pw = getpass.getpass(f"Password untuk user read-only '{username}': ")
    with engine.begin() as con:
        exists = con.execute(text("SELECT 1 FROM pg_roles WHERE rolname=:u"),
                             {"u": username}).fetchone()
        if not exists:
            con.execute(text(f'CREATE ROLE "{username}" LOGIN PASSWORD :pw'), {"pw": pw})
        con.execute(text(f'GRANT CONNECT ON DATABASE {con.engine.url.database} TO "{username}"'))
        con.execute(text(f'GRANT USAGE ON SCHEMA {schema} TO "{username}"'))
        con.execute(text(f'GRANT SELECT ON ALL TABLES IN SCHEMA {schema} TO "{username}"'))
        con.execute(text(f'ALTER DEFAULT PRIVILEGES IN SCHEMA {schema} '
                         f'GRANT SELECT ON TABLES TO "{username}"'))
    print(f"  user read-only '{username}' siap (hanya bisa SELECT)")


def verify(engine, schema, tables):
    print("\nVerifikasi jumlah baris:")
    with engine.connect() as con:
        for name in tables:
            try:
                n = con.execute(text(f"SELECT COUNT(*) FROM {schema}.{name}")).scalar()
                print(f"  {name:<18} {n:>8,}")
            except Exception as e:
                print(f"  {name:<18} ERROR {str(e)[:50]}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=os.path.join(ROOT, "data", "output"))
    ap.add_argument("--reference", default=os.path.join(ROOT, "data", "reference"))
    ap.add_argument("--schema", default="public")
    ap.add_argument("--readonly-user", default=None)
    a = ap.parse_args()

    try:
        from dotenv import load_dotenv
        load_dotenv(os.path.join(ROOT, ".env"))
    except ImportError:
        pass
    url = os.environ.get("DATABASE_URL")
    if not url:
        sys.exit("DATABASE_URL belum di-set. Buat file .env (lihat header script).")

    engine = create_engine(url, pool_pre_ping=True)
    with engine.connect() as con:
        con.execute(text("SELECT 1"))
    print(f"Terhubung ke database. Schema tujuan: {a.schema}\n")

    if a.schema != "public":
        with engine.begin() as con:
            con.execute(text(f"CREATE SCHEMA IF NOT EXISTS {a.schema}"))

    print("Memuat data internal (output/):")
    load_folder(engine, a.dir, TABLES, a.schema)
    print("Memuat data wilayah asli (reference/):")
    load_folder(engine, a.reference, REFERENCE_TABLES, a.schema)

    print("\nMembuat primary key & index:")
    add_keys_and_indexes(engine, a.schema)

    if a.readonly_user:
        print("\nMembuat user read-only:")
        create_readonly_user(engine, a.schema, a.readonly_user)

    verify(engine, a.schema, list(TABLES) + list(REFERENCE_TABLES))
    print("\nSelesai.")


if __name__ == "__main__":
    main()
