"""Konstanta & data akademik UPI (skala nilai, bobot, standar KHS)."""
import os
import sys

APP_NAME = "UPI-Hub"
APP_VERSION = "1.0.1"


def find_resource(name: str) -> str:
    """Cari file bundle (engine.exe, icon.ico) baik saat mode source maupun PyInstaller."""
    candidates = []
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", "")
        if meipass:
            candidates.append(os.path.join(meipass, name))
        candidates.append(os.path.join(os.path.dirname(sys.executable), name))
    candidates.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), name))
    for p in candidates:
        if os.path.exists(p):
            return p
    return candidates[0]

# Folder data per-user Windows: %APPDATA%\upi-hub
DATA_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "upi-hub")
DUMP_DIR = os.path.join(os.environ.get("TEMP", os.path.expanduser("~")), "upi-hub", "dump")

# ------------------------------------------------------------------
# Skala nilai UPI (KHS): bobot mengikuti pedoman akademik UPI.
# ------------------------------------------------------------------
GRADE_ORDER = ["A", "AB", "B", "BC", "C", "D", "E"]
GRADES = {
    "A":  4.00,
    "AB": 3.50,
    "B":  3.00,
    "BC": 2.50,
    "C":  2.00,
    "D":  1.00,
    "E":  0.00,
}

DEFAULT_MIN_ATTENDANCE = 75  # % kehadiran minimum (aturan umum UPI: 75%)
MAX_SKS = 24  # batas SKS semester (KSAT geser sesuai IPK sebelumnya)

SIAK_URL = "https://student.upi.edu/home"
SPOT_URL = "https://spot.upi.edu/mhs"
