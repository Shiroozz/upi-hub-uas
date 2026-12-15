"""Jembatan Python -> engine.exe (C++17 Core Engine) untuk UPI-Hub UAS."""
import json
import math
import os
import subprocess
import tempfile
import time

import config

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _resolve_engine_exe() -> str:
    finder = getattr(
        config,
        "find_resource",
        lambda n: os.path.join(getattr(config, "BASE_DIR", BASE_DIR), n),
    )
    return finder("engine.exe")


ENGINE_EXE = _resolve_engine_exe()


def _clean(val) -> str:
    return str(val or "").replace("\t", " ").replace("\r", " ").replace("\n", " ").strip()


def _normalize_four_floats(raw, defaults: list[float]) -> list[float]:
    out = []
    seq = raw if isinstance(raw, (list, tuple)) else []
    for i in range(4):
        val = defaults[i]
        if i < len(seq) and seq[i] is not None:
            try:
                val = float(seq[i])
            except (ValueError, TypeError):
                val = defaults[i]
        out.append(val)
    return out


def _normalize_bobot(raw) -> list[float]:
    defaults = [10.0, 25.0, 30.0, 35.0]
    vals = _normalize_four_floats(raw, defaults)
    vals = [max(0.0, v) if math.isfinite(v) else 0.0 for v in vals]
    if sum(vals) <= 0.0:
        return list(defaults)
    return vals


