"""Scrape dashboard SPOT.

Cloudflare memblokir request HTTP langsung, sehingga fetch dilakukan dari dalam
panel QWebEngineView SPOT yang sudah lolos challenge, lalu diproses oleh
portal_sync.SpotSyncSession dan modul ini secara lokal di Python.
"""
import time

import academics
import spot_parse
import store

BG_INTERVAL_SECS = 45 * 60
AUTO_ARCHIVE_STREAK = 3


def merge_tugas(store_data: dict, parsed: list, cid: str, tid: str, course_name: str,
                tugas_url: str, now_ts: int, is_new_task: callable) -> dict:
    """Gabungkan hasil parse satu topik ke store. Return payload notifikasi."""
    notes = []
    seen = set()
    for pt in parsed:
        tid_key = f"{cid}:{pt['task_id']}"
        seen.add(tid_key)
        existing = next((t for t in store_data["tugas"]
                         if t.get("id") == tid_key
                         or (not t.get("id") and t.get("judul") == pt["judul"]
                             and t.get("course") == course_name)), None)
        if existing:
            existing["id"] = tid_key
            existing["cid"] = cid
            existing["tid"] = tid
            existing["missing_streak"] = 0
            if existing.get("done"):
                continue
            existing["judul"] = pt["judul"]
            existing["tenggat"] = pt["tenggat"]
            existing["deadline_ts"] = pt["deadline_ts"]
            existing["url"] = tugas_url
            if pt["pertemuan"]:
                existing["pertemuan"] = pt["pertemuan"]
            if pt["submitted"]:
                existing["done"] = True
                existing["status"] = "sudah"
                existing["done_reason"] = "submitted"
        else:
            past_due = pt["deadline_ts"] is not None and pt["deadline_ts"] < now_ts
            done = pt["submitted"]
            store_data["tugas"].append({
                "id": tid_key,
                "cid": cid,
                "tid": tid,
                "judul": pt["judul"],
                "status": "sudah" if done else "belum",
                "done": done,
                "done_reason": "submitted" if done else "",
                "url": tugas_url,
                "course": course_name,
                "pertemuan": pt["pertemuan"],
                "tenggat": pt["tenggat"],
                "deadline_ts": pt["deadline_ts"],
                "notified_new": done or past_due,
                "notified_due": done or past_due,
                "missing_streak": 0,
            })
            # tugas baru yang benar-benar baru -> kandidat notifikasi
            if not done and not past_due and is_new_task(tid_key):
                notes.append({
                    "title": f"Tugas Baru · {course_name}",
                    "body": f"{pt['judul']} (Tenggat: {pt['tenggat']})",
                    "url": tugas_url,
                })
    return {"seen": seen, "notes": notes}


def due_notifications(store_data: dict, now_ts: int) -> list:
    """Notifikasi tenggat <= 24 jam untuk tugas yang belum disebutkan."""
    notes = []
    for t in store_data["tugas"]:
        if t.get("done") or t.get("notified_due"):
            continue
        ts = t.get("deadline_ts")
        if not ts:
            continue
        rem = ts - now_ts
        if 0 < rem <= 86400:
            t["notified_due"] = True
            if store_data.get("notify_enabled", True):
                jam = (rem + 3599) // 3600
                notes.append({
                    "title": f"Tenggat Hari Ini · {t.get('course', '')}",
                    "body": f"{t.get('judul', '')} — sisa ~{jam} jam ({t.get('tenggat', '')})",
                    "url": t.get("url", ""),
                })
    return notes


def merge_materi(store_data: dict, parsed: list, course_name: str, cid: str = "", tid: str = "") -> int:
    known = {m.get("url"): m for m in store_data["materi"]}
    added = 0
    cid_s = str(cid or "").strip()
    tid_s = str(tid or "").strip()
    for m in parsed:
        ex = known.get(m["url"])
        if ex:
            ex.update({"judul": m["judul"], "course": course_name,
                       "pertemuan": m["pertemuan"], "deskripsi": m["deskripsi"]})
            if cid_s:
                ex["cid"] = cid_s
            if tid_s:
                ex["tid"] = tid_s
        else:
            item = {
                "judul": m["judul"], "url": m["url"], "course": course_name,
                "pertemuan": m["pertemuan"], "deskripsi": m["deskripsi"],
            }
            if cid_s:
                item["cid"] = cid_s
            if tid_s:
                item["tid"] = tid_s
            store_data["materi"].append(item)
            known[m["url"]] = store_data["materi"][-1]
            added += 1
    return added


