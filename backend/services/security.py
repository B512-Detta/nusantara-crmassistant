"""Hash password (PBKDF2-SHA256, stdlib) dan pengecekan API key internal frontend -> backend."""
import hashlib
import hmac
import os
import secrets

from fastapi import Header, HTTPException

_ITERATIONS = 260_000


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), _ITERATIONS).hex()
    return f"pbkdf2_sha256${_ITERATIONS}${salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, iterations, salt, digest = stored.split("$")
        calc = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), int(iterations)).hex()
        return hmac.compare_digest(calc, digest)
    except (ValueError, AttributeError):
        return False


def require_internal_key(x_api_key: str | None = Header(default=None)):
    """Kalau INTERNAL_API_KEY di-set di .env, backend hanya menerima request yang membawa header X-API-Key itu
    (dikirim oleh frontend). Kosong = tidak dicek (mode development)."""
    expected = os.getenv("INTERNAL_API_KEY")
    if expected and not hmac.compare_digest(x_api_key or "", expected):
        raise HTTPException(401, "API key tidak valid")
