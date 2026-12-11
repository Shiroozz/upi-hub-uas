"""Konstanta & data akademik UPI (skala nilai, bobot, standar KHS)."""
import os

APP_NAME = "UPI-Hub"
HOST = "127.0.0.1"
PORT = 8765

# Folder data per-user Windows: %APPDATA%\upi-hub
DATA_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "upi-hub")
TOKEN_FILE = os.path.join(os.environ.get("TEMP", os.path.expanduser("~")), "upi-hub", "token.txt")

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
SPOT_URL = "https://spot.upi.edu/"
