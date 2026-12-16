"""Test parser & kalkulasi akademik (port dari tests/parser.rs)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import academics
import scraper
import spot_parse
import store


def test_course_id():
    assert spot_parse.course_id("https://spot.upi.edu/mhs/dashboard/2610008857") == "2610008857"
    assert spot_parse.course_id("https://spot.upi.edu/mhs") is None
    assert spot_parse.course_id("https://spot.upi.edu/mhs/dashboard/") is None


def test_topic_ids():
    html = """
      <a href="/mhs/topik/2610008857/9911">Pertemuan 1</a>
      <a href="/mhs/topik/2610008857/9912">Pertemuan 2</a>
      <a href="/mhs/topik/2610008857/9911">duplikat</a>
      <a href="/mhs/dashboard/2610008857">lain</a>
    """
    assert spot_parse.topic_ids(html, "2610008857") == ["9911", "9912"]


def test_parse_tugas_form():
    html = """
      <form data-tugas="555">
        <h4>Membuat Makalah</h4>
        <table>
          <tr><td>Waktu Pengumpulan</td><td>27-08-2026 16:30 S/D 02-09-2026 23:50</td></tr>
        </table>
      </form>
      <form data-tugas="556">
        <h4>Tugas Tanpa Tenggat</h4>
      </form>
    """
    tugas = spot_parse.parse_tugas_full(html)
    assert len(tugas) == 2
    assert tugas[0]["judul"] == "Membuat Makalah"
    assert tugas[0]["tenggat"] == "02-09-2026 23:50"
    assert tugas[0]["deadline_ts"] is not None
    assert tugas[1]["judul"] == "Tugas Tanpa Tenggat"
    assert tugas[1]["tenggat"] == "-"


def test_parse_tugas_article():
    html = """
      <h2 class="font-light">Pertemuan 8</h2>
      <article class="tgs-item is-terkirim" data-tugas="178662">
        <header><h4 class="tgs-nama">UTS</h4></header>
        <div class="tgs-waktu">
          <dl>
            <div><dt>Batas pengumpulan</dt><dd>Rab, 14 Okt 2026 · 10:20 WIB</dd></div>
          </dl>
        </div>
      </article>
      <article class="tgs-item" data-tugas="178663">
        <header><h4 class="tgs-nama">Tugas 2</h4></header>
        <div class="tgs-waktu">
          <dl>
            <div><dt>Batas pengumpulan</dt><dd>15-10-2026 23:59</dd></div>
          </dl>
        </div>
      </article>
    """
    tugas = spot_parse.parse_tugas_full(html)
    assert len(tugas) == 2
    assert tugas[0]["task_id"] == "178662"
    assert tugas[0]["judul"] == "UTS"
    assert tugas[0]["pertemuan"] == "Pertemuan 8"
    assert tugas[0]["submitted"] is True
    assert tugas[0]["deadline_ts"] is not None
    assert tugas[1]["submitted"] is False


def test_parse_materi_baru():
    html = """
      <h2 class="font-light">Pertemuan 3 — Normalisasi</h2>
      <div class="bjr-badan">
        <h4 class="bjr-nama">Slide Normalisasi</h4>
        <div class="bjr-desk">Materi tentang 1NF 2NF 3NF</div>
        <a href="/mhs/url/12345">Unduh PPT (245 KB)</a>
      </div>
    """
    materi = spot_parse.parse_materi(html)
    assert len(materi) == 1
    assert materi[0]["judul"] == "Slide Normalisasi"
    assert materi[0]["deskripsi"] == "Materi tentang 1NF 2NF 3NF"
    assert materi[0]["pertemuan"] == "Pertemuan 3"
    assert materi[0]["url"].startswith("https://spot.upi.edu/")


def test_parse_materi_lama():
    html = """
      <h4>Bab 1: Pengenalan Basis Data</h4>
      <a href="/files/bab1.pdf">Unduh DOC (245 KB)</a>
    """
    materi = spot_parse.parse_materi(html)
    assert len(materi) == 1
    assert "Bab 1" in materi[0]["judul"]
    assert materi[0]["url"].endswith("bab1.pdf")


def test_gpa():
    courses = [
        {"nama": "A", "sks": 3, "grade": "A"},
        {"nama": "B", "sks": 2, "grade": "B"},
        {"nama": "C", "sks": 3, "grade": ""},   # belum dinilai
    ]
    r = academics.compute_gpa(courses, [])
    assert r["ips"] == round((4.0 * 3 + 3.0 * 2) / 5, 2)  # 3.6
    assert r["sks_sekarang_total"] == 8
    assert r["sks_sekarang_graded"] == 5
    # IPK belum ada karena tanpa riwayat & matkul berjalan hanya sebagian?
    # compute_gpa memasukkan matkul BERGRED saja ke IPK -> 3.6 juga
    assert r["ipk"] == 3.6


def test_gpa_dengan_riwayat():
    courses = [{"nama": "X", "sks": 3, "grade": "A"}]
    history = [{"term": "2025/1", "sks": 20, "points": 68.0}]  # IPS 3.4
    r = academics.compute_gpa(courses, history)
    assert r["ipk"] == round((68 + 12) / 23, 2)  # 3.478 -> 3.48


def test_project_gpa():
    courses = [
        {"id": "c1", "nama": "M1", "sks": 3, "grade": ""},
        {"id": "c2", "nama": "M2", "sks": 3, "grade": ""},
    ]
    r = academics.project_gpa(courses, [], {"__default__": "A"})
    assert r["base"]["ipk"] == 4.0
    r2 = academics.project_gpa(courses, [], {"__default__": "C"})
    assert r2["base"]["ipk"] == 2.0
    # skenario spesifik satu matkul
    r3 = academics.project_gpa(courses, [], {"c1": "A", "__default__": "C"})
    assert r3["base"]["ipk"] == 3.0


def test_needed_average():
    courses = [{"nama": "X", "sks": 3, "grade": "A"}]
    history = [{"term": "2025/1", "sks": 20, "points": 68.0}]
    r = academics.needed_average(courses, history, 3.6, 10)
    assert r["feasible"] is True
    # butuh: (3.6*(23+10) - 80)/10 = (118.8-80)/10 = 3.88
    assert abs(r["needed_avg"] - 3.88) < 0.02


def test_attendance():
    course = {
        "nama": "Basis Data", "planned": 16, "min_pct": 75,
        "meetings": ["h", "h", "a", "s", "i", "h", "", "", "", "", "", "", "", "", "", ""],
    }
    s = academics.attendance_summary(course)
    assert s["held"] == 6
    assert s["hadir"] == 3
    assert s["tidak_hadir"] == 3 and s["alpa"] == 3
    assert s["sakit"] == 0 and s["izin"] == 0
    assert s["pct"] == 50
    assert s["danger"] is True
    # planned=16, min=75% -> butuh minimal 12 hadir (maks 4 tidak hadir); sudah tidak hadir 3 -> sisa jatah 1
    assert s["max_absent_left"] == 1
    assert s["max_alpha_left"] == 1

    # Kasus melebihi batas tidak hadir (5 tidak hadir dari 16 planned min 75%) -> sisa 0
    course_over = {
        "nama": "Fisika", "planned": 16, "min_pct": 75,
        "meetings": ["h"] + ["a"] * 5 + [""] * 10,
    }
    so = academics.attendance_summary(course_over)
    assert so["max_absent_left"] == 0 and so["max_alpha_left"] == 0


def test_attendance_aman():
    course = {
        "nama": "Kalkulus", "planned": 16, "min_pct": 75,
        "meetings": ["h"] * 10 + [""] * 6,
    }
    s = academics.attendance_summary(course)
    assert s["pct"] == 100
    assert s["danger"] is False
    assert s["max_alpha_left"] == 4  # planned=16, min=75% -> maks 4 absen, belum pernah absen -> sisa 4

    # Awal semester: 1/16 hadir (min 75%) -> tetap boleh 4 absen (selaras engine.cpp)
    early = {"nama": "Pemrograman Dasar", "planned": 16, "min_pct": 75, "meetings": ["h"] + [""] * 15}
    assert academics.attendance_summary(early)["max_alpha_left"] == 4

    # Boundary float: 11/13 = 84.615% < 85% -> harus danger=True (bukan dibulatkan jadi aman)
    border = {"nama": "Matematika Diskrit", "planned": 16, "min_pct": 85, "meetings": ["h"] * 11 + ["a"] * 2 + [""] * 3}
    sb = academics.attendance_summary(border)
    assert sb["danger"] is True, sb

    # Sisa jatah tidak hadir tidak boleh berkurang kalau tidak ada TH (0 TH -> tetap 4x untuk min 75%, 3x untuk min 80%)
    full16 = {"nama": "B. Inggris", "planned": 16, "min_pct": 75, "meetings": ["h"] * 16}
    sf16 = academics.attendance_summary(full16)
    assert sf16["max_absent_left"] == 4 and sf16["danger"] is False and sf16["warn"] is False, sf16

    short_plan = {"nama": "Pemdas", "planned": 12, "min_pct": 75, "meetings": ["h"] * 11 + [""]}
    ssp = academics.attendance_summary(short_plan)
    assert ssp["planned"] == 16 and ssp["max_absent_left"] == 4 and ssp["warn"] is False, ssp

    pai80 = {"nama": "PAI", "planned": 16, "min_pct": 80, "meetings": ["h"] * 8 + ["a"] * 2 + [""] * 6}
    spai = academics.attendance_summary(pai80)
    assert spai["pct"] == 80 and spai["danger"] is False and spai["warn"] is True and spai["max_absent_left"] == 1, spai

    fis83 = {"nama": "Fisika", "planned": 15, "min_pct": 75, "meetings": ["h"] * 10 + ["a"] * 2 + [""] * 3}
    sfis = academics.attendance_summary(fis83)
    assert sfis["planned"] == 16 and sfis["pct"] == 83 and sfis["danger"] is False and sfis["warn"] is True and sfis["max_absent_left"] == 2, sfis


def test_attendance_totals():
    courses = [
        {"nama": "A", "meetings": ["h", "h", "h"]},
        {"nama": "B", "meetings": ["h", "a"]},
    ]
    tot = academics.attendance_totals(courses)
    assert tot["held"] == 5
    assert tot["hadir"] == 4
    assert tot["pct"] == 80


def test_dashboard_payload():
    st = store.default_store("2600001")
    st["tugas"] = [{"id": "1:1", "judul": "Quiz", "done": False, "deadline_ts": 9999999999}]
    p = scraper.dashboard_payload(st, error="tes error", scraping=True)
    assert p["user"] == "2600001"
    assert p["error"] == "tes error"
    assert p["scraping"] is True
    assert len(p["tugas"]) == 1


def test_full_scrape_pipeline():
    import tempfile
    import config
    import portal_sync
    old_dir = config.DATA_DIR
    old_store_dir = store.DATA_DIR
    with tempfile.TemporaryDirectory() as tmp:
        config.DATA_DIR = tmp
        store.DATA_DIR = tmp
        try:
            sess = portal_sync.SpotSyncSession("default")
            assert config.SPOT_URL == "https://spot.upi.edu/mhs"
            r1 = sess.begin(False)
            assert r1["ok"] is True
            assert r1["next"][0]["url"] == "https://spot.upi.edu/mhs", r1["next"]
            mhs_html = (
                '<p class="profile-text">BUDI SANTOSO 2400001</p>'
                '<table><tr><td>TR200</td><td><a href="/mhs/dashboard/12345">Algoritma</a></td>'
                '<td>3</td><td>Dosen A</td><td>2026/2027</td></tr></table>'
            )
            r2 = sess.handle_mhs(mhs_html)
            assert r2["ok"] is True and len(r2["next"]) == 1
            assert r2["next"][0]["url"] == "https://spot.upi.edu/mhs/dashboard/12345", r2["next"]
            crs_html = '<a href="/mhs/topik/12345/999">Detail</a>'
            r3 = sess.handle_course("12345", "Algoritma", crs_html)
            assert r3["ok"] is True and len(r3["next"]) == 2
            assert r3["next"][0]["url"] == "https://spot.upi.edu/mhs/tugas/12345/999", r3["next"]
            assert r3["next"][1]["url"] == "https://spot.upi.edu/mhs/monitoring/12345/999", r3["next"]
            tgs_html = '<article class="tgs-item" data-tugas="77"><h4 class="tgs-nama">Tugas 1</h4></article>'
            mat_html = '<div class="bjr-badan"><h4 class="bjr-nama">Slide 1</h4><a href="/mhs/url/88">Unduh</a></div>'
            r4 = sess.handle_topic("12345", "999", tgs_html, mat_html)
            assert r4["ok"] is True
            mon_html = (
                '<div><h4>REKAP KEHADIRAN ANDA SEMESTER INI</h4>'
                '<p>80% hadir 4 dari 5 pertemuan yang sudah dipresensi</p>'
                '<div><span class="hadir">1</span><span class="hadir">2</span>'
                '<span class="hadir">3</span><span class="tidak-hadir">4</span>'
                '<span class="hadir">5</span><span class="belum">6</span></div></div>'
            )
            r4m = sess.handle_monitoring("12345", mon_html)
            assert r4m["ok"] is True
            r5 = sess.finish()
            assert r5["ok"] is True and r5["done"] is True
            st = r5["state"]
            assert st["user"] == "2400001"
            assert st["error"] is None
            assert len(st["tugas"]) == 1 and st["tugas"][0]["judul"] == "Tugas 1"
            assert len(st["materi"]) == 1 and st["materi"][0]["judul"] == "Slide 1"
            assert len(st["attendance_courses"]) == 1
            att = st["attendance_courses"][0]
            assert att["hadir"] == 4 and att["alpa"] == 1 and att["pct"] == 80
            assert att["sks"] == 3 and len(att["meetings"]) == 16
            assert att["has_spot_snapshot"] is True
        finally:
            config.DATA_DIR = old_dir
            store.DATA_DIR = old_store_dir


def test_portal_sync_siak_and_credentials():
    import tempfile
    import config
    import credentials
    import portal_sync
    old_dir = config.DATA_DIR
    old_store_dir = store.DATA_DIR
    with tempfile.TemporaryDirectory() as tmp:
        config.DATA_DIR = tmp
        store.DATA_DIR = tmp
        try:
            assert credentials.save_credentials("2400001", "rahasia123") is True
            loaded = credentials.load_credentials()
            assert loaded == {"nim": "2400001", "password": "rahasia123"}
            assert credentials.detect_initial_user() == "2400001"
            credentials.clear_credentials()
            assert credentials.load_credentials() is None

            st = store.default_store("2400001")
            st["schedule"] = [
                {"id": "old_siak", "day": "Senin", "start": "08:00", "end": "09:00", "course": "Lama", "room": "-", "source": "siak"},
                {"id": "man_1", "day": "Selasa", "start": "10:00", "end": "11:00", "course": "Belajar Mandiri", "room": "Rumah", "source": "manual"},
            ]
            html = (
                "<table><tr><th>MATA KULIAH</th><th>DOSEN</th><th>HARI</th><th>JAM</th><th>RUANGAN</th></tr>"
                "<tr><td>FISIKA</td><td>Hana Yunansah, S.Si., M.Pd.</td><td>Senin</td><td>19:00 - 21:30</td><td>Ruang 20.4B.04.002</td></tr></table>"
            )
            res = portal_sync.apply_siak_pages(st, [html], url_siak="https://student.upi.edu/perkuliahan/jadwal_kuliah")
            assert res["count"] == 1
            assert len(res["schedule"]) == 2
            assert any(x["course"] == "Belajar Mandiri" and x["source"] == "manual" for x in res["schedule"])
            assert any(x["course"] == "FISIKA" and x["room"] == "Ruang 20.4B.04.002" for x in res["schedule"])
        finally:
            config.DATA_DIR = old_dir
            store.DATA_DIR = old_store_dir


def test_parse_courses_and_monitoring():
    mhs = (
        '<p class="profile-text">MAHASISWA CONTOH 2400001</p>'
        '<table><tr><td>KU100</td><td><a href="/mhs/dashboard/2610008867">PAI</a></td>'
        '<td>2</td><td>Dr. Arif</td><td>2026/2027</td></tr></table>'
    )
    assert spot_parse.extract_student_name(mhs) == "MAHASISWA CONTOH"
    cs = spot_parse.parse_courses_mhs(mhs)
    assert len(cs) == 1 and cs[0]["kode"] == "KU100" and cs[0]["sks"] == 2
    mon_strip = (
        '<section class="mon-rekap"><ol class="mon-strip">'
        '<li><a class="mon-titik is-hadir">1</a></li>'
        '<li><a class="mon-titik is-tidak">2</a></li>'
        '<li><span class="mon-titik is-belum">3</span></li>'
        '<li><span class="mon-titik is-terkunci">4</span></li>'
        '</ol></section>'
    )
    ms = spot_parse.parse_monitoring(mon_strip)
    assert ms["meetings"] == ["h", "a", "", ""] and ms["planned"] == 4
    mon_fallback = '<div><h4>REKAP KEHADIRAN ANDA SEMESTER INI</h4><p>100% hadir 6 dari 6 pertemuan</p></div>'
    m = spot_parse.parse_monitoring(mon_fallback)
    assert m["meetings"][:6] == ["h"] * 6 and len(m["meetings"]) == 16


def test_pdf_converter():
    import struct
    import zlib
    import pdf_tools

    def _chunk(ctype: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)

    # Buat PNG 2x2 RGBA valid di memori
    ihdr = struct.pack(">IIBBBBB", 2, 2, 8, 6, 0, 0, 0)
    raw_rows = b"\x00" + (b"\xff\x00\x00\xff" * 2) + b"\x00" + (b"\x00\xff\x00\x80" * 2)
    png_bytes = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw_rows)) + _chunk(b"IEND", b"")

    pdf_bytes, pages = pdf_tools.images_to_pdf(
        [{"name": "tes.png", "bytes": png_bytes}, {"name": "tes2.png", "bytes": png_bytes}],
        page_size="a4", orientation="auto", margin="small",
    )
    assert pages == 2
    assert pdf_bytes.startswith(b"%PDF-1.4") and b"%%EOF" in pdf_bytes
    assert b"/Count 2" in pdf_bytes

    txt_pdf, tpages = pdf_tools.text_to_pdf(
        "Halo UPI!\n" + ("Baris uji panjang " * 12 + "\n") * 5,
        title="Laporan Praktikum", page_size="a4", font="courier", font_size=11,
    )
    assert tpages >= 1
    assert txt_pdf.startswith(b"%PDF-1.4") and b"%%EOF" in txt_pdf

    entry = pdf_tools.cache_put(txt_pdf, "hasil", tpages)
    assert entry["filename"] == "hasil.pdf"
    assert pdf_tools.cache_get(entry["id"])["bytes"] == txt_pdf


def test_siak_schedule_parser():
    import siak_parse
    html = """
    <div>Program Studi: Rekayasa Perangkat Lunak</div>
    <table>
      <tr><th>Hari</th><th>Jam</th><th>Kode</th><th>Mata Kuliah</th><th>Ruang</th></tr>
      <tr><td>Senin</td><td>08.00 - 10.30</td><td>TR200</td><td>Pemrograman Dasar</td><td>Lab Komputer 1</td></tr>
      <tr><td>Rabu</td><td>13:00-14:40</td><td>TR102</td><td>Matematika Diskrit</td><td>R.204</td></tr>
    </table>
    """
    parsed = siak_parse.parse_siak_schedule(html)
    assert parsed["profile"].get("prodi") == "Rekayasa Perangkat Lunak", parsed
    sch = parsed["schedule"]
    assert len(sch) == 2, sch
    assert sch[0]["day"] == "Senin" and sch[0]["start"] == "08:00" and sch[0]["end"] == "10:30"
    assert sch[0]["course"] == "Pemrograman Dasar" and sch[0]["room"] == "Lab Komputer 1"
    assert sch[1]["day"] == "Rabu" and sch[1]["start"] == "13:00" and sch[1]["end"] == "14:40"


def test_siak_two_column_schedule():
    import siak_parse
    html = """
    <table>
      <tr><th>Hari</th><th>Mulai</th><th>Selesai</th><th>Mata Kuliah</th><th>Ruang</th></tr>
      <tr><td>Selasa</td><td>07:00</td><td>09:30</td><td>Algoritma dan Struktur Data</td><td>C-301</td></tr>
    </table>
    """
    parsed = siak_parse.parse_siak_schedule(html)
    sch = parsed["schedule"]
    assert len(sch) == 1, sch
    assert sch[0]["day"] == "Selasa" and sch[0]["start"] == "07:00" and sch[0]["end"] == "09:30"
    assert sch[0]["course"] == "Algoritma dan Struktur Data" and sch[0]["room"] == "C-301"


def test_siak_jadwal_kuliah_exact_columns():
    import siak_parse
    html = """
    <table>
      <thead>
        <tr><th>MATA KULIAH</th><th>DOSEN</th><th>HARI</th><th>JAM</th><th>RUANGAN</th></tr>
      </thead>
      <tbody>
        <tr><td>PENDIDIKAN PANCASILA</td><td>Agil Nanggala, S.Pd., M.Pd.</td><td>Senin</td><td>10:20 -
