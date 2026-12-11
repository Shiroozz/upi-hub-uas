"""Storage JSON per-user di %APPDATA%/upi-hub.

Semua data aplikasi (profil, matkul+SKS+nilai, absensi, tugas, materi)
disimpan dalam satu file JSON per pengguna. Thread-safe via lock.
"""
import json
import os
import threading

from config import DATA_DIR

_LOCK = threading.Lock()


def _safe_name(user: str) -> str:
    safe = "".join(c if (c.isascii() and (c.isalnum() or c in "-_")) else "_" for c in user)
    return safe or "default"


def store_path(user: str) -> str:
    os.makedirs(DATA_DIR, exist_ok=True)
    return os.path.join(DATA_DIR, f"data-{_safe_name(user)}.json")


def default_store(user: str = "default") -> dict:
    return {
        "user": user,
        "created_at": None,
        # --- profil akademik untuk IPK ---
        "profile": {
            "nama": "",
            "prodi": "",
            "target_ipk": 3.50,
            # riwayat semester lampau: [{ "term": "2024/1", "sks": 20, "points": 68.0 }]
            # points = jumlah (bobot x sks) semester itu.
            "history": [],
        },
        # --- matkul semester berjalan (untuk IPK projector & absensi) ---
        "courses": [],
        # --- jadwal kuliah (manual / tarik dari SIAK) ---
        "schedule": [],
        # --- hasil scraping SPOT ---
        "tugas": [],
        "materi": [],
        "scraped_at": None,
        "notify_enabled": True,
    }


def load(user: str = "default") -> dict:
    path = store_path(user)
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        data = default_store(user)
    # pastikan semua kunci ada (migrasi ringan)
    base = default_store(user)
    for k, v in base.items():
        data.setdefault(k, v)
    data.setdefault("profile", base["profile"])
    for k, v in base["profile"].items():
        data["profile"].setdefault(k, v)
    return data


def save(data: dict) -> None:
    with _LOCK:
        path = store_path(data.get("user") or "default")
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)
