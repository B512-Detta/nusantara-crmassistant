"""Siapkan .env di server: periksa nilai wajib, isi kunci acak yang masih kosong/contoh. Nilai rahasia tidak dicetak."""
import re
import secrets
import sys
from pathlib import Path

REQUIRED = ("DATABASE_URL", "GOOGLE_API_KEY")
GENERATE = {"FRONTEND_SECRET_KEY": ("", "ganti-dengan-string-acak"), "INTERNAL_API_KEY": ("",)}
FIXED = {"BACKEND_URL": "http://127.0.0.1:8000"}


def get(text: str, key: str) -> str:
    m = re.search(rf"^{key}=(.*)$", text, re.M)
    return m.group(1).strip() if m else ""


def put(text: str, key: str, value: str) -> str:
    if re.search(rf"^{key}=", text, re.M):
        return re.sub(rf"^{key}=.*$", lambda _: f"{key}={value}", text, flags=re.M)
    return text.rstrip("\n") + f"\n{key}={value}\n"


def prepare(text: str) -> tuple[str, list[str], list[str]]:
    """Return (isi baru, kunci yang diubah, kunci wajib yang masih kosong)."""
    changed = []
    for key, placeholders in GENERATE.items():
        if get(text, key) in placeholders:
            text = put(text, key, secrets.token_urlsafe(32))
            changed.append(key)
    for key, value in FIXED.items():
        if get(text, key) != value:
            text = put(text, key, value)
            changed.append(key)
    missing = [k for k in REQUIRED if not get(text, k)]
    return text, changed, missing


if __name__ == "__main__":
    path = Path(sys.argv[1])
    new, changed, missing = prepare(path.read_text(encoding="utf-8").replace("\r\n", "\n"))
    path.write_text(new, encoding="utf-8")
    if changed:
        print("Diisi/disesuaikan:", ", ".join(changed))
    if missing:
        sys.exit("Isi dulu di .env: " + ", ".join(missing))