12:00</td><td>Ruang Kelas/Perkuliahan 20.4B.02.006 Gedung Perkuliahan B Cibiru Lt. 2</td></tr>
        <tr><td>PENDIDIKAN AGAMA ISLAM</td><td>Dr. Arif Hidayat, S.Pd.I., M.Pd.I</td><td>Kamis</td><td>13:00 -
14:40</td><td>Ruang Kelas/Perkuliahan 20.4B.02.007 Gedung Perkuliahan B Cibiru Lt. 2</td></tr>
        <tr><td>PENDIDIKAN BAHASA INDONESIA</td><td>Dr. Kurniawati, S.Pd., M.Pd.</td><td>Senin</td><td>13:00 -
14:40</td><td>Ruang Kelas/Perkuliahan 20.4B.03.001 Gedung Perkuliahan B Cibiru Lt. 3</td></tr>
        <tr><td>KETERAMPILAN BERBAHASA INGGRIS</td><td>Winti Ananthia, M.Ed.</td><td>Kamis</td><td>15:30 -
18:00</td><td>Ruang Kelas/Perkuliahan 20.4B.04.000 Gedung Perkuliahan B Cibiru Lt. 4</td></tr>
        <tr><td>FISIKA</td><td>Hana Yunansah, S.Si., M.Pd.</td><td>Senin</td><td>19:00 -
21:30</td><td>Ruang Kelas/Perkuliahan (Ruang Kelas Besar) 20.4B.04.002 Gedung Perkuliahan B Cibiru Lt. 4</td></tr>
        <tr><td>MATEMATIKA DISKRIT</td><td>Devi Aprianti Rimadhani Agustini, S.Si., M.Si.</td><td>Senin</td><td>07:00 -
10:20</td><td>Ruang Kelas/Perkuliahan 20.4B.05.006 Gedung Perkuliahan B Cibiru Lt. 5</td></tr>
        <tr><td>PEMROGRAMAN DASAR</td><td>Muhammad Taufik Dwi Putra, S.Tr.Kom., M.T.I.</td><td>Kamis</td><td>09:30 -
13:00</td><td>Lab.Kom PGSD-PGPAUD 20.4E.02.001 Gedung Perkuliahan Baru Cibiru Lt. 2</td></tr>
      </tbody>
    </table>
    """
    parsed = siak_parse.parse_siak_schedule(html)
    sch = parsed["schedule"]
    assert len(sch) == 7, len(sch)
    assert sch[0]["course"] == "PENDIDIKAN PANCASILA"
    assert sch[0]["dosen"] == "Agil Nanggala, S.Pd., M.Pd."
    assert sch[0]["day"] == "Senin" and sch[0]["start"] == "10:20" and sch[0]["end"] == "12:00"
    assert "Ruang Kelas/Perkuliahan 20.4B.02.006" in sch[0]["room"]
    assert sch[6]["course"] == "PEMROGRAMAN DASAR"
    assert "Lab.Kom PGSD-PGPAUD" in sch[6]["room"]
    for item in sch:
        assert "S.Pd" not in item["room"] and "Dr." not in item["room"] and "M.T.I" not in item["room"], item


def test_spot_attendance_lock():
    import scraper
    st = store.default_store("locktest")
    st["courses"] = [{
        "id": "spot_12345",
        "spot_cid": "12345",
        "nama": "PEMROGRAMAN DASAR",
        "sks": 4,
        "planned": 4,
        "meetings": ["h", "i", "", ""],
        "spot_meetings": ["h", "", "", ""],
        "manual_attendance": True,
    }]
    mon_html = (
        '<section class="mon-rekap"><ol class="mon-strip">'
        '<li><a class="mon-titik is-hadir">1</a></li>'
        '<li><a class="mon-titik is-tidak">2</a></li>'
        '<li><a class="mon-titik is-hadir">3</a></li>'
        '<li><span class="mon-titik is-terkunci">4</span></li>'
        '</ol></section>'
    )
    scraper.apply_scrape(st, {"monitoring": {"12345": mon_html}}, background=False)
    c = st["courses"][0]
    # Tracker pribadi selalu 16 kotak: catatan manual user pada slot 2 dipertahankan,
    # sementara slot 3 yang masih kosong otomatis diisi dari SPOT.
    assert len(c["spot_meetings"]) == 16 and c["spot_meetings"][:4] == ["h", "a", "h", ""], c["spot_meetings"]
    assert len(c["meetings"]) == 16 and c["meetings"][:4] == ["h", "i", "h", ""], c["meetings"]


def test_engine_bridge_class_hour_rounding():
    import tempfile
    import engine_bridge
    st = store.default_store("roundtest")
    st["schedule"] = [
        {"day": "Senin", "start": "07:00", "end": "10:20", "course": "Matdis"},
        {"day": "Kamis", "start": "13:00", "end": "14:00", "course": "PAI"},
    ]
    with tempfile.NamedTemporaryFile(suffix=".tsv", delete=False) as tf:
        p = tf.name
    try:
        engine_bridge._write_tsv(st, p)
        txt = open(p, encoding="utf-8").read()
        assert "CLASS\t0\t7\t11\tMatdis" in txt, txt
        assert "CLASS\t3\t13\t14\tPAI" in txt, txt
    finally:
        if os.path.exists(p):
            os.remove(p)


def test_spot_sync_preserves_materi_on_empty_sync():
    import tempfile
    import config
    import portal_sync
    old_dir = config.DATA_DIR
    old_store_dir = store.DATA_DIR
    with tempfile.TemporaryDirectory() as tmp:
        config.DATA_DIR = tmp
        store.DATA_DIR = tmp
        try:
            st = store.default_store("2400001")
            st["materi"] = [{"judul": "Slide Rekursif", "url": "https://spot.upi.edu/mhs/url/1", "course": "PD"}]
            store.save(st)
            sess = portal_sync.SpotSyncSession("2400001")
            assert sess.begin(background=False)["ok"] is True
            # Simulasikan sync gagal/parsial tanpa topik yang terambil
            res = sess.finish()
            assert res["ok"] is True
            reloaded = store.load("2400001")
            assert len(reloaded["materi"]) == 1 and reloaded["materi"][0]["judul"] == "Slide Rekursif"
        finally:
            config.DATA_DIR = old_dir
            store.DATA_DIR = old_store_dir


def test_portal_sync_dump_rotation():
    import tempfile
    import portal_sync
    old_dump = portal_sync.DUMP_DIR
    old_max = portal_sync.MAX_DUMP_FILES
    old_env = os.environ.get("UPIHUB_DEBUG_DUMP")
    with tempfile.TemporaryDirectory() as tmp:
        portal_sync.DUMP_DIR = tmp
        portal_sync.MAX_DUMP_FILES = 5
        os.environ["UPIHUB_DEBUG_DUMP"] = "1"
        try:
            for i in range(9):
                portal_sync._dump_html(f"f{i}.html", f"<p>{i}</p>")
            files = os.listdir(tmp)
            assert 1 <= len(files) <= 5, files
        finally:
            portal_sync.DUMP_DIR = old_dump
            portal_sync.MAX_DUMP_FILES = old_max
            if old_env is None:
                os.environ.pop("UPIHUB_DEBUG_DUMP", None)
            else:
                os.environ["UPIHUB_DEBUG_DUMP"] = old_env


def test_portal_sync_dump_disabled_by_default():
    import tempfile
    import portal_sync
    old_dump = portal_sync.DUMP_DIR
    old_env = os.environ.get("UPIHUB_DEBUG_DUMP")
    with tempfile.TemporaryDirectory() as tmp:
        portal_sync.DUMP_DIR = tmp
        try:
            os.environ.pop("UPIHUB_DEBUG_DUMP", None)
            portal_sync._dump_html("secret.html", "<html>NIM 2400001</html>")
            assert os.listdir(tmp) == [], f"Dump seharusnya mati default, ditemukan: {os.listdir(tmp)}"

            os.environ["UPIHUB_DEBUG_DUMP"] = "0"
            portal_sync._dump_html("secret2.html", "<html>NIM 2400001</html>")
            assert os.listdir(tmp) == [], f"Dump seharusnya mati saat UPIHUB_DEBUG_DUMP=0: {os.listdir(tmp)}"

            os.environ["UPIHUB_DEBUG_DUMP"] = "1"
            portal_sync._dump_html("debug.html", "<html>debug ok</html>")
            assert os.listdir(tmp) == ["debug.html"], os.listdir(tmp)
        finally:
            portal_sync.DUMP_DIR = old_dump
            if old_env is None:
                os.environ.pop("UPIHUB_DEBUG_DUMP", None)
            else:
                os.environ["UPIHUB_DEBUG_DUMP"] = old_env


def test_config_find_resource():
    import tempfile
    import config

    assert config.APP_VERSION == "1.0.2"
    cfg_path = config.find_resource("config.py")
    assert os.path.isfile(cfg_path) and os.path.basename(cfg_path) == "config.py", cfg_path

    # Simulasi mode PyInstaller (sys.frozen & sys._MEIPASS)
    had_frozen = hasattr(sys, "frozen")
    old_frozen = getattr(sys, "frozen", False)
    had_meipass = hasattr(sys, "_MEIPASS")
    old_meipass = getattr(sys, "_MEIPASS", None)
    with tempfile.TemporaryDirectory() as tmp:
        sentinel = os.path.join(tmp, "bundle_test.dat")
        with open(sentinel, "w", encoding="utf-8") as f:
            f.write("ok")
        try:
            sys.frozen = True
            sys._MEIPASS = tmp
            resolved = config.find_resource("bundle_test.dat")
            assert os.path.normcase(resolved) == os.path.normcase(sentinel), resolved
        finally:
            if had_frozen:
                sys.frozen = old_frozen
            else:
                delattr(sys, "frozen")
            if had_meipass:
                sys._MEIPASS = old_meipass
            else:
                delattr(sys, "_MEIPASS")


def test_sso_host_whitelist():
    from ui_qt.portal_panel import PortalPanel, is_sso_login_url

    assert is_sso_login_url("https://sso.upi.edu/cas/login") is True
    assert is_sso_login_url("https://SSO.UPI.EDU/login?service=https://spot.upi.edu") is True
    assert is_sso_login_url("https://periksa.upi.edu/realms/upi/protocol/openid-connect/auth") is True
    assert PortalPanel.is_sso_login_url("https://sso.upi.edu/") is True

    # Domain asing dengan path/query keycloak/realms/cas/login HARUS ditolak
    assert is_sso_login_url("https://evil.example/realms/keycloak") is False
    assert is_sso_login_url("https://evil.example/cas/login?next=https://sso.upi.edu") is False
    assert is_sso_login_url("https://sso.upi.edu.evil.example/cas/login") is False
    assert is_sso_login_url("https://spot.upi.edu/mhs/dashboard/123") is False
    assert is_sso_login_url("javascript:alert(1)") is False
    assert is_sso_login_url("") is False


def test_siak_host_check_and_no_whatif_tab():
    import inspect
    from app import MainWindow
    from ui_qt.portal_panel import PortalPanel
    from ui_qt.widgets import CommandPaletteDialog

    # 1. fetch_siak_jadwal harus cek hostname ketat (bukan substring keycloak / /cas/login)
    src = inspect.getsource(PortalPanel.fetch_siak_jadwal)
    assert "hostname.toLowerCase()" in src, src
    assert "sso.upi.edu" in src and "periksa.upi.edu" in src, src
    assert "keycloak" not in src.lower() and "/cas/login" not in src.lower(), src

    # 2. Tab Simulasi Absen (whatif) & Cari Materi (explorer) sudah dihapus; tab Unduhan tersedia di dashboard & Command Palette
    tab_keys = [k for k, _ in MainWindow.TABS]
    assert "whatif" not in tab_keys and "explorer" not in tab_keys and "unduhan" in tab_keys, tab_keys
    assert len(MainWindow.TABS) == 9, MainWindow.TABS
    cmd_keys = [k for k, _, _ in CommandPaletteDialog.COMMANDS]
    assert "whatif" not in cmd_keys and "explorer" not in cmd_keys and "unduhan" in cmd_keys, cmd_keys


def test_qt_ui_regressions_and_pdf_table_width():
    import subprocess
    repo_dir = os.path.dirname(os.path.abspath(__file__))
    code = f"""
import os, sys
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, {repo_dir!r})
from PySide6.QtGui import QTextLength
from PySide6.QtWidgets import QApplication, QCheckBox, QGridLayout, QPushButton
from docs.generate_reports import PdfBuilder
from ui_qt.sidebar import NavRail
from ui_qt.views_main import AbsensiView, TugasView

app = QApplication(sys.argv)

# 1. PDF table width must be 100% percentage (not 100px fixed)
b = PdfBuilder()
b.add_table(["Kolom A", "Kolom B"], [["Isi 1", "Isi 2"]])
root = b.doc.rootFrame()
tables = [f for f in root.childFrames() if hasattr(f, "format") and hasattr(f.format(), "width")]
assert tables, "No table created"
w = tables[0].format().width()
assert w.type() == QTextLength.PercentageLength and w.rawValue() == 100, (w.type(), w.rawValue())

# 2. TugasView checkbox toggle must mark task done=True in PySide6
st = {{
    "tugas": [{{"id": "1:1", "judul": "Tugas Uji", "course": "PD", "done": False, "status": "belum"}}],
    "courses": [{{
        "id": "spot_1", "nama": "PD", "sks": 3, "planned": 4, "min_pct": 75,
        "meetings": ["h", "", "", ""], "spot_meetings": ["h", "", "", ""],
    }}],
}}
tv = TugasView(lambda: st, lambda d: None)
tv.refresh()
cbs = tv.findChildren(QCheckBox)
assert len(cbs) == 1
cbs[0].setChecked(True)
assert st["tugas"][0]["done"] is True, st["tugas"][0]

# 3. AbsensiView tracker pribadi selalu 16 kotak, semua bebas diklik (tanpa kunci), & memakai QGridLayout
av = AbsensiView(lambda: st, lambda d: None)
av.refresh()
slot_btns = [btn for btn in av.findChildren(QPushButton) if "\\n" in btn.text()]
assert len(slot_btns) == 16, len(slot_btns)
assert all(b.isEnabled() for b in slot_btns), "Semua kotak pertemuan harus bebas diklik"
assert len(av.findChildren(QGridLayout)) >= 1, "AbsensiView should use QGridLayout"

# 4. NavRail fits all 7 buttons cleanly at compact height 450px
rail = NavRail()
rail.resize(78, 450)
_, _, items = rail._compute_layout()
assert len(items) == 7
assert items[-1][2] + items[-1][3] + 16 <= 450, items[-1]
print("QT REGRESSION OK")
"""
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0 and "QT REGRESSION OK" in proc.stdout, (proc.stdout, proc.stderr)


def test_main_window_minimum_width_responsive():
    import subprocess
    repo_dir = os.path.dirname(os.path.abspath(__file__))
    code = f"""
import os, sys
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, {repo_dir!r})
from PySide6 import QtWebEngineWidgets
from PySide6.QtWidgets import QApplication
import app as upi_app
from ui_qt.theme import apply_app_theme

qa = QApplication(sys.argv)
apply_app_theme(qa)
win = upi_app.MainWindow()
msh = win.minimumSizeHint()
assert msh.width() <= 1100, f"MainWindow minimumSizeHint width terlalu lebar: {{msh.width()}}"
assert msh.height() <= 710, f"MainWindow minimumSizeHint height terlalu tinggi: {{msh.height()}}"

# _sync_warn tidak boleh terhapus ketika engine.exe selesai sukses
win._set_sync_warning("Peringatan sync SPOT uji")
win._on_engine_done({{"ok": True, "wrapped": {{}}, "doomsday": {{"courses": []}}}}, "")
assert "Peringatan sync SPOT uji" in win.err_banner.text(), win.err_banner.text()
assert win.err_banner.isHidden() is False

# Concurrent _active_syncs menjaga sync_bar tampil hingga kedua sync selesai
win._set_sync_bar(True, "Menyinkronkan SPOT...", mode="spot")
win._set_sync_bar(True, "Menarik SIAK...", mode="siak")
assert win.sync_bar.isHidden() is False and win._active_syncs == {{"spot", "siak"}}
win._set_sync_bar(False, mode="spot")
assert win.sync_bar.isHidden() is False and win._active_syncs == {{"siak"}}
win._set_sync_bar(False, mode="siak")
assert win.sync_bar.isHidden() is True and not win._active_syncs

win._set_sync_bar(True, "Menyinkronkan...", mode="spot")
assert win.sync_bar.isHidden() is False
win._cancel_active_sync()
assert win.sync_bar.isHidden() is True

win._quitting = True
win._stop_background_workers()
qa.processEvents()
print(f"RESPONSIVE OK {{msh.width()}}x{{msh.height()}}")
"""
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0 and "RESPONSIVE OK" in proc.stdout, (proc.stdout, proc.stderr)
    assert "Release of profile requested" not in proc.stderr, proc.stderr


def test_paket2_ui_regressions():
    """Regresi UI Paket 2: TugasView manual, IpkView IPS->Mutu & fokus tabel, RadarView jadwal hari ini & empty '-', OptimizerView bobot custom, GraphView >6 matkul, PdfView F4."""
    import subprocess
    repo_dir = os.path.dirname(os.path.abspath(__file__))
    code = f"""
