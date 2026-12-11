"""UPI-Hub server: otak aplikasi (Python murni).

- Menyajikan UI lokal (ui/*.html + aset) di http://127.0.0.1:8765
- API JSON untuk UI & host C++:
    GET  /api/state            -> seluruh data dashboard (tugas, materi, absensi, IPK)
    POST /api/credentials      -> simpan kredensial (DPAPI)
    GET  /api/credentials      -> baca kredensial (hanya token host)
    DELETE /api/credentials    -> hapus
    POST /api/task-done        -> centang tugas
    POST /api/notify-toggle    -> on/off notifikasi
    POST /api/course/add       -> tambah matkul (nama, sks, grade)
    POST /api/course/update    -> ubah matkul (grade/sks/meetings/min_pct/planned)
    POST /api/course/remove    -> hapus matkul
    POST /api/meeting/set      -> set status pertemuan (h/s/i/a/kosong)
    POST /api/profile          -> profil + riwayat semester + target IPK
    GET  /api/project          -> proyeksi IPK skenario
    GET  /api/needed           -> rata-rata minimum menuju target IPK
    POST /api/scrape/begin     -> host mulai sesi scrape; server kirim daftar URL
    POST /api/scrape/push      -> host kirim hasil fetch (JSON pages)
- Token autentikasi host<->server via %TEMP%/upi-hub/token.txt

C++ hanya jendela + webview; semua logika di sini.
"""
import base64
import ctypes
import ctypes.wintypes as wt
import json
import os
import secrets
import sys
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, unquote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import academics  # noqa: E402
import config  # noqa: E402
import engine_bridge  # noqa: E402
import pdf_tools  # noqa: E402
import scraper  # noqa: E402
import siak_parse  # noqa: E402
import spot_parse  # noqa: E402
import store  # noqa: E402

UI_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui")

# ------------------------------------------------------------------
# DPAPI (kredensial)
# ------------------------------------------------------------------


class DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(data: bytes) -> DATA_BLOB:
    buf = ctypes.create_string_buffer(data, len(data))
    return DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))


def _unblob(blob: DATA_BLOB) -> bytes:
    return ctypes.string_at(blob.pbData, blob.cbData)


def protect(data: bytes) -> bytes:
    out = DATA_BLOB()
    ok = ctypes.windll.crypt32.CryptProtectData(
        ctypes.byref(_blob(data)), None, None, None, None, 0, ctypes.byref(out))
    if not ok:
        raise ctypes.WinError()
    return _unblob(out)


def unprotect(data: bytes) -> bytes:
    out = DATA_BLOB()
    ok = ctypes.windll.crypt32.CryptUnprotectData(
        ctypes.byref(_blob(data)), None, None, None, None, 0, ctypes.byref(out))
    if not ok:
        raise ctypes.WinError()
    return _unblob(out)


CRED_FILE = os.path.join(config.DATA_DIR, "creds.bin")


def save_credentials(nim: str, password: str) -> bool:
    os.makedirs(config.DATA_DIR, exist_ok=True)
    payload = json.dumps({"nim": nim, "password": password}).encode()
    with open(CRED_FILE, "wb") as f:
        f.write(protect(payload))
    return True


def load_credentials():
    try:
        with open(CRED_FILE, "rb") as f:
            return json.loads(unprotect(f.read()))
    except FileNotFoundError:
        return None
    except Exception:
        return None


def clear_credentials():
    try:
        os.remove(CRED_FILE)
    except FileNotFoundError:
        pass


# ------------------------------------------------------------------
# State global server
# ------------------------------------------------------------------

STATE = {
    "token": "",
    "user": "default",
    "scraping": False,
    "scrape_session": None,  # dict plan + hasil terkumpul
    "last_error": None,
    "notify_queue": [],      # notifikasi menunggu diambil host
    "ui_sync_requested": False,
    "ui_siak_sync_requested": False,
    "last_siak_status": None,
    "log": [],
}


def log(msg: str):
    line = f"[{datetime.now().strftime('%H:%M:%S')}] {msg}"
    STATE["log"].append(line)
    del STATE["log"][:-200]
    print(line, flush=True)


def current_user() -> str:
    return STATE["user"] or "default"


def get_store() -> dict:
    return store.load(current_user())


def save_store(data: dict):
    store.save(data)
    STATE["user"] = data.get("user") or STATE["user"]


# ------------------------------------------------------------------
# UI files
# ------------------------------------------------------------------

MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".svg": "image/svg+xml",
    ".woff2": "font/woff2",
}


def read_ui(name: str):
    # cegah path traversal
    name = os.path.basename(name)
    path = os.path.join(UI_DIR, name)
    if not os.path.isfile(path):
        return None, None
    ext = os.path.splitext(name)[1].lower()
    with open(path, "rb") as f:
        return f.read(), MIME.get(ext, "application/octet-stream")


