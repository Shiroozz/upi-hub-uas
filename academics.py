"""Logika akademik: kalkulasi IPK/IPS (projector) dan absensi per matkul.

Semua fungsi menerima/mengembalikan struktur data JSON-ready (dict/list),
mudah diuji dan dipakai langsung oleh server.
"""
import math

import config


def _safe_int(val, default: int = 0) -> int:
    if val is None or isinstance(val, bool):
        return default
    try:
        f = float(val)
        if not math.isfinite(f):
            return default
        return int(f)
    except (ValueError, TypeError):
        return default


def _safe_float(val, default: float = 0.0) -> float:
    if val is None or isinstance(val, bool):
        return default
    try:
        f = float(val)
        if not math.isfinite(f):
            return default
        return f
    except (ValueError, TypeError):
        return default


# ------------------------------------------------------------------
# IPK / IPS
# ------------------------------------------------------------------

def grade_points(grade: str) -> float:
    return config.GRADES.get(str(grade or "").strip().upper(), None)


def course_summary(course: dict) -> dict:
    """Ringkasan satu matkul untuk kartu dashboard."""
    if not isinstance(course, dict):
        course = {}
    sks = max(0, _safe_int(course.get("sks"), 0))
    grade = str(course.get("grade") or "").strip().upper()
    pts = grade_points(grade)
    return {
        "id": course.get("id", ""),
        "nama": str(course.get("nama") or ""),
        "sks": sks,
        "grade": grade if pts is not None else "",
        "points": pts if pts is not None else None,
        "bobot_x_sks": round(pts * sks, 2) if pts is not None else None,
    }


def compute_gpa(courses: list, history: list) -> dict:
    """Hitung IPS (semester berjalan) & IPK (akumulasi + riwayat).

    courses  : matkul semester berjalan [{nama, sks, grade}]
               grade kosong = masih berjalan -> masuk sks_proyeksi
    history  : semester lampau [{term, sks, points}] (points = sum(bobot*sks))
    """
    courses = [c for c in (courses or []) if isinstance(c, dict)]
    history = [h for h in (history or []) if isinstance(h, dict)]

    # Semester berjalan
    cur_sks = 0
    cur_points = 0.0
    graded_sks = 0
    graded_points = 0.0
    for c in courses:
        s = course_summary(c)
        if s["points"] is None:
            continue
        cur_sks += s["sks"]
        cur_points += s["bobot_x_sks"] or 0.0
        graded_sks += s["sks"]
        graded_points += s["bobot_x_sks"] or 0.0

    # Riwayat semester lampau
    hist_sks = 0
    hist_points = 0.0
    for h in history:
        hist_sks += max(0, _safe_int(h.get("sks"), 0))
        hist_points += _safe_float(h.get("points"), 0.0)

    total_sks = hist_sks + graded_sks
    total_points = hist_points + graded_points

    ips = (graded_points / graded_sks) if graded_sks else None
    ipk = (total_points / total_sks) if total_sks else None

    # Proyeksi: matkul berjalan yang belum dinilai dianggap dapat nilai prediksi
    # (dihitung di frontend lewat endpoint /api/academics/project, fungsi project_gpa)
    return {
        "ips": round(ips, 2) if ips is not None else None,
        "ipk": round(ipk, 2) if ipk is not None else None,
        "sks_lalu": hist_sks,
        "poin_lalu": round(hist_points, 2),
        "sks_sekarang_graded": graded_sks,
        "sks_sekarang_total": sum(max(0, _safe_int(c.get("sks"), 0)) for c in courses),
        "total_sks": total_sks,
        "total_poin": round(total_points, 2),
    }


