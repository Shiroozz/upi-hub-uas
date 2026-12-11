<p align="center">
  <img src="assets/banners/github-readme/showcase-ui-1200x400.png" alt="UPI-Hub — Asisten Akademik & Analitik Studi Mahasiswa" width="100%">
</p>

# UPI-Hub — Asisten Akademik & Analitik Studi Mahasiswa (C++17 + Python)

**UPI-Hub** adalah aplikasi desktop Windows berbasis **C++17** dan **Python 3** untuk membantu mahasiswa UPI memantau tugas, absensi, materi kuliah, proyeksi IPK, dan simulasi risiko studi secara terpadu.

> Project UAS **Pemrograman Dasar (TR200)** — dirancang menggunakan C++17 (*Core Engine* & *Win32/GDI+ Host*) dan Python 3 (*Local API Server, Parser, Storage DPAPI*).

---

## Arsitektur 3-Lapis

```text
┌─ host.exe (C++17 Win32 + GDI+ + WebView2) ──────────────────────────┐
│ • Rail navigasi bulat GDI+ (Dash / SIAK / SPOT / Sync / Back / Akun)│
│ • 3 WebView2 terisolasi (Dashboard, SIAK, SPOT) + Anti tab baru     │
│ • Global Hotkey (Alt+U) -> Command Palette                          │
│ • Tray icon, notifikasi tenggat <= 24 jam, & download handler       │
└──────────────────────────────┬──────────────────────────────────────┘
                               │ HTTP localhost (127.0.0.1:8765)
┌──────────────────────────────▼──────────────────────────────────────┐
│ server.py + engine_bridge.py (Python 3)                             │
│ • Menyajikan UI & aset lokal (/dashboard.html, /assets/*)           │
│ • Storage JSON per-user di %APPDATA%\upi-hub\data-<NIM>.json        │
│ • Enkripsi kredensial DPAPI Windows (CryptProtectData via ctypes)   │
│ • Jembatan TSV <-> JSON ke engine.exe                               │
└──────────────────────────────┬──────────────────────────────────────┘
                               │ Subprocess CLI (--json)
┌──────────────────────────────▼──────────────────────────────────────┐
│ engine.exe (C++17 Core Engine — engine.cpp)                         │
│ • GPA Target Optimizer, Estimasi Peluang Lulus (Monte Carlo),      │
│   Knowledge Graph (DFS + Physics), Pencarian Materi + Konteks,     │
│   Prioritas Tugas (Merge Sort), Kalkulator UAS, What-If Absensi    │
└─────────────────────────────────────────────────────────────────────┘
```

---

## Pemetaan Materi Pemrograman Dasar (TR200)

| Materi Kuliah | Implementasi Nyata di Kode | Lokasi |
|---|---|---|
| **Variabel, Tipe Data, Operator** | Kalkulasi bobot nilai, skor prioritas tugas, probabilitas kelulusan | `engine.cpp`, `academics.py` |
| **Percabangan (`if/else`, `switch-case`)** | Konversi grade UPI (`A..E`), status absensi (`h/s/i/a`), menu CLI, persona Wrapped | `gradeIndexToPoints()`, `scoreToGrade()`, `simulasiAbsenRow()` |
| **Perulangan (`for`, `while`, `do-while`)** | Simulasi Monte Carlo `10.000x`, loop iterasi matriks 2D, `do-while` CLI, message loop Win32 | `runFullJson()`, `runInteractiveCli()`, `wWinMain()` |
| **Array 1D, 2D & Multidimensi** | Skenario IPK, absensi 16 pertemuan, jadwal belajar, beban mingguan, graf materi, simulasi | `skenario[MAX_MATKUL][7]`, `absen[MAX_MATKUL][16]`, `jadwal[7][12]`, `beban2d[7][3]`, `minggu[16][MAX_MATKUL]`, `adj[MAX_MATERI][MAX_MATERI]`, `simMatrix[10000][MAX_MATKUL]` |
| **Fungsi, Prosedur & String** | Normalisasi teks pencarian, parsing TSV, JSON escaping, modularisasi hitung | `toLowerStr()`, `trimStr()`, `jsonEscape()`, `splitTab()` |
| **Rekursif** | Backtracking kombinasi IPK, Levenshtein typo search, Binary Search, Merge Sort tugas, DFS klaster graf, Fuzzy Match | `cariKombinasiRekursif()`, `levenshteinRekursif()`, `binarySearchRekursif()`, `mergeSortTugasRekursif()`, `dfsGraphRekursif()`, `fuzzyMatchRekursif()` |
| **Pointer (C++)** | Passing struct & baris array 2D tanpa mutasi, pointer swap, traversal fisika graf | `Course*`, `Tugas*`, `GraphNode*`, `swapTugas(Tugas*, Tugas*)`, `hitungMinimalUAS(Course*, ...)`, `simulasiAbsenRow(const char (*row)[16], ...)` |