def read_asset(rel_path: str):
    """Sajikan aset statis di bawah ui/assets/ secara aman (anti path traversal)."""
    assets_root = os.path.realpath(os.path.join(UI_DIR, "assets"))
    rel = rel_path.lstrip("/").replace("/", os.sep)
    target = os.path.realpath(os.path.join(assets_root, rel))
    if target != assets_root and not target.startswith(assets_root + os.sep):
        return None, None
    if not os.path.isfile(target):
        return None, None
    ext = os.path.splitext(target)[1].lower()
    if ext not in (".svg", ".png", ".ico"):
        return None, None
    with open(target, "rb") as f:
        return f.read(), MIME.get(ext, "application/octet-stream")


# ------------------------------------------------------------------
# Scrape session (host C++ melakukan fetch, server memandu)
# Port diag() + dump() dari main.rs Tauri 1.2: tiap langkah dicatat,
# tiap HTML disimpan ke %TEMP%\upi-hub\dump\ untuk forensik.
# ------------------------------------------------------------------

DUMP_DIR = os.path.join(os.path.dirname(config.TOKEN_FILE), "dump")


def diag(msg: str):
    log(msg)


def dump_html(name: str, html: str):
    try:
        os.makedirs(DUMP_DIR, exist_ok=True)
        with open(os.path.join(DUMP_DIR, name), "w", encoding="utf-8") as f:
            f.write(html or "")
    except OSError:
        pass


def scrape_begin(background: bool):
    """Buat rencana scrape. Server tidak bisa fetch sendiri (Cloudflare),
    jadi ia menyusun daftar URL dan menunggu host mengirim HTML."""
    # Sesungan sesi nyangkut (host crash/timeout sebelum finish): kalau sesi
    # lama lebih tua dari 10 menit, buang dan mulai baru.
    old = STATE.get("scrape_session")
    if old and STATE.get("scraping"):
        age = time.time() - old.get("started", 0)
        if age > 600:
            diag(f"sesi scrape lama nyangkut {int(age)} dtk -> dibuang")
            STATE["scraping"] = False

    if STATE["scraping"]:
        return {"ok": False, "error": "scrape sedang berjalan"}

    STATE["scraping"] = True
    diag(f"=== scrape mulai (bg={background}) ===")
    STATE["scrape_session"] = {
        "background": background,
        "phase": "mhs",       # tunggu html /mhs
        "pages": {"courses": {}, "topics": {}},
        "queued": [],         # antrian URL berikutnya untuk host
        "started": time.time(),
        "seq": 0,             # penomoran dump
    }
    return {"ok": True, "next": [{"kind": "mhs", "url": config.SPOT_URL + "mhs"}]}


def scrape_handle_mhs(html: str):
    sess = STATE["scrape_session"]
    if not sess:
        return {"ok": False, "error": "no session"}
    sess["seq"] = sess.get("seq", 0) + 1
    dump_html(f"{int(sess['started'])}-1-mhs.html", html)
    diag(f"GET /mhs -> {len(html)} byte")

    if "sso.upi.edu/cas/login" in html or "periksa.upi.edu" in html:
        diag("/mhs berisi redirect login -> sesi habis")
        STATE["scrape_session"] = None
        STATE["scraping"] = False
        STATE["last_error"] = "Sesi SPOT habis. Login ulang di tab SPOT lalu coba lagi."
        return {"ok": False, "error": STATE["last_error"], "done": True}

    nim = spot_parse.extract_nim(html)
    diag(f"NIM terdeteksi: {nim or '(tidak ada)'}")
    if nim:
        STATE["user"] = nim
    sess["pages"]["mhs"] = html

    # kumpulkan link matkul dari /mhs
    courses = []
    seen = set()
    if spot_parse.BeautifulSoup is not None:
        doc = spot_parse.BeautifulSoup(html, "html.parser")
        base = config.SPOT_URL.rstrip("/")
        for a in doc.select('a[href*="/mhs/dashboard/"]'):
            href = a.get("href") or ""
            if href.startswith("/"):
                href = base + href
            cid = spot_parse.course_id(href)
            if not cid or cid in seen:
                continue
            seen.add(cid)
            name = spot_parse.text_of(a) or href
            courses.append({"cid": cid, "name": name, "url": href})
    courses = courses[:30]
    diag(f"matkul terdeteksi: {len(courses)} -> {[c['name'] for c in courses][:6]}")

    if not courses:
        dump_html(f"{int(sess['started'])}-1-mhs-NOCOURSE.html", html)
        diag("PERINGATAN: 0 matkul! /mhs mungkin bukan halaman daftar (login redirect "
             "atau layout berubah). HTML disimpan di dump untuk diperiksa.")

    sess["courses"] = courses
    next_jobs = [{"kind": "course", "cid": c["cid"], "name": c["name"], "url": c["url"]}
                 for c in courses]
    sess["phase"] = "courses"
    return {"ok": True, "next": next_jobs}


