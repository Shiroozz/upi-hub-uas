"""Orkestrasi sinkronisasi SPOT & SIAK tanpa server HTTP lokal."""
import os
import time
from urllib.parse import urlsplit

import config
import scraper
import siak_parse
import spot_parse
import store

DUMP_DIR = config.DUMP_DIR
MAX_DUMP_FILES = 30


def _spot_origin() -> str:
    """Ambil origin (scheme://netloc) dari config.SPOT_URL agar path /mhs tidak pernah dobel."""
    parts = urlsplit(config.SPOT_URL)
    if parts.scheme and parts.netloc:
        return f"{parts.scheme}://{parts.netloc}"
    return config.SPOT_URL.rstrip("/")


def _dump_html(name: str, html: str) -> None:
    if os.environ.get("UPIHUB_DEBUG_DUMP") != "1":
        return
    try:
        os.makedirs(DUMP_DIR, exist_ok=True)
        out = os.path.join(DUMP_DIR, name)
        with open(out, "w", encoding="utf-8") as f:
            f.write(html or "")
        entries = []
        for fn in os.listdir(DUMP_DIR):
            p = os.path.join(DUMP_DIR, fn)
            if os.path.isfile(p):
                try:
                    entries.append((os.path.getmtime(p), p))
                except OSError:
                    pass
        if len(entries) > MAX_DUMP_FILES:
            entries.sort()
            for _, old_p in entries[:-MAX_DUMP_FILES]:
                try:
                    os.remove(old_p)
                except OSError:
                    pass
    except OSError:
        pass


def _is_empty_state(st: dict) -> bool:
    if not isinstance(st, dict):
        return True
    prof = st.get("profile") or {}
    return not (
        (st.get("courses") or [])
        or (st.get("schedule") or [])
        or (st.get("tugas") or [])
        or (st.get("materi") or [])
        or (prof.get("history") or [])
    )


def _valid_bobot(raw) -> list | None:
    if not isinstance(raw, (list, tuple)) or len(raw) != 4:
        return None
    try:
        vals = [float(x) for x in raw]
    except (ValueError, TypeError):
        return None
    if any(v < 0 for v in vals) or sum(vals) <= 0:
        return None
    return [int(v) if float(v).is_integer() else round(v, 2) for v in vals]


def _collect_course_bobot(courses: list) -> dict:
    """Peta bobot custom per spot_cid, kode, dan nama matkul."""
    saved = {}
    for c in courses or []:
        bobot = _valid_bobot(c.get("bobot"))
        if bobot is None:
            continue
        cid = str(c.get("spot_cid") or "").strip()
        kode = str(c.get("kode") or "").strip().upper()
        nama = str(c.get("nama") or "").strip().upper()
        if cid:
            saved[("cid", cid)] = list(bobot)
        if kode:
            saved[("kode", kode)] = list(bobot)
        if nama:
            saved[("nama", nama)] = list(bobot)
    return saved


def _restore_course_bobot(courses: list, saved_bobot: dict) -> bool:
    changed = False
    for c in courses or []:
        cid = str(c.get("spot_cid") or "").strip()
        kode = str(c.get("kode") or "").strip().upper()
        nama = str(c.get("nama") or "").strip().upper()
        found = None
        if cid and ("cid", cid) in saved_bobot:
            found = saved_bobot[("cid", cid)]
        elif kode and ("kode", kode) in saved_bobot:
            found = saved_bobot[("kode", kode)]
        elif nama and ("nama", nama) in saved_bobot:
            found = saved_bobot[("nama", nama)]
        if found is not None and _valid_bobot(c.get("bobot")) != found:
            c["bobot"] = list(found)
            changed = True
    return changed