def project_gpa(courses: list, history: list, scenario: dict = None) -> dict:
    """Proyeksi IPK untuk skenario nilai pada matkul yang belum dinilai.

    scenario: {index atau id matkul -> grade}. Matkul tanpa grade di scenario
    dianggap dapat nilai default (parameter `default_grade`).
    """
    courses = [c for c in (courses or []) if isinstance(c, dict)]
    scenario = dict(scenario or {})
    default_grade = str(scenario.get("__default__") or "B").strip().upper()

    def grade_of(c, i):
        # Hanya matkul TANPA grade yang mengikuti skenario; yang sudah dinilai
        # dipakai apa adanya (nilai resmi tidak boleh "diproyeksikan" ulang).
        g = str(c.get("grade") or "").strip().upper()
        if g in config.GRADES:
            return g
        key = str(c.get("id") or i)
        if key in scenario:
            return str(scenario[key]).strip().upper()
        if str(i) in scenario:
            return str(scenario[str(i)]).strip().upper()
        return default_grade

    eff = []
    for i, c in enumerate(courses):
        g = grade_of(c, i)
        eff.append({"nama": str(c.get("nama") or ""), "sks": max(0, _safe_int(c.get("sks"), 0)),
                    "grade": g, "points": config.GRADES.get(g)})

    # Untuk proyeksi, matkul yang sudah dinilai (grade resmi) tetap dipakai apa
    # adanya; hanya yang "diasumsikan" (belum ada grade) yang mengikuti skenario.
    # compute_gpa sudah menghitung berdasarkan grade eff di atas.

    base = compute_gpa(eff, history)

    # Per-skenario per matkul: pengaruh jika matkul itu dapat grade lain
    per_course = []
    for i, c in enumerate(eff):
        variants = []
        for g in config.GRADE_ORDER:
            trial = [{"nama": x["nama"], "sks": x["sks"],
                      "grade": g if j == i else x["grade"]}
                     for j, x in enumerate(eff)]
            r = compute_gpa(trial, history)
            variants.append({"grade": g, "ipk": r["ipk"]})
        per_course.append({
            "nama": c["nama"],
            "sks": c["sks"],
            "assumed": c["grade"],
            "variants": variants,
        })

    return {"base": base, "per_course": per_course}


def needed_average(courses: list, history: list, target: float, remaining_sks: int) -> dict:
    """Rata-rata bobot minimum di sisa SKS agar IPK mencapai target."""
    target = _safe_float(target, 0.0)
    remaining_sks = _safe_int(remaining_sks, 0)
    base = compute_gpa(courses, history)
    total_sks = base["total_sks"]
    total_points = base["total_poin"]
    if remaining_sks <= 0:
        ok = (base["ipk"] or 0.0) >= target
        return {
            "remaining_sks": 0,
            "needed_avg": None if ok else float("inf"),
            "feasible": ok,
            "ipk_now": base["ipk"],
        }
    needed = (target * (total_sks + remaining_sks) - total_points) / remaining_sks
    return {
        "remaining_sks": remaining_sks,
        "needed_avg": round(needed, 2),
        "feasible": needed <= 4.0,
        "ipk_now": base["ipk"],
        "max_possible": round((total_points + 4.0 * remaining_sks) / (total_sks + remaining_sks), 2),
    }


# ------------------------------------------------------------------
# Absensi (Hadir / Tidak Hadir sesuai SPOT UPI)
# ------------------------------------------------------------------

