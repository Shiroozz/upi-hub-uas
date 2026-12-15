"""Logika akademik: kalkulasi IPK/IPS (projector) dan absensi per matkul.

Semua fungsi menerima/mengembalikan struktur data JSON-ready (dict/list),
mudah diuji dan dipakai langsung oleh server.
"""
import math

import config


# ------------------------------------------------------------------
# IPK / IPS
# ------------------------------------------------------------------

def grade_points(grade: str) -> float:
    return config.GRADES.get((grade or "").strip().upper(), None)


def course_summary(course: dict) -> dict:
    """Ringkasan satu matkul untuk kartu dashboard."""
    sks = int(course.get("sks") or 0)
    grade = (course.get("grade") or "").strip().upper()
    pts = grade_points(grade)
    return {
        "id": course.get("id", ""),
        "nama": course.get("nama", ""),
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
        hist_sks += int(h.get("sks") or 0)
        hist_points += float(h.get("points") or 0.0)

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
        "sks_sekarang_total": sum(int(c.get("sks") or 0) for c in courses),
        "total_sks": total_sks,
        "total_poin": round(total_points, 2),
    }


def project_gpa(courses: list, history: list, scenario: dict = None) -> dict:
    """Proyeksi IPK untuk skenario nilai pada matkul yang belum dinilai.

    scenario: {index atau id matkul -> grade}. Matkul tanpa grade di scenario
    dianggap dapat nilai default (parameter `default_grade`).
    """
    scenario = dict(scenario or {})
    default_grade = (scenario.get("__default__") or "B").upper()

    def grade_of(c, i):
        # Hanya matkul TANPA grade yang mengikuti skenario; yang sudah dinilai
        # dipakai apa adanya (nilai resmi tidak boleh "diproyeksikan" ulang).
        g = (c.get("grade") or "").strip().upper()
        if g in config.GRADES:
            return g
        key = str(c.get("id") or i)
        if key in scenario:
            return str(scenario[key]).upper()
        if str(i) in scenario:
            return str(scenario[str(i)]).upper()
        return default_grade

    eff = []
    for i, c in enumerate(courses):
        g = grade_of(c, i)
        eff.append({"nama": c.get("nama", ""), "sks": int(c.get("sks") or 0),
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
    base = compute_gpa(courses, history)
    total_sks = base["total_sks"]
    total_points = base["total_poin"]
    if remaining_sks <= 0:
        ok = (base["ipk"] or 0) >= target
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
# Absensi
# ------------------------------------------------------------------

def attendance_summary(course: dict, min_pct: int = None) -> dict:
    """Ringkasan kehadiran satu matkul.

    course["meetings"]: list status per pertemuan:
        "h" hadir, "s" sakit, "i" izin, "a" alpa, "" belum terjadi.
    """
    min_pct = min_pct if min_pct is not None else course.get("min_pct", config.DEFAULT_MIN_ATTENDANCE)
    meetings = course.get("meetings") or []
    total = len(meetings)
    held = sum(1 for m in meetings if m)  # pertemuan yang sudah terjadi
    counts = {"h": 0, "s": 0, "i": 0, "a": 0}
    for m in meetings:
        m = (m or "").lower()
        if m in counts:
            counts[m] += 1

    # SIKAP: status yang menghitung kehadiran. Umumnya sakit/izin tetap dihitung
    # hadir secara administrasi di beberapa prodi; default UPI: hanya H yang penuh.
    present = counts["h"]
    raw_pct = (100.0 * present / held) if held else None
    pct = round(raw_pct) if raw_pct is not None else None

    # pertemuan tersisa dalam semester (asumsi 16 pertemuan total)
    planned = int(course.get("planned") or 16)
    eff_planned = max(planned if planned > 0 else 16, held)
    remaining = max(0, planned - held)

    eff_min = int(min_pct) if (min_pct is not None and 0 < int(min_pct) <= 100) else config.DEFAULT_MIN_ATTENDANCE
    # Perbandingan float langsung — selaras dengan engine.cpp (84.6% < 85% -> danger=True)
    danger = (raw_pct is not None) and (raw_pct + 1e-9 < float(eff_min))

    # Hitung sisa jatah alpa berbasis total pertemuan terencana (planned),
    # selaras dengan simulasiAbsenRow() di engine.cpp & _whatif_python_fallback() di engine_bridge.py
    max_alpha = None
    if held and eff_min > 0:
        missed = held - present
        if held < eff_planned:
            min_hadir_needed = math.ceil(eff_planned * eff_min / 100.0)
            max_total_missed = eff_planned - min_hadir_needed
            rem_meetings = eff_planned - held
            max_alpha = max(0, min(rem_meetings, max_total_missed - missed))
        elif not danger:
            max_alpha = max(0, (present * 100) // eff_min - held)
        else:
            max_alpha = 0

    warn = (pct is not None and not danger
            and max_alpha is not None and remaining > 0
            and max_alpha <= max(1, remaining // 4))

    return {
        "planned": planned,
        "held": held,
        "remaining": remaining,
        "hadir": counts["h"],
        "sakit": counts["s"],
        "izin": counts["i"],
        "alpa": counts["a"],
        "pct": pct,
        "min_pct": min_pct,
        "danger": danger,
        "warn": warn,
        "max_alpha_left": max_alpha,
    }


def attendance_totals(courses: list) -> dict:
    """Agregat kehadiran semua matkul."""
    tot = {"held": 0, "hadir": 0, "sakit": 0, "izin": 0, "alpa": 0}
    pcts = []
    for c in courses:
        s = attendance_summary(c)
        for k in ("held", "hadir", "sakit", "izin", "alpa"):
            tot[k] += s[k]
        if s["pct"] is not None:
            pcts.append(s["pct"])
    tot["pct"] = round(100.0 * tot["hadir"] / tot["held"]) if tot["held"] else None
    tot["avg_pct"] = round(sum(pcts) / len(pcts)) if pcts else None
    tot["danger_count"] = sum(1 for c in courses if attendance_summary(c)["danger"])
    return tot


# ------------------------------------------------------------------
# Tugas: sort & notifikasi
# ------------------------------------------------------------------

def sort_tasks(tugas: list) -> list:
    return sorted(tugas, key=lambda t: (
        1 if t.get("done") else 0,
        t.get("deadline_ts") if t.get("deadline_ts") is not None else float("inf"),
        t.get("course", ""),
        t.get("judul", ""),
    ))
