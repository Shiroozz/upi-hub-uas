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
│ • Rail navigasi bulat QPainter (Dash / SIAK / SPOT / Sync / Back / Reset / Akun)
│ • 9 tab dashboard native (Tugas, Materi, Unduhan, Absensi, IPK, Radar,
│   Graph, Optimizer, Konverter PDF)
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
| **Percabangan (`if/else`, `switch-case`)** | Konversi grade UPI (`A..E`), status kehadiran (`h/a` — Hadir / Tidak Hadir), menu CLI | `gradeIndexToPoints()`, `scoreToGrade()`, `simulasiAbsenRow()` |
| **Perulangan (`for`, `while`, `do-while`)** | Simulasi Monte Carlo `10.000x`, loop iterasi matriks 2D, `do-while` CLI | `runFullJson()`, `runInteractiveCli()` |
| **Array 1D, 2D & Multidimensi** | Skenario IPK, absensi 16 pertemuan, jadwal belajar, beban mingguan, graf materi, simulasi | `skenario[MAX_MATKUL][7]`, `absen[MAX_MATKUL][16]`, `jadwal[7][13]`, `beban2d[7][3]`, `minggu[16][MAX_MATKUL]`, `adj[MAX_MATERI][MAX_MATERI]`, `simMatrix[10000][MAX_MATKUL]` |
| **Fungsi, Prosedur & String** | Normalisasi teks pencarian, parsing TSV, JSON escaping, modularisasi hitung | `toLowerStr()`, `trimStr()`, `jsonEscape()`, `splitTab()` |
| **Rekursif** | Backtracking kombinasi IPK, Levenshtein typo search, Binary Search, Merge Sort tugas, DFS klaster graf, Fuzzy Match | `cariKombinasiRekursif()`, `levenshteinRekursif()`, `binarySearchRekursif()`, `mergeSortTugasRekursif()`, `dfsGraphRekursif()`, `fuzzyMatchRekursif()` |
| **Pointer (C++)** | Passing struct & baris array 2D tanpa mutasi, pointer swap, traversal fisika graf | `Course*`, `Tugas*`, `GraphNode*`, `swapTugas(Tugas*, Tugas*)`, `hitungMinimalUAS(Course*, ...)`, `simulasiAbsenRow(const char (*row)[16], ...)` |

---

## Fitur Utama (v1.0.2)

### Analitik Studi (C++17 Core Engine)
- **Radar Akademik, Jadwal Kuliah Hari Ini & Panduan Cepat**: Kartu **Jadwal Kuliah Hari Ini / Kelas Berikutnya** berbasis waktu lokal, ringkasan matkul/SKS/kehadiran semester, serta panduan 3 langkah + tombol **Muat Data Demo** saat aplikasi pertama kali dibuka.
- **Estimasi Peluang Lulus (10.000x Monte Carlo)**: Simulasi probabilitas kelulusan absensi per mata kuliah.
- **Knowledge Graph Materi (Interaktif & Responsif)**: Peta keterkaitan antar-materi lintas seluruh mata kuliah memakai *Adjacency Matrix 2D*, *DFS Rekursif*, dan *Force-Directed Physics* (`QPainter`), mendukung klik area kosong / klik ulang / `Esc` untuk melepas fokus serta bar filter mata kuliah responsif antara mode *windowed* dan *fullscreen*.
- **GPA & SKS Target Optimizer (Dinamis `N` + Urutan SKS + Bobot Custom)**: *Backtracking rekursif* mencari kombinasi nilai huruf (`A..E`) paling realistis dengan **batas jumlah kombinasi `N` (`1–100`) yang dapat diatur sendiri**, kolom tabel terurut otomatis dari **SKS terkecil ke terbesar**, dilengkapi **edit bobot komponen (`Absen / Tugas / UTS / UAS %`)** per mata kuliah dan kalkulator minimal skor UAS.
- **Projector IPK Berbasis IPS**: Input riwayat semester memakai **IPS (`0.00–4.00`) + SKS** dengan konversi mutu otomatis dan pembaruan proyeksi langsung tanpa kehilangan fokus ketik.
- **Arsip & Pencarian Materi Multi-Kata (Toleran Typo)**: Terintegrasi langsung di tab **Materi** — mendukung pencarian multi-kata toleran salah ketik (*Levenshtein Distance Rekursif* + *Fuzzy Match*) dengan badge **Cocok / Mendekati** serta cuplikan konteks berhighlight.
- **Prioritas Tugas, Jadwal Kuliah & Jadwal Belajar Dinamis Anti-Bentrok**: Pengurutan tugas (*Merge Sort Rekursif*), dukungan **Tugas Manual** lengkap dengan **deskripsi/catatan & link pengumpulan** (`Buka Link`) yang tetap aman saat sinkron SPOT, **Jadwal Kuliah** mandiri (pilih mata kuliah dari dropdown SPOT atau ketik manual + ruang), serta **Jadwal Belajar** mandiri dengan deteksi bentrok kuliah dan **rekomendasi slot dinamis berbasis C++ (`jadwal[7][13]`)** khusus untuk mata kuliah di *Jadwal Kuliah* yang otomatis menghindari jam kuliah maupun sesi belajar yang sudah Anda buat.
- **Tracker Kehadiran Pribadi (16 Pertemuan)**: Semua mata kuliah menampilkan lengkap 16 kotak pertemuan (`Belum / Hadir / Tidak Hadir`) terisi awal dari SPOT dan bebas diklik kapan saja (tersedia tombol *Sesuai Scan SPOT*), dengan sisa jatah tidak hadir konsisten (tidak berkurang selama `Tidak Hadir = 0`) dan warna badge berbasis persentase kehadiran.