def _migrate_default_into(target_st: dict, default_st: dict) -> None:
    """Migrasikan data lokal (jadwal manual, tugas manual, riwayat IPK, bobot) dari default ke NIM baru."""
    if not isinstance(default_st, dict) or _is_empty_state(default_st):
        return

    # 1. Jadwal manual (non-siak, non-demo)
    cur_sched = target_st.setdefault("schedule", [])
    seen_sched = {
        (s.get("day"), s.get("start"), s.get("end"), str(s.get("course") or "").strip().upper())
        for s in cur_sched
    }
    for s in default_st.get("schedule") or []:
        if s.get("demo") or s.get("source") == "siak":
            continue
        sig = (s.get("day"), s.get("start"), s.get("end"), str(s.get("course") or "").strip().upper())
        if sig not in seen_sched:
            seen_sched.add(sig)
            cur_sched.append(dict(s))

    # 2. Tugas manual (source == "manual", non-demo)
    cur_tasks = target_st.setdefault("tugas", [])
    seen_tids = {t.get("id") for t in cur_tasks if t.get("id")}
    for t in default_st.get("tugas") or []:
        if t.get("demo") or t.get("source") != "manual":
            continue
        tid = t.get("id")
        if not tid or tid not in seen_tids:
            if tid:
                seen_tids.add(tid)
            cur_tasks.append(dict(t))

    # 3. Riwayat IPK & target IPK
    dprof = default_st.get("profile") or {}
    tprof = target_st.setdefault("profile", {})
    cur_hist = tprof.setdefault("history", [])
    seen_hist = {(h.get("term"), h.get("sks"), h.get("points")) for h in cur_hist}
    for h in dprof.get("history") or []:
        if h.get("demo"):
            continue
        hsig = (h.get("term"), h.get("sks"), h.get("points"))
        if hsig not in seen_hist:
            seen_hist.add(hsig)
            cur_hist.append(dict(h))
    if not default_st.get("is_demo") and dprof.get("target_ipk") is not None:
        if tprof.get("target_ipk") in (None, 3.50):
            tprof["target_ipk"] = dprof["target_ipk"]

    # 4. Matkul lokal & bobot custom (non-demo)
    cur_courses = target_st.setdefault("courses", [])
    for c in default_st.get("courses") or []:
        if c.get("demo"):
            continue
        cid = str(c.get("spot_cid") or "").strip()
        nama_u = str(c.get("nama") or "").strip().upper()
        match = next(
            (
                tc for tc in cur_courses
                if (cid and str(tc.get("spot_cid") or "").strip() == cid)
                or (nama_u and str(tc.get("nama") or "").strip().upper() == nama_u)
            ),
            None,
        )
        if match is not None:
            bobot = _valid_bobot(c.get("bobot"))
            if bobot is not None:
                match["bobot"] = list(bobot)
        else:
            cur_courses.append(dict(c))


def _is_demo_item(item: dict) -> bool:
    return isinstance(item, dict) and (bool(item.get("demo")) or item.get("source") == "demo")


def _purge_demo_data(st: dict) -> bool:
    """Hapus seluruh data demo (demo=True / source=='demo' / is_demo) saat sync real berhasil."""
    changed = False
    for key in ("courses", "tugas", "materi", "schedule"):
        items = st.get(key)
        if isinstance(items, list):
            cleaned = [x for x in items if not _is_demo_item(x)]
            if len(cleaned) != len(items):
                st[key] = cleaned
                changed = True
    prof = st.get("profile")
    if isinstance(prof, dict):
        hist = prof.get("history")
        if isinstance(hist, list):
            cleaned_h = [h for h in hist if not _is_demo_item(h)]
            if len(cleaned_h) != len(hist):
                prof["history"] = cleaned_h
                changed = True
        if prof.get("nama") == "Mahasiswa Contoh":
            prof["nama"] = ""
            changed = True
    if "is_demo" in st:
        st.pop("is_demo", None)
        changed = True
    return changed


def _parse_topic_key(key) -> tuple:
    if isinstance(key, (tuple, list)) and len(key) >= 2:
        return str(key[0]).strip(), str(key[1]).strip()
    if isinstance(key, str) and "|" in key:
        cid, tid = key.split("|", 1)
        return cid.strip(), tid.strip()
    return "", ""


