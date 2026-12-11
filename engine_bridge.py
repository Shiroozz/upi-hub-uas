"""Jembatan Python -> engine.exe (C++17 Core Engine) untuk UPI-Hub UAS."""
import json
import os
import subprocess
import tempfile
import time

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ENGINE_EXE = os.path.join(BASE_DIR, "engine.exe")


def _clean(val) -> str:
    return str(val or "").replace("\t", " ").replace("\r", " ").replace("\n", " ").strip()


def _write_tsv(st: dict, path: str) -> None:
    prof = st.get("profile") or {}
    hist = prof.get("history") or []
    hist_sks = sum(int(h.get("sks") or 0) for h in hist)
    hist_pts = sum(float(h.get("points") or 0.0) for h in hist)
    target_ipk = float(prof.get("target_ipk") or 3.50)

    lines = [f"PROFILE\t{hist_sks}\t{hist_pts:.2f}\t{target_ipk:.2f}"]

    for c in st.get("courses") or []:
        cid = _clean(c.get("id"))
        kode = _clean(c.get("kode"))
        nama = _clean(c.get("nama"))
        sks = int(c.get("sks") or 0)
        min_pct = int(c.get("min_pct") or 75)
        planned = int(c.get("planned") or 16)
        grade = _clean(c.get("grade"))
        mt = c.get("meetings") or []
        mt_str = "".join((m if m in ("h", "s", "i", "a") else "_") for m in mt[:16])
        komp = c.get("komponen") or [90, 80, 75, 0]
        lines.append(
            f"COURSE\t{cid}\t{kode}\t{nama}\t{sks}\t{min_pct}\t{planned}\t{grade}\t{mt_str}"
            f"\t{float(komp[0]):.1f}\t{float(komp[1]):.1f}\t{float(komp[2]):.1f}\t{float(komp[3]):.1f}"
        )

    course_sks = {c.get("nama", ""): int(c.get("sks") or 2) for c in (st.get("courses") or [])}
    now = time.time()
    for i, t in enumerate(st.get("tugas") or []):
        tid = _clean(t.get("id") or f"t_{i}")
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

    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def run_engine(st: dict, query: str = "") -> dict:
    if not os.path.exists(ENGINE_EXE):
        return {"ok": False, "error": "engine.exe belum dikompilasi. Jalankan build.bat."}

    fd, tmp_path = tempfile.mkstemp(prefix="upihub_", suffix=".tsv")
    os.close(fd)
    try:
        _write_tsv(st, tmp_path)
        proc = subprocess.run(
            [ENGINE_EXE, "--json", tmp_path, query or ""],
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


def whatif_attendance(course: dict, add_h: int = 0, add_i: int = 0, add_a: int = 0) -> dict:
    planned = int(course.get("planned") or 16)
    min_pct = int(course.get("min_pct") or 75)
    row = [m for m in (course.get("meetings") or []) if m in ("h", "s", "i", "a")]
    row.extend(["h"] * max(0, add_h))
    row.extend(["i"] * max(0, add_i))
    row.extend(["a"] * max(0, add_a))
    hadir = sum(1 for x in row if x == "h")
    held = len(row)
    pct = round(100.0 * hadir / held) if held else 100
    max_alpha_left = max(0, (hadir * 100) // min_pct - held) if (held and min_pct > 0) else 0
    return {
        "ok": True,
        "nama": course.get("nama", ""),
        "held": held,
        "planned": max(planned, held),
        "hadir": hadir,
        "pct": pct,
        "min_pct": min_pct,
        "safe": pct >= min_pct,
        "max_alpha_left": max_alpha_left,
    }
