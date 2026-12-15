"""UPI-Hub Desktop (Python PySide6 + C++17 Core Engine — tanpa HTML/CSS/JS)."""
import ctypes
import os
import sys

if sys.platform == "win32":
    import ctypes.wintypes as _wt

# Wajib diimpor sebelum QApplication dibuat agar WebEngine share OpenGL context.
from PySide6 import QtWebEngineWidgets  # noqa: F401
from PySide6.QtCore import QObject, QThread, QTimer, Qt, Signal
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import academics  # noqa: E402
import config  # noqa: E402
import credentials  # noqa: E402
import engine_bridge  # noqa: E402
import portal_sync  # noqa: E402
import store  # noqa: E402
from ui_qt.portal_panel import PortalPanel  # noqa: E402
from ui_qt.sidebar import NavRail  # noqa: E402
from ui_qt.theme import DANGER, DANGER_BG, DANGER_BORDER, HERO_BLUE, MUTED, SUCCESS, WARNING, apply_app_theme  # noqa: E402
from ui_qt.views_analytics import ExplorerView, GraphView, OptimizerView, RadarView, WhatIfView  # noqa: E402
from ui_qt.views_main import AbsensiView, IpkView, MateriView, TugasView  # noqa: E402
from ui_qt.views_tools import PdfView, SettingsView  # noqa: E402
from ui_qt.widgets import CommandPaletteDialog, StatCard  # noqa: E402


APP_MUTEX_NAME = "UPIHubAppMutex"
_WM_QUERYENDSESSION = 0x0011
_WM_ENDSESSION = 0x0016


def acquire_app_mutex(name: str = APP_MUTEX_NAME):
    """Buat named Windows mutex agar Inno Setup (AppMutex) mendeteksi proses di tray saat upgrade."""
    if sys.platform != "win32":
        return None
    try:
        k32 = ctypes.windll.kernel32
        k32.CreateMutexW.argtypes = [ctypes.c_void_p, _wt.BOOL, _wt.LPCWSTR]
        k32.CreateMutexW.restype = _wt.HANDLE
        handle = k32.CreateMutexW(None, False, name)
        return handle or None
    except Exception:
        return None


def release_app_mutex(handle) -> None:
    if not handle or sys.platform != "win32":
        return
    try:
        k32 = ctypes.windll.kernel32
        k32.CloseHandle.argtypes = [_wt.HANDLE]
        k32.CloseHandle.restype = _wt.BOOL
        k32.CloseHandle(handle)
    except Exception:
        pass


class EngineWorker(QObject):
    finished = Signal(dict, str)

    def __init__(self, st: dict, query: str):
        super().__init__()
        self.st = st
        self.query = query

    def run(self) -> None:
        res = engine_bridge.run_engine(self.st, self.query)
        self.finished.emit(res, self.query)


