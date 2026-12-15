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
    assert s["sakit"] == 1 and s["izin"] == 1 and s["alpa"] == 1
    assert s["pct"] == 50
    assert s["danger"] is True
    # planned=16, min=75% -> butuh minimal 12 hadir (maks 4 absen); sudah absen 3 -> sisa jatah 1
    assert s["max_alpha_left"] == 1

    # Kasus melebihi batas absen (5 absen dari 16 planned min 75%) -> sisa 0
    course_over = {
        "nama": "Fisika", "planned": 16, "min_pct": 75,
        "meetings": ["h"] + ["a"] * 5 + [""] * 10,
    }
    assert academics.attendance_summary(course_over)["max_alpha_left"] == 0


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
            assert att["sks"] == 3 and len(att["meetings"]) == 6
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
        "meetings": ["h", "i", "s", ""],
        "spot_meetings": ["h", "", "", ""],
        "manual_attendance": True,
    }]
    mon_html = (
        '<section class="mon-rekap"><ol class="mon-strip">'
        '<li><a class="mon-titik is-hadir">1</a></li>'
        '<li><a class="mon-titik is-tidak">2</a></li>'
        '<li><span class="mon-titik is-belum">3</span></li>'
        '<li><span class="mon-titik is-terkunci">4</span></li>'
        '</ol></section>'
    )
    scraper.apply_scrape(st, {"monitoring": {"12345": mon_html}}, background=False)
    c = st["courses"][0]
    # Pertemuan 1 & 2 dari SPOT mengunci slot (menimpa editan manual 'i'),
    # sedangkan pertemuan 3 yang kosong di SPOT tetap mempertahankan 's' manual.
    assert c["spot_meetings"] == ["h", "a", "", ""], c["spot_meetings"]
    assert c["meetings"] == ["h", "a", "s", ""], c["meetings"]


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

    assert config.APP_VERSION == "1.0.1"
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


def test_whatif_view_error_handling_and_siak_host_check():
    import inspect
    import subprocess
    from ui_qt.portal_panel import PortalPanel

    # 1. fetch_siak_jadwal harus cek hostname ketat (bukan substring keycloak / /cas/login)
    src = inspect.getsource(PortalPanel.fetch_siak_jadwal)
    assert "hostname.toLowerCase()" in src, src
    assert "sso.upi.edu" in src and "periksa.upi.edu" in src, src
    assert "keycloak" not in src.lower() and "/cas/login" not in src.lower(), src

    # 2. WhatIfView._run() aman saat engine_bridge.whatif_attendance gagal/timeout
    repo_dir = os.path.dirname(os.path.abspath(__file__))
    code = f"""
import os, sys
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, {repo_dir!r})
from PySide6.QtWidgets import QApplication
import engine_bridge
from ui_qt.views_analytics import WhatIfView

qa = QApplication(sys.argv)
st = {{
    "courses": [{{
        "id": "c1", "nama": "Pemrograman Dasar", "sks": 4, "planned": 16, "min_pct": 75,
        "meetings": ["h", "h", "a", ""],
    }}],
}}
wv = WhatIfView(lambda: st)
wv.refresh_courses()

orig = engine_bridge.whatif_attendance
try:
    engine_bridge.whatif_attendance = lambda *a, **kw: {{"ok": False, "error": "timeout"}}
    wv._run()
    assert wv.lbl_pct.text() == "-", wv.lbl_pct.text()
    assert "timeout" in wv.lbl_detail.text().lower(), wv.lbl_detail.text()

    engine_bridge.whatif_attendance = lambda *a, **kw: None
    wv._run()
    assert wv.lbl_pct.text() == "-", wv.lbl_pct.text()
    assert "gagal" in wv.lbl_detail.text().lower(), wv.lbl_detail.text()
finally:
    engine_bridge.whatif_attendance = orig
print("WHATIF ERROR GUARD OK")
"""
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0 and "WHATIF ERROR GUARD OK" in proc.stdout, (proc.stdout, proc.stderr)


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

# 3. AbsensiView SPOT lock disables filled meeting 1, leaves meeting 2 enabled, and uses QGridLayout
av = AbsensiView(lambda: st, lambda d: None)
av.refresh()
slot_btns = [btn for btn in av.findChildren(QPushButton) if "\\n" in btn.text()]
assert len(slot_btns) >= 2
assert slot_btns[0].isEnabled() is False, "Meeting 1 should be SPOT-locked"
assert slot_btns[1].isEnabled() is True, "Meeting 2 should remain editable"
assert len(av.findChildren(QGridLayout)) >= 1, "AbsensiView should use QGridLayout"

# 4. NavRail fits all 6 buttons cleanly at compact height 450px
rail = NavRail()
rail.resize(78, 450)
_, _, items = rail._compute_layout()
assert len(items) == 6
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
from ui_qt.views_analytics import GraphView, OptimizerView, RadarView, WhatIfView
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
tv.inp_m_judul.setText("Review Bab 4")
tv._add_manual_task()
assert len(st["tugas"]) == 1 and st["tugas"][0]["source"] == "manual", st["tugas"]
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

# WhatIfView empty state ramah
wv_empty = WhatIfView(lambda: empty_st)
wv_empty._run()
assert "Belum ada mata kuliah" in wv_empty.lbl_name.text()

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

    # 1. config.py bersih dari konstanta HTTP server lama, pakai DUMP_DIR & APP_VERSION 1.0.1
    assert config.APP_VERSION == "1.0.1"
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

    # 3. docs/generate_reports.py memuat jalur installer v1.0.1 + SmartScreen & bebas label meta terlarang
    gen_path = os.path.join(docs_dir, "generate_reports.py")
    gen_src = open(gen_path, encoding="utf-8").read()
    assert "UPI-Hub-Setup-1.0.1.exe" in gen_src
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

h = upi_app.acquire_app_mutex("UPIHubAppMutex_Test")
assert h is not None
upi_app.release_app_mutex(h)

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