---

## Fitur Utama

### Analitik Studi (C++17 Core Engine)
- **Radar Akademik & Ringkasan Semester**: Ringkasan matkul, SKS, arsip materi, dan statistik kehadiran semester.
- **Estimasi Peluang Lulus (10.000x Monte Carlo)**: Simulasi probabilitas kelulusan absensi per mata kuliah.
- **Knowledge Graph Materi**: Peta keterkaitan antar-materi memakai *Adjacency Matrix 2D*, *DFS Rekursif*, dan *Force-Directed Physics*.
- **GPA & SKS Target Optimizer**: *Backtracking rekursif* mencari kombinasi nilai huruf (`A..E`) paling realistis untuk mencapai target IPK.
- **Kalkulator Minimal Nilai UAS**: Hitung skor UAS minimal agar meraih nilai `A`, `AB`, atau `B` dari nilai Absen/Tugas/UTS.
- **Simulasi Aman Bolos (What-If)**: Simulasi non-destruktif dampak `+Hadir / +Izin / +Alpa` tanpa mengubah data asli.
- **Pencarian Materi Kuliah**: Pencarian materi lintas mata kuliah toleran typo (*Levenshtein Distance Rekursif*) lengkap dengan cuplikan konteks & highlight kata kunci.
- **Prioritas Tugas & Jadwal Kuliah SIAK Anti-Bentrok**: Pengurutan tugas (*Merge Sort Rekursif*), impor jadwal kuliah dari portal SIAK (`siak_parse.py`) atau input manual, dan rekomendasi slot belajar mingguan yang otomatis menghindari jam kuliah (`classBusy[7][12]`).

### Portal Akademik & Utilitas
- **Integrasi Portal SIAK & SPOT**: Sinkronisasi daftar mata kuliah, tugas, materi, absensi (pertemuan yang sudah terisi resmi dari SPOT otomatis terkunci; pertemuan kosong tetap dapat diisi manual), dan jadwal kuliah SIAK dengan auto-login terenkripsi DPAPI.
- **Laporan PDF**: Tersedia [Laporan Formal Produk](docs/Laporan_Formal_UPI-Hub.pdf), [Panduan ELI5](docs/Panduan_ELI5_UPI-Hub.pdf), dan [Dokumentasi STE-100](docs/Dokumentasi_STE100_UPI-Hub.pdf) di folder `docs/`.
- **Command Palette (`Alt+U` / `Ctrl+K`)**: Akses cepat ke seluruh fitur analitik dan pencarian materi.
- **Konverter PDF Lokal**: Menggabungkan gambar atau mengonversi teks/kode ke PDF langsung di aplikasi (`pdf_tools.py`).

---

## Cara Menjalankan

### 1. Requirement
- **Windows 10/11** (WebView2 Runtime sudah terpasang secara bawaan).
- **Python 3.10+** (`pip install -r requirements.txt` — wheel offline `beautifulsoup4` juga tersedia di `third_party/wheels/`).
- **Visual Studio 2022 Build Tools** (workload *Desktop development with C++*) untuk kompilasi ulang.

### 2. Build & Jalankan
```bat
:: 1. Kompilasi engine.exe dan host.exe
build.bat

:: 2. Jalankan aplikasi desktop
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
- Server Python hanya berjalan di `127.0.0.1:8765` dengan token sesi host di `%TEMP%\upi-hub\token.txt`.
- Data akademik pengguna disimpan secara lokal di `%APPDATA%\upi-hub\data-<NIM>.json` dan **tidak masuk ke repository Git**.

---

## Atribusi Aset
Ikon UI menggunakan set **Lucide** (lisensi ISC) yang diverifikasi secara lokal di `ui/assets/icons/` dan tercatat lengkap di [ui/assets/ATTRIBUTION.md](ui/assets/ATTRIBUTION.md).
