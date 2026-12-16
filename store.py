"""Storage JSON per-user di %APPDATA%/upi-hub.

Semua data aplikasi (profil, matkul+SKS+nilai, absensi, tugas, materi)
disimpan dalam satu file JSON per pengguna. Thread-safe via lock.
"""
import json
import os
import shutil
import tempfile
import threading
import time
from datetime import datetime, timedelta, timezone

from config import DATA_DIR

_LOCK = threading.Lock()
_WIB = timezone(timedelta(hours=7))
_DAYS_ID = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]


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
            "max_combos": 30,
            # riwayat semester lampau: [{ "term": "2024/1", "sks": 20, "points": 68.0 }]
            # points = jumlah (bobot x sks) semester itu.
            "history": [],
        },
        # --- matkul semester berjalan (untuk IPK projector & absensi) ---
        "courses": [],
        # --- jadwal kuliah & jadwal belajar ---
        "schedule": [],
        "study_schedule": [],
        # --- hasil scraping SPOT ---
        "tugas": [],
        "materi": [],
        "downloads": [],
        "scraped_at": None,
        "notify_enabled": True,
    }


def _backup_corrupt(path: str) -> None:
    """Salin file JSON korup ke <path>.corrupt-<ts>.bak sebelum menimpa."""
    try:
        if not os.path.isfile(path):
            return
        ts = int(time.time())
        bak = f"{path}.corrupt-{ts}.bak"
        idx = 1
        while os.path.exists(bak) and idx < 1000:
            bak = f"{path}.corrupt-{ts}-{idx}.bak"
            idx += 1
        shutil.copy2(path, bak)
    except OSError:
        pass


def load(user: str = "default") -> dict:
    path = store_path(user)
    corrupt = False
    data = None
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        data = default_store(user)
    except json.JSONDecodeError:
        corrupt = True
        data = default_store(user)
    except OSError:
        data = default_store(user)

    if not isinstance(data, dict):
        corrupt = True
        data = default_store(user)

    if corrupt:
        _backup_corrupt(path)

    # pastikan semua kunci ada dan bertipe valid (migrasi & sanitasi ringan)
    base = default_store(user)
    for k, v in base.items():
        if k not in data or data[k] is None:
            data[k] = v

    if not isinstance(data.get("user"), str) or not data.get("user").strip():
        data["user"] = user

    if not isinstance(data.get("profile"), dict):
        data["profile"] = dict(base["profile"])
    else:
        for k, v in base["profile"].items():
            if k not in data["profile"] or data["profile"][k] is None:
                data["profile"][k] = v
        if not isinstance(data["profile"].get("history"), list):
            data["profile"]["history"] = []
        else:
            data["profile"]["history"] = [
                h for h in data["profile"]["history"] if isinstance(h, dict)
            ]

    for list_key in ("courses", "schedule", "study_schedule", "tugas", "materi", "downloads"):
        if not isinstance(data.get(list_key), list):
            data[list_key] = []
        else:
            data[list_key] = [x for x in data[list_key] if isinstance(x, dict)]

    if not isinstance(data.get("notify_enabled"), bool):
        data["notify_enabled"] = bool(data.get("notify_enabled", True))
    return data


def save(data: dict) -> None:
    with _LOCK:
        path = store_path(data.get("user") or "default")
        dir_path = os.path.dirname(path)
        os.makedirs(dir_path, exist_ok=True)
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=dir_path,
                prefix=f".{os.path.basename(path)}.",
                suffix=".tmp",
                delete=False,
            ) as f:
                tmp_path = f.name
                json.dump(data, f, ensure_ascii=False, indent=1)
                f.flush()
            last_err = None
            for attempt in range(3):
                try:
                    os.replace(tmp_path, path)
                    tmp_path = None
                    return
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


def delete_account_data(user: str = "default") -> list:
    """Hapus file JSON database lokal untuk akun aktif (dan data-default.json bila ada) agar kembali fresh."""
    removed = []
    targets = []
    for u in (user or "default", "default"):
        p = store_path(u)
        if p not in targets:
            targets.append(p)
    with _LOCK:
        for path in targets:
            try:
                if os.path.isfile(path):
                    os.remove(path)
                    removed.append(path)
            except OSError:
                pass
    return removed