def scrape_handle_course(cid: str, name: str, html: str):
    sess = STATE["scrape_session"]
    if not sess:
        return {"ok": False, "error": "no session"}
    sess["seq"] = sess.get("seq", 0) + 1
    dump_html(f"{int(sess['started'])}-2-course-{cid}.html", html)
    diag(f"  {name}: {len(html)} byte")
    sess["pages"]["courses"][cid] = {"name": name, "html": html}

    tids = spot_parse.topic_ids(html, cid)
    diag(f"  {name}: topik = {tids}")
    # pada background check, lewati topik yang tugasnya sudah selesai semua
    st = get_store()
    background = sess.get("background")
    jobs = []
    for tid in tids:
        if background:
            topic_tasks = [t for t in st["tugas"] if t.get("cid") == cid and t.get("tid") == tid]
            if topic_tasks and all(t.get("done") for t in topic_tasks):
                sess.setdefault("skipped", []).append([cid, tid])
                continue
        jobs.append({"kind": "topic", "cid": cid, "tid": tid, "name": name,
                     "url": f"{config.SPOT_URL.rstrip('/')}/mhs/tugas/{cid}/{tid}"})
    if tids:
        jobs.append({"kind": "monitoring", "cid": cid, "tid": tids[-1], "name": name,
                     "url": f"{config.SPOT_URL.rstrip('/')}/mhs/monitoring/{cid}/{tids[-1]}"})
    sess["phase"] = "topics"
    return {"ok": True, "next": jobs}


def scrape_handle_monitoring(cid: str, html: str):
    sess = STATE["scrape_session"]
    if not sess:
        return {"ok": False, "error": "no session"}
    sess["seq"] = sess.get("seq", 0) + 1
    dump_html(f"{int(sess['started'])}-5-monitoring-{cid}.html", html)
    mon = spot_parse.parse_monitoring(html)
    hadir_cnt = sum(1 for x in mon["meetings"] if x == "h")
    alpa_cnt = sum(1 for x in mon["meetings"] if x == "a")
    diag(f"  monitoring {cid}: {len(html)} byte -> {hadir_cnt}H/{alpa_cnt}A/{mon['planned']}ptm "
         f"(teks: {mon.get('hadir')}/{mon.get('total_marked')})")
    sess["pages"].setdefault("monitoring", {})[cid] = html
    return {"ok": True, "next": []}


def scrape_handle_topic(cid: str, tid: str, tugas_html: str, materi_html):
    sess = STATE["scrape_session"]
    if not sess:
        return {"ok": False, "error": "no session"}
    sess["seq"] = sess.get("seq", 0) + 1
    n = sess["seq"]
    dump_html(f"{int(sess['started'])}-3-tugas-{cid}-{tid}.html", tugas_html)
    if materi_html:
        dump_html(f"{int(sess['started'])}-4-materi-{cid}-{tid}.html", materi_html)
    diag(f"  tugas {cid}/{tid}: {len(tugas_html)} byte, materi: {len(materi_html or '')} byte")
    parsed = spot_parse.parse_tugas_full(tugas_html)
    if parsed:
        diag(f"    -> {[(p['judul'], p['tenggat']) for p in parsed]}")
    else:
        diag(f"    -> 0 tugas ter-parse dari topik {tid}")
    sess["pages"]["topics"][f"{cid}|{tid}"] = {"tugas": tugas_html, "materi": materi_html}
    return {"ok": True, "next": []}


def scrape_finish():
    sess = STATE["scrape_session"]
    if not sess:
        STATE["scraping"] = False
        return {"ok": False, "error": "no session"}
    pages = sess["pages"]
    pages["skipped_topics"] = {tuple(x) for x in sess.get("skipped", [])}
    st = get_store()
    st["user"] = STATE["user"]
    if not sess.get("background"):
        st["materi"] = []  # refresh penuh saat manual

    # Pesan error yang JELAS kalau hasilnya kosong (ala Rust: tidak ada yang diam)
    warn = None
    if not pages.get("mhs"):
        warn = "Halaman /mhs tidak terambil. Pastikan sudah login di tab SPOT."
    elif not pages.get("courses"):
        warn = ("SPOT terbuka tapi tidak ada matkul terbaca dari /mhs. "
                "Buka tab SPOT, pastikan dashboard matkul tampil, lalu Sync lagi. "
                "(HTML halaman tersimpan di %TEMP%\\upi-hub\\dump untuk diperiksa)")

    result = scraper.apply_scrape(st, pages, sess.get("background"))
    dur = int(time.time() - sess.get("started", time.time()))
    diag(f"=== scrape selesai dalam {dur} dtk: "
         f"{len(st['tugas'])} tugas total, {len(st['materi'])} materi, "
         f"{len(result['notifications'])} notif ===")
    STATE["scrape_session"] = None
    STATE["scraping"] = False
    STATE["last_error"] = warn  # tampil di banner dashboard; None kalau sukses
    payload = scraper.dashboard_payload(
        store.load(result["user"]), error=warn, scraping=False)
    for n in result["notifications"]:
        payload_notify(n)
    return {"ok": True, "done": True, "state": payload}


def payload_notify(n: dict):
    STATE["notify_queue"].append(n)
    del STATE["notify_queue"][:-30]


