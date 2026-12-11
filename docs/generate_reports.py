"""Generator 3 dokumen PDF (Formal Produk, ELI5, dan STE-100 Indonesia) untuk UPI-Hub."""
import os
import subprocess

DOCS_DIR = os.path.dirname(os.path.abspath(__file__))

EDGE_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]


def find_edge() -> str:
    for p in EDGE_CANDIDATES:
        if os.path.isfile(p):
            return p
    raise FileNotFoundError("Microsoft Edge tidak ditemukan untuk render PDF.")


FORMAL_HTML = r"""<!DOCTYPE html>
<html lang="id">
<head>
<meta charset="utf-8">
<title>UPI-Hub — Asisten Akademik &amp; Analitik Studi Mahasiswa</title>
<style>
  @page { size: A4; margin: 20mm 18mm; }
  * { box-sizing: border-box; }
  body {
    font-family: 'Segoe UI', Calibri, Arial, sans-serif;
    color: #1E293B;
    font-size: 10.2pt;
    line-height: 1.56;
    margin: 0;
  }
  .doc-header {
    border-bottom: 3px solid #F05228;
    padding-bottom: 12px;
    margin-bottom: 16px;
  }
  .doc-kicker {
    display: inline-block;
    font-size: 8.5pt;
    font-weight: 700;
    letter-spacing: .06em;
    text-transform: uppercase;
    color: #D1381B;
    background: #FFF1EC;
    border: 1px solid #FAD3C8;
    padding: 3px 10px;
    border-radius: 999px;
    margin-bottom: 8px;
  }
  .doc-header h1 {
    margin: 0 0 4px;
    font-size: 19pt;
    color: #0F172A;
  }
  .doc-header p {
    margin: 0;
    font-size: 10.5pt;
    color: #475569;
  }
  h2 {
    font-size: 12.5pt;
    color: #D1381B;
    border-bottom: 1.5px solid #E2E8F0;
    padding-bottom: 4px;
    margin: 18px 0 8px;
    page-break-after: avoid;
  }
  h3 { font-size: 10.8pt; color: #0F172A; margin: 12px 0 5px; page-break-after: avoid; }
  p { margin: 0 0 8px; text-align: justify; }
  ul { margin: 4px 0 10px 18px; padding: 0; }
  li { margin-bottom: 4px; }
  code {
    font-family: Consolas, monospace;
    font-size: 9pt;
    background: #F1F5F9;
    padding: 1px 4px;
    border-radius: 3px;
    color: #0F172A;
  }
  table.data {
    width: 100%;
    border-collapse: collapse;
    margin: 8px 0 12px;
    font-size: 9.2pt;
  }
  table.data th {
    background: #0F172A;
    color: #FFFFFF;
    text-align: left;
    padding: 7px 8px;
    font-weight: 600;
  }
  table.data td {
    padding: 6px 8px;
    border: 1px solid #CBD5E1;
    vertical-align: top;
  }
  table.data tr:nth-child(even) td { background: #F8FAFC; }
  .arch-box {
    border: 1px solid #CBD5E1;
    border-radius: 8px;
    padding: 10px;
    background: #FFFFFF;
    margin: 10px 0 12px;
    text-align: center;
  }
</style>
</head>
<body>

<div class="doc-header">
  <h1>UPI-Hub — Asisten Akademik &amp; Analitik Studi Mahasiswa</h1>
  <p>Aplikasi Desktop Terpadu Berbasis C++17 dan Python 3 untuk Pengelolaan Perkuliahan Mahasiswa UPI</p>
</div>

<h2>1. Pengenalan &amp; Tujuan Sistem</h2>
<p>
  <strong>UPI-Hub</strong> adalah aplikasi desktop Windows yang menggabungkan akses portal akademik kampus (<strong>SIAK</strong> dan <strong>SPOT</strong>) dengan mesin analisis studi lokal yang cepat dan aman. Tujuan utama aplikasi ini adalah membantu mahasiswa memantau tugas aktif, menjaga persentase kehadiran di atas batas minimal program studi, merencanakan target nilai UTS/UAS dan IPK, menelusuri materi kuliah dengan cepat, serta menyusun jadwal belajar yang bebas bentrok dengan jam kelas resmi.
</p>

<h2>2. Rincian Fitur Utama</h2>
<table class="data">
  <thead>
    <tr><th style="width:27%">Modul / Fitur</th><th style="width:73%">Deskripsi Fungsional</th></tr>
  </thead>
  <tbody>
    <tr>
      <td><strong>Tugas Kuliah &amp; Pengingat Tenggat</strong></td>
      <td>Menampilkan daftar tugas terurut berdasarkan tenggat waktu terdekat, filter status (aktif, selesai, semua), pengarsipan otomatis tugas yang telah ditutup, serta notifikasi Windows tray untuk tugas baru dan tenggat ≤ 24 jam.</td>
    </tr>
    <tr>
      <td><strong>Absensi &amp; Penguncian Data SPOT</strong></td>
      <td>Menyediakan grid pertemuan per mata kuliah dengan perhitungan persentase kehadiran dan sisa jatah alpa. Pertemuan yang telah diisi secara resmi oleh dosen di SPOT (Hadir/Sakit/Izin/Alpa) dikunci otomatis agar integritas data terjaga, sedangkan pertemuan yang masih kosong dapat dicatat manual.</td>
    </tr>
    <tr>
      <td><strong>Projector IPK &amp; Target Akademik</strong></td>
      <td>Menghitung IPS semester berjalan dan IPK kumulatif sesuai skala bobot UPI (<code>A=4.0</code> hingga <code>E=0.0</code>), lengkap dengan simulasi dampak nilai per mata kuliah dan kebutuhan rata-rata bobot pada sisa SKS.</td>
    </tr>
    <tr>
      <td><strong>Radar Akademik &amp; Jadwal SIAK</strong></td>
      <td>Menampilkan ringkasan semester, estimasi peluang lulus berbasis 10.000 simulasi Monte Carlo, pengurutan prioritas tugas, serta integrasi <strong>Jadwal Kuliah</strong> (ditarik langsung dari tab SIAK atau input manual) yang terhubung ke penjadwal belajar otomatis anti-bentrok.</td>
    </tr>
    <tr>
      <td><strong>GPA Optimizer &amp; Kalkulator UAS</strong></td>
      <td>Mencari kombinasi nilai huruf paling realistis untuk mencapai target IPK tertentu, serta menghitung skor minimal UAS yang dibutuhkan untuk meraih nilai A, AB, atau B berdasarkan komponen Absen, Tugas, dan UTS.</td>
    </tr>
    <tr>
      <td><strong>Simulasi Aman Bolos (What-If)</strong></td>
      <td>Menguji skenario tambahan Hadir, Izin, atau Alpa pada pertemuan mendatang tanpa mengubah data absensi asli yang tersimpan.</td>
    </tr>
    <tr>
      <td><strong>Knowledge Graph &amp; Pencarian Materi</strong></td>
      <td>Memetakan keterkaitan antar-materi lintas mata kuliah secara visual, serta menyediakan pencarian kata kunci toleran salah ketik dengan cuplikan deskripsi dan sorotan kata kunci yang cocok.</td>
    </tr>
    <tr>
      <td><strong>Konverter PDF &amp; Command Palette</strong></td>
      <td>Menggabungkan gambar atau mengonversi teks/kode ke PDF secara lokal beserta pratinjau langsung, serta akses navigasi cepat antar-fitur melalui pintasan global <code>Alt+U</code> atau <code>Ctrl+K</code>.</td>
    </tr>
  </tbody>
</table>

<h2>3. Arsitektur Sistem &amp; Keamanan</h2>
<div class="arch-box">
  <svg width="610" height="150" viewBox="0 0 610 150" xmlns="http://www.w3.org/2000/svg">
    <rect x="8" y="10" width="180" height="128" rx="8" fill="#FFF1EC" stroke="#F05228" stroke-width="1.8"/>
    <text x="98" y="31" text-anchor="middle" font-family="Segoe UI" font-size="11.5" font-weight="700" fill="#D1381B">host.exe (C++17 Win32/GDI+)</text>
    <text x="98" y="51" text-anchor="middle" font-family="Segoe UI" font-size="9" fill="#1E293B">• Rail navigasi bulat GDI+</text>
    <text x="98" y="67" text-anchor="middle" font-family="Segoe UI" font-size="9" fill="#1E293B">• 3 WebView2 (Dash, SIAK, SPOT)</text>
    <text x="98" y="83" text-anchor="middle" font-family="Segoe UI" font-size="9" fill="#1E293B">• Global Hotkey (Alt+U) &amp; Tray</text>
    <text x="98" y="99" text-anchor="middle" font-family="Segoe UI" font-size="9" fill="#1E293B">• Sinkronisasi portal SIAK &amp; SPOT</text>
    <text x="98" y="115" text-anchor="middle" font-family="Segoe UI" font-size="9" fill="#1E293B">• Manajemen unduhan otomatis</text>

    <line x1="188" y1="74" x2="220" y2="74" stroke="#475569" stroke-width="1.8"/>
    <polygon points="220,69 230,74 220,79" fill="#475569"/>

    <rect x="230" y="10" width="175" height="128" rx="8" fill="#F0F9FF" stroke="#007CC3" stroke-width="1.8"/>
    <text x="317" y="31" text-anchor="middle" font-family="Segoe UI" font-size="11.5" font-weight="700" fill="#007CC3">server.py (Python 3)</text>
    <text x="317" y="51" text-anchor="middle" font-family="Segoe UI" font-size="9" fill="#1E293B">• HTTP Server lokal 127.0.0.1:8765</text>
    <text x="317" y="67" text-anchor="middle" font-family="Segoe UI" font-size="9" fill="#1E293B">• Parser SIAK &amp; SPOT (bs4)</text>
    <text x="317" y="83" text-anchor="middle" font-family="Segoe UI" font-size="9" fill="#1E293B">• Storage JSON (%APPDATA%)</text>
    <text x="317" y="99" text-anchor="middle" font-family="Segoe UI" font-size="9" fill="#1E293B">• Enkripsi kredensial DPAPI</text>
    <text x="317" y="115" text-anchor="middle" font-family="Segoe UI" font-size="9" fill="#1E293B">• Konverter PDF lokal &amp; Bridge</text>

    <line x1="405" y1="74" x2="437" y2="74" stroke="#475569" stroke-width="1.8"/>
    <polygon points="437,69 447,74 437,79" fill="#475569"/>

    <rect x="447" y="10" width="155" height="128" rx="8" fill="#F8FAFC" stroke="#0F172A" stroke-width="1.8"/>
    <text x="524" y="31" text-anchor="middle" font-family="Segoe UI" font-size="11.5" font-weight="700" fill="#0F172A">engine.exe (C++17)</text>
    <text x="524" y="51" text-anchor="middle" font-family="Segoe UI" font-size="9" fill="#1E293B">• Estimasi lulus (Monte Carlo)</text>
    <text x="524" y="67" text-anchor="middle" font-family="Segoe UI" font-size="9" fill="#1E293B">• Optimasi target IPK rekursif</text>
    <text x="524" y="83" text-anchor="middle" font-family="Segoe UI" font-size="9" fill="#1E293B">• Scheduler anti-bentrok kelas</text>
    <text x="524" y="99" text-anchor="middle" font-family="Segoe UI" font-size="9" fill="#1E293B">• Knowledge Graph &amp; Pencarian</text>
    <text x="524" y="115" text-anchor="middle" font-family="Segoe UI" font-size="9" fill="#1E293B">• Prioritas tugas (Merge Sort)</text>
  </svg>
</div>
<ul>
  <li><strong>Enkripsi Kredensial:</strong> NIM dan kata sandi portal dienkripsi memakai <strong>Windows DPAPI</strong> (<code>CryptProtectData</code>) sehingga hanya dapat didekripsi oleh akun Windows yang sama pada komputer yang sama.</li>
  <li><strong>Isolasi Jaringan Lokal:</strong> Server Python hanya aktif pada alamat lokal <code>127.0.0.1:8765</code> dan menggunakan token sesi acak pada <code>%TEMP%\upi-hub\token.txt</code> untuk komunikasi aman antara host dan server.</li>
</ul>

<h2>4. Persyaratan Sistem &amp; Cara Menjalankan</h2>
<ul>
  <li><strong>Sistem Operasi:</strong> Windows 10 atau Windows 11 (64-bit) dengan Microsoft Edge WebView2 Runtime (terpasang bawaan).</li>
  <li><strong>Dependensi:</strong> Python 3.10+ dengan paket <code>beautifulsoup4</code> (serta Visual Studio Build Tools C++ jika melakukan kompilasi ulang).</li>
  <li><strong>Menjalankan Aplikasi:</strong> Jalankan <code>build.bat</code> untuk mengompilasi <code>engine.exe</code> dan <code>host.exe</code>, lalu buka <code>run.bat</code> (atau klik ganda <code>host.exe</code>).</li>
</ul>

</body>
</html>
"""

