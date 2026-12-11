"""Parser jadwal kuliah & profil ringan dari HTML portal SIAK UPI."""
import re
import secrets
from bs4 import BeautifulSoup

DAYS = ("Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu")
DAY_RE = re.compile(r"\b(Senin|Selasa|Rabu|Kamis|Jumat|Sabtu)\b", re.IGNORECASE)
TIME_RANGE_RE = re.compile(r"(\d{1,2}[:.]\d{2})\s*[-–—s/d]+\s*(\d{1,2}[:.]\d{2})")
SINGLE_TIME_RE = re.compile(r"^\s*(\d{1,2}[:.]\d{2})(?::\d{2})?\s*$")


def _norm_time(raw: str) -> str:
    h, m = raw.replace(".", ":").split(":", 1)
    return f"{int(h):02d}:{int(m):02d}"


def _extract_course_room(cells: list) -> tuple:
    course = ""
    room = ""
    for cell in cells:
        if DAY_RE.search(cell) or TIME_RANGE_RE.search(cell) or SINGLE_TIME_RE.match(cell):
            continue
        if re.fullmatch(r"\d+", cell) or len(cell) <= 2:
            continue
        if not course and len(cell) >= 4 and not re.match(r"^[A-Z]{1,4}\d{2,4}$", cell):
            course = cell
        elif course and not room and len(cell) <= 36:
            room = cell
    if not course:
        for cell in cells:
            if not DAY_RE.search(cell) and not TIME_RANGE_RE.search(cell) and not SINGLE_TIME_RE.match(cell) and len(cell) >= 3:
                course = cell
                break
    return course, room


def parse_siak_schedule(html: str) -> dict:
    """Ekstrak daftar jadwal kuliah dan info prodi dari HTML SIAK."""
    soup = BeautifulSoup(html or "", "html.parser")
    schedule = []
    seen = set()

    def _add(day: str, start: str, end: str, course: str, room: str):
        if not course:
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
            "room": room or "-",
            "source": "siak",
        })

    # 1. Tabel <tr> (mendukung rentang 1 sel maupun 2 sel jam mulai/selesai terpisah)
    for tr in soup.find_all("tr"):
        cells = [re.sub(r"\s+", " ", td.get_text(" ", strip=True)).strip() for td in tr.find_all(["td", "th"])]
        if len(cells) < 2:
            continue
        row_text = " | ".join(cells)
        dm = DAY_RE.search(row_text)
        if not dm:
            continue

        day = dm.group(1).capitalize()
        tm = TIME_RANGE_RE.search(row_text)
        if tm:
            start = _norm_time(tm.group(1))
            end = _norm_time(tm.group(2))
        else:
            singles = [SINGLE_TIME_RE.match(c).group(1) for c in cells if SINGLE_TIME_RE.match(c)]
            if len(singles) < 2:
                continue
            start = _norm_time(singles[0])
            end = _norm_time(singles[1])

        course, room = _extract_course_room(cells)
        _add(day, start, end, course, room)

    # 2. Fallback non-tabel (div / li yang memuat hari + rentang jam)
    if not schedule:
        for el in soup.find_all(["li", "div", "p"]):
            if el.find(["li", "tr"]):
                continue
            txt = re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip()
            if not (12 <= len(txt) <= 200):
                continue
            dm = DAY_RE.search(txt)
            tm = TIME_RANGE_RE.search(txt)
            if not dm or not tm:
                continue
            day = dm.group(1).capitalize()
            start = _norm_time(tm.group(1))
            end = _norm_time(tm.group(2))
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