import os, sys
from datetime import datetime
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, {repo_dir!r})
from PySide6.QtWidgets import QApplication, QLabel, QPushButton
from ui_qt.views_main import IpkView, TugasView
from ui_qt.views_analytics import GraphView, OptimizerView, RadarView
from ui_qt.views_tools import PdfView

qa = QApplication(sys.argv)

# 1. TugasView: tambah & hapus tugas manual
st = {{
    "profile": {{"nama": "", "prodi": "", "target_ipk": 3.5, "history": []}},
    "courses": [{{"id": "c1", "nama": "Pemrograman Dasar", "sks": 4, "grade": "A", "planned": 16, "min_pct": 75, "meetings": ["h"]*4, "komponen": [90, 80, 75, 0], "bobot": [10, 25, 30, 35]}}],
    "schedule": [],
    "tugas": [],
    "materi": [],
}}
tv = TugasView(lambda: st, lambda d: None)
tv.refresh()
assert tv._normalize_manual_url("javascript:alert(1)") == ("", False)
assert tv._normalize_manual_url("drive.google.com/file/d/abc") == ("https://drive.google.com/file/d/abc", True)
tv.inp_m_judul.setText("Review Bab 4")
tv.inp_m_desc.setText("Upload PDF ringkasan ke folder kelompok")
tv.inp_m_url.setText("drive.google.com/drive/folders/xyz")
tv._add_manual_task()
assert len(st["tugas"]) == 1 and st["tugas"][0]["source"] == "manual", st["tugas"]
assert st["tugas"][0]["deskripsi"] == "Upload PDF ringkasan ke folder kelompok"
assert st["tugas"][0]["url"] == "https://drive.google.com/drive/folders/xyz"
tv.refresh()
tv_lbls = " ".join(lbl.text() for lbl in tv.list_host.findChildren(QLabel))
assert "Upload PDF ringkasan ke folder kelompok" in tv_lbls, tv_lbls
tv_btns = [b.text() for b in tv.list_host.findChildren(QPushButton)]
assert "Buka Link" in tv_btns, tv_btns
tid_manual = st["tugas"][0]["id"]
tv._delete_manual_task(tid_manual)
assert len(st["tugas"]) == 0

# 2. IpkView: IPS -> Mutu otomatis, target live update, & in-place cell widget preservation (tidak hilang fokus)
iv = IpkView(lambda: st, lambda d: None)
iv.refresh()
iv.h_term.setText("2025/1")
iv.h_sks.setValue(20)
iv.h_ips.setValue(3.40)
iv._add_history()
assert len(st["profile"]["history"]) == 1
assert st["profile"]["history"][0]["points"] == 68.0, st["profile"]["history"]

sp_before = iv.tbl.cellWidget(0, 1)
cb_before = iv.tbl.cellWidget(0, 2)
iv._update_course("c1", sks=3)
iv.refresh()
assert iv.tbl.cellWidget(0, 1) is sp_before, "SpinBox seharusnya tidak dihancurkan saat refresh in-place"
assert iv.tbl.cellWidget(0, 2) is cb_before, "ComboBox seharusnya tidak dihancurkan saat refresh in-place"

# 3. RadarView: empty state jujur ('-') & Jadwal Hari Ini langsung dari store tanpa engine
empty_st = {{"profile": {{}}, "courses": [], "schedule": [], "tugas": [], "materi": []}}
rv_empty = RadarView(lambda: empty_st, lambda d: None)
rv_empty.refresh_local()
assert rv_empty.guide_card.isHidden() is False
assert rv_empty.s_att.lbl_val.text() == "-", rv_empty.s_att.lbl_val.text()
assert "-" in rv_empty.lbl_overall_pass.text(), rv_empty.lbl_overall_pass.text()

rv_empty.update_data({{"wrapped": {{"total_courses": 0}}, "doomsday": {{"overall_pass_pct": 100, "courses": []}}}})
assert rv_empty.s_att.lbl_val.text() == "-"
assert "-" in rv_empty.lbl_overall_pass.text()

sched_st = {{
    "profile": {{}},
    "courses": [{{"id": "c1", "nama": "Algoritma", "sks": 3, "meetings": []}}],
    "schedule": [
        {{"id": "s1", "day": "Senin", "start": "08:00", "end": "10:00", "course": "Algoritma", "room": "Lab 1", "source": "siak"}},
        {{"id": "s2", "day": "Senin", "start": "13:00", "end": "15:00", "course": "Basis Data", "room": "R.204", "source": "manual"}},
    ],
    "tugas": [],
    "materi": [],
}}
rv_sched = RadarView(lambda: sched_st, lambda d: None)
rv_sched.refresh_today_schedule(now=datetime(2026, 4, 6, 9, 0))  # Senin 09:00
today_texts = " ".join(lbl.text() for lbl in rv_sched.today_card.findChildren(QLabel))
assert "Algoritma" in today_texts and "Sedang Berlangsung" in today_texts and "Kelas Berikutnya" in today_texts, today_texts

# Hari Sabtu (tanpa kelas) & Minggu (weekday==6) tidak boleh crash IndexError
rv_sched.refresh_today_schedule(now=datetime(2026, 4, 11, 10, 0))  # Sabtu
sat_texts = " ".join(lbl.text() for lbl in rv_sched.today_card.findChildren(QLabel))
assert "Sabtu" in sat_texts and "Senin" in sat_texts, sat_texts
rv_sched.refresh_today_schedule(now=datetime(2026, 4, 12, 10, 0))  # Minggu
sun_texts = " ".join(lbl.text() for lbl in rv_sched.today_card.findChildren(QLabel))
assert "Minggu" in sun_texts and "Senin" in sun_texts, sun_texts

# Jadwal Minggu di _render_schedule_list tampil di grup MINGGU (bukan Senin)
sched_st["schedule"].append({{"id": "s_sun", "day": "Minggu", "start": "10:00", "end": "12:00", "course": "Praktikum Ekstra", "room": "Online", "source": "manual"}})
rv_sched.refresh_local()
sched_labels = [lbl.text() for lbl in rv_sched.sched_card.findChildren(QLabel)]
assert "MINGGU" in sched_labels, sched_labels

# 4. OptimizerView: simpan bobot custom, aman dengan komponen pendek/kosong, bobot 0% fallback, pertahankan komponen[3]
ov = OptimizerView(lambda: st, lambda d: None)
ov.update_data({{"gpa_combos": [], "grade_breakdown": []}})
st["courses"][0]["komponen"] = []
ov._sync_selected_course_komponen()
assert ov.sp_abs.value() == 90 and ov.sp_tgs.value() == 80 and ov.sp_uts.value() == 75
st["courses"][0]["komponen"] = [85, 80, 75, 88.0]
ov._sync_selected_course_komponen()
assert ov.sp_abs.value() == 85 and ov.sp_tgs.value() == 80 and ov.sp_uts.value() == 75
ov.sp_w_abs.setValue(15)
ov.sp_w_tgs.setValue(25)
ov.sp_w_uts.setValue(30)
ov.sp_w_uas.setValue(30)
ov._run_grade_breakdown()
assert st["courses"][0]["bobot"] == [15.0, 25.0, 30.0, 30.0], st["courses"][0]
assert st["courses"][0]["komponen"][3] == 88.0, st["courses"][0]["komponen"]
for sp_w in (ov.sp_w_abs, ov.sp_w_tgs, ov.sp_w_uts, ov.sp_w_uas):
    sp_w.setValue(0)
ov._run_grade_breakdown()
assert st["courses"][0]["bobot"] == [10.0, 25.0, 30.0, 35.0], st["courses"][0]
assert ov.lbl_gb_empty.isHidden() is False

ov_empty = OptimizerView(lambda: empty_st, lambda d: None)
ov_empty._run_optimizer()
assert ov_empty.lbl_opt_empty.isHidden() is False and "Belum ada mata kuliah" in ov_empty.lbl_opt_empty.text()

# 5. GraphView: semua matkul > 6 tampil (tidak dipotong [:6]) & reset filter basi
gv = GraphView()
nodes_8 = [{{"id": i, "label": f"M{{i}}", "course": f"Matkul {{i}}", "x": 0.5, "y": 0.5}} for i in range(8)]
gv.update_data({{"knowledge_graph": {{"nodes": nodes_8, "edges": [], "components": 1}}}})
chips = [b.text() for b in gv.chip_scroll.findChildren(QPushButton)]
assert len(chips) == 9, chips  # Semua + 8 matkul
gv._set_filter("Matkul 7")
assert gv._filter == "Matkul 7"
gv.update_data({{"knowledge_graph": {{"nodes": nodes_8[:2], "edges": [], "components": 1}}}})
assert gv._filter == "ALL", gv._filter

# 6. PdfView: F4 ada di dropdown, font times tersedia, & shutdown() cancel worker bersih
pv = PdfView()
img_sizes = [pv.cb_img_size.itemText(i) for i in range(pv.cb_img_size.count())]
assert "f4" in img_sizes, img_sizes
txt_fonts = [pv.cb_txt_font.itemText(i) for i in range(pv.cb_txt_font.count())]
assert "times" in txt_fonts and pv.sp_txt_size.maximum() == 24
from ui_qt.views_tools import _PdfImageWorker
w_cancel = _PdfImageWorker([], "unused.pdf", "a4", "auto", "small")
emitted = []
w_cancel.finished.connect(lambda *a: emitted.append(a))
pv._img_worker = w_cancel
pv.shutdown()
assert pv._closing is True and w_cancel._cancelled is True
w_cancel.run()
assert emitted == [], emitted
tv.shutdown()
iv.shutdown()
rv_empty.shutdown()
rv_sched.shutdown()
print("PAKET2 UI REGRESSIONS OK")
"""
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0 and "PAKET2 UI REGRESSIONS OK" in proc.stdout, (proc.stdout, proc.stderr)


def test_spot_parse_edge_cases_paket2():
    # 1. Form layout lama tanpa ':' tidak boleh crash ValueError
    html_no_colon = """
      <form data-tugas="901">
        <h4>Tugas Tanggal Saja</h4>
        <table>
          <tr><td>Batas Waktu</td><td>27-08-2026</td></tr>
        </table>
      </form>
      <form data-tugas="902">
        <h4>Tugas Strip</h4>
        <table>
          <tr><td>Batas Waktu</td><td>-</td></tr>
        </table>
      </form>
    """
    tugas = spot_parse.parse_tugas_full(html_no_colon)
    assert len(tugas) == 2
    assert tugas[0]["judul"] == "Tugas Tanggal Saja"
    assert tugas[1]["judul"] == "Tugas Strip"

    # 2. Tenggat format Indonesia dengan detik (HH:MM:SS WIB)
    html_sec = """
      <article class="tgs-item" data-tugas="903">
        <header><h4 class="tgs-nama">UTS Dengan Detik</h4></header>
        <div class="tgs-waktu">
          <dl><div><dt>Batas pengumpulan</dt><dd>Rab, 14 Okt 2026 · 10:20:00 WIB</dd></div></dl>
        </div>
      </article>
    """
    t_sec = spot_parse.parse_tugas_full(html_sec)
    assert len(t_sec) == 1 and t_sec[0]["deadline_ts"] is not None, t_sec

    # 3. topic_ids membersihkan ?query dan #hash
    html_q = """
      <a href="/mhs/topik/12345/9911?tab=tugas#atas">P1</a>
      <a href="/mhs/topik/12345/9912#bawah">P2</a>
      <a href="/mhs/topik/12345/9911?ref=dup">P1 dup</a>
    """
    assert spot_parse.topic_ids(html_q, "12345") == ["9911", "9912"]

    # 4. Form layout lama dengan tanggal Indonesia + jam HH:MM tidak boleh terpotong di ':'
    html_id_colon = """
      <form data-tugas="904">
        <h4>Tugas Format Indonesia</h4>
        <table>
          <tr><td>Batas Waktu</td><td>Rab, 14 Okt 2026 · 10:20 WIB</td></tr>
        </table>
      </form>
    """
    t_id = spot_parse.parse_tugas_full(html_id_colon)
    assert len(t_id) == 1
    assert t_id[0]["deadline_ts"] is not None, t_id
    assert "14 Okt 2026" in t_id[0]["tenggat"] and t_id[0]["tenggat"] != "20 WIB", t_id


def test_portal_sync_partial_materi_manual_tasks_and_migration():
    import tempfile
    import config
    import portal_sync

    old_dir = config.DATA_DIR
    old_store_dir = store.DATA_DIR
    with tempfile.TemporaryDirectory() as tmp:
        config.DATA_DIR = tmp
        store.DATA_DIR = tmp
        try:
            # Siapkan data lokal di user "default" sebelum login pertama
            st_def = store.default_store("default")
            st_def["schedule"] = [
                {"id": "man_s1", "day": "Rabu", "start": "09:00", "end": "11:00", "course": "Belajar Mandiri", "room": "Perpus", "source": "manual"}
            ]
            st_def["tugas"] = [
                {"id": "man_t1", "judul": "Tugas Manual Lokal", "course": "Umum", "done": False, "source": "manual"}
            ]
            st_def["profile"]["history"] = [{"term": "2024/1", "sks": 20, "points": 72.0}]
            st_def["courses"] = [
                {"id": "spot_111", "spot_cid": "111", "nama": "Algoritma", "sks": 3, "bobot": [15.0, 25.0, 30.0, 30.0], "meetings": []},
                {"id": "spot_222", "spot_cid": "222", "nama": "Basis Data", "sks": 3, "bobot": [10.0, 25.0, 30.0, 35.0], "meetings": []},
            ]
            st_def["materi"] = [
                {"cid": "111", "course": "Algoritma", "judul": "Slide Lama Alg", "url": "https://spot.upi.edu/mhs/url/1"},
                {"cid": "222", "course": "Basis Data", "judul": "Slide Basis Data Lama", "url": "https://spot.upi.edu/mhs/url/2"},
            ]
            store.save(st_def)

            # Sync #1: migrasi default -> NIM baru 2400099 dengan 2 matkul (111 & 222)
            mhs_html = (
                '<p class="profile-text">MAHASISWA BARU 2400099</p>'
                '<table>'
                '<tr><td>TR101</td><td><a href="/mhs/dashboard/111">Algoritma</a></td><td>3</td><td>Dosen A</td><td>2026/2027</td></tr>'
                '<tr><td>TR102</td><td><a href="/mhs/dashboard/222">Basis Data</a></td><td>3</td><td>Dosen B</td><td>2026/2027</td></tr>'
                '</table>'
            )
            sess1 = portal_sync.SpotSyncSession("default")
            assert sess1.begin(background=False)["ok"] is True
            assert sess1.handle_mhs(mhs_html)["ok"] is True
            assert sess1.handle_course("111", "Algoritma", '<a href="/mhs/topik/111/501">P1</a>')["ok"] is True
            assert sess1.handle_course("222", "Basis Data", '<a href="/mhs/topik/222/601">P1</a>')["ok"] is True
            assert sess1.handle_topic(
                "111", "501",
                '<article class="tgs-item" data-tugas="1"><h4 class="tgs-nama">T1</h4></article>',
                '<div class="bjr-badan"><h4 class="bjr-nama">Slide Lama Alg</h4><a href="/mhs/url/11">Unduh</a></div>',
            )["ok"] is True
            assert sess1.handle_topic(
                "222", "601",
                '<article class="tgs-item" data-tugas="2"><h4 class="tgs-nama">T2</h4></article>',
                '<div class="bjr-badan"><h4 class="bjr-nama">Slide Basis Data Lama</h4><a href="/mhs/url/22">Unduh</a></div>',
            )["ok"] is True
            assert sess1.finish()["ok"] is True

            migrated = store.load("2400099")
            # Migrasi default -> NIM membawa jadwal manual, tugas manual, riwayat IPK, dan custom bobot
            assert any(s.get("id") == "man_s1" for s in migrated["schedule"]), migrated["schedule"]
            assert any(t.get("id") == "man_t1" and t.get("source") == "manual" for t in migrated["tugas"]), migrated["tugas"]
            assert len(migrated["profile"]["history"]) == 1 and migrated["profile"]["history"][0]["points"] == 72.0
            c111_pre = next(c for c in migrated["courses"] if c.get("spot_cid") == "111" or c.get("id") == "spot_111")
            assert c111_pre.get("bobot") == [15.0, 25.0, 30.0, 30.0], c111_pre

            # Sync #2 (parsial): hanya matkul 111 berhasil ditarik materinya; matkul 222 gagal/tidak terambil
            sess2 = portal_sync.SpotSyncSession("2400099")
            assert sess2.begin(background=False)["ok"] is True
            assert sess2.handle_mhs(mhs_html)["ok"] is True
            assert sess2.handle_course("111", "Algoritma", '<a href="/mhs/topik/111/501">P1</a>')["ok"] is True
            mat_new = '<div class="bjr-badan"><h4 class="bjr-nama">Slide Baru Alg</h4><a href="/mhs/url/99">Unduh</a></div>'
            assert sess2.handle_topic(
                "111", "501",
                '<article class="tgs-item" data-tugas="1"><h4 class="tgs-nama">T1</h4></article>',
                mat_new,
            )["ok"] is True
            assert sess2.finish()["ok"] is True

            after = store.load("2400099")
            juduls = [m.get("judul") for m in after["materi"]]
            assert "Slide Baru Alg" in juduls and "Slide Basis Data Lama" in juduls, juduls
            assert "Slide Lama Alg" not in juduls, juduls
            assert any(t.get("id") == "man_t1" and t.get("source") == "manual" for t in after["tugas"]), after["tugas"]
            c111 = next(c for c in after["courses"] if c.get("spot_cid") == "111" or c.get("id") == "spot_111")
            assert c111.get("bobot") == [15.0, 25.0, 30.0, 30.0], c111
        finally:
            config.DATA_DIR = old_dir
            store.DATA_DIR = old_store_dir


def test_pdf_tools_paket2_times_24pt_tabs_f4():
    import pdf_tools

    long_title = "Laporan Tugas Besar Algoritma Pemrograman Dasar Universitas Pendidikan Indonesia " * 2
    body = "Baris pembuka\n\t\tdef rekursif(n):\n\t\t\treturn 1 if n <= 1 else n * rekursif(n - 1)\n"
    pdf_bytes, pages = pdf_tools.text_to_pdf(
        body,
        title=long_title,
        page_size="f4",
        font="times",
        font_size=24,
    )
    assert pages >= 1
    assert pdf_bytes.startswith(b"%PDF-1.4") and b"%%EOF" in pdf_bytes
    assert b"/Times-Roman" in pdf_bytes
    assert b"/F1 24 Tf" in pdf_bytes
    assert b"609.45" in pdf_bytes and b"935.43" in pdf_bytes


def test_store_build_demo_state_and_engine_integration():
    from datetime import datetime
    import json
    import re
    import config
    import engine_bridge

    days_7 = ("Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu")
    demo = store.build_demo_state("demo_user")
    courses = demo.get("courses") or []
    assert len(courses) >= 5
    assert all(len(c.get("bobot") or []) == 4 for c in courses)
    # Matkul demo harus matkul UPI asli (tidak ada matkul fiktif) & semua grade valid KHS UPI
    course_names_low = [str(c.get("nama") or "").lower() for c in courses]
    assert all("basis data" not in nm for nm in course_names_low), course_names_low
    for c in courses:
        g = str(c.get("grade") or "").strip().upper()
        assert g == "" or g in config.GRADES, f"Grade tidak valid KHS UPI: {g!r} pada {c.get('nama')}"
        for m in c.get("meetings") or []:
            assert str(m or "").lower() in ("", "h", "a"), f"Status kehadiran demo tidak valid (harus Hadir/Tidak Hadir): {m!r}"
    assert len(demo.get("materi") or []) >= 10
    assert any(t.get("source") == "manual" for t in (demo.get("tugas") or []))
    assert len((demo.get("profile") or {}).get("history") or []) >= 1
    today_name = days_7[datetime.now().weekday() % 7]
    assert any(s.get("day") == today_name for s in (demo.get("schedule") or [])), demo.get("schedule")

    # Verifikasi bebas PII generik tanpa literal PII di source test
    assert (demo.get("profile") or {}).get("nama") == "Mahasiswa Contoh"
    raw = json.dumps(demo)
    safe_dummy_nims = {"2400001", "2600001", "2400099"}
    found_nims = set(re.findall(r"\b2[0-9]{6}\b", raw))
    assert found_nims <= safe_dummy_nims, f"NIM tak dikenal di demo state: {found_nims}"

    lab = engine_bridge.run_engine(demo, "algortima rekursif")
    assert lab.get("ok") is True, lab
    assert len((lab.get("knowledge_graph") or {}).get("nodes") or []) >= 10
    assert len(lab.get("materi_search") or []) >= 1, lab.get("materi_search")


def test_paket3_docs_config_and_mutex():
    import re
    import subprocess
    import config

    # 1. config.py bersih dari konstanta HTTP server lama, pakai DUMP_DIR & APP_VERSION 1.0.2
    assert config.APP_VERSION == "1.0.2"
    assert hasattr(config, "DUMP_DIR") and isinstance(config.DUMP_DIR, str) and len(config.DUMP_DIR) > 0
    for dead_const in ("HOST", "PORT", "TOKEN_FILE"):
        assert not hasattr(config, dead_const), f"Konstanta mati {dead_const} masih ada di config.py"

    # 2. 3 PDF resmi ada dan valid %PDF-1.4
    repo_dir = os.path.dirname(os.path.abspath(__file__))
    docs_dir = os.path.join(repo_dir, "docs")
    for pdf_name in (
        "Laporan_Formal_UPI-Hub.pdf",
        "Panduan_ELI5_UPI-Hub.pdf",
        "Dokumentasi_STE100_UPI-Hub.pdf",
    ):
        p = os.path.join(docs_dir, pdf_name)
        assert os.path.isfile(p), f"PDF tidak ditemukan: {p}"
        with open(p, "rb") as f:
            head = f.read(16)
        assert head.startswith(b"%PDF-1.4"), f"Header PDF tidak valid untuk {pdf_name}: {head!r}"

    # 3. docs/generate_reports.py memuat jalur installer v1.0.2 + SmartScreen & bebas label meta terlarang
    gen_path = os.path.join(docs_dir, "generate_reports.py")
    gen_src = open(gen_path, encoding="utf-8").read()
    assert "UPI-Hub-Setup-1.0.2.exe" in gen_src
    assert "smartscreen" in gen_src.lower()
    for forbidden in ("Standar Penulisan Terkendali", "Gaya ASD-STE100", "Bahasa Sederhana (ELI5)"):
        assert forbidden not in gen_src, f"Label meta terlarang ditemukan di generate_reports.py: {forbidden}"

    # 4. README.md & CONTRIBUTING.md bebas NIM pribadi (hanya boleh dummy aman bila ada)
    safe_dummy_nims = {"2400001", "2600001", "2400099"}
    for doc_name in ("README.md", "CONTRIBUTING.md"):
        doc_path = os.path.join(repo_dir, doc_name)
        if os.path.isfile(doc_path):
            txt = open(doc_path, encoding="utf-8").read()
            found_nims = set(re.findall(r"\b2[0-9]{6}\b", txt))
            assert found_nims <= safe_dummy_nims, f"NIM tak dikenal di {doc_name}: {found_nims}"

    # 5. Windows AppMutex, WM_QUERYENDSESSION, & WM_ENDSESSION(wParam=0) reset _quitting
    code = f"""
