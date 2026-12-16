"""3 tab analitik C++17 Core Engine (Radar Akademik + Jadwal, Knowledge Graph, Optimizer & UAS)."""
from datetime import datetime
import math
import secrets

from PySide6.QtCore import QTime, QTimer, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

import siak_parse
from ui_qt.theme import BORDER, BRAND, DANGER, HERO_BLUE, MUTED, SUCCESS, SURFACE, SURFACE_ALT, TEXT, TEXT_SOFT, WARNING
from ui_qt.widgets import (
    KnowledgeGraphCanvas,
    SectionCard,
    StatCard,
    make_badge,
)

DAYS_7 = ("Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu")
_CUSTOM_COURSE_KEY = "__CUSTOM_COURSE__"


def _parse_hhmm_minutes(val: str):
    parts = str(val or "").strip().replace(".", ":").split(":")
    if len(parts) != 2:
        return None
    try:
        h, m = int(parts[0]), int(parts[1])
    except ValueError:
        return None
    if not (0 <= h <= 23 and 0 <= m <= 59):
        return None
    return h * 60 + m


def _parse_rec_slot(slot_str: str) -> tuple:
    raw = str(slot_str or "").strip()
    if "-" in raw:
        a, b = [x.strip() for x in raw.split("-", 1)]
        ma, mb = _parse_hhmm_minutes(a), _parse_hhmm_minutes(b)
        if ma is not None and mb is not None and mb > ma:
            return f"{ma // 60:02d}:{ma % 60:02d}", f"{mb // 60:02d}:{mb % 60:02d}"
    m0 = _parse_hhmm_minutes(raw)
    if m0 is None:
        return "19:00", "20:30"
    m1 = min(23 * 60 + 30, m0 + 90)
    return f"{m0 // 60:02d}:{m0 % 60:02d}", f"{m1 // 60:02d}:{m1 % 60:02d}"


def _has_lecture_conflict(day: str, start: str, end: str, lectures: list) -> bool:
    d_low = str(day or "").strip().lower()
    s1 = _parse_hhmm_minutes(start)
    e1 = _parse_hhmm_minutes(end)
    if not d_low or s1 is None or e1 is None or e1 <= s1:
        return False
    for lec in lectures or []:
        if str(lec.get("day") or "").strip().lower() != d_low:
            continue
        s2 = _parse_hhmm_minutes(lec.get("start") or "")
        e2 = _parse_hhmm_minutes(lec.get("end") or "")
        if s2 is not None and e2 is not None and s1 < e2 and s2 < e1:
            return True
    return False


def _elide_text(text: str, max_chars: int = 96) -> str:
    s = str(text or "").strip()
    if len(s) > max_chars:
        return s[: max_chars - 1].rstrip() + "…"
    return s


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