def _write_tsv(st: dict, path: str) -> None:
    st = st or {}
    prof = st.get("profile") or {}
    hist = prof.get("history") or []
    hist_sks = sum(int(h.get("sks") or 0) for h in hist)
    hist_pts = sum(float(h.get("points") or 0.0) for h in hist)
    target_ipk = float(prof.get("target_ipk") or 3.50)

    lines = [f"PROFILE\t{hist_sks}\t{hist_pts:.2f}\t{target_ipk:.2f}"]

    for idx, c in enumerate(st.get("courses") or []):
        cid = _clean(c.get("id")) or f"c_{idx}"
        kode = _clean(c.get("kode"))
        nama = _clean(c.get("nama"))
        sks = int(c.get("sks") or 0)
        min_pct = int(c.get("min_pct") or 75)
        planned = int(c.get("planned") or 16)
        grade = _clean(c.get("grade"))
        mt = c.get("meetings") or []
        mt_str = "".join((m if m in ("h", "s", "i", "a") else "_") for m in mt[:16])
        komp = _normalize_four_floats(c.get("komponen"), [90.0, 80.0, 75.0, 0.0])
        bobot = _normalize_bobot(c.get("bobot"))
        lines.append(
            f"COURSE\t{cid}\t{kode}\t{nama}\t{sks}\t{min_pct}\t{planned}\t{grade}\t{mt_str}"
            f"\t{komp[0]:.1f}\t{komp[1]:.1f}\t{komp[2]:.1f}\t{komp[3]:.1f}"
            f"\t{bobot[0]:.1f}\t{bobot[1]:.1f}\t{bobot[2]:.1f}\t{bobot[3]:.1f}"
        )

    course_sks = {c.get("nama", ""): int(c.get("sks") or 2) for c in (st.get("courses") or [])}
    now = time.time()
    for i, t in enumerate(st.get("tugas") or []):
        tid = _clean(t.get("id")) or f"t_{i}"
        judul = _clean(t.get("judul"))
        course = _clean(t.get("course"))
        sks = course_sks.get(t.get("course", ""), 3)
        dl = t.get("deadline_ts")
        hours_left = ((float(dl) - now) / 3600.0) if dl is not None else 120.0
        est = int(t.get("est_hours") or 3)
        done = 1 if t.get("done") else 0
        week_idx = max(0, min(15, int(max(0.0, hours_left) // (24 * 7))))
        lines.append(f"TUGAS\t{tid}\t{judul}\t{course}\t{sks}\t{hours_left:.1f}\t{est}\t{done}\t{week_idx}")

    for m in st.get("materi") or []:
        course = _clean(m.get("course"))
        pert = _clean(m.get("pertemuan"))
        judul = _clean(m.get("judul"))
        url = _clean(m.get("url"))
        desk = _clean(m.get("deskripsi"))
        lines.append(f"MATERI\t{course}\t{pert}\t{judul}\t{url}\t{desk}")

    day_map = {"senin": 0, "selasa": 1, "rabu": 2, "kamis": 3, "jumat": 4, "sabtu": 5, "minggu": 6}
    for s in st.get("schedule") or []:
        d_idx = day_map.get(_clean(s.get("day")).lower(), -1)
        if d_idx < 0:
            continue
        try:
            sp = _clean(s.get("start")).split(":")
            ep = _clean(s.get("end")).split(":")
            sh = int(sp[0])
            eh = int(ep[0])
            em = int(ep[1]) if len(ep) > 1 else 0
            if em > 0:
                eh += 1
        except (ValueError, IndexError):
            continue
        lines.append(f"CLASS\t{d_idx}\t{sh}\t{eh}\t{_clean(s.get('course'))}")

    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


def export_tsv_for_cli(state: dict) -> str:
    """Tulis data aktif ke file TSV sementara agar engine.exe CLI bisa dijalankan dengan data live."""
    out_dir = os.path.join(tempfile.gettempdir(), "upi-hub")
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "cli-active.tsv")
    _write_tsv(state or {}, out_path)
    return out_path


def run_engine(st: dict, query: str = "") -> dict:
    exe = ENGINE_EXE
    if not exe or not os.path.exists(exe):
        return {"ok": False, "error": "engine.exe belum dikompilasi. Jalankan build.bat."}

    fd, tmp_path = tempfile.mkstemp(prefix="upihub_", suffix=".tsv")
    os.close(fd)
    try:
        _write_tsv(st, tmp_path)
        proc = subprocess.run(
            [exe, "--json", tmp_path, query or ""],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if proc.returncode != 0:
            return {"ok": False, "error": proc.stderr.strip() or f"engine exit {proc.returncode}"}
        data = json.loads(proc.stdout)
        data["ok"] = True
        return data
    except Exception as e:
        return {"ok": False, "error": str(e)}
    finally:
        try:
            os.remove(tmp_path)
        except OSError:
            pass


def _whatif_python_fallback(course: dict, add_h: int = 0, add_i: int = 0, add_a: int = 0) -> dict:
    """Fallback Python jika engine.exe tidak tersedia (rumus identik dengan simulasiAbsenRow C++)."""
    course = course or {}
    planned = int(course.get("planned") or 16)
    min_pct = int(course.get("min_pct") or 75)
    eff_min = min_pct if 0 < min_pct <= 100 else 75
    add_h = max(0, int(add_h))
    add_i = max(0, int(add_i))
    add_a = max(0, int(add_a))

    row = [m for m in (course.get("meetings") or []) if m in ("h", "s", "i", "a")]
    row.extend(["h"] * add_h)
    row.extend(["i"] * add_i)
    row.extend(["a"] * add_a)

    hadir = sum(1 for x in row if x == "h")
    sakit = sum(1 for x in row if x == "s")
    izin = sum(1 for x in row if x == "i")
    alpa = sum(1 for x in row if x == "a")
    held = len(row)
    eff_planned = max(planned if planned > 0 else 16, held)
    raw_pct = (100.0 * hadir / held) if held > 0 else 100.0
    pct = round(raw_pct, 1)
    safe = True if held == 0 else (raw_pct + 1e-9 >= float(eff_min))

    missed = held - hadir
    if held < eff_planned:
        min_hadir_needed = math.ceil(eff_planned * eff_min / 100.0)
        max_total_missed = eff_planned - min_hadir_needed
        rem_meetings = eff_planned - held
        max_alpha_left = max(0, min(rem_meetings, max_total_missed - missed))
    elif held > 0 and safe:
        max_alpha_left = max(0, (hadir * 100) // eff_min - held)
    else:
        max_alpha_left = 0

    return {
        "ok": True,
        "id": _clean(course.get("id")),
        "nama": course.get("nama", ""),
        "hadir": hadir,
        "sakit": sakit,
        "izin": izin,
        "alpa": alpa,
        "held": held,
        "planned": eff_planned,
        "pct": pct,
        "min_pct": eff_min,
        "safe": safe,
        "max_alpha_left": max_alpha_left,
        "engine": "python-fallback",
    }


def whatif_attendance(state_or_course: dict, *args, course_id=None, add_h: int = 0, add_i: int = 0, add_a: int = 0) -> dict:
    """Simulasi What-If absensi melalui engine.exe --whatif (simulasiAbsenRow C++).

    Mendukung dua pola pemanggilan agar kompatibel lintas modul:
      1. whatif_attendance(state, course_id, add_h=0, add_i=0, add_a=0)
      2. whatif_attendance(course, add_h=0, add_i=0, add_a=0)
    Fallback ke Python hanya bila engine.exe tidak ditemukan.
    """
    is_state = isinstance(state_or_course, dict) and isinstance(state_or_course.get("courses"), list)
    if is_state:
        state = state_or_course
        pos = list(args)
        if course_id is None and pos:
            course_id = pos.pop(0)
        if len(pos) > 0:
            add_h = pos[0]
        if len(pos) > 1:
            add_i = pos[1]
        if len(pos) > 2:
            add_a = pos[2]
        cid = _clean(course_id)
        course = next(
            (c for c in (state.get("courses") or []) if _clean(c.get("id")) == cid
             or _clean(c.get("kode")).lower() == cid.lower()
             or _clean(c.get("nama")).lower() == cid.lower()),
            None,
        )
        if course is None:
            return {"ok": False, "error": f"Mata kuliah '{cid}' tidak ditemukan."}
    else:
        course = dict(state_or_course or {})
        pos = list(args)
        if len(pos) > 0:
            add_h = pos[0]
        if len(pos) > 1:
            add_i = pos[1]
        if len(pos) > 2:
            add_a = pos[2]
        cid = _clean(course.get("id")) or "c_whatif"
        course["id"] = cid
        state = {"profile": {}, "courses": [course], "tugas": [], "materi": []}

    add_h = max(0, int(add_h))
    add_i = max(0, int(add_i))
    add_a = max(0, int(add_a))

    exe = ENGINE_EXE
    if not exe or not os.path.exists(exe):
        return _whatif_python_fallback(course, add_h, add_i, add_a)

    fd, tmp_path = tempfile.mkstemp(prefix="upihub_wi_", suffix=".tsv")
    os.close(fd)
    try:
        _write_tsv(state, tmp_path)
        proc = subprocess.run(
            [exe, "--whatif", tmp_path, cid, str(add_h), str(add_i), str(add_a)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if proc.returncode != 0:
            return {"ok": False, "error": proc.stderr.strip() or f"engine whatif exit {proc.returncode}"}
        data = json.loads(proc.stdout)
        data.setdefault("nama", course.get("nama", ""))
        return data
    except Exception as e:
        return {"ok": False, "error": str(e)}
    finally:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