ELI5_HTML = r"""<!DOCTYPE html>
<html lang="id">
<head>
<meta charset="utf-8">
<title>Panduan Pengguna - UPI-Hub</title>
<style>
  @page { size: A4; margin: 18mm 18mm; }
  * { box-sizing: border-box; }
  body {
    font-family: 'Segoe UI', system-ui, sans-serif;
    color: #1E293B;
    font-size: 10.2pt;
    line-height: 1.54;
    margin: 0;
  }
  .hero {
    background: linear-gradient(125deg, #F05228 0%, #D1381B 100%);
    color: #FFFFFF;
    padding: 18px 22px;
    border-radius: 12px;
    margin-bottom: 14px;
  }
  .hero h1 { margin: 0 0 5px; font-size: 18.5pt; }
  .hero p { margin: 0; font-size: 10.2pt; opacity: .94; }
  h2 {
    font-size: 12.5pt;
    color: #D1381B;
    margin: 14px 0 8px;
    border-left: 4px solid #F05228;
    padding-left: 10px;
    page-break-after: avoid;
  }
  .grid-3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin: 8px 0 12px; }
  .card {
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 10px;
    padding: 11px;
  }
  .card h3 { margin: 0 0 5px; font-size: 10.5pt; color: #0F172A; }
  .card p { margin: 0; font-size: 9.2pt; color: #475569; }
  .badge {
    display: inline-block;
    font-size: 8pt;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 999px;
    background: #FFF1EC;
    color: #D1381B;
    margin-bottom: 5px;
  }
  table { width: 100%; border-collapse: collapse; font-size: 9.2pt; margin: 6px 0 12px; }
  th { background: #007CC3; color: #FFFFFF; text-align: left; padding: 6px 8px; }
  td { padding: 6px 8px; border: 1px solid #E2E8F0; vertical-align: top; }
  tr:nth-child(even) td { background: #F8FAFC; }
  .faq {
    background: #F8FAFC;
    border: 1px solid #E2E8F0;
    border-left: 4px solid #007CC3;
    border-radius: 8px;
    padding: 9px 12px;
    margin-bottom: 8px;
    font-size: 9.5pt;
  }
  .faq b { color: #007CC3; }
  code {
    font-family: Consolas, monospace;
    background: #F1F5F9;
    padding: 1px 4px;
    border-radius: 4px;
    font-size: 8.8pt;
  }
</style>
</head>
<body>

<div class="hero">
  <h1>Panduan Pengguna UPI-Hub</h1>
  <p>Mengenal cara kerja asisten kuliah pribadi kamu — ringkas, santai, dan gampang dipahami!</p>
</div>

<h2>1. Bayangkan UPI-Hub Seperti Tubuh Manusia (3 Bagian)</h2>
<div class="grid-3">
  <div class="card">
    <span class="badge">OTAK HITUNG (C++)</span>
    <h3>engine.exe</h3>
    <p>Ini si ahli matematika. Semua hitungan berat (nyari kombinasi nilai IPK, simulasi 10.000x peluang lulus, jadwal belajar anti-bentrok, dan pencarian materi) diproses cepat di sini.</p>
  </div>
  <div class="card">
    <span class="badge">SEKRETARIS (Python)</span>
    <h3>server.py</h3>
    <p>Dia yang nyimpan data matkul, tugas, absensi, dan jadwal kuliah di komputer kamu, mengunci password pakai brankas Windows, lalu menyuruh Otak C++ menghitung saat dibutuhkan.</p>
  </div>
  <div class="card">
    <span class="badge">BADAN &amp; MUKA (C++)</span>
    <h3>host.exe</h3>
    <p>Ini jendela aplikasinya di Windows: ada tombol bulat rapi di sebelah kiri buat pindah antara Dashboard, SIAK, dan SPOT, plus tombol cepat <code>Alt+U</code> dan pengingat tenggat tugas.</p>
  </div>
</div>

<h2>2. Fitur Harian yang Langsung Kepakai</h2>
<table>
  <thead>
    <tr><th style="width:29%">Fitur</th><th style="width:71%">Gunanya Buat Kamu Sehari-hari</th></tr>
  </thead>
  <tbody>
    <tr><td><strong>Radar Akademik &amp; Jadwal SIAK</strong></td><td>Tarik jadwal kuliah langsung dari tab SIAK (atau isi manual), lalu sistem otomatis menyusun rekomendasi jam belajar yang <strong>nggak pernah bentrok</strong> sama jam kelasmu.</td></tr>
    <tr><td><strong>Absensi &amp; Kunci Data SPOT</strong></td><td>Pertemuan yang sudah diisi resmi dosen di SPOT otomatis terkunci supaya datamu akurat, sementara pertemuan yang masih kosong tetap bisa kamu catat manual.</td></tr>
    <tr><td><strong>Estimasi Peluang Lulus</strong></td><td>Ngecek 10.000 skenario masa depan absensimu: kelihatan matkul mana yang masih aman dan mana yang rawan kena batas minimal 75%–80%.</td></tr>
    <tr><td><strong>Prioritas Tugas</strong></td><td>Mengurutkan tugas bukan cuma dari tanggal deadline, tapi juga bobot SKS dan estimasi waktu pengerjaan—jadi langsung tahu mana yang harus dikerjakan duluan.</td></tr>
    <tr><td><strong>GPA Optimizer &amp; Target UAS</strong></td><td>Ngitung kombinasi nilai huruf paling realistis biar IPK tembus target, plus ngasih tahu <em>"UTS segini, UAS minimal harus dapat berapa biar jadi A atau AB?"</em>.</td></tr>
    <tr><td><strong>Simulasi Aman Bolos</strong></td><td>Coba-coba skenario <em>"Kalau minggu depan izin 1x dan alpa 1x, masih aman nggak?"</em> tanpa merusak data absensi aslimu.</td></tr>
    <tr><td><strong>Cari Materi + Highlight</strong></td><td>Nyari topik di puluhan materi kuliah (walau agak typo), langsung keluar cuplikan kalimatnya dengan kata kunci yang disorot kuning.</td></tr>
  </tbody>
</table>

<h2>3. FAQ (Pertanyaan yang Sering Diajukan)</h2>
<div class="faq">
  <b>Tanya: Apakah password SIAK dan SPOT saya aman di aplikasi ini?</b><br>
  <b>Jawab:</b> Aman. Password disimpan lokal di laptop kamu menggunakan enkripsi bawaan Windows (DPAPI) dan tidak pernah dikirim ke server luar mana pun.
</div>
<div class="faq">
  <b>Tanya: Kenapa ada kotak pertemuan absensi yang terkunci (ikon gembok)?</b><br>
  <b>Jawab:</b> Kotak tersebut sudah terisi status resmi dari dosen di SPOT (Hadir, Sakit, Izin, atau Alpa), sehingga dikunci agar tidak sengaja terubah. Pertemuan yang masih kosong tetap bisa diisi manual.
</div>
<div class="faq">
  <b>Tanya: Bagaimana cara agar tombol "Tarik dari SIAK" berhasil mengambil jadwal?</b><br>
  <b>Jawab:</b> Buka dulu tab bulat <b>SIAK</b> di sisi kiri, login, lalu buka halaman jadwal kuliah kamu. Setelah tabel jadwal tampil, kembali ke <b>Radar Akademik</b> dan klik <b>Tarik dari SIAK</b>.
</div>
<div class="faq">
  <b>Tanya: Apakah aplikasi masih bisa dipakai saat sedang offline?</b><br>
  <b>Jawab:</b> Bisa! Semua data terakhir tersimpan lokal, jadi hitung IPK, simulasi bolos, cari materi, dan konverter PDF tetap jalan tanpa internet.
</div>

<h2>4. Cara Menjalankan</h2>
<p>
  1. Jalankan <code>build.bat</code> sekali saja untuk mengompilasi aplikasi.<br>
  2. Buka <code>run.bat</code> (atau klik ganda <code>host.exe</code>) untuk menjalankan UPI-Hub.<br>
  3. Klik ikon <b>Akun</b> untuk menyimpan NIM &amp; password agar login SIAK/SPOT berjalan otomatis.<br>
  4. Klik <b>Sinkron SPOT</b> untuk memperbarui tugas, materi, dan absensi terbaru.
</p>

</body>
</html>
"""