import ctypes, os, sys
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, {repo_dir!r})
from PySide6 import QtWebEngineWidgets
from PySide6.QtWidgets import QApplication
import app as upi_app

h1, already1 = upi_app.acquire_app_mutex("UPIHubAppMutex_Test")
assert h1 is not None and already1 is False, (h1, already1)
h2, already2 = upi_app.acquire_app_mutex("UPIHubAppMutex_Test")
assert h2 is not None and already2 is True, (h2, already2)
upi_app.release_app_mutex(h2)
upi_app.release_app_mutex(h1)
h3, already3 = upi_app.acquire_app_mutex("UPIHubAppMutex_Test")
assert h3 is not None and already3 is False, (h3, already3)
upi_app.release_app_mutex(h3)

qa = QApplication(sys.argv)
win = upi_app.MainWindow()
assert win._quitting is False
if sys.platform == "win32":
    import ctypes.wintypes as wt
    msg = wt.MSG()
    msg.message = upi_app._WM_QUERYENDSESSION
    handled, res = win.nativeEvent(b"windows_generic_MSG", ctypes.addressof(msg))
    assert handled is True and res == 1 and win._quitting is True, (handled, res, win._quitting)
    msg_cancel = wt.MSG()
    msg_cancel.message = upi_app._WM_ENDSESSION
    msg_cancel.wParam = 0
    handled2, res2 = win.nativeEvent(b"windows_generic_MSG", ctypes.addressof(msg_cancel))
    assert handled2 is True and res2 == 0 and win._quitting is False, (handled2, res2, win._quitting)
win._quitting = True
win._stop_background_workers()
qa.processEvents()
print("MUTEX AND ENDSESSION OK")
"""
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0 and "MUTEX AND ENDSESSION OK" in proc.stdout, (proc.stdout, proc.stderr)
    assert "Release of profile requested" not in proc.stderr, proc.stderr


def test_demo_cleanup_and_per_topic_partial_materi():
    import tempfile
    import config
    import portal_sync

    old_dir = config.DATA_DIR
    old_store_dir = store.DATA_DIR
    with tempfile.TemporaryDirectory() as tmp:
        config.DATA_DIR = tmp
        store.DATA_DIR = tmp
        try:
            # 1. Demo state harus dibersihkan penuh saat sync SPOT & SIAK real berhasil
            demo = store.build_demo_state("2400088")
            store.save(demo)

            # SIAK real menghapus jadwal demo
            siak_html = (
                "<table><tr><th>MATA KULIAH</th><th>DOSEN</th><th>HARI</th><th>JAM</th><th>RUANGAN</th></tr>"
                "<tr><td>PEMROGRAMAN DASAR</td><td>Dosen A</td><td>Senin</td><td>08:00 - 10:00</td><td>Lab 1</td></tr></table>"
            )
            st_loaded = store.load("2400088")
            res_siak = portal_sync.apply_siak_pages(st_loaded, [siak_html], "https://student.upi.edu/perkuliahan/jadwal_kuliah")
            assert res_siak["count"] == 1
            assert not any(x.get("demo") or x.get("source") == "demo" for x in res_siak["schedule"]), res_siak["schedule"]

            # SPOT real membersihkan semua sisa item demo & is_demo
            mhs_html = (
                '<p class="profile-text">MAHASISWA NYATA 2400088</p>'
                '<table><tr><td>TR200</td><td><a href="/mhs/dashboard/333">Pemrograman Dasar</a></td>'
                '<td>4</td><td>Dosen A</td><td>2026/2027</td></tr></table>'
            )
            sess1 = portal_sync.SpotSyncSession("2400088")
            assert sess1.begin(background=False)["ok"] is True
            assert sess1.handle_mhs(mhs_html)["ok"] is True
            assert sess1.handle_course("333", "Pemrograman Dasar", '<a href="/mhs/topik/333/701">P1</a><a href="/mhs/topik/333/702">P2</a>')["ok"] is True
            assert sess1.handle_topic(
                "333", "701",
                '<article class="tgs-item" data-tugas="1"><h4 class="tgs-nama">T1</h4></article>',
                '<div class="bjr-badan"><h4 class="bjr-nama">Materi P1 Lama</h4><a href="/mhs/url/701">Unduh</a></div>',
            )["ok"] is True
            assert sess1.handle_topic(
                "333", "702",
                '<article class="tgs-item" data-tugas="2"><h4 class="tgs-nama">T2</h4></article>',
                '<div class="bjr-badan"><h4 class="bjr-nama">Materi P2 Tetap</h4><a href="/mhs/url/702">Unduh</a></div>',
            )["ok"] is True
            assert sess1.finish()["ok"] is True

            clean = store.load("2400088")
            assert not clean.get("is_demo"), clean.get("is_demo")
            assert not any(c.get("demo") for c in clean["courses"]), clean["courses"]
            assert not any(t.get("demo") for t in clean["tugas"]), clean["tugas"]
            assert not any(m.get("demo") for m in clean["materi"]), clean["materi"]
            assert not any(h.get("demo") for h in clean["profile"]["history"]), clean["profile"]["history"]

            # 2. Sinkron parsial per (cid, tid): hanya 333|701 di-fetch ulang -> 333|702 tetap aman
            sess2 = portal_sync.SpotSyncSession("2400088")
            assert sess2.begin(background=False)["ok"] is True
            assert sess2.handle_mhs(mhs_html)["ok"] is True
            assert sess2.handle_course("333", "Pemrograman Dasar", '<a href="/mhs/topik/333/701">P1</a><a href="/mhs/topik/333/702">P2</a>')["ok"] is True
            assert sess2.handle_topic(
                "333", "701",
                '<article class="tgs-item" data-tugas="1"><h4 class="tgs-nama">T1</h4></article>',
                '<div class="bjr-badan"><h4 class="bjr-nama">Materi P1 Baru</h4><a href="/mhs/url/701b">Unduh</a></div>',
            )["ok"] is True
            assert sess2.finish()["ok"] is True

            after_p = store.load("2400088")
            juduls = [m.get("judul") for m in after_p["materi"]]
            assert "Materi P1 Baru" in juduls and "Materi P2 Tetap" in juduls, juduls
            assert "Materi P1 Lama" not in juduls, juduls
        finally:
            config.DATA_DIR = old_dir
            store.DATA_DIR = old_store_dir


def test_portal_panel_shutdown_during_active_fetch():
    """Regresi: shutdown() di tengah fetch aktif tidak boleh memicu AttributeError atau profile warning."""
    import subprocess
    repo_dir = os.path.dirname(os.path.abspath(__file__))
    code = f"""
import os, sys
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, {repo_dir!r})
from PySide6 import QtWebEngineWidgets
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from ui_qt.portal_panel import PortalPanel

qa = QApplication(sys.argv)
panel = PortalPanel("about:blank")
errors = []

def _excepthook(exc_type, exc_val, exc_tb):
    errors.append(f"{{exc_type.__name__}}: {{exc_val}}")
sys.excepthook = _excepthook

def on_loaded(ok):
    stub = "window.fetch = function() {{ return new Promise(function() {{}}); }};"
    def after_stub(_):
        panel.fetch_url_in_session("https://spot.upi.edu/mhs", lambda html: None, timeout_ms=10000)
        def do_shutdown():
            panel.shutdown()
            PortalPanel.shutdown_profile()
            assert len(panel._active_timers) == 0, panel._active_timers
            QTimer.singleShot(250, qa.quit)
        QTimer.singleShot(80, do_shutdown)
    if panel.page_obj is not None:
        panel.page_obj.runJavaScript(stub, after_stub)

panel.view.loadFinished.connect(on_loaded)
QTimer.singleShot(5000, qa.quit)
rc = qa.exec()
assert rc == 0, rc
assert not errors, errors
print("SHUTDOWN MID FETCH OK")
"""
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0 and "SHUTDOWN MID FETCH OK" in proc.stdout, (proc.stdout, proc.stderr)
    assert "AttributeError" not in proc.stderr, proc.stderr
    assert "Release of profile requested" not in proc.stderr, proc.stderr


def test_portal_fetch_waits_past_js_null_pending():
    """Regresi: di PySide6, JS null -> Python '' (bukan None); fetch tidak boleh batal di 40ms pertama."""
    import subprocess
    repo_dir = os.path.dirname(os.path.abspath(__file__))
    code = f"""
import os, sys
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, {repo_dir!r})
from PySide6 import QtWebEngineWidgets
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from ui_qt.portal_panel import PortalPanel

app = QApplication(sys.argv)
panel = PortalPanel("about:blank")
got = {{"html": None}}

def on_loaded(ok):
    # Override window.fetch di halaman about:blank agar merespons setelah 250ms (> interval poll 40ms)
    stub = '''
    window.fetch = function(url, opts) {{
      return new Promise(function(resolve) {{
        setTimeout(function() {{
          resolve({{
            ok: true,
            status: 200,
            text: function() {{ return Promise.resolve('<html><body>DASHBOARD_SPOT_OK</body></html>'); }}
          }});
        }}, 250);
      }});
    }};
    '''
    def start_fetch(_):
        def done(html):
            got["html"] = html
            panel.shutdown()
            PortalPanel.shutdown_profile()
            app.quit()
        panel.fetch_url_in_session("https://spot.upi.edu/mhs", done, timeout_ms=3000)
    panel.page_obj.runJavaScript(stub, start_fetch)

panel.view.loadFinished.connect(on_loaded)
QTimer.singleShot(5000, app.quit)
app.exec()
assert got["html"] and "DASHBOARD_SPOT_OK" in got["html"], f"Expected HTML, got {{got['html']!r}}"
print("FETCH WAIT OK")
"""
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0 and "FETCH WAIT OK" in proc.stdout, (proc.stdout, proc.stderr)
    assert "Release of profile requested" not in proc.stderr, proc.stderr


def test_ui_ux_theme_scrollbars_and_tables():
    """Regresi UI/UX: QSS hover kontras, scrollbar Fusion standar, tabel Optimizer/IPK, pixel TabPill/ChipBtn/QCheckBox, & anti-cascade transparent."""
    import glob
    import re
    import subprocess

    repo_dir = os.path.dirname(os.path.abspath(__file__))

    # 0. Cek statis: tidak ada container setStyleSheet("background:transparent;") tanpa selector
    unscoped_re = re.compile(r'setStyleSheet\(\s*["\']\s*background(?:-color)?\s*:\s*transparent\s*;?\s*["\']\s*\)')
    py_targets = [os.path.join(repo_dir, "app.py")] + sorted(glob.glob(os.path.join(repo_dir, "ui_qt", "*.py")))
    for fpath in py_targets:
        src = open(fpath, encoding="utf-8").read()
        assert not unscoped_re.search(src), f"Unscoped setStyleSheet('background:transparent;') ditemukan di {fpath}"

    code = f"""
import os, re, sys
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, {repo_dir!r})
from PySide6 import QtWebEngineWidgets
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QCheckBox, QHeaderView, QPushButton
import app as upi_app
from ui_qt.theme import apply_app_theme
from ui_qt.views_analytics import GraphView, OptimizerView
from ui_qt.views_main import IpkView

qa = QApplication(sys.argv)
apply_app_theme(qa)
qss = qa.styleSheet()

def _count_rgb(img, target_rgb, tol=8):
    tr, tg, tb = target_rgb
    cnt = 0
    for y in range(img.height()):
        for x in range(img.width()):
            c = img.pixelColor(x, y)
            if abs(c.red() - tr) <= tol and abs(c.green() - tg) <= tol and abs(c.blue() - tb) <= tol:
                cnt += 1
    return cnt

# 1. QSS hover kontras tinggi (tidak putih-di-atas-putih) & input hover
m_tab = re.search(r'QPushButton#TabPill\\[active="true"\\]:hover\\s*\\{{([^}}]+)\\}}', qss)
assert m_tab and re.search(r'color\\s*:\\s*#FFFFFF', m_tab.group(1), re.I), f"TabPill active:hover hilang color #FFFFFF: {{m_tab}}"
m_chip = re.search(r'QPushButton#ChipBtn\\[active="true"\\]:hover\\s*\\{{([^}}]+)\\}}', qss)
assert m_chip and re.search(r'color\\s*:\\s*#FFFFFF', m_chip.group(1), re.I), f"ChipBtn active:hover hilang color #FFFFFF: {{m_chip}}"
assert "QLineEdit:hover" in qss, "QLineEdit:hover tidak ditemukan di QSS"

# 2. _HorizontalTabScroll & GraphView.chip_scroll memakai scrollbar standar Fusion (bukan 5px flat)
tab_scroll = upi_app._HorizontalTabScroll()
assert "QScrollBar" not in tab_scroll.styleSheet(), tab_scroll.styleSheet()
gv = GraphView()
assert "QScrollBar" not in gv.chip_scroll.styleSheet(), gv.chip_scroll.styleSheet()

# 2b. Render pixel nyata GraphView ChipBtn[active="true"] -> biru #007CC3 (bukan transparan/putih)
gv.resize(900, 500)
gv.update_data({{"knowledge_graph": {{"nodes": [{{"id": 0, "label": "Loop", "course": "PD", "x": 0.5, "y": 0.5}}], "edges": [], "components": 1}}}})
qa.processEvents()
active_chips = [b for b in gv.chip_scroll.findChildren(QPushButton) if b.property("active")]
assert active_chips, "Chip aktif GraphView tidak ditemukan"
chip_img = active_chips[0].grab().toImage()
chip_blue = _count_rgb(chip_img, (0, 124, 195), tol=10)
assert chip_blue >= 150, f"ChipBtn[active='true'] gagal render biru #007CC3 (blue_px={{chip_blue}})"

# 2c. Render pixel nyata QCheckBox unchecked (border #94A3B8) & checked (biru #007CC3 + centang putih)
cb_off = QCheckBox("")
cb_off.setChecked(False)
cb_off.resize(24, 24)
img_off = cb_off.grab().toImage()
border_px = _count_rgb(img_off, (148, 163, 184), tol=18)
assert border_px >= 16, f"QCheckBox unchecked kurang kontras border #94A3B8 (px={{border_px}})"

cb_on = QCheckBox("")
cb_on.setChecked(True)
cb_on.resize(24, 24)
img_on = cb_on.grab().toImage()
checked_blue = _count_rgb(img_on, (0, 124, 195), tol=12)
assert checked_blue >= 80, f"QCheckBox checked gagal render biru #007CC3 (px={{checked_blue}})"

# 2d. Render pixel nyata TabPill[active="true"] di dalam MainWindow/TabHost -> oranye #F05228
win = upi_app.MainWindow()
try:
    win.resize(1280, 720)
    qa.processEvents()
    active_tabs = [b for b in win.tab_btns.values() if b.property("active")]
    assert active_tabs, "TabPill aktif MainWindow tidak ditemukan"
    tab_img = active_tabs[0].grab().toImage()
    tab_orange = _count_rgb(tab_img, (240, 82, 40), tol=10)
    assert tab_orange >= 400, f"TabPill[active='true'] gagal render oranye #F05228 (orange_px={{tab_orange}})"
