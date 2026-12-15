"""Panel portal SIAK & SPOT berbasis QWebEngineView + sinkronisasi fetch terautentikasi."""
import base64
import json
import os

try:
    import shiboken6
except Exception:  # pragma: no cover
    shiboken6 = None

from PySide6.QtCore import QStandardPaths, QTimer, QUrl, Signal
from PySide6.QtWebEngineCore import QWebEngineDownloadRequest, QWebEnginePage, QWebEngineProfile
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

import config
import credentials

SSO_LOGIN_HOSTS = frozenset({"sso.upi.edu", "periksa.upi.edu"})


def _js_str(val: str) -> str:
    return json.dumps(val or "")


def is_sso_login_url(url: str) -> bool:
    """True hanya jika host URL persis berada di whitelist SSO resmi UPI."""
    if not url:
        return False
    qurl = QUrl(str(url))
    if qurl.scheme().lower() not in ("http", "https"):
        return False
    return qurl.host().lower() in SSO_LOGIN_HOSTS


def friendly_fetch_error(raw_error: str, url: str = "") -> str:
    """Ubah error teknis fetch/CORS/SSO menjadi pesan bahasa Indonesia yang ramah."""
    low = (raw_error or "").lower()
    ulow = (url or "").lower()
    is_siak = ("student.upi.edu" in ulow) or ("siak" in ulow)
    portal = "SIAK" if is_siak else "SPOT"
    if (
        "failed to fetch" in low
        or "networkerror" in low
        or "cors" in low
        or "sso.upi.edu" in low
        or "periksa.upi.edu" in low
        or "belum login" in low
    ):
        return f"Belum login ke {portal} — buka tab {portal} lalu login terlebih dahulu."
    if "timeout" in low:
        return f"Waktu tunggu habis saat mengambil data {portal}. Periksa koneksi lalu coba lagi."
    return f"Gagal mengambil halaman {portal}. Buka tab {portal} lalu coba lagi."


def _delete_qobject(obj) -> None:
    if obj is None:
        return
    if shiboken6 is not None:
        try:
            if shiboken6.isValid(obj):
                shiboken6.delete(obj)
            return
        except Exception:
            pass
    try:
        obj.deleteLater()
    except Exception:
        pass


class _SameTabPage(QWebEnginePage):
    def createWindow(self, win_type):  # noqa: N802
        return self


