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

> **Catatan:** `audit_engine.py` sudah memiliki fixture data akademik bawaan otomatis sehingga dapat langsung dijalankan di komputer mana pun tanpa perlu sinkronisasi SPOT terlebih dahulu.

## 3. Peta File & Pembagian Modul
| File | Bahasa | Tanggung Jawab |
|---|---|---|
| `engine.cpp` | C++17 | Core algorithms (Optimizer dinamis `N`, Monte Carlo, Knowledge Graph, Levenshtein multi-kata, Merge Sort, Dynamic Study Scheduler, CLI) |
| `app.py` | Python 3 | Entrypoint aplikasi desktop native PySide6, tray icon, single-instance & upgrade mutex, shortcut `Ctrl+K`/`Alt+U`, orkestrasi UI |
| `ui_qt/` | Python 3 (PySide6) | Seluruh tampilan native (NavRail `QPainter`, 9 tab dashboard, Knowledge Graph Canvas, Live PDF Preview, panel portal SIAK/SPOT + Save As & Unduhan) |
| `config.py` | Python 3 | Konstanta aplikasi (`APP_VERSION`, `DATA_DIR`, `DUMP_DIR`), resolver path PyInstaller, skala nilai KHS UPI |
| `store.py` | Python 3 | Penyimpanan JSON per-user (`%APPDATA%\upi-hub`) thread-safe, `delete_account_data()` reset fresh, & generator state demo |
| `scraper.py` | Python 3 | Penggabungan hasil scrape tugas, materi, dan data awal tracker absensi 16 pertemuan SPOT ke store + payload dashboard |
| `portal_sync.py` | Python 3 | State machine sinkronisasi SPOT (termasuk partial merge & migrasi `default -> NIM`) serta impor jadwal SIAK |
| `credentials.py` | Python 3 | Enkripsi kredensial Windows DPAPI (`CryptProtectData`) |
| `engine_bridge.py` | Python 3 | Jembatan data JSON ↔ TSV untuk memanggil `engine.exe` & simulasi What-If |
| `academics.py` | Python 3 | Kalkulasi IPS/IPK, proyeksi skenario, dan statistik absensi |
| `spot_parse.py` | Python 3 | Parser struktur tugas, materi, dan monitoring absensi SPOT |
| `siak_parse.py` | Python 3 | Parser jadwal kuliah & profil prodi dari portal SIAK |
| `pdf_tools.py` | Python 3 | Konverter gambar/teks ke PDF lokal (Helvetica/Courier/Times, 8–24 pt, A4/Letter/F4) |
| `docs/generate_reports.py` | Python 3 | Generator 3 dokumen PDF panduan (`QPdfWriter`) di `docs/*.pdf` |
| `tests_py.py` | Python 3 | Suite regression & integration test untuk parser, sync, PDF, store, dan widget PySide6 |
| `audit_engine.py` | Python 3 | Suite audit otomatis 22 skenario untuk memverifikasi algoritma C++17 (`engine.exe`) |

## 4. Alur Build Rilis (PyInstaller + Inno Setup)
Untuk membangun paket distribusi Windows (`UPI-Hub.exe` dan installer `UPI-Hub-Setup-<versi>.exe`):
1. Kompilasi ulang core engine C++ (`build.bat`) dan pastikan `python tests_py.py` serta `python audit_engine.py` lulus 100%.
2. Jalankan `build_release.bat` (membungkus aplikasi + `_internal\engine.exe` + 3 PDF resmi di `docs/` memakai **PyInstaller** ke folder `dist\UPI-Hub\`).
3. Jalankan `build_installer.bat` (membuat installer `release-out\UPI-Hub-Setup-<versi>.exe` memakai **Inno Setup** `ISCC.exe`).

## 5. Alur Kerja Git (Agar Tidak Bentrok)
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
4. Stage hanya file yang relevan lalu push branch dan buat **Pull Request** di GitHub:
   ```bat
   git add <file1> <file2>
   git commit -m "feat: deskripsi singkat perubahan"
   git push -u origin fitur/nama-fitur
   ```