finally:
    win._quitting = True
    win._stop_background_workers()
    qa.processEvents()

# 3. Semua tabel OptimizerView & IpkView memiliki minimumHeight >= 240 dan header tidak terpotong
courses = [
    {{"id": f"c{{i}}", "nama": nm, "sks": 3, "grade": "A", "planned": 16, "min_pct": 75,
      "meetings": ["h"]*6, "komponen": [90, 85, 80, 0], "bobot": [10, 25, 30, 35]}}
    for i, nm in enumerate([
        "PENDIDIKAN BAHASA INDONESIA",
        "PENDIDIKAN PANCASILA",
        "KETERAMPILAN BERBAHASA INGGRIS",
        "MATEMATIKA DISKRIT",
        "PEMROGRAMAN DASAR",
        "PENDIDIKAN AGAMA ISLAM",
        "FISIKA",
    ])
]
st = {{"profile": {{"nama": "Mahasiswa Contoh", "prodi": "RPL", "target_ipk": 3.7, "history": []}},
      "courses": courses, "schedule": [], "tugas": [], "materi": []}}

ov = OptimizerView(lambda: st, lambda d: None)
combos = [
    {{"projected_ipk": 3.80, "grades": [{{"nama": c["nama"], "grade": "A"}} for c in courses]}}
    for _ in range(5)
]
gb = [
    {{"nama": c["nama"], "min_uas_a": 80.0, "min_uas_ab": 65.0, "min_uas_b": 50.0}}
    for c in courses
]
ov.update_data({{"gpa_combos": combos, "grade_breakdown": gb}})

assert ov.tbl_scenarios.minimumHeight() >= 240, ov.tbl_scenarios.minimumHeight()
assert ov.tbl_scenarios.horizontalHeader().sectionResizeMode(2) != QHeaderView.Stretch
for col in range(2, ov.tbl_scenarios.columnCount()):
    assert ov.tbl_scenarios.columnWidth(col) >= 140, (col, ov.tbl_scenarios.columnWidth(col))

assert ov.tbl_breakdown.minimumHeight() >= 240, ov.tbl_breakdown.minimumHeight()
assert ov.tbl_breakdown.horizontalHeader().minimumSectionSize() >= 130, ov.tbl_breakdown.horizontalHeader().minimumSectionSize()
for col in range(1, 4):
    assert ov.tbl_breakdown.horizontalHeaderItem(col).text().startswith("Min UAS"), ov.tbl_breakdown.horizontalHeaderItem(col).text()

iv = IpkView(lambda: st, lambda d: None)
iv.refresh()
assert iv.tbl_courses.minimumHeight() >= 240, iv.tbl_courses.minimumHeight()
assert iv.tbl_courses.columnWidth(1) >= 96 and iv.tbl_courses.columnWidth(2) >= 128, (
    iv.tbl_courses.columnWidth(1), iv.tbl_courses.columnWidth(2)
)
assert iv.tbl_courses.horizontalHeaderItem(2).text() == "Nilai (A..E)"
print(f"THEME SCROLLBARS TABLES OK orange={{tab_orange}} chip_blue={{chip_blue}} cb_border={{border_px}} cb_blue={{checked_blue}}")
"""
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0 and "THEME SCROLLBARS TABLES OK" in proc.stdout, (proc.stdout, proc.stderr)
    assert "Release of profile requested" not in proc.stderr, proc.stderr


def test_pdf_live_preview_settings_restart_and_mainwindow_bounds():
    """Regresi UI/UX: Live Preview PDF (Gambar & Teks), SettingsView (&&, toggled, restart banner), dan MainWindow <= 1100x700."""
    import subprocess
    repo_dir = os.path.dirname(os.path.abspath(__file__))
    code = f"""
import os, struct, sys, tempfile, zlib
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, {repo_dir!r})
from PySide6 import QtWebEngineWidgets
from PySide6.QtWidgets import QApplication
import app as upi_app
import config, store
from ui_qt.theme import apply_app_theme
from ui_qt.views_tools import PdfView, SettingsView

qa = QApplication(sys.argv)
apply_app_theme(qa)

def _chunk(ctype, data):
    return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)

ihdr = struct.pack(">IIBBBBB", 6, 4, 8, 6, 0, 0, 0)
rows = (b"\\x00" + b"\\x20\\x80\\xe0\\xff" * 6) * 4
png_bytes = b"\\x89PNG\\r\\n\\x1a\\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(rows)) + _chunk(b"IEND", b"")

with tempfile.TemporaryDirectory() as td:
    # 1. PdfView Live Preview (Gambar & Teks)
    pv = PdfView()
    pv.resize(920, 560)
    p1 = os.path.join(td, "hal1.png")
    p2 = os.path.join(td, "hal2.png")
    open(p1, "wb").write(png_bytes)
    open(p2, "wb").write(png_bytes)

    pv._image_paths = [p1, p2]
    pv._refresh_image_list(0)
    assert pv.img_preview_canvas.has_image_pixmap() is True
    assert "Pratinjau Halaman 1 / 2" in pv.lbl_img_preview_info.text(), pv.lbl_img_preview_info.text()
    assert pv.lbl_img_page.text() == "Hal 1 / 2", pv.lbl_img_page.text()
    pm_img = pv.img_preview_canvas.grab()
    assert not pm_img.isNull() and pm_img.width() > 0 and pm_img.height() > 0

    pv._step_image_preview(1)
    assert "Pratinjau Halaman 2 / 2" in pv.lbl_img_preview_info.text(), pv.lbl_img_preview_info.text()

    pv.inp_txt_title.setText("Catatan Algoritma")
    pv.txt_body.setPlainText(("Baris teks panjang uji pratinjau halaman PDF " * 14 + "\\n") * 32)
    pv._update_text_preview()
    est = pv.txt_preview_canvas.estimated_pages()
    assert est >= 2, est
    assert f"Estimasi {{est}} halaman" in pv.lbl_txt_preview_info.text(), pv.lbl_txt_preview_info.text()
    pm_txt = pv.txt_preview_canvas.grab()
    assert not pm_txt.isNull() and pm_txt.width() > 0 and pm_txt.height() > 0
    pv.shutdown()
    assert not pv._txt_preview_timer.isActive()

    # 2. SettingsView: && escape, toggled persistence, restart banner & restartRequested signal
    old_d, old_sd = config.DATA_DIR, store.DATA_DIR
    config.DATA_DIR = td
    store.DATA_DIR = td
    try:
        st = store.default_store("2400001")
        sv = SettingsView(lambda: st, lambda d: store.save(d))
        assert "&&" in sv.cb_notify.text(), sv.cb_notify.text()
        sv.cb_notify.setChecked(False)
        assert st["notify_enabled"] is False, st
        sv.cb_notify.setChecked(True)
        assert st["notify_enabled"] is True, st

        assert sv.restart_banner.isHidden() is True
        restarts = []
        sv.restartRequested.connect(lambda: restarts.append(True))
        sv.inp_nim.setText("2400001")
        sv.inp_pass.setText("sandi_uji_123")
        sv._save_creds()
        assert sv.restart_banner.isHidden() is False
        sv.btn_restart_now.click()
        sv.btn_restart_util.click()
        assert len(restarts) == 2, restarts
    finally:
        config.DATA_DIR, store.DATA_DIR = old_d, old_sd

# 3. MainWindow minimumSizeHint <= 1100 x 700 & clean shutdown
win = upi_app.MainWindow()
msh = win.minimumSizeHint()
assert msh.width() <= 1100, f"MainWindow width > 1100: {{msh.width()}}"
assert msh.height() <= 700, f"MainWindow height > 700: {{msh.height()}}"
assert hasattr(win, "restart_app") and hasattr(win.settings_view, "restartRequested")
win._quitting = True
win._stop_background_workers()
qa.processEvents()
print(f"PDF SETTINGS MAINWINDOW OK {{msh.width()}}x{{msh.height()}}")
"""
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0 and "PDF SETTINGS MAINWINDOW OK" in proc.stdout, (proc.stdout, proc.stderr)
    assert "Release of profile requested" not in proc.stderr, proc.stderr


def test_portal_reset_button_and_session_recovery():
    """Regresi fitur tombol Reset Sesi Portal: NavRail 7 tombol adaptif, PortalPanel.reset_session_and_home, MainWindow._on_rail_action('reset'), & CommandPalette."""
    import subprocess
    repo_dir = os.path.dirname(os.path.abspath(__file__))
    code = f"""
import os, sys, tempfile
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, {repo_dir!r})
from PySide6 import QtWebEngineWidgets
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QApplication
import app as upi_app
import config, credentials
from ui_qt.portal_panel import PortalPanel
from ui_qt.sidebar import NavRail
from ui_qt.theme import apply_app_theme
from ui_qt.widgets import CommandPaletteDialog

qa = QApplication(sys.argv)
apply_app_theme(qa)

# 1. NavRail: 7 tombol berurutan (Reset di bawah Back, sebelum Akun), tooltip, render, & tata letak adaptif 450-720px
rail = NavRail()
keys = [b[0] for b in rail.BUTTONS]
labels = [b[1] for b in rail.BUTTONS]
assert keys == ["ui", "siak", "spot", "sync", "back", "reset", "settings"], keys
assert labels == ["Dash", "SIAK", "SPOT", "Sync", "Back", "Reset", "Akun"], labels
assert "404" in rail.TOOLTIPS.get("reset", "") and "reset" in rail.TOOLTIPS.get("reset", "").lower()

for h in (450, 520, 600, 720):
    rail.resize(78, h)
    header_h, divider_y, items = rail._compute_layout()
    assert len(items) == 7, (h, len(items))
    assert items[0][2] - items[0][3] >= header_h, (h, header_h, items[0])
    assert items[-1][2] + items[-1][3] + 19 <= h, (h, items[-1])
    for i in range(len(items) - 1):
        prev_bottom = items[i][2] + items[i][3] + 16
        next_top = items[i + 1][2] - items[i + 1][3]
        assert prev_bottom <= next_top + 0.5, f"Overlap di h={{h}} antara {{items[i][0]}} ({{prev_bottom}}) & {{items[i+1][0]}} ({{next_top}})"
    assert items[2][2] + items[2][3] + 16 <= divider_y <= items[3][2] - items[3][3], (h, divider_y, items[2], items[3])
    pm = rail.grab()
    assert not pm.isNull() and pm.width() == 78 and pm.height() == h

# 2. CommandPaletteDialog memiliki item '> reset' & emit ('reset', 'reset')
dlg = CommandPaletteDialog()
dlg.inp.setText("reset")
assert dlg.lst.count() >= 1
first = dlg.lst.item(0)
assert "> reset" in first.text() and "404" in first.text(), first.text()
emitted = []
dlg.commandChosen.connect(lambda a, b: emitted.append((a, b)))
dlg._accept_item(first)
assert emitted == [("reset", "reset")], emitted

# 3. PortalPanel.reset_session_and_home(): cancel_sync, stop, _login_tries=0, clear cookies, clear history, setUrl(start_url), creds.bin tetap aman
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
    old_dir = config.DATA_DIR
    config.DATA_DIR = td
    try:
        assert credentials.save_credentials("2400001", "sandi_rahasia_uji") is True
        panel = PortalPanel("https://spot.upi.edu/mhs")
        events = []

        orig_clear = PortalPanel.clear_session_cookies
        PortalPanel.clear_session_cookies = classmethod(lambda cls: events.append("clear_cookies"))
        orig_cancel = panel.cancel_sync
        panel.cancel_sync = lambda: (events.append("cancel_sync"), orig_cancel())[1]
        orig_stop = panel.view.stop
        panel.view.stop = lambda: (events.append("stop"), orig_stop())[1]
        orig_set_url = panel.view.setUrl
        panel.view.setUrl = lambda u: (events.append(("setUrl", u.toString() if isinstance(u, QUrl) else str(u))), orig_set_url(u))[1]

        class _FakeHist:
            def clear(self):
                events.append("history_clear")

        orig_hist = panel.page_obj.history
        panel.page_obj.history = lambda: _FakeHist()
        try:
            import time as _t
            panel._login_tries = 3
            panel.reset_session_and_home(clear_cookies=True)
            assert panel._login_tries == 0, panel._login_tries
            assert "cancel_sync" in events and "stop" in events, events
            assert "clear_cookies" in events, events
            assert "history_clear" in events, events
            # setUrl ditunda 250ms pasca deleteAllCookies() asinkron
            assert ("setUrl", "https://spot.upi.edu/mhs") not in events, events
            deadline = _t.time() + 1.5
            while ("setUrl", "https://spot.upi.edu/mhs") not in events and _t.time() < deadline:
                qa.processEvents()
                _t.sleep(0.02)
            assert ("setUrl", "https://spot.upi.edu/mhs") in events, events
            # Kredensial DPAPI TIDAK boleh terhapus
            assert credentials.load_credentials() == {{"nim": "2400001", "password": "sandi_rahasia_uji"}}

            events.clear()
            panel._login_tries = 2
            panel.reset_session_and_home(clear_cookies=False)
            assert panel._login_tries == 0
            assert "clear_cookies" not in events and "history_clear" in events, events
            assert ("setUrl", "https://spot.upi.edu/mhs") in events, events

            # Guard aman ketika _closing=True
            events.clear()
            panel._closing = True
            panel.reset_session_and_home(clear_cookies=True)
            assert events == [], events
            panel._closing = False
        finally:
            PortalPanel.clear_session_cookies = orig_clear
            panel.page_obj.history = orig_hist
            panel.view.setUrl = orig_set_url
            panel.view.stop = orig_stop
            panel.cancel_sync = orig_cancel
            panel.shutdown()
            PortalPanel.shutdown_profile()
    finally:
        config.DATA_DIR = old_dir

# 4. MainWindow._on_rail_action('reset') pada mode SPOT, SIAK, Dash, Akun + palette command
win = upi_app.MainWindow()
calls = []
orig_spot_reset = win.spot_panel.reset_session_and_home
orig_siak_reset = win.siak_panel.reset_session_and_home
win.spot_panel.reset_session_and_home = lambda clear_cookies=True: calls.append(("spot", clear_cookies))
win.siak_panel.reset_session_and_home = lambda clear_cookies=True: calls.append(("siak", clear_cookies))
try:
    # Mode SPOT
    win._show_portal("spot")
    win._on_rail_action("reset")
    assert calls == [("spot", True)], calls
    assert win.sync_bar.isHidden() is False
    assert win.lbl_sync_bar.text() == "Sesi SPOT direset & dimuat ulang...", win.lbl_sync_bar.text()

    # Mode SIAK
    calls.clear()
    win._show_portal("siak")
    win._on_rail_action("reset")
    assert calls == [("siak", True)], calls
    assert win.lbl_sync_bar.text() == "Sesi SIAK direset & dimuat ulang...", win.lbl_sync_bar.text()

    # Mode Dash (ui)
    calls.clear()
    win._show_portal("ui")
    win._on_rail_action("reset")
    assert calls == [("siak", True), ("spot", False)], calls
    assert win.lbl_sync_bar.text() == "Sesi portal SPOT & SIAK direset & dimuat ulang...", win.lbl_sync_bar.text()

    # Mode Akun (settings) via command palette
    calls.clear()
    win._show_portal("settings")
    win._on_palette_cmd("reset", "reset")
    assert calls == [("siak", True), ("spot", False)], calls
    assert win.lbl_sync_bar.text() == "Sesi portal SPOT & SIAK direset & dimuat ulang...", win.lbl_sync_bar.text()

    # Timer selesai menyembunyikan sync_bar & memulihkan tombol Batal
    win._clear_reset_feedback()
    assert win.sync_bar.isHidden() is True
    assert win.btn_cancel_sync.isHidden() is False

    # Saat sync aktif sedang berjalan, _show_reset_feedback TIDAK boleh menimpa lbl_sync_bar
    calls.clear()
    win._set_sync_bar(True, "Membaca topik: Algoritma...", mode="spot")
    win._show_portal("siak")
    win._on_rail_action("reset")
    assert calls == [("siak", True)], calls
    assert win.lbl_sync_bar.text() == "Membaca topik: Algoritma...", win.lbl_sync_bar.text()
    assert win.sync_bar.isHidden() is False
    assert win.btn_cancel_sync.isHidden() is False
    assert win._reset_toast_timer.isActive() is False
    win._set_sync_bar(False, mode="spot")

    # Sync baru yang mulai saat toast aktif harus menghentikan _reset_toast_timer & menampilkan Batal
    win._show_reset_feedback("Sesi SPOT direset & dimuat ulang...")
    assert win._reset_toast_timer.isActive() is True
    win._set_sync_bar(True, "Menyinkronkan data SPOT...", mode="spot")
    assert win._reset_toast_timer.isActive() is False
    assert win.btn_cancel_sync.isHidden() is False
    win._set_sync_bar(False, mode="spot")

    msh = win.minimumSizeHint()
    assert msh.width() <= 1100 and msh.height() <= 700, (msh.width(), msh.height())
finally:
    win.spot_panel.reset_session_and_home = orig_spot_reset
    win.siak_panel.reset_session_and_home = orig_siak_reset
    win._quitting = True
    win._stop_background_workers()
    qa.processEvents()
print("PORTAL RESET REGRESSION OK")
"""
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0 and "PORTAL RESET REGRESSION OK" in proc.stdout, (proc.stdout, proc.stderr)
    assert "Release of profile requested" not in proc.stderr, proc.stderr


def test_external_link_routing_smart_back_and_download_sanitize():
    """Regresi routing tautan eksternal ke browser default, popup router, Smart Back, & sanitasi nama file download Windows."""
    import subprocess
    repo_dir = os.path.dirname(os.path.abspath(__file__))
    code = f"""
import os, sys, tempfile
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, {repo_dir!r})
from PySide6 import QtWebEngineWidgets
from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWebEngineCore import QWebEnginePage
from PySide6.QtWidgets import QApplication
import app as upi_app
from ui_qt import portal_panel
from ui_qt.portal_panel import (
    PortalPanel,
    _PopupRouterPage,
    is_internal_portal_url,
    is_safe_external_url,
    open_external_url,
    sanitize_download_filename,
    unique_download_path,
)
from ui_qt.sidebar import NavRail
from ui_qt.theme import apply_app_theme

qa = QApplication(sys.argv)
apply_app_theme(qa)

# 1. Classifier domain ketat (is_internal_portal_url & is_safe_external_url)
for ok_internal in (
    "https://spot.upi.edu/mhs",
    "https://upi.edu/",
    "https://student.upi.edu/perkuliahan/jadwal_kuliah",
    "https://sso.upi.edu/cas/login",
    "https://periksa.upi.edu/realms/upi",
    "https://siak.upi.edu/",
    "https://spot.upi.edu./mhs",
    "https://challenges.cloudflare.com/turnstile",
    "https://dash.cloudflare.com/test",
    "about:blank",
    "data:text/html,halo",
    "blob:https://spot.upi.edu/1234",
    "chrome://gpu",
    "",
):
    assert is_internal_portal_url(ok_internal) is True, f"Seharusnya internal: {{ok_internal}}"