class PortalPanel(QWidget):
    downloadFinished = Signal(str)
    downloadFailed = Signal(str)

    SSO_LOGIN_HOSTS = SSO_LOGIN_HOSTS
    is_sso_login_url = staticmethod(is_sso_login_url)

    _shared_profile = None

    @classmethod
    def get_profile(cls) -> QWebEngineProfile:
        if cls._shared_profile is None:
            prof_dir = os.path.join(config.DATA_DIR, "qtweb-profile")
            os.makedirs(prof_dir, exist_ok=True)
            prof = QWebEngineProfile("upihub", None)
            prof.setPersistentStoragePath(prof_dir)
            prof.setCachePath(os.path.join(prof_dir, "cache"))
            prof.setPersistentCookiesPolicy(QWebEngineProfile.ForcePersistentCookies)
            cls._shared_profile = prof
        return cls._shared_profile

    @classmethod
    def clear_session_cookies(cls) -> None:
        """Hapus semua cookie sesi login dan HTTP cache WebEngine."""
        prof = cls._shared_profile
        if prof is None:
            prof_dir = os.path.join(config.DATA_DIR, "qtweb-profile")
            if not os.path.isdir(prof_dir):
                return
            prof = cls.get_profile()
        try:
            cs = prof.cookieStore()
            if cs is not None:
                cs.deleteAllCookies()
        except Exception:
            pass
        try:
            prof.clearHttpCache()
        except Exception:
            pass

    def __init__(self, initial_url: str, parent=None):
        super().__init__(parent)
        self.initial_url = initial_url
        self._active_timers: list[QTimer] = []
        self._closing = False
        self._login_tries = 0
        self._sync_gen = 0
        self._active_sync = None
        self._last_fetch_error = ""

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)

        profile = self.get_profile()
        profile.downloadRequested.connect(self._on_download_requested)

        self.view = QWebEngineView(self)
        self.page_obj = _SameTabPage(profile, None)
        self.view.setPage(self.page_obj)
        self.view.loadFinished.connect(self._on_load_finished)
        self.view.load(QUrl(initial_url))
        lay.addWidget(self.view)

    def _create_timer(self, interval_ms: int) -> QTimer:
        timer = QTimer(self)
        timer.setInterval(interval_ms)
        self._active_timers.append(timer)
        return timer

    def _release_timer(self, timer: QTimer) -> None:
        if timer is None:
            return
        try:
            timer.stop()
        except RuntimeError:
            pass
        if timer in self._active_timers:
            self._active_timers.remove(timer)
        try:
            timer.deleteLater()
        except RuntimeError:
            pass

    @classmethod
    def shutdown_profile(cls) -> None:
        prof = cls._shared_profile
        cls._shared_profile = None
        if prof is not None:
            app = QApplication.instance()
            if app is not None:
                app.processEvents()
            _delete_qobject(prof)
            if app is not None:
                app.processEvents()

    def cancel_sync(self) -> bool:
        """Batalkan sync SPOT atau SIAK yang sedang berjalan secara bersih."""
        active = self._active_sync
        had_timers = bool(self._active_timers)
        if active is None and not had_timers:
            return False
        self._sync_gen += 1
        self._active_sync = None
        for timer in list(self._active_timers):
            self._release_timer(timer)
        self._active_timers.clear()

        if active is not None:
            kind = active.get("kind")
            if kind == "spot":
                sess = active.get("session")
                if sess is not None:
                    sess.session = None
                    sess.active = False
                cb = active.get("on_finished")
                if callable(cb):
                    cb({"ok": False, "cancelled": True, "error": "Sinkronisasi SPOT dibatalkan."})
            elif kind == "siak":
                cb = active.get("on_finished")
                if callable(cb):
                    cb([], "__CANCELLED__", False)
        return True

    def shutdown(self) -> None:
        self._closing = True
        self._sync_gen += 1
        active = self._active_sync
        self._active_sync = None
        if active is not None and active.get("kind") == "spot":
            sess = active.get("session")
            if sess is not None:
                sess.session = None
                sess.active = False
        for timer in list(self._active_timers):
            self._release_timer(timer)
        self._active_timers.clear()
        try:
            if self._shared_profile is not None:
                self._shared_profile.downloadRequested.disconnect(self._on_download_requested)
        except Exception:
            pass
        view = getattr(self, "view", None)
        page = getattr(self, "page_obj", None)
        self.view = None
        self.page_obj = None
        if view is not None:
            try:
                view.loadFinished.disconnect(self._on_load_finished)
            except Exception:
                pass
            try:
                view.stop()
                view.setPage(None)
            except Exception:
                pass
        if page is not None:
            _delete_qobject(page)
        if view is not None:
            try:
                view.setParent(None)
            except Exception:
                pass
            _delete_qobject(view)
        app = QApplication.instance()
        if app is not None:
            app.processEvents()

    def navigate(self, url: str) -> None:
        if self._closing or self.view is None:
            return
        self.view.load(QUrl(url))

    def go_back(self) -> None:
        if self._closing or self.view is None:
            return
        if self.view.history().canGoBack():
            self.view.back()

    def reset_login_attempts(self) -> None:
        self._login_tries = 0

    def _on_download_requested(self, req: QWebEngineDownloadRequest) -> None:
        if self._closing or self.page_obj is None or req.page() is not self.page_obj:
            return
        dl_dir = QStandardPaths.writableLocation(QStandardPaths.DownloadLocation) or os.path.expanduser("~")
        os.makedirs(dl_dir, exist_ok=True)
        fname = req.downloadFileName() or "download"
        dest = os.path.join(dl_dir, fname)
        if os.path.exists(dest):
            stem, ext = os.path.splitext(fname)
            i = 1
            while os.path.exists(dest):
                dest = os.path.join(dl_dir, f"{stem} ({i}){ext}")
                i += 1
        req.setDownloadDirectory(os.path.dirname(dest))
        req.setDownloadFileName(os.path.basename(dest))
        final_name = os.path.basename(dest)

        def _state_changed(state):
            if self._closing:
                return
            if state == QWebEngineDownloadRequest.DownloadCompleted:
                self.downloadFinished.emit(final_name)
            elif state == QWebEngineDownloadRequest.DownloadInterrupted:
                self.downloadFailed.emit(final_name)

        req.stateChanged.connect(_state_changed)
        req.accept()

    def _on_load_finished(self, ok: bool) -> None:
        if self._closing or not ok or self.view is None or self.page_obj is None:
            return
        url = self.view.url().toString()
        if not is_sso_login_url(url):
            self._login_tries = 0
            return
        if self._login_tries >= 3:
            return
        creds = credentials.load_credentials()
        if not creds or not creds.get("nim") or not creds.get("password"):
            return
        self._login_tries += 1
        user_js = _js_str(creds["nim"])
        pass_js = _js_str(creds["password"])
        js = f"""
        (function(){{
          if (window.__upihubLoginInjected) return;
          window.__upihubLoginInjected = true;
          function hasLoginError(){{
            var sels = ['.alert-danger', '.kc-feedback-text', '#input-error', '.alert-error', '.feedback-error'];
            for (var i = 0; i < sels.length; i++){{
              var el = document.querySelector(sels[i]);
              if (el && (el.innerText || el.textContent || '').trim().length > 0) return true;
            }}
            var bodyTxt = ((document.body && (document.body.innerText || document.body.textContent)) || '').toLowerCase();
            if (/invalid username|invalid password|username atau password salah|kata sandi salah|login gagal|gagal login|incorrect username|incorrect password|too many failed/.test(bodyTxt)) {{
              return true;
            }}
            return false;
          }}
          if (hasLoginError()) return;
          var USER = {user_js}, PASS = {pass_js};
          function setv(el, v){{
            var proto = Object.getPrototypeOf(el);
            var desc = Object.getOwnPropertyDescriptor(proto, 'value');
            if (desc && desc.set) desc.set.call(el, v); else el.value = v;
            el.dispatchEvent(new Event('input', {{bubbles: true}}));
            el.dispatchEvent(new Event('change', {{bubbles: true}}));
          }}
          var tries = 0;
          var t = setInterval(function(){{
            if (hasLoginError()) {{ clearInterval(t); return; }}
            if (++tries > 30) {{ clearInterval(t); return; }}
            var u = document.querySelector('#username, input[name="username"], input[name="nim"], input[name="email"]');
            var p = document.querySelector('#password, input[name="password"]');
            if (!u || !p) return;
            clearInterval(t);
            setv(u, USER); setv(p, PASS);
            setTimeout(function(){{
              if (hasLoginError()) return;
              var b = document.querySelector('#kc-login, input[name="submit"], form button[type="submit"], form input[type="submit"]');
              if (b && !b.disabled) b.click();
            }}, 1200);
          }}, 300);
        }})();
        """
        self.page_obj.runJavaScript(js)

    def fetch_url_in_session(self, url: str, callback, timeout_ms: int = 25000) -> None:
        """Ambil HTML URL di dalam sesi login WebEngine (lolos Cloudflare/SSO)."""
        self._last_fetch_error = ""
        if self._closing or self.page_obj is None:
            self._last_fetch_error = "Panel portal sedang ditutup."
            callback("")
            return
        fetch_gen = self._sync_gen
        url_js = _js_str(url)
        kick = f"""
        (function(){{
          window.__upihubFetchRes = '__PENDING__';
          function b64(s){{
            var e = new TextEncoder().encode(s);
            var r = '';
            for (var i = 0; i < e.length; i++) r += String.fromCharCode(e[i]);
            return btoa(r);
          }}
          fetch({url_js}, {{credentials: 'include'}})
            .then(function(r){{
              var rhost = '';
              try {{ if (r && r.url) rhost = (new URL(r.url)).hostname.toLowerCase(); }} catch(e) {{}}
              if (rhost === 'sso.upi.edu' || rhost === 'periksa.upi.edu') {{
                window.__upihubFetchRes = 'SSO|' + (r.url || '');
                return;
              }}
              return r.text().then(function(txt){{
                var tag = r.ok ? 'OK' : 'HTTP';
                window.__upihubFetchRes = tag + '|' + r.status + '|' + b64(txt || '');
              }});
            }})
            .catch(function(e){{ window.__upihubFetchRes = 'ERR|' + String(e); }});
          return 'ok';
        }})();
        """
        self.page_obj.runJavaScript(kick)

        elapsed = {"ms": 0}
        timer = self._create_timer(40)

        def _poll():
            if self._closing or self.page_obj is None or self._sync_gen != fetch_gen or timer not in self._active_timers:
                self._release_timer(timer)
                return
            elapsed["ms"] += 40
            if elapsed["ms"] > timeout_ms:
                self._release_timer(timer)
                self._last_fetch_error = friendly_fetch_error("timeout", url)
                callback("")
                return

            def _got(val):
                if self._closing or self.page_obj is None or self._sync_gen != fetch_gen or timer not in self._active_timers:
                    self._release_timer(timer)
                    return
                if not isinstance(val, str) or not val.startswith(("OK|", "HTTP|", "ERR|", "SSO|")):
                    return
                if not timer.isActive():
                    return
                self._release_timer(timer)
                if val.startswith("SSO|"):
                    self._last_fetch_error = friendly_fetch_error(val[4:] or "sso.upi.edu", url)
                    callback("")
                    return
                if val.startswith("ERR|"):
                    self._last_fetch_error = friendly_fetch_error(val[4:200], url)
                    callback("")
                    return
                parts = val.split("|", 2)
                if len(parts) < 3:
                    self._last_fetch_error = "Format respons fetch tidak valid."
                    callback("")
                    return
                tag, status_s, b64_txt = parts
                try:
                    html = base64.b64decode(b64_txt).decode("utf-8", errors="replace") if b64_txt else ""
                except Exception:
                    html = ""
                if tag == "HTTP":
                    if status_s in ("401", "302"):
                        self._last_fetch_error = friendly_fetch_error("belum login", url)
                    elif status_s == "403" and ("Just a moment" in html or "cloudflare" in html.lower()):
                        self._last_fetch_error = (
                            "SPOT masih menampilkan verifikasi Cloudflare (HTTP 403). "
                            "Buka tab SPOT dan tunggu dashboard tampil penuh, lalu Sync lagi."
                        )
                    else:
                        self._last_fetch_error = f"Portal mengembalikan HTTP {status_s}."
                    callback("")
                    return
                callback(html)

            self.page_obj.runJavaScript("window.__upihubFetchRes", _got)

        timer.timeout.connect(_poll)
        timer.start()

    def start_spot_sync(self, session, on_progress, on_finished, background: bool = False) -> None:
        """Jalankan antrean fetch SPOT (mhs -> courses -> topics + monitoring -> finish)."""
        if self._closing or self.view is None or self.page_obj is None:
            on_finished({"ok": False, "error": "Panel portal sedang ditutup."})
            return
        cur_qurl = self.view.url()
        cur_host = cur_qurl.host().lower()
        cur_path = cur_qurl.path().lower()
        if (
            cur_host != "spot.upi.edu"
            or is_sso_login_url(cur_qurl.toString())
            or not cur_path.startswith("/mhs")
        ):
            on_finished({
                "ok": False,
                "error": "Belum login ke SPOT — buka tab SPOT lalu login terlebih dahulu.",
            })
            return

        begin = session.begin(background=background)
        if not begin.get("ok"):
            on_finished(begin)
            return

        self._sync_gen += 1
        my_gen = self._sync_gen
        self._active_sync = {
            "kind": "spot",
            "session": session,
            "on_finished": on_finished,
            "gen": my_gen,
        }
        queue = list(begin.get("next") or [])

        def _clear_active() -> None:
            if self._active_sync is not None and self._active_sync.get("gen") == my_gen:
                self._active_sync = None

        def _abort_if_inactive() -> bool:
            if self._closing or self.page_obj is None or self._sync_gen != my_gen:
                if self._closing or self.page_obj is None:
                    session.session = None
                    session.active = False
                    _clear_active()
                return True
            return False

        def _pump():
            if _abort_if_inactive():
                return
            if not queue:
                on_progress("Menyimpan & memproses data SPOT...")
                res = session.finish()
                _clear_active()
                on_finished(res)
                return

            job = queue.pop(0)
            kind = job.get("kind")
            url = job.get("url")
            cid = job.get("cid", "")
            tid = job.get("tid", "")
            name = job.get("name", "")

            if kind == "mhs":
                on_progress("Mengambil daftar mata kuliah SPOT...")
                self.fetch_url_in_session(url, lambda html: _after_mhs(html))
            elif kind == "course":
                on_progress(f"Membaca topik: {name}...")
                self.fetch_url_in_session(url, lambda html: _after_course(cid, name, html))
            elif kind == "topic":
                on_progress(f"Mengambil tugas & materi: {name}...")
                self.fetch_url_in_session(url, lambda thtml: _after_tugas(cid, tid, url, thtml))
            elif kind == "monitoring":
                on_progress(f"Mengambil absensi: {name}...")
                self.fetch_url_in_session(url, lambda html: _after_monitoring(cid, html))
            else:
                _pump()

        def _after_mhs(html: str):
            if _abort_if_inactive():
                return
            if not html:
                session.session = None
                session.active = False
                _clear_active()
                detail = getattr(self, "_last_fetch_error", "") or ""
                msg = detail if detail else "Belum login ke SPOT — buka tab SPOT lalu login terlebih dahulu."
                on_finished({"ok": False, "error": msg})
                return
            r = session.handle_mhs(html)
            if not r.get("ok"):
                _clear_active()
                on_finished(r)
                return
            queue.extend(r.get("next") or [])
            _pump()

        def _after_course(cid: str, name: str, html: str):
            if _abort_if_inactive():
                return
            if html:
                r = session.handle_course(cid, name, html)
                if r.get("ok"):
                    queue.extend(r.get("next") or [])
            _pump()

        def _after_tugas(cid: str, tid: str, tugas_url: str, thtml: str):
            if _abort_if_inactive():
                return
            if not thtml:
                _pump()
                return
            if background:
                session.handle_topic(cid, tid, thtml, "")
                _pump()
                return
            murl = tugas_url.replace("/mhs/tugas/", "/mhs/materi/")
            self.fetch_url_in_session(murl, lambda mhtml: _after_materi(cid, tid, thtml, mhtml))

        def _after_materi(cid: str, tid: str, thtml: str, mhtml: str):
            if _abort_if_inactive():
                return
            session.handle_topic(cid, tid, thtml, mhtml)
            _pump()

        def _after_monitoring(cid: str, html: str):
            if _abort_if_inactive():
                return
            if html:
                session.handle_monitoring(cid, html)
            _pump()

        _pump()

    def fetch_siak_jadwal(self, callback, timeout_ms: int = 15000) -> None:
        """Ambil HTML HANYA dari halaman Jadwal Kuliah SIAK (/perkuliahan/jadwal_kuliah)."""
        if self._closing or self.page_obj is None:
            callback([], "", False)
            return
        if self.view is not None:
            cur_qurl = self.view.url()
            cur_url = cur_qurl.toString()
            cur_host = cur_qurl.host().lower()
            if (
                is_sso_login_url(cur_url)
                or not cur_host
                or cur_host not in ("student.upi.edu", "siak.upi.edu")
            ):
                callback([], cur_url, True)
                return

        self._sync_gen += 1
        my_gen = self._sync_gen
        self._active_sync = {
            "kind": "siak",
            "on_finished": callback,
            "gen": my_gen,
        }

        def _clear_active() -> None:
            if self._active_sync is not None and self._active_sync.get("gen") == my_gen:
                self._active_sync = None

        js = """
        (function(){
          window.__upihubSiakRes = '__PENDING__';
          function b64(s){
            var e = new TextEncoder().encode(s);
            var r = '';
            for (var i = 0; i < e.length; i++) r += String.fromCharCode(e[i]);
            return btoa(r);
          }
          var href = location.href || '';
          var host = '';
          try { host = (new URL(href)).hostname.toLowerCase(); } catch(e) { host = (location.hostname || '').toLowerCase(); }
          if (host === 'sso.upi.edu' || host === 'periksa.upi.edu' || (host !== 'student.upi.edu' && host !== 'siak.upi.edu')) {
            window.__upihubSiakRes = 'OK|' + JSON.stringify({url: href, pages_b64: [], not_logged_in: true});
            return 'ok';
          }
          var pages = [];
          if (/jadwal_kuliah/i.test(href)) {
            try { pages.push(b64(document.documentElement.outerHTML)); } catch(e) {}
            try {
              var ifs = document.querySelectorAll('iframe');
              for (var i = 0; i < ifs.length; i++) {
                try {
                  if (ifs[i].contentDocument && ifs[i].contentDocument.documentElement) {
                    pages.push(b64(ifs[i].contentDocument.documentElement.outerHTML));
                  }
                } catch(e) {}
              }
            } catch(e) {}
            window.__upihubSiakRes = 'OK|' + JSON.stringify({url: href, pages_b64: pages});
            return 'ok';
          }
          if (document.querySelector('input[type="password"]')) {
            window.__upihubSiakRes = 'OK|' + JSON.stringify({url: href, pages_b64: [], not_logged_in: true});
            return 'ok';
          }
          var targetUrl = '';
          try {
            var as = document.querySelectorAll('a[href]');
            for (var i = 0; i < as.length; i++) {
              var h = as[i].href || '';
              if (!h || h.indexOf(location.origin) !== 0) continue;
              if (/jadwal_kuliah/i.test(h) && !/sidang|irs|krs/i.test(h)) {
                targetUrl = h;
                break;
              }
            }
          } catch(e) {}
          if (!targetUrl) targetUrl = location.origin + '/perkuliahan/jadwal_kuliah';
          fetch(targetUrl, {credentials: 'include'})
            .then(function(r){
              var rhost = '';
              try { if (r && r.url) rhost = (new URL(r.url)).hostname.toLowerCase(); } catch(e) {}
              if (rhost === 'sso.upi.edu' || rhost === 'periksa.upi.edu' || r.status === 401) {
                window.__upihubSiakRes = 'OK|' + JSON.stringify({url: (r && r.url) || targetUrl, pages_b64: [], not_logged_in: true});
                return null;
              }
              return r.ok ? r.text() : '';
            })
            .then(function(html){
              if (html === null) return;
              if (html) pages.push(b64(html));
              window.__upihubSiakRes = 'OK|' + JSON.stringify({url: targetUrl, pages_b64: pages});
            })
            .catch(function(err){
              var msg = String(err || '').toLowerCase();
              var likelyAuth = (msg.indexOf('failed to fetch') >= 0 || msg.indexOf('networkerror') >= 0 || msg.indexOf('cors') >= 0);
              window.__upihubSiakRes = 'OK|' + JSON.stringify({url: targetUrl, pages_b64: pages, not_logged_in: likelyAuth});
            });
          return 'ok';
        })();
        """
        self.page_obj.runJavaScript(js)

        elapsed = {"ms": 0}
        timer = self._create_timer(40)

        def _poll():
            if self._closing or self.page_obj is None or self._sync_gen != my_gen or timer not in self._active_timers:
                self._release_timer(timer)
                return
            elapsed["ms"] += 40
            if elapsed["ms"] > timeout_ms:
                self._release_timer(timer)
                _clear_active()
                callback([], "", False)
                return

            def _got(val):
                if self._closing or self.page_obj is None or self._sync_gen != my_gen or timer not in self._active_timers:
                    self._release_timer(timer)
                    return
                if not isinstance(val, str) or not val.startswith("OK|") or not timer.isActive():
                    return
                self._release_timer(timer)
                _clear_active()
                try:
                    data = json.loads(val[3:])
                except Exception:
                    callback([], "", False)
                    return
                pages = []
                for b64_item in data.get("pages_b64") or []:
                    try:
                        pages.append(base64.b64decode(b64_item).decode("utf-8", errors="replace"))
                    except Exception:
                        pass
                callback(pages, data.get("url", ""), bool(data.get("not_logged_in")))

            self.page_obj.runJavaScript("window.__upihubSiakRes", _got)

        timer.timeout.connect(_poll)
        timer.start()