def _fetched_tugas_topics(pages: dict) -> set:
    """Kembalikan himpunan pasangan (cid, tid) yang HTML tugasnya non-kosong & valid halaman SPOT."""
    pairs = set()
    for key, tdata in (pages.get("topics") or {}).items():
        if not isinstance(tdata, dict):
            continue
        thtml = tdata.get("tugas") or ""
        if not spot_parse.is_valid_spot_tugas_html(thtml):
            continue
        cid, tid = _parse_topic_key(key)
        if cid and tid:
            pairs.add((cid, tid))
    return pairs


def _fetched_materi_pairs(pages: dict) -> set:
    """Kembalikan himpunan pasangan (cid, tid) yang halaman materinya sah SPOT (bukan error/maintenance/login)."""
    pairs = set()
    for key, tdata in (pages.get("topics") or {}).items():
        if not isinstance(tdata, dict):
            continue
        mhtml = tdata.get("materi") or ""
        if not spot_parse.is_valid_spot_materi_html(mhtml):
            continue
        cid, tid = _parse_topic_key(key)
        if cid and tid:
            pairs.add((cid, tid))
    return pairs


def _fully_fetched_materi_cids(pages: dict, fetched_pairs: set) -> set:
    """Course_id yang SELURUH topik pada halaman matkulnya berhasil menarik materi."""
    full_cids = set()
    for cid, cdata in (pages.get("courses") or {}).items():
        if not isinstance(cdata, dict):
            continue
        cid_s = str(cid).strip()
        tids = spot_parse.topic_ids(cdata.get("html") or "", cid_s)
        if tids and all((cid_s, str(t).strip()) in fetched_pairs for t in tids):
            full_cids.add(cid_s)
    return full_cids


def _cid_to_course_names(cids: set, st: dict, pages: dict) -> dict:
    mapping = {cid: set() for cid in cids}
    courses_pages = pages.get("courses") or {}
    for cid in cids:
        cdata = courses_pages.get(cid)
        if isinstance(cdata, dict) and cdata.get("name"):
            mapping[cid].add(str(cdata["name"]).strip().lower())
    for c in st.get("courses") or []:
        scid = str(c.get("spot_cid") or "").strip()
        cid_alt = str(c.get("id") or "").removeprefix("spot_")
        nm = str(c.get("nama") or "").strip().lower()
        if not nm:
            continue
        if scid in mapping:
            mapping[scid].add(nm)
        if cid_alt in mapping:
            mapping[cid_alt].add(nm)
    mhs_html = pages.get("mhs") or ""
    if mhs_html:
        for mc in spot_parse.parse_courses_mhs(mhs_html):
            mcid = str(mc.get("cid") or "").strip()
            if mcid in mapping and mc.get("nama"):
                mapping[mcid].add(str(mc["nama"]).strip().lower())
    return mapping


def _materi_belongs_to_fetched_topics(
    m: dict,
    fetched_pairs: set,
    fully_fetched_cids: set,
    cid_names: dict,
) -> bool:
    mcid = str(m.get("cid") or "").strip()
    mtid = str(m.get("tid") or "").strip()
    mcourse = str(m.get("course") or "").strip().lower()
    if mtid:
        if mcid:
            return (mcid, mtid) in fetched_pairs
        if mcourse:
            for fcid, ftid in fetched_pairs:
                if ftid == mtid and mcourse in cid_names.get(fcid, ()):
                    return True
        return False
    # Entri legacy tanpa tid: hanya hapus per-cid bila seluruh topik matkul tersebut berhasil di-fetch
    if mcid and mcid in fully_fetched_cids:
        return True
    if mcourse:
        for fcid in fully_fetched_cids:
            if mcourse in cid_names.get(fcid, ()):
                return True
    return False