for ext_or_bad in (
    "https://evilupi.edu/mhs",
    "https://upi.edu.evil.com/mhs",
    "https://evilcloudflare.com/",
    "https://drive.google.com/file/d/123/view",
    "https://docs.google.com/document/d/abc",
    "https://youtube.com/watch?v=123",
    "https://zoom.us/j/999",
    "https://github.com/org/repo",
    "mailto:dosen@upi.edu",
    "tel:+628123456789",
    "file:///C:/Windows/win.ini",
    "javascript:alert(1)",
):
    assert is_internal_portal_url(ext_or_bad) is False, f"Seharusnya BUKAN internal: {{ext_or_bad}}"

for safe_ext in (
    "https://drive.google.com/file/d/123/view",
    "http://example.com/path",
    "mailto:dosen@upi.edu",
    "mailto:dosen@upi.edu?subject=Tugas",
    "tel:+62-812-3456-7890",
):
    assert is_safe_external_url(safe_ext) is True, f"Seharusnya eksternal aman: {{safe_ext}}"

for blocked_ext in (
    "file:///C:/Windows/win.ini",
    "javascript:alert(1)",
    "cmd:calc",
    "ftp://example.com/a",
    "https://",
    "mailto:",
    "mailto:not-an-email",
    "tel:",
    "tel:abc",
    "",
):
    assert is_safe_external_url(blocked_ext) is False, f"Seharusnya DIBLOKIR: {{blocked_ext}}"

# 2. Sanitasi nama file download Windows & anti-timpa (1), (2)
bad_name = 'Tugas: "Besar" <A/B>\\\\|?*.pdf'
clean = sanitize_download_filename(bad_name)
assert clean.endswith(".pdf"), clean
for ch in '<>:"/\\\\|?*':
    assert ch not in clean, (ch, clean)
assert sanitize_download_filename("   ...  ") == "download"
assert sanitize_download_filename("CON.txt") == "_CON.txt"
assert sanitize_download_filename("materi_1.pdf") == "materi_1.pdf"

with tempfile.TemporaryDirectory() as td:
    p0 = unique_download_path(td, "Tugas: 1?.pdf")
    assert os.path.basename(p0) == "Tugas_ 1_.pdf", p0
    open(p0, "wb").write(b"a")
    p1 = unique_download_path(td, "Tugas: 1?.pdf")
    assert os.path.basename(p1) == "Tugas_ 1_ (1).pdf", p1
    open(p1, "wb").write(b"b")
    p2 = unique_download_path(td, "Tugas: 1?.pdf")
    assert os.path.basename(p2) == "Tugas_ 1_ (2).pdf", p2

# 3. Mock QDesktopServices.openUrl -> uji _SameTabPage.acceptNavigationRequest, _PopupRouterPage, & Smart go_back()
opened_urls = []
orig_open_url = QDesktopServices.openUrl
QDesktopServices.openUrl = staticmethod(lambda qurl: (opened_urls.append(qurl.toString()), True)[1])
try:
    assert open_external_url("file:///C:/Windows/win.ini") is False
    assert open_external_url("javascript:alert(1)") is False
    assert opened_urls == [], opened_urls

    panel = PortalPanel("https://spot.upi.edu/mhs")
    ext_signals = []
    panel.externalLinkOpened.connect(lambda u: ext_signals.append(u))

    # 3a. Main frame eksternal -> buka di browser default, emit signal, return False
    res_drive = panel.page_obj.acceptNavigationRequest(
        QUrl("https://drive.google.com/file/d/tugasbesar/view"),
        QWebEnginePage.NavigationTypeLinkClicked,
        True,
    )
    assert res_drive is False
    assert opened_urls == ["https://drive.google.com/file/d/tugasbesar/view"], opened_urls
    assert ext_signals == ["https://drive.google.com/file/d/tugasbesar/view"], ext_signals

    # 3b. mailto: main frame -> buka eksternal & return False
    res_mail = panel.page_obj.acceptNavigationRequest(
        QUrl("mailto:dosen@upi.edu"),
        QWebEnginePage.NavigationTypeLinkClicked,
        True,
    )
    assert res_mail is False
    assert opened_urls[-1] == "mailto:dosen@upi.edu"

    # 3c. file:// main frame -> diblokir tanpa memanggil QDesktopServices.openUrl
    prev_len = len(opened_urls)
    res_file = panel.page_obj.acceptNavigationRequest(
        QUrl("file:///C:/Windows/win.ini"),
        QWebEnginePage.NavigationTypeLinkClicked,
        True,
    )
    assert res_file is False and len(opened_urls) == prev_len

    # 3d. Internal *.upi.edu main frame -> tetap diizinkan (True)
    res_internal = panel.page_obj.acceptNavigationRequest(
        QUrl("https://spot.upi.edu/mhs/materi/123/456"),
        QWebEnginePage.NavigationTypeLinkClicked,
        True,
    )
    assert res_internal is True and len(opened_urls) == prev_len

    # 3e. Sub-frame (iframe embed/Cloudflare) -> tetap diizinkan (True) tanpa membuka browser luar
    res_iframe = panel.page_obj.acceptNavigationRequest(
        QUrl("https://www.youtube.com/embed/dQw4w9WgXcQ"),
        QWebEnginePage.NavigationTypeOther,
        False,
    )
    assert res_iframe is True and len(opened_urls) == prev_len

    # 3f. Popup target=_blank / window.open
    popup1 = panel.page_obj.createWindow(QWebEnginePage.WebBrowserTab)
    assert isinstance(popup1, _PopupRouterPage)
    # about:blank pada popup tidak boleh mengosongkan halaman utama
    assert popup1.acceptNavigationRequest(QUrl("about:blank"), QWebEnginePage.NavigationTypeOther, True) is True
    assert popup1._disposed is False
    # Lalu URL eksternal -> buka di browser default & dispose
    assert popup1.acceptNavigationRequest(QUrl("https://docs.google.com/document/d/99"), QWebEnginePage.NavigationTypeLinkClicked, True) is False
    assert opened_urls[-1] == "https://docs.google.com/document/d/99"
    assert ext_signals[-1] == "https://docs.google.com/document/d/99"
    assert popup1._disposed is True

    # Popup internal -> arahkan ke main_page.setUrl & dispose
    routed_internal = []
    orig_main_set_url = panel.page_obj.setUrl
    panel.page_obj.setUrl = lambda u: routed_internal.append(u.toString())
    try:
        popup2 = panel.page_obj.createWindow(QWebEnginePage.WebBrowserTab)
        assert popup2.acceptNavigationRequest(QUrl("https://spot.upi.edu/mhs/tugas/1/2"), QWebEnginePage.NavigationTypeLinkClicked, True) is False
        assert routed_internal == ["https://spot.upi.edu/mhs/tugas/1/2"], routed_internal
        assert popup2._disposed is True

        # Popup kosong yang belum bernavigasi harus dibersihkan tanpa warning saat shutdown()
        popup_idle = panel.page_obj.createWindow(QWebEnginePage.WebBrowserTab)
        assert popup_idle in panel._popup_pages
    finally:
        panel.page_obj.setUrl = orig_main_set_url

    # 3g. Smart go_back(): lewati SSO/eksternal & fallback ke start_url
    class _FakeItem:
        def __init__(self, u):
            self._u = QUrl(u)
        def url(self):
            return self._u
        def isValid(self):
            return True

    class _FakeHist:
        def __init__(self, urls, cur_idx):
            self._items = [_FakeItem(u) for u in urls]
            self._cur = cur_idx
            self.went_to = []
        def canGoBack(self):
            return self._cur > 0
        def currentItemIndex(self):
            return self._cur
        def itemAt(self, i):
            return self._items[i]
        def goToItem(self, item):
            self.went_to.append(item.url().toString())

    orig_view_url = panel.view.url
    orig_view_set_url = panel.view.setUrl
    orig_page_hist = panel.page_obj.history
    cur_holder = {{"url": "https://spot.upi.edu/mhs/tugas/1/2"}}
    fallback_urls = []
    panel.view.url = lambda: QUrl(cur_holder["url"])
    panel.view.setUrl = lambda u: fallback_urls.append(u.toString())
    try:
        # Kasus 1: melewati SSO & eksternal, mendarat di dashboard internal
        h1 = _FakeHist([
            "https://sso.upi.edu/cas/login",
            "https://spot.upi.edu/mhs/dashboard/1",
            "https://drive.google.com/file/d/x",
            "https://periksa.upi.edu/auth",
            "https://spot.upi.edu/mhs/tugas/1/2",
        ], 4)
        panel.page_obj.history = lambda: h1
        panel.go_back()
        assert h1.went_to == ["https://spot.upi.edu/mhs/dashboard/1"], h1.went_to
        assert fallback_urls == []

        # Kasus 2: semua entri sebelumnya SSO/eksternal -> fallback ke start_url
        h2 = _FakeHist([
            "https://sso.upi.edu/cas/login",
            "https://drive.google.com/file/d/x",
            "https://spot.upi.edu/mhs/tugas/1/2",
        ], 2)
        panel.page_obj.history = lambda: h2
        panel.go_back()
        assert h2.went_to == []
        assert fallback_urls == ["https://spot.upi.edu/mhs"], fallback_urls

        # Kasus 3: canGoBack=False & sudah di start_url -> tidak reload ulang
        fallback_urls.clear()
        cur_holder["url"] = "https://spot.upi.edu/mhs/"
        h3 = _FakeHist(["https://spot.upi.edu/mhs/"], 0)
        panel.page_obj.history = lambda: h3
        panel.go_back()
        assert fallback_urls == [], fallback_urls
    finally:
        panel.view.url = orig_view_url
        panel.view.setUrl = orig_view_set_url
        panel.page_obj.history = orig_page_hist
        panel.shutdown()
        PortalPanel.shutdown_profile()

    # 4. MainWindow: open_in_spot (eksternal tidak pindah tab, internal pindah ke SPOT), Back dari Akun -> Dash, tooltip NavRail
    rail = NavRail()
    assert rail.TOOLTIPS["back"] == "Kembali ke halaman sebelumnya (portal aktif / dashboard)", rail.TOOLTIPS["back"]

    win = upi_app.MainWindow()
    nav_calls = []
    orig_nav = win.spot_panel.navigate
    win.spot_panel.navigate = lambda u: nav_calls.append(u)
    try:
        opened_urls.clear()
        win._show_portal("ui")
        assert win.stack.currentIndex() == 0

        # Eksternal Google Drive: tidak memindahkan tab ke SPOT, buka di browser default + feedback
        win.open_in_spot("https://drive.google.com/drive/folders/tugasbesar")
        assert win.stack.currentIndex() == 0, f"Tab tidak boleh pindah ke SPOT: {{win.stack.currentIndex()}}"
        assert nav_calls == [], nav_calls
        assert opened_urls == ["https://drive.google.com/drive/folders/tugasbesar"], opened_urls
        assert "browser default" in win.lbl_sync_bar.text().lower(), win.lbl_sync_bar.text()

        # file:// diblokir total
        opened_urls.clear()
        win.open_in_spot("file:///C:/Windows/win.ini")
        assert win.stack.currentIndex() == 0 and nav_calls == [] and opened_urls == []

        # Internal SPOT -> navigate & pindah ke tab SPOT (index 2)
        win.open_in_spot("https://spot.upi.edu/mhs/materi/10/20")
        assert win.stack.currentIndex() == 2
        assert nav_calls == ["https://spot.upi.edu/mhs/materi/10/20"], nav_calls

        # Signal externalLinkOpened -> feedback bar aman terhadap _active_syncs
        win._clear_reset_feedback()
        win.spot_panel.externalLinkOpened.emit("https://youtube.com/watch?v=1")
        assert win.lbl_sync_bar.text() == "Tautan eksternal dibuka di browser default", win.lbl_sync_bar.text()

        win._set_sync_bar(True, "Menyinkronkan data SPOT...", mode="spot")
        win.spot_panel.externalLinkOpened.emit("https://github.com/org/repo")
        assert win.lbl_sync_bar.text() == "Menyinkronkan data SPOT...", win.lbl_sync_bar.text()
        win._set_sync_bar(False, mode="spot")

        # Back dari tab Akun (idx == 3) kembali ke Dashboard (idx == 0)
        win._show_portal("settings")
        assert win.stack.currentIndex() == 3
        win._on_rail_action("back")
        assert win.stack.currentIndex() == 0, win.stack.currentIndex()
    finally:
        win.spot_panel.navigate = orig_nav
        win._quitting = True
        win._stop_background_workers()
        qa.processEvents()
finally:
    QDesktopServices.openUrl = orig_open_url

print("EXTERNAL ROUTING SMART BACK DOWNLOAD OK")
"""
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0 and "EXTERNAL ROUTING SMART BACK DOWNLOAD OK" in proc.stdout, (proc.stdout, proc.stderr)
    assert "Release of profile requested" not in proc.stderr, proc.stderr


def test_hardening_attendance_hadir_tidak_hadir_ui():
    """Regresi UI kehadiran Hadir / Tidak Hadir saja (0 Izin/Sakit/Alpha) di AbsensiView dan RadarView."""
    import subprocess
    repo_dir = os.path.dirname(os.path.abspath(__file__))
    code = f"""
import os, re, sys
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, {repo_dir!r})
from PySide6.QtWidgets import QApplication, QLabel, QPushButton
from ui_qt.views_main import AbsensiView
from ui_qt.views_analytics import RadarView

qa = QApplication(sys.argv)

# 1. AbsensiView: tracker pribadi selalu 16 slot bebas diklik (tanpa kunci), normalisasi 's'/'i' -> TH
st = {{
    "user": "2400001",
    "courses": [{{
        "id": "c14", "nama": "Algoritma", "sks": 3, "planned": 14, "min_pct": 75,
        "meetings": ["h", "s", "i", "", "", "", "", "", "", "", "", "", "", ""],
        "spot_meetings": ["h", "", "", "", "", "", "", "", "", "", "", "", "", ""],
    }}],
    "schedule": [], "tugas": [], "materi": [],
}}
av = AbsensiView(lambda: st, lambda d: None)
assert av.CYCLE == ["", "h", "a"], av.CYCLE
assert av.LABEL_MAP == {{"": "-", "h": "H", "a": "TH"}}, av.LABEL_MAP
av.refresh()

slot_btns = [b for b in av.findChildren(QPushButton) if "\\n" in b.text()]
assert len(slot_btns) == 16, f"Seharusnya selalu minimal 16 tombol pertemuan, dapat {{len(slot_btns)}}"
assert all(b.isEnabled() for b in slot_btns), "Semua kotak pertemuan harus bebas diklik (tanpa kunci)"
assert all("🔒" not in b.text() for b in slot_btns), [b.text() for b in slot_btns]
assert "H" in slot_btns[0].text()
assert "TH" in slot_btns[1].text(), slot_btns[1].text()
assert "TH" in slot_btns[2].text(), slot_btns[2].text()
assert "-" in slot_btns[3].text(), slot_btns[3].text()

# Slot 0 (terisi dari SPOT) juga bebas diedit sebagai tracker pribadi!
av._cycle_meeting("c14", 0, "h")
assert st["courses"][0]["meetings"][0] == "a"
av._cycle_meeting("c14", 0, "a")
assert st["courses"][0]["meetings"][0] == ""
av._cycle_meeting("c14", 0, "")
assert st["courses"][0]["meetings"][0] == "h"

# Siklus manual slot kosong ke-4 (index 3): "" -> "h" -> "a" -> ""
av._cycle_meeting("c14", 3, "")
assert st["courses"][0]["meetings"][3] == "h"
av._cycle_meeting("c14", 3, "h")
assert st["courses"][0]["meetings"][3] == "a"
av._cycle_meeting("c14", 3, "a")
assert st["courses"][0]["meetings"][3] == ""

all_av_txt = " ".join(
    [w.text() for w in av.findChildren(QLabel)] + [w.text() for w in av.findChildren(QPushButton)]
)
assert "Hadir: 1 · Tidak Hadir: 2 · Terlaksana: 3/16" in all_av_txt, all_av_txt
assert "Sisa jatah tidak hadir: 2x" in all_av_txt, all_av_txt
assert not re.search(r"\\b(izin|sakit|alpa|alpha)\\b", all_av_txt, re.I), all_av_txt

