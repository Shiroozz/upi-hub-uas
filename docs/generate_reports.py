"""Generator 3 dokumen PDF panduan UPI-Hub murni Python PySide6 QPdfWriter (tanpa HTML/CSS)."""
import os
import sys

from PySide6.QtCore import QMarginsF, QSizeF
from PySide6.QtGui import (
    QColor,
    QFont,
    QPageLayout,
    QPageSize,
    QPdfWriter,
    QTextBlockFormat,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
    QTextLength,
    QTextTableFormat,
)
from PySide6.QtWidgets import QApplication

DOCS_DIR = os.path.dirname(os.path.abspath(__file__))


class PdfBuilder:
    def __init__(self, accent_hex: str = "#F05228"):
        self.doc = QTextDocument()
        self.doc.setDefaultFont(QFont("Segoe UI", 10))
        self.cur = QTextCursor(self.doc)
        self.accent = QColor(accent_hex)

    def add_title(self, title: str, subtitle: str) -> None:
        bf = QTextBlockFormat()
        bf.setBottomMargin(4)
        cf = QTextCharFormat()
        cf.setFont(QFont("Segoe UI", 18, QFont.Bold))
        cf.setForeground(QColor("#0F172A"))
        self.cur.insertBlock(bf, cf)
        self.cur.insertText(title)

        bf2 = QTextBlockFormat()
        bf2.setBottomMargin(12)
        cf2 = QTextCharFormat()
        cf2.setFont(QFont("Segoe UI", 10))
        cf2.setForeground(QColor("#475569"))
        self.cur.insertBlock(bf2, cf2)
        self.cur.insertText(subtitle)

    def add_h2(self, text: str) -> None:
        bf = QTextBlockFormat()
        bf.setTopMargin(12)
        bf.setBottomMargin(4)
        cf = QTextCharFormat()
        cf.setFont(QFont("Segoe UI", 12, QFont.Bold))
        cf.setForeground(self.accent)
        self.cur.insertBlock(bf, cf)
        self.cur.insertText(text)

    def add_p(self, text: str) -> None:
        bf = QTextBlockFormat()
        bf.setBottomMargin(6)
        cf = QTextCharFormat()
        cf.setFont(QFont("Segoe UI", 10))
        cf.setForeground(QColor("#1E293B"))
        self.cur.insertBlock(bf, cf)
        self.cur.insertText(text)

    def add_bullets(self, items: list) -> None:
        for item in items:
            bf = QTextBlockFormat()
            bf.setLeftMargin(14)
            bf.setBottomMargin(3)
            cf = QTextCharFormat()
            cf.setFont(QFont("Segoe UI", 9.8))
            cf.setForeground(QColor("#1E293B"))
            self.cur.insertBlock(bf, cf)
            self.cur.insertText(f"•  {item}")

    def add_table(self, headers: list, rows: list) -> None:
        tf = QTextTableFormat()
        tf.setCellPadding(6)
        tf.setCellSpacing(0)
        tf.setBorder(0.6)
        tf.setBorderBrush(QColor("#CBD5E1"))
        tf.setWidth(QTextLength(QTextLength.PercentageLength, 100))
        if len(headers) == 2:
            tf.setColumnWidthConstraints([
                QTextLength(QTextLength.PercentageLength, 28),
                QTextLength(QTextLength.PercentageLength, 72),
            ])
        tbl = self.cur.insertTable(len(rows) + 1, len(headers), tf)

        hdr_fmt = QTextCharFormat()
        hdr_fmt.setFont(QFont("Segoe UI", 9.5, QFont.Bold))
        hdr_fmt.setForeground(QColor("#FFFFFF"))
        hdr_bg = QTextBlockFormat()
        hdr_bg.setBackground(QColor("#0F172A"))

        for c_idx, h in enumerate(headers):
            cell_cur = tbl.cellAt(0, c_idx).firstCursorPosition()
            cell_cur.setBlockFormat(hdr_bg)
            cell_cur.insertText(h, hdr_fmt)

        body_fmt = QTextCharFormat()
        body_fmt.setFont(QFont("Segoe UI", 9.2))
        body_fmt.setForeground(QColor("#1E293B"))
        for r_idx, row in enumerate(rows, start=1):
            for c_idx, val in enumerate(row):
                cell_cur = tbl.cellAt(r_idx, c_idx).firstCursorPosition()
                cell_cur.insertText(val, body_fmt)

        self.cur.movePosition(QTextCursor.End)

    def save(self, out_path: str) -> None:
        writer = QPdfWriter(out_path)
        layout = QPageLayout(
            QPageSize(QPageSize.A4),
            QPageLayout.Portrait,
            QMarginsF(16, 16, 16, 16),
            QPageLayout.Millimeter,
        )
        writer.setPageLayout(layout)
        writer.setResolution(96)
        self.doc.setPageSize(QSizeF(writer.width(), writer.height()))
        self.doc.print_(writer)


