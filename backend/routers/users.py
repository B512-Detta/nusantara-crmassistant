"""Router login & maintenance user (CRUD). Pengecekan role admin dilakukan di frontend (sesi login),
backend dilindungi API key internal."""
import re
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError

from backend.services import user_store
from backend.services.security import require_internal_key

router = APIRouter(prefix="/api", tags=["users"], dependencies=[Depends(require_internal_key)])

USERNAME_RE = re.compile(r"^[a-zA-Z0-9._-]{3,32}$")


class LoginIn(BaseModel):
    username: str
    password: str


class UserCreate(BaseModel):
    username: str
    nama: str = Field(min_length=1)
    role: Literal["admin", "sales"]
    password: str = Field(min_length=6)


class UserUpdate(BaseModel):
    nama: Optional[str] = None
    role: Optional[Literal["admin", "sales"]] = None
    password: Optional[str] = Field(default=None, min_length=6)
    is_active: Optional[bool] = None


@router.post("/auth/login")
def login(body: LoginIn):
    user = user_store.authenticate(body.username.strip(), body.password)
    if not user:
        raise HTTPException(401, "Username atau password salah, atau user nonaktif")
    return user


@router.get("/users")
def list_users():
    return {"users": user_store.list_users()}


@router.post("/users", status_code=201)
def create_user(body: UserCreate):
    if not USERNAME_RE.match(body.username):
        raise HTTPException(400, "Username 3-32 karakter: huruf, angka, titik, minus, garis bawah")
    try:
        return user_store.create_user(body.username, body.nama.strip(), body.role, body.password)
    except IntegrityError:
        raise HTTPException(409, f"Username '{body.username}' sudah dipakai")


def _guard_last_admin(username: str, losing_admin: bool):
    """Jangan sampai tidak ada admin aktif yang tersisa."""
    current = user_store.get_user(username)
    if current and current["role"] == "admin" and current["is_active"] and losing_admin:
        if user_store.count_active_admins(exclude=username) == 0:
            raise HTTPException(400, "Minimal harus ada 1 admin aktif")


@router.put("/users/{username}")
def update_user(username: str, body: UserUpdate):
    if not user_store.get_user(username):
        raise HTTPException(404, "User tidak ditemukan")
    _guard_last_admin(username, losing_admin=(body.role == "sales" or body.is_active is False))
    return user_store.update_user(username, body.nama, body.role, body.password, body.is_active)


@router.delete("/users/{username}")
def delete_user(username: str):
    if not user_store.get_user(username):
        raise HTTPException(404, "User tidak ditemukan")
    _guard_last_admin(username, losing_admin=True)
    user_store.delete_user(username)
    return {"success": True}