# 2. RadarView: label Tidak Hadir (bukan Total Alpa) & tot_held==0 -> '-'
rv = RadarView(lambda: st, lambda d: None)
assert "alpa" not in rv.s_alpa.lbl_title.text().lower(), rv.s_alpa.lbl_title.text()
rv.update_data({{"wrapped": {{"total_courses": 1, "tot_held": 0, "attendance_pct": 100.0, "total_tidak_hadir": 0}}, "doomsday": {{"courses": []}}}})
assert rv.s_att.lbl_val.text() == "-", rv.s_att.lbl_val.text()
rv.shutdown()
assert not rv._clock_timer.isActive()
print("HARDENING ATTENDANCE UI OK")
"""
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0 and "HARDENING ATTENDANCE UI OK" in proc.stdout, (proc.stdout, proc.stderr)


def test_hardening_portal_threads_and_security():
    """Regresi Critical #4/#5/#6 & Important #11/#13/#14 & Minor #18/#22 pada PortalPanel, EngineWorker, _PdfImageWorker, dan MainWindow."""
    import subprocess
    repo_dir = os.path.dirname(os.path.abspath(__file__))
    code = f"""
import os, sys, tempfile, threading, time
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, {repo_dir!r})
from PySide6 import QtWebEngineWidgets
from PySide6.QtCore import QUrl
from PySide6.QtWebEngineCore import QWebEnginePage
from PySide6.QtWidgets import QApplication
import app as upi_app
import engine_bridge
import pdf_tools
from ui_qt.portal_panel import PortalPanel, friendly_fetch_error, unique_download_path
from ui_qt.views_tools import _PdfImageWorker

qa = QApplication(sys.argv)

# 1. friendly_fetch_error membedakan OFFLINE vs SSO
assert friendly_fetch_error("OFFLINE|navigator.onLine=false", "https://spot.upi.edu/mhs") == "Tidak ada koneksi internet. Periksa jaringan lalu coba lagi."
assert "belum login" in friendly_fetch_error("Failed to fetch", "https://spot.upi.edu/mhs").lower()

# 2. unique_download_path mencegah TOCTOU collision via reserved set & batas max_attempts
with tempfile.TemporaryDirectory() as td:
    res_set = set()
    p1 = unique_download_path(td, "materi.pdf", reserved=res_set)
    res_set.add(os.path.normcase(os.path.abspath(p1)))
    p2 = unique_download_path(td, "materi.pdf", reserved=res_set)
    assert os.path.basename(p1) == "materi.pdf" and os.path.basename(p2) == "materi (1).pdf", (p1, p2)
    res_set.add(os.path.normcase(os.path.abspath(p2)))
    p3 = unique_download_path(td, "materi.pdf", reserved=res_set, max_attempts=1)
    assert p3 != p1 and p3 != p2 and p3.endswith(".pdf"), p3

# 3. PortalPanel: exception di session.finish()/handle_mhs() TIDAK membuat sync macet, pageLoadFailed emit, & skema berbahaya diblokir
panel = PortalPanel("https://spot.upi.edu/mhs")
try:
    # Skema top-level berbahaya diblokir
    for bad_scheme in ("javascript:alert(1)", "ms-msdt:/id PCWDiagnostic", "file:///C:/Windows/win.ini"):
        assert panel.page_obj.acceptNavigationRequest(QUrl(bad_scheme), QWebEnginePage.NavigationTypeLinkClicked, True) is False, bad_scheme

    # loadFinished(False) memicu pageLoadFailed
    failed_urls = []
    panel.pageLoadFailed.connect(lambda u: failed_urls.append(u))
    orig_url = panel.view.url
    panel.view.url = lambda: QUrl("https://spot.upi.edu/mhs")
    panel._on_load_finished(False)
    assert failed_urls == ["https://spot.upi.edu/mhs"], failed_urls

    # Exception di session.finish() -> reset session.active=False, clear _active_sync, panggil on_finished(ok=False)
    class _BoomSession:
        def __init__(self):
            self.active = False
            self.session = {{"ok": True}}
        def begin(self, background=False):
            self.active = True
            return {{"ok": True, "next": []}}
        def finish(self):
            raise PermissionError("antivirus lock")

    boom = _BoomSession()
    results = []
    panel.start_spot_sync(boom, lambda _m: None, lambda r: results.append(r))
    assert len(results) == 1 and results[0]["ok"] is False and "antivirus lock" in results[0]["error"], results
    assert boom.active is False and panel._active_sync is None

    # Download dari _PopupRouterPage diterima & gagal os.makedirs emit downloadFailed
    popup = panel.page_obj.createWindow(QWebEnginePage.WebBrowserTab)
    dl_failed = []
    panel.downloadFailed.connect(lambda fn: dl_failed.append(fn))

    class _FakeDlReq:
        def __init__(self, pg):
            self._pg = pg
            self.cancelled = False
        def page(self):
            return self._pg
        def downloadFileName(self):
            return "slide_uji.pdf"
        def cancel(self):
            self.cancelled = True

    from PySide6.QtWidgets import QMessageBox as _QMBox
    orig_makedirs = os.makedirs
    orig_q = _QMBox.question
    os.makedirs = lambda *a, **kw: (_ for _ in ()).throw(OSError("readonly"))
    _QMBox.question = staticmethod(lambda *a, **kw: _QMBox.Yes)
    try:
        req = _FakeDlReq(popup)
        panel._on_download_requested(req)
        assert req.cancelled is True and dl_failed == ["slide_uji.pdf"], (req.cancelled, dl_failed)
    finally:
        os.makedirs = orig_makedirs
        _QMBox.question = orig_q
        panel.view.url = orig_url
finally:
    panel.shutdown()
    PortalPanel.shutdown_profile()

# 4. EngineWorker meneruskan cancel_event & tidak emit finished saat dibatalkan
seen_ev = []
orig_run_eng = engine_bridge.run_engine
try:
    def _fake_eng(st, q, cancel_event=None):
        seen_ev.append(cancel_event)
        cancel_event.set()
        return {{"ok": True}}
    engine_bridge.run_engine = _fake_eng
    ev = threading.Event()
    ew = upi_app.EngineWorker({{}}, "", cancel_event=ev)
    emitted = []
    ew.finished.connect(lambda *a: emitted.append(a))
    ew.run()
    assert seen_ev == [ev] and emitted == [], (seen_ev, emitted)
finally:
    engine_bridge.run_engine = orig_run_eng

# 5. _PdfImageWorker meneruskan cancel_check & menangani InterruptedError bersih
orig_img2pdf = pdf_tools.images_to_pdf
try:
    got_cc = []
    def _fake_i2p(items, **kw):
        got_cc.append(kw.get("cancel_check"))
        raise InterruptedError("Dibatalkan")
    pdf_tools.images_to_pdf = _fake_i2p
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
        tf.write(b"fake")
        tpath = tf.name
    try:
        pw = _PdfImageWorker([tpath], tpath + ".pdf", "a4", "auto", "small")
        em = []
        pw.finished.connect(lambda *a: em.append(a))
        pw.run()
        assert len(got_cc) == 1 and callable(got_cc[0]) and em == [], (got_cc, em)
    finally:
        os.remove(tpath)
finally:
    pdf_tools.images_to_pdf = orig_img2pdf

# 6. MainWindow: open_in_spot tolak data:/chrome:, klik Sync saat bg sync aktif tampilkan pesan sync_bar, _on_creds_updated clear_cookies=True
win = upi_app.MainWindow()
try:
    nav_calls = []
    win.spot_panel.navigate = lambda u: nav_calls.append(u)
    win._show_portal("ui")
    for blocked in ("data:text/html,<script>alert(1)</script>", "chrome://settings"):
        win.open_in_spot(blocked)
    assert nav_calls == [] and win.stack.currentIndex() == 0, (nav_calls, win.stack.currentIndex())

    # Background sync aktif -> klik Sinkron SPOT menampilkan pesan di sync_bar
    win.spot_session.active = True
    win._spot_sync_is_bg = True
    win.trigger_spot_sync(background=False)
    assert win.sync_bar.isHidden() is False
    assert "latar belakang" in win.lbl_sync_bar.text().lower(), win.lbl_sync_bar.text()
    win.spot_session.active = False
    win._spot_sync_is_bg = False
    win._set_sync_bar(False, mode="spot")

    # _on_creds_updated selalu clear_cookies=True
    cc_calls = []
    win.siak_panel.reset_auto_login_and_reload = lambda clear_cookies=False: cc_calls.append(("siak", clear_cookies))
    win.spot_panel.reset_auto_login_and_reload = lambda clear_cookies=False: cc_calls.append(("spot", clear_cookies))
    win._on_creds_updated()
    assert cc_calls == [("siak", True), ("spot", True)], cc_calls
finally:
    win._quitting = True
    win._stop_background_workers()
    qa.processEvents()
print("HARDENING PORTAL THREADS SECURITY OK")
"""
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0 and "HARDENING PORTAL THREADS SECURITY OK" in proc.stdout, (proc.stdout, proc.stderr)
    assert "Release of profile requested" not in proc.stderr, proc.stderr


def test_hardening_dashboard_ux_settings_and_pdf():
    """Regresi Important #12/#15/#17 & Minor #19/#21/#22 di IpkView, CommandPalette, RadarView, OptimizerView, ExplorerView, GraphView, NavRail, SettingsView, & PdfView."""
    import subprocess
    repo_dir = os.path.dirname(os.path.abspath(__file__))
    code = f"""
import os, struct, sys, tempfile, zlib
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, {repo_dir!r})
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox, QPushButton
import config, credentials, pdf_tools, store
from ui_qt.sidebar import NavRail
from ui_qt.views_analytics import GraphView, OptimizerView, RadarView
from ui_qt.views_main import IpkView, MateriView, TugasView
from ui_qt.views_tools import PdfView, SettingsView
from ui_qt.widgets import CommandPaletteDialog

qa = QApplication(sys.argv)

# 1. CommandPaletteDialog: itemClicked + itemActivated hanya mengeksekusi 1 kali
dlg = CommandPaletteDialog()
em = []
dlg.commandChosen.connect(lambda a, b: em.append((a, b)))
item0 = dlg.lst.item(0)
dlg.lst.itemClicked.emit(item0)
dlg.lst.itemActivated.emit(item0)
assert len(em) == 1, f"CommandPalette mengeksekusi ganda: {{em}}"

# 2. IpkView: Sisa SKS=0 tidak mencetak 'inf', target_ipk=0.0 & sks=0 terjaga, _rem_sks_user_edited reset saat ganti NIM
st_ipk = {{
    "user": "2400001",
    "profile": {{"target_ipk": 0.0, "history": [{{"term": "2024/1", "sks": 20, "points": 60.0}}]}},
    "courses": [{{"id": "c0", "nama": "Seminar", "sks": 0, "grade": "B"}}],
}}
iv = IpkView(lambda: st_ipk, lambda d: None)
iv.refresh()
assert abs(iv.spin_target.value() - 0.0) < 1e-6, iv.spin_target.value()
assert iv.tbl.cellWidget(0, 1).value() == 0, iv.tbl.cellWidget(0, 1).value()
iv.spin_target.setValue(3.80)
iv.spin_rem_sks.setValue(0)
iv._refresh_target_and_proj()
assert "inf" not in iv.lbl_needed.text().lower(), iv.lbl_needed.text()
assert "sisa sks = 0" in iv.lbl_needed.text().lower(), iv.lbl_needed.text()
assert iv._rem_sks_user_edited is True
st_ipk["user"] = "2400002"
iv.refresh()
assert iv._rem_sks_user_edited is False
iv.shutdown()

# 3. Long 180-char strings di RadarView, OptimizerView (<=260px), & ExplorerView (elided)
long_name = "MATA_KULIAH_SUPER_PANJANG_" + ("X" * 170)
st_long = {{
    "profile": {{"target_ipk": 3.5, "history": []}},
    "courses": [{{"id": "cl", "nama": long_name, "sks": 3, "grade": "", "planned": 16, "min_pct": 75, "meetings": ["h"]*4}}],
    "schedule": [{{"id": "sch1", "day": "Senin", "start": "08:00", "end": "10:00", "course": long_name, "room": "R1"}}],
    "tugas": [], "materi": [],
}}
ov = OptimizerView(lambda: st_long, lambda d: None)
ov.update_data({{"gpa_combos": [{{"ipk": 3.8, "grades": ["A"]}}], "grade_breakdown": [{{"nama": long_name, "need_A": 80, "need_AB": 70, "need_B": 60}}]}})
for ci in range(ov.tbl_opt.columnCount()):
    assert ov.tbl_opt.columnWidth(ci) <= 260, (ci, ov.tbl_opt.columnWidth(ci))

rv = RadarView(lambda: st_long, lambda d: None)
rv.update_data({{
    "wrapped": {{"total_courses": 1, "tot_held": 4, "attendance_pct": 100}},
    "doomsday": {{"overall_pass_pct": 100, "courses": [{{"nama": long_name, "pass_pct": 100}}]}},
    "study_schedule": [{{"day": "Senin", "slot": "19:00-21:00", "course": long_name}}],
}})
study_badges = [lbl for lbl in rv.study_card.findChildren(QLabel) if long_name[:12] in lbl.text()]
assert study_badges and len(study_badges[0].text()) <= 30 and study_badges[0].toolTip() == long_name, study_badges
rv.shutdown()

# 3b. MateriView pintar (gabungan Cari Materi): elided title + badge Cocok & Mendekati + snippet highlight
st_mat = {{
    "materi": [
        {{"judul": long_name, "course": "PD", "pertemuan": "P1", "deskripsi": "Belajar algoritma dasar", "url": "https://spot.upi.edu/mhs/url/1"}},
        {{"judul": "Algoritma Rekursif", "course": "PD", "pertemuan": "P2", "deskripsi": "Fungsi rekursif C++", "url": "https://spot.upi.edu/mhs/url/2"}},
    ],
}}
mv_smart = MateriView(lambda: st_mat)
emitted_q = []
mv_smart.searchRequested.connect(lambda q: emitted_q.append(q))
mv_smart.trigger_search("algortima")
assert emitted_q == ["algortima"]
mv_smart.update_search_results({{
    "materi_search": [
        {{"judul": long_name, "course": "PD", "pertemuan": "P1", "deskripsi": "Belajar algoritma dasar", "url": "https://spot.upi.edu/mhs/url/1", "dist": 0, "matched": "algoritma"}},
        {{"judul": "Algoritma Rekursif", "course": "PD", "pertemuan": "P2", "deskripsi": "Fungsi rekursif C++", "url": "https://spot.upi.edu/mhs/url/2", "dist": 2, "matched": "algoritma"}},
    ]
}}, "algortima")
mv_lbls = [lbl for lbl in mv_smart.list_host.findChildren(QLabel)]
title_lbls = [lbl for lbl in mv_lbls if long_name[:12] in lbl.text()]
assert title_lbls and len(title_lbls[0].text()) <= 95 and title_lbls[0].toolTip() == long_name
mv_texts = [lbl.text() for lbl in mv_lbls]
assert "Cocok" in mv_texts and "Mendekati" in mv_texts, mv_texts
mv_smart.shutdown()

# 4. GraphView + KnowledgeGraphCanvas: bersihkan _selected & inspector saat node tersembunyi filter atau graf kosong
gv = GraphView()
nodes = [
    {{"id": 0, "label": "Node A", "course": "Matkul A", "x": 100, "y": 100}},
    {{"id": 1, "label": "Node B", "course": "Matkul B", "x": 200, "y": 200}},
]
gv.update_data({{"knowledge_graph": {{"nodes": nodes, "edges": [], "components": 2}}}})
gv.canvas._selected = nodes[0]
gv._on_node_selected(nodes[0])
assert "Node A" in gv.lbl_insp.text()
gv._set_filter("Matkul B")
assert gv.canvas._selected is None
assert "Node A" not in gv.lbl_insp.text()
gv.update_data({{"knowledge_graph": {{"nodes": [], "edges": [], "components": 0}}}})
assert "Node A" not in gv.lbl_insp.text()

# 5. NavRail: hit-test mencakup teks label di bawah lingkaran
rail = NavRail()
rail.resize(78, 600)
_, _, items = rail._compute_layout()
for idx, (_k, _lbl, cy, r) in enumerate(items):
    assert rail._hit_test(QPointF(39.0, cy + r + 10.0)) == idx, (idx, cy, r)

# 6. TugasView & MateriView search debounce timer bersih di shutdown()
tv = TugasView(lambda: st_long, lambda d: None)
mv = MateriView(lambda: st_long)
tv.search_inp.setText("alg")
mv.search_inp.setText("alg")
assert tv._search_timer.isActive() and mv._search_timer.isActive()
tv.shutdown()
mv.shutdown()
assert not tv._search_timer.isActive() and not mv._search_timer.isActive()

# 7. SettingsView: ganti NIM tanpa password TIDAK boleh menyalin password NIM lama; exception save_credentials aman
with tempfile.TemporaryDirectory() as td:
    old_d, old_sd = config.DATA_DIR, store.DATA_DIR
    config.DATA_DIR = td
    store.DATA_DIR = td
    info_msgs = []
    warn_msgs = []
    orig_info = QMessageBox.information
    orig_warn = QMessageBox.warning
    QMessageBox.information = staticmethod(lambda *a, **kw: info_msgs.append(a[2] if len(a) > 2 else ""))
    QMessageBox.warning = staticmethod(lambda *a, **kw: warn_msgs.append(a[2] if len(a) > 2 else ""))
    try:
        credentials.save_credentials("2400001", "sandi_lama_123")
        st_s = store.default_store("2400001")
        sv = SettingsView(lambda: st_s, lambda d: store.save(d))
        # Ganti NIM ke 2400099 dengan password kosong -> HARUS ditolak!
        sv.inp_nim.setText("2400099")
        sv.inp_pass.setText("")
        sv._save_creds()
        assert credentials.load_credentials() == {{"nim": "2400001", "password": "sandi_lama_123"}}
        assert any("nim baru" in m.lower() for m in info_msgs), info_msgs

        # NIM sama dengan password kosong -> reuse sandi lama diizinkan
        sv.inp_nim.setText("2400001")
        sv.inp_pass.setText("")
        sv._save_creds()
        assert credentials.load_credentials() == {{"nim": "2400001", "password": "sandi_lama_123"}}

        # Exception pada save_credentials tertangani dengan QMessageBox.warning
        orig_save = credentials.save_credentials
        credentials.save_credentials = lambda *a, **kw: (_ for _ in ()).throw(OSError("dpapi fail"))
        try:
            sv.inp_nim.setText("2400001")
            sv.inp_pass.setText("baru123")
            sv._save_creds()
            assert any("dpapi fail" in m.lower() for m in warn_msgs), warn_msgs
        finally:
            credentials.save_credentials = orig_save
    finally:
        QMessageBox.information = orig_info
        QMessageBox.warning = orig_warn
        config.DATA_DIR, store.DATA_DIR = old_d, old_sd

# 8. PdfView: _load_pixmap_safe via QImageReader + sanitize_filename CON/NUL
assert pdf_tools.sanitize_filename("CON").upper() != "CON.PDF"
assert pdf_tools.sanitize_filename("NUL").upper() != "NUL.PDF"
pv = PdfView()
def _chunk(ctype, data):
    return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)
ihdr = struct.pack(">IIBBBBB", 8, 6, 8, 6, 0, 0, 0)
rows = (b"\\x00" + b"\\x10\\x90\\xd0\\xff" * 8) * 6
png_bytes = b"\\x89PNG\\r\\n\\x1a\\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(rows)) + _chunk(b"IEND", b"")
with tempfile.TemporaryDirectory() as td:
    p = os.path.join(td, "sample.png")
    open(p, "wb").write(png_bytes)
    pm = pv.img_preview_canvas._load_pixmap_safe(p)
    assert not pm.isNull() and pm.width() == 8 and pm.height() == 6
pv.shutdown()
print("HARDENING DASHBOARD SETTINGS PDF OK")
"""
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0 and "HARDENING DASHBOARD SETTINGS PDF OK" in proc.stdout, (proc.stdout, proc.stderr)


def test_hardening_backend_resilience_and_parsers():
    """Regresi Critical #1/#2 & Important #7/#8/#9/#15/#16 & Minor #20/#22 pada store, academics, spot_parse, siak_parse, & pdf_tools."""
    import tempfile
    import config
    import pdf_tools
    import siak_parse

    # 1. Corrupt store JSON (non-dict, profile: null, syntax error) -> backup .corrupt-*.bak & fallback aman
    old_dir, old_sdir = config.DATA_DIR, store.DATA_DIR
    with tempfile.TemporaryDirectory() as tmp:
        config.DATA_DIR = tmp
        store.DATA_DIR = tmp
        try:
            for idx, payload in enumerate(("null", "[]", "{bad json", '{"user":"u","profile":null,"courses":null,"tugas":"x"}')):
                u = f"corrupt_{idx}"
                sp = store.store_path(u)
                os.makedirs(os.path.dirname(sp), exist_ok=True)
                with open(sp, "w", encoding="utf-8") as f:
                    f.write(payload)
                loaded = store.load(u)
                assert isinstance(loaded, dict)
                assert isinstance(loaded.get("profile"), dict)
                assert isinstance(loaded.get("courses"), list)
                assert isinstance(loaded.get("tugas"), list)
            baks = [fn for fn in os.listdir(tmp) if ".corrupt-" in fn and fn.endswith(".bak")]
            assert len(baks) >= 3, baks
        finally:
            config.DATA_DIR, store.DATA_DIR = old_dir, old_sdir

    # 2. academics.sort_tasks aman pada course=None / judul=None
    sorted_t = academics.sort_tasks([
        {"id": "1", "judul": None, "course": None, "done": False},
        {"id": "2", "judul": "B", "course": "PD", "done": False},
    ])
    assert len(sorted_t) == 2

    # 3. spot_parse: anti false-positive 'jawaban anda', Unicode digit '²', cap planned <= 24, koma deadline, protocol-relative URL
    html_fp = """
      <article class="tgs-item" data-tugas="501">
        <header><h4 class="tgs-nama">Makalah Mingguan</h4></header>
        <p>Silakan unggah jawaban anda sebelum tenggat waktu.</p>
        <div class="tgs-waktu"><dl><div><dt>Batas pengumpulan</dt><dd>14 Okt 2026, 10:20 WIB</dd></div></dl></div>
      </article>
    """
    tgs = spot_parse.parse_tugas_full(html_fp)
    assert len(tgs) == 1
    assert tgs[0]["submitted"] is False, tgs[0]
    assert tgs[0]["deadline_ts"] is not None, tgs[0]

    mon_bad = '<section class="mon-rekap"><ol class="mon-strip"><li><a class="mon-titik is-hadir">²</a></li><li><a class="mon-titik is-hadir">2026</a></li><li><a class="mon-titik is-hadir">1</a></li></ol></section>'
    mp = spot_parse.parse_monitoring(mon_bad)
    assert mp["planned"] <= 24 and len(mp["meetings"]) <= 24, mp

    mat_proto = '<div class="bjr-badan"><h4 class="bjr-nama">Drive Slide</h4><a href="//drive.google.com/file/d/abc">Buka</a></div>'
    mats = spot_parse.parse_materi(mat_proto)
    assert len(mats) == 1 and mats[0]["url"] == "https://drive.google.com/file/d/abc", mats

    # 4. siak_parse: Minggu didukung & jam invalid 99.99-88.88 ditolak
    siak_html = """
    <table>
      <tr><th>Hari</th><th>Jam</th><th>Mata Kuliah</th><th>Ruang</th></tr>
      <tr><td>Minggu</td><td>08.00 - 10.00</td><td>Praktikum Akhir Pekan</td><td>Lab 2</td></tr>
      <tr><td>Senin</td><td>99.99 - 88.88</td><td>Jam Rusak</td><td>R1</td></tr>
    </table>
    """
    parsed = siak_parse.parse_siak_schedule(siak_html)["schedule"]
    assert len(parsed) == 1 and parsed[0]["day"] == "Minggu", parsed

    # 5. pdf_tools: cancel_check melempar InterruptedError
    try:
        pdf_tools.images_to_pdf([{"name": "a.png", "bytes": b"123"}], cancel_check=lambda: True)
        raise AssertionError("Seharusnya melempar InterruptedError")
    except InterruptedError:
        pass


