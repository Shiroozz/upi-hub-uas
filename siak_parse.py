"""Parser jadwal kuliah & profil ringan dari HTML portal SIAK UPI."""
import re
import secrets
from bs4 import BeautifulSoup

DAYS = ("Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu")
DAY_RE = re.compile(r"\b(Senin|Selasa|Rabu|Kamis|Jumat|Sabtu|Minggu)\b", re.IGNORECASE)
TIME_RANGE_RE = re.compile(
    r"(\d{1,2}[:.]\d{2})\s*(?:[-–—]|\bs/d\b)\s*(\d{1,2}[:.]\d{2})",
    re.IGNORECASE,
)
SINGLE_TIME_RE = re.compile(r"^\s*(\d{1,2}[:.]\d{2})(?::\d{2})?\s*$")
DOSEN_TITLE_RE = re.compile(
    r"(?:\b(?:Dr|Prof|Ir|Drs|Dra)\.|"
    r"\b(?:S\.Pd|M\.Pd|S\.Si|M\.Si|S\.Kom|M\.Kom|S\.T|M\.T|M\.T\.I|S\.Tr|M\.Ed|M\.Ag|S\.Ag|M\.Sc|Ph\.D|M\.Hum|S\.Hum|M\.Sn|M\.Ds)\b)",
    re.IGNORECASE,
)


def _norm_time(raw: str) -> str:
    """Normalisasi 'HH.MM'/'HH:MM' -> 'HH:MM' dengan validasi jam 00..23 & menit 00..59."""
    if not raw:
        return ""
    parts = raw.strip().replace(".", ":").split(":", 1)
    if len(parts) != 2:
        return ""
    h_s, m_s = parts[0].strip(), parts[1].strip()
    if not (h_s.isascii() and h_s.isdigit() and m_s.isascii() and m_s.isdigit()):
        return ""
    h, m = int(h_s), int(m_s)
    if not (0 <= h <= 23 and 0 <= m <= 59):
        return ""
    return f"{h:02d}:{m:02d}"


def _find_valid_time_range(text: str) -> tuple:
    """Cari rentang jam pertama yang valid (jam 00..23, menit 00..59)."""
    for tm in TIME_RANGE_RE.finditer(text or ""):
        st = _norm_time(tm.group(1))
        en = _norm_time(tm.group(2))
        if st and en:
            return st, en
    return "", ""


def _norm_cells(tr) -> list:
    return [re.sub(r"\s+", " ", td.get_text(" ", strip=True)).strip() for td in tr.find_all(["td", "th"])]


def _detect_header_map(rows: list) -> tuple:
    """Cari baris header tabel dan petakan indeks kolom SIAK."""
    for idx, tr in enumerate(rows[:3]):
        cells = _norm_cells(tr)
        if not cells:
            continue
        has_th = bool(tr.find("th"))
        joined = " ".join(c.lower() for c in cells)
        has_hdr_kw = ("mata kuliah" in joined or "matkul" in joined) and (
            "hari" in joined or "ruang" in joined or "jam" in joined
        )
        if not (has_th or has_hdr_kw):
            continue
        col_map = {}
        for ci, c in enumerate(cells):
            lc = c.lower()
            if ("mata kuliah" in lc or "matkul" in lc) and "course" not in col_map:
                col_map["course"] = ci
            elif ("dosen" in lc or "pengajar" in lc) and "dosen" not in col_map:
                col_map["dosen"] = ci
            elif "hari" in lc and "day" not in col_map:
                col_map["day"] = ci
            elif ("mulai" in lc or "start" in lc) and "start" not in col_map:
                col_map["start"] = ci
            elif ("selesai" in lc or "end" in lc) and "end" not in col_map:
                col_map["end"] = ci
            elif ("jam" in lc or "waktu" in lc) and "time" not in col_map:
                col_map["time"] = ci
            elif ("ruang" in lc or "lokasi" in lc) and "room" not in col_map:
                col_map["room"] = ci
        if "day" in col_map or "course" in col_map:
            return idx, col_map
    return -1, {}


def _is_time_cell(cell: str) -> bool:
    if _find_valid_time_range(cell)[0]:
        return True
    sm = SINGLE_TIME_RE.match(cell)
    return bool(sm and _norm_time(sm.group(1)))


def _extract_course_room(cells: list) -> tuple:
    course = ""
    dosen = ""
    room = ""
    for cell in cells:
        if DAY_RE.search(cell) or _is_time_cell(cell):
            continue
        if re.fullmatch(r"\d+", cell) or len(cell) <= 2:
            continue
        if DOSEN_TITLE_RE.search(cell):
            if not dosen:
                dosen = cell
            continue
        if not course and len(cell) >= 4 and not re.match(r"^[A-Z]{1,4}\d{2,4}$", cell):
            course = cell
        elif course and not room and len(cell) <= 180:
            room = cell
    if not course:
        for cell in cells:
            if (
                not DAY_RE.search(cell)
                and not _is_time_cell(cell)
                and not DOSEN_TITLE_RE.search(cell)
                and len(cell) >= 3
            ):
                course = cell
                break
    return course, dosen, room


