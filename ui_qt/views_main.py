"""4 tab utama dashboard UPI-Hub (Tugas, Materi, Absensi dengan SPOT lock, Projector IPK)."""
import secrets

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
from ui_qt.widgets import SectionCard, StatCard, make_badge


def _clear_layout(lay) -> None:
    while lay.count():
        it = lay.takeAt(0)
        w = it.widget()
        if w is not None:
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

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        bar = QHBoxLayout()
        self.search_inp = QLineEdit()
        self.search_inp.setPlaceholderText("Cari judul tugas atau mata kuliah...")
        self.search_inp.textChanged.connect(self.refresh)
        bar.addWidget(self.search_inp, 1)

        self.filter_btns = {}
        for key, label in (("open", "Belum"), ("all", "Semua"), ("done", "Selesai")):
            b = QPushButton(label)
            b.setObjectName("ChipBtn")
            b.setProperty("active", key == self.filter_mode)
            b.clicked.connect(lambda _=False, k=key: self._set_filter(k))
            self.filter_btns[key] = b
            bar.addWidget(b)

        self.btn_toggle_manual = QPushButton("+ Tugas Manual")
        self.btn_toggle_manual.setObjectName("PrimaryBtn")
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
        self.inp_m_judul.setPlaceholderText("Judul tugas manual...")
        self.cb_m_course = QComboBox()
        self.cb_m_course.setMinimumWidth(180)
        mf_r1.addWidget(self.inp_m_judul, 1)
        mf_r1.addWidget(self.cb_m_course)
        mf_lay.addLayout(mf_r1)

        mf_r2 = QHBoxLayout()
        mf_r2.addWidget(QLabel("Tenggat:"))
        self.dt_m_deadline = QDateTimeEdit(QDateTime.currentDateTime().addDays(3))
        self.dt_m_deadline.setCalendarPopup(True)
        self.dt_m_deadline.setDisplayFormat("dd-MM-yyyy HH:mm")
        self.sp_m_est = QSpinBox()
        self.sp_m_est.setRange(1, 40)
        self.sp_m_est.setValue(2)
        self.sp_m_est.setPrefix("Est ")
        self.sp_m_est.setSuffix(" jam")
        btn_m_save = QPushButton("Simpan Tugas")
        btn_m_save.setObjectName("PrimaryBtn")
        btn_m_save.clicked.connect(self._add_manual_task)
        btn_m_close = QPushButton("Tutup")
        btn_m_close.clicked.connect(lambda: self.manual_form.setVisible(False))
        mf_r2.addWidget(self.dt_m_deadline)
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

    def _add_manual_task(self) -> None:
        judul = self.inp_m_judul.text().strip()
        if not judul:
            QMessageBox.information(self, "UPI-Hub", "Isi judul tugas terlebih dahulu.")
            return
        course_name = self.cb_m_course.currentText().strip() or "Umum"
        dt = self.dt_m_deadline.dateTime()
        st = self.get_store()
        st.setdefault("tugas", []).append({
            "id": f"man_{secrets.token_hex(4)}",
            "judul": judul,
            "course": course_name,
            "pertemuan": "Manual",
            "tenggat": dt.toString("dd-MM-yyyy HH:mm"),
            "deadline_ts": int(dt.toSecsSinceEpoch()),
            "est_hours": self.sp_m_est.value(),
            "done": False,
            "status": "belum",
            "source": "manual",
            "url": "",
        })
        self.inp_m_judul.clear()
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
            if q and q not in (t.get("judul", "") + " " + t.get("course", "")).lower():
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
            sub.setStyleSheet(f"font-size:12px;color:{TEXT_SOFT};")
            info.addWidget(title)
            info.addWidget(sub)
            row.addLayout(info, 1)

            row.addWidget(make_badge("Selesai" if done else "Aktif", "ok" if done else "blue"))
            if t.get("source") == "manual":
                row.addWidget(make_badge("Manual", "muted"))
                btn_del = QPushButton("Hapus")
                btn_del.clicked.connect(lambda _=False, tid=t.get("id"): self._delete_manual_task(tid))
                row.addWidget(btn_del)
            if t.get("url"):
                btn_spot = QPushButton("Buka di SPOT")
                btn_spot.setObjectName("BlueBtn")
                btn_spot.clicked.connect(lambda _=False, u=t["url"]: self.openInSpot.emit(u))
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

    def __init__(self, get_store, parent=None):
        super().__init__(parent)
        self.get_store = get_store

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        bar = QHBoxLayout()
        self.search_inp = QLineEdit()
        self.search_inp.setPlaceholderText("Cari materi kuliah...")
        self.search_inp.textChanged.connect(self.refresh)
        bar.addWidget(self.search_inp, 1)

        self.course_cb = QComboBox()
        self.course_cb.setMinimumWidth(220)
        self.course_cb.currentIndexChanged.connect(self.refresh)
        bar.addWidget(self.course_cb)
        lay.addLayout(bar)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.list_host = QWidget()
        self.list_lay = QVBoxLayout(self.list_host)
        self.list_lay.setContentsMargins(0, 0, 6, 0)
        self.list_lay.setSpacing(8)
        self.scroll.setWidget(self.list_host)
        lay.addWidget(self.scroll, 1)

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
        q = self.search_inp.text().strip().lower()
        sel = self.course_cb.currentData() or "ALL"

        shown = 0
        for m in materi:
            if sel != "ALL" and m.get("course") != sel:
                continue
            blob = f"{m.get('judul', '')} {m.get('course', '')} {m.get('deskripsi', '')}".lower()
            if q and q not in blob:
                continue
            shown += 1

            card = QFrame()
            card.setObjectName("RowItem")
            row = QHBoxLayout(card)
            row.setContentsMargins(12, 10, 12, 10)
            row.setSpacing(10)

            info = QVBoxLayout()
            info.setSpacing(2)
            t = QLabel(m.get("judul") or "(Materi)")
            t.setStyleSheet(f"font-weight:700;color:{TEXT};")
            t.setWordWrap(True)
            s = QLabel(f"{m.get('course', '-')} · {m.get('pertemuan') or '-'}")
            s.setStyleSheet(f"font-size:12px;color:{TEXT_SOFT};")
            info.addWidget(t)
            info.addWidget(s)
            if m.get("deskripsi") and m.get("deskripsi", "").strip().lower() != m.get("judul", "").strip().lower():
                d = QLabel(m["deskripsi"][:180] + ("..." if len(m["deskripsi"]) > 180 else ""))
                d.setStyleSheet(f"font-size:12px;color:{MUTED};")
                d.setWordWrap(True)
                info.addWidget(d)
            row.addLayout(info, 1)

            if m.get("url"):
                btn = QPushButton("Buka di SPOT")
                btn.setObjectName("BlueBtn")
                btn.clicked.connect(lambda _=False, u=m["url"]: self.openInSpot.emit(u))
                row.addWidget(btn)
            self.list_lay.addWidget(card)

        if shown == 0:
            empty = QLabel("Belum ada materi tersimpan. Lakukan Sinkron SPOT untuk menarik materi kuliah.")
            empty.setStyleSheet(f"color:{MUTED};padding:20px;")
            empty.setAlignment(Qt.AlignCenter)
            self.list_lay.addWidget(empty)
        self.list_lay.addStretch()