def build_formal(out_path: str) -> None:
    b = PdfBuilder("#D1381B")
    b.add_title(
        "UPI-Hub — Asisten Akademik & Analitik Studi Mahasiswa",
        "Aplikasi Desktop Native Windows (v1.0.2) Berbasis Python (PySide6) dan C++17 untuk Mahasiswa UPI",
    )
    b.add_h2("1. Pengenalan & Tujuan Sistem")
    b.add_p(
        "UPI-Hub adalah aplikasi desktop Windows yang menggabungkan akses portal akademik kampus "
        "(SIAK dan SPOT) dengan mesin analisis studi lokal yang cepat dan aman. Aplikasi ini dibangun "
        "100% menggunakan bahasa pemrograman Python (PySide6 Qt6 untuk antarmuka desktop native) dan "
        "C++17 (engine.exe untuk komputasi algoritma inti) tanpa menggunakan HTML, CSS, ataupun JavaScript."
    )
    b.add_h2("2. Rincian Fitur Utama (v1.0.2)")
    b.add_table(
        ["Modul / Fitur", "Deskripsi Fungsional"],
        [
            ["Tugas Kuliah & Tugas Manual", "Menampilkan daftar tugas terurut berdasarkan tenggat terdekat, dukungan penambahan/penghapusan tugas manual lengkap dengan deskripsi/catatan, link pengumpulan (Buka Link), & estimasi pengerjaan, pengarsipan otomatis, serta notifikasi tray <= 24 jam."],
            ["Tracker Absensi 16 Pertemuan", "Menampilkan 16 kotak pertemuan (Hadir / Tidak Hadir / Belum) yang terisi awal dari SPOT dan bebas diklik sebagai tracker pribadi (tersedia tombol Sesuai Scan SPOT), dengan sisa jatah tidak hadir konsisten dan warna badge berbasis persentase."],
            ["Projector IPK & Riwayat IPS", "Menghitung IPS dan IPK kumulatif skala UPI (A=4.0 hingga E=0.0), input riwayat semester berbasis IPS + SKS (hitung mutu otomatis), serta kebutuhan rata-rata bobot pada sisa SKS."],
            ["Radar Akademik, Jadwal Kuliah & Belajar", "Menampilkan kartu Jadwal Kuliah Hari Ini / Kelas Berikutnya, ringkasan semester, estimasi peluang lulus (10.000x Monte Carlo), prioritas tugas (Merge Sort C++), pengaturan Jadwal Kuliah (dropdown matkul SPOT/custom + ruang), serta Jadwal Belajar mandiri dengan deteksi bentrok dan rekomendasi slot dinamis C++ anti-bentrok 1-klik."],
            ["GPA Optimizer Dinamis (N) & UAS", "Mencari kombinasi nilai huruf paling realistis (backtracking rekursif) dengan batas jumlah kombinasi N (1–100) yang dapat diatur sendiri, kolom tabel terurut dari SKS terkecil, serta kalkulator minimal skor UAS dengan bobot Absen/Tugas/UTS/UAS custom."],
            ["Knowledge Graph & Materi Pintar", "Memetakan keterkaitan materi lintas seluruh mata kuliah dengan QPainter (klik area kosong/Esc untuk lepas fokus & chip matkul responsif fullscreen) serta pencarian multi-kata toleran typo (Levenshtein Distance) langsung di tab Materi dengan badge Cocok/Mendekati dan cuplikan konteks berhighlight."],
            ["Unduhan & Reset Akun Fresh", "Konfirmasi sebelum mengunduh materi dan dialog pilih folder simpan (Save As), pencatatan riwayat berkas di tab Unduhan (nama file, path lokal, sumber, Buka File/Folder/Sumber), serta tombol Hapus Data Akun (Reset Fresh) di tab Akun."],
            ["Konverter PDF & Sinkronisasi", "Mengonversi gambar (background thread) atau teks/kode ke PDF lokal lengkap dengan Pratinjau Langsung (Live Preview), pilihan font Helvetica/Courier/Times (8–24 pt) & kertas A4/Letter/F4, auto-login DPAPI, routing tautan eksternal (Google Drive, YouTube, Zoom, dll.) otomatis ke browser default (Chrome/Edge) tanpa menimpa SPOT/SIAK, Smart Back, tombol Reset sesi portal (jika macet/404), tombol Restart Aplikasi, serta bilah status sync dengan tombol Batal."],
        ],
    )
    b.add_h2("3. Arsitektur 2-Lapis & Keamanan")
    b.add_bullets([
        "Lapisan Antarmuka (app.py + ui_qt/): Widget desktop native PySide6 dengan rail navigasi bulat QPainter (Dash, SIAK, SPOT, Sync, Back, Reset, Akun), canvas Knowledge Graph interaktif, Command Palette (Ctrl+K / Alt+U), dan QWebEngineView khusus portal SIAK/SPOT.",
        "Lapisan Komputasi (engine.exe — C++17): Memproses seluruh algoritma inti (Backtracking Rekursif, Monte Carlo, Merge Sort, DFS Graf, Levenshtein Distance multi-kata, Array 2D jadwal[7][13] & absen[N][16]).",
        "Enkripsi Kredensial: NIM dan kata sandi SSO dienkripsi memakai Windows DPAPI (CryptProtectData) dan disimpan lokal di %APPDATA%\\upi-hub.",
    ])
    b.add_h2("4. Instalasi & Cara Menjalankan")
    b.add_bullets([
        "Jalur 1 — Pengguna Akhir (Installer Windows & Auto-Update): Unduh UPI-Hub-Setup-1.0.2.exe dari halaman GitHub Releases lalu jalankan installer. Jika UPI-Hub versi sebelumnya sudah terpasang, installer otomatis mendeteksi dan memperbarui aplikasi secara langsung tanpa menghapus data lokal di %APPDATA%\\upi-hub. Jika muncul peringatan Windows protected your PC (SmartScreen), klik More info lalu Run anyway.",
        "Jalur 2 — Pengembang (Dari Source Code): Siapkan Windows 10/11 (64-bit), Python 3.10+, jalankan pip install -r requirements.txt, siapkan MSVC Build Tools (atau MinGW g++), lalu jalankan build.bat diikuti run.bat.",
    ])
    b.save(out_path)


