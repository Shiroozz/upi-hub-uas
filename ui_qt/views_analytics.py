"""5 tab analitik C++17 Core Engine (Radar Akademik + SIAK Jadwal, Knowledge Graph, Optimizer, What-If, Explorer)."""
from datetime import datetime
import secrets

from PySide6.QtCore import Qt, QTime, Signal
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
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

import engine_bridge
import siak_parse
from ui_qt.theme import BORDER, BRAND, DANGER, HERO_BLUE, MUTED, SUCCESS, SURFACE, SURFACE_ALT, TEXT, TEXT_SOFT, WARNING
from ui_qt.widgets import (
    KnowledgeGraphCanvas,
    SectionCard,
    StatCard,
    build_highlighted_snippet_doc,
    make_badge,
)

DAYS_7 = ("Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu")


def _clear_layout(lay) -> None:
    while lay.count():
        it = lay.takeAt(0)
        w = it.widget()
        if w is not None:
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
            "2. Login di tab SPOT & SIAK, lalu klik Sinkron SPOT atau Tarik dari SIAK.\n"
            "3. Ingin langsung mencoba semua fitur analitik? Klik tombol Muat Data Demo di bawah."
        )
        steps.setWordWrap(True)
        steps.setStyleSheet(f"font-size:12px;color:{TEXT_SOFT};")
        self.guide_card.main_layout.addWidget(steps)
        g_btn_row = QHBoxLayout()
        self.btn_load_demo = QPushButton("Muat Data Demo")
        self.btn_load_demo.setObjectName("PrimaryBtn")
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
        btn_re.clicked.connect(self.requestRefreshEngine.emit)
        self.summary_card.header_layout.addWidget(btn_re)

        self.sum_row = QHBoxLayout()
        self.s_courses = StatCard("Mata Kuliah", "0")
        self.s_sks = StatCard("Total SKS", "0")
        self.s_materi = StatCard("Arsip Materi", "0")
        self.s_att = StatCard("Kehadiran", "-", accent=SUCCESS)
        self.s_alpa = StatCard("Total Alpa", "0x", accent=WARNING)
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

        # Row 3: Jadwal Kuliah SIAK + Rekomendasi Jadwal Belajar Anti-Bentrok
        row3 = QHBoxLayout()
        row3.setSpacing(12)

        self.sched_card = SectionCard("Jadwal Kuliah")
        self.btn_siak = QPushButton("Tarik dari SIAK")
        self.btn_siak.setObjectName("BlueBtn")
        self.btn_siak.clicked.connect(self.requestSiakSync.emit)
        self.sched_card.header_layout.addWidget(self.btn_siak)

        self.lbl_siak_note = QLabel("Pastikan tab SIAK sudah terbuka & login pada halaman jadwal kuliah.")
        self.lbl_siak_note.setWordWrap(True)
        self.lbl_siak_note.setStyleSheet(f"font-size:12px;color:{MUTED};")
        self.sched_card.main_layout.addWidget(self.lbl_siak_note)

        form = QHBoxLayout()
        form.setSpacing(6)
        self.sch_course = QLineEdit()
        self.sch_course.setPlaceholderText("Nama matkul...")
        self.sch_day = QComboBox()
        for d in DAYS_7:
            self.sch_day.addItem(d)
        self.sch_start = QTimeEdit(QTime(8, 0))
        self.sch_start.setDisplayFormat("HH:mm")
        self.sch_end = QTimeEdit(QTime(10, 0))
        self.sch_end.setDisplayFormat("HH:mm")
        self.sch_room = QLineEdit()
        self.sch_room.setPlaceholderText("Ruang")
        self.sch_room.setMaximumWidth(110)
        btn_sch_add = QPushButton("Tambah")
        btn_sch_add.setObjectName("PrimaryBtn")
        btn_sch_add.clicked.connect(self._add_schedule)
        form.addWidget(self.sch_course, 1)
        form.addWidget(self.sch_day)
        form.addWidget(self.sch_start)
        form.addWidget(self.sch_end)
        form.addWidget(self.sch_room)
        form.addWidget(btn_sch_add)
        self.sched_card.main_layout.addLayout(form)

        self.sched_list_lay = QVBoxLayout()
        self.sched_card.main_layout.addLayout(self.sched_list_lay)
        self.sched_card.main_layout.addStretch()

        self.study_card = SectionCard(
            "Rekomendasi Jadwal Belajar",
            "Otomatis menghindari jam kuliah Anda agar tidak bentrok.",
        )
        self.study_list_lay = QVBoxLayout()
        self.study_card.main_layout.addLayout(self.study_list_lay)
        self.study_card.main_layout.addStretch()

        row3.addWidget(self.sched_card, 1)
        row3.addWidget(self.study_card, 1)
        self.lay.addLayout(row3)
        self.lay.addStretch()

    def _trigger_load_demo(self) -> None:
        if callable(self.on_load_demo):
            self.on_load_demo()

    def set_siak_status(self, msg: str, ok: bool = True) -> None:
        self.lbl_siak_note.setText(msg)
        self.lbl_siak_note.setStyleSheet(f"font-size:12px;color:{SUCCESS if ok else WARNING};font-weight:600;")

    def _add_schedule(self) -> None:
        course = self.sch_course.text().strip()
        if not course:
            QMessageBox.information(self, "UPI-Hub", "Isi nama mata kuliah terlebih dahulu.")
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
                nm = QLabel(it.get("course") or "-")
                nm.setStyleSheet(f"font-weight:700;color:{TEXT};")
                nm.setWordWrap(True)
                rm = QLabel(f"Ruang: {it.get('room') or '-'}")
                rm.setStyleSheet(f"font-size:11px;color:{MUTED};")
                rm.setWordWrap(True)
                info.addWidget(nm)
                info.addWidget(rm)
                rl.addLayout(info, 1)
                rl.addWidget(make_badge(tag_txt, tag_tone))
                self.today_list_lay.addWidget(fr)
            return

        if not sched_list:
            lbl = QLabel("Belum ada jadwal kuliah. Klik 'Tarik dari SIAK' di bawah atau tambah manual.")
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
            lbl = QLabel("Belum ada jadwal kuliah. Klik Tarik dari SIAK atau tambah manual di atas.")
            lbl.setWordWrap(True)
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
                    nm = QLabel(it.get("course", "-"))
                    nm.setStyleSheet(f"font-weight:700;color:{TEXT};")
                    nm.setWordWrap(True)
                    info.addWidget(nm)
                    if it.get("dosen"):
                        ds = QLabel(it["dosen"])
                        ds.setStyleSheet(f"font-size:11px;color:{TEXT_SOFT};")
                        ds.setWordWrap(True)
                        info.addWidget(ds)
                    rm = QLabel(f"Ruang: {it.get('room') or '-'}" + (" · SIAK" if it.get("source") == "siak" else ""))
                    rm.setStyleSheet(f"font-size:11px;color:{MUTED};")
                    rm.setWordWrap(True)
                    info.addWidget(rm)
                    rl.addLayout(info, 1)
                    btn_x = QPushButton("×")
                    btn_x.setFixedSize(28, 28)
                    btn_x.setStyleSheet("padding:2px;font-weight:700;")
                    btn_x.clicked.connect(lambda _=False, sid=it.get("id"): self._remove_schedule(sid))
                    rl.addWidget(btn_x)
                    self.sched_list_lay.addWidget(fr)

    def refresh_local(self) -> None:
        """Render bagian lokal RadarView (panduan kosong, jadwal hari ini, daftar jadwal) meski engine belum jalan."""
        st = self.get_store()
        courses = st.get("courses") or []
        tugas = st.get("tugas") or []
        materi = st.get("materi") or []
        is_empty = (len(courses) == 0 and len(tugas) == 0 and len(materi) == 0)
        self.guide_card.setVisible(is_empty)
        self.refresh_today_schedule()
        self._render_schedule_list(st)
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
        if tot_courses == 0 and n_courses_local == 0:
            self.s_att.set_data("-")
        else:
            self.s_att.set_data(f"{w.get('attendance_pct', 100)}%")
        self.s_alpa.set_data(f"{w.get('total_alpa', 0)}x")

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
            row.addWidget(QLabel(c.get("nama", "-")), 1)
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
            txt = QLabel(f"#{idx+1}  {t.get('judul', '-')}\n{t.get('course', '-')}")
            txt.setWordWrap(True)
            rl.addWidget(txt, 1)
            tone = "ok" if t.get("done") else ("bad" if (t.get("score") or 0) >= 40 else "warn")
            rl.addWidget(make_badge(f"Skor {t.get('score', 0)}", tone))
            self.prio_list_lay.addWidget(fr)

        # Study schedule
        _clear_layout(self.study_list_lay)
        study = (lab or {}).get("study_schedule") or []
        if not study:
            self.study_list_lay.addWidget(QLabel("Tambahkan mata kuliah untuk melihat rekomendasi slot belajar."))
        for s in study:
            fr = QFrame()
            fr.setObjectName("RowItem")
            rl = QHBoxLayout(fr)
            rl.setContentsMargins(10, 6, 10, 6)
            rl.addWidget(QLabel(f"{s.get('day', '-')} · {s.get('slot', '-')}"), 1)
            rl.addWidget(make_badge(s.get("course", "-"), "blue"))
            self.study_list_lay.addWidget(fr)