class AbsensiView(QWidget):
    dataChanged = Signal()

    CYCLE = ["", "h", "s", "i", "a"]
    LABEL_MAP = {"": "-", "h": "H", "s": "S", "i": "I", "a": "A"}
    STYLE_MAP = {
        "": f"background:{SURFACE_ALT};color:{MUTED};border:1px solid {BORDER};",
        "h": f"background:{SUCCESS_BG};color:{SUCCESS};border:1px solid {SUCCESS_BORDER};font-weight:700;",
        "s": f"background:#EFF6FF;color:#1D4ED8;border:1px solid #BFDBFE;font-weight:700;",
        "i": f"background:{WARNING_BG};color:{WARNING};border:1px solid {WARNING_BORDER};font-weight:700;",
        "a": f"background:{DANGER_BG};color:{DANGER};border:1px solid {DANGER_BORDER};font-weight:700;",
    }

    def __init__(self, get_store, save_store, parent=None):
        super().__init__(parent)
        self.get_store = get_store
        self.save_store = save_store

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        add_card = SectionCard(
            "Tambah Mata Kuliah Manual",
            "Pertemuan yang sudah terisi resmi di SPOT (H/S/I/A) dikunci otomatis. Slot yang masih kosong dapat diklik untuk mencatat H → S → I → A → Kosong.",
        )
        form = QHBoxLayout()
        self.inp_name = QLineEdit()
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
            tone = "bad" if summ["danger"] else ("warn" if summ["warn"] else "ok")
            pct_txt = f"{pct}%" if pct is not None else "Belum ada"

            card = QFrame()
            card.setObjectName("Card")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(14, 12, 14, 12)
            cl.setSpacing(8)

            hdr = QHBoxLayout()
            title = QLabel(f"{c.get('nama', '-')}  ({c.get('sks', 0)} SKS)")
            title.setStyleSheet(f"font-size:14px;font-weight:700;color:{TEXT};")
            hdr.addWidget(title)
            hdr.addStretch()
            hdr.addWidget(make_badge(f"Hadir: {pct_txt}", tone))
            if summ["max_alpha_left"] is not None:
                hdr.addWidget(make_badge(f"Sisa jatah alpa: {summ['max_alpha_left']}x", "muted"))

            if c.get("spot_meetings"):
                btn_sync_reset = QPushButton("Sesuai Scan SPOT")
                btn_sync_reset.clicked.connect(lambda _=False, cid=c.get("id"): self._reset_to_spot(cid))
                hdr.addWidget(btn_sync_reset)

            btn_del = QPushButton("Hapus")
            btn_del.clicked.connect(lambda _=False, cid=c.get("id"), nm=c.get("nama", "-"): self._remove_course(cid, nm))
            hdr.addWidget(btn_del)
            cl.addLayout(hdr)

            info = QLabel(
                f"Terlaksana: {summ['held']}/{summ['planned']} · Hadir {summ['hadir']} · "
                f"Sakit {summ['sakit']} · Izin {summ['izin']} · Alpa {summ['alpa']} · Min {summ['min_pct']}%"
            )
            info.setStyleSheet(f"font-size:12px;color:{TEXT_SOFT};")
            cl.addWidget(info)

            grid_row = QGridLayout()
            grid_row.setHorizontalSpacing(6)
            grid_row.setVerticalSpacing(6)
            cols_per_row = 8
            planned = max(16, int(c.get("planned") or 16))
            meetings = list(c.get("meetings") or [])
            spot_snap = list(c.get("spot_meetings") or [])
            while len(meetings) < planned:
                meetings.append("")

            for idx in range(planned):
                val = str(meetings[idx] or "").lower()
                spot_val = str(spot_snap[idx] or "").lower() if idx < len(spot_snap) else ""
                locked = spot_val in ("h", "s", "i", "a")
                lbl = self.LABEL_MAP.get(val, "-")
                btn = QPushButton(f"{idx+1}\n{lbl}" + (" 🔒" if locked else ""))
                btn.setFixedSize(48, 42)
                btn.setStyleSheet(
                    self.STYLE_MAP.get(val, self.STYLE_MAP[""])
                    + "border-radius:6px;font-size:10px;padding:2px;"
                )
                if locked:
                    btn.setEnabled(False)
                    btn.setToolTip("Pertemuan ini sudah terisi resmi dari SPOT dan terkunci.")
                else:
                    btn.setToolTip("Klik untuk ubah status pertemuan (H / S / I / A / Kosong)")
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
        spot_snap = course.get("spot_meetings") or []
        if idx < len(spot_snap) and str(spot_snap[idx] or "").lower() in ("h", "s", "i", "a"):
            return
        nxt = self.CYCLE[(self.CYCLE.index(cur) + 1) % len(self.CYCLE)] if cur in self.CYCLE else "h"
        meetings = course.setdefault("meetings", [])
        while len(meetings) <= idx:
            meetings.append("")
        meetings[idx] = nxt
        course["manual_attendance"] = True
        self.save_store(st)
        self.dataChanged.emit()

    def _reset_to_spot(self, cid: str) -> None:
        st = self.get_store()
        for c in st.get("courses") or []:
            if c.get("id") == cid and c.get("spot_meetings"):
                c["meetings"] = list(c["spot_meetings"])
                c["planned"] = int(c.get("spot_planned") or len(c["meetings"]) or 16)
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
        self._course_row_ids: list[str] = []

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
        for g in config.GRADE_ORDER:
            self.cb_scenario.addItem(g, g)
        self.cb_scenario.setCurrentText("B")
        self.cb_scenario.currentIndexChanged.connect(self._refresh_target_and_proj)
        t_row.addWidget(self.cb_scenario)
        btn_save_t = QPushButton("Simpan Target")
        btn_save_t.setObjectName("PrimaryBtn")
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
        self.tbl.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl.setHorizontalHeaderLabels(["Mata Kuliah", "SKS", "Nilai (A..E / Kosong)", "Poin"])
        self.tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tbl.setMinimumHeight(230)
        tbl_card.main_layout.addWidget(self.tbl)
        self.lay.addWidget(tbl_card)

        # History card
        hist_card = SectionCard("Riwayat Semester Lampau", "Masukkan SKS dan IPS semester lampau — total mutu dihitung otomatis.")
        h_form = QHBoxLayout()
        self.h_term = QLineEdit()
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
        btn_h_add.clicked.connect(self._add_history)
        h_form.addWidget(self.h_term, 1)
        h_form.addWidget(self.h_sks)
        h_form.addWidget(self.h_ips)
        h_form.addWidget(self.lbl_h_mutu)
        h_form.addWidget(btn_h_add)
        hist_card.main_layout.addLayout(h_form)
        self.hist_list_lay = QVBoxLayout()
        hist_card.main_layout.addLayout(self.hist_list_lay)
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

    def refresh(self) -> None:
        st = self.get_store()
        courses = st.get("courses") or []
        prof = st.get("profile") or {}
        hist = prof.get("history") or []
        target = float(prof.get("target_ipk") or 3.50)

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
                    self.tbl.setItem(r, 0, QTableWidgetItem(nm))
                elif item0.text() != nm:
                    item0.setText(nm)

                sp = self.tbl.cellWidget(r, 1)
                if isinstance(sp, QSpinBox) and not sp.hasFocus():
                    want_sks = int(c.get("sks") or 2)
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
                    self.tbl.setItem(r, 3, QTableWidgetItem(pts_txt))
                elif item3.text() != pts_txt:
                    item3.setText(pts_txt)
        else:
            self._course_row_ids = new_ids
            self.tbl.setRowCount(len(courses))
            for r, c in enumerate(courses):
                self.tbl.setItem(r, 0, QTableWidgetItem(c.get("nama", "-")))

                sp = QSpinBox()
                sp.setRange(1, 6)
                sp.setValue(int(c.get("sks") or 2))
                sp.valueChanged.connect(lambda val, cid=c.get("id"): self._update_course(cid, sks=val))
                self.tbl.setCellWidget(r, 1, sp)

                cb = QComboBox()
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
                self.tbl.setItem(r, 3, QTableWidgetItem(pts_txt))

        _clear_layout(self.hist_list_lay)
        for idx, h in enumerate(hist):
            row = QHBoxLayout()
            h_sks = int(h.get("sks") or 0)
            h_pts = float(h.get("points") or 0.0)
            h_ips = float(h["ips"]) if h.get("ips") is not None else (round(h_pts / h_sks, 2) if h_sks > 0 else 0.0)
            lbl = QLabel(f"{h.get('term', '-')} · {h_sks} SKS · IPS {h_ips:.2f} · Mutu {h_pts:.2f}")
            btn = QPushButton("Hapus")
            btn.clicked.connect(lambda _=False, i=idx: self._remove_history(i))
            row.addWidget(lbl, 1)
            row.addWidget(btn)
            self.hist_list_lay.addLayout(row)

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
                self.tbl.setItem(updated_idx, 3, QTableWidgetItem(pts_txt))
            else:
                item3.setText(pts_txt)
        self._refresh_summary_cards(st)
        QTimer.singleShot(0, self.dataChanged.emit)