def build_eli5(out_path: str) -> None:
    b = PdfBuilder("#F05228")
    b.add_title(
        "Panduan Penggunaan UPI-Hub",
        "Mengenal cara kerja asisten kuliah pribadi Anda (v1.0.2) — ringkas, santai, dan mudah dipahami.",
    )
    b.add_h2("1. Apa Itu UPI-Hub?")
    b.add_p(
        "UPI-Hub adalah aplikasi desktop pribadi yang merapikan urusan kuliah Anda dalam satu jendela. "
        "Anda tidak perlu lagi bolak-balik membuka banyak tab browser hanya untuk mengecek tugas SPOT, "
        "menghitung jatah bolos, melihat jadwal kelas hari ini, atau menghitung proyeksi IPK."
    )
    b.add_h2("2. Fitur yang Bisa Langsung Dipakai")
    b.add_bullets([
        "Jadwal Hari Ini, Jadwal Kuliah & Jadwal Belajar: Atur Jadwal Kuliah cukup pilih matkul dari dropdown SPOT (atau ketik matkul lain) + ruang, lalu susun Jadwal Belajar Anda sendiri lengkap dengan penanda bentrok dan saran slot anti-bentrok 1-klik.",
        "Tugas SPOT & Tugas Manual: Semua tugas belum selesai diurutkan dari tenggat terdekat; Anda juga bisa menambah catatan tugas manual sendiri tanpa hilang saat sinkron SPOT.",
        "Tracker Absensi Pribadi (16 Pertemuan): Semua matkul tampil lengkap 16 kotak pertemuan—data awal otomatis ditarik dari SPOT, bebas diklik kapan saja untuk tracking pribadi (Hadir / Tidak Hadir / Belum), sisa jatah tidak hadir hanya berkurang saat ada Tidak Hadir, dan warna status murni mengikuti persentase kehadiran.",
        "Projector IPK & Kalkulator UAS: Masukkan riwayat semester cukup dengan IPS + SKS (mutu dihitung otomatis), lalu atur bobot nilai (Absen/Tugas/UTS/UAS) per matkul untuk cek minimal skor UAS.",
        "Materi Pintar & Konverter PDF: Ketik topik multi-kata langsung di tab Materi (meski typo) dengan label Cocok/Mendekati & highlight konteks, atau ubah gambar/teks ke PDF lengkap dengan Pratinjau Langsung (Live Preview) sebelum disimpan (mendukung font Times dan kertas F4).",
        "Unduhan Materi Teratur & Reset Akun Fresh: Setiap unduhan dari SPOT/SIAK selalu minta konfirmasi + pilih folder simpan, otomatis tercatat di tab Unduhan (nama file, lokasi, sumber), dan tab Akun menyediakan tombol Hapus Data Akun (Reset Fresh) untuk mengembalikan aplikasi seperti baru.",
        "Sinkronisasi, Tautan Eksternal & Reset Sesi: Auto-login DPAPI, tautan eksternal (Google Drive, YouTube, dll.) otomatis dibuka di browser default (Chrome/Edge) agar SPOT/SIAK tidak ketimpa, tombol Back pintar, Reset sesi (> reset), Restart Aplikasi, & bilah sync dengan tombol Batal.",
    ])
    b.add_h2("3. Pertanyaan Umum (FAQ)")
    b.add_bullets([
        "Apakah data login saya aman? Ya. NIM dan kata sandi dikunci memakai enkripsi Windows DPAPI di laptop Anda sendiri.",
        "Bagaimana cara membuka Command Palette? Tekan tombol Ctrl+K atau Alt+U kapan saja.",
        "Apakah harus online terus? Internet hanya dibutuhkan saat menarik data dari SPOT dan SIAK; setelah itu semua analisis berjalan offline di perangkat Anda.",
    ])
    b.add_h2("4. Cara Memasang & Menjalankan")
    b.add_bullets([
        "Pengguna Akhir (Installer Windows & Auto-Update): Unduh UPI-Hub-Setup-1.0.2.exe dari halaman GitHub Releases lalu jalankan. Jika UPI-Hub sudah terpasang sebelumnya, installer otomatis memperbarui ke v1.0.2 tanpa menghapus data lokal Anda. Bila muncul layar Windows protected your PC (SmartScreen), klik More info lalu Run anyway.",
        "Pengembang (Dari Source Code): Pastikan Python 3.10+ terpasang, jalankan pip install -r requirements.txt, siapkan MSVC Build Tools (atau MinGW g++), jalankan build.bat sekali, lalu klik dua kali run.bat.",
    ])
    b.save(out_path)