class GraphView(QWidget):
    openInSpot = Signal(str)
    requestRefreshEngine = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._kg = {"nodes": [], "edges": [], "components": 0}
        self._filter = "ALL"

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        hdr = QHBoxLayout()
        self.lbl_title = QLabel("Knowledge Graph Materi SPOT")
        self.lbl_title.setStyleSheet(f"font-size:15px;font-weight:700;color:{TEXT};")
        btn_rel = QPushButton("Susun Ulang")
        btn_rel.clicked.connect(self.requestRefreshEngine.emit)
        hdr.addWidget(self.lbl_title, 1)
        hdr.addWidget(btn_rel)
        lay.addLayout(hdr)

        self.chip_scroll = QScrollArea()
        self.chip_scroll.setWidgetResizable(True)
        self.chip_scroll.setFrameShape(QFrame.NoFrame)
        self.chip_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.chip_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.chip_scroll.setFixedHeight(38)
        self.chip_scroll.setStyleSheet(
            "QScrollArea{background:transparent;border:none;}"
            "QScrollBar:horizontal{height:4px;background:transparent;margin:0px;}"
            "QScrollBar::handle:horizontal{background:#CBD5E1;border-radius:2px;min-width:24px;}"
            "QScrollBar::add-line:horizontal,QScrollBar::sub-line:horizontal{width:0px;height:0px;}"
        )
        chip_host = QWidget()
        chip_host.setStyleSheet("background:transparent;")
        self.chip_lay = QHBoxLayout(chip_host)
        self.chip_lay.setContentsMargins(0, 0, 0, 2)
        self.chip_lay.setSpacing(6)
        self.chip_scroll.setWidget(chip_host)
        lay.addWidget(self.chip_scroll)

        body = QHBoxLayout()
        body.setSpacing(12)
        self.canvas = KnowledgeGraphCanvas()
        self.canvas.nodeSelected.connect(self._on_node_selected)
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

    def update_data(self, lab: dict) -> None:
        kg = lab.get("knowledge_graph") or {"nodes": [], "edges": [], "components": 0}
        self._kg = kg
        nodes = kg.get("nodes") or []
        edges = kg.get("edges") or []
        self.lbl_title.setText(
            f"Knowledge Graph Materi SPOT ({len(nodes)} materi, {len(edges)} koneksi, {kg.get('components', 0)} klaster)"
        )
        self.canvas.set_graph(kg)

        _clear_layout(self.chip_lay)
        courses = []
        for n in nodes:
            c = n.get("course", "")
            if c and c not in courses:
                courses.append(c)

        if self._filter != "ALL" and self._filter not in courses:
            self._filter = "ALL"
            self.canvas.set_filter("ALL")

        b_all = QPushButton(f"Semua ({len(nodes)})")
        b_all.setObjectName("ChipBtn")
        b_all.setProperty("active", self._filter == "ALL")
        b_all.clicked.connect(lambda: self._set_filter("ALL"))
        self.chip_lay.addWidget(b_all)
        for c in courses:
            b = QPushButton(c[:24] + ("…" if len(c) > 24 else ""))
            b.setToolTip(c)
            b.setObjectName("ChipBtn")
            b.setProperty("active", self._filter == c)
            b.clicked.connect(lambda _=False, cc=c: self._set_filter(cc))
            self.chip_lay.addWidget(b)
        self.chip_lay.addStretch()

    def _set_filter(self, course: str) -> None:
        self._filter = course
        self.canvas.set_filter(course)
        self.update_data({"knowledge_graph": self._kg})

    def _on_node_selected(self, node: dict) -> None:
        _clear_layout(self.insp_extra)
        self.lbl_insp.setText(f"[{node.get('course', '-')}]\n{node.get('label', '-')}")
        self.lbl_insp.setStyleSheet(f"font-weight:700;color:{TEXT};")

        if node.get("url"):
            btn = QPushButton("Buka Materi di SPOT")
            btn.setObjectName("PrimaryBtn")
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
        btn_opt = QPushButton("Cari Kombinasi Nilai")
        btn_opt.setObjectName("PrimaryBtn")
        btn_opt.clicked.connect(self._run_optimizer)
        o_bar.addWidget(self.spin_target)
        o_bar.addWidget(btn_opt)
        o_bar.addStretch()
        opt_card.main_layout.addLayout(o_bar)

        self.lbl_opt_empty = QLabel("Tidak ada kombinasi yang memenuhi target tersebut atau semua nilai sudah terisi.")
        self.lbl_opt_empty.setStyleSheet(f"font-size:12px;color:{MUTED};")
        self.lbl_opt_empty.setVisible(False)
        opt_card.main_layout.addWidget(self.lbl_opt_empty)

        self.tbl_opt = QTableWidget(0, 2)
        self.tbl_opt.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_opt.setMinimumHeight(210)
        opt_card.main_layout.addWidget(self.tbl_opt)
        lay.addWidget(opt_card)

        # Grade Breakdown card
        gb_card = SectionCard(
            "Kalkulator Minimal Nilai UAS",
            "Sesuaikan nilai sementara dan bobot komponen (%) per mata kuliah.",
        )
        g_bar = QHBoxLayout()
        self.cb_course = QComboBox()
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
        self.tbl_gb.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_gb.setHorizontalHeaderLabels(["Mata Kuliah", "Min UAS -> A (85)", "Min UAS -> AB (75)", "Min UAS -> B (65)"])
        self.tbl_gb.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tbl_gb.setMinimumHeight(210)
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
                vals_k.append(int(round(float(komp[i]))) if i < len(komp) and komp[i] is not None else int(defaults_k[i]))
            except (ValueError, TypeError):
                vals_k.append(int(defaults_k[i]))
        self.sp_abs.setValue(vals_k[0])
        self.sp_tgs.setValue(vals_k[1])
        self.sp_uts.setValue(vals_k[2])
        bobot = c.get("bobot") or [10, 25, 30, 35]
        if len(bobot) < 4:
            bobot = [10, 25, 30, 35]
        for sp_w, val in zip((self.sp_w_abs, self.sp_w_tgs, self.sp_w_uts, self.sp_w_uas), bobot):
            sp_w.blockSignals(True)
            sp_w.setValue(int(round(float(val))))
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
        st.setdefault("profile", {})["target_ipk"] = round(self.spin_target.value(), 2)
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
        self.spin_target.blockSignals(True)
        self.spin_target.setValue(float(prof.get("target_ipk") or 3.50))
        self.spin_target.blockSignals(False)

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
        cols = ["Skenario", "Proyeksi IPK"] + [f"{c.get('nama', '-')} ({c.get('sks', 0)})" for c in courses]
        self.tbl_opt.setColumnCount(len(cols))
        self.tbl_opt.setHorizontalHeaderLabels(cols)
        self.tbl_opt.setRowCount(len(combos))
        for r, g in enumerate(combos):
            self.tbl_opt.setItem(r, 0, QTableWidgetItem(f"#{r+1}"))
            self.tbl_opt.setItem(r, 1, QTableWidgetItem(str(g.get("ipk", "-"))))
            for ci, gr in enumerate(g.get("grades") or []):
                if ci + 2 < len(cols):
                    self.tbl_opt.setItem(r, ci + 2, QTableWidgetItem(str(gr)))

        gb = lab.get("grade_breakdown") or []
        self.lbl_gb_empty.setVisible(False)
        self.tbl_gb.setRowCount(len(gb))
        for r, g in enumerate(gb):
            self.tbl_gb.setItem(r, 0, QTableWidgetItem(g.get("nama", "-")))
            for ci, k in enumerate(("need_A", "need_AB", "need_B"), start=1):
                val = g.get(k, 0)
                if val is None or val > 100:
                    txt = "Mustahil (>100)" if (val is not None and val < 900) else "Mustahil"
                else:
                    txt = str(max(0, val))
                self.tbl_gb.setItem(r, ci, QTableWidgetItem(txt))