class RadarView(QWidget):
    requestSiakSync = Signal()
    requestRefreshEngine = Signal()
    dataChanged = Signal()

    def __init__(self, get_store, save_store, on_load_demo=None, parent=None):
        super().__init__(parent)
        self.get_store = get_store
        self.save_store = save_store
        self.on_load_demo = on_load_demo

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

        # Panduan Cepat 3 Langkah (hanya muncul saat store kosong)
        self.guide_card = SectionCard(
            "Panduan Cepat Memulai UPI-Hub",
            "Data akademik lokal Anda masih kosong. Ikuti 3 langkah singkat berikut atau muat data demo.",
        )
        steps = QLabel(
            "1. Buka tab Akun untuk menyimpan kredensial SSO UPI (opsional, terenkripsi DPAPI).\n"
            "2. Login di tab SPOT lalu klik Sinkron SPOT, kemudian atur Jadwal Kuliah & Jadwal Belajar di bawah.\n"
            "3. Ingin langsung mencoba semua fitur analitik? Klik tombol Muat Data Demo di bawah."
        )
        steps.setWordWrap(True)
        steps.setStyleSheet(f"font-size:12px;color:{TEXT_SOFT};")
        self.guide_card.main_layout.addWidget(steps)
        g_btn_row = QHBoxLayout()
        self.btn_load_demo = QPushButton("Muat Data Demo")
        self.btn_load_demo.setObjectName("PrimaryBtn")
        self.btn_load_demo.setCursor(Qt.PointingHandCursor)
        self.btn_load_demo.clicked.connect(self._trigger_load_demo)
        g_btn_row.addWidget(self.btn_load_demo)
        g_btn_row.addStretch()
        self.guide_card.main_layout.addLayout(g_btn_row)
        self.guide_card.setVisible(False)
        self.lay.addWidget(self.guide_card)

        # Jadwal Kuliah Hari Ini / Kelas Berikutnya
        self.today_card = SectionCard("Jadwal Kuliah Hari Ini")
        self.lbl_today_sub = QLabel("")
        self.lbl_today_sub.setStyleSheet(f"font-size:12px;color:{MUTED};font-weight:600;")
        self.today_card.header_layout.addWidget(self.lbl_today_sub)
        self.today_list_lay = QVBoxLayout()
        self.today_card.main_layout.addLayout(self.today_list_lay)
        self.lay.addWidget(self.today_card)

        # Top Ringkasan Semester
        self.summary_card = SectionCard("Ringkasan Semester")
        btn_re = QPushButton("Perbarui Analisis")
        btn_re.setCursor(Qt.PointingHandCursor)
        btn_re.clicked.connect(self.requestRefreshEngine.emit)
        self.summary_card.header_layout.addWidget(btn_re)

        self.sum_row = QHBoxLayout()
        self.s_courses = StatCard("Mata Kuliah", "0")
        self.s_sks = StatCard("Total SKS", "0")
        self.s_materi = StatCard("Arsip Materi", "0")
        self.s_att = StatCard("Kehadiran", "-", accent=SUCCESS)
        self.s_alpa = StatCard("Tidak Hadir", "0x", accent=WARNING)
        for c in (self.s_courses, self.s_sks, self.s_materi, self.s_att, self.s_alpa):
            self.sum_row.addWidget(c)
        self.summary_card.main_layout.addLayout(self.sum_row)
        self.lay.addWidget(self.summary_card)

        # Row 2: Estimasi Peluang Lulus + Prioritas Tugas
        row2 = QHBoxLayout()
        row2.setSpacing(12)

        self.pass_card = SectionCard("Estimasi Peluang Lulus")
        self.lbl_overall_pass = QLabel("Peluang Lulus Semua Matkul: -")
        self.lbl_overall_pass.setStyleSheet(f"font-size:14px;font-weight:700;color:{MUTED};")
        self.pass_card.main_layout.addWidget(self.lbl_overall_pass)
        self.pass_list_lay = QVBoxLayout()
        self.pass_card.main_layout.addLayout(self.pass_list_lay)
        self.pass_card.main_layout.addStretch()

        self.prio_card = SectionCard("Prioritas Tugas")
        self.prio_list_lay = QVBoxLayout()
        self.prio_card.main_layout.addLayout(self.prio_list_lay)
        self.prio_card.main_layout.addStretch()

        row2.addWidget(self.pass_card, 1)
        row2.addWidget(self.prio_card, 1)
        self.lay.addLayout(row2)

        # Row 3: Jadwal Kuliah (dropdown matkul SPOT + custom) + Jadwal Belajar (mandiri + rekomendasi C++)
        self._last_study_recs = []
        row3 = QHBoxLayout()
        row3.setSpacing(12)

        self.sched_card = SectionCard(
            "Jadwal Kuliah",
            "Pilih mata kuliah dari daftar SPOT (atau ketik manual), lalu atur hari, jam, dan ruang kuliah.",
        )

        form_r1 = QHBoxLayout()
        form_r1.setSpacing(6)
        self.sch_course_cb = QComboBox()
        self.sch_course_cb.setCursor(Qt.PointingHandCursor)
        self.sch_course_cb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.sch_course_cb.setMinimumContentsLength(16)
        self.sch_course_cb.currentIndexChanged.connect(
            lambda _=0: self._toggle_custom_course_input(self.sch_course_cb, self.sch_course)
        )
        self.sch_room = QLineEdit()
        self.sch_room.setCursor(Qt.IBeamCursor)
        self.sch_room.setPlaceholderText("Ruang (opsional)")
        self.sch_room.setMinimumWidth(135)
        self.sch_room.setMaximumWidth(185)
        form_r1.addWidget(self.sch_course_cb, 2)
        form_r1.addWidget(self.sch_room, 1)
        self.sched_card.main_layout.addLayout(form_r1)

        self.sch_course = QLineEdit()
        self.sch_course.setCursor(Qt.IBeamCursor)
        self.sch_course.setPlaceholderText("Ketik nama mata kuliah lain...")
        self.sch_course.setVisible(False)
        self.sched_card.main_layout.addWidget(self.sch_course)

        form_r2 = QHBoxLayout()
        form_r2.setSpacing(6)
        self.sch_day = QComboBox()
        self.sch_day.setCursor(Qt.PointingHandCursor)
        for d in DAYS_7:
            self.sch_day.addItem(d)
        self.sch_start = QTimeEdit(QTime(8, 0))
        self.sch_start.setDisplayFormat("HH:mm")
        self.sch_end = QTimeEdit(QTime(10, 0))
        self.sch_end.setDisplayFormat("HH:mm")
        btn_sch_add = QPushButton("Tambah")
        btn_sch_add.setObjectName("PrimaryBtn")
        btn_sch_add.setCursor(Qt.PointingHandCursor)
        btn_sch_add.clicked.connect(self._add_schedule)
        form_r2.addWidget(self.sch_day)
        form_r2.addWidget(self.sch_start)
        lbl_sd = QLabel("–")
        lbl_sd.setStyleSheet(f"color:{MUTED};font-weight:700;")
        form_r2.addWidget(lbl_sd)
        form_r2.addWidget(self.sch_end)
        form_r2.addStretch()
        form_r2.addWidget(btn_sch_add)
        self.sched_card.main_layout.addLayout(form_r2)

        self.sched_list_lay = QVBoxLayout()
        self.sched_card.main_layout.addLayout(self.sched_list_lay)
        self.sched_card.main_layout.addStretch()

        self.study_card = SectionCard(
            "Jadwal Belajar",
            "Atur jadwal belajar mandiri Anda per hari & jam, atau pilih dari rekomendasi anti-bentrok di bawah.",
        )

        self.st_course_cb = QComboBox()
        self.st_course_cb.setCursor(Qt.PointingHandCursor)
        self.st_course_cb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.st_course_cb.setMinimumContentsLength(16)
        self.st_course_cb.currentIndexChanged.connect(
            lambda _=0: self._toggle_custom_course_input(self.st_course_cb, self.st_course)
        )
        self.study_card.main_layout.addWidget(self.st_course_cb)

        self.st_course = QLineEdit()
        self.st_course.setCursor(Qt.IBeamCursor)
        self.st_course.setPlaceholderText("Ketik nama mata kuliah / topik belajar...")
        self.st_course.setVisible(False)
        self.study_card.main_layout.addWidget(self.st_course)

        st_r2 = QHBoxLayout()
        st_r2.setSpacing(6)
        self.st_day = QComboBox()
        self.st_day.setCursor(Qt.PointingHandCursor)
        for d in DAYS_7:
            self.st_day.addItem(d)
        self.st_start = QTimeEdit(QTime(19, 0))
        self.st_start.setDisplayFormat("HH:mm")
        self.st_end = QTimeEdit(QTime(20, 30))
        self.st_end.setDisplayFormat("HH:mm")
        btn_st_add = QPushButton("Tambah")
        btn_st_add.setObjectName("PrimaryBtn")
        btn_st_add.setCursor(Qt.PointingHandCursor)
        btn_st_add.clicked.connect(self._add_study_schedule)
        st_r2.addWidget(self.st_day)
        st_r2.addWidget(self.st_start)
        lbl_st_sd = QLabel("–")
        lbl_st_sd.setStyleSheet(f"color:{MUTED};font-weight:700;")
        st_r2.addWidget(lbl_st_sd)
        st_r2.addWidget(self.st_end)
        st_r2.addStretch()
        st_r2.addWidget(btn_st_add)
        self.study_card.main_layout.addLayout(st_r2)

        self.study_user_lay = QVBoxLayout()
        self.study_card.main_layout.addLayout(self.study_user_lay)

        rec_div = QFrame()
        rec_div.setFrameShape(QFrame.HLine)
        rec_div.setStyleSheet(f"color:{BORDER};background:{BORDER};max-height:1px;margin-top:6px;")
        self.study_card.main_layout.addWidget(rec_div)

        rec_hdr = QLabel("Rekomendasi Slot Anti-Bentrok (Otomatis)")
        rec_hdr.setStyleSheet(f"font-size:12px;font-weight:700;color:{TEXT_SOFT};margin-top:4px;")
        self.study_card.main_layout.addWidget(rec_hdr)

        self.study_list_lay = QVBoxLayout()
        self.study_card.main_layout.addLayout(self.study_list_lay)
        self.study_card.main_layout.addStretch()

        row3.addWidget(self.sched_card, 1)
        row3.addWidget(self.study_card, 1)
        self.lay.addLayout(row3)
        self.lay.addStretch()

        self._clock_timer = QTimer(self)
        self._clock_timer.setInterval(60 * 1000)
        self._clock_timer.timeout.connect(self.refresh_today_schedule)
        self._clock_timer.start()

    def shutdown(self) -> None:
        if getattr(self, "_clock_timer", None) is not None:
            self._clock_timer.stop()

    def _trigger_load_demo(self) -> None:
        if callable(self.on_load_demo):
            self.on_load_demo()

    def _toggle_custom_course_input(self, cb: QComboBox, inp: QLineEdit) -> None:
        is_custom = cb.currentData() == _CUSTOM_COURSE_KEY
        inp.setVisible(is_custom)
        if is_custom and cb.hasFocus():
            inp.setFocus()

    def _populate_course_picker(self, cb: QComboBox, inp: QLineEdit, courses: list) -> None:
        names = []
        seen = set()
        for c in courses or []:
            nm = str(c.get("nama") or "").strip()
            if nm and nm.lower() not in seen:
                seen.add(nm.lower())
                names.append(nm)

        prev_data = cb.currentData()
        was_custom = prev_data == _CUSTOM_COURSE_KEY and bool(inp.text().strip())

        cb.blockSignals(True)
        cb.clear()
        for nm in names:
            cb.addItem(nm, nm)
        cb.addItem("+ Ketik mata kuliah lain...", _CUSTOM_COURSE_KEY)

        if not names or was_custom:
            cb.setCurrentIndex(cb.count() - 1)
        elif prev_data in names:
            cb.setCurrentIndex(cb.findData(prev_data))
        else:
            cb.setCurrentIndex(0)
        cb.blockSignals(False)
        self._toggle_custom_course_input(cb, inp)

    def _resolve_course_picker(self, cb: QComboBox, inp: QLineEdit) -> str:
        if cb.currentData() == _CUSTOM_COURSE_KEY:
            return inp.text().strip()
        return str(cb.currentData() or "").strip()

    def _add_schedule(self) -> None:
        course = self._resolve_course_picker(self.sch_course_cb, self.sch_course)
        if not course:
            QMessageBox.information(self, "UPI-Hub", "Pilih atau ketik nama mata kuliah terlebih dahulu.")
            return
        if self.sch_end.time() <= self.sch_start.time():
            QMessageBox.information(self, "UPI-Hub", "Jam selesai harus lebih besar dari jam mulai.")
            return
        st = self.get_store()
        st.setdefault("schedule", []).append({
            "id": f"sch_{secrets.token_hex(4)}",
            "day": self.sch_day.currentText(),
            "start": self.sch_start.time().toString("HH:mm"),
            "end": self.sch_end.time().toString("HH:mm"),
            "course": course,
            "room": self.sch_room.text().strip() or "-",
            "source": "manual",
        })
        if self.sch_course_cb.currentData() == _CUSTOM_COURSE_KEY:
            self.sch_course.clear()
        self.sch_room.clear()
        self.save_store(st)
        self.refresh_local()
        self.dataChanged.emit()
        self.requestRefreshEngine.emit()

    def _remove_schedule(self, sid: str) -> None:
        st = self.get_store()
        st["schedule"] = [x for x in (st.get("schedule") or []) if x.get("id") != sid]
        self.save_store(st)
        self.refresh_local()
        self.dataChanged.emit()
        self.requestRefreshEngine.emit()

    def _add_study_schedule(self) -> None:
        course = self._resolve_course_picker(self.st_course_cb, self.st_course)
        if not course:
            QMessageBox.information(self, "UPI-Hub", "Pilih atau ketik nama mata kuliah terlebih dahulu.")
            return
        if self.st_end.time() <= self.st_start.time():
            QMessageBox.information(self, "UPI-Hub", "Jam selesai harus lebih besar dari jam mulai.")
            return
        st = self.get_store()
        st.setdefault("study_schedule", []).append({
            "id": f"std_{secrets.token_hex(4)}",
            "day": self.st_day.currentText(),
            "start": self.st_start.time().toString("HH:mm"),
            "end": self.st_end.time().toString("HH:mm"),
            "course": course,
            "source": "manual",
        })
        if self.st_course_cb.currentData() == _CUSTOM_COURSE_KEY:
            self.st_course.clear()
        self.save_store(st)
        self.refresh_local()
        self.dataChanged.emit()
        self.requestRefreshEngine.emit()

    def _apply_study_recommendation(self, day: str, start: str, end: str, course: str) -> None:
        st = self.get_store()
        cur = st.setdefault("study_schedule", [])
        key = (day.lower(), start, course.lower())
        exists = any(
            (str(x.get("day") or "").lower(), str(x.get("start") or ""), str(x.get("course") or "").lower()) == key
            for x in cur
        )
        if exists:
            return
        cur.append({
            "id": f"std_{secrets.token_hex(4)}",
            "day": day,
            "start": start,
            "end": end,
            "course": course,
            "source": "rekomendasi",
        })
        self.save_store(st)
        self.refresh_local()
        self.dataChanged.emit()
        self.requestRefreshEngine.emit()

    def _remove_study_schedule(self, sid: str) -> None:
        st = self.get_store()
        st["study_schedule"] = [x for x in (st.get("study_schedule") or []) if x.get("id") != sid]
        self.save_store(st)
        self.refresh_local()
        self.dataChanged.emit()
        self.requestRefreshEngine.emit()

    def refresh_today_schedule(self, now: datetime = None) -> None:
        """Render widget Jadwal Kuliah Hari Ini / Kelas Berikutnya langsung dari store."""
        _clear_layout(self.today_list_lay)
        now = now or datetime.now()
        days = DAYS_7
        today_idx = now.weekday() % 7
        today_name = days[today_idx]
        cur_hhmm = now.strftime("%H:%M")
        self.lbl_today_sub.setText(f"{today_name} · {cur_hhmm}")

        st = self.get_store()
        sched_list = st.get("schedule") or []
        today_items = sorted(
            [x for x in sched_list if str(x.get("day") or "").strip().lower() == today_name.lower()],
            key=lambda x: x.get("start") or "",
        )

        if today_items:
            next_marked = False
            for it in today_items:
                start_s = str(it.get("start") or "")
                end_s = str(it.get("end") or "")
                if start_s and end_s and start_s <= cur_hhmm < end_s:
                    tag_txt, tag_tone, accent = "Sedang Berlangsung", "ok", SUCCESS
                elif start_s and start_s > cur_hhmm and not next_marked:
                    tag_txt, tag_tone, accent = "Kelas Berikutnya", "blue", HERO_BLUE
                    next_marked = True
                elif end_s and end_s <= cur_hhmm:
                    tag_txt, tag_tone, accent = "Selesai", "muted", BORDER
                else:
                    tag_txt, tag_tone, accent = "Terjadwal", "warn", WARNING

                fr = QFrame()
                fr.setObjectName("RowItem")
                fr.setStyleSheet(
                    f"QFrame#RowItem{{background:{SURFACE};border:1px solid {BORDER};"
                    f"border-left:4px solid {accent};border-radius:8px;}}"
                )
                rl = QHBoxLayout(fr)
                rl.setContentsMargins(10, 8, 10, 8)
                rl.addWidget(make_badge(f"{start_s}-{end_s}", "warn"))
                info = QVBoxLayout()
                info.setSpacing(1)
                nm_raw = str(it.get("course") or "-")
                nm = QLabel(_elide_text(nm_raw, 96))
                if len(nm_raw) > 96:
                    nm.setToolTip(nm_raw)
                nm.setMinimumWidth(0)
                nm.setStyleSheet(f"font-weight:700;color:{TEXT};")
                nm.setWordWrap(True)
                rm_raw = f"Ruang: {it.get('room') or '-'}"
                rm = QLabel(_elide_text(rm_raw, 96))
                if len(rm_raw) > 96:
                    rm.setToolTip(rm_raw)
                rm.setMinimumWidth(0)
                rm.setStyleSheet(f"font-size:11px;color:{MUTED};")
                rm.setWordWrap(True)
                info.addWidget(nm)
                info.addWidget(rm)
                rl.addLayout(info, 1)
                rl.addWidget(make_badge(tag_txt, tag_tone))
                self.today_list_lay.addWidget(fr)
            return

        if not sched_list:
            lbl = QLabel("Belum ada jadwal kuliah. Tambahkan jadwal kuliah Anda pada kartu Jadwal Kuliah di bawah.")
            lbl.setWordWrap(True)
            lbl.setStyleSheet(f"font-size:12px;color:{MUTED};")
            self.today_list_lay.addWidget(lbl)
            return

        # Cari kelas terdekat di hari berikutnya
        next_info = None
        for offset in range(1, 8):
            d_name = days[(today_idx + offset) % 7]
            d_items = sorted(
                [x for x in sched_list if str(x.get("day") or "").strip().lower() == d_name.lower()],
                key=lambda x: x.get("start") or "",
            )
            if d_items:
                nxt = d_items[0]
                next_info = f"Kelas berikutnya: {d_name} {nxt.get('start', '')}-{nxt.get('end', '')} · {nxt.get('course', '-')} ({nxt.get('room') or '-'})"
                break
        msg = f"Tidak ada jadwal kuliah hari ini ({today_name})." + (f" {next_info}" if next_info else "")
        lbl = QLabel(msg)
        lbl.setWordWrap(True)
        lbl.setStyleSheet(f"font-size:12px;color:{TEXT_SOFT};")
        self.today_list_lay.addWidget(lbl)

    def _render_schedule_list(self, st: dict) -> None:
        _clear_layout(self.sched_list_lay)
        sched_list = st.get("schedule") or []
        by_day = {d: [] for d in DAYS_7}
        day_lookup = {d.lower(): d for d in DAYS_7}
        for item in sched_list:
            d = day_lookup.get(str(item.get("day") or "").strip().lower(), "Senin")
            by_day[d].append(item)
        if not sched_list:
            lbl = QLabel("Belum ada jadwal kuliah. Pilih mata kuliah di atas lalu klik Tambah.")
            lbl.setWordWrap(True)
            lbl.setStyleSheet(f"font-size:12px;color:{MUTED};")
            self.sched_list_lay.addWidget(lbl)
        else:
            for d in DAYS_7:
                items = sorted(by_day[d], key=lambda x: x.get("start") or "")
                if not items:
                    continue
                dh = QLabel(d.upper())
                dh.setStyleSheet(f"font-size:11px;font-weight:700;color:{BRAND};margin-top:4px;")
                self.sched_list_lay.addWidget(dh)
                for it in items:
                    fr = QFrame()
                    fr.setObjectName("RowItem")
                    rl = QHBoxLayout(fr)
                    rl.setContentsMargins(10, 6, 10, 6)
                    tm = make_badge(f"{it.get('start', '')}-{it.get('end', '')}", "warn")
                    rl.addWidget(tm)
                    info = QVBoxLayout()
                    info.setSpacing(1)
                    nm_raw = str(it.get("course", "-"))
                    nm = QLabel(_elide_text(nm_raw, 96))
                    if len(nm_raw) > 96:
                        nm.setToolTip(nm_raw)
                    nm.setMinimumWidth(0)
                    nm.setStyleSheet(f"font-weight:700;color:{TEXT};")
                    nm.setWordWrap(True)
                    info.addWidget(nm)
                    if it.get("dosen"):
                        ds_raw = str(it["dosen"])
                        ds = QLabel(_elide_text(ds_raw, 96))
                        if len(ds_raw) > 96:
                            ds.setToolTip(ds_raw)
                        ds.setMinimumWidth(0)
                        ds.setStyleSheet(f"font-size:11px;color:{TEXT_SOFT};")
                        ds.setWordWrap(True)
                        info.addWidget(ds)
                    rm_raw = f"Ruang: {it.get('room') or '-'}" + (" · SIAK" if it.get("source") == "siak" else "")
                    rm = QLabel(_elide_text(rm_raw, 96))
                    if len(rm_raw) > 96:
                        rm.setToolTip(rm_raw)
                    rm.setMinimumWidth(0)
                    rm.setStyleSheet(f"font-size:11px;color:{MUTED};")
                    rm.setWordWrap(True)
                    info.addWidget(rm)
                    rl.addLayout(info, 1)
                    btn_x = QPushButton("×")
                    btn_x.setFixedSize(28, 28)
                    btn_x.setCursor(Qt.PointingHandCursor)
                    btn_x.setToolTip("Hapus jadwal")
                    btn_x.setStyleSheet("padding:2px;font-weight:700;")
                    btn_x.clicked.connect(lambda _=False, sid=it.get("id"): self._remove_schedule(sid))
                    rl.addWidget(btn_x)
                    self.sched_list_lay.addWidget(fr)

    def _render_study_user_list(self, st: dict) -> None:
        _clear_layout(self.study_user_lay)
        study_list = st.get("study_schedule") or []
        lectures = st.get("schedule") or []
        by_day = {d: [] for d in DAYS_7}
        day_lookup = {d.lower(): d for d in DAYS_7}
        for item in study_list:
            d = day_lookup.get(str(item.get("day") or "").strip().lower(), "Senin")
            by_day[d].append(item)
        if not study_list:
            lbl = QLabel("Belum ada jadwal belajar. Tambahkan jadwal Anda di atas atau pakai rekomendasi di bawah.")
            lbl.setWordWrap(True)
            lbl.setStyleSheet(f"font-size:12px;color:{MUTED};")
            self.study_user_lay.addWidget(lbl)
            return
        for d in DAYS_7:
            items = sorted(by_day[d], key=lambda x: x.get("start") or "")
            if not items:
                continue
            dh = QLabel(d.upper())
            dh.setStyleSheet(f"font-size:11px;font-weight:700;color:{HERO_BLUE};margin-top:4px;")
            self.study_user_lay.addWidget(dh)
            for it in items:
                fr = QFrame()
                fr.setObjectName("RowItem")
                rl = QHBoxLayout(fr)
                rl.setContentsMargins(10, 6, 10, 6)
                start_s = str(it.get("start") or "")
                end_s = str(it.get("end") or "")
                rl.addWidget(make_badge(f"{start_s}-{end_s}", "blue"))
                nm_raw = str(it.get("course") or "-")
                nm = QLabel(_elide_text(nm_raw, 80))
                if len(nm_raw) > 80:
                    nm.setToolTip(nm_raw)
                nm.setMinimumWidth(0)
                nm.setStyleSheet(f"font-weight:700;color:{TEXT};")
                nm.setWordWrap(True)
                rl.addWidget(nm, 1)
                if _has_lecture_conflict(d, start_s, end_s, lectures):
                    rl.addWidget(make_badge("Bentrok Kuliah", "bad"))
                btn_x = QPushButton("×")
                btn_x.setFixedSize(28, 28)
                btn_x.setCursor(Qt.PointingHandCursor)
                btn_x.setToolTip("Hapus jadwal belajar")
                btn_x.setStyleSheet("padding:2px;font-weight:700;")
                btn_x.clicked.connect(lambda _=False, sid=it.get("id"): self._remove_study_schedule(sid))
                rl.addWidget(btn_x)
                self.study_user_lay.addWidget(fr)

    def _render_study_recommendations(self, st: dict, study_recs: list) -> None:
        _clear_layout(self.study_list_lay)
        if not (st.get("schedule") or []):
            lbl = QLabel(
                "Isi Jadwal Kuliah di sebelah kiri terlebih dahulu agar rekomendasi jadwal belajar bisa menyesuaikan jam kosong Anda."
            )
            lbl.setWordWrap(True)
            lbl.setStyleSheet(f"font-size:12px;color:{MUTED};")
            self.study_list_lay.addWidget(lbl)
            return
        if not study_recs:
            lbl = QLabel(
                "Semua mata kuliah di Jadwal Kuliah sudah memiliki sesi di Jadwal Belajar Anda."
            )
            lbl.setWordWrap(True)
            lbl.setStyleSheet(f"font-size:12px;color:{SUCCESS};font-weight:600;")
            self.study_list_lay.addWidget(lbl)
            return
        existing = {
            (
                str(x.get("day") or "").strip().lower(),
                str(x.get("start") or "").strip(),
                str(x.get("course") or "").strip().lower(),
            )
            for x in (st.get("study_schedule") or [])
        }
        for s in study_recs:
            day_s = str(s.get("day") or "Senin")
            course_s = str(s.get("course") or "-")
            reason_s = str(s.get("reason") or "").strip()
            start_s, end_s = _parse_rec_slot(s.get("slot") or "")
            fr = QFrame()
            fr.setObjectName("RowItem")
            rl = QHBoxLayout(fr)
            rl.setContentsMargins(10, 6, 10, 6)
            info = QVBoxLayout()
            info.setSpacing(1)
            lbl_slot = QLabel(f"{day_s} · {start_s}-{end_s}")
            lbl_slot.setStyleSheet(f"font-weight:600;color:{TEXT};")
            lbl_slot.setMinimumWidth(0)
            lbl_slot.setWordWrap(True)
            info.addWidget(lbl_slot)
            if reason_s:
                lbl_rsn = QLabel(reason_s)
                lbl_rsn.setStyleSheet(f"font-size:11px;color:{MUTED};")
                lbl_rsn.setMinimumWidth(0)
                lbl_rsn.setWordWrap(True)
                info.addWidget(lbl_rsn)
            rl.addLayout(info, 1)
            rl.addWidget(make_badge(course_s, "blue", max_chars=28))
            already = (day_s.lower(), start_s, course_s.lower()) in existing
            btn_use = QPushButton("Terpasang" if already else "+ Pakai")
            btn_use.setCursor(Qt.PointingHandCursor)
            btn_use.setEnabled(not already)
            btn_use.setStyleSheet("padding:4px 10px;font-size:11px;")
            if not already:
                btn_use.clicked.connect(
                    lambda _=False, dd=day_s, stt=start_s, enn=end_s, cc=course_s: self._apply_study_recommendation(
                        dd, stt, enn, cc
                    )
                )
            rl.addWidget(btn_use)
            self.study_list_lay.addWidget(fr)

    def refresh_local(self) -> None:
        """Render bagian lokal RadarView (panduan kosong, jadwal hari ini, daftar jadwal kuliah & belajar)."""
        st = self.get_store()
        courses = st.get("courses") or []
        tugas = st.get("tugas") or []
        materi = st.get("materi") or []
        is_empty = (len(courses) == 0 and len(tugas) == 0 and len(materi) == 0)
        self.guide_card.setVisible(is_empty)
        self._populate_course_picker(self.sch_course_cb, self.sch_course, courses)
        self._populate_course_picker(self.st_course_cb, self.st_course, courses)
        self.refresh_today_schedule()
        self._render_schedule_list(st)
        self._render_study_user_list(st)
        self._render_study_recommendations(st, self._last_study_recs)
        if len(courses) == 0:
            self.s_courses.set_data("0")
            self.s_sks.set_data("0")
            self.s_materi.set_data(str(len(materi)))
            self.s_att.set_data("-")
            self.s_alpa.set_data("0x")
            self.lbl_overall_pass.setText("Peluang Lulus Semua Matkul: -")
            self.lbl_overall_pass.setStyleSheet(f"font-size:14px;font-weight:700;color:{MUTED};")

    def update_data(self, lab: dict) -> None:
        self.refresh_local()
        st = self.get_store()
        n_courses_local = len(st.get("courses") or [])
        w = (lab or {}).get("wrapped") or {}
        tot_courses = int(w.get("total_courses") or 0)
        self.s_courses.set_data(str(tot_courses))
        self.s_sks.set_data(str(w.get("total_sks") or 0))
        self.s_materi.set_data(str(w.get("total_materi") or 0))
        tot_held = w.get("tot_held")
        if tot_held is None:
            tot_held = sum(
                sum(1 for m in (c.get("meetings") or []) if str(m or "").strip().lower() in ("h", "a", "s", "i"))
                for c in (st.get("courses") or [])
            )
        if (tot_courses == 0 and n_courses_local == 0) or int(tot_held or 0) == 0:
            self.s_att.set_data("-")
        else:
            self.s_att.set_data(f"{w.get('attendance_pct', 100)}%")
        tot_abs = w.get("total_tidak_hadir")
        if tot_abs is None:
            tot_abs = w.get("total_alpa", 0)
        self.s_alpa.set_data(f"{tot_abs}x")

        dm = (lab or {}).get("doomsday") or {"overall_pass_pct": 100, "courses": []}
        dm_courses = dm.get("courses") or []
        if tot_courses == 0 and len(dm_courses) == 0:
            self.lbl_overall_pass.setText("Peluang Lulus Semua Matkul: -")
            self.lbl_overall_pass.setStyleSheet(f"font-size:14px;font-weight:700;color:{MUTED};")
        else:
            ov = dm.get("overall_pass_pct", 100)
            ov_col = SUCCESS if ov >= 85 else (WARNING if ov >= 70 else DANGER)
            self.lbl_overall_pass.setText(f"Peluang Lulus Semua Matkul: {ov}%")
            self.lbl_overall_pass.setStyleSheet(f"font-size:14px;font-weight:700;color:{ov_col};")

        _clear_layout(self.pass_list_lay)
        if not dm_courses:
            lbl_empty = QLabel("Belum ada mata kuliah untuk disimulasikan.")
            lbl_empty.setStyleSheet(f"color:{MUTED};font-size:12px;")
            self.pass_list_lay.addWidget(lbl_empty)
        for c in dm_courses:
            pct = int(round(c.get("pass_pct", 100)))
            col = SUCCESS if pct >= 85 else (WARNING if pct >= 70 else DANGER)
            row = QHBoxLayout()
            c_nama_raw = str(c.get("nama", "-"))
            lbl_c = QLabel(_elide_text(c_nama_raw, 80))
            if len(c_nama_raw) > 80:
                lbl_c.setToolTip(c_nama_raw)
            lbl_c.setMinimumWidth(0)
            lbl_c.setWordWrap(True)
            row.addWidget(lbl_c, 1)
            lbl = QLabel(f"{pct}% aman")
            lbl.setStyleSheet(f"color:{col};font-weight:700;")
            row.addWidget(lbl)
            self.pass_list_lay.addLayout(row)

            pb = QProgressBar()
            pb.setRange(0, 100)
            pb.setValue(pct)
            pb.setTextVisible(False)
            pb.setFixedHeight(7)
            pb.setStyleSheet(f"QProgressBar{{background:{BORDER};border-radius:3px;}}QProgressBar::chunk{{background:{col};border-radius:3px;}}")
            self.pass_list_lay.addWidget(pb)

        _clear_layout(self.prio_list_lay)
        tasks = ((lab or {}).get("prioritized_tasks") or [])[:8]
        if not tasks:
            self.prio_list_lay.addWidget(QLabel("Tidak ada tugas aktif saat ini."))
        for idx, t in enumerate(tasks):
            fr = QFrame()
            fr.setObjectName("RowItem")
            rl = QHBoxLayout(fr)
            rl.setContentsMargins(10, 6, 10, 6)
            judul_raw = str(t.get("judul", "-"))
            course_raw = str(t.get("course", "-"))
            txt = QLabel(f"#{idx+1}  {_elide_text(judul_raw, 80)}\n{_elide_text(course_raw, 80)}")
            if len(judul_raw) > 80 or len(course_raw) > 80:
                txt.setToolTip(f"{judul_raw}\n{course_raw}")
            txt.setMinimumWidth(0)
            txt.setWordWrap(True)
            rl.addWidget(txt, 1)
            tone = "ok" if t.get("done") else ("bad" if (t.get("score") or 0) >= 40 else "warn")
            rl.addWidget(make_badge(f"Skor {t.get('score', 0)}", tone))
            self.prio_list_lay.addWidget(fr)

        # Study schedule recommendations (C++ anti-bentrok)
        self._last_study_recs = (lab or {}).get("study_schedule") or []
        self._render_study_recommendations(st, self._last_study_recs)


