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
    # present=3 -> 3*100/75 = 4 total bolos diperbolehkan -> 4-6 = -2 -> clamp 0
    assert s["max_alpha_left"] == 0


def test_attendance_aman():
    course = {
        "nama": "Kalkulus", "planned": 16, "min_pct": 75,
        "meetings": ["h"] * 10 + [""] * 6,
    }
    s = academics.attendance_summary(course)
    assert s["pct"] == 100
    assert s["danger"] is False
    assert s["max_alpha_left"] == 3  # 10*100/75 = 13.33 -> 13-10 = 3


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
            r1 = sess.begin(False)
            assert r1["ok"] is True
            mhs_html = (
                '<p class="profile-text">BUDI SANTOSO 2607775</p>'
                '<table><tr><td>TR200</td><td><a href="/mhs/dashboard/12345">Algoritma</a></td>'
                '<td>3</td><td>Dosen A</td><td>2026/2027</td></tr></table>'
            )
            r2 = sess.handle_mhs(mhs_html)
            assert r2["ok"] is True and len(r2["next"]) == 1
            crs_html = '<a href="/mhs/topik/12345/999">Detail</a>'
            r3 = sess.handle_course("12345", "Algoritma", crs_html)
            assert r3["ok"] is True and len(r3["next"]) == 2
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
            assert st["user"] == "2607775"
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
            assert credentials.save_credentials("2607775", "rahasia123") is True
            loaded = credentials.load_credentials()
            assert loaded == {"nim": "2607775", "password": "rahasia123"}
            assert credentials.detect_initial_user() == "2607775"
            credentials.clear_credentials()
            assert credentials.load_credentials() is None

            st = store.default_store("2607775")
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
        '<p class="profile-text">GHEYSAR VATTAN 2607775</p>'
        '<table><tr><td>KU100</td><td><a href="/mhs/dashboard/2610008867">PAI</a></td>'
        '<td>2</td><td>Dr. Arif</td><td>2026/2027</td></tr></table>'
    )
    assert spot_parse.extract_student_name(mhs) == "GHEYSAR VATTAN"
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
            st = store.default_store("2607775")
            st["materi"] = [{"judul": "Slide Rekursif", "url": "https://spot.upi.edu/mhs/url/1", "course": "PD"}]
            store.save(st)
            sess = portal_sync.SpotSyncSession("2607775")
            assert sess.begin(background=False)["ok"] is True
            # Simulasikan sync gagal/parsial tanpa topik yang terambil
            res = sess.finish()
            assert res["ok"] is True
            reloaded = store.load("2607775")
            assert len(reloaded["materi"]) == 1 and reloaded["materi"][0]["judul"] == "Slide Rekursif"
        finally:
            config.DATA_DIR = old_dir
            store.DATA_DIR = old_store_dir


def test_portal_sync_dump_rotation():
    import tempfile
    import portal_sync
    old_dump = portal_sync.DUMP_DIR
    old_max = portal_sync.MAX_DUMP_FILES
    with tempfile.TemporaryDirectory() as tmp:
        portal_sync.DUMP_DIR = tmp
        portal_sync.MAX_DUMP_FILES = 5
        try:
            for i in range(9):
                portal_sync._dump_html(f"f{i}.html", f"<p>{i}</p>")
            files = os.listdir(tmp)
            assert len(files) <= 5, files
        finally:
            portal_sync.DUMP_DIR = old_dump
            portal_sync.MAX_DUMP_FILES = old_max


def test_qt_ui_regressions_and_pdf_table_width():
    import subprocess
    code = r"""
import os, sys
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, r'G:\01_CODING\upi-hub\upi-hub-uas')
from PySide6.QtGui import QTextLength
from PySide6.QtWidgets import QApplication, QCheckBox, QPushButton
from docs.generate_reports import PdfBuilder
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
st = {
    "tugas": [{"id": "1:1", "judul": "Tugas Uji", "course": "PD", "done": False, "status": "belum"}],
    "courses": [{
        "id": "spot_1", "nama": "PD", "sks": 3, "planned": 4, "min_pct": 75,
        "meetings": ["h", "", "", ""], "spot_meetings": ["h", "", "", ""],
    }],
}
tv = TugasView(lambda: st, lambda d: None)
tv.refresh()
cbs = tv.findChildren(QCheckBox)
assert len(cbs) == 1
cbs[0].setChecked(True)
assert st["tugas"][0]["done"] is True, st["tugas"][0]

# 3. AbsensiView SPOT lock disables filled meeting 1 and leaves empty meeting 2 enabled
av = AbsensiView(lambda: st, lambda d: None)
av.refresh()
slot_btns = [btn for btn in av.findChildren(QPushButton) if "\n" in btn.text()]
assert len(slot_btns) >= 2
assert slot_btns[0].isEnabled() is False, "Meeting 1 should be SPOT-locked"
assert slot_btns[1].isEnabled() is True, "Meeting 2 should remain editable"
print("QT REGRESSION OK")
"""
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0 and "QT REGRESSION OK" in proc.stdout, (proc.stdout, proc.stderr)


def test_portal_fetch_waits_past_js_null_pending():
    """Regresi: di PySide6, JS null -> Python '' (bukan None); fetch tidak boleh batal di 40ms pertama."""
    import subprocess
    code = r"""
import os, sys
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, r'G:\01_CODING\upi-hub\upi-hub-uas')
from PySide6 import QtWebEngineWidgets
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from ui_qt.portal_panel import PortalPanel

app = QApplication(sys.argv)
panel = PortalPanel("about:blank")
got = {"html": None}

def on_loaded(ok):
    # Override window.fetch di halaman about:blank agar merespons setelah 250ms (> interval poll 40ms)
    stub = '''
    window.fetch = function(url, opts) {
      return new Promise(function(resolve) {
        setTimeout(function() {
          resolve({
            ok: true,
            status: 200,
            text: function() { return Promise.resolve('<html><body>DASHBOARD_SPOT_OK</body></html>'); }
          });
        }, 250);
      });
    };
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
assert got["html"] and "DASHBOARD_SPOT_OK" in got["html"], f"Expected HTML, got {got['html']!r}"
print("FETCH WAIT OK")
"""
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0 and "FETCH WAIT OK" in proc.stdout, (proc.stdout, proc.stderr)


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