### Portal Akademik & Utilitas
- **Integrasi Portal SIAK & SPOT + Reset Sesi & Restart Cepat**: Sinkronisasi daftar mata kuliah, tugas, materi (aman untuk sync parsial), dan data awal tracker absensi 16 pertemuan SPOT dengan auto-login terenkripsi DPAPI, **tombol `Reset` di sidebar** (dan perintah `> reset`) untuk membersihkan cookie sesi basi & memuat ulang portal saat SPOT/SIAK macet atau `404`, **tombol Restart Aplikasi** pasca-simpan akun SSO baru, serta **Global Sync Status Bar + tombol Batal** yang terlihat di semua tab.
- **Tautan Eksternal di Browser Default & Smart `Back`**: Domain internal UPI (`*.upi.edu`) tetap terbuka di panel portal agar sesi SSO tetap terjaga, sedangkan tautan eksternal (Google Drive, YouTube, Zoom, GitHub, `mailto:`/`tel:`, dll.) otomatis dibuka di **browser default sistem (Chrome/Edge)** tanpa menimpa halaman SPOT/SIAK; tombol **`Back`** otomatis melewati riwayat SSO/eksternal dan fallback ke beranda portal/dashboard.
- **Laporan PDF**: Tersedia [Laporan Formal Produk](docs/Laporan_Formal_UPI-Hub.pdf), [Panduan Penggunaan](docs/Panduan_ELI5_UPI-Hub.pdf), dan [Panduan Operasional](docs/Dokumentasi_STE100_UPI-Hub.pdf) di folder `docs/`.
- **Command Palette (`Ctrl+K` / `Alt+U`)**: Akses cepat ke seluruh fitur analitik, pencarian materi, dan reset sesi portal (`> reset`).
- **Konfirmasi Unduhan, Pilih Folder Simpan & Tab `Unduhan`**: Setiap unduhan dari SPOT/SIAK meminta konfirmasi terlebih dahulu lalu membuka dialog pilih lokasi simpan (`Save As`), dan otomatis mencatat nama berkas, path lokal, ukuran, serta sumber unduhan pada tab **Unduhan** lengkap dengan tombol *Buka File*, *Buka Folder*, dan *Buka Sumber*.
- **Reset Data Akun Fresh**: Tersedia tombol **Hapus Data Akun (Reset Fresh)** di tab Akun untuk menghapus `creds.dpapi`, database JSON lokal, dan sesi login browser agar aplikasi kembali bersih seperti baru.
- **Konverter PDF Lokal + Pratinjau Langsung (Live Preview)**: Menggabungkan gambar (berjalan di *background thread* agar UI tetap responsif) atau mengonversi teks/kode ke PDF dengan **Pratinjau Langsung (Live Preview)** lembar halaman sebelum disimpan, pilihan font **Helvetica / Courier / Times** (`8–24 pt`), dan ukuran kertas **A4 / Letter / F4** (`pdf_tools.py`).

---

## Cara Memasang & Menjalankan

### Jalur 1 — Pengguna Akhir (Installer Windows & Auto-Update, Tanpa Install Python/C++)
1. Unduh **`UPI-Hub-Setup-1.0.2.exe`** dari halaman **GitHub Releases**.
2. Jalankan installer tersebut dan ikuti langkah pemasangan hingga selesai. Jika versi UPI-Hub sebelumnya sudah terpasang, installer otomatis mendeteksi dan melakukan **pembaruan langsung (*in-place update*)** ke `v1.0.2` tanpa menghapus data akademik & kredensial lokal Anda di `%APPDATA%\upi-hub`.
   > **Catatan Windows SmartScreen:** Karena installer rilis proyek akademik ini belum menggunakan sertifikat *code-signing* berbayar, Windows mungkin menampilkan dialog *"Windows protected your PC"*. Klik **More info** lalu klik **Run anyway** untuk melanjutkan instalasi.
3. Buka **UPI-Hub** langsung dari **Start Menu** atau pintasan **Desktop**.

### Jalur 2 — Pengembang (Build dari Source Code)

#### 1. Prasyarat
- **Windows 10/11** (64-bit).
- **Python 3.10+** (`pip install -r requirements.txt` — menginstal `PySide6` & `beautifulsoup4`; **`Pillow` bersifat opsional** hanya untuk format gambar selain JPG/PNG seperti WEBP, BMP, atau GIF).
- **Visual Studio 2022 Build Tools** (workload *Desktop development with C++*) atau **MinGW `g++`** untuk mengompilasi `engine.exe`.

#### 2. Build & Jalankan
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

#### 3. Pengujian
```bat
python tests_py.py
python audit_engine.py
```

---

## Keamanan & Privasi Data
- Kredensial portal dienkripsi dengan **Windows DPAPI** (`CryptProtectData`) dan tidak pernah disimpan dalam bentuk teks polos.
- Seluruh analisis dan konversi PDF berjalan 100% lokal di perangkat tanpa server eksternal.
- Data akademik pengguna disimpan secara lokal di `%APPDATA%\upi-hub\data-<NIM>.json` dan **tidak masuk ke repository Git**.