def build_demo_state(user: str = "default") -> dict:
    """Bangun state demo UPI realistis berbasis matkul UPI nyata (tanpa PII)."""
    now = datetime.now(_WIB)
    today_idx = now.weekday()
    today_name = _DAYS_ID[today_idx]
    day_plus_1 = _DAYS_ID[(today_idx + 1) % 7]
    day_plus_2 = _DAYS_ID[(today_idx + 2) % 7]

    def _dl(hours_from_now: int) -> tuple:
        dt = now + timedelta(hours=hours_from_now)
        return dt.strftime("%d-%m-%Y %H:%M"), int(dt.timestamp())

    t1_str, t1_ts = _dl(18)
    t2_str, t2_ts = _dl(46)
    t3_str, t3_ts = _dl(96)
    t4_str, t4_ts = _dl(144)
    t5_str, t5_ts = _dl(-24)

    spot_url = "https://spot.upi.edu/mhs"

    st = default_store(user or "default")
    st["is_demo"] = True
    st["created_at"] = now.strftime("%d-%m-%Y %H:%M")
    st["scraped_at"] = now.strftime("%d-%m-%Y %H:%M")
    st["profile"] = {
        "nama": "Mahasiswa Contoh",
        "prodi": "Teknik Komputer",
        "target_ipk": 3.60,
        "history": [
            {"term": "2024/1", "sks": 20, "points": 70.0, "demo": True},
            {"term": "2024/2", "sks": 20, "points": 73.0, "demo": True},
        ],
    }

    st["courses"] = [
        {
            "id": "demo_tr200",
            "spot_cid": "9001",
            "kode": "TR200",
            "nama": "Pemrograman Dasar",
            "sks": 4,
            "dosen": "Tim Dosen Pemrograman Dasar",
            "grade": "",
            "planned": 16,
            "min_pct": 75,
            "meetings": ["h", "h", "h", "h", "h", "h", "h", "h", "h", "a", "h", "h", "", "", "", ""],
            "komponen": [92.0, 86.0, 82.0, 0.0],
            "bobot": [10, 25, 30, 35],
            "demo": True,
        },
        {
            "id": "demo_tr102",
            "spot_cid": "9002",
            "kode": "TR102",
            "nama": "Matematika Diskrit",
            "sks": 4,
            "dosen": "Tim Dosen Matematika Diskrit",
            "grade": "",
            "planned": 16,
            "min_pct": 75,
            "meetings": ["h", "h", "a", "h", "a", "h", "h", "a", "h", "h", "", "", "", "", "", ""],
            "komponen": [70.0, 74.0, 68.0, 0.0],
            "bobot": [10, 25, 30, 35],
            "demo": True,
        },
        {
            "id": "demo_tr101",
            "spot_cid": "9003",
            "kode": "TR101",
            "nama": "Fisika",
            "sks": 3,
            "dosen": "Tim Dosen Fisika",
            "grade": "",
            "planned": 16,
            "min_pct": 75,
            "meetings": ["h", "h", "h", "a", "h", "h", "h", "a", "h", "h", "h", "", "", "", "", ""],
            "komponen": [82.0, 78.0, 75.0, 0.0],
            "bobot": [10, 25, 30, 35],
            "demo": True,
        },
        {
            "id": "demo_pt400",
            "spot_cid": "9004",
            "kode": "PT400",
            "nama": "Keterampilan Berbahasa Inggris",
            "sks": 3,
            "dosen": "Tim Dosen Bahasa Inggris",
            "grade": "",
            "planned": 16,
            "min_pct": 75,
            "meetings": ["h", "h", "h", "h", "h", "h", "h", "h", "a", "h", "h", "h", "", "", "", ""],
            "komponen": [90.0, 85.0, 80.0, 0.0],
            "bobot": [10, 25, 30, 35],
            "demo": True,
        },
        {
            "id": "demo_ku110",
            "spot_cid": "9005",
            "kode": "KU110",
            "nama": "Pendidikan Pancasila",
            "sks": 2,
            "dosen": "Tim Dosen MKU Pancasila",
            "grade": "A",
            "planned": 16,
            "min_pct": 75,
            "meetings": ["h", "h", "h", "h", "h", "h", "h", "h", "h", "h", "h", "h", "", "", "", ""],
            "komponen": [96.0, 90.0, 88.0, 90.0],
            "bobot": [10, 25, 30, 35],
            "demo": True,
        },
        {
            "id": "demo_ku106",
            "spot_cid": "9006",
            "kode": "KU106",
            "nama": "Pendidikan Bahasa Indonesia",
            "sks": 2,
            "dosen": "Tim Dosen MKU Bahasa Indonesia",
            "grade": "AB",
            "planned": 16,
            "min_pct": 75,
            "meetings": ["h", "h", "h", "h", "h", "h", "h", "h", "h", "a", "h", "h", "", "", "", ""],
            "komponen": [92.0, 86.0, 84.0, 82.0],
            "bobot": [10, 25, 30, 35],
            "demo": True,
        },
        {
            "id": "demo_ku100",
            "spot_cid": "9007",
            "kode": "KU100",
            "nama": "Pendidikan Agama Islam",
            "sks": 2,
            "dosen": "Tim Dosen MKU PAI",
            "grade": "A",
            "planned": 16,
            "min_pct": 75,
            "meetings": ["h", "h", "h", "h", "h", "h", "h", "h", "h", "h", "h", "h", "", "", "", ""],
            "komponen": [100.0, 92.0, 88.0, 91.0],
            "bobot": [10, 25, 30, 35],
            "demo": True,
        },
    ]

    st["schedule"] = [
        {
            "id": "demo_sch_1",
            "day": today_name,
            "start": "09:30",
            "end": "13:00",
            "course": "Pemrograman Dasar",
            "room": "Lab Komputer Gedung Perkuliahan Baru Lt. 2",
            "dosen": "Tim Dosen Pemrograman Dasar",
            "source": "demo",
            "demo": True,
        },
        {
            "id": "demo_sch_2",
            "day": today_name,
            "start": "13:30",
            "end": "16:00",
            "course": "Matematika Diskrit",
            "room": "Ruang Kelas Gedung Perkuliahan B Lt. 5",
            "dosen": "Tim Dosen Matematika Diskrit",
            "source": "demo",
            "demo": True,
        },
        {
            "id": "demo_sch_3",
            "day": day_plus_1,
            "start": "10:20",
            "end": "12:00",
            "course": "Pendidikan Pancasila",
            "room": "Ruang Kelas Gedung Perkuliahan B Lt. 2",
            "dosen": "Tim Dosen MKU Pancasila",
            "source": "demo",
            "demo": True,
        },
        {
            "id": "demo_sch_4",
            "day": day_plus_1,
            "start": "13:00",
            "end": "14:40",
            "course": "Pendidikan Bahasa Indonesia",
            "room": "Ruang Kelas Gedung Perkuliahan B Lt. 3",
            "dosen": "Tim Dosen MKU Bahasa Indonesia",
            "source": "demo",
            "demo": True,
        },
        {
            "id": "demo_sch_5",
            "day": day_plus_1,
            "start": "19:00",
            "end": "21:30",
            "course": "Fisika",
            "room": "Ruang Kelas Besar Gedung Perkuliahan B Lt. 4",
            "dosen": "Tim Dosen Fisika",
            "source": "demo",
            "demo": True,
        },
        {
            "id": "demo_sch_6",
            "day": day_plus_2,
            "start": "13:00",
            "end": "14:40",
            "course": "Pendidikan Agama Islam",
            "room": "Ruang Kelas Gedung Perkuliahan B Lt. 2",
            "dosen": "Tim Dosen MKU PAI",
            "source": "demo",
            "demo": True,
        },
        {
            "id": "demo_sch_7",
            "day": day_plus_2,
            "start": "15:30",
            "end": "18:00",
            "course": "Keterampilan Berbahasa Inggris",
            "room": "Ruang Kelas Gedung Perkuliahan B Lt. 4",
            "dosen": "Tim Dosen Bahasa Inggris",
            "source": "demo",
            "demo": True,
        },
    ]

    st["tugas"] = [
        {
            "id": "9001:demo_t1",
            "cid": "9001",
            "tid": "101",
            "judul": "Tugas Besar: Fungsi Rekursif, Pointer, dan Struct C++",
            "status": "belum",
            "done": False,
            "done_reason": "",
            "url": spot_url,
            "course": "Pemrograman Dasar",
            "pertemuan": "Pertemuan 13",
            "tenggat": t1_str,
            "deadline_ts": t1_ts,
            "est_hours": 5,
            "source": "spot",
            "notified_new": True,
            "notified_due": False,
            "missing_streak": 0,
            "demo": True,
        },
        {
            "id": "9002:demo_t2",
            "cid": "9002",
            "tid": "102",
            "judul": "Tugas 4: Teori Graf, Pohon, dan Kompleksitas Algoritma",
            "status": "belum",
            "done": False,
            "done_reason": "",
            "url": spot_url,
            "course": "Matematika Diskrit",
            "pertemuan": "Pertemuan 12",
            "tenggat": t2_str,
            "deadline_ts": t2_ts,
            "est_hours": 4,
            "source": "spot",
            "notified_new": True,
            "notified_due": False,
            "missing_streak": 0,
            "demo": True,
        },
        {
            "id": "man_demo_t3",
            "cid": "",
            "tid": "",
            "judul": "Tugas Mandiri: Analisis Rangkaian Arus Searah & Induksi Faraday",
            "status": "belum",
            "done": False,
            "done_reason": "",
            "url": "",
            "course": "Fisika",
            "pertemuan": "Pertemuan 10",
            "tenggat": t3_str,
            "deadline_ts": t3_ts,
            "est_hours": 3,
            "source": "manual",
            "notified_new": True,
            "notified_due": False,
            "missing_streak": 0,
            "demo": True,
        },
        {
            "id": "9004:demo_t4",
            "cid": "9004",
            "tid": "104",
            "judul": "Making an Outline for Argumentative Essay",
            "status": "belum",
            "done": False,
            "done_reason": "",
            "url": spot_url,
            "course": "Keterampilan Berbahasa Inggris",
            "pertemuan": "Pertemuan 7",
            "tenggat": t4_str,
            "deadline_ts": t4_ts,
            "est_hours": 2,
            "source": "spot",
            "notified_new": True,
            "notified_due": False,
            "missing_streak": 0,
            "demo": True,
        },
        {
            "id": "9005:demo_t5",
            "cid": "9005",
            "tid": "105",
            "judul": "UTS Analisis Nilai Pancasila dalam Pengembangan IPTEK",
            "status": "sudah",
            "done": True,
            "done_reason": "submitted",
            "url": spot_url,
            "course": "Pendidikan Pancasila",
            "pertemuan": "Pertemuan 8",
            "tenggat": t5_str,
            "deadline_ts": t5_ts,
            "est_hours": 2,
            "source": "spot",
            "notified_new": True,
            "notified_due": True,
            "missing_streak": 0,
            "demo": True,
        },
    ]

    st["materi"] = [
        {
            "cid": "9001",
            "course": "Pemrograman Dasar",
            "pertemuan": "Pertemuan 2",
            "judul": "Struktur Algoritma: Flowchart, Pseudocode, dan Logika Dasar",
            "url": spot_url,
            "deskripsi": "Pengenalan pemrograman dasar, struktur algoritma, flowchart, pseudocode, dan analisis logika permasalahan.",
            "demo": True,
        },
        {
            "cid": "9001",
            "course": "Pemrograman Dasar",
            "pertemuan": "Pertemuan 7",
            "judul": "Array 1D, 2D, Multidimensi dan Perulangan C++",
            "url": spot_url,
            "deskripsi": "Implementasi larik array multidimensi, perulangan iterasi, dan analisis kompleksitas algoritma C++.",
            "demo": True,
        },
        {
            "cid": "9001",
            "course": "Pemrograman Dasar",
            "pertemuan": "Pertemuan 10",
            "judul": "Fungsi, Pointer, dan Algoritma Rekursif C++",
            "url": spot_url,
            "deskripsi": "Konsep fungsi rekursif, pointer memori, base case, prosedur, dan pemecahan masalah algoritma rekursif.",
            "demo": True,
        },
        {
            "cid": "9001",
            "course": "Pemrograman Dasar",
            "pertemuan": "Pertemuan 11",
            "judul": "Struct dan File Handling pada Bahasa C++",
            "url": spot_url,
            "deskripsi": "Perancangan tipe data struct, manajemen berkas file handling, dan persiapan tugas besar pemrograman.",
            "demo": True,
        },
        {
            "cid": "9002",
            "course": "Matematika Diskrit",
            "pertemuan": "Pertemuan 2",
            "judul": "Logika Proposisi, Teori Himpunan, dan Relasi Fungsi",
            "url": spot_url,
            "deskripsi": "Logika proposisi, tabel kebenaran, prinsip dualitas himpunan, relasi ekuivalensi, dan pemetaan fungsi.",
            "demo": True,
        },
        {
            "cid": "9002",
            "course": "Matematika Diskrit",
            "pertemuan": "Pertemuan 9",
            "judul": "Algoritma Euclid, Kombinatorika, dan Kompleksitas Algoritma",
            "url": spot_url,
            "deskripsi": "Teori bilangan, algoritma rekursif Euclid, kekongruenan linier, serta analisis kompleksitas algoritma.",
            "demo": True,
        },
        {
            "cid": "9002",
            "course": "Matematika Diskrit",
            "pertemuan": "Pertemuan 11",
            "judul": "Teori Graf dan Pohon (Tree) dalam Pemodelan Komputasi",
            "url": spot_url,
            "deskripsi": "Representasi graf berarah, lintasan terpendek, pohon rentang, dan aplikasi graf dalam algoritma.",
            "demo": True,
        },
        {
            "cid": "9003",
            "course": "Fisika",
            "pertemuan": "Pertemuan 4",
            "judul": "Kinematika, Dinamika Gerak, Usaha, dan Energi",
            "url": spot_url,
            "deskripsi": "Konsep besaran pengukuran, kinematika dinamika gerak, hukum kekekalan energi mekanik, dan momentum.",
            "demo": True,
        },
        {
            "cid": "9003",
            "course": "Fisika",
            "pertemuan": "Pertemuan 8",
            "judul": "Arus Searah (DC), Analisis Rangkaian, dan Induksi Faraday",
            "url": spot_url,
            "deskripsi": "Elektrostatika, hukum Ohm, analisis rangkaian listrik DC, medan magnet Lorentz, dan hukum Faraday.",
            "demo": True,
        },
        {
            "cid": "9003",
            "course": "Fisika",
            "pertemuan": "Pertemuan 12",
            "judul": "Gelombang Elektromagnetik, Optik Fisis, dan Fisika Kuantum",
            "url": spot_url,
            "deskripsi": "Rangkaian arus bolak-balik AC, gelombang elektromagnetik, optik fisis, dan pengenalan efek fotolistrik.",
            "demo": True,
        },
        {
            "cid": "9004",
            "course": "Keterampilan Berbahasa Inggris",
            "pertemuan": "Pertemuan 3",
            "judul": "Basic Grammar: Simple Present, Past, and Future Tense",
            "url": spot_url,
            "deskripsi": "Struktur grammar bahasa Inggris akademik, descriptive writing, dan penyusunan teks naratif singkat.",
            "demo": True,
        },
        {
            "cid": "9004",
            "course": "Keterampilan Berbahasa Inggris",
            "pertemuan": "Pertemuan 7",
            "judul": "Argumentative Essay Writing dan Academic Presentation",
            "url": spot_url,
            "deskripsi": "Teknik menulis teks akademik argumentative essay, storyboard presentasi ilmiah, dan English proficiency.",
            "demo": True,
        },
        {
            "cid": "9005",
            "course": "Pendidikan Pancasila",
            "pertemuan": "Pertemuan 5",
            "judul": "Pancasila sebagai Landasan Etika dan Pengembangan IPTEK",
            "url": spot_url,
            "deskripsi": "Urgensi Pancasila sebagai dasar nilai pengembangan ilmu pengetahuan, teknologi, dan etika akademik.",
            "demo": True,
        },
        {
            "cid": "9006",
            "course": "Pendidikan Bahasa Indonesia",
            "pertemuan": "Pertemuan 7",
            "judul": "Teks Akademik, Kajian Teori, dan Kutipan Karya Ilmiah",
            "url": spot_url,
            "deskripsi": "Struktur teks akademik genre makro, metode penelitian, etika kutipan, dan penulisan artikel ilmiah.",
            "demo": True,
        },
        {
            "cid": "9007",
            "course": "Pendidikan Agama Islam",
            "pertemuan": "Pertemuan 4",
            "judul": "Orientasi PAI, Etika Keilmuan, dan Integritas Akademik",
            "url": spot_url,
            "deskripsi": "Visi Pendidikan Agama Islam di perguruan tinggi, landasan moral keilmuan, dan karakter integritas.",
            "demo": True,
        },
    ]
    return st