def build_ste100(out_path: str) -> None:
    b = PdfBuilder("#007CC3")
    b.add_title(
        "Panduan Operasional UPI-Hub",
        "Instruksi ringkas, jelas, dan langsung untuk mengoperasikan aplikasi UPI-Hub v1.0.2.",
    )
    b.add_h2("1. Tujuan Aplikasi")
    b.add_p(
        "Aplikasi UPI-Hub membantu mahasiswa memantau tugas, kehadiran kuliah, jadwal kelas hari ini, materi, dan proyeksi nilai. "
        "Aplikasi ini berjalan lokal pada Windows dengan antarmuka Python dan mesin hitung C++."
    )
    b.add_h2("2. Daftar Fitur Utama")
    b.add_table(
        ["Nama Fitur", "Fungsi Utama"],
        [
            ["Tugas", "Menampilkan tugas SPOT berdasarkan batas waktu terdekat serta menambah atau menghapus tugas manual."],
            ["Absensi", "Menampilkan tracker 16 pertemuan (Hadir / Tidak Hadir / Belum) terisi awal dari SPOT, bebas diedit, dengan warna status berbasis persentase."],
            ["Radar Akademik", "Menampilkan Jadwal Kuliah Hari Ini, ringkasan semester, peluang lulus, prioritas tugas, pengaturan Jadwal Kuliah (dropdown matkul/custom), serta Jadwal Belajar mandiri dengan saran slot anti-bentrok."],
            ["Projector IPK", "Menghitung IPS dan IPK dari nilai aktif serta riwayat semester berbasis input IPS dan SKS."],
            ["Optimizer & Kalkulator UAS", "Menghitung kombinasi nilai target IPK dan skor minimal UAS sesuai bobot komponen per mata kuliah."],
            ["Materi & Graf", "Menampilkan arsip materi sekaligus pencarian multi-kata toleran salah ketik (Cocok/Mendekati) dan peta hubungan antar-materi."],
            ["Unduhan", "Konfirmasi & pilih lokasi simpan saat mengunduh materi serta mencatat nama berkas, path, dan sumber unduhan."],
            ["Konverter PDF", "Mengubah gambar atau teks menjadi berkas PDF lengkap dengan Pratinjau Langsung (Live Preview) lembar halaman, font Times, dan ukuran kertas F4."],
        ],
    )
    b.add_h2("3. Prosedur Instalasi & Penggunaan")
    b.add_bullets([
        "Jalur 1 — Pengguna Akhir (Installer Windows & Auto-Update): Unduh UPI-Hub-Setup-1.0.2.exe dari GitHub Releases, jalankan installer (otomatis mendeteksi dan memperbarui instalasi lama tanpa menghapus data lokal; jika muncul SmartScreen pilih More info lalu Run anyway), kemudian buka UPI-Hub dari Start Menu atau Desktop.",
        "Jalur 2 — Pengembang (Source Code): Pasang Python 3.10+, jalankan pip install -r requirements.txt, siapkan MSVC Build Tools atau MinGW g++, jalankan build.bat, lalu buka run.bat.",
        "Langkah Operasional: Navigasi kiri terdiri dari Dash, SIAK, SPOT, Sync, Back, Reset, dan Akun. Simpan NIM & sandi SSO di tab Akun (pakai Restart Aplikasi setelah simpan) -> masuk di tab SPOT lalu tekan Sinkron SPOT (tautan eksternal seperti Google Drive otomatis dibuka di browser default Chrome/Edge; tekan Back untuk kembali, Reset jika macet/404) -> atur Jadwal Kuliah dan Jadwal Belajar di Radar Akademik -> tekan Ctrl+K/Alt+U untuk perintah cepat.",
    ])
    b.save(out_path)


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    build_formal(os.path.join(DOCS_DIR, "Laporan_Formal_UPI-Hub.pdf"))
    build_eli5(os.path.join(DOCS_DIR, "Panduan_ELI5_UPI-Hub.pdf"))
    build_ste100(os.path.join(DOCS_DIR, "Dokumentasi_STE100_UPI-Hub.pdf"))
    print("OK: 3 PDF berhasil dibuat di", DOCS_DIR)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