def parse_siak_schedule(html: str) -> dict:
    """Ekstrak daftar jadwal kuliah dan info prodi dari HTML SIAK."""
    soup = BeautifulSoup(html or "", "html.parser")
    schedule = []
    seen = set()

    def _add(day: str, start: str, end: str, course: str, room: str, dosen: str = ""):
        if not course or not start or not end:
            return
        sig = (day, start, end, course.upper())
        if sig in seen:
            return
        seen.add(sig)
        schedule.append({
            "id": f"siak_{secrets.token_hex(4)}",
            "day": day,
            "start": start,
            "end": end,
            "course": course,
            "dosen": dosen,
            "room": room or "-",
            "source": "siak",
        })

    # 1. Tabel per <table> dengan pemetaan kolom header (MATA KULIAH | DOSEN | HARI | JAM | RUANGAN)
    for table in soup.find_all("table"):
        if table.find("table"):
            continue
        rows = table.find_all("tr")
        if not rows:
            continue
        hdr_idx, col_map = _detect_header_map(rows)

        for r_idx, tr in enumerate(rows):
            if r_idx == hdr_idx:
                continue
            cells = _norm_cells(tr)
            if len(cells) < 2:
                continue
            row_text = " | ".join(cells)

            # Ekstrak hari
            day_src = cells[col_map["day"]] if ("day" in col_map and col_map["day"] < len(cells)) else row_text
            dm = DAY_RE.search(day_src) or DAY_RE.search(row_text)
            if not dm:
                continue
            day = dm.group(1).capitalize()

            # Ekstrak jam mulai & selesai (tervalidasi 00..23 & 00..59)
            start = ""
            end = ""
            if "start" in col_map and "end" in col_map and col_map["start"] < len(cells) and col_map["end"] < len(cells):
                m1 = SINGLE_TIME_RE.match(cells[col_map["start"]])
                m2 = SINGLE_TIME_RE.match(cells[col_map["end"]])
                if m1 and m2:
                    s1 = _norm_time(m1.group(1))
                    s2 = _norm_time(m2.group(1))
                    if s1 and s2:
                        start, end = s1, s2
            if not start:
                time_src = cells[col_map["time"]] if ("time" in col_map and col_map["time"] < len(cells)) else row_text
                start, end = _find_valid_time_range(time_src)
                if not start:
                    start, end = _find_valid_time_range(row_text)
                if not start:
                    singles = []
                    for c in cells:
                        sm = SINGLE_TIME_RE.match(c)
                        if sm:
                            nt = _norm_time(sm.group(1))
                            if nt:
                                singles.append(nt)
                    if len(singles) < 2:
                        continue
                    start, end = singles[0], singles[1]

            if col_map:
                course = cells[col_map["course"]] if ("course" in col_map and col_map["course"] < len(cells)) else ""
                dosen = cells[col_map["dosen"]] if ("dosen" in col_map and col_map["dosen"] < len(cells)) else ""
                room = cells[col_map["room"]] if ("room" in col_map and col_map["room"] < len(cells)) else ""
                if not course:
                    course, fb_dosen, fb_room = _extract_course_room(cells)
                    if not dosen:
                        dosen = fb_dosen
                    if not room:
                        room = fb_room
            else:
                course, dosen, room = _extract_course_room(cells)

            _add(day, start, end, course, room, dosen)

    # 2. Fallback non-tabel (div / li yang memuat hari + rentang jam)
    if not schedule:
        for el in soup.find_all(["li", "div", "p"]):
            if el.find(["li", "tr"]):
                continue
            txt = re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip()
            if not (12 <= len(txt) <= 200):
                continue
            dm = DAY_RE.search(txt)
            start, end = _find_valid_time_range(txt)
            if not dm or not start or not end:
                continue
            day = dm.group(1).capitalize()
            cleaned = TIME_RANGE_RE.sub("", DAY_RE.sub("", txt)).strip(" |-·:,")
            parts = [p.strip() for p in re.split(r"\s*[|·]\s*", cleaned) if p.strip()]
            course = parts[0] if parts else cleaned
            room = parts[1] if len(parts) > 1 else ""
            _add(day, start, end, course, room)

    profile = {}
    full_txt = soup.get_text("\n", strip=True)
    m_prodi = re.search(r"(?:Program Studi|Prodi)\s*[:\-]\s*([^\n]{3,60})", full_txt, re.IGNORECASE)
    if m_prodi:
        profile["prodi"] = m_prodi.group(1).strip()

    return {"schedule": schedule, "profile": profile}