def attendance_summary(course: dict, min_pct: int = None) -> dict:
    """Ringkasan kehadiran satu matkul (Hadir / Tidak Hadir).

    course["meetings"]: list status per pertemuan:
        "h" hadir, "a" tidak hadir (data lama "s"/"i" otomatis dinormalisasi
        menjadi tidak hadir), "" belum terjadi.
    """
    if not isinstance(course, dict):
        course = {}
    raw_min = min_pct if min_pct is not None else course.get("min_pct", config.DEFAULT_MIN_ATTENDANCE)
    eff_min = _safe_int(raw_min, config.DEFAULT_MIN_ATTENDANCE)
    if not (0 < eff_min <= 100):
        eff_min = config.DEFAULT_MIN_ATTENDANCE

    meetings = course.get("meetings")
    if not isinstance(meetings, list):
        meetings = []

    hadir = 0
    tidak_hadir = 0
    for m in meetings:
        code = str(m or "").strip().lower()
        if code == "h":
            hadir += 1
        elif code in ("a", "s", "i"):
            tidak_hadir += 1

    held = hadir + tidak_hadir
    raw_pct = (100.0 * hadir / held) if held else None
    pct = round(raw_pct) if raw_pct is not None else None

    # standar minimal 16 pertemuan per semester (atau lebih jika data melebihi 16)
    raw_planned = _safe_int(course.get("planned"), 16)
    if raw_planned <= 0:
        raw_planned = 16
    planned = max(16, raw_planned, held)
    remaining = max(0, planned - held)

    # Perbandingan float langsung — selaras dengan engine.cpp (84.6% < 85% -> danger=True)
    danger = (raw_pct is not None) and (raw_pct + 1e-9 < float(eff_min))

    # Sisa jatah tidak hadir murni berdasarkan batas minimal & jumlah tidak hadir:
    # jika Tidak Hadir = 0, sisa jatah penuh (misal 4x untuk 16 pertemuan min 75%, 3x untuk min 80%)
    # dan TIDAK ikut menyusut hanya karena pertemuan berlangsung.
    min_hadir_needed = math.ceil(planned * eff_min / 100.0) if eff_min > 0 else 0
    max_total_missed = max(0, planned - min_hadir_needed)
    max_absent_left = max(0, max_total_missed - tidak_hadir)

    # Warna peringatan (kuning) murni berbasis persentase mendekati batas ketentuan
    # (misal min 75%: <75% merah, 75%-84% kuning, >=85% hijau; min 80%: <80% merah, 80%-89% kuning, >=90% hijau).
    warn_cutoff = float(min(100, eff_min + 10))
    warn = (raw_pct is not None) and (not danger) and (raw_pct + 1e-9 < warn_cutoff)

    return {
        "planned": planned,
        "held": held,
        "remaining": remaining,
        "hadir": hadir,
        "tidak_hadir": tidak_hadir,
        "alpa": tidak_hadir,
        "sakit": 0,
        "izin": 0,
        "pct": pct,
        "min_pct": eff_min,
        "danger": danger,
        "warn": warn,
        "max_absent_left": max_absent_left,
        "max_alpha_left": max_absent_left,
    }


def attendance_totals(courses: list) -> dict:
    """Agregat kehadiran semua matkul."""
    courses = [c for c in (courses or []) if isinstance(c, dict)]
    tot = {"held": 0, "hadir": 0, "tidak_hadir": 0, "sakit": 0, "izin": 0, "alpa": 0}
    pcts = []
    danger_count = 0
    for c in courses:
        s = attendance_summary(c)
        for k in ("held", "hadir", "tidak_hadir", "sakit", "izin", "alpa"):
            tot[k] += s[k]
        if s["pct"] is not None:
            pcts.append(s["pct"])
        if s["danger"]:
            danger_count += 1
    tot["pct"] = round(100.0 * tot["hadir"] / tot["held"]) if tot["held"] else None
    tot["avg_pct"] = round(sum(pcts) / len(pcts)) if pcts else None
    tot["danger_count"] = danger_count
    return tot


# ------------------------------------------------------------------
# Tugas: sort & notifikasi
# ------------------------------------------------------------------

def _task_deadline_key(t: dict) -> float:
    ts = t.get("deadline_ts")
    if ts is None or isinstance(ts, bool):
        return float("inf")
    try:
        f = float(ts)
        return f if math.isfinite(f) else float("inf")
    except (ValueError, TypeError):
        return float("inf")


def sort_tasks(tugas: list) -> list:
    valid = [t for t in (tugas or []) if isinstance(t, dict)]
    return sorted(valid, key=lambda t: (
        1 if t.get("done") else 0,
        _task_deadline_key(t),
        str(t.get("course") or ""),
        str(t.get("judul") or ""),
    ))