def _tag_materi_cids(materi_list: list, courses: list, pages: dict) -> bool:
    """Pasang field cid pada item materi agar sinkron parsial berikutnya makin akurat."""
    name_to_cid = {}
    for cid, cdata in (pages.get("courses") or {}).items():
        if isinstance(cdata, dict) and cdata.get("name"):
            name_to_cid[str(cdata["name"]).strip().lower()] = str(cid).strip()
    for c in courses or []:
        scid = str(c.get("spot_cid") or "").strip()
        nm = str(c.get("nama") or "").strip().lower()
        if scid and nm:
            name_to_cid.setdefault(nm, scid)
    changed = False
    for m in materi_list or []:
        if not m.get("cid"):
            nm = str(m.get("course") or "").strip().lower()
            cid = name_to_cid.get(nm)
            if cid:
                m["cid"] = cid
                changed = True
    return changed


class SpotSyncSession:
    """State machine pengumpul HTML SPOT -> parse -> simpan store."""

    def __init__(self, user: str = "default"):
        self.user = user or "default"
        self.active = False
        self.session = None

    def begin(self, background: bool = False) -> dict:
        if self.active and self.session:
            age = time.time() - self.session.get("started", 0)
            if age > 600:
                self.active = False
        if self.active:
            return {"ok": False, "error": "Sinkronisasi SPOT sedang berjalan."}
        self.active = True
        self.session = {
            "initial_user": self.user or "default",
            "background": background,
            "pages": {"courses": {}, "topics": {}, "monitoring": {}},
            "skipped": [],
            "started": time.time(),
            "seq": 0,
        }
        return {"ok": True, "next": [{"kind": "mhs", "url": f"{_spot_origin()}/mhs"}]}

    def handle_mhs(self, html: str) -> dict:
        html = html or ""
        sess = self.session
        if not sess:
            return {"ok": False, "error": "no session"}
        sess["seq"] += 1
        _dump_html(f"{int(sess['started'])}-1-mhs.html", html)

        if "sso.upi.edu/cas/login" in html or "periksa.upi.edu" in html:
            self.session = None
            self.active = False
            return {
                "ok": False,
                "done": True,
                "error": "Belum login ke SPOT — buka tab SPOT lalu login terlebih dahulu.",
            }

        nim = spot_parse.extract_nim(html)
        if nim:
            self.user = nim
        sess["pages"]["mhs"] = html

        courses = []
        seen = set()
        if spot_parse.BeautifulSoup is not None:
            doc = spot_parse.BeautifulSoup(html, "html.parser")
            base = _spot_origin()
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
        sess["courses"] = courses
        next_jobs = [
            {"kind": "course", "cid": c["cid"], "name": c["name"], "url": c["url"]}
            for c in courses
        ]
        return {"ok": True, "next": next_jobs}

    def handle_course(self, cid: str, name: str, html: str) -> dict:
        sess = self.session
        if not sess:
            return {"ok": False, "error": "no session"}
        sess["seq"] += 1
        _dump_html(f"{int(sess['started'])}-2-course-{cid}.html", html)
        sess["pages"]["courses"][cid] = {"name": name, "html": html}

        tids = spot_parse.topic_ids(html, cid)
        st = store.load(self.user)
        background = sess.get("background")
        jobs = []
        for tid in tids:
            if background:
                topic_tasks = [t for t in st["tugas"] if t.get("cid") == cid and t.get("tid") == tid]
                if topic_tasks and all(t.get("done") for t in topic_tasks):
                    sess["skipped"].append([cid, tid])
                    continue
            jobs.append({
                "kind": "topic",
                "cid": cid,
                "tid": tid,
                "name": name,
                "url": f"{_spot_origin()}/mhs/tugas/{cid}/{tid}",
            })
        if tids:
            jobs.append({
                "kind": "monitoring",
                "cid": cid,
                "tid": tids[-1],
                "name": name,
                "url": f"{_spot_origin()}/mhs/monitoring/{cid}/{tids[-1]}",
            })
        return {"ok": True, "next": jobs}

    def handle_topic(self, cid: str, tid: str, tugas_html: str, materi_html: str = "") -> dict:
        sess = self.session
        if not sess:
            return {"ok": False, "error": "no session"}
        sess["seq"] += 1
        _dump_html(f"{int(sess['started'])}-3-tugas-{cid}-{tid}.html", tugas_html)
        if materi_html:
            _dump_html(f"{int(sess['started'])}-4-materi-{cid}-{tid}.html", materi_html)
        sess["pages"]["topics"][f"{cid}|{tid}"] = {"tugas": tugas_html, "materi": materi_html}
        return {"ok": True, "next": []}

    def handle_monitoring(self, cid: str, html: str) -> dict:
        sess = self.session
        if not sess:
            return {"ok": False, "error": "no session"}
        sess["seq"] += 1
        _dump_html(f"{int(sess['started'])}-5-monitoring-{cid}.html", html)
        sess["pages"].setdefault("monitoring", {})[cid] = html
        return {"ok": True, "next": []}

    def finish(self, store_data: dict = None) -> dict:
        sess = self.session
        if not sess:
            self.active = False
            return {"ok": False, "error": "no session"}
        pages = sess["pages"]
        pages["skipped_topics"] = {tuple(x) for x in sess.get("skipped", [])}
        pages["fetched_tugas_topics"] = _fetched_tugas_topics(pages)

        prev_user = sess.get("initial_user") or "default"
        mhs_html = pages.get("mhs") or ""
        detected_nim = spot_parse.extract_nim(mhs_html) if mhs_html else None
        target_user = detected_nim or self.user or "default"
        self.user = target_user

        if store_data is not None:
            st = store_data
            target_is_new_or_empty = _is_empty_state(st)
        else:
            target_path = store.store_path(target_user)
            file_exists = os.path.exists(target_path)
            st = store.load(target_user)
            target_is_new_or_empty = (not file_exists) or _is_empty_state(st)

        st["user"] = target_user

        # Migrasi data lokal dari 'default' -> '<NIM>' saat login pertama kali
        if (
            prev_user == "default"
            and target_user != "default"
            and target_is_new_or_empty
            and os.path.exists(store.store_path("default"))
        ):
            default_st = store.load("default")
            _migrate_default_into(st, default_st)

        # Bersihkan seluruh data demo bila sync SPOT real berhasil menarik /mhs & matkul
        demo_purged = False
        if bool(pages.get("mhs")) and bool(pages.get("courses")):
            demo_purged = _purge_demo_data(st)

        # Pertahankan tugas manual non-demo & bobot custom selama apply_scrape
        manual_tasks = [
            dict(t) for t in (st.get("tugas") or [])
            if t.get("source") == "manual" and not t.get("demo")
        ]
        if manual_tasks:
            st["tugas"] = [
                t for t in (st.get("tugas") or [])
                if not (t.get("source") == "manual" and not t.get("demo"))
            ]
        saved_bobot = _collect_course_bobot(st.get("courses") or [])

        # Sinkron parsial materi aman per (cid, tid): hanya hapus materi lama untuk
        # topik (cid, tid) yang benar-benar berhasil diambil (atau legacy tanpa tid
        # jika seluruh topik matkul tersebut berhasil ditarik).
        if not sess.get("background"):
            fetched_pairs = _fetched_materi_pairs(pages)
            if fetched_pairs:
                fetched_cids = {cid for cid, _ in fetched_pairs}
                fully_fetched_cids = _fully_fetched_materi_cids(pages, fetched_pairs)
                cid_names = _cid_to_course_names(fetched_cids, st, pages)
                st["materi"] = [
                    m for m in (st.get("materi") or [])
                    if not _materi_belongs_to_fetched_topics(
                        m, fetched_pairs, fully_fetched_cids, cid_names
                    )
                ]

        warn = None
        if not pages.get("mhs"):
            warn = "Halaman /mhs tidak terambil. Pastikan sudah login di tab SPOT."
        elif not pages.get("courses"):
            warn = (
                "SPOT terbuka tapi tidak ada matkul terbaca dari /mhs. "
                "Buka tab SPOT, pastikan dashboard matkul tampil, lalu Sync lagi."
            )

        result = scraper.apply_scrape(st, pages, sess.get("background"))
        self.user = result["user"]

        need_resave = demo_purged
        if manual_tasks:
            existing_ids = {t.get("id") for t in (st.get("tugas") or []) if t.get("id")}
            for mt in manual_tasks:
                mt_id = mt.get("id")
                if not mt_id or mt_id not in existing_ids:
                    st.setdefault("tugas", []).append(mt)
                    if mt_id:
                        existing_ids.add(mt_id)
            need_resave = True

        if saved_bobot and _restore_course_bobot(st.get("courses") or [], saved_bobot):
            need_resave = True

        if _tag_materi_cids(st.get("materi") or [], st.get("courses") or [], pages):
            need_resave = True

        if need_resave:
            st["user"] = self.user
            store.save(st)

        self.session = None
        self.active = False
        payload = scraper.dashboard_payload(
            store.load(result["user"]), error=warn, scraping=False
        )
        return {
            "ok": True,
            "done": True,
            "state": payload,
            "notifications": result["notifications"],
            "error": warn,
        }