# ------------------------------------------------------------------
# HTTP Handler
# ------------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):
    server_version = "UPIHub/2.0"

    # ---- helpers ----
    def _auth(self) -> bool:
        return self.headers.get("X-Token") == STATE["token"]

    def _json(self, obj, code: int = 200):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> bytes:
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        return self.rfile.read(n) if n > 0 else b""

    def _json_body(self) -> dict:
        raw = self._body()
        try:
            return json.loads(raw.decode("utf-8")) if raw else {}
        except (json.JSONDecodeError, UnicodeDecodeError):
            return {}

    def log_message(self, fmt, *args):
        pass  # diamkan log akses

    # ---- GET ----
    def do_GET(self):
        parsed = urlparse(self.path)
        path = unquote(parsed.path)

        # file UI: terbuka (UI di-load webview dari server ini)
        if not path.startswith("/api/"):
            if path in ("/", "/index.html"):
                body, mime = read_ui("index.html")
            elif path == "/dashboard.html":
                body, mime = read_ui("dashboard.html")
            elif path == "/settings.html":
                body, mime = read_ui("settings.html")
            elif path == "/watermark.png":
                body, mime = read_ui("watermark.png")
            elif path == "/uas_views.css":
                body, mime = read_ui("uas_views.css")
            elif path == "/uas_views.js":
                body, mime = read_ui("uas_views.js")
            elif path.startswith("/assets/"):
                body, mime = read_asset(path[len("/assets/"):])
            else:
                body, mime = None, None
            if body is None:
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(body)
            return

        # API: semua butuh token (UI tak punya token, dia dapat data via /api/state
        # yang diberi host; namun untuk praktisitas, /api/state diizinkan localhost
        # TANPA kredensial — tanpa password, hanya data akademik).
        if path == "/api/host/scrape" and not self._auth():
            # UI memicu sinkronisasi; host memantau event ini via polling status.
            STATE["ui_sync_requested"] = True
            self._json({"ok": True, "queued": True})
            return

        if path == "/api/state":
            st = get_store()
            payload = scraper.dashboard_payload(
                st, error=STATE.get("last_error"), scraping=bool(STATE.get("scraping")))
            # data lengkap untuk UI (profil, matkul mentah utk tabel IPK)
            payload["profile_full"] = st.get("profile") or {}
            payload["courses_full"] = [academics.course_summary(c) | {
                "kode": c.get("kode") or "",
                "dosen": c.get("dosen") or "",
                "spot_synced": bool(c.get("spot_synced")),
                "meetings": c.get("meetings") or [],
                "planned": c.get("planned") or 16,
                "min_pct": c.get("min_pct") or config.DEFAULT_MIN_ATTENDANCE,
            } for c in (st.get("courses") or [])]
            payload["schedule"] = st.get("schedule") or []
            payload["last_siak_status"] = STATE.get("last_siak_status")
            self._json(payload)
            return

        if path == "/api/health":
            self._json({"ok": True, "app": config.APP_NAME})
            return

        # Endpoint akademik & PDF (baca) boleh dari UI lokal.
        UI_GET_OK = ("/api/project", "/api/needed", "/api/ui/creds", "/api/pdf/",
                     "/api/engine/")
        if not self._auth() and not path.startswith(UI_GET_OK):
            self._json({"error": "unauthorized"}, 403)
            return

        if path == "/api/pdf/info":
            self._json({"ok": True, "has_pil": pdf_tools.HAS_PIL})
            return

        if path.startswith("/api/pdf/file/"):
            fid = path.split("/api/pdf/file/", 1)[1].strip("/")
            entry = pdf_tools.cache_get(fid)
            if not entry:
                self._json({"error": "PDF tidak ditemukan atau sudah kedaluwarsa"}, 404)
                return
            qs = parse_qs(parsed.query)
            disp = "attachment" if qs.get("download", ["0"])[0] == "1" else "inline"
            pdf_bytes = entry["bytes"]
            self.send_response(200)
            self.send_header("Content-Type", "application/pdf")
            self.send_header("Content-Length", str(len(pdf_bytes)))
            self.send_header("Content-Disposition", f'{disp}; filename="{entry["filename"]}"')
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(pdf_bytes)
            return

        if path == "/api/credentials":
            creds = load_credentials()
            if not creds:
                self._json({"ok": True, "data": None})
            else:
                self._json({"ok": True,
                            "data": f"{creds.get('nim','')}\n{creds.get('password','')}"})
            return

        if path == "/api/ui/creds":
            creds = load_credentials()
            # endpoint UI settings: hanya localhost, isi password tidak dikirim
            # lewat GET biasa — hanya nim untuk pratinjau. Password dikirim
            # hanya jika request berasal dari form (POST).
            self._json({"ok": True, "nim": (creds or {}).get("nim", ""), "password": ""})
            return

        if path == "/api/host/notify":
            items = STATE["notify_queue"]
            STATE["notify_queue"] = []
            self._json({"ok": True, "items": items})
            return

        if path == "/api/host/sync-flag":
            requested = bool(STATE.get("ui_sync_requested"))
            STATE["ui_sync_requested"] = False  # consume sekali baca
            self._json({"ok": True, "requested": requested})
            return

        if path == "/api/host/siak-sync-flag":
            requested = bool(STATE.get("ui_siak_sync_requested"))
            STATE["ui_siak_sync_requested"] = False
            self._json({"ok": True, "requested": requested})
            return

        if path == "/api/host/log":
            self._json({"ok": True, "lines": STATE["log"][-80:]})
            return

        if path == "/api/engine/analyze":
            qs = parse_qs(parsed.query)
            q = qs.get("q", [""])[0]
            st = get_store()
            self._json(engine_bridge.run_engine(st, q))
            return

        if path == "/api/project":
            qs = parse_qs(parsed.query)
            st = get_store()
            scenario_raw = qs.get("scenario", ["{}"])[0]
            try:
                scenario = json.loads(scenario_raw)
            except json.JSONDecodeError:
                scenario = {}
            self._json(academics.project_gpa(
                st.get("courses") or [],
                (st.get("profile") or {}).get("history") or [],
                scenario))
            return

        if path == "/api/needed":
            qs = parse_qs(parsed.query)
            st = get_store()
            try:
                target = float(qs.get("target", [(st.get("profile") or {}).get("target_ipk", 3.5)])[0])
            except ValueError:
                target = 3.5
            try:
                rem = int(qs.get("remaining_sks", ["0"])[0])
            except ValueError:
                rem = 0
            self._json(academics.needed_average(
                st.get("courses") or [],
                (st.get("profile") or {}).get("history") or [],
                target, rem))
            return

        self._json({"error": "not found"}, 404)

    # ---- POST ----
    def do_POST(self):
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        data = self._json_body()

        # Endpoint UI settings & aksi UI (tanpa token; hanya localhost).
        # Data akademik bukan rahasia; kredensial TIDAK bisa dibaca lewat sini.
        if path == "/api/ui/creds":
            nim = (data.get("nim") or "").strip()
            pw = data.get("password") or ""
            if not nim or not pw:
                self._json({"ok": False, "error": "NIM dan password wajib diisi"})
                return
            try:
                save_credentials(nim, pw)
            except OSError as e:
                self._json({"ok": False, "error": str(e)})
                return
            STATE["user"] = nim
            self._json({"ok": True})
            return

        # UI menekan "Sinkron SPOT" -> flag untuk host poll (GET consume).
        if path == "/api/host/sync-flag":
            if self.command == "GET":
                requested = bool(STATE.get("ui_sync_requested"))
                STATE["ui_sync_requested"] = False  # consume
                self._json({"ok": True, "requested": requested})
                return
            STATE["ui_sync_requested"] = True
            self._json({"ok": True, "queued": True})
            return

        # Endpoint akademik boleh dari UI lokal (localhost, tanpa kredensial).
        # Kredensial & orchestration scrape tetap butuh token host.
        UI_OK = ("/api/course/", "/api/meeting/", "/api/profile",
                 "/api/task-done", "/api/notify-toggle",
                 "/api/project", "/api/needed", "/api/pdf/", "/api/engine/",
                 "/api/schedule/")
        if not self._auth() and not path.startswith(UI_OK):
            self._json({"error": "unauthorized"}, 403)
            return

        # ---- kredensial (host) ----
        if path == "/api/credentials":
            nim = (data.get("nim") or "").strip()
            pw = data.get("password") or ""
            if not nim or not pw:
                self._json({"ok": False, "error": "NIM dan password wajib diisi"})
                return
            try:
                save_credentials(nim, pw)
            except OSError as e:
                self._json({"ok": False, "error": str(e)})
                return
            STATE["user"] = nim
            self._json({"ok": True})
            return

        # ---- scrape orchestration ----
        if path == "/api/scrape/begin":
            # (auto-unstick sesi nyangkut ditangani di scrape_begin)
            res = scrape_begin(bool(data.get("background")))
            if not res.get("ok"):
                STATE["scraping"] = False  # jangan biarkan flag nyangkut selamanya
            self._json(res)
            return

        if path == "/api/scrape/push":
            kind = data.get("kind")
            try:
                if kind == "mhs":
                    res = scrape_handle_mhs(data.get("html") or "")
                elif kind == "course":
                    res = scrape_handle_course(str(data.get("cid")), data.get("name") or "",
                                               data.get("html") or "")
                elif kind == "topic":
                    res = scrape_handle_topic(str(data.get("cid")), str(data.get("tid")),
                                              data.get("tugas_html") or "",
                                              data.get("materi_html"))
                elif kind == "monitoring":
                    res = scrape_handle_monitoring(str(data.get("cid")), data.get("html") or "")
                elif kind == "finish":
                    res = scrape_finish()
                else:
                    res = {"ok": False, "error": "kind tidak dikenal"}
            except Exception as e:  # jangan bunhi server saat parse gagal
                import traceback
                log(f"scrape/push error: {e}")
                diag(traceback.format_exc())
                res = {"ok": False, "error": str(e), "next": []}
            if res.get("done"):
                STATE["scraping"] = False
            self._json(res)
            return

        if path == "/api/scrape/abort":
            diag("scrape dibatalkan (abort)")
            STATE["scrape_session"] = None
            STATE["scraping"] = False
            self._json({"ok": True})
            return

        # ---- tugas ----
        if path == "/api/task-done":
            st = get_store()
            tid = data.get("id") or ""
            done = bool(data.get("done"))
            for t in st["tugas"]:
                if t.get("id") == tid or t.get("judul") == tid:
                    t["done"] = done
                    t["status"] = "sudah" if done else "belum"
                    t["done_reason"] = "manual" if done else ""
                    if not done:
                        t["missing_streak"] = 0
            st["tugas"] = academics.sort_tasks(st["tugas"])
            save_store(st)
            self._json(scraper.dashboard_payload(
                st, error=STATE.get("last_error"), scraping=bool(STATE.get("scraping"))))
            return

        if path == "/api/notify-toggle":
            st = get_store()
            st["notify_enabled"] = bool(data.get("enabled"))
            save_store(st)
            self._json({"ok": True, "enabled": st["notify_enabled"]})
            return

        # ---- matkul ----
        if path == "/api/course/add":
            st = get_store()
            nama = (data.get("nama") or "").strip()
            if not nama:
                self._json({"ok": False, "error": "Nama matkul wajib"})
                return
            try:
                sks = int(data.get("sks") or 3)
            except (TypeError, ValueError):
                sks = 3
            sks = max(0, min(sks, 12))
            try:
                planned = int(data.get("planned") or 16)
            except (TypeError, ValueError):
                planned = 16
            grade = (data.get("grade") or "").strip().upper()
            if grade and grade not in config.GRADES:
                grade = ""
            course = {
                "id": secrets.token_hex(4),
                "nama": nama,
                "sks": sks,
                "grade": grade,
                "planned": max(1, min(planned, 20)),
                "meetings": [""] * planned,
                "min_pct": config.DEFAULT_MIN_ATTENDANCE,
            }
            st["courses"].append(course)
            save_store(st)
            self._json({"ok": True, "course": course})
            return

        if path == "/api/course/update":
            st = get_store()
            cid = str(data.get("id") or "")
            course = next((c for c in st["courses"] if c.get("id") == cid), None)
            if not course:
                self._json({"ok": False, "error": "matkul tidak ditemukan"})
                return
            if "nama" in data:
                course["nama"] = (data.get("nama") or "").strip() or course["nama"]
            if "sks" in data:
                try:
                    course["sks"] = max(0, min(int(data["sks"]), 12))
                except (TypeError, ValueError):
                    pass
            if "grade" in data:
                g = (data.get("grade") or "").strip().upper()
                course["grade"] = g if g in config.GRADES else ""
            if "min_pct" in data:
                try:
                    course["min_pct"] = max(0, min(int(data["min_pct"]), 100))
                except (TypeError, ValueError):
                    pass
            if "planned" in data:
                try:
                    planned = max(1, min(int(data["planned"]), 20))
                except (TypeError, ValueError):
                    planned = course.get("planned", 16)
                old = course.get("meetings") or []
                course["planned"] = planned
                course["meetings"] = (old + [""] * planned)[:planned]
            if "meetings" in data and isinstance(data["meetings"], list):
                planned = int(course.get("planned") or len(data["meetings"]) or 16)
                spot_snap = course.get("spot_meetings") or []
                cleaned = [
                    (str(m or "").lower() if str(m or "").lower() in ("h", "s", "i", "a") else "")
                    for m in data["meetings"]
                ]
                cleaned = (cleaned + [""] * planned)[:planned]
                for i in range(min(planned, len(spot_snap))):
                    sv = str(spot_snap[i] or "").lower()
                    if sv in ("h", "s", "i", "a"):
                        cleaned[i] = sv
                course["meetings"] = cleaned
                course["manual_attendance"] = True
            save_store(st)
            self._json({"ok": True, "course": course})
            return

        if path == "/api/course/reset-spot":
            st = get_store()
            cid = str(data.get("id") or "")
            course = next((c for c in st["courses"] if c.get("id") == cid), None)
            if not course:
                self._json({"ok": False, "error": "matkul tidak ditemukan"})
                return
            snap = course.get("spot_meetings")
            if not snap:
                self._json({"ok": False, "error": "Belum ada data scan SPOT untuk matkul ini"})
                return
            course["meetings"] = list(snap)
            course["planned"] = int(course.get("spot_planned") or len(snap) or 16)
            course["manual_attendance"] = False
            save_store(st)
            self._json({"ok": True, "course": course})
            return

        if path == "/api/course/remove":
            st = get_store()
            cid = str(data.get("id") or "")
            before = len(st["courses"])
            st["courses"] = [c for c in st["courses"] if c.get("id") != cid]
            save_store(st)
            self._json({"ok": True, "removed": before - len(st["courses"])})
            return

        if path == "/api/meeting/set":
            st = get_store()
            cid = str(data.get("id") or "")
            try:
                idx = int(data.get("index"))
            except (TypeError, ValueError):
                self._json({"ok": False, "error": "index tidak valid"})
                return
            status = (data.get("status") or "").lower()  # h/s/i/a/""
            if status not in ("h", "s", "i", "a", ""):
                status = ""
            course = next((c for c in st["courses"] if c.get("id") == cid), None)
            if not course:
                self._json({"ok": False, "error": "matkul tidak ditemukan"})
                return
            spot_snap = course.get("spot_meetings") or []
            if 0 <= idx < len(spot_snap) and str(spot_snap[idx] or "").lower() in ("h", "s", "i", "a"):
                self._json({
                    "ok": False,
                    "locked": True,
                    "error": "Pertemuan ini sudah terisi resmi dari SPOT dan terkunci.",
                })
                return
            meetings = course.setdefault("meetings", [])
            while len(meetings) <= idx:
                meetings.append("")
            meetings[idx] = status
            course["manual_attendance"] = True
            save_store(st)
            self._json({"ok": True, "summary": academics.attendance_summary(course)})
            return

        # ---- profil / riwayat IPK ----
        if path == "/api/profile":
            st = get_store()
            prof = st.setdefault("profile", {})
            if "nama" in data:
                prof["nama"] = str(data.get("nama") or "")[:80]
            if "prodi" in data:
                prof["prodi"] = str(data.get("prodi") or "")[:80]
            if "target_ipk" in data:
                try:
                    prof["target_ipk"] = max(0.0, min(4.0, float(data["target_ipk"])))
                except (TypeError, ValueError):
                    pass
            if "history" in data and isinstance(data["history"], list):
                hist = []
                for h in data["history"]:
                    try:
                        hist.append({
                            "term": str(h.get("term", ""))[:40],
                            "sks": max(0, min(int(h.get("sks", 0)), 30)),
                            "points": max(0.0, min(float(h.get("points", 0)), 120.0)),
                        })
                    except (TypeError, ValueError):
                        continue
                prof["history"] = hist
            save_store(st)
            self._json({"ok": True, "profile": prof})
            return

        # ---- konverter PDF ----
        if path == "/api/pdf/images":
            raw_files = data.get("files") or []
            if not isinstance(raw_files, list) or not raw_files:
                self._json({"ok": False, "error": "Pilih minimal 1 gambar."})
                return
            items = []
            try:
                for rf in raw_files[:50]:
                    b64 = rf.get("data_b64") or ""
                    if "," in b64 and b64.lstrip().startswith("data:"):
                        b64 = b64.split(",", 1)[1]
                    items.append({
                        "name": str(rf.get("name") or "gambar.jpg"),
                        "bytes": base64.b64decode(b64),
                    })
                pdf_bytes, pages = pdf_tools.images_to_pdf(
                    items,
                    page_size=str(data.get("page_size") or "a4"),
                    orientation=str(data.get("orientation") or "auto"),
                    margin=str(data.get("margin") or "small"),
                )
            except Exception as e:
                self._json({"ok": False, "error": str(e)})
                return
            entry = pdf_tools.cache_put(pdf_bytes, str(data.get("output_name") or "gambar-ke-pdf.pdf"), pages)
            self._json({
                "ok": True,
                "id": entry["id"],
                "filename": entry["filename"],
                "size": entry["size"],
                "pages": entry["pages"],
                "preview_url": f"/api/pdf/file/{entry['id']}",
                "download_url": f"/api/pdf/file/{entry['id']}?download=1",
            })
            return

        if path == "/api/pdf/text":
            try:
                pdf_bytes, pages = pdf_tools.text_to_pdf(
                    text=str(data.get("text") or ""),
                    title=str(data.get("title") or ""),
                    page_size=str(data.get("page_size") or "a4"),
                    margin=str(data.get("margin") or "medium"),
                    font=str(data.get("font") or "helvetica"),
                    font_size=int(data.get("font_size") or 11),
                )
            except Exception as e:
                self._json({"ok": False, "error": str(e)})
                return
            entry = pdf_tools.cache_put(pdf_bytes, str(data.get("output_name") or "dokumen-teks.pdf"), pages)
            self._json({
                "ok": True,
                "id": entry["id"],
                "filename": entry["filename"],
                "size": entry["size"],
                "pages": entry["pages"],
                "preview_url": f"/api/pdf/file/{entry['id']}",
                "download_url": f"/api/pdf/file/{entry['id']}?download=1",
            })
            return

        if path == "/api/engine/whatif":
            st = get_store()
            cid = str(data.get("course_id") or "")
            course = next((c for c in (st.get("courses") or []) if c.get("id") == cid), None)
            if not course:
                self._json({"ok": False, "error": "Matkul tidak ditemukan"})
                return
            self._json(engine_bridge.whatif_attendance(
                course,
                int(data.get("add_h") or 0),
                int(data.get("add_i") or 0),
                int(data.get("add_a") or 0),
            ))
            return

        if path == "/api/engine/grade-breakdown":
            st = get_store()
            cid = str(data.get("course_id") or "")
            course = next((c for c in (st.get("courses") or []) if c.get("id") == cid), None)
            if not course:
                self._json({"ok": False, "error": "Matkul tidak ditemukan"})
                return
            course["komponen"] = [
                float(data.get("absen") or 0),
                float(data.get("tugas") or 0),
                float(data.get("uts") or 0),
                float(data.get("uas") or 0),
            ]
            save_store(st)
            self._json(engine_bridge.run_engine(st, ""))
            return

        if path == "/api/schedule/add":
            day = str(data.get("day") or "").strip().capitalize()
            start = str(data.get("start") or "").strip()
            end = str(data.get("end") or "").strip()
            course = str(data.get("course") or "").strip()
            room = str(data.get("room") or "-").strip() or "-"
            if day not in siak_parse.DAYS or not start or not end or not course:
                self._json({"ok": False, "error": "Hari, jam mulai/selesai, dan nama mata kuliah wajib diisi"})
                return
            st = get_store()
            sched = st.setdefault("schedule", [])
            sched.append({
                "id": f"sch_{secrets.token_hex(4)}",
                "day": day,
                "start": start,
                "end": end,
                "course": course,
                "room": room,
                "source": "manual",
            })
            save_store(st)
            self._json({"ok": True, "schedule": sched})
            return

        if path == "/api/schedule/remove":
            sid = str(data.get("id") or "")
            st = get_store()
            st["schedule"] = [x for x in (st.get("schedule") or []) if x.get("id") != sid]
            save_store(st)
            self._json({"ok": True, "schedule": st["schedule"]})
            return

        if path == "/api/schedule/import-siak":
            STATE["ui_siak_sync_requested"] = True
            self._json({"ok": True, "queued": True})
            return

        if path == "/api/siak/push":
            pages_html = []
            for b64_item in (data.get("pages_b64") or []):
                try:
                    pages_html.append(base64.b64decode(b64_item).decode("utf-8", errors="replace"))
                except Exception:
                    pass
            if data.get("html"):
                pages_html.append(str(data.get("html") or ""))

            url_siak = str(data.get("url") or "")
            if pages_html:
                dump_html("siak-latest", "\n<!-- PAGE BREAK -->\n".join(pages_html)[:250000])

            combined_sched = []
            seen_sig = set()
            prodi_found = ""
            for h in pages_html:
                parsed_siak = siak_parse.parse_siak_schedule(h)
                if not prodi_found and parsed_siak["profile"].get("prodi"):
                    prodi_found = parsed_siak["profile"]["prodi"]
                for item in parsed_siak["schedule"]:
                    sig = (item["day"], item["start"], item["end"], item["course"].upper())
                    if sig not in seen_sig:
                        seen_sig.add(sig)
                        combined_sched.append(item)

            st = get_store()
            manual_only = [x for x in (st.get("schedule") or []) if x.get("source") != "siak"]
            if combined_sched:
                st["schedule"] = manual_only + combined_sched
            prof = st.setdefault("profile", {})
            if prodi_found:
                prof["prodi"] = prodi_found
            save_store(st)

            cnt = len(combined_sched)
            joined_html = "\n".join(pages_html)
            is_sso = bool(
                data.get("not_logged_in")
                or (cnt == 0 and (
                    "sso.upi.edu/cas/login" in joined_html
                    or "periksa.upi.edu" in joined_html
                    or "keycloak" in joined_html.lower()
                ))
            )
            if cnt > 0:
                msg = f"Berhasil menarik {cnt} jadwal kuliah dari SIAK."
            elif is_sso:
                msg = "Belum login ke SIAK. Buka tab SIAK, login terlebih dahulu, lalu klik Tarik dari SIAK lagi."
            else:
                msg = "Belum ditemukan tabel jadwal di halaman SIAK saat ini. Buka menu Jadwal Kuliah di tab SIAK lalu klik Tarik dari SIAK lagi."
            STATE["last_siak_status"] = {"count": cnt, "url": url_siak, "msg": msg}
            log(f"SIAK sync: {cnt} jadwal ({url_siak})")
            self._json({"ok": True, "count": cnt, "msg": msg, "schedule": st["schedule"]})
            return

        if path == "/api/pdf/save":
            fid = str(data.get("id") or "")
            entry = pdf_tools.cache_get(fid)
            if not entry:
                self._json({"ok": False, "error": "PDF tidak ditemukan. Konversi ulang terlebih dahulu."})
                return
            try:
                saved_path = pdf_tools.save_to_downloads(entry["bytes"], entry["filename"])
            except OSError as e:
                self._json({"ok": False, "error": str(e)})
                return
            self._json({"ok": True, "path": saved_path, "filename": os.path.basename(saved_path)})
            return

        self._json({"error": "not found"}, 404)

    # ---- DELETE ----
    def do_DELETE(self):
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        if path == "/api/ui/creds":
            clear_credentials()
            self._json({"ok": True})
            return
        if not self._auth():
            self._json({"error": "unauthorized"}, 403)
            return
        if path == "/api/credentials":
            clear_credentials()
            self._json({"ok": True})
            return
        self._json({"error": "not found"}, 404)


# ------------------------------------------------------------------
# Main
# ------------------------------------------------------------------

def write_token():
    token = secrets.token_hex(16)
    os.makedirs(os.path.dirname(config.TOKEN_FILE), exist_ok=True)
    with open(config.TOKEN_FILE, "w", encoding="utf-8") as f:
        f.write(token)
    try:
        os.chmod(config.TOKEN_FILE, 0o600)
    except OSError:
        pass
    return token


def main():
    STATE["token"] = write_token()
    creds = load_credentials()
    if creds and creds.get("nim"):
        STATE["user"] = creds["nim"]
    httpd = ThreadingHTTPServer((config.HOST, config.PORT), Handler)
    log(f"UPI-Hub server jalan di http://{config.HOST}:{config.PORT}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