class _HorizontalChipScroll(QScrollArea):
    """ScrollArea horizontal responsif untuk bar chip mata kuliah Knowledge Graph."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setFixedHeight(48)
        self.setStyleSheet("QScrollArea{background:transparent;border:none;}")

    def wheelEvent(self, event) -> None:
        bar = self.horizontalScrollBar()
        delta = event.angleDelta().y() or event.angleDelta().x()
        if bar is not None and bar.maximum() > 0 and delta:
            bar.setValue(bar.value() - delta)
            event.accept()
            return
        super().wheelEvent(event)


class GraphView(QWidget):
    openInSpot = Signal(str)
    requestRefreshEngine = Signal()
    WIDE_BREAKPOINT = 1320

    def __init__(self, parent=None):
        super().__init__(parent)
        self._kg = {"nodes": [], "edges": [], "components": 0}
        self._filter = "ALL"
        self._selected_node_id = None
        self._courses = []
        self._total_nodes = 0
        self._chip_wide = None
        self._chip_fill = None

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        hdr = QHBoxLayout()
        self.lbl_title = QLabel("Knowledge Graph Materi SPOT")
        self.lbl_title.setStyleSheet(f"font-size:15px;font-weight:700;color:{TEXT};")
        btn_rel = QPushButton("Susun Ulang")
        btn_rel.setCursor(Qt.PointingHandCursor)
        btn_rel.clicked.connect(self._on_relayout)
        hdr.addWidget(self.lbl_title, 1)
        hdr.addWidget(btn_rel)
        lay.addLayout(hdr)

        self.chip_scroll = _HorizontalChipScroll()
        self._chip_host = QWidget()
        self._chip_host.setObjectName("ChipHost")
        self._chip_host.setStyleSheet("QWidget#ChipHost{background:transparent;}")
        self.chip_lay = QHBoxLayout(self._chip_host)
        self.chip_lay.setContentsMargins(0, 2, 0, 2)
        self.chip_lay.setSpacing(6)
        self.chip_scroll.setWidget(self._chip_host)
        lay.addWidget(self.chip_scroll)

        body = QHBoxLayout()
        body.setSpacing(12)
        self.canvas = KnowledgeGraphCanvas()
        self.canvas.nodeSelected.connect(self._on_node_selected)
        self.canvas.selectionCleared.connect(self._reset_inspector)
        body.addWidget(self.canvas, 2)

        insp = SectionCard("Inspektor Materi")
        self.insp_lay = insp.main_layout
        self.lbl_insp = QLabel("Arahkan kursor atau klik salah satu titik di graf untuk melihat detail materi dan tautan SPOT-nya.")
        self.lbl_insp.setWordWrap(True)
        self.lbl_insp.setStyleSheet(f"color:{TEXT_SOFT};")
        self.insp_lay.addWidget(self.lbl_insp)
        self.insp_extra = QVBoxLayout()
        self.insp_lay.addLayout(self.insp_extra)
        self.insp_lay.addStretch()
        body.addWidget(insp, 1)
        lay.addLayout(body, 1)

    def _on_relayout(self) -> None:
        self.canvas.clear_selection(emit_signal=True)
        self.requestRefreshEngine.emit()

    def _reset_inspector(self) -> None:
        self._selected_node_id = None
        _clear_layout(self.insp_extra)
        self.lbl_insp.setText(
            "Arahkan kursor atau klik salah satu titik di graf untuk melihat detail materi dan tautan SPOT-nya."
        )
        self.lbl_insp.setStyleSheet(f"color:{TEXT_SOFT};")

    def update_data(self, lab: dict) -> None:
        kg = lab.get("knowledge_graph") or {"nodes": [], "edges": [], "components": 0}
        self._kg = kg
        nodes = kg.get("nodes") or []
        edges = kg.get("edges") or []
        self._total_nodes = len(nodes)
        self.lbl_title.setText(
            f"Knowledge Graph Materi SPOT ({len(nodes)} materi, {len(edges)} koneksi, {kg.get('components', 0)} klaster)"
        )
        self.canvas.set_graph(kg)

        courses = []
        for n in nodes:
            c = n.get("course", "")
            if c and c not in courses:
                courses.append(c)
        self._courses = courses

        if self._filter != "ALL" and self._filter not in courses:
            self._filter = "ALL"
            self.canvas.set_filter("ALL")

        vis_ids = self.canvas._visible_ids()
        if not nodes or self._selected_node_id is None or self._selected_node_id not in vis_ids:
            self._reset_inspector()

        self._rebuild_chips(force=True)

    def _chip_available_width(self) -> int:
        vw = self.chip_scroll.viewport().width() if self.chip_scroll.viewport() is not None else 0
        return max(vw, self.width() - 8)

    def _rebuild_chips(self, force: bool = False) -> None:
        avail_w = self._chip_available_width()
        is_wide = avail_w >= self.WIDE_BREAKPOINT
        spacing = 8 if is_wide else 6
        max_chars = 44 if is_wide else 24

        # Buat sementara tombol untuk mengukur lebar alami agar tahu apakah pas di layar penuh
        specs = [("ALL", f"Semua ({self._total_nodes})", "Semua mata kuliah")]
        for c in self._courses:
            disp = (c[:max_chars] + ("…" if len(c) > max_chars else "")).replace("&", "&&")
            specs.append((c, disp, c))

        if not force and self._chip_wide == is_wide:
            # Cek apakah status fill (expanding vs scroll) berubah karena resize
            btns = [self.chip_lay.itemAt(i).widget() for i in range(self.chip_lay.count())]
            btns = [b for b in btns if isinstance(b, QPushButton)]
            if len(btns) == len(specs):
                natural_w = sum(b.sizeHint().width() for b in btns) + spacing * max(0, len(btns) - 1) + 4
                want_fill = bool(is_wide and len(btns) > 1 and avail_w * 0.55 <= natural_w <= avail_w)
                needs_scroll = natural_w > avail_w
                self.chip_scroll.setFixedHeight((58 if needs_scroll else 44) if is_wide else (50 if needs_scroll else 38))
                if want_fill == self._chip_fill:
                    return

        self._chip_wide = is_wide
        self.chip_lay.setSpacing(spacing)
        _clear_layout(self.chip_lay)

        created = []
        for key, label, tip in specs:
            b = QPushButton(label)
            b.setObjectName("ChipBtn")
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(tip)
            b.setProperty("active", self._filter == key)
            b.setProperty("wide", is_wide)
            b.style().unpolish(b)
            b.style().polish(b)
            b.clicked.connect(lambda _=False, cc=key: self._set_filter(cc))
            created.append(b)

        natural_w = sum(b.sizeHint().width() for b in created) + spacing * max(0, len(created) - 1) + 4
        want_fill = bool(is_wide and len(created) > 1 and avail_w * 0.55 <= natural_w <= avail_w)
        needs_scroll = natural_w > avail_w
        self._chip_fill = want_fill
        self.chip_scroll.setFixedHeight((58 if needs_scroll else 44) if is_wide else (50 if needs_scroll else 38))

        for b in created:
            if want_fill:
                b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            else:
                b.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
            self.chip_lay.addWidget(b)
        if not want_fill:
            self.chip_lay.addStretch()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._courses or self._total_nodes:
            self._rebuild_chips(force=False)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._courses or self._total_nodes:
            self._rebuild_chips(force=False)

    def _set_filter(self, course: str) -> None:
        self._filter = course
        self.canvas.set_filter(course)
        self.update_data({"knowledge_graph": self._kg})

    def _on_node_selected(self, node: dict) -> None:
        self._selected_node_id = node.get("id")
        _clear_layout(self.insp_extra)
        self.lbl_insp.setText(f"[{node.get('course', '-')}]\n{node.get('label', '-')}")
        self.lbl_insp.setStyleSheet(f"font-weight:700;color:{TEXT};")

        if node.get("url"):
            btn = QPushButton("Buka Materi di SPOT")
            btn.setObjectName("PrimaryBtn")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, u=node["url"]: self.openInSpot.emit(u))
            self.insp_extra.addWidget(btn)

        node_by_id = {n["id"]: n for n in (self._kg.get("nodes") or [])}
        neighbors = []
        for e in self._kg.get("edges") or []:
            if e["a"] == node["id"] and e["b"] in node_by_id:
                neighbors.append(node_by_id[e["b"]])
            elif e["b"] == node["id"] and e["a"] in node_by_id:
                neighbors.append(node_by_id[e["a"]])

        hdr = QLabel(f"Terhubung ({len(neighbors)} materi):")
        hdr.setStyleSheet(f"font-size:12px;font-weight:700;color:{TEXT_SOFT};margin-top:6px;")
        self.insp_extra.addWidget(hdr)
        for nb in neighbors[:8]:
            lbl = QLabel(f"• {nb.get('label', '-')}")
            lbl.setWordWrap(True)
            lbl.setStyleSheet(f"font-size:12px;color:{MUTED};")
            self.insp_extra.addWidget(lbl)

        hint = QLabel("Klik area kosong di graf atau tekan Esc untuk kembali ke tampilan penuh.")
        hint.setWordWrap(True)
        hint.setStyleSheet(f"font-size:11px;color:{MUTED};margin-top:8px;")
        self.insp_extra.addWidget(hint)


class OptimizerView(QWidget):
    requestRefreshEngine = Signal()
    dataChanged = Signal()

    def __init__(self, get_store, save_store, parent=None):
        super().__init__(parent)
        self.get_store = get_store
        self.save_store = save_store

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        host = QWidget()
        lay = QVBoxLayout(host)
        lay.setContentsMargins(0, 0, 6, 0)
        lay.setSpacing(12)
        scroll.setWidget(host)

        # GPA Optimizer card
        opt_card = SectionCard("Target IPK & Kombinasi Nilai")
        o_bar = QHBoxLayout()
        o_bar.addWidget(QLabel("Target IPK:"))
        self.spin_target = QDoubleSpinBox()
        self.spin_target.setRange(1.0, 4.0)
        self.spin_target.setSingleStep(0.05)
        self.spin_target.setValue(3.50)
        o_bar.addWidget(self.spin_target)
        o_bar.addWidget(QLabel("Maks:"))
        self.spin_max_combos = QSpinBox()
        self.spin_max_combos.setRange(1, 100)
        self.spin_max_combos.setValue(30)
        self.spin_max_combos.setSuffix(" skenario")
        self.spin_max_combos.setToolTip("Jumlah maksimal kombinasi nilai (N) yang dicari mesin C++ (1–100).")
        o_bar.addWidget(self.spin_max_combos)
        btn_opt = QPushButton("Cari Kombinasi Nilai")
        btn_opt.setObjectName("PrimaryBtn")
        btn_opt.setCursor(Qt.PointingHandCursor)
        btn_opt.clicked.connect(self._run_optimizer)
        o_bar.addWidget(btn_opt)
        self.lbl_opt_count = QLabel("")
        self.lbl_opt_count.setStyleSheet(f"font-size:12px;color:{MUTED};font-weight:600;")
        o_bar.addWidget(self.lbl_opt_count)
        o_bar.addStretch()
        opt_card.main_layout.addLayout(o_bar)

        self.lbl_opt_empty = QLabel("Tidak ada kombinasi yang memenuhi target tersebut atau semua nilai sudah terisi.")
        self.lbl_opt_empty.setStyleSheet(f"font-size:12px;color:{MUTED};")
        self.lbl_opt_empty.setVisible(False)
        opt_card.main_layout.addWidget(self.lbl_opt_empty)

        self.tbl_opt = QTableWidget(0, 2)
        self.tbl_scenarios = self.tbl_opt
        self.tbl_opt.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_opt.setAlternatingRowColors(True)
        self.tbl_opt.setShowGrid(True)
        self.tbl_opt.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl_opt.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.tbl_opt.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.tbl_opt.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.tbl_opt.verticalHeader().setDefaultSectionSize(38)
        self.tbl_opt.verticalHeader().setVisible(False)
        hdr_opt = self.tbl_opt.horizontalHeader()
        hdr_opt.setStretchLastSection(False)
        hdr_opt.setTextElideMode(Qt.ElideRight)
        hdr_opt.setSectionResizeMode(QHeaderView.Interactive)
        self.tbl_opt.setHorizontalHeaderLabels(["Skenario", "Proyeksi IPK"])
        self.tbl_opt.setColumnWidth(0, 92)
        self.tbl_opt.setColumnWidth(1, 118)
        self.tbl_opt.setMinimumHeight(240)
        opt_card.main_layout.addWidget(self.tbl_opt)
        lay.addWidget(opt_card)

        # Grade Breakdown card
        gb_card = SectionCard(
            "Kalkulator Minimal Nilai UAS",
            "Sesuaikan nilai sementara dan bobot komponen (%) per mata kuliah.",
        )
        g_bar = QHBoxLayout()
        self.cb_course = QComboBox()
        self.cb_course.setCursor(Qt.PointingHandCursor)
        self.cb_course.setMinimumWidth(180)
        self.cb_course.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cb_course.setMinimumContentsLength(18)
        self.cb_course.currentIndexChanged.connect(self._sync_selected_course_komponen)
        self.sp_abs = QSpinBox()
        self.sp_abs.setRange(0, 100)
        self.sp_abs.setValue(90)
        self.sp_abs.setPrefix("Absen ")
        self.sp_tgs = QSpinBox()
        self.sp_tgs.setRange(0, 100)
        self.sp_tgs.setValue(80)
        self.sp_tgs.setPrefix("Tugas ")
        self.sp_uts = QSpinBox()
        self.sp_uts.setRange(0, 100)
        self.sp_uts.setValue(75)
        self.sp_uts.setPrefix("UTS ")
        btn_gb = QPushButton("Hitung")
        btn_gb.setObjectName("BlueBtn")
        btn_gb.setCursor(Qt.PointingHandCursor)
        btn_gb.clicked.connect(self._run_grade_breakdown)
        g_bar.addWidget(self.cb_course, 1)
        g_bar.addWidget(self.sp_abs)
        g_bar.addWidget(self.sp_tgs)
        g_bar.addWidget(self.sp_uts)
        g_bar.addWidget(btn_gb)
        gb_card.main_layout.addLayout(g_bar)

        # Baris bobot komponen custom (Absen % / Tugas % / UTS % / UAS %)
        w_bar = QHBoxLayout()
        w_bar.setSpacing(6)
        w_bar.addWidget(QLabel("Bobot:"))
        self.sp_w_abs = QSpinBox()
        self.sp_w_abs.setRange(0, 100)
        self.sp_w_abs.setValue(10)
        self.sp_w_abs.setPrefix("Absen ")
        self.sp_w_abs.setSuffix("%")
        self.sp_w_tgs = QSpinBox()
        self.sp_w_tgs.setRange(0, 100)
        self.sp_w_tgs.setValue(25)
        self.sp_w_tgs.setPrefix("Tugas ")
        self.sp_w_tgs.setSuffix("%")
        self.sp_w_uts = QSpinBox()
        self.sp_w_uts.setRange(0, 100)
        self.sp_w_uts.setValue(30)
        self.sp_w_uts.setPrefix("UTS ")
        self.sp_w_uts.setSuffix("%")
        self.sp_w_uas = QSpinBox()
        self.sp_w_uas.setRange(0, 100)
        self.sp_w_uas.setValue(35)
        self.sp_w_uas.setPrefix("UAS ")
        self.sp_w_uas.setSuffix("%")
        self.lbl_bobot_total = QLabel("Total: 100%")
        self.lbl_bobot_total.setStyleSheet(f"font-size:12px;font-weight:700;color:{SUCCESS};")
        for sp_w in (self.sp_w_abs, self.sp_w_tgs, self.sp_w_uts, self.sp_w_uas):
            sp_w.valueChanged.connect(self._update_bobot_total_label)
            w_bar.addWidget(sp_w)
        w_bar.addWidget(self.lbl_bobot_total)
        w_bar.addStretch()
        gb_card.main_layout.addLayout(w_bar)

        self.lbl_gb_empty = QLabel("")
        self.lbl_gb_empty.setWordWrap(True)
        self.lbl_gb_empty.setStyleSheet(f"font-size:12px;color:{WARNING};font-weight:600;")
        self.lbl_gb_empty.setVisible(False)
        gb_card.main_layout.addWidget(self.lbl_gb_empty)

        self.tbl_gb = QTableWidget(0, 4)
        self.tbl_breakdown = self.tbl_gb
        self.tbl_gb.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_gb.setAlternatingRowColors(True)
        self.tbl_gb.setShowGrid(True)
        self.tbl_gb.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl_gb.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.tbl_gb.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.tbl_gb.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.tbl_gb.verticalHeader().setDefaultSectionSize(38)
        self.tbl_gb.verticalHeader().setVisible(False)
        gb_headers = ["Mata Kuliah", "Min UAS A (≥85)", "Min UAS AB (≥75)", "Min UAS B (≥65)"]
        self.tbl_gb.setHorizontalHeaderLabels(gb_headers)
        for ci, htxt in enumerate(gb_headers):
            hitem = self.tbl_gb.horizontalHeaderItem(ci)
            if hitem is not None:
                hitem.setToolTip(htxt)
        hdr_gb = self.tbl_gb.horizontalHeader()
        hdr_gb.setMinimumSectionSize(142)
        hdr_gb.setTextElideMode(Qt.ElideRight)
        hdr_gb.setSectionResizeMode(0, QHeaderView.Stretch)
        for ci in (1, 2, 3):
            hdr_gb.setSectionResizeMode(ci, QHeaderView.ResizeToContents)
        self.tbl_gb.setMinimumHeight(260)
        gb_card.main_layout.addWidget(self.tbl_gb)
        lay.addWidget(gb_card)
        lay.addStretch()

    def _update_bobot_total_label(self) -> None:
        tot = self.sp_w_abs.value() + self.sp_w_tgs.value() + self.sp_w_uts.value() + self.sp_w_uas.value()
        if self.sp_w_uas.value() <= 0:
            self.lbl_bobot_total.setText(f"Total: {tot}% (Bobot UAS 0%)")
            self.lbl_bobot_total.setStyleSheet(f"font-size:12px;font-weight:700;color:{DANGER};")
        elif tot == 100:
            self.lbl_bobot_total.setText("Total: 100%")
            self.lbl_bobot_total.setStyleSheet(f"font-size:12px;font-weight:700;color:{SUCCESS};")
        else:
            self.lbl_bobot_total.setText(f"Total: {tot}% (otomatis dinormalisasi)")
            self.lbl_bobot_total.setStyleSheet(f"font-size:12px;font-weight:700;color:{WARNING};")

    def _sync_selected_course_komponen(self) -> None:
        cid = self.cb_course.currentData()
        if not cid:
            return
        st = self.get_store()
        c = next((x for x in (st.get("courses") or []) if x.get("id") == cid), None)
        if not c:
            return
        komp = c.get("komponen") or []
        defaults_k = (90.0, 80.0, 75.0)
        vals_k = []
        for i in range(3):
            try:
                v = float(komp[i]) if i < len(komp) and komp[i] is not None else float(defaults_k[i])
                vals_k.append(int(round(v)) if math.isfinite(v) else int(defaults_k[i]))
            except (ValueError, TypeError):
                vals_k.append(int(defaults_k[i]))
        self.sp_abs.setValue(max(0, min(100, vals_k[0])))
        self.sp_tgs.setValue(max(0, min(100, vals_k[1])))
        self.sp_uts.setValue(max(0, min(100, vals_k[2])))
        bobot = c.get("bobot") or [10, 25, 30, 35]
        if len(bobot) < 4:
            bobot = [10, 25, 30, 35]
        defaults_b = (10, 25, 30, 35)
        for sp_w, val, dval in zip((self.sp_w_abs, self.sp_w_tgs, self.sp_w_uts, self.sp_w_uas), bobot, defaults_b):
            try:
                fv = float(val)
                iv = int(round(fv)) if math.isfinite(fv) else dval
            except (ValueError, TypeError):
                iv = dval
            sp_w.blockSignals(True)
            sp_w.setValue(max(0, min(100, iv)))
            sp_w.blockSignals(False)
        self._update_bobot_total_label()

    def _run_optimizer(self) -> None:
        st = self.get_store()
        if not (st.get("courses") or []):
            self.lbl_opt_empty.setText(
                "Belum ada mata kuliah. Sinkronkan SPOT, muat Data Demo di Radar Akademik, atau tambah manual di tab Absensi."
            )
            self.lbl_opt_empty.setVisible(True)
            self.tbl_opt.setVisible(False)
            return
        prof = st.setdefault("profile", {})
        prof["target_ipk"] = round(self.spin_target.value(), 2)
        prof["max_combos"] = int(self.spin_max_combos.value())
        self.save_store(st)
        self.dataChanged.emit()
        self.requestRefreshEngine.emit()

    def _run_grade_breakdown(self) -> None:
        cid = self.cb_course.currentData()
        st = self.get_store()
        if not cid or not (st.get("courses") or []):
            self.lbl_gb_empty.setText(
                "Belum ada mata kuliah terpilih. Tambahkan mata kuliah atau muat Data Demo terlebih dahulu."
            )
            self.lbl_gb_empty.setVisible(True)
            return
        bobot = [
            float(self.sp_w_abs.value()),
            float(self.sp_w_tgs.value()),
            float(self.sp_w_uts.value()),
            float(self.sp_w_uas.value()),
        ]
        if sum(bobot) <= 0:
            bobot = [10.0, 25.0, 30.0, 35.0]
            for sp_w, val in zip((self.sp_w_abs, self.sp_w_tgs, self.sp_w_uts, self.sp_w_uas), bobot):
                sp_w.blockSignals(True)
                sp_w.setValue(int(val))
                sp_w.blockSignals(False)
            self._update_bobot_total_label()
            self.lbl_gb_empty.setText(
                "Total bobot tidak boleh 0% — dikembalikan ke bobot standar 10/25/30/35%."
            )
            self.lbl_gb_empty.setVisible(True)
        else:
            self.lbl_gb_empty.setVisible(False)
        for c in st.get("courses") or []:
            if c.get("id") == cid:
                old_komp = c.get("komponen") or []
                try:
                    old_uas = float(old_komp[3]) if len(old_komp) >= 4 and old_komp[3] is not None else 0.0
                except (ValueError, TypeError):
                    old_uas = 0.0
                c["komponen"] = [float(self.sp_abs.value()), float(self.sp_tgs.value()), float(self.sp_uts.value()), old_uas]
                c["bobot"] = bobot
                break
        self.save_store(st)
        self.dataChanged.emit()
        self.requestRefreshEngine.emit()

    def update_data(self, lab: dict) -> None:
        st = self.get_store()
        courses = st.get("courses") or []
        prof = st.get("profile") or {}
        raw_t = prof.get("target_ipk")
        try:
            t_val = float(raw_t) if raw_t is not None else 3.50
            if not math.isfinite(t_val):
                t_val = 3.50
        except (TypeError, ValueError):
            t_val = 3.50
        self.spin_target.blockSignals(True)
        self.spin_target.setValue(max(1.0, min(4.0, t_val)))
        self.spin_target.blockSignals(False)

        try:
            max_c = max(1, min(100, int(prof.get("max_combos") or 30)))
        except (TypeError, ValueError):
            max_c = 30
        self.spin_max_combos.blockSignals(True)
        self.spin_max_combos.setValue(max_c)
        self.spin_max_combos.blockSignals(False)

        cur_cid = self.cb_course.currentData()
        self.cb_course.blockSignals(True)
        self.cb_course.clear()
        for c in courses:
            self.cb_course.addItem(c.get("nama", "-"), c.get("id"))
        idx = self.cb_course.findData(cur_cid)
        if idx >= 0:
            self.cb_course.setCurrentIndex(idx)
        self.cb_course.blockSignals(False)
        self._sync_selected_course_komponen()

        combos = lab.get("gpa_combos") or []
        if not courses:
            self.lbl_opt_empty.setText(
                "Belum ada mata kuliah. Sinkronkan SPOT, muat Data Demo di Radar Akademik, atau tambah manual di tab Absensi."
            )
        else:
            self.lbl_opt_empty.setText("Tidak ada kombinasi yang memenuhi target tersebut atau semua nilai sudah terisi.")
        self.lbl_opt_empty.setVisible(len(combos) == 0)
        self.tbl_opt.setVisible(len(combos) > 0)
        if combos:
            self.lbl_opt_count.setText(f"Menampilkan {len(combos)} kombinasi terbaik (maks. {max_c})")
        else:
            self.lbl_opt_count.setText("")
        col_order = sorted(
            range(len(courses)),
            key=lambda i: (int(courses[i].get("sks") or 0), str(courses[i].get("nama") or "").strip().lower()),
        )
        ordered_courses = [courses[i] for i in col_order]
        cols = ["Skenario", "Proyeksi IPK"] + [f"{c.get('nama', '-')} ({c.get('sks', 0)})" for c in ordered_courses]
        self.tbl_opt.setColumnCount(len(cols))
        self.tbl_opt.setHorizontalHeaderLabels(cols)
        hdr_opt = self.tbl_opt.horizontalHeader()
        hdr_opt.setStretchLastSection(False)
        hdr_opt.setTextElideMode(Qt.ElideRight)
        hdr_opt.setSectionResizeMode(QHeaderView.Interactive)
        fm_opt = hdr_opt.fontMetrics()
        for ci, htxt in enumerate(cols):
            hitem = self.tbl_opt.horizontalHeaderItem(ci)
            if hitem is None:
                hitem = QTableWidgetItem(htxt)
                self.tbl_opt.setHorizontalHeaderItem(ci, hitem)
            if ci >= 2 and (ci - 2) < len(ordered_courses):
                c_info = ordered_courses[ci - 2]
                hitem.setToolTip(f"{c_info.get('nama', '-')} ({c_info.get('sks', 0)} SKS)")
            else:
                hitem.setToolTip(htxt)
        self.tbl_opt.setRowCount(len(combos))
        for r, g in enumerate(combos):
            it0 = QTableWidgetItem(f"#{r+1}")
            it0.setTextAlignment(Qt.AlignCenter)
            self.tbl_opt.setItem(r, 0, it0)
            it1 = QTableWidgetItem(str(g.get("ipk", "-")))
            it1.setTextAlignment(Qt.AlignCenter)
            self.tbl_opt.setItem(r, 1, it1)
            raw_grades = g.get("grades") or []
            for pos, orig_idx in enumerate(col_order):
                if orig_idx < len(raw_grades):
                    itg = QTableWidgetItem(str(raw_grades[orig_idx]))
                    itg.setTextAlignment(Qt.AlignCenter)
                    self.tbl_opt.setItem(r, pos + 2, itg)
        self.tbl_opt.resizeColumnsToContents()
        for ci, htxt in enumerate(cols):
            text_w = fm_opt.horizontalAdvance(htxt) + 28
            if ci == 0:
                min_w = min(140, max(92, text_w))
            elif ci == 1:
                min_w = min(160, max(118, text_w))
            else:
                min_w = min(260, max(145, text_w))
            cur_w = min(260, self.tbl_opt.columnWidth(ci) + 12)
            self.tbl_opt.setColumnWidth(ci, min(260, max(min_w, cur_w)))
        header_h = max(38, hdr_opt.sizeHint().height())
        h_opt = max(240, min(380, header_h + max(4, min(len(combos), 8)) * 38 + 26))
        self.tbl_opt.setMinimumHeight(h_opt)

        gb = lab.get("grade_breakdown") or []
        self.lbl_gb_empty.setVisible(False)
        self.tbl_gb.setRowCount(len(gb))
        for r, g in enumerate(gb):
            nm = g.get("nama", "-")
            it_nm = QTableWidgetItem(nm)
            it_nm.setToolTip(nm)
            self.tbl_gb.setItem(r, 0, it_nm)
            for ci, k in enumerate(("need_A", "need_AB", "need_B"), start=1):
                val = g.get(k, 0)
                if val is None or val > 100:
                    txt = "Mustahil (>100)" if (val is not None and val < 900) else "Mustahil"
                else:
                    txt = str(max(0, val))
                it_v = QTableWidgetItem(txt)
                it_v.setTextAlignment(Qt.AlignCenter)
                self.tbl_gb.setItem(r, ci, it_v)
        h_gb = max(260, min(400, 44 + max(5, min(len(gb), 9)) * 38 + 18))
        self.tbl_gb.setMinimumHeight(h_gb)
