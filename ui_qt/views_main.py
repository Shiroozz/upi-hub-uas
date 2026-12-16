"""5 tab utama dashboard UPI-Hub (Tugas, Materi, Unduhan, Absensi dengan SPOT lock, Projector IPK)."""
import math
import os
import secrets
import subprocess
import sys

from PySide6.QtCore import QDateTime, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDateTimeEdit,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

import academics
import config
from ui_qt.theme import (
    BORDER,
    BRAND,
    DANGER,
    DANGER_BG,
    DANGER_BORDER,
    HERO_BLUE,
    MUTED,
    SUCCESS,
    SUCCESS_BG,
    SUCCESS_BORDER,
    SURFACE,
    SURFACE_ALT,
    TEXT,
    TEXT_SOFT,
    WARNING,
    WARNING_BG,
    WARNING_BORDER,
)
from ui_qt.widgets import SectionCard, StatCard, build_highlighted_snippet_doc, make_badge


def _clear_layout(lay) -> None:
    while lay.count():
        it = lay.takeAt(0)
        w = it.widget()
        if w is not None:
            w.hide()
            w.setParent(None)
            w.deleteLater()
        elif it.layout() is not None:
            _clear_layout(it.layout())


class TugasView(QWidget):
    openInSpot = Signal(str)
    dataChanged = Signal()

    def __init__(self, get_store, save_store, parent=None):
        super().__init__(parent)
        self.get_store = get_store
        self.save_store = save_store
        self.filter_mode = "open"
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(150)
        self._search_timer.timeout.connect(self.refresh)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        bar = QHBoxLayout()
        self.search_inp = QLineEdit()
        self.inp_search = self.search_inp
        self.search_inp.setCursor(Qt.IBeamCursor)
        self.search_inp.setPlaceholderText("Cari judul tugas atau mata kuliah...")
        self.search_inp.textChanged.connect(self._schedule_search_refresh)
        bar.addWidget(self.search_inp, 1)

        self.filter_btns = {}
        for key, label in (("open", "Belum"), ("all", "Semua"), ("done", "Selesai")):
            b = QPushButton(label)
            b.setObjectName("ChipBtn")
            b.setCursor(Qt.PointingHandCursor)
            b.setProperty("active", key == self.filter_mode)
            b.clicked.connect(lambda _=False, k=key: self._set_filter(k))
            self.filter_btns[key] = b
            bar.addWidget(b)

        self.btn_toggle_manual = QPushButton("+ Tugas Manual")
        self.btn_toggle_manual.setObjectName("PrimaryBtn")
        self.btn_toggle_manual.setCursor(Qt.PointingHandCursor)
        self.btn_toggle_manual.clicked.connect(self._toggle_manual_form)
        bar.addWidget(self.btn_toggle_manual)
        lay.addLayout(bar)

        # Form tambah tugas manual (collapsible)
        self.manual_form = QFrame()
        self.manual_form.setObjectName("Card")
        self.manual_form.setVisible(False)
        mf_lay = QVBoxLayout(self.manual_form)
        mf_lay.setContentsMargins(12, 10, 12, 10)
        mf_lay.setSpacing(8)

        mf_r1 = QHBoxLayout()
        self.inp_m_judul = QLineEdit()
        self.inp_m_judul.setCursor(Qt.IBeamCursor)
        self.inp_m_judul.setPlaceholderText("Judul tugas manual...")
        self.cb_m_course = QComboBox()
        self.cb_m_course.setCursor(Qt.PointingHandCursor)
        self.cb_m_course.setMinimumWidth(180)
        self.cb_m_course.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cb_m_course.setMinimumContentsLength(16)
        mf_r1.addWidget(self.inp_m_judul, 1)
        mf_r1.addWidget(self.cb_m_course)
        mf_lay.addLayout(mf_r1)

        mf_r_extra = QHBoxLayout()
        mf_r_extra.setSpacing(6)
        self.inp_m_desc = QLineEdit()
        self.inp_m_desc.setCursor(Qt.IBeamCursor)
        self.inp_m_desc.setPlaceholderText("Deskripsi / catatan tugas (opsional)...")
        self.inp_m_url = QLineEdit()
        self.inp_m_url.setCursor(Qt.IBeamCursor)
        self.inp_m_url.setPlaceholderText("Link pengumpulan (opsional, misal: https://drive.google.com/...)")
        mf_r_extra.addWidget(self.inp_m_desc, 1)
        mf_r_extra.addWidget(self.inp_m_url, 1)
        mf_lay.addLayout(mf_r_extra)

        mf_r2 = QHBoxLayout()
        mf_r2.addWidget(QLabel("Tenggat:"))
        self.dt_m_deadline = QDateTimeEdit(QDateTime.currentDateTime().addDays(3))
        self.dt_m_deadline.setCalendarPopup(True)
        self.dt_m_deadline.setDisplayFormat("dd-MM-yyyy HH:mm")
        lbl_est = QLabel("Estimasi pengerjaan:")
        lbl_est.setToolTip("Perkiraan lama pengerjaan tugas (jam). Dipakai mesin C++ untuk menghitung skor prioritas tugas.")
        self.sp_m_est = QSpinBox()
        self.sp_m_est.setRange(1, 40)
        self.sp_m_est.setValue(2)
        self.sp_m_est.setSuffix(" jam")
        self.sp_m_est.setToolTip("Perkiraan lama pengerjaan tugas (jam). Dipakai mesin C++ untuk menghitung skor prioritas tugas.")
        btn_m_save = QPushButton("Simpan Tugas")
        btn_m_save.setObjectName("PrimaryBtn")
        btn_m_save.setCursor(Qt.PointingHandCursor)
        btn_m_save.clicked.connect(self._add_manual_task)
        btn_m_close = QPushButton("Tutup")
        btn_m_close.setCursor(Qt.PointingHandCursor)
        btn_m_close.clicked.connect(lambda: self.manual_form.setVisible(False))
        mf_r2.addWidget(self.dt_m_deadline)
        mf_r2.addWidget(lbl_est)
        mf_r2.addWidget(self.sp_m_est)
        mf_r2.addStretch()
        mf_r2.addWidget(btn_m_close)
        mf_r2.addWidget(btn_m_save)
        mf_lay.addLayout(mf_r2)
        lay.addWidget(self.manual_form)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.list_host = QWidget()
        self.list_lay = QVBoxLayout(self.list_host)
        self.list_lay.setContentsMargins(0, 0, 6, 0)
        self.list_lay.setSpacing(8)
        self.scroll.setWidget(self.list_host)
        lay.addWidget(self.scroll, 1)

    def _schedule_search_refresh(self) -> None:
        self._search_timer.start(150)

    def shutdown(self) -> None:
        if self._search_timer.isActive():
            self._search_timer.stop()

    def _set_filter(self, key: str) -> None:
        self.filter_mode = key
        for k, b in self.filter_btns.items():
            b.setProperty("active", k == key)
            b.style().unpolish(b)
            b.style().polish(b)
        self.refresh()

    def _toggle_manual_form(self) -> None:
        show = not self.manual_form.isVisible()
        self.manual_form.setVisible(show)
        if show:
            self.dt_m_deadline.setDateTime(QDateTime.currentDateTime().addDays(3))
            self.inp_m_judul.setFocus()

    @staticmethod
    def _normalize_manual_url(raw: str) -> tuple:
        s = str(raw or "").strip()
        if not s:
            return "", True
        low = s.lower()
        if low.startswith(("http://", "https://", "mailto:", "tel:")):
            return s, True
        if "://" in s or low.startswith(("javascript:", "file:", "data:", "vbscript:")):
            return "", False
        if "." in s and not any(ch.isspace() for ch in s):
            return "https://" + s, True
        return "", False

    def _add_manual_task(self) -> None:
        judul = self.inp_m_judul.text().strip()
        if not judul:
            QMessageBox.information(self, "UPI-Hub", "Isi judul tugas terlebih dahulu.")
            return
        url_val, url_ok = self._normalize_manual_url(self.inp_m_url.text())
        if not url_ok:
            QMessageBox.information(
                self,
                "UPI-Hub",
                "Link pengumpulan tidak valid. Gunakan tautan web (misal https://drive.google.com/...).",
            )
            return
        desc_val = self.inp_m_desc.text().strip()
        course_name = self.cb_m_course.currentText().strip() or "Umum"
        dt = self.dt_m_deadline.dateTime()
        st = self.get_store()
        st.setdefault("tugas", []).append({
            "id": f"man_{secrets.token_hex(4)}",
            "judul": judul,
            "deskripsi": desc_val,
            "course": course_name,
            "pertemuan": "Manual",
            "tenggat": dt.toString("dd-MM-yyyy HH:mm"),
            "deadline_ts": int(dt.toSecsSinceEpoch()),
            "est_hours": self.sp_m_est.value(),
            "done": False,
            "status": "belum",
            "source": "manual",
            "url": url_val,
        })
        self.inp_m_judul.clear()
        self.inp_m_desc.clear()
        self.inp_m_url.clear()
        self.manual_form.setVisible(False)
        self.save_store(st)
        self.dataChanged.emit()

    def _delete_manual_task(self, tid: str) -> None:
        if not tid:
            return
        st = self.get_store()
        st["tugas"] = [
            t for t in (st.get("tugas") or [])
            if not (t.get("id") == tid and t.get("source") == "manual")
        ]
        self.save_store(st)
        self.dataChanged.emit()

    def refresh(self) -> None:
        _clear_layout(self.list_lay)
        st = self.get_store()

        cur_course = self.cb_m_course.currentText()
        self.cb_m_course.blockSignals(True)
        self.cb_m_course.clear()
        self.cb_m_course.addItem("Umum")
        seen_c = {"Umum"}
        for c in st.get("courses") or []:
            nm = (c.get("nama") or "").strip()
            if nm and nm not in seen_c:
                seen_c.add(nm)
                self.cb_m_course.addItem(nm)
        idx = self.cb_m_course.findText(cur_course)
        if idx >= 0:
            self.cb_m_course.setCurrentIndex(idx)
        self.cb_m_course.blockSignals(False)

        tasks = academics.sort_tasks(st.get("tugas") or [])
        q = self.search_inp.text().strip().lower()

        shown = 0
        for t in tasks:
            done = bool(t.get("done"))
            if self.filter_mode == "open" and done:
                continue
            if self.filter_mode == "done" and not done:
                continue
            blob_t = f"{t.get('judul', '')} {t.get('course', '')} {t.get('deskripsi', '')}".lower()
            if q and q not in blob_t:
                continue
            shown += 1

            card = QFrame()
            card.setObjectName("RowItem")
            card.setStyleSheet(
                f"QFrame#RowItem{{background:{SURFACE};border:1px solid {BORDER};"
                f"border-left:4px solid {SUCCESS if done else HERO_BLUE};border-radius:8px;}}"
            )
            row = QHBoxLayout(card)
            row.setContentsMargins(12, 10, 12, 10)
            row.setSpacing(10)

            cb = QCheckBox()
            cb.setCursor(Qt.PointingHandCursor)
            cb.setChecked(done)
            cb.toggled.connect(lambda checked, task=t: self._toggle_task(task, checked))
            row.addWidget(cb)

            info = QVBoxLayout()
            info.setSpacing(2)
            title = QLabel(t.get("judul") or "(Tanpa Judul)")
            title.setWordWrap(True)
            title.setStyleSheet(
                f"font-weight:700;color:{MUTED if done else TEXT};"
                + ("text-decoration:line-through;" if done else "")
            )
            sub = QLabel(f"{t.get('course', '-')} · {t.get('pertemuan') or 'Topik'} · Tenggat: {t.get('tenggat') or '-'}")
            sub.setWordWrap(True)
            sub.setStyleSheet(f"font-size:12px;color:{TEXT_SOFT};")
            info.addWidget(title)
            info.addWidget(sub)
            desc_txt = str(t.get("deskripsi") or "").strip()
            if desc_txt:
                lbl_desc = QLabel(desc_txt)
                lbl_desc.setWordWrap(True)
                lbl_desc.setStyleSheet(f"font-size:12px;color:{MUTED};")
                info.addWidget(lbl_desc)
            row.addLayout(info, 1)

            row.addWidget(make_badge("Selesai" if done else "Aktif", "ok" if done else "blue"))
            if t.get("source") == "manual":
                row.addWidget(make_badge("Manual", "muted"))
                btn_del = QPushButton("Hapus")
                btn_del.setCursor(Qt.PointingHandCursor)
                btn_del.clicked.connect(lambda _=False, tid=t.get("id"): self._delete_manual_task(tid))
                row.addWidget(btn_del)
            if t.get("url"):
                u_str = str(t["url"])
                is_upi_link = "upi.edu" in u_str.lower() and t.get("source") != "manual"
                btn_spot = QPushButton("Buka di SPOT" if is_upi_link else "Buka Link")
                btn_spot.setToolTip(u_str)
                btn_spot.setObjectName("BlueBtn")
                btn_spot.setCursor(Qt.PointingHandCursor)
                btn_spot.clicked.connect(lambda _=False, u=u_str: self.openInSpot.emit(u))
                row.addWidget(btn_spot)

            self.list_lay.addWidget(card)

        if shown == 0:
            empty = QLabel("Tidak ada tugas yang cocok dengan filter saat ini.")
            empty.setStyleSheet(f"color:{MUTED};padding:20px;")
            empty.setAlignment(Qt.AlignCenter)
            self.list_lay.addWidget(empty)
        self.list_lay.addStretch()

    def _toggle_task(self, task: dict, checked: bool) -> None:
        st = self.get_store()
        tid = task.get("id")
        for t in st.get("tugas") or []:
            matched = (bool(tid) and t.get("id") == tid) or (
                t.get("judul") == task.get("judul") and t.get("course") == task.get("course")
            )
            if matched:
                t["done"] = checked
                t["status"] = "sudah" if checked else "belum"
                t["done_reason"] = "manual" if checked else ""
                break
        self.save_store(st)
        self.dataChanged.emit()


