<p align="center">
  <img src="assets/banners/github-readme/showcase-ui-1200x400.png" alt="UPI-Hub — Asisten Akademik & Analitik Studi Mahasiswa" width="100%">
</p>

# UPI-Hub — Asisten Akademik & Analitik Studi Mahasiswa (Python + C++17)

**UPI-Hub** adalah aplikasi desktop Windows native berbasis **Python 3 (`PySide6`)** dan **C++17 (`engine.cpp`)** — tanpa HTML/CSS/JS — untuk membantu mahasiswa UPI memantau tugas, absensi, materi kuliah, jadwal SIAK, proyeksi IPK, dan simulasi risiko studi secara terpadu.

> Project UAS **Pemrograman Dasar (TR200)** — dirancang murni menggunakan **C++17** (*Core Engine*) dan **Python 3** (*Native Qt Desktop GUI, Parser, Storage, DPAPI*).

---

## Arsitektur 2-Lapis Native

```text
┌─ app.py + ui_qt/ (Python 3 + PySide6 Qt6 Native) ────────────────────┐
│ • Rail navigasi bulat QPainter (Dash / SIAK / SPOT / Sync / Back / Akun)
│ • 10 tab dashboard native (Tugas, Materi, Absensi, IPK, Radar, Graph,
│   Optimizer, Simulasi Absen, Cari Materi, Konverter PDF)
│ • Knowledge Graph interaktif QPainter & Command Palette (Ctrl+K/Alt+U)
│ • Panel SIAK & SPOT terintegrasi (QWebEngineView + DPAPI auto-login)
│ • Storage JSON per-user di %APPDATA%\upi-hub\data-<NIM>.json
└──────────────────────────────┬───────────────────────────────────────┘
                               │ Subprocess CLI (--json)
┌──────────────────────────────▼───────────────────────────────────────┐
│ engine.exe (C++17 Core Engine — engine.cpp)                          │
│ • GPA Target Optimizer, Estimasi Peluang Lulus (Monte Carlo),        │
│   Knowledge Graph (DFS + Physics), Pencarian Materi + Konteks,       │
│   Prioritas Tugas (Merge Sort), Kalkulator UAS, What-If Absensi      │
└──────────────────────────────────────────────────────────────────────┘
```

---

## Pemetaan Materi Pemrograman Dasar (TR200)

| Materi Kuliah | Implementasi Nyata di Kode | Lokasi |
|---|---|---|
| **Variabel, Tipe Data, Operator** | Kalkulasi bobot nilai, skor prioritas tugas, probabilitas kelulusan | `engine.cpp`, `academics.py` |
| **Percabangan (`if/else`, `switch-case`)** | Konversi grade UPI (`A..E`), status absensi (`h/s/i/a`), menu CLI | `gradeIndexToPoints()`, `scoreToGrade()`, `simulasiAbsenRow()` |
| **Perulangan (`for`, `while`, `do-while`)** | Simulasi Monte Carlo `10.000x`, loop iterasi matriks 2D, `do-while` CLI | `runFullJson()`, `runInteractiveCli()` |
| **Array 1D, 2D & Multidimensi** | Skenario IPK, absensi 16 pertemuan, jadwal belajar, beban mingguan, graf materi, simulasi | `skenario[MAX_MATKUL][7]`, `absen[MAX_MATKUL][16]`, `jadwal[7][12]`, `beban2d[7][3]`, `minggu[16][MAX_MATKUL]`, `adj[MAX_MATERI][MAX_MATERI]`, `simMatrix[10000][MAX_MATKUL]` |
| **Fungsi, Prosedur & String** | Normalisasi teks pencarian, parsing TSV, JSON escaping, modularisasi hitung | `toLowerStr()`, `trimStr()`, `jsonEscape()`, `splitTab()` |
| **Rekursif** | Backtracking kombinasi IPK, Levenshtein typo search, Binary Search, Merge Sort tugas, DFS klaster graf, Fuzzy Match | `cariKombinasiRekursif()`, `levenshteinRekursif()`, `binarySearchRekursif()`, `mergeSortTugasRekursif()`, `dfsGraphRekursif()`, `fuzzyMatchRekursif()` |
| **Pointer (C++)** | Passing struct & baris array 2D tanpa mutasi, pointer swap, traversal fisika graf | `Course*`, `Tugas*`, `GraphNode*`, `swapTugas(Tugas*, Tugas*)`, `hitungMinimalUAS(Course*, ...)`, `simulasiAbsenRow(const char (*row)[16], ...)` |

