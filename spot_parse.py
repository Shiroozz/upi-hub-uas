"""Parser halaman SPOT (spot.upi.edu) -> struktur data.

Port dari spot_parse.rs (upi-hub-tauri 1.2) ke Python + BeautifulSoup.
Menghadapi dua layout SPOT (baru `article.tgs-item` / lama `form[data-tugas]`).
"""
import re
from datetime import datetime, timedelta, timezone

try:
    from bs4 import BeautifulSoup
except ImportError:  # fallback tanpa pip (parser regex tetap jalan untuk fungsi dasar)
    BeautifulSoup = None

WIB = timezone(timedelta(hours=7))

MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "mei": 5, "may": 5, "jun": 6,
    "jul": 7, "agu": 8, "ags": 8, "aug": 8, "sep": 9, "okt": 10, "oct": 10,
    "nov": 11, "des": 12, "dec": 12,
}


def text_of(node) -> str:
    """Teks elemen dipadatkan (mirip text_of di Rust)."""
    if node is None:
        return ""
    return " ".join(node.get_text(" ").split())


def _is_ascii_digits(s: str) -> bool:
    """True hanya untuk digit ASCII murni ('0'-'9'), menolak superskrip Unicode seperti '²'."""
    return isinstance(s, str) and bool(s) and s.isascii() and s.isdigit()


_SPOT_REJECT_MARKERS = (
    "sso.upi.edu/cas/login",
    "periksa.upi.edu",
    "keycloak",
    "502 bad gateway",
    "503 service unavailable",
    "504 gateway timeout",
    "500 internal server error",
    "404 not found",
    "419 page expired",
    "under maintenance",
    "sedang maintenance",
    "sedang dalam perbaikan",
    "just a moment",
    "cf-browser-verification",
    "attention required",
    "access denied",
    'type="password"',
    "type='password'",
)

_SPOT_TUGAS_VALID_MARKERS = (
    "tgs-item",
    "data-tugas",
    "belum ada tugas",
    "belum ada",
    "pertemuan",
    "nav-tabs",
    "tab-content",
    "spot.upi.edu",
    "/mhs/",
    "font-light",
    "id_pt",
    "waktu pengumpulan",
    "batas waktu",
    "batas pengumpulan",
)

_SPOT_MATERI_VALID_MARKERS = (
    "bjr-badan",
    "bjr-nama",
    "pertemuan",
    "belum ada",
    "nav-tabs",
    "tab-content",
    "spot.upi.edu",
    "/mhs/",
    "panel-body",
    "block4",
    "font-light",
    "id_pt",
)


def is_valid_spot_tugas_html(html: str) -> bool:
    """Validasi bahwa HTML /mhs/tugas adalah halaman SPOT sah (bukan error/maintenance/login)."""
    if not isinstance(html, str) or not html.strip():
        return False
    low = html.lower()
    if any(bad in low for bad in _SPOT_REJECT_MARKERS):
        return False
    return any(ok in low for ok in _SPOT_TUGAS_VALID_MARKERS)


def is_valid_spot_materi_html(html: str) -> bool:
    """Validasi bahwa HTML /mhs/materi adalah halaman SPOT sah (bukan error/maintenance/login)."""
    if not isinstance(html, str) or not html.strip():
        return False
    low = html.lower()
    if any(bad in low for bad in _SPOT_REJECT_MARKERS):
        return False
    return any(ok in low for ok in _SPOT_MATERI_VALID_MARKERS)


# ------------------------------------------------------------------
# Helper dasar
# ------------------------------------------------------------------

def course_id(url: str):
    """ID matkul dari URL /mhs/dashboard/<id> (angka murni)."""
    clean = (url or "").strip().split("?", 1)[0].split("#", 1)[0].rstrip("/")
    parts = clean.split("/")
    if not parts:
        return None
    last = parts[-1]
    if not last or last in ("dashboard", "mhs") or not _is_ascii_digits(last):
        return None
    return last


def extract_nim(html: str):
    """NIM dari halaman profil SPOT (p.profile-text, token angka >=5 digit)."""
    if BeautifulSoup is None:
        for m in re.finditer(r'class="profile-text"[^>]*>(.*?)</p>', html, re.S):
            for tok in re.sub(r"<[^>]+>", " ", m.group(1)).split():
                if len(tok) >= 5 and _is_ascii_digits(tok):
                    return tok
        return None
    doc = BeautifulSoup(html, "html.parser")
    for p in doc.select("p.profile-text"):
        for tok in text_of(p).split():
            if len(tok) >= 5 and _is_ascii_digits(tok):
                return tok
    return None