STE100_HTML = r"""<!DOCTYPE html>
<html lang="id">
<head>
<meta charset="utf-8">
<title>Dokumentasi Teknis - UPI-Hub</title>
<style>
  @page { size: A4; margin: 20mm 18mm; }
  * { box-sizing: border-box; }
  body {
    font-family: 'Segoe UI', Arial, sans-serif;
    color: #0F172A;
    font-size: 10pt;
    line-height: 1.5;
    margin: 0;
  }
  .hdr {
    border-bottom: 2.5px solid #0F172A;
    padding-bottom: 10px;
    margin-bottom: 14px;
    display: flex;
    justify-content: space-between;
    align-items: flex-end;
  }
  .hdr h1 { margin: 0; font-size: 16pt; }
  .hdr .meta { font-size: 8.5pt; color: #475569; text-align: right; }
  h2 {
    font-size: 12pt;
    background: #F1F5F9;
    border-left: 4px solid #D1381B;
    padding: 5px 10px;
    margin: 14px 0 8px;
    page-break-after: avoid;
  }
  h3 { font-size: 10.5pt; color: #D1381B; margin: 10px 0 4px; page-break-after: avoid; }
  p { margin: 0 0 6px; }
  ol, ul { margin: 3px 0 8px 20px; padding: 0; }
  li { margin-bottom: 3px; }
  table { width: 100%; border-collapse: collapse; font-size: 9pt; margin: 6px 0 12px; }
  th { background: #1E293B; color: #FFFFFF; text-align: left; padding: 6px 8px; }
  td { padding: 5px 8px; border: 1px solid #CBD5E1; vertical-align: top; }
  code { font-family: Consolas, monospace; font-size: 8.8pt; background: #F1F5F9; padding: 1px 4px; border-radius: 3px; }
  .warn {
    border: 1.5px solid #D97706;
    background: #FFFBEB;
    padding: 7px 10px;
    border-radius: 6px;
    margin: 8px 0;
    font-size: 9.2pt;
  }
  .warn b { color: #B45309; }
</style>
</head>
<body>

<div class="hdr">
  <div>
    <h1>DOKUMENTASI TEKNIS UPI-HUB</h1>
  </div>
  <div class="meta">
    Sistem: UPI-Hub Desktop<br>
    Platform: Windows 10/11 (x64)
  </div>
</div>

<h2>BAGIAN 1 · INFORMASI DESKRIPTIF</h2>

<h3>1.1 Identifikasi Sistem</h3>
<p>UPI-Hub adalah aplikasi desktop Windows untuk pengelolaan data akademik mahasiswa UPI. Sistem ini menggabungkan antarmuka native C++, server HTTP lokal Python, dan mesin analisis C++.</p>

<h3>1.2 Komponen Perangkat Lunak</h3>
<table>
  <thead>
    <tr><th style="width:24%">Komponen</th><th style="width:22%">Teknologi</th><th style="width:54%">Fungsi Utama</th></tr>
  </thead>
  <tbody>
    <tr><td><code>host.exe</code></td><td>C++17, Win32, GDI+, WebView2</td><td>Menampilkan jendela utama, rail tombol bulat, dan 3 panel portal.</td></tr>
    <tr><td><code>server.py</code></td><td>Python 3, HTTP Server, DPAPI</td><td>Menyimpan data JSON, mengenkripsi kredensial, dan melayani API lokal.</td></tr>
    <tr><td><code>engine.exe</code></td><td>C++17</td><td>Menghitung optimasi IPK, simulasi kelulusan, graf materi, dan jadwal.</td></tr>
    <tr><td><code>siak_parse.py</code></td><td>Python 3, BeautifulSoup</td><td>Mengekstrak tabel jadwal kuliah dan program studi dari halaman SIAK.</td></tr>
    <tr><td><code>spot_parse.py</code></td><td>Python 3, BeautifulSoup</td><td>Mengekstrak tugas, materi, dan status kehadiran dari halaman SPOT.</td></tr>
  </tbody>
</table>

<h3>1.3 Aturan Penguncian Data &amp; Keamanan</h3>
<ul>
  <li>Server lokal hanya menerima koneksi dari alamat <code>127.0.0.1</code> pada port <code>8765</code>.</li>
  <li>Kredensial akun dienkripsi menggunakan Windows DPAPI sebelum disimpan ke disk.</li>
  <li>Status pertemuan yang berasal dari sinkronisasi SPOT berstatus terkunci dan tidak dapat diubah pengguna.</li>
  <li>Status pertemuan yang masih kosong dapat diisi dan diubah secara manual oleh pengguna.</li>
  <li>Jadwal kuliah yang masuk ke sistem otomatis memblokir slot jam belajar yang bentrok pada Radar Akademik.</li>
</ul>

<h2>BAGIAN 2 · PROSEDUR OPERASIONAL</h2>

<h3>2.1 Prosedur Kompilasi Sistem</h3>
<ol>
  <li>Pastikan Visual Studio Build Tools C++ dan Python 3 sudah terpasang pada sistem.</li>
  <li>Buka folder proyek <code>upi-hub-uas</code>.</li>
  <li>Jalankan berkas <code>build.bat</code>.</li>
  <li>Pastikan keluaran terminal menampilkan pesan <code>OK: engine.exe</code> dan <code>OK: host.exe</code>.</li>
</ol>

<h3>2.2 Prosedur Menjalankan Aplikasi</h3>
<ol>
  <li>Jalankan berkas <code>run.bat</code> atau klik ganda <code>host.exe</code>.</li>
  <li>Tunggu hingga jendela utama UPI-Hub menampilkan Dashboard Akademik.</li>
  <li>Tekan tombol pintas <code>Alt+U</code> kapan saja untuk membuka palet perintah cepat.</li>
</ol>

<h3>2.3 Prosedur Pengaturan Akun &amp; Sinkronisasi SPOT</h3>
<ol>
  <li>Klik tombol bulat <b>Akun</b> pada rail kiri atau tombol <b>Akun</b> di bilah atas.</li>
  <li>Masukkan NIM dan kata sandi portal akademik Anda.</li>
  <li>Klik tombol <b>Simpan</b>.</li>
  <li>Klik tombol <b>Sinkron SPOT</b> pada bilah atas untuk mengambil data tugas, materi, dan absensi terbaru.</li>
</ol>

<h3>2.4 Prosedur Penarikan Jadwal Kuliah dari SIAK</h3>
<ol>
  <li>Klik tombol bulat <b>SIAK</b> pada rail kiri untuk membuka portal SIAK.</li>
  <li>Masuk ke akun SIAK Anda dan buka halaman yang menampilkan tabel jadwal kuliah.</li>
  <li>Klik tombol bulat <b>Dash</b> untuk kembali ke dashboard.</li>
  <li>Buka tab <b>Radar Akademik</b> pada menu samping.</li>
  <li>Klik tombol <b>Tarik dari SIAK</b> pada kartu <b>Jadwal Kuliah</b>.</li>
  <li>Periksa daftar jadwal kuliah dan kartu <b>Rekomendasi Jadwal Belajar</b> yang bebas bentrok.</li>
</ol>

<div class="warn">
  <b>PERHATIAN:</b> Jangan mengubah atau menimpa data pertemuan yang memiliki ikon gembok. Data tersebut adalah catatan resmi dari portal SPOT.
</div>

<h3>2.5 Prosedur Pengisian Absensi Manual</h3>
<ol>
  <li>Buka tab <b>Absensi</b> pada menu samping.</li>
  <li>Pilih kartu mata kuliah yang ingin diperbarui.</li>
  <li>Klik kotak pertemuan yang belum memiliki ikon gembok untuk mengubah status dari kosong ke H, S, I, atau A.</li>
  <li>Periksa persentase kehadiran terbaru pada bilah indikator kartu.</li>
</ol>

<h3>2.6 Prosedur Pencarian Materi &amp; Highlight Konteks</h3>
<ol>
  <li>Buka tab <b>Cari Materi</b> pada menu samping.</li>
  <li>Ketik kata kunci topik atau pilih salah satu tombol kata kunci cepat.</li>
  <li>Klik tombol <b>Cari</b> atau tekan tombol <code>Enter</code>.</li>
  <li>Baca cuplikan deskripsi di bawah setiap hasil untuk melihat konteks kata kunci yang disorot.</li>
  <li>Klik judul materi untuk membuka tautan langsung pada tab <b>SPOT</b>.</li>
</ol>

<h3>2.7 Prosedur Pengujian Sistem</h3>
<ol>
  <li>Buka terminal pada folder proyek <code>upi-hub-uas</code>.</li>
  <li>Jalankan perintah <code>python tests_py.py</code> dan pastikan seluruh pengujian lulus.</li>
  <li>Jalankan perintah <code>python audit_engine.py</code> dan pastikan seluruh audit fungsional lulus.</li>
</ol>

</body>
</html>
"""