class WhatIfView(QWidget):
    def __init__(self, get_store, parent=None):
        super().__init__(parent)
        self.get_store = get_store

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        left = SectionCard("Skenario Pertemuan Berikutnya", "Uji dampak kehadiran tanpa mengubah data absensi asli Anda.")
        self.cb_course = QComboBox()
        left.main_layout.addWidget(QLabel("Pilih Mata Kuliah:"))
        left.main_layout.addWidget(self.cb_course)

        sp_row = QHBoxLayout()
        self.sp_h = QSpinBox()
        self.sp_h.setRange(0, 16)
        self.sp_h.setPrefix("+Hadir ")
        self.sp_i = QSpinBox()
        self.sp_i.setRange(0, 16)
        self.sp_i.setValue(1)
        self.sp_i.setPrefix("+Izin ")
        self.sp_a = QSpinBox()
        self.sp_a.setRange(0, 16)
        self.sp_a.setValue(1)
        self.sp_a.setPrefix("+Alpa ")
        sp_row.addWidget(self.sp_h)
        sp_row.addWidget(self.sp_i)
        sp_row.addWidget(self.sp_a)
        left.main_layout.addLayout(sp_row)

        btn = QPushButton("Jalankan Simulasi What-If")
        btn.setObjectName("PrimaryBtn")
        btn.clicked.connect(self._run)
        left.main_layout.addWidget(btn)
        left.main_layout.addStretch()

        right = SectionCard("Hasil Simulasi")
        self.lbl_name = QLabel("-")
        self.lbl_name.setStyleSheet(f"font-size:15px;font-weight:700;color:{TEXT};")
        self.lbl_pct = QLabel("-")
        self.lbl_pct.setStyleSheet(f"font-size:32px;font-weight:800;color:{HERO_BLUE};")
        self.lbl_status = QLabel("Pilih mata kuliah lalu tekan Jalankan Simulasi What-If.")
        self.lbl_status.setWordWrap(True)
        self.pb = QProgressBar()
        self.pb.setRange(0, 100)
        self.pb.setValue(0)
        self.lbl_detail = QLabel("")
        self.lbl_detail.setStyleSheet(f"color:{TEXT_SOFT};")
        right.main_layout.addWidget(self.lbl_name)
        right.main_layout.addWidget(self.lbl_pct)
        right.main_layout.addWidget(self.lbl_status)
        right.main_layout.addWidget(self.pb)
        right.main_layout.addWidget(self.lbl_detail)
        right.main_layout.addStretch()

        lay.addWidget(left, 1)
        lay.addWidget(right, 1)

    def refresh_courses(self) -> None:
        st = self.get_store()
        cur = self.cb_course.currentData()
        self.cb_course.clear()
        for c in st.get("courses") or []:
            self.cb_course.addItem(f"{c.get('nama', '-')} (min {c.get('min_pct', 75)}%)", c.get("id"))
        idx = self.cb_course.findData(cur)
        if idx >= 0:
            self.cb_course.setCurrentIndex(idx)

    def _run(self) -> None:
        cid = self.cb_course.currentData()
        st = self.get_store()
        course = next((c for c in st.get("courses") or [] if c.get("id") == cid), None)
        if not course:
            self.lbl_name.setText("Belum ada mata kuliah")
            self.lbl_pct.setText("-")
            self.lbl_pct.setStyleSheet(f"font-size:32px;font-weight:800;color:{MUTED};")
            self.lbl_status.setText(
                "Tambahkan mata kuliah di tab Absensi, sinkronkan SPOT, atau muat Data Demo di Radar Akademik terlebih dahulu."
            )
            self.lbl_status.setStyleSheet(f"font-weight:600;color:{WARNING};")
            self.pb.setValue(0)
            self.lbl_detail.setText("")
            return
        res = engine_bridge.whatif_attendance(course, self.sp_h.value(), self.sp_i.value(), self.sp_a.value())
        if not res or not res.get("ok"):
            err_msg = (res or {}).get("error") or "Gagal menjalankan simulasi absensi."
            self.lbl_name.setText(course.get("nama", "-"))
            self.lbl_pct.setText("-")
            self.lbl_pct.setStyleSheet(f"font-size:32px;font-weight:800;color:{DANGER};")
            self.lbl_status.setText("Simulasi tidak tersedia")
            self.lbl_status.setStyleSheet(f"font-weight:700;color:{DANGER};")
            self.pb.setValue(0)
            self.lbl_detail.setText(f"Gagal memproses simulasi: {err_msg}")
            return
        col = SUCCESS if res["safe"] else DANGER
        self.lbl_name.setText(res["nama"])
        self.lbl_pct.setText(f"{res['pct']}%")
        self.lbl_pct.setStyleSheet(f"font-size:32px;font-weight:800;color:{col};")
        self.lbl_status.setText(f"AMAN (≥ {res['min_pct']}%)" if res["safe"] else f"BAHAYA (< {res['min_pct']}%)")
        self.lbl_status.setStyleSheet(f"font-weight:700;color:{col};")
        self.pb.setValue(int(res["pct"]))
        self.lbl_detail.setText(
            f"Total Hadir / Terlaksana: {res['hadir']} / {res['held']} pertemuan\n"
            f"Sisa Jatah Alpa Setelah Skenario: {res['max_alpha_left']}x lagi"
        )


