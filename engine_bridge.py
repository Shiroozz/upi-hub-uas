"""Jembatan Python -> engine.exe (C++17 Core Engine) untuk UPI-Hub UAS."""
import json
import math
import os
import subprocess
import tempfile
import time

import academics
import config

MAX_PERTEMUAN = 24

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


def _safe_float(val, default: float = 0.0) -> float:
    if val is None or isinstance(val, bool):
        return default
    try:
        v = float(val)
    except (ValueError, TypeError):
        return default
    return v if math.isfinite(v) else default


def _safe_int(val, default: int = 0) -> int:
    if val is None or isinstance(val, bool):
        return default
    try:
        if isinstance(val, float):
            if not math.isfinite(val):
                return default
            return int(val)
        return int(val)
    except (ValueError, TypeError):
        try:
            v = float(val)
            return int(v) if math.isfinite(v) else default
        except (ValueError, TypeError):
            return default


def _normalize_meeting_char(raw) -> str:
    ch = str(raw or "").strip().lower()
    if ch == "h":
        return "h"
    if ch in ("a", "s", "i"):
        return "a"
    return "_"


def _normalize_four_floats(raw, defaults: list[float]) -> list[float]:
    out = []
    seq = raw if isinstance(raw, (list, tuple)) else []
    for i in range(4):
        val = defaults[i]
        if i < len(seq) and seq[i] is not None:
            val = _safe_float(seq[i], defaults[i])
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
    st = st if isinstance(st, dict) else {}
    prof = st.get("profile") if isinstance(st.get("profile"), dict) else {}
    hist = prof.get("history") if isinstance(prof.get("history"), list) else []
    hist_sks = sum(max(0, _safe_int(h.get("sks"), 0)) for h in hist if isinstance(h, dict))
    hist_pts = sum(_safe_float(h.get("points"), 0.0) for h in hist if isinstance(h, dict))
    raw_tipk = prof.get("target_ipk")
    target_ipk = _safe_float(raw_tipk, 3.50) if raw_tipk is not None else 3.50
    target_ipk = max(0.0, min(4.0, target_ipk))
    max_combos = max(1, min(100, _safe_int(prof.get("max_combos"), 30)))

    lines = [f"PROFILE\t{hist_sks}\t{hist_pts:.2f}\t{target_ipk:.2f}\t{max_combos}"]

    courses = [c for c in (st.get("courses") or []) if isinstance(c, dict)]
    for idx, c in enumerate(courses):
        cid = _clean(c.get("id")) or f"c_{idx}"
        kode = _clean(c.get("kode"))
        nama = _clean(c.get("nama"))
        sks = max(0, _safe_int(c.get("sks"), 0))
        raw_mp = _safe_int(c.get("min_pct"), 75)
        min_pct = raw_mp if 0 < raw_mp <= 100 else 75
        raw_pl = _safe_int(c.get("planned"), 16)
        planned = raw_pl if raw_pl > 0 else 16
        grade = _clean(c.get("grade"))
        mt = c.get("meetings") if isinstance(c.get("meetings"), (list, tuple)) else []
        mt_str = "".join(_normalize_meeting_char(m) for m in mt[:MAX_PERTEMUAN])
        komp = _normalize_four_floats(c.get("komponen"), [90.0, 80.0, 75.0, 0.0])
        bobot = _normalize_bobot(c.get("bobot"))
        lines.append(
            f"COURSE\t{cid}\t{kode}\t{nama}\t{sks}\t{min_pct}\t{planned}\t{grade}\t{mt_str}"
            f"\t{komp[0]:.1f}\t{komp[1]:.1f}\t{komp[2]:.1f}\t{komp[3]:.1f}"
            f"\t{bobot[0]:.1f}\t{bobot[1]:.1f}\t{bobot[2]:.1f}\t{bobot[3]:.1f}"
        )

    course_sks = {
        _clean(c.get("nama")): max(0, _safe_int(c.get("sks"), 2))
        for c in courses
    }
    raw_tugas = [t for t in (st.get("tugas") or []) if isinstance(t, dict)]
    try:
        sorted_tugas = academics.sort_tasks(raw_tugas)
    except Exception:
        sorted_tugas = sorted(
            raw_tugas,
            key=lambda t: (
                1 if t.get("done") else 0,
                _safe_float(t.get("deadline_ts"), float("inf")),
                _clean(t.get("course")),
                _clean(t.get("judul")),
            ),
        )

    now = time.time()
    for i, t in enumerate(sorted_tugas):
        tid = _clean(t.get("id")) or f"t_{i}"
        judul = _clean(t.get("judul"))
        course = _clean(t.get("course"))
        sks = course_sks.get(course, 3)
        dl_val = _safe_float(t.get("deadline_ts"), float("nan"))
        hours_left = ((dl_val - now) / 3600.0) if math.isfinite(dl_val) else 120.0
        if not math.isfinite(hours_left):
            hours_left = 120.0
        raw_est = _safe_int(t.get("est_hours"), 3)
        est = raw_est if raw_est > 0 else 3
        done = 1 if t.get("done") else 0
        week_idx = max(0, min(15, int(max(0.0, hours_left) // (24 * 7))))
        lines.append(f"TUGAS\t{tid}\t{judul}\t{course}\t{sks}\t{hours_left:.1f}\t{est}\t{done}\t{week_idx}")

    for m in (st.get("materi") or []):
        if not isinstance(m, dict):
            continue
        course = _clean(m.get("course"))
        pert = _clean(m.get("pertemuan"))
        judul = _clean(m.get("judul"))
        url = _clean(m.get("url"))
        desk = _clean(m.get("deskripsi"))
        lines.append(f"MATERI\t{course}\t{pert}\t{judul}\t{url}\t{desk}")

    day_map = {"senin": 0, "selasa": 1, "rabu": 2, "kamis": 3, "jumat": 4, "sabtu": 5, "minggu": 6}
    for s in (st.get("schedule") or []):
        if not isinstance(s, dict):
            continue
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

    for s in (st.get("study_schedule") or []):
        if not isinstance(s, dict):
            continue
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
        lines.append(f"STUDY\t{d_idx}\t{sh}\t{eh}\t{_clean(s.get('course'))}")

    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


def export_tsv_for_cli(state: dict) -> str:
    """Tulis data aktif ke file TSV sementara agar engine.exe CLI bisa dijalankan dengan data live."""
    out_dir = os.path.join(tempfile.gettempdir(), "upi-hub")
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "cli-active.tsv")
    _write_tsv(state or {}, out_path)
    return out_path


def _terminate_proc(proc: subprocess.Popen) -> None:
    if proc is None or proc.poll() is not None:
        return
    try:
        proc.terminate()
        proc.wait(timeout=0.5)
    except Exception:
        try:
            proc.kill()
            proc.wait(timeout=0.5)
        except Exception:
            pass


def run_engine(st: dict, query: str = "", cancel_event=None) -> dict:
    if cancel_event is not None and cancel_event.is_set():
        return {"ok": False, "cancelled": True, "error": "Dibatalkan."}

    exe = ENGINE_EXE
    if not exe or not os.path.exists(exe):
        return {"ok": False, "error": "engine.exe belum dikompilasi. Jalankan build.bat."}

    fd, tmp_path = tempfile.mkstemp(prefix="upihub_", suffix=".tsv")
    os.close(fd)
    proc = None
    out_f = None
    err_f = None
    try:
        _write_tsv(st, tmp_path)
        if cancel_event is not None and cancel_event.is_set():
            return {"ok": False, "cancelled": True, "error": "Dibatalkan."}

        out_f = tempfile.TemporaryFile(mode="w+b")
        err_f = tempfile.TemporaryFile(mode="w+b")
        proc = subprocess.Popen(
            [exe, "--json", tmp_path, query or ""],
            stdout=out_f,
            stderr=err_f,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

        deadline = time.monotonic() + 15.0
        while True:
            if cancel_event is not None and cancel_event.is_set():
                _terminate_proc(proc)
                return {"ok": False, "cancelled": True, "error": "Dibatalkan."}
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                _terminate_proc(proc)
                return {"ok": False, "error": "engine.exe timeout setelah 15 detik."}
            try:
                proc.wait(timeout=min(0.05, remaining))
                break
            except subprocess.TimeoutExpired:
                continue

        out_f.seek(0)
        err_f.seek(0)
        stdout_text = out_f.read().decode("utf-8", errors="replace")
        stderr_text = err_f.read().decode("utf-8", errors="replace")

        if proc.returncode != 0:
            return {"ok": False, "error": stderr_text.strip() or f"engine exit {proc.returncode}"}
        data = json.loads(stdout_text)
        data["ok"] = True
        return data
    except Exception as e:
        return {"ok": False, "error": str(e)}
    finally:
        _terminate_proc(proc)
        for fh in (out_f, err_f):
            if fh is not None:
                try:
                    fh.close()
                except OSError:
                    pass
        try:
            os.remove(tmp_path)
        except OSError:
            pass


def _whatif_python_fallback(course: dict, add_h: int = 0, add_a: int = 0, add_i: int = 0) -> dict:
    """Fallback Python jika engine.exe gagal/tidak tersedia (rumus identik dengan simulasiAbsenRow C++)."""
    course = course if isinstance(course, dict) else {}
    raw_planned = _safe_int(course.get("planned"), 16)
    planned = raw_planned if raw_planned > 0 else 16
    raw_min = _safe_int(course.get("min_pct"), 75)
    eff_min = raw_min if 0 < raw_min <= 100 else 75
    add_h = max(0, _safe_int(add_h, 0))
    total_add_a = max(0, _safe_int(add_a, 0)) + max(0, _safe_int(add_i, 0))

    raw_mt = course.get("meetings") if isinstance(course.get("meetings"), (list, tuple)) else []
    row = []
    for m in raw_mt[:MAX_PERTEMUAN]:
        ch = _normalize_meeting_char(m)
        if ch in ("h", "a"):
            row.append(ch)
    row.extend(["h"] * add_h)
    row.extend(["a"] * total_add_a)

    hadir = sum(1 for x in row if x == "h")
    tidak_hadir = sum(1 for x in row if x == "a")
    held = len(row)
    eff_planned = max(planned, held)
    raw_pct = (100.0 * hadir / held) if held > 0 else 100.0
    pct = round(raw_pct, 1)
    safe = True if held == 0 else (raw_pct + 1e-9 >= float(eff_min))

    missed = tidak_hadir
    if held < eff_planned:
        min_hadir_needed = math.ceil(eff_planned * eff_min / 100.0)
        max_total_missed = eff_planned - min_hadir_needed
        rem_meetings = eff_planned - held
        max_absent_left = max(0, min(rem_meetings, max_total_missed - missed))
    elif held > 0 and safe:
        max_absent_left = max(0, (hadir * 100) // eff_min - held)
    else:
        max_absent_left = 0

    return {
        "ok": True,
        "id": _clean(course.get("id")),
        "nama": course.get("nama", ""),
        "hadir": hadir,
        "tidak_hadir": tidak_hadir,
        "alpa": tidak_hadir,
        "held": held,
        "planned": eff_planned,
        "pct": pct,
        "min_pct": eff_min,
        "safe": safe,
        "max_absent_left": max_absent_left,
        "max_alpha_left": max_absent_left,
        "engine": "python-fallback",
    }


def whatif_attendance(state_or_course: dict, *args, course_id=None, add_h: int = 0, add_a: int = 0, add_i: int = 0) -> dict:
    """Simulasi What-If absensi (Hadir / Tidak Hadir) melalui engine.exe --whatif (simulasiAbsenRow C++).

    Mendukung pola pemanggilan baru maupun kompatibel lama:
      1. whatif_attendance(course, add_h=0, add_a=0)
      2. whatif_attendance(state, course_id, add_h=0, add_a=0)
      3. Pola lama 3 argumen (add_h, add_i, add_a) -> add_i otomatis digabung ke add_a.
    Selalu fallback ke _whatif_python_fallback() jika engine.exe hilang, error, timeout, atau diblokir AV.
    """
    is_state = isinstance(state_or_course, dict) and isinstance(state_or_course.get("courses"), list)
    if is_state:
        state = state_or_course
        pos = list(args)
        if course_id is None and pos:
            course_id = pos.pop(0)
        if len(pos) == 1:
            add_h = pos[0]
        elif len(pos) == 2:
            add_h = pos[0]
            add_a = pos[1]
        elif len(pos) >= 3:
            add_h = pos[0]
            add_i = pos[1]
            add_a = pos[2]
        cid = _clean(course_id)
        course = next(
            (c for c in (state.get("courses") or []) if isinstance(c, dict) and (
                _clean(c.get("id")) == cid
                or _clean(c.get("kode")).lower() == cid.lower()
                or _clean(c.get("nama")).lower() == cid.lower()
            )),
            None,
        )
        if course is None:
            return {"ok": False, "error": f"Mata kuliah '{cid}' tidak ditemukan."}
    else:
        course = dict(state_or_course or {})
        pos = list(args)
        if len(pos) == 1:
            add_h = pos[0]
        elif len(pos) == 2:
            add_h = pos[0]
            add_a = pos[1]
        elif len(pos) >= 3:
            add_h = pos[0]
            add_i = pos[1]
            add_a = pos[2]
        cid = _clean(course.get("id")) or "c_whatif"
        course["id"] = cid
        state = {"profile": {}, "courses": [course], "tugas": [], "materi": []}

    total_add_h = max(0, _safe_int(add_h, 0))
    total_add_a = max(0, _safe_int(add_a, 0)) + max(0, _safe_int(add_i, 0))

    exe = ENGINE_EXE
    if not exe or not os.path.exists(exe):
        return _whatif_python_fallback(course, total_add_h, total_add_a)

    fd, tmp_path = tempfile.mkstemp(prefix="upihub_wi_", suffix=".tsv")
    os.close(fd)
    try:
        _write_tsv(state, tmp_path)
        proc = subprocess.run(
            [exe, "--whatif", tmp_path, cid, str(total_add_h), str(total_add_a)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if proc.returncode != 0:
            return _whatif_python_fallback(course, total_add_h, total_add_a)
        data = json.loads(proc.stdout)
        if not isinstance(data, dict) or not data.get("ok"):
            return _whatif_python_fallback(course, total_add_h, total_add_a)
        data.setdefault("nama", course.get("nama", ""))
        return data
    except Exception:
        return _whatif_python_fallback(course, total_add_h, total_add_a)
    finally:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
