## 1. Requirement
1. **Git** (`git --version`)
2. **Python 3.10+** (`python --version`)
3. **Visual Studio 2022 Build Tools** (centang workload **Desktop development with C++**)
4. **Microsoft Edge WebView2 Runtime** (bawaan Windows 10/11)

## 2. Setup Pertama Kali Setelah Clone
```bat
git clone <URL_REPO_GITHUB>
cd upi-hub-uas

:: Install dependensi Python (atau pakai wheel offline di third_party\wheels)
pip install -r requirements.txt

:: Kompilasi engine.exe dan host.exe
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
| `engine.cpp` | C++17 | Core algorithms (Optimizer, Monte Carlo, Hell-Week, Knowledge Graph, Levenshtein, Merge Sort, CLI) |
| `host.cpp` | C++17 | Jendela Win32, rail tombol bulat GDI+, 3 WebView2, tray, global hotkey `Alt+U`, orchestrator sinkronisasi |
| `server.py` | Python 3 | HTTP server lokal (`127.0.0.1:8765`), API endpoints, enkripsi DPAPI, penyaji aset statis |
| `engine_bridge.py` | Python 3 | Jembatan data JSON ↔ TSV untuk memanggil `engine.exe` & simulasi What-If |
| `academics.py` | Python 3 | Kalkulasi IPS/IPK, proyeksi skenario, dan statistik absensi |
| `spot_parse.py` | Python 3 | Parser HTML struktur tugas, materi, dan monitoring absensi SPOT |
| `siak_parse.py` | Python 3 | Parser HTML jadwal kuliah & profil prodi dari portal SIAK |
| `pdf_tools.py` | Python 3 | Konverter gambar/teks ke PDF lokal |
| `docs/generate_reports.py` | Python 3 | Generator Laporan Formal & Panduan ELI5 (`docs/*.pdf`) |
| `ui/dashboard.html` | HTML/CSS/JS | Shell utama dashboard, tab Tugas/Absensi/IPK/Materi/PDF |
| `ui/uas_views.js` & `.css` | JS/CSS | Tampilan khusus Analitik C++ (Radar & Wrapped, Knowledge Graph, Optimizer, What-If, Explorer) & Command Palette |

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
   - Jalankan `build.bat` (pastikan kompilasi sukses tanpa error).
   - Jalankan `python tests_py.py` (pastikan `17/17 lulus`).
   - Pastikan tidak ada file pribadi/build artifact yang ikut ter-commit (`git status` tidak boleh menampilkan `*.exe`, `*.obj`, `webview2-data/`, atau data di `%APPDATA%`).
4. Push branch lalu buat **Pull Request** di GitHub:
   ```bat
   git add .
   git commit -m "feat: deskripsi singkat perubahan"
   git push -u origin fitur/nama-fitur
   ```