def render_pdf(edge_exe: str, html_content: str, out_pdf: str) -> None:
    tmp_html = out_pdf[:-4] + "_tmp.html"
    with open(tmp_html, "w", encoding="utf-8") as f:
        f.write(html_content)
    try:
        cmd = [
            edge_exe,
            "--headless",
            "--disable-gpu",
            "--no-pdf-header-footer",
            f"--print-to-pdf={out_pdf}",
            f"file:///{tmp_html.replace(os.sep, '/')}",
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if res.returncode != 0 or not os.path.isfile(out_pdf):
            raise RuntimeError(f"Gagal render {out_pdf}: {res.stderr}")
    finally:
        if os.path.isfile(tmp_html):
            os.remove(tmp_html)


def main():
    edge = find_edge()
    os.makedirs(DOCS_DIR, exist_ok=True)
    old_uas = os.path.join(DOCS_DIR, "Laporan_Formal_UPI-Hub_UAS.pdf")
    if os.path.isfile(old_uas):
        os.remove(old_uas)

    specs = [
        ("Laporan_Formal_UPI-Hub.pdf", FORMAL_HTML),
        ("Panduan_ELI5_UPI-Hub.pdf", ELI5_HTML),
        ("Dokumentasi_STE100_UPI-Hub.pdf", STE100_HTML),
    ]
    for fname, html in specs:
        out_path = os.path.join(DOCS_DIR, fname)
        render_pdf(edge, html, out_path)
        print("OK:", out_path, os.path.getsize(out_path), "bytes")


if __name__ == "__main__":
    main()