def apply_scrape(store_data: dict, pages: dict, background: bool) -> dict:
    """Proses semua HTML yang dikumpulkan host.

    pages: {
      "mhs": <html /mhs>,
      "courses": {cid: {"name": ..., "html": ...}},
      "topics": {(cid, tid): {"tugas": <html>, "materi": <html|null>}},
    }
    Return: {user, notifications: [...], error: None}
    """
    now_ts = int(time.time())
    notes = []
    user = store_data["user"]

    mhs_html = pages.get("mhs") or ""
    if mhs_html:
        nim = spot_parse.extract_nim(mhs_html)
        if nim:
            user = nim
        student_name = spot_parse.extract_student_name(mhs_html)
        if student_name:
            store_data.setdefault("profile", {})["nama"] = student_name
        # Sinkronkan daftar matkul & SKS otomatis dari tabel /mhs SPOT
        mhs_courses = spot_parse.parse_courses_mhs(mhs_html)
        if mhs_courses:
            existing_list = store_data.setdefault("courses", [])
            for mc in mhs_courses:
                match = next(
                    (c for c in existing_list
                     if c.get("spot_cid") == mc["cid"]
                     or (c.get("nama") or "").strip().upper() == mc["nama"].strip().upper()),
                    None,
                )
                if match:
                    match["spot_cid"] = mc["cid"]
                    match["kode"] = mc["kode"]
                    match["nama"] = mc["nama"]
                    if mc["sks"] > 0:
                        match["sks"] = mc["sks"]
                    if mc["dosen"]:
                        match["dosen"] = mc["dosen"]
                else:
                    existing_list.append({
                        "id": f"spot_{mc['cid']}",
                        "spot_cid": mc["cid"],
                        "kode": mc["kode"],
                        "nama": mc["nama"],
                        "sks": mc["sks"] or 2,
                        "dosen": mc["dosen"],
                        "grade": "",
                        "planned": 16,
                        "meetings": [""] * 16,
                        "min_pct": 75,
                    })

    scraped_cids = set()
    seen_task_ids = set()
    first_seen = {t.get("id") for t in store_data["tugas"]}

    courses = pages.get("courses") or {}
    topics = pages.get("topics") or {}

    for cid, cdata in courses.items():
        name = cdata.get("name") or cid
        scraped_cids.add(cid)
        chtml = cdata.get("html") or ""
        for tid in spot_parse.topic_ids(chtml, cid):
            tdata = topics.get((cid, tid)) or topics.get(f"{cid}|{tid}")
            tugas_url = f"https://spot.upi.edu/mhs/tugas/{cid}/{tid}"
            thtml = (tdata or {}).get("tugas")
            if thtml:
                res = merge_tugas(store_data, spot_parse.parse_tugas_full(thtml),
                                  cid, tid, name, tugas_url, now_ts,
                                  is_new_task=lambda k: k not in first_seen)
                seen_task_ids |= res["seen"]
                notes.extend(res["notes"])
            if not background:
                mhtml = (tdata or {}).get("materi")
                if mhtml:
                    merge_materi(store_data, spot_parse.parse_materi(mhtml), name, cid=cid, tid=tid)

    # Auto-archive: tugas yang hilang dari SPOT 3x cek berturut-turut
    for t in store_data["tugas"]:
        if t.get("done") or t.get("cid") not in scraped_cids:
            continue
        key = (t.get("cid"), t.get("tid"))
        skipped = pages.get("skipped_topics") or set()
        if key in skipped:
            continue
        if t.get("id") not in seen_task_ids:
            t["missing_streak"] = (t.get("missing_streak") or 0) + 1
            if t["missing_streak"] >= AUTO_ARCHIVE_STREAK:
                t["done"] = True
                t["status"] = "sudah"
                t["done_reason"] = "closed"

    # Update absensi otomatis dari halaman /mhs/monitoring/{cid}/{tid}
    mon_pages = pages.get("monitoring") or {}
    for cid, mon_html in mon_pages.items():
        if not mon_html:
            continue
        mon = spot_parse.parse_monitoring(mon_html)
        course = next((c for c in (store_data.get("courses") or [])
                       if c.get("spot_cid") == cid or c.get("id") == f"spot_{cid}"), None)
        if course and mon.get("meetings"):
            course["spot_meetings"] = list(mon["meetings"])
            course["spot_planned"] = mon["planned"]
            course["spot_synced"] = True
            if not course.get("manual_attendance"):
                course["planned"] = mon["planned"]
                course["meetings"] = list(mon["meetings"])
            else:
                # Pertemuan yang sudah terisi resmi di SPOT selalu mengunci slot terkait.
                cur_m = list(course.get("meetings") or [])
                planned = max(int(course.get("planned") or 16), mon["planned"])
                while len(cur_m) < planned:
                    cur_m.append("")
                for i, sm in enumerate(mon["meetings"]):
                    if i < len(cur_m) and str(sm or "").lower() in ("h", "s", "i", "a"):
                        cur_m[i] = str(sm).lower()
                course["meetings"] = cur_m

    notes.extend(due_notifications(store_data, now_ts))

    store_data["user"] = user
    from datetime import datetime
    store_data["scraped_at"] = datetime.now().strftime("%d-%m-%Y %H:%M")
    store.save(store_data)
    return {"user": user, "notifications": notes, "error": None}


def dashboard_payload(store_data: dict, error: str = None, scraping: bool = False) -> dict:
    """Payload dashboard lengkap (tugas + materi + absensi + ringkasan IPK)."""
    courses = store_data.get("courses") or []
    payload = {
        "user": store_data.get("user", "default"),
        "notify_enabled": store_data.get("notify_enabled", True),
        "tugas": academics.sort_tasks(store_data.get("tugas") or []),
        "materi": store_data.get("materi") or [],
        "scraped_at": store_data.get("scraped_at"),
        "error": error,
        "scraping": bool(scraping),
        "attendance": academics.attendance_totals(courses),
        "attendance_courses": [
            {"id": c.get("id"), "nama": c.get("nama", ""),
             "kode": c.get("kode", ""), "dosen": c.get("dosen", ""),
             "sks": int(c.get("sks") or 0),
             "grade": (c.get("grade") or "").strip().upper(),
             "meetings": c.get("meetings") or [],
             "spot_meetings": c.get("spot_meetings") or [],
             "spot_synced": bool(c.get("spot_synced")),
             "manual_attendance": bool(c.get("manual_attendance")),
             "has_spot_snapshot": bool(c.get("spot_meetings")),
             **academics.attendance_summary(c)}
            for c in courses
        ],
        "gpa": academics.compute_gpa(courses, (store_data.get("profile") or {}).get("history") or []),
    }
    return payload