def extract_student_name(html: str) -> str:
    """Nama mahasiswa dari p.profile-text (tanpa token NIM angka)."""
    if BeautifulSoup is None:
        return ""
    doc = BeautifulSoup(html, "html.parser")
    for p in doc.select("p.profile-text"):
        words = [tok for tok in text_of(p).split()
                 if not (len(tok) >= 5 and _is_ascii_digits(tok))]
        if words:
            return " ".join(words)
    return ""


def parse_courses_mhs(html: str, base_url: str = "https://spot.upi.edu") -> list:
    """Daftar matkul + kode + SKS + dosen dari tabel /mhs SPOT."""
    courses = []
    seen = set()
    if BeautifulSoup is None:
        return courses
    doc = BeautifulSoup(html, "html.parser")
    base = base_url.rstrip("/")
    for a in doc.select('a[href*="/mhs/dashboard/"]'):
        href = a.get("href") or ""
        if href.startswith("/"):
            href = base + href
        cid = course_id(href)
        if not cid or cid in seen:
            continue
        seen.add(cid)
        nama = text_of(a) or href
        kode = ""
        sks = 0
        dosen = ""
        tr = a.find_parent("tr")
        if tr:
            cells = [text_of(td) for td in tr.select("td")]
            if len(cells) >= 3:
                kode = cells[0]
                if _is_ascii_digits(cells[2]):
                    sks = int(cells[2])
            if len(cells) >= 4:
                dosen = cells[3]
        courses.append({
            "cid": cid, "kode": kode, "nama": nama,
            "sks": sks, "dosen": dosen, "url": href,
        })
    return courses


def topic_ids(html: str, cid: str):
    """Daftar topic id dari link /mhs/topik/<cid>/<tid>, unik, urut kemunculan."""
    ids = []
    prefix = f"/mhs/topik/{cid}/"
    if BeautifulSoup is None:
        for href in re.findall(r'href="([^"]+)"', html):
            if prefix in href:
                rest = href.split(prefix, 1)[1]
                tid = rest.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0].strip()
                if tid and tid not in ids:
                    ids.append(tid)
        return ids
    doc = BeautifulSoup(html, "html.parser")
    for a in doc.select("a[href]"):
        href = a.get("href") or ""
        if prefix in href:
            rest = href.split(prefix, 1)[1]
            tid = rest.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0].strip()
            if tid and tid not in ids:
                ids.append(tid)
    return ids


# ------------------------------------------------------------------
# Parsing tenggat
# ------------------------------------------------------------------