class MateriView(QWidget):
    openInSpot = Signal(str)
    searchRequested = Signal(str)

    def __init__(self, get_store, parent=None):
        super().__init__(parent)
        self.get_store = get_store
        self._query = ""
        self._engine_query = ""
        self._engine_hits = None

        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(220)
        self._search_timer.timeout.connect(self._on_search_debounce)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        bar = QHBoxLayout()
        bar.setSpacing(6)
        self.search_inp = QLineEdit()
        self.inp_search = self.search_inp
        self.search_inp.setCursor(Qt.IBeamCursor)
        self.search_inp.setPlaceholderText(
            "Cari judul, topik, atau deskripsi materi (toleran salah ketik, misal: algortima, flowchart, UAS)..."
        )
        self.search_inp.textChanged.connect(self._schedule_search_refresh)
        self.search_inp.returnPressed.connect(lambda: self.trigger_search(self.search_inp.text()))
        bar.addWidget(self.search_inp, 1)

        self.course_cb = QComboBox()
        self.course_cb.setCursor(Qt.PointingHandCursor)
        self.course_cb.setMinimumWidth(220)
        self.course_cb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.course_cb.setMinimumContentsLength(18)
        self.course_cb.currentIndexChanged.connect(self.refresh)
        bar.addWidget(self.course_cb)

        self.btn_clear_q = QPushButton("Reset")
        self.btn_clear_q.setCursor(Qt.PointingHandCursor)
        self.btn_clear_q.setVisible(False)
        self.btn_clear_q.clicked.connect(lambda: self.trigger_search(""))
        bar.addWidget(self.btn_clear_q)
        lay.addLayout(bar)

        chips = QHBoxLayout()
        chips.setSpacing(6)
        for w in ("algoritma", "rekursif", "pointer", "array", "flowchart", "UAS"):
            b = QPushButton(w)
            b.setObjectName("ChipBtn")
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, kw=w: self.trigger_search(kw))
            chips.addWidget(b)
        chips.addStretch()
        lay.addLayout(chips)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.list_host = QWidget()
        self.list_lay = QVBoxLayout(self.list_host)
        self.list_lay.setContentsMargins(0, 0, 6, 0)
        self.list_lay.setSpacing(8)
        self.scroll.setWidget(self.list_host)
        lay.addWidget(self.scroll, 1)

    def _schedule_search_refresh(self) -> None:
        q = self.search_inp.text().strip()
        self.btn_clear_q.setVisible(bool(q))
        self._search_timer.start(220)

    def _on_search_debounce(self) -> None:
        q = self.search_inp.text().strip()
        self._query = q
        self.btn_clear_q.setVisible(bool(q))
        if q:
            self.searchRequested.emit(q)
        else:
            self._engine_query = ""
            self._engine_hits = None
        self.refresh()

    def trigger_search(self, q: str) -> None:
        self._search_timer.stop()
        cleaned = str(q or "").strip()
        self._query = cleaned
        self.search_inp.blockSignals(True)
        self.search_inp.setText(cleaned)
        self.search_inp.blockSignals(False)
        self.btn_clear_q.setVisible(bool(cleaned))
        if cleaned:
            self.searchRequested.emit(cleaned)
        else:
            self._engine_query = ""
            self._engine_hits = None
        self.refresh()

    def update_search_results(self, lab: dict, query: str) -> None:
        q = str(query or "").strip()
        self._engine_query = q
        self._engine_hits = list((lab or {}).get("materi_search") or [])
        if self.search_inp.text().strip() == q:
            self.refresh()

    def shutdown(self) -> None:
        if self._search_timer.isActive():
            self._search_timer.stop()

    def refresh(self) -> None:
        st = self.get_store()
        materi = st.get("materi") or []

        cur_course = self.course_cb.currentData() or "ALL"
        courses = sorted({m.get("course", "") for m in materi if m.get("course")})
        self.course_cb.blockSignals(True)
        self.course_cb.clear()
        self.course_cb.addItem(f"Semua Mata Kuliah ({len(materi)})", "ALL")
        for c in courses:
            self.course_cb.addItem(c, c)
        idx = self.course_cb.findData(cur_course)
        if idx >= 0:
            self.course_cb.setCurrentIndex(idx)
        self.course_cb.blockSignals(False)

        _clear_layout(self.list_lay)
        q_raw = self.search_inp.text().strip()
        q = q_raw.lower()
        sel = self.course_cb.currentData() or "ALL"
        self.btn_clear_q.setVisible(bool(q_raw))

        use_engine = bool(q_raw) and self._engine_hits is not None and self._engine_query.lower() == q
        source_items = self._engine_hits if use_engine else materi

        shown = 0
        for m in source_items:
            if sel != "ALL" and m.get("course") != sel:
                continue
            if not use_engine and q:
                blob = f"{m.get('judul', '')} {m.get('course', '')} {m.get('deskripsi', '')}".lower()
                if q not in blob:
                    continue
            shown += 1

            card = QFrame()
            card.setObjectName("RowItem")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(12, 10, 12, 10)
            cl.setSpacing(5)

            top = QHBoxLayout()
            top.setSpacing(8)
            raw_title = str(m.get("judul") or "(Materi)").strip()
            disp_title = raw_title if len(raw_title) <= 90 else (raw_title[:89].rstrip() + "…")
            t = QLabel(disp_title)
            if disp_title != raw_title:
                t.setToolTip(raw_title)
            t.setMinimumWidth(0)
            t.setStyleSheet(f"font-weight:700;color:{TEXT};")
            t.setWordWrap(True)
            top.addWidget(t, 1)

            if q_raw:
                dist_val = int(m.get("dist") or 0) if use_engine else 0
                if dist_val > 0:
                    top.addWidget(make_badge("Mendekati", "warn"))
                else:
                    top.addWidget(make_badge("Cocok", "ok"))

            if m.get("url"):
                btn = QPushButton("Buka di SPOT")
                btn.setObjectName("BlueBtn")
                btn.setCursor(Qt.PointingHandCursor)
                btn.clicked.connect(lambda _=False, u=m["url"]: self.openInSpot.emit(u))
                top.addWidget(btn)
            cl.addLayout(top)

            s = QLabel(f"{m.get('course', '-')} · {m.get('pertemuan') or '-'}")
            s.setWordWrap(True)
            s.setStyleSheet(f"font-size:12px;color:{TEXT_SOFT};")
            cl.addWidget(s)

            if q_raw:
                snip = QTextEdit()
                snip.setReadOnly(True)
                snip.setFrameStyle(QFrame.NoFrame)
                snip.setFixedHeight(54)
                snip.setStyleSheet(
                    f"background:{SURFACE_ALT};border:1px solid {BORDER};border-radius:6px;padding:4px;font-size:12px;"
                )
                build_highlighted_snippet_doc(m, q_raw, snip)
                cl.addWidget(snip)
            elif m.get("deskripsi") and m.get("deskripsi", "").strip().lower() != raw_title.lower():
                d = QLabel(m["deskripsi"][:180] + ("..." if len(m["deskripsi"]) > 180 else ""))
                d.setStyleSheet(f"font-size:12px;color:{MUTED};")
                d.setWordWrap(True)
                cl.addWidget(d)

            self.list_lay.addWidget(card)

        if shown == 0:
            msg = (
                f'Tidak ditemukan materi yang cocok atau mendekati "{q_raw}".'
                if q_raw
                else "Belum ada materi tersimpan. Lakukan Sinkron SPOT untuk menarik materi kuliah."
            )
            empty = QLabel(msg)
            empty.setWordWrap(True)
            empty.setStyleSheet(f"color:{MUTED};padding:20px;")
            empty.setAlignment(Qt.AlignCenter)
            self.list_lay.addWidget(empty)
        self.list_lay.addStretch()


