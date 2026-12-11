## 1. Requirement
1. **Git** (`git --version`)
2. **Python 3.10+** (`python --version`)
3. **Visual Studio 2022 Build Tools** (centang workload **Desktop development with C++**) untuk kompilasi `engine.cpp`

## 2. Setup Pertama Kali Setelah Clone
```bat
git clone <URL_REPO_GITHUB>
cd upi-hub-uas

:: Install dependensi Python (PySide6 + beautifulsoup4)
pip install -r requirements.txt

:: Kompilasi engine.exe (C++17)
build.bat

:: Pastikan semua test lulus
python tests_py.py
python audit_engine.py

:: Jalankan aplikasi
run.bat
```

> **Catatan:** Jika `audit_engine.py` dijalankan pada PC yang belum pernah sinkron SPOT (belum ada `%APPDATA%\upi-hub\data-2607775.json`), pastikan sudah login & klik **Sinkron SPOT** sekali atau jalankan `tests_py.py` terlebih dahulu.

## 3. Peta File & Pembagian Modul
| File | Bahasa | Tanggung Jawab |
|---|---|---|
| `engine.cpp` | C++17 | Core algorithms (Optimizer, Monte Carlo, Knowledge Graph, Levenshtein, Merge Sort, What-If, CLI) |
| `app.py` | Python 3 | Entrypoint aplikasi desktop native PySide6, tray icon, shortcut `Ctrl+K`/`Alt+U`, orkestrasi UI |
| `ui_qt/` | Python 3 (PySide6) | Seluruh tampilan native (NavRail `QPainter`, 10 tab dashboard, Knowledge Graph Canvas, panel portal SIAK/SPOT) |
| `portal_sync.py` | Python 3 | State machine sinkronisasi SPOT & impor jadwal SIAK |
| `credentials.py` | Python 3 | Enkripsi kredensial Windows DPAPI (`CryptProtectData`) |
| `engine_bridge.py` | Python 3 | Jembatan data JSON ↔ TSV untuk memanggil `engine.exe` & simulasi What-If |
| `academics.py` | Python 3 | Kalkulasi IPS/IPK, proyeksi skenario, dan statistik absensi |
| `spot_parse.py` | Python 3 | Parser struktur tugas, materi, dan monitoring absensi SPOT |
| `siak_parse.py` | Python 3 | Parser jadwal kuliah & profil prodi dari portal SIAK |
| `pdf_tools.py` | Python 3 | Konverter gambar/teks ke PDF lokal |
| `docs/generate_reports.py` | Python 3 | Generator 3 dokumen PDF (`QPdfWriter`) di `docs/*.pdf` |

## 4. Alur Kerja Git (Agar Tidak Bentrok)
1. Selalu tarik update terbaru sebelum mulai ngoding:
   ```bat
   git pull origin main
   ```
2. Buat branch baru untuk setiap fitur atau perbaikan:
   ```bat
   git checkout -b fitur/nama-fitur
   ```
3. Sebelum `commit` & `push`:
   - Jalankan `build.bat` (pastikan kompilasi `engine.exe` sukses tanpa error).
   - Jalankan `python tests_py.py` dan `python audit_engine.py`.
   - Pastikan tidak ada file pribadi/build artifact yang ikut ter-commit (`git status` tidak boleh menampilkan `*.exe`, `*.obj`, `qtweb-profile/`, atau data di `%APPDATA%`).
4. Push branch lalu buat **Pull Request** di GitHub:
   ```bat
   git add .
   git commit -m "feat: deskripsi singkat perubahan"
   git push -u origin fitur/nama-fitur
   ```