def test_knowledge_graph_deselect_on_empty_click_toggle_and_esc():
    """Regresi KnowledgeGraphCanvas + GraphView: klik area kosong / klik ulang titik / Esc / leaveEvent."""
    import subprocess
    code = """
import os
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QKeyEvent, QMouseEvent
from PySide6.QtWidgets import QApplication
from ui_qt.views_analytics import GraphView

app = QApplication([])
gv = GraphView()
gv.resize(900, 500)
gv.show()
app.processEvents()

kg = {
    'nodes': [
        {'id': 0, 'label': 'Worksheet 3 Graf', 'course': 'MATEMATIKA DISKRIT', 'x': 120, 'y': 120, 'url': 'https://spot.upi.edu/mhs/topik/1'},
        {'id': 1, 'label': 'Logika Proposisi', 'course': 'MATEMATIKA DISKRIT', 'x': 300, 'y': 220, 'url': ''},
    ],
    'edges': [{'a': 0, 'b': 1, 'w': 1.0}],
    'components': 1,
}
gv.update_data({'knowledge_graph': kg})
app.processEvents()

c = gv.canvas
pt0 = c._screen_pos(kg['nodes'][0])
empty_pt = QPointF(12.0, 12.0)

def click_at(pt):
    ev = QMouseEvent(QEvent.MouseButtonPress, pt, pt, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
    c.mousePressEvent(ev)
    app.processEvents()

# 1. Klik node 0 -> terpilih & inspektor menampilkan detail
click_at(pt0)
assert c._selected is not None and c._selected['id'] == 0
assert gv._selected_node_id == 0
assert 'Worksheet 3 Graf' in gv.lbl_insp.text()

# 2. Klik area kosong -> seleksi lepas & inspektor kembali default
click_at(empty_pt)
assert c._selected is None
assert gv._selected_node_id is None
assert 'klik salah satu titik' in gv.lbl_insp.text().lower()

# 3. Klik node 0 lalu klik node 0 lagi -> toggle lepas
click_at(pt0)
assert c._selected is not None and gv._selected_node_id == 0
click_at(pt0)
assert c._selected is None and gv._selected_node_id is None

# 4. Klik node 0 lalu tekan Esc -> lepas seleksi
click_at(pt0)
assert c._selected is not None
c.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier))
app.processEvents()
assert c._selected is None and gv._selected_node_id is None

# 5. Hover lalu leaveEvent -> hover bersih
c._hover = kg['nodes'][0]
c.leaveEvent(QEvent(QEvent.Leave))
assert c._hover is None

# 6. Responsivitas chip mata kuliah: windowed (kompak) vs fullscreen (lebar penuh tanpa potong 24 char)
from PySide6.QtWidgets import QPushButton
courses = [
    'PENDIDIKAN AGAMA ISLAM',
    'PENDIDIKAN BAHASA INDONESIA',
    'PENDIDIKAN PANCASILA',
    'KETERAMPILAN BERBAHASA INGGRIS',
    'FISIKA',
    'MATEMATIKA DISKRIT',
    'PEMROGRAMAN DASAR',
]
nodes_full = [{'id': i, 'label': f'M{i}', 'course': courses[i % len(courses)], 'x': 60 + i, 'y': 60 + i, 'url': ''} for i in range(14)]
gv.update_data({'knowledge_graph': {'nodes': nodes_full, 'edges': [], 'components': 7}})

gv.resize(1160, 620)
app.processEvents()
assert gv._chip_wide is False
w_btns = [gv.chip_lay.itemAt(i).widget() for i in range(gv.chip_lay.count()) if isinstance(gv.chip_lay.itemAt(i).widget(), QPushButton)]
assert any('…' in b.text() for b in w_btns), [b.text() for b in w_btns]

gv.resize(1820, 860)
app.processEvents()
assert gv._chip_wide is True
f_btns = [gv.chip_lay.itemAt(i).widget() for i in range(gv.chip_lay.count()) if isinstance(gv.chip_lay.itemAt(i).widget(), QPushButton)]
assert any(b.text() == 'PENDIDIKAN BAHASA INDONESIA' for b in f_btns), [b.text() for b in f_btns]
assert any(b.text() == 'KETERAMPILAN BERBAHASA INGGRIS' for b in f_btns), [b.text() for b in f_btns]
assert all(b.property('wide') is True for b in f_btns)

print('KG DESELECT OK')
"""
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0 and "KG DESELECT OK" in proc.stdout, (proc.stdout, proc.stderr)


def test_radar_jadwal_kuliah_dropdown_and_jadwal_belajar():
    """Regresi kartu Jadwal Kuliah (dropdown matkul SPOT + custom + ruang) & Jadwal Belajar (mandiri + bentrok + rekomendasi + Pakai)."""
    import subprocess
    repo_dir = os.path.dirname(os.path.abspath(__file__))
    code = f"""
import os, sys
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, {repo_dir!r})
from PySide6.QtCore import QTime
from PySide6.QtWidgets import QApplication, QLabel, QPushButton
from ui_qt.views_analytics import RadarView, _CUSTOM_COURSE_KEY

app = QApplication([])
st = {{
    'user': '2400001',
    'profile': {{}},
    'courses': [
        {{'id': 'c1', 'nama': 'PEMROGRAMAN DASAR', 'sks': 4, 'meetings': ['h']}},
        {{'id': 'c2', 'nama': 'FISIKA', 'sks': 3, 'meetings': ['h']}},
    ],
    'schedule': [],
    'study_schedule': [],
    'tugas': [],
    'materi': [],
}}
rv = RadarView(lambda: st, lambda d: None)
rv.refresh_local()

# 1. Tidak ada tombol Tarik dari SIAK; dropdown terisi matkul SPOT + opsi custom
assert not hasattr(rv, 'btn_siak')
cb_items = [rv.sch_course_cb.itemData(i) for i in range(rv.sch_course_cb.count())]
assert 'PEMROGRAMAN DASAR' in cb_items and 'FISIKA' in cb_items and cb_items[-1] == _CUSTOM_COURSE_KEY, cb_items
assert rv.sch_course.isHidden() is True

# 1b. Saat Jadwal Kuliah masih kosong -> TIDAK boleh menampilkan rekomendasi slot belajar dulu
rv.update_data({{
    'wrapped': {{'total_courses': 2, 'tot_held': 2, 'attendance_pct': 100}},
    'doomsday': {{'overall_pass_pct': 100, 'courses': []}},
    'study_schedule': [{{'day': 'Rabu', 'slot': '19:00', 'course': 'PEMROGRAMAN DASAR'}}],
}})
assert [b for b in rv.study_card.findChildren(QPushButton) if b.text() == '+ Pakai'] == []
empty_rec_lbls = ' '.join(lbl.text() for lbl in rv.study_card.findChildren(QLabel))
assert 'isi jadwal kuliah' in empty_rec_lbls.lower(), empty_rec_lbls

# 2. Tambah Jadwal Kuliah dari dropdown + ruang manual
rv.sch_course_cb.setCurrentIndex(rv.sch_course_cb.findData('PEMROGRAMAN DASAR'))
rv.sch_room.setText('Lab Kom 1')
rv.sch_day.setCurrentText('Senin')
rv.sch_start.setTime(QTime(8, 0))
rv.sch_end.setTime(QTime(10, 0))
rv._add_schedule()
assert len(st['schedule']) == 1 and st['schedule'][0]['course'] == 'PEMROGRAMAN DASAR' and st['schedule'][0]['room'] == 'Lab Kom 1'

# 3. Pilih '+ Ketik mata kuliah lain...' -> input manual muncul & tersimpan
rv.sch_course_cb.setCurrentIndex(rv.sch_course_cb.findData(_CUSTOM_COURSE_KEY))
assert rv.sch_course.isHidden() is False
rv.sch_course.setText('KULIAH UMUM AI')
rv.sch_room.setText('Auditorium')
rv.sch_day.setCurrentText('Selasa')
rv._add_schedule()
assert len(st['schedule']) == 2 and st['schedule'][1]['course'] == 'KULIAH UMUM AI'

# 4. Tambah Jadwal Belajar yang bentrok jam kuliah Senin 08:00-10:00 -> muncul badge 'Bentrok Kuliah'
rv.st_course_cb.setCurrentIndex(rv.st_course_cb.findData('FISIKA'))
rv.st_day.setCurrentText('Senin')
rv.st_start.setTime(QTime(9, 0))
rv.st_end.setTime(QTime(10, 30))
rv._add_study_schedule()
assert len(st['study_schedule']) == 1 and st['study_schedule'][0]['course'] == 'FISIKA'
study_lbls = [lbl.text() for lbl in rv.study_card.findChildren(QLabel)]
assert 'Bentrok Kuliah' in study_lbls, study_lbls

# 5. Rekomendasi C++ anti-bentrok -> klik '+ Pakai' langsung masuk ke study_schedule & jadi 'Terpasang'
rv.update_data({{
    'wrapped': {{'total_courses': 2, 'tot_held': 2, 'attendance_pct': 100}},
    'doomsday': {{'overall_pass_pct': 100, 'courses': []}},
    'study_schedule': [{{'day': 'Rabu', 'slot': '19:00', 'course': 'PEMROGRAMAN DASAR'}}],
}})
use_btns = [b for b in rv.study_card.findChildren(QPushButton) if b.text() == '+ Pakai']
assert len(use_btns) == 1
use_btns[0].click()
app.processEvents()
assert len(st['study_schedule']) == 2
assert st['study_schedule'][1]['day'] == 'Rabu' and st['study_schedule'][1]['start'] == '19:00' and st['study_schedule'][1]['end'] == '20:30'
done_btns = [b for b in rv.study_card.findChildren(QPushButton) if b.text() == 'Terpasang']
assert len(done_btns) == 1 and not done_btns[0].isEnabled()

# 6. Hapus jadwal belajar berfungsi
sid = st['study_schedule'][0]['id']
rv._remove_study_schedule(sid)
assert len(st['study_schedule']) == 1

rv.shutdown()
print('RADAR JADWAL BELAJAR OK')
"""
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0 and "RADAR JADWAL BELAJAR OK" in proc.stdout, (proc.stdout, proc.stderr)


def test_download_confirm_save_as_unduhan_view_and_reset_account():
    """Regresi konfirmasi+SaveAs unduhan, riwayat UnduhanView, & Hapus Data Akun (Reset Fresh) di SettingsView."""
    import subprocess
    repo_dir = os.path.dirname(os.path.abspath(__file__))
    code = f"""
import os, sys, tempfile
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, {repo_dir!r})
from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtWebEngineCore import QWebEngineDownloadRequest
from PySide6.QtWidgets import QApplication, QFileDialog, QLabel, QMessageBox, QPushButton
import config, credentials, store
from ui_qt.portal_panel import PortalPanel
from ui_qt.views_main import UnduhanView
from ui_qt.views_tools import SettingsView

qa = QApplication(sys.argv)

class _FakeReq(QObject):
    stateChanged = Signal(object)
    def __init__(self, pg, fname, url_s):
        super().__init__()
        self._pg = pg
        self._fn = fname
        self._url = QUrl(url_s)
        self.cancelled = False
        self.accepted = False
        self.dl_dir = ""
        self.dl_name = ""
    def page(self):
        return self._pg
    def downloadFileName(self):
        return self._fn
    def url(self):
        return self._url
    def setDownloadDirectory(self, d):
        self.dl_dir = d
    def setDownloadFileName(self, n):
        self.dl_name = n
    def accept(self):
        self.accepted = True
    def cancel(self):
        self.cancelled = True

old_d, old_sd = config.DATA_DIR, store.DATA_DIR
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
    config.DATA_DIR = td
    store.DATA_DIR = td
    panel = PortalPanel("https://spot.upi.edu/mhs")
    orig_q = QMessageBox.question
    orig_w = QMessageBox.warning
    orig_save_dlg = QFileDialog.getSaveFileName
    recorded = []
    panel.downloadRecorded.connect(lambda r: recorded.append(r))
    try:
        # 1. User tolak konfirmasi unduh -> cancel & tidak buka dialog Save
        save_calls = []
        QMessageBox.question = staticmethod(lambda *a, **kw: QMessageBox.No)
        QFileDialog.getSaveFileName = staticmethod(lambda *a, **kw: (save_calls.append(a), ("", ""))[1])
        r1 = _FakeReq(panel.page_obj, "materi1.pdf", "https://spot.upi.edu/mhs/dl/1")
        panel._on_download_requested(r1)
        assert r1.cancelled is True and r1.accepted is False and save_calls == []

        # 2. User setuju konfirmasi, tapi batal di dialog Save As -> cancel
        QMessageBox.question = staticmethod(lambda *a, **kw: QMessageBox.Yes)
        QFileDialog.getSaveFileName = staticmethod(lambda *a, **kw: ("", ""))
        r2 = _FakeReq(panel.page_obj, "materi2.pdf", "https://spot.upi.edu/mhs/dl/2")
        panel._on_download_requested(r2)
        assert r2.cancelled is True and r2.accepted is False

        # 3. User setuju & pilih lokasi simpan custom -> accept + DownloadCompleted catat record
        custom_dir = os.path.join(td, "Kuliahku")
        custom_file = os.path.join(custom_dir, "Pertemuan_7.pdf")
        QFileDialog.getSaveFileName = staticmethod(lambda *a, **kw: (custom_file, "Semua Berkas (*.*)"))
        r3 = _FakeReq(panel.page_obj, "materi3.pdf", "https://spot.upi.edu/mhs/dl/3")
        panel._on_download_requested(r3)
        assert r3.accepted is True and r3.cancelled is False
        assert r3.dl_dir == custom_dir and r3.dl_name == "Pertemuan_7.pdf"
        with open(custom_file, "wb") as f:
            f.write(b"%PDF-1.4 sample")
        r3.stateChanged.emit(QWebEngineDownloadRequest.DownloadCompleted)
        qa.processEvents()
        assert len(recorded) == 1
        rec = recorded[0]
        assert rec["filename"] == "Pertemuan_7.pdf"
        assert os.path.normcase(rec["path"]) == os.path.normcase(os.path.abspath(custom_file))
        assert rec["source_url"] == "https://spot.upi.edu/mhs/dl/3"
        assert rec["size_bytes"] > 0

        # 4. UnduhanView tampilkan nama file, path, sumber, & filter pencarian + hapus riwayat (file tetap aman)
        st = store.default_store("2400001")
        st["downloads"] = [rec]
        store.save(st)
        uv = UnduhanView(lambda: st, lambda d: store.save(d))
        uv.refresh()
        all_txt = " ".join(lbl.text() for lbl in uv.findChildren(QLabel))
        assert "Pertemuan_7.pdf" in all_txt and custom_dir in all_txt and "spot.upi.edu/mhs/dl/3" in all_txt and "Tersedia" in all_txt, all_txt
        uv._clear_history()
        assert st["downloads"] == []
        assert os.path.isfile(custom_file), "File asli di disk TIDAK boleh terhapus saat bersihkan riwayat"
        uv.shutdown()

        # 5. SettingsView._reset_account_data(): hapus creds.dpapi + data-<NIM>.json + data-default.json
        credentials.save_credentials("2400001", "rahasia123")
        store.save(store.default_store("2400001"))
        store.save(store.default_store("default"))
        assert os.path.isfile(store.store_path("2400001"))
        assert os.path.isfile(store.store_path("default"))

        cleared_ev = []
        sv = SettingsView(lambda: store.load("2400001"), lambda d: store.save(d))
        sv.accountDataCleared.connect(lambda: cleared_ev.append(True))

        # Batal di konfirmasi -> data tetap ada
        QMessageBox.warning = staticmethod(lambda *a, **kw: QMessageBox.No)
        sv._reset_account_data()
        assert credentials.load_credentials() is not None
        assert os.path.isfile(store.store_path("2400001"))
        assert cleared_ev == []

        # Konfirmasi Yes -> creds + JSON terhapus & sinyal terpicu
        QMessageBox.warning = staticmethod(lambda *a, **kw: QMessageBox.Yes)
        sv._reset_account_data()
        assert credentials.load_credentials() is None
        assert not os.path.exists(store.store_path("2400001"))
        assert not os.path.exists(store.store_path("default"))
        assert cleared_ev == [True]
        assert sv.inp_nim.text() == ""
    finally:
        QMessageBox.question = orig_q
        QMessageBox.warning = orig_w
        QFileDialog.getSaveFileName = orig_save_dlg
        panel.shutdown()
        PortalPanel.shutdown_profile()
        config.DATA_DIR, store.DATA_DIR = old_d, old_sd

print("DOWNLOAD UNDUHAN RESET ACCOUNT OK")
"""
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0 and "DOWNLOAD UNDUHAN RESET ACCOUNT OK" in proc.stdout, (proc.stdout, proc.stderr)


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    failed = 0
    for fn in fns:
        try:
            fn()
            print(f"PASS {fn.__name__}")
        except AssertionError as e:
            failed += 1
            print(f"FAIL {fn.__name__}: {e}")
        except Exception as e:
            failed += 1
            print(f"ERROR {fn.__name__}: {type(e).__name__}: {e}")
    print(f"\n{len(fns)-failed}/{len(fns)} lulus")
    sys.exit(1 if failed else 0)