def parse_deadline_ts(raw: str):
    """Tenggat teks SPOT -> unix timestamp WIB. Mendukung:
    '27-08-2026 16:30', '2026-08-27 16:30:00', 'Rab, 14 Okt 2026 · 10:20 WIB'
    """
    if not raw:
        return None
    s = raw.replace("\u00a0", " ").strip()
    if not s or s == "-":
        return None
    for fmt in ("%d-%m-%Y %H:%M:%S", "%d-%m-%Y %H:%M",
                "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            dt = datetime.strptime(s, fmt)
            return dt.replace(tzinfo=WIB).timestamp()
        except ValueError:
            pass
    try:
        d = datetime.strptime(s, "%d-%m-%Y")
        return d.replace(hour=23, minute=59, tzinfo=WIB).timestamp()
    except ValueError:
        pass
    try:
        d = datetime.strptime(s, "%Y-%m-%d")
        return d.replace(hour=23, minute=59, tzinfo=WIB).timestamp()
    except ValueError:
        pass

    # Format teks Indonesia: "Rab, 14 Okt 2026 · 10:20 WIB" atau "14 Okt 2026, 10:20 WIB"
    cleaned = re.sub(
        r"^(?:senin|selasa|rabu|kamis|jumat|jum'at|sabtu|minggu|"
        r"sen|sel|rab|kam|jum|sab|min|mon|tue|wed|thu|fri|sat|sun)\s*,?\s*",
        "",
        s,
        flags=re.IGNORECASE,
    )
    cleaned = cleaned.replace(",", " ").replace("\u00b7", " ").replace("·", " ")
    toks = [w for w in cleaned.split() if w.lower() not in ("wib", "wita", "wit", "pukul")]
    if len(toks) >= 3:
        try:
            if not (_is_ascii_digits(toks[0]) and _is_ascii_digits(toks[2])):
                return None
            day = int(toks[0])
            mon = MONTHS.get(toks[1][:3].lower())
            year = int(toks[2])
            hour, minute, second = 23, 59, 0
            if len(toks) >= 4 and ":" in toks[3]:
                parts = toks[3].split(":")
                if len(parts) >= 2 and _is_ascii_digits(parts[0]) and _is_ascii_digits(parts[1]):
                    hour, minute = int(parts[0]), int(parts[1])
                    if len(parts) >= 3 and _is_ascii_digits(parts[2]):
                        second = int(parts[2])
            dt = datetime(year, mon, day, hour, minute, second)
            return dt.replace(tzinfo=WIB).timestamp()
        except (ValueError, TypeError, KeyError):
            return None
    return None


# ------------------------------------------------------------------
# Parsing tugas
# ------------------------------------------------------------------

def _find_pertemuan(doc) -> str:
    h2 = doc.select_one("h2.font-light")
    if h2:
        t = text_of(h2)
        low = t.lower()
        pos = low.find("pertemuan")
        if pos >= 0:
            digits = re.match(r"\d+", t[pos + len("pertemuan"):].lstrip())
            if digits:
                return f"Pertemuan {digits.group(0)}"
    opt = doc.select_one("select[name='id_pt'] option[selected]")
    if opt:
        t = text_of(opt)
        if t:
            return t
    return ""


def _submitted_from_text(body_lower: str) -> bool:
    """Cek frasa status terkumpul eksplisit (tanpa 'jawaban anda' agar tidak false-positive instruksi)."""
    return ("sudah dikumpulkan" in body_lower
            or "sudah mengumpulkan" in body_lower)


def _has_submitted_status(container) -> bool:
    """Deteksi status terkumpul dari class .is-terkirim, elemen status khusus, atau frasa eksplisit."""
    cls = container.get("class") or []
    cls_str = " ".join(cls).lower() if isinstance(cls, list) else str(cls).lower()
    if "is-terkirim" in cls_str:
        return True
    if container.select_one("a.modalTugasEdit, .is-terkirim"):
        return True
    for st_el in container.select(".tgs-status, .badge, .label, .alert-success, .alert-info"):
        st_txt = text_of(st_el).lower()
        if (
            "sudah dikumpulkan" in st_txt
            or "sudah mengumpulkan" in st_txt
            or "terkirim" in st_txt
        ):
            return True
    return _submitted_from_text(text_of(container).lower())


def parse_tugas_full(html: str):
    """Daftar tugas dari halaman /mhs/tugas/{cid}/{tid}.

    Returns list of dict: task_id, judul, pertemuan, tenggat, deadline_ts, submitted
    """
    out = []
    if BeautifulSoup is None:
        return out
    doc = BeautifulSoup(html, "html.parser")
    for alert in doc.select("div.alert-warning"):
        if "belum ada tugas" in text_of(alert).lower():
            return out

    pertemuan = _find_pertemuan(doc)
    seen = set()

    # Layout baru SPOT: <article class="tgs-item" data-tugas="...">
    for art in doc.select("article.tgs-item[data-tugas]"):
        task_id = (art.get("data-tugas") or "").strip()
        if not task_id or task_id in seen:
            continue
        seen.add(task_id)
        judul = ""
        for css in ("h4.tgs-nama", "h4"):
            el = art.select_one(css)
            if el and text_of(el):
                judul = text_of(el)
                break
        if not judul:
            judul = f"Tugas {task_id}"

        tenggat = "-"
        for div in art.select("div.tgs-waktu dl div"):
            dt_txt = text_of(div.select_one("dt")).lower()
            if "batas pengumpulan" in dt_txt or "batas waktu" in dt_txt:
                dd = text_of(div.select_one("dd"))
                if dd:
                    tenggat = dd
                    break

        submitted = _has_submitted_status(art)

        out.append({
            "task_id": task_id,
            "judul": judul,
            "pertemuan": pertemuan,
            "tenggat": tenggat,
            "deadline_ts": parse_deadline_ts(tenggat),
            "submitted": submitted,
        })

    # Layout lama SPOT: <form data-tugas="...">
    for form in doc.select("form[data-tugas]"):
        task_id = (form.get("data-tugas") or "").strip()
        if not task_id or task_id in seen:
            continue
        seen.add(task_id)
        judul = ""
        for css in ("h4", "h5", "strong"):
            el = form.select_one(css)
            if el and text_of(el):
                judul = text_of(el)
                break
        if not judul:
            judul = f"Tugas {task_id}"

        inp = form.select_one("input[name='batas_waktu'], input[type='datetime']")
        tenggat = (inp.get("value") or "").strip() if inp else ""

        if not tenggat:
            for row in form.select("tr"):
                cells = [text_of(td) for td in row.select("td")]
                if len(cells) < 2:
                    continue
                label = cells[0].lower()
                if "waktu pengumpulan" in label or "batas waktu" in label:
                    value = cells[-1]
                    low = value.lower()
                    pos = low.rfind("s/d")
                    if pos >= 0:
                        value = value[pos + 3:].strip()
                    elif parse_deadline_ts(value) is None and ":" in value:
                        before, after = value.split(":", 1)
                        if not re.fullmatch(r"[\d\- ]*", before.strip()):
                            value = after.strip()
                    tenggat = value.strip()
                    break
        if not tenggat:
            tenggat = "-"

        submitted = _has_submitted_status(form)

        out.append({
            "task_id": task_id,
            "judul": judul,
            "pertemuan": pertemuan,
            "tenggat": tenggat,
            "deadline_ts": parse_deadline_ts(tenggat),
            "submitted": submitted,
        })
    return out


# ------------------------------------------------------------------
# Parsing materi
# ------------------------------------------------------------------

_FILE_EXTS = (".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".zip", ".rar", ".7z", ".txt")
_NAV_PATHS = ("/mhs/dashboard", "/mhs/tugas", "/mhs/topik", "/mhs/materi", "/mhs/evaluasi",
              "/mhs/forum", "/mhs/monitoring", "/mhs/meeting", "/mhs/histori")


def _is_file_link(href: str) -> bool:
    low = href.lower()
    return (any(ext in low for ext in _FILE_EXTS)
            or "/download/" in low
            or "/mhs/url/" in low)


def _is_nav_link(href: str) -> bool:
    low = href.lower()
    return any(p in low for p in _NAV_PATHS)


def _usable_href(href: str) -> bool:
    low = (href or "").strip().lower()
    if not low or low.startswith("#"):
        return False
    if low.startswith(("javascript:", "mailto:", "tel:", "data:")):
        return False
    if "javascript:" in low or "logout" in low:
        return False
    return True


def _is_generic_btn_text(s: str) -> bool:
    l = s.strip().lower()
    return (l.startswith("unduh") or l.startswith("download")
            or l in ("lihat", "buka", "detail", "view"))


def _heading_title(doc):
    h2 = doc.select_one("h2.font-light")
    if h2:
        raw = text_of(h2)
        low = raw.lower()
        pos = low.find("pertemuan")
        if pos >= 0:
            digits = re.match(r"\d+", raw[pos + len("pertemuan"):].lstrip())
            pertemuan = f"Pertemuan {digits.group(0)}" if digits else ""
            return pertemuan, raw
        return "", raw
    return _find_pertemuan(doc), ""


def _absolutize(href: str) -> str:
    href = (href or "").strip()
    if href.startswith("http://") or href.startswith("https://"):
        return href
    if href.startswith("//"):
        return "https:" + href
    if not href.startswith("/"):
        href = "/" + href
    return "https://spot.upi.edu" + href


def parse_materi(html: str):
    """Daftar materi dari halaman /mhs/materi/{cid}/{tid}."""
    out = []
    if BeautifulSoup is None:
        return out
    doc = BeautifulSoup(html, "html.parser")
    for alert in doc.select("div.alert-warning"):
        if "belum ada" in text_of(alert).lower():
            return out

    pertemuan, full_heading = _heading_title(doc)
    seen = set()

    def push(judul, url, deskripsi):
        url = _absolutize(url)
        if url in seen:
            return
        seen.add(url)
        out.append({
            "judul": judul,
            "url": url,
            "pertemuan": pertemuan,
            "deskripsi": deskripsi,
        })

    # 1. Layout baru SPOT: <div class="bjr-badan">
    for card in doc.select("div.bjr-badan"):
        card_judul = ""
        for css in ("h4.bjr-nama", "h4", "h5", "strong", "b"):
            el = card.select_one(css)
            if el and text_of(el):
                card_judul = text_of(el)
                break
        desk_el = card.select_one("div.bjr-desk")
        deskripsi = text_of(desk_el) if desk_el else ""

        for a in card.select("a[href]"):
            href = a.get("href") or ""
            if not _usable_href(href) or _is_nav_link(href):
                continue
            if not _is_file_link(href) and not card_judul:
                continue
            link_text = text_of(a)
            if card_judul:
                judul = card_judul
            elif link_text and not _is_generic_btn_text(link_text):
                judul = link_text
            elif full_heading and len(full_heading) > len(pertemuan) + 2:
                judul = full_heading
            elif pertemuan:
                file_label = link_text.replace("Unduh ", "Berkas ").replace("unduh ", "Berkas ")
                judul = f"{pertemuan} — {file_label}"
            else:
                judul = link_text
            push(judul, href, deskripsi)

    if out:
        return out

    # 2. Layout lama SPOT
    page_h4 = ""
    el = doc.select_one("h4")
    if el:
        t = text_of(el)
        low = t.lower()
        if t and "belum ada" not in low and "materi" not in low:
            page_h4 = t

    content_desc = ""
    for sel in (".tab-content p", ".panel-body p", ".block4 p"):
        el = doc.select_one(sel)
        if el:
            t = text_of(el)
            low = t.lower()
            if len(t) > 3 and "waktu akses" not in low and "ganjil" not in low \
                    and "genap" not in low and "materi" not in low:
                content_desc = t
                break

    for a in doc.select("a[href]"):
        href = a.get("href") or ""
        if not _usable_href(href) or _is_nav_link(href) or not _is_file_link(href):
            continue
        link_text = text_of(a)
        if page_h4:
            judul, desc = page_h4, content_desc
        elif full_heading and len(full_heading) > len(pertemuan) + 2:
            judul = full_heading
            desc = "" if _is_generic_btn_text(link_text) else link_text
        elif content_desc:
            judul, desc = content_desc, ("" if _is_generic_btn_text(link_text) else link_text)
        elif link_text and not _is_generic_btn_text(link_text):
            judul, desc = link_text, ""
        elif pertemuan:
            file_label = link_text.replace("Unduh ", "Berkas ").replace("unduh ", "Berkas ")
            judul, desc = f"{pertemuan} — {file_label}", ""
        else:
            judul, desc = link_text, ""
        push(judul, href, desc)
    return out


# ------------------------------------------------------------------
# Parsing monitoring absensi (/mhs/monitoring/{cid}/{tid})
# ------------------------------------------------------------------

def _css_class_hints(doc) -> dict:
    """Cari warna hijau (Hadir) / merah-nonhadir (Tidak Hadir) pada rule CSS inline <style>."""
    hints = {}
    css = "\n".join(st.get_text() for st in doc.select("style"))
    for cls, body in re.findall(r"\.([a-zA-Z0-9_-]+)\s*\{([^}]*)\}", css):
        low = body.lower()
        if any(c in low for c in ("#16a34a", "#22c55e", "#10b981", "#2ecc71", "#28a745", "#00c292", "#4caf50", "rgb(34, 197", "rgb(22, 163")):
            hints[cls.lower()] = "h"
        elif any(c in low for c in (
            "#dc2626", "#ef4444", "#e74c3c", "#f44336", "#d9534f", "#fb9678", "#e11d48",
            "rgb(239, 68", "rgb(220, 38",
            "#f59e0b", "#eab308", "#ffc107", "#3b82f6", "#0284c7", "#0ea5e9",
        )):
            hints[cls.lower()] = "a"
    return hints


def _classify_tile(el, css_hints: dict) -> str:
    """Klasifikasi kotak presensi SPOT hanya menjadi 'h' (Hadir), 'a' (Tidak Hadir), atau '' (Belum)."""
    cls_list = [c.lower() for c in (el.get("class") or [])]
    blob = " ".join(cls_list) + " " + (el.get("style") or "").lower() + " " + (el.get("title") or "").lower()
    for k, v in el.attrs.items():
        if str(k).startswith("data-"):
            blob += " " + str(v).lower()
    if any(w in blob for w in (
        "tidak", "alpa", "alpha", "absen", "sakit", "izin", "danger", "red", "rose", "merah",
        "#dc2626", "#ef4444", "#e74c3c", "#f44336", "#fb9678",
    )):
        return "a"
    if any(w in blob for w in (
        "hadir", "present", "success", "green", "emerald", "hijau",
        "#16a34a", "#22c55e", "#10b981", "#2ecc71", "#28a745", "#00c292",
    )):
        return "h"
    for c in cls_list:
        if c in css_hints:
            val = css_hints[c]
            if val == "h":
                return "h"
            if val in ("a", "s", "i"):
                return "a"
    return ""


def parse_monitoring(html: str) -> dict:
    """Parse rekap kehadiran dari halaman /mhs/monitoring/{cid}/{tid}."""
    out = {"meetings": [], "planned": 16, "hadir": None, "total_marked": None, "pct": None}
    if not html or BeautifulSoup is None:
        return out
    doc = BeautifulSoup(html, "html.parser")
    full_txt = text_of(doc)

    m = re.search(r"(?:(\d+)\s*%\s*)?hadir\s+(\d+)\s+dari\s+(\d+)", full_txt, re.I)
    if m:
        if m.group(1) is not None and _is_ascii_digits(m.group(1)):
            out["pct"] = int(m.group(1))
        if _is_ascii_digits(m.group(2)) and _is_ascii_digits(m.group(3)):
            out["hadir"] = int(m.group(2))
            out["total_marked"] = int(m.group(3))

    # Prioritas 1: struktur resmi SPOT <ol class="mon-strip"> dengan .mon-titik (maks 24 pertemuan)
    strip = doc.select("ol.mon-strip .mon-titik")
    if strip:
        slots = {}
        for idx, el in enumerate(strip, 1):
            txt = text_of(el)
            n = int(txt) if _is_ascii_digits(txt) else idx
            if not (1 <= n <= 24):
                continue
            cls_set = {c.lower() for c in (el.get("class") or [])}
            if "is-hadir" in cls_set:
                slots[n] = "h"
            elif "is-tidak" in cls_set or "is-alpa" in cls_set or "is-sakit" in cls_set or "is-izin" in cls_set:
                slots[n] = "a"
            elif "is-belum" in cls_set or "is-terkunci" in cls_set:
                slots[n] = ""
            else:
                slots[n] = _classify_tile(el, {})
        if slots:
            planned = max(slots.keys())
            out["planned"] = max(planned, 1)
            out["meetings"] = [slots.get(i, "") for i in range(1, out["planned"] + 1)]
            return out

    # Prioritas 2: container REKAP KEHADIRAN paling spesifik yang punya kotak nomor 1..24
    box = None
    for cand in doc.find_all(["div", "section", "article"]):
        t = text_of(cand).lower()
        if "rekap kehadiran" in t:
            nums = [
                el for el in cand.find_all(["a", "span", "div", "li", "button", "small"])
                if _is_ascii_digits(text_of(el)) and 1 <= int(text_of(el)) <= 24
                and not el.find(["a", "span", "div", "li", "button"])
            ]
            if len(nums) >= 4:
                box = cand  # loop outer->inner berakhir di container terdalam yang cocok

    if box is not None:
        css_hints = _css_class_hints(doc)
        slots = {}
        for el in box.find_all(["a", "span", "div", "li", "button", "small"]):
            if el.find(["a", "span", "div", "li", "button"]):
                continue
            txt = text_of(el)
            if _is_ascii_digits(txt):
                n = int(txt)
                if 1 <= n <= 24 and n not in slots:
                    slots[n] = _classify_tile(el, css_hints)
        if slots:
            planned = max(slots.keys())
            out["planned"] = max(planned, 1)
            out["meetings"] = [slots.get(i, "") for i in range(1, out["planned"] + 1)]

    # Fallback numerik kalau kelas CSS kotak tak dikenali tapi teks "hadir X dari Y" terbaca
    marked = sum(1 for x in out["meetings"] if x)
    if marked == 0 and out["total_marked"] is not None and 0 < out["total_marked"] <= 24:
        planned = min(24, max(out["planned"], out["total_marked"], 16))
        h_cnt = min(out["hadir"] or 0, out["total_marked"])
        a_cnt = max(0, out["total_marked"] - h_cnt)
        out["planned"] = planned
        out["meetings"] = (["h"] * h_cnt + ["a"] * a_cnt + [""] * planned)[:planned]

    return out