def _format_file_size(num_bytes: int) -> str:
    try:
        n = int(num_bytes or 0)
    except (TypeError, ValueError):
        return ""
    if n <= 0:
        return ""
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n / (1024 * 1024):.2f} MB"


class UnduhanView(QWidget):
    """Riwayat seluruh materi/berkas yang pernah diunduh (nama file, path lokal, dan sumber unduhan)."""

    openSource = Signal(str)

    def __init__(self, get_store, save_store, parent=None):
        super().__init__(parent)
        self.get_store = get_store
        self.save_store = save_store

        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(150)
        self._search_timer.timeout.connect(self.refresh)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        bar = QHBoxLayout()
        self.search_inp = QLineEdit()
        self.search_inp.setCursor(Qt.IBeamCursor)
        self.search_inp.setPlaceholderText("Cari nama berkas, lokasi folder, atau sumber unduhan...")
        self.search_inp.textChanged.connect(lambda _="": self._search_timer.start())
        bar.addWidget(self.search_inp, 1)

        self.lbl_count = make_badge("0 berkas", "muted")
        bar.addWidget(self.lbl_count)

        self.btn_clear = QPushButton("Bersihkan Riwayat")
        self.btn_clear.setCursor(Qt.PointingHandCursor)
        self.btn_clear.clicked.connect(self._clear_history)
        bar.addWidget(self.btn_clear)
        lay.addLayout(bar)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.list_host = QWidget()
        self.list_lay = QVBoxLayout(self.list_host)
        self.list_lay.setContentsMargins(0, 0, 6, 0)
        self.list_lay.setSpacing(8)
        self.scroll.setWidget(self.list_host)
        lay.addWidget(self.scroll, 1)

    def shutdown(self) -> None:
        if getattr(self, "_search_timer", None) is not None:
            self._search_timer.stop()

    def _open_file(self, path: str) -> None:
        if not path or not os.path.isfile(path):
            QMessageBox.warning(self, "UPI-Hub", "Berkas tidak ditemukan di lokasi tersebut (mungkin sudah dipindahkan atau dihapus).")
            self.refresh()
            return
        try:
            os.startfile(path)
        except Exception as e:
            QMessageBox.warning(self, "UPI-Hub", f"Gagal membuka berkas:\n{e}")

    def _open_folder(self, path: str) -> None:
        folder = os.path.dirname(path) if path else ""
        if path and os.path.isfile(path) and sys.platform == "win32":
            try:
                subprocess.Popen(["explorer", f"/select,{os.path.normpath(path)}"])
                return
            except Exception:
                pass
        if folder and os.path.isdir(folder):
            try:
                os.startfile(folder)
                return
            except Exception as e:
                QMessageBox.warning(self, "UPI-Hub", f"Gagal membuka folder:\n{e}")
                return
        QMessageBox.warning(self, "UPI-Hub", "Folder tujuan tidak ditemukan.")

    def _remove_entry(self, entry_id: str) -> None:
        st = self.get_store()
        st["downloads"] = [x for x in (st.get("downloads") or []) if x.get("id") != entry_id]
        self.save_store(st)
        self.refresh()

    def _clear_history(self) -> None:
        st = self.get_store()
        if not (st.get("downloads") or []):
            return
        ans = QMessageBox.question(
            self,
            "Bersihkan Riwayat Unduhan",
            "Hapus seluruh daftar riwayat unduhan dari UPI-Hub?\n(File asli yang sudah tersimpan di komputer Anda TIDAK ikut dihapus.)",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if ans != QMessageBox.Yes:
            return
        st["downloads"] = []
        self.save_store(st)
        self.refresh()

    def refresh(self) -> None:
        st = self.get_store()
        items = list(st.get("downloads") or [])
        self.lbl_count.setText(f"{len(items)} berkas")
        self.btn_clear.setEnabled(len(items) > 0)

        _clear_layout(self.list_lay)
        q = self.search_inp.text().strip().lower()
        shown = 0

        for it in items:
            fn = str(it.get("filename") or "(Tanpa Nama)").strip()
            path = str(it.get("path") or "").strip()
            src_url = str(it.get("source_url") or "").strip()
            page_url = str(it.get("page_url") or "").strip()
            page_title = str(it.get("page_title") or "").strip()
            dl_at = str(it.get("downloaded_at") or "").strip()
            size_txt = _format_file_size(it.get("size_bytes") or 0)

            blob = f"{fn} {path} {src_url} {page_url} {page_title}".lower()
            if q and q not in blob:
                continue
            shown += 1

            exists = bool(path) and os.path.isfile(path)
            card = QFrame()
            card.setObjectName("RowItem")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(12, 10, 12, 10)
            cl.setSpacing(6)

            top = QHBoxLayout()
            top.setSpacing(8)
            lbl_fn = QLabel(fn)
            lbl_fn.setStyleSheet(f"font-size:13px;font-weight:700;color:{TEXT};")
            lbl_fn.setWordWrap(True)
            lbl_fn.setMinimumWidth(0)
            top.addWidget(lbl_fn, 1)
            top.addWidget(make_badge("Tersedia" if exists else "Dipindah/Hilang", "ok" if exists else "warn"))
            meta_parts = [p for p in (size_txt, dl_at) if p]
            if meta_parts:
                lbl_meta = QLabel(" · ".join(meta_parts))
                lbl_meta.setStyleSheet(f"font-size:11px;color:{MUTED};")
                top.addWidget(lbl_meta)
            cl.addLayout(top)

            lbl_path = QLabel(f"Lokasi: {path or '-'}")
            lbl_path.setWordWrap(True)
            lbl_path.setTextInteractionFlags(Qt.TextSelectableByMouse)
            lbl_path.setStyleSheet(f"font-size:12px;color:{TEXT_SOFT};")
            cl.addWidget(lbl_path)

            src_link = page_url or src_url
            if page_title and src_link:
                src_text = f"Diunduh dari: {page_title} · {src_link}"
            elif src_link:
                src_text = f"Diunduh dari: {src_link}"
            elif page_title:
                src_text = f"Diunduh dari: {page_title}"
            else:
                src_text = "Diunduh dari: Portal UPI"
            lbl_src = QLabel(src_text)
            lbl_src.setWordWrap(True)
            lbl_src.setTextInteractionFlags(Qt.TextSelectableByMouse)
            lbl_src.setStyleSheet(f"font-size:12px;color:{MUTED};")
            cl.addWidget(lbl_src)

            act = QHBoxLayout()
            act.setSpacing(6)
            btn_open = QPushButton("Buka File")
            btn_open.setObjectName("PrimaryBtn")
            btn_open.setCursor(Qt.PointingHandCursor)
            btn_open.setEnabled(exists)
            btn_open.clicked.connect(lambda _=False, p=path: self._open_file(p))
            act.addWidget(btn_open)

            btn_dir = QPushButton("Buka Folder")
            btn_dir.setCursor(Qt.PointingHandCursor)
            btn_dir.setEnabled(bool(path))
            btn_dir.clicked.connect(lambda _=False, p=path: self._open_folder(p))
            act.addWidget(btn_dir)

            if src_link:
                btn_src = QPushButton("Buka Sumber")
                btn_src.setObjectName("BlueBtn")
                btn_src.setCursor(Qt.PointingHandCursor)
                btn_src.clicked.connect(lambda _=False, u=src_link: self.openSource.emit(u))
                act.addWidget(btn_src)

            act.addStretch()
            btn_rm = QPushButton("×")
            btn_rm.setFixedSize(28, 28)
            btn_rm.setCursor(Qt.PointingHandCursor)
            btn_rm.setToolTip("Hapus dari daftar riwayat")
            btn_rm.setStyleSheet("padding:2px;font-weight:700;")
            btn_rm.clicked.connect(lambda _=False, eid=it.get("id"): self._remove_entry(eid))
            act.addWidget(btn_rm)
            cl.addLayout(act)

            self.list_lay.addWidget(card)

        if shown == 0:
            msg = (
                "Tidak ada berkas yang cocok dengan pencarian Anda."
                if items and q
                else "Belum ada riwayat materi yang diunduh. Saat Anda mengunduh berkas dari tab SPOT atau SIAK, nama file, lokasi simpan, dan sumber unduhannya akan tercatat otomatis di sini."
            )
            empty = QLabel(msg)
            empty.setWordWrap(True)
            empty.setStyleSheet(f"color:{MUTED};padding:20px;")
            empty.setAlignment(Qt.AlignCenter)
            self.list_lay.addWidget(empty)
        self.list_lay.addStretch()


class AbsensiView(QWidget):
    dataChanged = Signal()

    CYCLE = ["", "h", "a"]
    LABEL_MAP = {"": "-", "h": "H", "a": "TH"}
    STYLE_MAP = {
        "": f"background:{SURFACE};color:{MUTED};border:1px solid {BORDER};",
        "h": f"background:{SUCCESS_BG};color:{SUCCESS};border:1px solid {SUCCESS_BORDER};font-weight:700;",
        "a": f"background:{DANGER_BG};color:{DANGER};border:1px solid {DANGER_BORDER};font-weight:700;",
    }

    @classmethod
    def _norm_att_val(cls, val) -> str:
        v = str(val or "").strip().lower()
        if v == "h":
            return "h"
        if v in ("a", "s", "i"):
            return "a"
        return ""

    def __init__(self, get_store, save_store, parent=None):
        super().__init__(parent)
        self.get_store = get_store
        self.save_store = save_store

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        add_card = SectionCard(
            "Tambah Mata Kuliah Manual",
            "Tracker kehadiran pribadi (16 pertemuan per mata kuliah). Data awal terisi dari SPOT dan semua kotak bebas diklik untuk mengubah status: Belum (-) → Hadir (H) → Tidak Hadir (TH).",
        )
        form = QHBoxLayout()
        self.inp_name = QLineEdit()
        self.inp_name.setCursor(Qt.IBeamCursor)
        self.inp_name.setPlaceholderText("Nama mata kuliah...")
        self.inp_sks = QSpinBox()
        self.inp_sks.setRange(1, 6)
        self.inp_sks.setValue(3)
        self.inp_sks.setPrefix("SKS ")
        self.inp_min = QSpinBox()
        self.inp_min.setRange(50, 100)
        self.inp_min.setValue(75)
        self.inp_min.setSuffix("% min")
        btn_add = QPushButton("Tambah Matkul")
        btn_add.setObjectName("PrimaryBtn")
        btn_add.setCursor(Qt.PointingHandCursor)
        btn_add.clicked.connect(self._add_course)
        form.addWidget(self.inp_name, 1)
        form.addWidget(self.inp_sks)
        form.addWidget(self.inp_min)
        form.addWidget(btn_add)
        add_card.main_layout.addLayout(form)
        lay.addWidget(add_card)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.list_host = QWidget()
        self.list_lay = QVBoxLayout(self.list_host)
        self.list_lay.setContentsMargins(0, 0, 6, 0)
        self.list_lay.setSpacing(10)
        self.scroll.setWidget(self.list_host)
        lay.addWidget(self.scroll, 1)

    def _add_course(self) -> None:
        nama = self.inp_name.text().strip()
        if not nama:
            QMessageBox.information(self, "UPI-Hub", "Isi nama mata kuliah terlebih dahulu.")
            return

        st = self.get_store()
        st.setdefault("courses", []).append({
            "id": f"man_{secrets.token_hex(4)}",
            "nama": nama,
            "sks": self.inp_sks.value(),
            "min_pct": self.inp_min.value(),
            "planned": 16,
            "grade": "",
            "meetings": [""] * 16,
        })
        self.inp_name.clear()
        self.save_store(st)
        self.dataChanged.emit()

    def refresh(self) -> None:
        _clear_layout(self.list_lay)
        st = self.get_store()
        courses = st.get("courses") or []

        if not courses:
            empty = QLabel("Belum ada data mata kuliah. Sinkronkan SPOT atau tambah manual di atas.")
            empty.setStyleSheet(f"color:{MUTED};padding:20px;")
            empty.setAlignment(Qt.AlignCenter)
            self.list_lay.addWidget(empty)
            self.list_lay.addStretch()
            return

        for c in courses:
            summ = academics.attendance_summary(c)
            pct = summ["pct"]
            if pct is None:
                tone = "muted"
            elif summ["danger"]:
                tone = "bad"
            elif summ["warn"]:
                tone = "warn"
            else:
                tone = "ok"
            pct_txt = f"{pct}%" if pct is not None else "Belum ada"

            card = QFrame()
            card.setObjectName("Card")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(14, 12, 14, 12)
            cl.setSpacing(8)

            hdr = QHBoxLayout()
            title = QLabel(f"{c.get('nama', '-')}  ({c.get('sks', 0)} SKS)")
            title.setWordWrap(True)
            title.setStyleSheet(f"font-size:14px;font-weight:700;color:{TEXT};")
            hdr.addWidget(title, 1)
            hdr.addWidget(make_badge(f"Hadir: {pct_txt}", tone))
            max_abs_left = summ.get("max_absent_left")
            if max_abs_left is None:
                max_abs_left = summ.get("max_alpha_left")
            if max_abs_left is not None:
                hdr.addWidget(make_badge(f"Sisa jatah tidak hadir: {max_abs_left}x", "muted"))

            if c.get("spot_meetings"):
                btn_sync_reset = QPushButton("Sesuai Scan SPOT")
                btn_sync_reset.setCursor(Qt.PointingHandCursor)
                btn_sync_reset.clicked.connect(lambda _=False, cid=c.get("id"): self._reset_to_spot(cid))
                hdr.addWidget(btn_sync_reset)

            btn_del = QPushButton("Hapus")
            btn_del.setCursor(Qt.PointingHandCursor)
            btn_del.clicked.connect(lambda _=False, cid=c.get("id"), nm=c.get("nama", "-"): self._remove_course(cid, nm))
            hdr.addWidget(btn_del)
            cl.addLayout(hdr)

            tidak_hadir = summ.get("tidak_hadir")
            if tidak_hadir is None:
                tidak_hadir = int(summ.get("held", 0)) - int(summ.get("hadir", 0))
            info = QLabel(
                f"Hadir: {summ['hadir']} · Tidak Hadir: {tidak_hadir} · "
                f"Terlaksana: {summ['held']}/{summ['planned']} · Min {summ['min_pct']}%"
            )
            info.setWordWrap(True)
            info.setStyleSheet(f"font-size:12px;color:{TEXT_SOFT};")
            cl.addWidget(info)

            grid_row = QGridLayout()
            grid_row.setHorizontalSpacing(6)
            grid_row.setVerticalSpacing(6)
            cols_per_row = 8
            meetings = list(c.get("meetings") or [])
            raw_planned = c.get("planned")
            try:
                planned = int(raw_planned) if raw_planned is not None else 16
            except (TypeError, ValueError):
                planned = 16
            planned = min(max(16, planned, len(meetings)), 24)
            while len(meetings) < planned:
                meetings.append("")

            for idx in range(planned):
                val = self._norm_att_val(meetings[idx])
                lbl = self.LABEL_MAP.get(val, "-")
                btn = QPushButton(f"{idx+1}\n{lbl}")
                btn.setFixedSize(48, 42)
                btn.setCursor(Qt.PointingHandCursor)
                btn.setStyleSheet(
                    self.STYLE_MAP.get(val, self.STYLE_MAP[""])
                    + "border-radius:6px;font-size:10px;padding:2px;"
                )
                btn.setToolTip("Klik untuk ubah status pertemuan (Belum → Hadir → Tidak Hadir)")
                btn.clicked.connect(lambda _=False, cid=c.get("id"), i=idx, cur=val: self._cycle_meeting(cid, i, cur))
                grid_row.addWidget(btn, idx // cols_per_row, idx % cols_per_row)
            grid_row.setColumnStretch(cols_per_row, 1)
            cl.addLayout(grid_row)
            self.list_lay.addWidget(card)

        self.list_lay.addStretch()

    def _cycle_meeting(self, cid: str, idx: int, cur: str) -> None:
        st = self.get_store()
        course = next((c for c in st.get("courses") or [] if c.get("id") == cid), None)
        if not course:
            return
        cur_n = self._norm_att_val(cur)
        nxt = self.CYCLE[(self.CYCLE.index(cur_n) + 1) % len(self.CYCLE)] if cur_n in self.CYCLE else "h"
        meetings = course.setdefault("meetings", [])
        target_len = max(16, len(meetings), idx + 1)
        while len(meetings) < target_len:
            meetings.append("")
        meetings[idx] = nxt
        course["planned"] = max(16, int(course.get("planned") or 16), len(meetings))
        course["manual_attendance"] = True
        self.save_store(st)
        self.dataChanged.emit()

    def _reset_to_spot(self, cid: str) -> None:
        st = self.get_store()
        for c in st.get("courses") or []:
            if c.get("id") == cid and c.get("spot_meetings"):
                padded = list(c["spot_meetings"])
                target_len = max(16, int(c.get("spot_planned") or 16), len(padded))
                while len(padded) < target_len:
                    padded.append("")
                c["meetings"] = padded
                c["planned"] = target_len
                c["manual_attendance"] = False
                break
        self.save_store(st)
        self.dataChanged.emit()

    def _remove_course(self, cid: str, nama: str = "") -> None:
        ans = QMessageBox.question(
            self,
            "Hapus Mata Kuliah",
            f"Hapus mata kuliah '{nama or cid}' beserta catatan absensinya?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if ans != QMessageBox.Yes:
            return
        st = self.get_store()
        st["courses"] = [c for c in (st.get("courses") or []) if c.get("id") != cid]
        self.save_store(st)
        self.dataChanged.emit()


class IpkView(QWidget):
    dataChanged = Signal()

    def __init__(self, get_store, save_store, parent=None):
        super().__init__(parent)
        self.get_store = get_store
        self.save_store = save_store
        self._rem_sks_user_edited = False
        self._last_user = None
        self._course_row_ids: list[str] = []
        self._emit_timer = QTimer(self)
        self._emit_timer.setSingleShot(True)
        self._emit_timer.setInterval(250)
        self._emit_timer.timeout.connect(self.dataChanged.emit)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        host = QWidget()
        self.lay = QVBoxLayout(host)
        self.lay.setContentsMargins(0, 0, 6, 0)
        self.lay.setSpacing(12)
        scroll.setWidget(host)

        # Stats row
        stats_row = QHBoxLayout()
        self.card_ips = StatCard("IPS Semester Ini", "-", "Berdasarkan nilai terisi")
        self.card_ipk = StatCard("IPK Kumulatif", "-", "Gabungan riwayat + semester ini")
        self.card_sks = StatCard("Total SKS", "0", "SKS dinilai")
        stats_row.addWidget(self.card_ips)
        stats_row.addWidget(self.card_ipk)
        stats_row.addWidget(self.card_sks)
        self.lay.addLayout(stats_row)

        # Target banner
        target_card = SectionCard("Target IPK & Kebutuhan Rata-Rata Sisa SKS")
        t_row = QHBoxLayout()
        t_row.addWidget(QLabel("Target IPK:"))
        self.spin_target = QDoubleSpinBox()
        self.spin_target.setRange(0.0, 4.0)
        self.spin_target.setSingleStep(0.05)
        self.spin_target.setValue(3.50)
        self.spin_target.valueChanged.connect(self._refresh_target_and_proj)
        t_row.addWidget(self.spin_target)
        t_row.addWidget(QLabel("Sisa SKS:"))
        self.spin_rem_sks = QSpinBox()
        self.spin_rem_sks.setRange(0, 144)
        self.spin_rem_sks.setValue(0)
        self.spin_rem_sks.valueChanged.connect(self._on_rem_sks_changed)
        t_row.addWidget(self.spin_rem_sks)
        t_row.addWidget(QLabel("Asumsi Nilai:"))
        self.cb_scenario = QComboBox()
        self.cb_scenario.setCursor(Qt.PointingHandCursor)
        for g in config.GRADE_ORDER:
            self.cb_scenario.addItem(g, g)
        self.cb_scenario.setCurrentText("B")
        self.cb_scenario.currentIndexChanged.connect(self._refresh_target_and_proj)
        t_row.addWidget(self.cb_scenario)
        t_row.addStretch()
        btn_save_t = QPushButton("Simpan Target")
        btn_save_t.setObjectName("PrimaryBtn")
        btn_save_t.setCursor(Qt.PointingHandCursor)
        btn_save_t.clicked.connect(self._save_target)
        t_row.addWidget(btn_save_t)
        target_card.main_layout.addLayout(t_row)

        self.lbl_needed = QLabel("-")
        self.lbl_needed.setWordWrap(True)
        self.lbl_needed.setStyleSheet(f"font-weight:600;color:{TEXT_SOFT};")
        target_card.main_layout.addWidget(self.lbl_needed)
        self.lay.addWidget(target_card)

        # Courses table
        tbl_card = SectionCard("Daftar Nilai Mata Kuliah Semester Berjalan", "Ubah SKS atau Nilai Prediksi/Resmi langsung di tabel.")
        self.tbl = QTableWidget(0, 4)
        self.tbl_courses = self.tbl
        self.tbl.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl.setAlternatingRowColors(True)
        self.tbl.setShowGrid(True)
        self.tbl.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.tbl.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.tbl.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.tbl.verticalHeader().setDefaultSectionSize(42)
        self.tbl.verticalHeader().setVisible(False)
        course_headers = ["Mata Kuliah", "SKS", "Nilai (A..E)", "Poin"]
        self.tbl.setHorizontalHeaderLabels(course_headers)
        for ci, htxt in enumerate(course_headers):
            hitem = self.tbl.horizontalHeaderItem(ci)
            if hitem is not None:
                hitem.setToolTip(htxt)
        hdr_c = self.tbl.horizontalHeader()
        hdr_c.setTextElideMode(Qt.ElideRight)
        hdr_c.setSectionResizeMode(0, QHeaderView.Stretch)
        hdr_c.setSectionResizeMode(1, QHeaderView.Fixed)
        hdr_c.setSectionResizeMode(2, QHeaderView.Fixed)
        hdr_c.setSectionResizeMode(3, QHeaderView.Fixed)
        self.tbl.setColumnWidth(1, 104)
        self.tbl.setColumnWidth(2, 136)
        self.tbl.setColumnWidth(3, 92)
        self.tbl.setMinimumHeight(270)
        tbl_card.main_layout.addWidget(self.tbl)
        self.lay.addWidget(tbl_card)

        # History card
        hist_card = SectionCard("Riwayat Semester Lampau", "Masukkan SKS dan IPS semester lampau — total mutu dihitung otomatis.")
        h_form = QHBoxLayout()
        self.h_term = QLineEdit()
        self.h_term.setCursor(Qt.IBeamCursor)
        self.h_term.setPlaceholderText("Semester (misal 2024/1)")
        self.h_sks = QSpinBox()
        self.h_sks.setRange(1, 30)
        self.h_sks.setValue(20)
        self.h_sks.setPrefix("SKS ")
        self.h_sks.valueChanged.connect(self._update_hist_mutu_preview)
        self.h_ips = QDoubleSpinBox()
        self.h_ips.setRange(0.0, 4.0)
        self.h_ips.setSingleStep(0.05)
        self.h_ips.setDecimals(2)
        self.h_ips.setValue(3.50)
        self.h_ips.setPrefix("IPS ")
        self.h_ips.valueChanged.connect(self._update_hist_mutu_preview)
        self.lbl_h_mutu = QLabel("Mutu: 70.00")
        self.lbl_h_mutu.setStyleSheet(f"font-size:12px;color:{TEXT_SOFT};font-weight:600;")
        btn_h_add = QPushButton("Tambah Riwayat")
        btn_h_add.setObjectName("BlueBtn")
        btn_h_add.setCursor(Qt.PointingHandCursor)
        btn_h_add.clicked.connect(self._add_history)
        h_form.addWidget(self.h_term, 1)
        h_form.addWidget(self.h_sks)
        h_form.addWidget(self.h_ips)
        h_form.addWidget(self.lbl_h_mutu)
        h_form.addWidget(btn_h_add)
        hist_card.main_layout.addLayout(h_form)

        self.lbl_hist_empty = QLabel("Belum ada riwayat semester lampau.")
        self.lbl_hist_empty.setStyleSheet(f"font-size:12px;color:{MUTED};")
        self.lbl_hist_empty.setVisible(False)
        hist_card.main_layout.addWidget(self.lbl_hist_empty)

        self.tbl_hist = QTableWidget(0, 5)
        self.tbl_hist.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_hist.setAlternatingRowColors(True)
        self.tbl_hist.setShowGrid(True)
        self.tbl_hist.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl_hist.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.tbl_hist.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.tbl_hist.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.tbl_hist.verticalHeader().setDefaultSectionSize(40)
        self.tbl_hist.verticalHeader().setVisible(False)
        hist_headers = ["Semester", "SKS", "IPS", "Mutu", "Aksi"]
        self.tbl_hist.setHorizontalHeaderLabels(hist_headers)
        for ci, htxt in enumerate(hist_headers):
            hitem = self.tbl_hist.horizontalHeaderItem(ci)
            if hitem is not None:
                hitem.setToolTip(htxt)
        hdr_h = self.tbl_hist.horizontalHeader()
        hdr_h.setTextElideMode(Qt.ElideRight)
        hdr_h.setSectionResizeMode(0, QHeaderView.Stretch)
        hdr_h.setSectionResizeMode(1, QHeaderView.Fixed)
        hdr_h.setSectionResizeMode(2, QHeaderView.Fixed)
        hdr_h.setSectionResizeMode(3, QHeaderView.Fixed)
        hdr_h.setSectionResizeMode(4, QHeaderView.Fixed)
        self.tbl_hist.setColumnWidth(1, 80)
        self.tbl_hist.setColumnWidth(2, 86)
        self.tbl_hist.setColumnWidth(3, 96)
        self.tbl_hist.setColumnWidth(4, 112)
        self.tbl_hist.setMinimumHeight(160)
        hist_card.main_layout.addWidget(self.tbl_hist)
        self.lay.addWidget(hist_card)
        self.lay.addStretch()

    def _on_rem_sks_changed(self) -> None:
        self._rem_sks_user_edited = True
        self._refresh_target_and_proj()

    def _update_hist_mutu_preview(self) -> None:
        mutu = round(self.h_sks.value() * self.h_ips.value(), 2)
        self.lbl_h_mutu.setText(f"Mutu: {mutu:.2f}")

    def _save_target(self) -> None:
        st = self.get_store()
        st.setdefault("profile", {})["target_ipk"] = round(self.spin_target.value(), 2)
        self.save_store(st)
        self.dataChanged.emit()

    def _add_history(self) -> None:
        term = self.h_term.text().strip() or "Semester Lampau"
        sks = self.h_sks.value()
        ips = round(self.h_ips.value(), 2)
        points = round(sks * ips, 2)
        st = self.get_store()
        st.setdefault("profile", {}).setdefault("history", []).append({
            "term": term,
            "sks": sks,
            "ips": ips,
            "points": points,
        })
        self.h_term.clear()
        self.save_store(st)
        self.dataChanged.emit()

    def _remove_history(self, idx: int) -> None:
        st = self.get_store()
        hist = st.setdefault("profile", {}).setdefault("history", [])
        if 0 <= idx < len(hist):
            hist.pop(idx)
            self.save_store(st)
            self.dataChanged.emit()

    def _refresh_target_and_proj(self) -> None:
        st = self.get_store()
        courses = st.get("courses") or []
        hist = (st.get("profile") or {}).get("history") or []
        target = round(self.spin_target.value(), 2)
        rem_sks = self.spin_rem_sks.value()
        need = academics.needed_average(courses, hist, target, rem_sks)
        proj = academics.project_gpa(courses, hist, {"__default__": self.cb_scenario.currentText()})
        proj_ipk = proj["base"].get("ipk")
        proj_txt = f" | Proyeksi jika matkul kosong = {self.cb_scenario.currentText()}: IPK {proj_ipk:.2f}" if proj_ipk is not None else ""
        if need["needed_avg"] is None:
            base_msg = "Target IPK sudah terpenuhi!" if need["feasible"] else "Belum memenuhi target."
        elif isinstance(need["needed_avg"], (int, float)) and (math.isinf(need["needed_avg"]) or math.isnan(need["needed_avg"])):
            base_msg = "Target IPK belum tercapai (sisa SKS = 0)."
        elif need["feasible"]:
            base_msg = f"Butuh rata-rata {need['needed_avg']} di {rem_sks} SKS tersisa (maks {need['max_possible']})."
        else:
            base_msg = f"Butuh {need['needed_avg']} (>4.00) di {rem_sks} SKS tersisa."
        self.lbl_needed.setText(base_msg + proj_txt)

    def _refresh_summary_cards(self, st: dict) -> None:
        courses = st.get("courses") or []
        hist = (st.get("profile") or {}).get("history") or []
        gpa = academics.compute_gpa(courses, hist)
        self.card_ips.set_data(f"{gpa['ips']:.2f}" if gpa["ips"] is not None else "-", f"{gpa['sks_sekarang_graded']}/{gpa['sks_sekarang_total']} SKS dinilai")
        self.card_ipk.set_data(f"{gpa['ipk']:.2f}" if gpa["ipk"] is not None else "-", f"Mutu total: {gpa['total_poin']}")
        self.card_sks.set_data(str(gpa["total_sks"]), f"Riwayat {gpa['sks_lalu']} + Aktif {gpa['sks_sekarang_graded']}")

        ungraded_sks = max(0, gpa["sks_sekarang_total"] - gpa["sks_sekarang_graded"])
        if not self._rem_sks_user_edited:
            auto_rem = ungraded_sks if ungraded_sks > 0 else 20
            self.spin_rem_sks.blockSignals(True)
            self.spin_rem_sks.setValue(auto_rem)
            self.spin_rem_sks.blockSignals(False)
        self._refresh_target_and_proj()

    @staticmethod
    def _safe_sks(course: dict) -> int:
        raw = course.get("sks")
        if raw is None:
            return 2
        try:
            val = int(raw)
        except (TypeError, ValueError):
            return 2
        return max(0, min(6, val))

    def shutdown(self) -> None:
        if getattr(self, "_emit_timer", None) is not None and self._emit_timer.isActive():
            self._emit_timer.stop()

    def refresh(self) -> None:
        st = self.get_store()
        cur_user = st.get("user")
        if cur_user != self._last_user:
            self._last_user = cur_user
            self._rem_sks_user_edited = False
        courses = st.get("courses") or []
        prof = st.get("profile") or {}
        hist = prof.get("history") or []
        raw_target = prof.get("target_ipk")
        try:
            target = float(raw_target) if raw_target is not None else 3.50
            if not math.isfinite(target):
                target = 3.50
        except (TypeError, ValueError):
            target = 3.50
        target = max(0.0, min(4.0, target))

        if not self.spin_target.hasFocus():
            self.spin_target.blockSignals(True)
            self.spin_target.setValue(target)
            self.spin_target.blockSignals(False)

        self._refresh_summary_cards(st)

        new_ids = [str(c.get("id") or f"row_{i}") for i, c in enumerate(courses)]
        if new_ids == self._course_row_ids and self.tbl.rowCount() == len(courses):
            # Perbarui in-place tanpa menghancurkan widget baris agar fokus input tetap terjaga
            for r, c in enumerate(courses):
                item0 = self.tbl.item(r, 0)
                nm = c.get("nama", "-")
                if item0 is None:
                    it0 = QTableWidgetItem(nm)
                    it0.setToolTip(nm)
                    self.tbl.setItem(r, 0, it0)
                elif item0.text() != nm:
                    item0.setText(nm)
                    item0.setToolTip(nm)

                sp = self.tbl.cellWidget(r, 1)
                if isinstance(sp, QSpinBox) and not sp.hasFocus():
                    want_sks = self._safe_sks(c)
                    if sp.value() != want_sks:
                        sp.blockSignals(True)
                        sp.setValue(want_sks)
                        sp.blockSignals(False)

                cb = self.tbl.cellWidget(r, 2)
                if isinstance(cb, QComboBox) and not cb.hasFocus():
                    cur_g = (c.get("grade") or "").strip().upper()
                    gi = cb.findData(cur_g)
                    if gi >= 0 and cb.currentIndex() != gi:
                        cb.blockSignals(True)
                        cb.setCurrentIndex(gi)
                        cb.blockSignals(False)

                summ = academics.course_summary(c)
                pts_txt = f"{summ['bobot_x_sks']}" if summ["bobot_x_sks"] is not None else "-"
                item3 = self.tbl.item(r, 3)
                if item3 is None:
                    it3 = QTableWidgetItem(pts_txt)
                    it3.setTextAlignment(Qt.AlignCenter)
                    self.tbl.setItem(r, 3, it3)
                elif item3.text() != pts_txt:
                    item3.setText(pts_txt)
        else:
            self._course_row_ids = new_ids
            self.tbl.setRowCount(len(courses))
            for r, c in enumerate(courses):
                nm = c.get("nama", "-")
                it0 = QTableWidgetItem(nm)
                it0.setToolTip(nm)
                self.tbl.setItem(r, 0, it0)

                sp = QSpinBox()
                sp.setRange(0, 6)
                sp.setValue(self._safe_sks(c))
                sp.valueChanged.connect(lambda val, cid=c.get("id"): self._update_course(cid, sks=val))
                self.tbl.setCellWidget(r, 1, sp)

                cb = QComboBox()
                cb.setCursor(Qt.PointingHandCursor)
                cb.addItem("(Belum)", "")
                for g in config.GRADE_ORDER:
                    cb.addItem(g, g)
                cur_g = (c.get("grade") or "").strip().upper()
                gi = cb.findData(cur_g)
                if gi >= 0:
                    cb.setCurrentIndex(gi)
                cb.currentIndexChanged.connect(lambda _idx, box=cb, cid=c.get("id"): self._update_course(cid, grade=box.currentData()))
                self.tbl.setCellWidget(r, 2, cb)

                summ = academics.course_summary(c)
                pts_txt = f"{summ['bobot_x_sks']}" if summ["bobot_x_sks"] is not None else "-"
                it3 = QTableWidgetItem(pts_txt)
                it3.setTextAlignment(Qt.AlignCenter)
                self.tbl.setItem(r, 3, it3)

        h_tbl = max(270, min(430, 44 + max(5, min(len(courses), 9)) * 42 + 18))
        self.tbl.setMinimumHeight(h_tbl)

        self.lbl_hist_empty.setVisible(len(hist) == 0)
        self.tbl_hist.setRowCount(len(hist))
        for idx, h in enumerate(hist):
            term = str(h.get("term") or "-")
            h_sks = int(h.get("sks") or 0)
            h_pts = float(h.get("points") or 0.0)
            h_ips = float(h["ips"]) if h.get("ips") is not None else (round(h_pts / h_sks, 2) if h_sks > 0 else 0.0)

            it_t = QTableWidgetItem(term)
            it_t.setToolTip(term)
            self.tbl_hist.setItem(idx, 0, it_t)

            it_s = QTableWidgetItem(str(h_sks))
            it_s.setTextAlignment(Qt.AlignCenter)
            self.tbl_hist.setItem(idx, 1, it_s)

            it_i = QTableWidgetItem(f"{h_ips:.2f}")
            it_i.setTextAlignment(Qt.AlignCenter)
            self.tbl_hist.setItem(idx, 2, it_i)

            it_m = QTableWidgetItem(f"{h_pts:.2f}")
            it_m.setTextAlignment(Qt.AlignCenter)
            self.tbl_hist.setItem(idx, 3, it_m)

            cell_box = QWidget()
            cell_box.setObjectName("TblCellBox")
            cell_box.setStyleSheet("QWidget#TblCellBox{background:transparent;}")
            cell_lay = QHBoxLayout(cell_box)
            cell_lay.setContentsMargins(2, 0, 2, 0)
            cell_lay.setAlignment(Qt.AlignCenter)
            btn = QPushButton("Hapus")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFixedHeight(26)
            btn.setStyleSheet("padding:2px 10px;")
            btn.clicked.connect(lambda _=False, i=idx: self._remove_history(i))
            cell_lay.addWidget(btn)
            self.tbl_hist.setCellWidget(idx, 4, cell_box)

        h_hist = max(160, min(280, 44 + max(2, min(len(hist), 6)) * 40 + 14))
        self.tbl_hist.setMinimumHeight(h_hist)

    def _update_course(self, cid: str, sks: int = None, grade: str = None) -> None:
        st = self.get_store()
        updated_idx = -1
        updated_course = None
        for idx, c in enumerate(st.get("courses") or []):
            if c.get("id") == cid:
                if sks is not None:
                    c["sks"] = sks
                if grade is not None:
                    c["grade"] = grade
                updated_idx = idx
                updated_course = c
                break
        self.save_store(st)
        if updated_course is not None and 0 <= updated_idx < self.tbl.rowCount():
            summ = academics.course_summary(updated_course)
            pts_txt = f"{summ['bobot_x_sks']}" if summ["bobot_x_sks"] is not None else "-"
            item3 = self.tbl.item(updated_idx, 3)
            if item3 is None:
                it3 = QTableWidgetItem(pts_txt)
                it3.setTextAlignment(Qt.AlignCenter)
                self.tbl.setItem(updated_idx, 3, it3)
            else:
                item3.setText(pts_txt)
        self._refresh_summary_cards(st)
        self._emit_timer.start(250)
