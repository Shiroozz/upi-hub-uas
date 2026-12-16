"""Enkripsi kredensial Windows DPAPI (CryptProtectData) dan deteksi NIM aktif."""
import ctypes
import ctypes.wintypes as wt
import glob
import json
import os
import tempfile
import threading
import time

import config

_CRED_LOCK = threading.Lock()


class DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


_crypt32 = ctypes.windll.crypt32
_kernel32 = ctypes.windll.kernel32

_crypt32.CryptProtectData.argtypes = [
    ctypes.POINTER(DATA_BLOB),
    wt.LPCWSTR,
    ctypes.POINTER(DATA_BLOB),
    ctypes.c_void_p,
    ctypes.c_void_p,
    wt.DWORD,
    ctypes.POINTER(DATA_BLOB),
]
_crypt32.CryptProtectData.restype = wt.BOOL

_crypt32.CryptUnprotectData.argtypes = [
    ctypes.POINTER(DATA_BLOB),
    ctypes.POINTER(wt.LPWSTR),
    ctypes.POINTER(DATA_BLOB),
    ctypes.c_void_p,
    ctypes.c_void_p,
    wt.DWORD,
    ctypes.POINTER(DATA_BLOB),
]
_crypt32.CryptUnprotectData.restype = wt.BOOL

_kernel32.LocalFree.argtypes = [ctypes.c_void_p]
_kernel32.LocalFree.restype = ctypes.c_void_p

CRYPTPROTECT_UI_FORBIDDEN = 0x1


def _make_blob(data: bytes):
    buf = ctypes.create_string_buffer(data, len(data))
    blob = DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    return blob, buf


def protect(data: bytes) -> bytes:
    in_blob, _buf = _make_blob(data)
    out = DATA_BLOB()
    try:
        ok = _crypt32.CryptProtectData(
            ctypes.byref(in_blob),
            None,
            None,
            None,
            None,
            CRYPTPROTECT_UI_FORBIDDEN,
            ctypes.byref(out),
        )
        if not ok:
            raise ctypes.WinError()
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        if len(_buf):
            ctypes.memset(_buf, 0, len(_buf))
        if out.pbData:
            _kernel32.LocalFree(ctypes.cast(out.pbData, ctypes.c_void_p))


def unprotect(data: bytes) -> bytes:
    in_blob, _buf = _make_blob(data)
    out = DATA_BLOB()
    try:
        ok = _crypt32.CryptUnprotectData(
            ctypes.byref(in_blob),
            None,
            None,
            None,
            None,
            CRYPTPROTECT_UI_FORBIDDEN,
            ctypes.byref(out),
        )
        if not ok:
            raise ctypes.WinError()
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        if out.pbData:
            if out.cbData:
                ctypes.memset(out.pbData, 0, out.cbData)
            _kernel32.LocalFree(ctypes.cast(out.pbData, ctypes.c_void_p))


def cred_file_path() -> str:
    return os.path.join(config.DATA_DIR, "creds.bin")


def save_credentials(nim: str, password: str) -> bool:
    with _CRED_LOCK:
        os.makedirs(config.DATA_DIR, exist_ok=True)
        payload = json.dumps({"nim": nim, "password": password}).encode("utf-8")
        encrypted = protect(payload)
        path = cred_file_path()
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb",
                dir=config.DATA_DIR,
                prefix=".creds.",
                suffix=".tmp",
                delete=False,
            ) as f:
                tmp_path = f.name
                f.write(encrypted)
                f.flush()
            last_err = None
            for attempt in range(3):
                try:
                    os.replace(tmp_path, path)
                    tmp_path = None
                    return True
                except (PermissionError, OSError) as exc:
                    last_err = exc
                    if attempt < 2:
                        time.sleep(0.05 * (attempt + 1))
            raise last_err
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass


def load_credentials():
    try:
        with open(cred_file_path(), "rb") as f:
            parsed = json.loads(unprotect(f.read()).decode("utf-8"))
        if not isinstance(parsed, dict):
            return None
        return parsed
    except FileNotFoundError:
        return None
    except Exception:
        return None


def clear_credentials() -> None:
    with _CRED_LOCK:
        try:
            os.remove(cred_file_path())
        except FileNotFoundError:
            pass


def detect_initial_user() -> str:
    creds = load_credentials()
    if isinstance(creds, dict) and creds.get("nim"):
        return str(creds["nim"]).strip()
    pattern = os.path.join(config.DATA_DIR, "data-*.json")
    candidates = []
    for path in glob.glob(pattern):
        name = os.path.basename(path)
        if name in ("data-default.json", "data-locktest.json"):
            continue
        try:
            candidates.append((os.path.getmtime(path), name[5:-5]))
        except OSError:
            continue
    if candidates:
        candidates.sort(reverse=True)
        return candidates[0][1] or "default"
    return "default"