def apply_siak_pages(
    store_data: dict,
    pages_html: list,
    url_siak: str = "",
    not_logged_in: bool = False,
) -> dict:
    """Parse HTML jadwal SIAK, timpa jadwal lama source=='siak', simpan ke store."""
    if url_siak == "__CANCELLED__":
        return {
            "ok": False,
            "cancelled": True,
            "count": 0,
            "msg": "Penarikan jadwal SIAK dibatalkan.",
            "url": "",
            "schedule": store_data.get("schedule") or [],
        }

    if pages_html:
        _dump_html("siak-latest", "\n<!-- PAGE BREAK -->\n".join(pages_html)[:250000])

    combined_sched = []
    seen_sig = set()
    prodi_found = ""
    for h in pages_html or []:
        parsed_siak = siak_parse.parse_siak_schedule(h)
        if not prodi_found and parsed_siak["profile"].get("prodi"):
            prodi_found = parsed_siak["profile"]["prodi"]
        for item in parsed_siak["schedule"]:
            sig = (item["day"], item["start"], item["end"], item["course"].upper())
            if sig not in seen_sig:
                seen_sig.add(sig)
                combined_sched.append(item)

    manual_only = [
        x for x in (store_data.get("schedule") or [])
        if x.get("source") not in ("siak", "demo") and not x.get("demo")
    ]
    if combined_sched:
        store_data["schedule"] = manual_only + combined_sched
    prof = store_data.setdefault("profile", {})
    if prodi_found:
        prof["prodi"] = prodi_found
    store.save(store_data)

    cnt = len(combined_sched)
    joined_html = "\n".join(pages_html or [])
    url_low = (url_siak or "").lower()
    is_sso = bool(
        not_logged_in
        or (
            cnt == 0
            and (
                "sso.upi.edu/cas/login" in joined_html
                or "periksa.upi.edu" in joined_html
                or "keycloak" in joined_html.lower()
                or "sso.upi.edu" in url_low
                or "periksa.upi.edu" in url_low
            )
        )
    )
    if cnt > 0:
        msg = f"Berhasil menarik {cnt} jadwal kuliah dari SIAK."
    elif is_sso:
        msg = "Belum login ke SIAK — buka tab SIAK lalu login terlebih dahulu."
    else:
        msg = "Belum ditemukan tabel jadwal di halaman SIAK saat ini. Buka menu Jadwal Kuliah di tab SIAK lalu klik Tarik dari SIAK lagi."

    return {"ok": True, "count": cnt, "msg": msg, "url": url_siak, "schedule": store_data["schedule"]}