class ExplorerView(QWidget):
    openInSpot = Signal(str)
    searchRequested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._query = ""

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        card = SectionCard(
            "Pencarian Materi Kuliah",
            "Cari topik, bab, atau kata kunci lintas mata kuliah (toleran salah ketik) lengkap dengan cuplikan konteksnya.",
        )
        bar = QHBoxLayout()
        self.inp = QLineEdit()
        self.inp.setPlaceholderText("Cari topik, bab, atau kata kunci materi (misal: algortima, flowchart, UAS)...")
        self.inp.returnPressed.connect(lambda: self.trigger_search(self.inp.text()))
        btn = QPushButton("Cari")
        btn.setObjectName("PrimaryBtn")
        btn.clicked.connect(lambda: self.trigger_search(self.inp.text()))
        bar.addWidget(self.inp, 1)
        bar.addWidget(btn)
        card.main_layout.addLayout(bar)

        chips = QHBoxLayout()
        for w in ("algoritma", "rekursif", "pointer", "array", "flowchart", "UAS"):
            b = QPushButton(w)
            b.setObjectName("ChipBtn")
            b.clicked.connect(lambda _=False, kw=w: self.trigger_search(kw))
            chips.addWidget(b)
        chips.addStretch()
        card.main_layout.addLayout(chips)
        lay.addWidget(card)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.res_host = QWidget()
        self.res_lay = QVBoxLayout(self.res_host)
        self.res_lay.setContentsMargins(0, 0, 6, 0)
        self.res_lay.setSpacing(8)
        self.scroll.setWidget(self.res_host)
        lay.addWidget(self.scroll, 1)

    def trigger_search(self, q: str) -> None:
        self._query = q.strip()
        self.inp.setText(self._query)
        self.searchRequested.emit(self._query)

    def update_data(self, lab: dict, query: str) -> None:
        self._query = query
        _clear_layout(self.res_lay)
        hits = lab.get("materi_search") or []

        if not hits:
            msg = f'Tidak ditemukan materi untuk "{query}".' if query else "Klik salah satu kata kunci di atas atau ketik topik yang dicari."
            lbl = QLabel(msg)
            lbl.setStyleSheet(f"color:{MUTED};padding:20px;")
            lbl.setAlignment(Qt.AlignCenter)
            self.res_lay.addWidget(lbl)
            self.res_lay.addStretch()
            return

        for m in hits:
            fr = QFrame()
            fr.setObjectName("RowItem")
            rl = QVBoxLayout(fr)
            rl.setContentsMargins(12, 10, 12, 10)
            rl.setSpacing(4)

            top = QHBoxLayout()
            btn_title = QPushButton(m.get("judul") or "(Materi)")
            btn_title.setStyleSheet(
                f"text-align:left;border:none;background:transparent;color:{HERO_BLUE};font-weight:700;padding:0;"
            )
            btn_title.setCursor(Qt.PointingHandCursor)
            if m.get("url"):
                btn_title.clicked.connect(lambda _=False, u=m["url"]: self.openInSpot.emit(u))
            top.addWidget(btn_title, 1)
            if (m.get("dist") or 0) > 0:
                top.addWidget(make_badge("Mendekati", "warn"))
            rl.addLayout(top)

            sub = QLabel(f"{m.get('course', '-')} · {m.get('pertemuan', '-')}")
            sub.setStyleSheet(f"font-size:12px;color:{TEXT_SOFT};")
            rl.addWidget(sub)

            snip = QTextEdit()
            snip.setReadOnly(True)
            snip.setFrameStyle(QFrame.NoFrame)
            snip.setFixedHeight(48)
            snip.setStyleSheet(f"background:{SURFACE_ALT};border:1px solid {BORDER};border-radius:6px;padding:4px;font-size:12px;")
            build_highlighted_snippet_doc(m, query, snip)
            rl.addWidget(snip)

            self.res_lay.addWidget(fr)
        self.res_lay.addStretch()
