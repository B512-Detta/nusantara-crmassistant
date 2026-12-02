"""Persiapan database: buat tabel aplikasi + admin awal. Aman dipanggil berulang (hanya jalan sampai sekali berhasil)."""
import threading
import time

from backend.services import chat_store, user_store

_ready = False
_lock = threading.Lock()


def ensure_ready(retries: int = 3, wait: float = 2.0) -> bool:
    """True bila tabel sudah siap. Dicoba beberapa kali (Supabase pooler kadang memutus koneksi pertama)."""
    global _ready
    if _ready:
        return True
    with _lock:
        if _ready:
            return True
        last = None
        for attempt in range(1, retries + 1):
            try:
                user_store.init_table()
                chat_store.init_table()
                _ready = True
                print("[db] Tabel aplikasi siap.")
                return True
            except Exception as e:
                last = e
                print(f"[db] Persiapan tabel gagal (percobaan {attempt}/{retries}): {str(e).splitlines()[0][:150]}")
                time.sleep(wait)
        print(f"[db] Backend tetap jalan, persiapan akan dicoba lagi di request berikutnya. Terakhir: {last.__class__.__name__}")
        return False
