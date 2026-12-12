"""Panel portal SIAK & SPOT berbasis QWebEngineView + sinkronisasi fetch terautentikasi."""
import base64
import json
import os

from PySide6.QtCore import QStandardPaths, QTimer, QUrl, Signal
from PySide6.QtWebEngineCore import QWebEngineDownloadRequest, QWebEnginePage, QWebEngineProfile
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QVBoxLayout, QWidget

import config
import credentials


def _js_str(val: str) -> str:
    return json.dumps(val or "")


class _SameTabPage(QWebEnginePage):
    def createWindow(self, win_type):  # noqa: N802
        return self


class PortalPanel(QWidget):
    downloadFinished = Signal(str)
    downloadFailed = Signal(str)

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

    def __init__(self, initial_url: str, parent=None):
        super().__init__(parent)
        self.initial_url = initial_url
        self._fetch_timer = None
        self._poll_timer = None
        self._login_tries = 0

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)

        profile = self.get_profile()
        profile.downloadRequested.connect(self._on_download_requested)

        self.view = QWebEngineView(self)
        self.page_obj = _SameTabPage(profile, self.view)
        self.view.setPage(self.page_obj)
        self.view.loadFinished.connect(self._on_load_finished)
        self.view.load(QUrl(initial_url))
        lay.addWidget(self.view)

    @classmethod
    def shutdown_profile(cls) -> None:
        if cls._shared_profile is not None:
            cls._shared_profile.deleteLater()
            cls._shared_profile = None

    def shutdown(self) -> None:
        try:
            if self._shared_profile is not None:
                self._shared_profile.downloadRequested.disconnect(self._on_download_requested)
        except Exception:
            pass
        if getattr(self, "view", None) is not None:
            self.view.stop()
            self.view.setParent(None)
            self.view.deleteLater()
            self.view = None
        if getattr(self, "page_obj", None) is not None:
            self.page_obj.deleteLater()
            self.page_obj = None

    def navigate(self, url: str) -> None:
        self.view.load(QUrl(url))

    def go_back(self) -> None:
        if self.view.history().canGoBack():
            self.view.back()

    def reset_login_attempts(self) -> None:
        self._login_tries = 0

    def _on_download_requested(self, req: QWebEngineDownloadRequest) -> None:
        if req.page() is not self.page_obj:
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
            if state == QWebEngineDownloadRequest.DownloadCompleted:
                self.downloadFinished.emit(final_name)
            elif state == QWebEngineDownloadRequest.DownloadInterrupted:
                self.downloadFailed.emit(final_name)

        req.stateChanged.connect(_state_changed)
        req.accept()

    def _on_load_finished(self, ok: bool) -> None:
        if not ok:
            return
        url = self.view.url().toString().lower()
        if not any(k in url for k in ("sso.upi.edu", "periksa.upi.edu", "keycloak", "/realms/", "/cas/login")):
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
            if (++tries > 30) {{ clearInterval(t); return; }}
            var u = document.querySelector('#username, input[name="username"], input[name="nim"], input[name="email"]');
            var p = document.querySelector('#password, input[name="password"]');
            if (!u || !p) return;
            clearInterval(t);
            setv(u, USER); setv(p, PASS);
            setTimeout(function(){{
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
        timer = QTimer(self)
        timer.setInterval(40)

        def _poll():
            elapsed["ms"] += 40
            if elapsed["ms"] > timeout_ms:
                timer.stop()
                timer.deleteLater()
                self._last_fetch_error = "Timeout mengambil halaman portal."
                callback("")
                return

            def _got(val):
                if not isinstance(val, str) or not val.startswith(("OK|", "HTTP|", "ERR|")):
                    return
                if not timer.isActive():
                    return
                timer.stop()
                timer.deleteLater()
                if val.startswith("ERR|"):
                    self._last_fetch_error = f"Kesalahan jaringan/JS: {val[4:120]}"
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
                    if status_s == "403" and ("Just a moment" in html or "cloudflare" in html.lower()):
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
        cur = self.view.url().toString().lower()
        if "spot.upi.edu" not in cur or any(k in cur for k in ("sso.upi.edu", "periksa.upi.edu", "keycloak", "/realms/")):
            on_finished({"ok": False, "error": "Belum login ke SPOT. Buka tab SPOT dulu, lalu Sync lagi."})
            return

        begin = session.begin(background=background)
        if not begin.get("ok"):
            on_finished(begin)
            return

        queue = list(begin.get("next") or [])

        def _pump():
            if not queue:
                on_progress("Menyimpan & memproses data SPOT...")
                res = session.finish()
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
            if not html:
                session.session = None
                session.active = False
                detail = getattr(self, "_last_fetch_error", "") or ""
                msg = detail if detail else "Gagal mengambil dashboard SPOT. Pastikan sudah login di tab SPOT."
                on_finished({"ok": False, "error": msg})
                return
            r = session.handle_mhs(html)
            if not r.get("ok"):
                on_finished(r)
                return
            queue.extend(r.get("next") or [])
            _pump()

        def _after_course(cid: str, name: str, html: str):
            if html:
                r = session.handle_course(cid, name, html)
                if r.get("ok"):
                    queue.extend(r.get("next") or [])
            _pump()

        def _after_tugas(cid: str, tid: str, tugas_url: str, thtml: str):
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
            session.handle_topic(cid, tid, thtml, mhtml)
            _pump()

        def _after_monitoring(cid: str, html: str):
            if html:
                session.handle_monitoring(cid, html)
            _pump()

        _pump()

    def fetch_siak_jadwal(self, callback, timeout_ms: int = 15000) -> None:
        """Ambil HTML HANYA dari halaman Jadwal Kuliah SIAK (/perkuliahan/jadwal_kuliah)."""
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
          if (/sso\\.upi\\.edu|periksa\\.upi\\.edu|keycloak|\\/cas\\/login/i.test(href)) {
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
            .then(function(r){ return r.ok ? r.text() : ''; })
            .then(function(html){
              if (html) pages.push(b64(html));
              window.__upihubSiakRes = 'OK|' + JSON.stringify({url: targetUrl, pages_b64: pages});
            })
            .catch(function(){
              window.__upihubSiakRes = 'OK|' + JSON.stringify({url: targetUrl, pages_b64: pages});
            });
          return 'ok';
        })();
        """
        self.page_obj.runJavaScript(js)

        elapsed = {"ms": 0}
        timer = QTimer(self)
        timer.setInterval(40)

        def _poll():
            elapsed["ms"] += 40
            if elapsed["ms"] > timeout_ms:
                timer.stop()
                timer.deleteLater()
                callback([], "", False)
                return

            def _got(val):
                if not isinstance(val, str) or not val.startswith("OK|") or not timer.isActive():
                    return
                timer.stop()
                timer.deleteLater()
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
