"""Orkestrasi sinkronisasi SPOT & SIAK tanpa server HTTP lokal."""
import os
import time

import config
import scraper
import siak_parse
import spot_parse
import store

DUMP_DIR = os.path.join(os.path.dirname(config.TOKEN_FILE), "dump")
MAX_DUMP_FILES = 30


def _dump_html(name: str, html: str) -> None:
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
            "background": background,
            "pages": {"courses": {}, "topics": {}, "monitoring": {}},
            "skipped": [],
            "started": time.time(),
            "seq": 0,
        }
        return {"ok": True, "next": [{"kind": "mhs", "url": config.SPOT_URL.rstrip("/") + "/mhs"}]}

    def handle_mhs(self, html: str) -> dict:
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
                "error": "Sesi SPOT habis. Login ulang di tab SPOT lalu coba lagi.",
            }

        nim = spot_parse.extract_nim(html)
        if nim:
            self.user = nim
        sess["pages"]["mhs"] = html

        courses = []
        seen = set()
        if spot_parse.BeautifulSoup is not None:
            doc = spot_parse.BeautifulSoup(html, "html.parser")
            base = config.SPOT_URL.rstrip("/")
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
                "url": f"{config.SPOT_URL.rstrip('/')}/mhs/tugas/{cid}/{tid}",
            })
        if tids:
            jobs.append({
                "kind": "monitoring",
                "cid": cid,
                "tid": tids[-1],
                "name": name,
                "url": f"{config.SPOT_URL.rstrip('/')}/mhs/monitoring/{cid}/{tids[-1]}",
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

        st = store_data if store_data is not None else store.load(self.user)
        st["user"] = self.user
        if not sess.get("background") and bool(pages.get("topics")):
            st["materi"] = []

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

    manual_only = [x for x in (store_data.get("schedule") or []) if x.get("source") != "siak"]
    if combined_sched:
        store_data["schedule"] = manual_only + combined_sched
    prof = store_data.setdefault("profile", {})
    if prodi_found:
        prof["prodi"] = prodi_found
    store.save(store_data)

    cnt = len(combined_sched)
    joined_html = "\n".join(pages_html or [])
    is_sso = bool(
        not_logged_in
        or (
            cnt == 0
            and (
                "sso.upi.edu/cas/login" in joined_html
                or "periksa.upi.edu" in joined_html
                or "keycloak" in joined_html.lower()
            )
        )
    )
    if cnt > 0:
        msg = f"Berhasil menarik {cnt} jadwal kuliah dari SIAK."
    elif is_sso:
        msg = "Belum login ke SIAK. Buka tab SIAK, login terlebih dahulu, lalu klik Tarik dari SIAK lagi."
    else:
        msg = "Belum ditemukan tabel jadwal di halaman SIAK saat ini. Buka menu Jadwal Kuliah di tab SIAK lalu klik Tarik dari SIAK lagi."

    return {"ok": True, "count": cnt, "msg": msg, "url": url_siak, "schedule": store_data["schedule"]}