---

## Fitur Utama

### Analitik Studi (C++17 Core Engine)
- **Radar Akademik & Ringkasan Semester**: Ringkasan matkul, SKS, arsip materi, dan statistik kehadiran semester.
- **Estimasi Peluang Lulus (10.000x Monte Carlo)**: Simulasi probabilitas kelulusan absensi per mata kuliah.
- **Knowledge Graph Materi**: Peta keterkaitan antar-materi memakai *Adjacency Matrix 2D*, *DFS Rekursif*, dan *Force-Directed Physics* (dirender langsung dengan `QPainter`).
- **GPA & SKS Target Optimizer**: *Backtracking rekursif* mencari kombinasi nilai huruf (`A..E`) paling realistis untuk mencapai target IPK.
- **Kalkulator Minimal Nilai UAS**: Hitung skor UAS minimal agar meraih nilai `A`, `AB`, atau `B` dari nilai Absen/Tugas/UTS.
- **Simulasi Aman Bolos (What-If)**: Simulasi non-destruktif dampak `+Hadir / +Izin / +Alpa` tanpa mengubah data asli.
- **Pencarian Materi Kuliah**: Pencarian materi lintas mata kuliah toleran typo (*Levenshtein Distance Rekursif*) lengkap dengan cuplikan konteks & highlight kata kunci.
- **Prioritas Tugas & Jadwal Kuliah SIAK Anti-Bentrok**: Pengurutan tugas (*Merge Sort Rekursif*), impor jadwal kuliah pribadi dari portal SIAK (`/perkuliahan/jadwal_kuliah`) atau input manual, dan rekomendasi slot belajar mingguan yang otomatis menghindari jam kuliah (`classBusy[7][12]`).

### Portal Akademik & Utilitas
- **Integrasi Portal SIAK & SPOT**: Sinkronisasi daftar mata kuliah, tugas, materi, absensi (pertemuan yang sudah terisi resmi dari SPOT otomatis terkunci; pertemuan kosong tetap dapat diisi manual), dan jadwal kuliah SIAK dengan auto-login terenkripsi DPAPI.
- **Laporan PDF**: Tersedia [Laporan Formal Produk](docs/Laporan_Formal_UPI-Hub.pdf), [Panduan ELI5](docs/Panduan_ELI5_UPI-Hub.pdf), dan [Dokumentasi STE-100](docs/Dokumentasi_STE100_UPI-Hub.pdf) di folder `docs/`.
- **Command Palette (`Ctrl+K` / `Alt+U`)**: Akses cepat ke seluruh fitur analitik dan pencarian materi.
- **Konverter PDF Lokal**: Menggabungkan gambar atau mengonversi teks/kode ke PDF langsung di aplikasi (`pdf_tools.py`).

---

## Cara Menjalankan

### 1. Requirement
- **Windows 10/11** (64-bit).
- **Python 3.10+** (`pip install -r requirements.txt` — menginstal `PySide6` & `beautifulsoup4`).
- **Visual Studio 2022 Build Tools** (workload *Desktop development with C++*) untuk kompilasi ulang `engine.exe`.

### 2. Build & Jalankan
```bat
:: 1. Install library Python
pip install -r requirements.txt

:: 2. Kompilasi engine.exe (C++17)
build.bat

:: 3. Jalankan aplikasi desktop
run.bat
```
Untuk mencoba **mode terminal C++ murni** (tanpa UI desktop):
```bat
engine.exe
```

### 3. Pengujian
```bat
python tests_py.py
python audit_engine.py
```

---

## Keamanan & Privasi Data
- Kredensial portal dienkripsi dengan **Windows DPAPI** (`CryptProtectData`) dan tidak pernah disimpan dalam bentuk teks polos.
- Seluruh analisis dan konversi PDF berjalan 100% lokal di perangkat tanpa server eksternal.
- Data akademik pengguna disimpan secara lokal di `%APPDATA%\upi-hub\data-<NIM>.json` dan **tidak masuk ke repository Git**.