class _HorizontalTabScroll(QScrollArea):
    """ScrollArea horizontal tipis untuk bar TabPill agar tidak mendorong minimumSizeHint."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setFixedHeight(46)
        self.setStyleSheet(
            "QScrollArea{background:transparent;border:none;}"
            "QScrollBar:horizontal{height:5px;background:transparent;margin:0px;}"
            "QScrollBar::handle:horizontal{background:#CBD5E1;border-radius:2px;min-width:28px;}"
            "QScrollBar::handle:horizontal:hover{background:#94A3B8;}"
            "QScrollBar::add-line:horizontal,QScrollBar::sub-line:horizontal{width:0px;height:0px;}"
        )

    def wheelEvent(self, event) -> None:
        bar = self.horizontalScrollBar()
        delta = event.angleDelta().y() or event.angleDelta().x()
        if bar is not None and bar.maximum() > 0 and delta:
            bar.setValue(bar.value() - delta)
            event.accept()
            return
        super().wheelEvent(event)


class MainWindow(QMainWindow):
    TABS = [
        ("radar", "Radar Akademik"),
        ("graph", "Knowledge Graph"),
        ("optimizer", "Optimizer && UAS"),
        ("whatif", "Simulasi Absen"),
        ("explorer", "Cari Materi"),
        ("tugas", "Tugas"),
        ("materi", "Materi"),
        ("absensi", "Absensi"),
        ("ipk", "Projector IPK"),
        ("pdf", "Konverter PDF"),
    ]

    def __init__(self):
        super().__init__()
        self.setWindowTitle("UPI-Hub — Asisten Akademik & Analitik Studi")
        self.resize(1240, 740)

        icon_path = config.find_resource("icon.ico")
        if os.path.isfile(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        self.active_user = credentials.detect_initial_user()
        self.spot_session = portal_sync.SpotSyncSession(self.active_user)
        self.lab_query = ""
        self.lab_data = None
        self._engine_thread = None
        self._engine_worker = None
        self._engine_pending = False
        self._quitting = False
        self._sync_warn = ""
        self._engine_err = ""
        self._active_syncs: set[str] = set()
        self._sync_messages: dict[str, str] = {}
        self._last_hero_sub = "Sinkronisasi SPOT & SIAK siap digunakan."

        root = QWidget()
        self.setCentralWidget(root)
        root_lay = QHBoxLayout(root)
        root_lay.setContentsMargins(0, 0, 0, 0)
        root_lay.setSpacing(0)

        # Left Navigation Rail
        self.rail = NavRail()
        self.rail.actionTriggered.connect(self._on_rail_action)
        root_lay.addWidget(self.rail)

        # Right Workspace Container (Stack + Global Sync Status Bar)
        right_wrap = QWidget()
        right_lay = QVBoxLayout(right_wrap)
        right_lay.setContentsMargins(0, 0, 0, 0)
        right_lay.setSpacing(0)

        self.stack = QStackedWidget()
        right_lay.addWidget(self.stack, 1)

        self.sync_bar = QFrame()
        self.sync_bar.setObjectName("SyncStatusBar")
        self.sync_bar.setStyleSheet(
            "QFrame#SyncStatusBar{background:#EFF6FF;border-top:1px solid #BFDBFE;}"
        )
        sb_lay = QHBoxLayout(self.sync_bar)
        sb_lay.setContentsMargins(14, 6, 14, 6)
        sb_lay.setSpacing(10)
        self.lbl_sync_bar = QLabel("")
        self.lbl_sync_bar.setStyleSheet(f"font-size:12px;font-weight:600;color:{HERO_BLUE};")
        self.lbl_sync_bar.setMinimumWidth(0)
        self.btn_cancel_sync = QPushButton("Batal")
        self.btn_cancel_sync.setFixedHeight(26)
        self.btn_cancel_sync.clicked.connect(self._cancel_active_sync)
        sb_lay.addWidget(self.lbl_sync_bar, 1)
        sb_lay.addWidget(self.btn_cancel_sync)
        self.sync_bar.setVisible(False)
        right_lay.addWidget(self.sync_bar)

        root_lay.addWidget(right_wrap, 1)

        self.dash_page = self._build_dashboard_page()
        self.siak_panel = PortalPanel(config.SIAK_URL)
        self.spot_panel = PortalPanel(config.SPOT_URL)
        self.settings_view = SettingsView(self.get_store, self.save_store)

        self.siak_panel.downloadFinished.connect(lambda fn: self._notify("Unduhan selesai", f"{fn} tersimpan di Downloads"))
        self.spot_panel.downloadFinished.connect(lambda fn: self._notify("Unduhan selesai", f"{fn} tersimpan di Downloads"))
        self.siak_panel.downloadFailed.connect(lambda fn: self._notify("Unduhan gagal", f"Gagal mengunduh {fn}"))
        self.spot_panel.downloadFailed.connect(lambda fn: self._notify("Unduhan gagal", f"Gagal mengunduh {fn}"))
        self.settings_view.credentialsUpdated.connect(self._on_creds_updated)
        self.settings_view.backToDash.connect(lambda: self._show_portal("ui"))

        self.stack.addWidget(self.dash_page)
        self.stack.addWidget(self.siak_panel)
        self.stack.addWidget(self.spot_panel)
        self.stack.addWidget(self.settings_view)

        # Shortcuts (Ctrl+K & Alt+U)
        QShortcut(QKeySequence("Ctrl+K"), self, activated=self.open_command_palette)
        QShortcut(QKeySequence("Alt+U"), self, activated=self.open_command_palette)

        # Tray Icon
        self.tray = None
        if QSystemTrayIcon.isSystemTrayAvailable() and os.path.isfile(icon_path):
            self.tray = QSystemTrayIcon(QIcon(icon_path), self)
            self.tray.setToolTip("UPI-Hub · Asisten Akademik")
            menu = QMenu()
            act_open = menu.addAction("Buka UPI-Hub")
            act_sync = menu.addAction("Sinkron SPOT Sekarang")
            menu.addSeparator()
            act_quit = menu.addAction("Keluar")
            act_open.triggered.connect(self._restore_from_tray)
            act_sync.triggered.connect(self.trigger_spot_sync)
            act_quit.triggered.connect(self.quit_app)
            self.tray.setContextMenu(menu)
            self.tray.activated.connect(
                lambda reason: self._restore_from_tray() if reason == QSystemTrayIcon.Trigger else None
            )
            self.tray.show()

        # Background SPOT sync every 45 minutes
        self.bg_timer = QTimer(self)
        self.bg_timer.setInterval(45 * 60 * 1000)
        self.bg_timer.timeout.connect(self._bg_sync_tick)
        self.bg_timer.start()

        self.refresh_all(run_engine=True)

    def _build_dashboard_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(12)

        # Error / status banner
        self.err_banner = QLabel("")
        self.err_banner.setWordWrap(True)
        self.err_banner.setVisible(False)
        self.err_banner.setStyleSheet(
            f"background:{DANGER_BG};color:{DANGER};border:1px solid {DANGER_BORDER};"
            f"border-left:4px solid {DANGER};border-radius:6px;padding:8px 12px;font-weight:600;"
        )
        lay.addWidget(self.err_banner)

        # Hero Banner
        hero = QFrame()
        hero.setObjectName("HeroBanner")
        hl = QHBoxLayout(hero)
        hl.setContentsMargins(18, 14, 18, 14)

        left = QVBoxLayout()
        left.setSpacing(2)
        self.lbl_hero_title = QLabel("UPI-Hub · Dashboard Akademik")
        self.lbl_hero_title.setStyleSheet("font-size:17px;font-weight:700;color:#FFFFFF;")
        self.lbl_hero_title.setWordWrap(True)
        self.lbl_hero_title.setMinimumWidth(0)
        self.lbl_hero_sub = QLabel("Sinkronisasi SPOT & SIAK siap digunakan.")
        self.lbl_hero_sub.setStyleSheet("font-size:12px;color:rgba(255,255,255,0.9);")
        self.lbl_hero_sub.setWordWrap(True)
        self.lbl_hero_sub.setMinimumWidth(0)
        left.addWidget(self.lbl_hero_title)
        left.addWidget(self.lbl_hero_sub)
        hl.addLayout(left, 1)

        btn_cmd = QPushButton("Perintah Cepat (Ctrl+K)")
        btn_cmd.clicked.connect(self.open_command_palette)
        self.btn_sync = QPushButton("Sinkron SPOT")
        self.btn_sync.setObjectName("PrimaryBtn")
        self.btn_sync.clicked.connect(self.trigger_spot_sync)
        hl.addWidget(btn_cmd)
        hl.addWidget(self.btn_sync)
        lay.addWidget(hero)

        # Top 4 Stat Cards
        stat_row = QHBoxLayout()
        stat_row.setSpacing(10)
        self.st_tugas = StatCard("Tugas Aktif", "0", "Belum dikerjakan")
        self.st_absen = StatCard("Kehadiran", "-", "Rata-rata semester", accent=SUCCESS)
        self.st_ipk = StatCard("IPS / IPK", "-", "Proyeksi nilai terisi", accent=HERO_BLUE)
        self.st_materi = StatCard("Arsip Materi", "0", "Tersimpan lokal", accent=WARNING)
        for card in (self.st_tugas, self.st_absen, self.st_ipk, self.st_materi):
            stat_row.addWidget(card)
        lay.addLayout(stat_row)

        # Sub-Tab Pill Bar (dalam QScrollArea horizontal agar responsif di layar 1366×768)
        self.tab_scroll = _HorizontalTabScroll()
        tab_host = QWidget()
        tab_host.setStyleSheet("background:transparent;")
        tab_bar = QHBoxLayout(tab_host)
        tab_bar.setContentsMargins(0, 0, 0, 2)
        tab_bar.setSpacing(6)
        self.tab_btns = {}
        self.tab_stack = QStackedWidget()

        self.views = {
            "radar": RadarView(self.get_store, self.save_store, on_load_demo=self.load_demo_data),
            "graph": GraphView(),
            "optimizer": OptimizerView(self.get_store, self.save_store),
            "whatif": WhatIfView(self.get_store),
            "explorer": ExplorerView(),
            "tugas": TugasView(self.get_store, self.save_store),
            "materi": MateriView(self.get_store),
            "absensi": AbsensiView(self.get_store, self.save_store),
            "ipk": IpkView(self.get_store, self.save_store),
            "pdf": PdfView(),
        }

        # Wire view signals
        self.views["radar"].requestSiakSync.connect(self.trigger_siak_sync)
        self.views["radar"].requestRefreshEngine.connect(self.run_engine_async)
        self.views["radar"].dataChanged.connect(lambda: self.refresh_all(run_engine=False))
        self.views["graph"].openInSpot.connect(self.open_in_spot)
        self.views["graph"].requestRefreshEngine.connect(self.run_engine_async)
        self.views["optimizer"].requestRefreshEngine.connect(self.run_engine_async)
        self.views["optimizer"].dataChanged.connect(lambda: self.refresh_all(run_engine=False))
        self.views["explorer"].openInSpot.connect(self.open_in_spot)
        self.views["explorer"].searchRequested.connect(self._on_explorer_search)
        self.views["tugas"].openInSpot.connect(self.open_in_spot)
        self.views["tugas"].dataChanged.connect(lambda: self.refresh_all(run_engine=True))
        self.views["materi"].openInSpot.connect(self.open_in_spot)
        self.views["absensi"].dataChanged.connect(lambda: self.refresh_all(run_engine=True))
        self.views["ipk"].dataChanged.connect(lambda: self.refresh_all(run_engine=True))

        for key, label in self.TABS:
            b = QPushButton(label)
            b.setObjectName("TabPill")
            b.setProperty("active", key == "radar")
            b.clicked.connect(lambda _=False, k=key: self.switch_tab(k))
            self.tab_btns[key] = b
            tab_bar.addWidget(b)
            self.tab_stack.addWidget(self.views[key])
        tab_bar.addStretch()
        self.tab_scroll.setWidget(tab_host)
        lay.addWidget(self.tab_scroll)
        lay.addWidget(self.tab_stack, 1)

        return page

    def get_store(self) -> dict:
        return store.load(self.active_user)

    def save_store(self, data: dict) -> None:
        store.save(data)
        self.active_user = data.get("user") or self.active_user

    def _show_portal(self, key: str) -> None:
        idx_map = {"ui": 0, "siak": 1, "spot": 2, "settings": 3}
        self.stack.setCurrentIndex(idx_map.get(key, 0))
        self.rail.set_active_portal(key)
        if key == "settings":
            self.settings_view.refresh()

    def _on_rail_action(self, key: str) -> None:
        if key in ("ui", "siak", "spot", "settings"):
            self._show_portal(key)
        elif key == "sync":
            self.trigger_spot_sync()
        elif key == "back":
            idx = self.stack.currentIndex()
            if idx == 1:
                self.siak_panel.go_back()
            elif idx == 2:
                self.spot_panel.go_back()

    def switch_tab(self, key: str) -> None:
        if key not in self.views:
            return
        self._show_portal("ui")
        for k, b in self.tab_btns.items():
            b.setProperty("active", k == key)
            b.style().unpolish(b)
            b.style().polish(b)
        self.tab_stack.setCurrentWidget(self.views[key])
        if hasattr(self, "tab_scroll") and key in self.tab_btns:
            self.tab_scroll.ensureWidgetVisible(self.tab_btns[key], 24, 0)

    def open_in_spot(self, url: str) -> None:
        if not url:
            return
        self.spot_panel.navigate(url)
        self._show_portal("spot")

    def open_command_palette(self) -> None:
        dlg = CommandPaletteDialog(self)
        dlg.commandChosen.connect(self._on_palette_cmd)
        dlg.exec()

    def _on_palette_cmd(self, act: str, arg: str) -> None:
        if act == "tab":
            self.switch_tab(arg)
        elif act == "search":
            self.switch_tab("explorer")
            self.views["explorer"].trigger_search(arg)

    def _on_explorer_search(self, query: str) -> None:
        self.lab_query = query
        self.run_engine_async()

    def _on_creds_updated(self) -> None:
        self.siak_panel.reset_login_attempts()
        self.spot_panel.reset_login_attempts()
        new_user = credentials.detect_initial_user()
        if new_user != self.active_user:
            self.active_user = new_user
            self.spot_session.user = new_user
            self.refresh_all(run_engine=True)

    def refresh_all(self, run_engine: bool = True) -> None:
        st = self.get_store()
        prof = st.get("profile") or {}
        nama = prof.get("nama") or f"Mahasiswa ({self.active_user})"
        prodi = prof.get("prodi") or ""
        sub_prodi = f" · {prodi}" if prodi else ""
        scraped_at = st.get("scraped_at") or "Belum pernah sinkron"
        self.lbl_hero_title.setText(f"{nama}{sub_prodi}")
        self._last_hero_sub = f"NIM: {self.active_user} · Sinkron SPOT terakhir: {scraped_at}"
        self.lbl_hero_sub.setText(self._last_hero_sub)

        courses = st.get("courses") or []
        tugas = st.get("tugas") or []
        open_tasks = sum(1 for t in tugas if not t.get("done"))
        att = academics.attendance_totals(courses)
        gpa = academics.compute_gpa(courses, prof.get("history") or [])

        self.st_tugas.set_data(str(open_tasks), f"dari {len(tugas)} total tugas")
        att_txt = f"{att['pct']}%" if att["pct"] is not None else "-"
        att_col = DANGER if att["danger_count"] > 0 else SUCCESS
        self.st_absen.set_data(att_txt, f"{att['danger_count']} matkul di bawah batas", accent=att_col)
        ips_txt = f"{gpa['ips']:.2f}" if gpa["ips"] is not None else "-"
        ipk_txt = f"{gpa['ipk']:.2f}" if gpa["ipk"] is not None else "-"
        self.st_ipk.set_data(f"{ips_txt} / {ipk_txt}", f"{gpa['total_sks']} SKS total")
        self.st_materi.set_data(str(len(st.get("materi") or [])), f"dari {len(courses)} mata kuliah")

        self.views["radar"].refresh_local()
        self.views["tugas"].refresh()
        self.views["materi"].refresh()
        self.views["absensi"].refresh()
        self.views["ipk"].refresh()
        self.views["whatif"].refresh_courses()

        if run_engine:
            self.run_engine_async()

    def load_demo_data(self) -> None:
        builder = getattr(store, "build_demo_state", None)
        if not callable(builder):
            self._set_sync_warning("Data demo belum tersedia.")
            return
        demo = builder()
        demo["user"] = self.active_user or demo.get("user") or "default"
        self.save_store(demo)
        self._set_sync_warning("")
        self.refresh_all(run_engine=True)

    def run_engine_async(self) -> None:
        if self._engine_thread is not None and self._engine_thread.isRunning():
            self._engine_pending = True
            return
        self._engine_pending = False
        st = self.get_store()
        thread = QThread(self)
        worker = EngineWorker(st, self.lab_query)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.finished.connect(self._on_engine_done)
        worker.finished.connect(thread.quit)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._on_engine_thread_finished)
        self._engine_thread = thread
        self._engine_worker = worker
        thread.start()

    def _on_engine_thread_finished(self) -> None:
        self._engine_thread = None
        self._engine_worker = None
        if self._engine_pending and not self._quitting:
            self._engine_pending = False
            self.run_engine_async()

    def _on_engine_done(self, lab: dict, query: str) -> None:
        self.lab_data = lab
        if not lab.get("ok"):
            self._set_engine_error(lab.get("error") or "Core Engine C++ tidak merespons.")
            self.views["radar"].refresh_local()
            return
        self._set_engine_error("")
        self.views["radar"].update_data(lab)
        self.views["graph"].update_data(lab)
        self.views["optimizer"].update_data(lab)
        self.views["explorer"].update_data(lab, query)

    def _refresh_err_banner(self) -> None:
        parts = [m for m in (self._sync_warn, self._engine_err) if m]
        if parts:
            self.err_banner.setText("\n".join(parts))
            self.err_banner.setVisible(True)
        else:
            self.err_banner.setText("")
            self.err_banner.setVisible(False)

    def _set_engine_error(self, msg: str) -> None:
        self._engine_err = (msg or "").strip()
        self._refresh_err_banner()

    def _set_sync_warning(self, msg: str) -> None:
        self._sync_warn = (msg or "").strip()
        self._refresh_err_banner()

    def _show_error(self, msg: str) -> None:
        self._set_sync_warning(msg)

    def _set_sync_bar(self, active: bool, msg: str = "", mode: str = None) -> None:
        if active:
            if mode:
                self._active_syncs.add(mode)
                self._sync_messages[mode] = msg
            self.lbl_sync_bar.setText(msg)
            self.sync_bar.setVisible(True)
            return
        if mode:
            self._active_syncs.discard(mode)
            self._sync_messages.pop(mode, None)
        else:
            self._active_syncs.clear()
            self._sync_messages.clear()
        if self._active_syncs:
            rem_msg = next(iter(self._sync_messages.values()), "Menyinkronkan...")
            self.lbl_sync_bar.setText(rem_msg)
            self.sync_bar.setVisible(True)
        else:
            self.lbl_sync_bar.setText("")
            self.sync_bar.setVisible(False)

    def _cancel_active_sync(self) -> None:
        modes = set(self._active_syncs)
        cancel_all = not modes
        if cancel_all or "spot" in modes:
            cancel_fn = getattr(self.spot_panel, "cancel_sync", None)
            if callable(cancel_fn):
                cancel_fn()
            self.spot_session.active = False
            self.spot_session.session = None
            self.btn_sync.setEnabled(True)
            self.btn_sync.setText("Sinkron SPOT")
            self.lbl_hero_sub.setText(self._last_hero_sub)
        if cancel_all or "siak" in modes:
            cancel_fn = getattr(self.siak_panel, "cancel_sync", None)
            if callable(cancel_fn):
                cancel_fn()
            radar = self.views["radar"]
            radar.btn_siak.setEnabled(True)
            radar.btn_siak.setText("Tarik dari SIAK")
            if "siak" in modes:
                radar.set_siak_status("Penarikan jadwal SIAK dibatalkan.", ok=False)
        self._set_sync_bar(False)
        if "spot" in modes:
            self._set_sync_warning("Sinkronisasi SPOT dibatalkan.")

    def _notify(self, title: str, body: str) -> None:
        if self.tray and self.get_store().get("notify_enabled", True):
            self.tray.showMessage(title, body, QSystemTrayIcon.Information, 4500)

    def trigger_spot_sync(self, background: bool = False) -> None:
        if self.spot_session.active:
            return
        if not background:
            self._set_sync_warning("")
            self.btn_sync.setEnabled(False)
            self.btn_sync.setText("Menyinkronkan...")
            self._set_sync_bar(True, "Menyinkronkan data SPOT...", mode="spot")

        def _prog(msg: str):
            if not background:
                self.lbl_hero_sub.setText(msg)
                self._set_sync_bar(True, msg, mode="spot")

        def _done(res: dict):
            if not background:
                self.btn_sync.setEnabled(True)
                self.btn_sync.setText("Sinkron SPOT")
                self._set_sync_bar(False, mode="spot")
            if not res.get("ok"):
                err = res.get("error") or "Sinkronisasi SPOT gagal."
                if not background:
                    self.lbl_hero_sub.setText(self._last_hero_sub)
                    self._set_sync_warning(err)
                    if not res.get("cancelled"):
                        self._notify("UPI-Hub · SPOT", err)
                return
            self.active_user = self.spot_session.user
            if not background:
                self._set_sync_warning(res.get("error") or "")
            for n in (res.get("notifications") or [])[:3]:
                self._notify(n.get("title", "UPI-Hub"), n.get("body", ""))
            self.refresh_all(run_engine=True)

        self.spot_panel.start_spot_sync(self.spot_session, _prog, _done, background=background)

    def trigger_siak_sync(self) -> None:
        radar = self.views["radar"]
        radar.btn_siak.setEnabled(False)
        radar.btn_siak.setText("Menarik...")
        radar.set_siak_status("Mengambil jadwal kuliah dari halaman SIAK...", ok=True)
        self._set_sync_bar(True, "Menarik jadwal kuliah dari SIAK...", mode="siak")

        def _done(pages: list, url: str, not_logged_in: bool):
            radar.btn_siak.setEnabled(True)
            radar.btn_siak.setText("Tarik dari SIAK")
            self._set_sync_bar(False, mode="siak")
            st = self.get_store()
            res = portal_sync.apply_siak_pages(st, pages, url, not_logged_in)
            radar.set_siak_status(res["msg"], ok=res["count"] > 0)
            if not res.get("cancelled"):
                self._notify("UPI-Hub · SIAK", res["msg"])
            self.refresh_all(run_engine=True)

        self.siak_panel.fetch_siak_jadwal(_done)

    def _bg_sync_tick(self) -> None:
        if self._quitting or self.spot_panel.view is None:
            return
        if not self.spot_session.active:
            cur = self.spot_panel.view.url().toString().lower()
            if "spot.upi.edu/mhs" in cur:
                self.trigger_spot_sync(background=True)

    def _restore_from_tray(self) -> None:
        self.showNormal()
        self.activateWindow()
        self.raise_()

    def _stop_background_workers(self) -> None:
        self._engine_pending = False
        if getattr(self, "bg_timer", None) is not None:
            self.bg_timer.stop()
        if self._engine_thread is not None and self._engine_thread.isRunning():
            self._engine_thread.quit()
            self._engine_thread.wait(2500)
        if "pdf" in getattr(self, "views", {}):
            self.views["pdf"].shutdown()
        self.siak_panel.shutdown()
        self.spot_panel.shutdown()
        PortalPanel.shutdown_profile()

    def _on_session_end(self, _manager=None) -> None:
        """Tangani sinyal logout/upgrade dari Windows atau installer agar keluar bersih dari tray."""
        self._quitting = True
        self._stop_background_workers()
        if self.tray:
            self.tray.hide()

    def nativeEvent(self, eventType, message):  # noqa: N802
        if sys.platform == "win32":
            try:
                etype = bytes(eventType)
                if etype in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
                    msg = _wt.MSG.from_address(int(message))
                    if msg.message == _WM_QUERYENDSESSION:
                        self._quitting = True
                        return True, 1
                    if msg.message == _WM_ENDSESSION:
                        if msg.wParam:
                            self.quit_app()
                            return True, 0
                        self._quitting = False
                        return True, 0
            except Exception:
                pass
        return super().nativeEvent(eventType, message)

    def closeEvent(self, event) -> None:
        if not self._quitting and self.tray is not None:
            event.ignore()
            self.hide()
            return
        self._stop_background_workers()
        super().closeEvent(event)

    def quit_app(self) -> None:
        self._quitting = True
        self._stop_background_workers()
        if self.tray:
            self.tray.hide()
        QApplication.quit()


def main() -> int:
    mutex_handle = acquire_app_mutex()
    try:
        app = QApplication(sys.argv)
        apply_app_theme(app)
        win = MainWindow()
        app.commitDataRequest.connect(win._on_session_end)
        win.show()
        return app.exec()
    finally:
        release_app_mutex(mutex_handle)


if __name__ == "__main__":
    sys.exit(main())
