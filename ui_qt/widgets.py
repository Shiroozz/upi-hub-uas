"""Komponen UI PySide6 yang dapat dipakai ulang (StatCard, Graph Canvas, Command Palette, Snippet)."""
import math
import re

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ui_qt.theme import BORDER, BRAND, DANGER, HERO_BLUE, KG_PALETTE, MUTED, SUCCESS, SURFACE, TEXT, TEXT_SOFT, WARNING


class StatCard(QFrame):
    def __init__(self, title: str, value: str = "-", subtitle: str = "", accent: str = HERO_BLUE, parent=None):
        super().__init__(parent)
        self.setObjectName("StatCard")
        self.set_accent(accent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(2)

        self.lbl_title = QLabel(title.upper())
        self.lbl_title.setStyleSheet(f"font-size:11px;font-weight:700;color:{MUTED};border:none;")
        self.lbl_val = QLabel(value)
        self.lbl_val.setStyleSheet(f"font-size:21px;font-weight:700;color:{TEXT};border:none;")
        self.lbl_sub = QLabel(subtitle)
        self.lbl_sub.setStyleSheet(f"font-size:11px;color:{MUTED};border:none;")
        self.lbl_sub.setWordWrap(True)

        lay.addWidget(self.lbl_title)
        lay.addWidget(self.lbl_val)
        lay.addWidget(self.lbl_sub)

    def set_accent(self, color: str) -> None:
        self.setStyleSheet(
            f"QFrame#StatCard{{background:{SURFACE};border:1px solid {BORDER};border-top:3px solid {color};border-radius:8px;}}"
        )

    def set_data(self, value: str, subtitle: str = "", accent: str = None) -> None:
        self.lbl_val.setText(value)
        self.lbl_sub.setText(subtitle)
        if accent:
            self.set_accent(accent)
            self.lbl_val.setStyleSheet(f"font-size:21px;font-weight:700;color:{accent};border:none;")


class SectionCard(QFrame):
    def __init__(self, title: str, subtitle: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(16, 14, 16, 14)
        self.main_layout.setSpacing(10)

        hdr = QHBoxLayout()
        hdr.setContentsMargins(0, 0, 0, 0)
        self.title_lbl = QLabel(title)
        self.title_lbl.setStyleSheet(f"font-size:15px;font-weight:700;color:{TEXT};border:none;")
        hdr.addWidget(self.title_lbl)
        hdr.addStretch()
        self.header_layout = hdr
        self.main_layout.addLayout(hdr)

        if subtitle:
            self.sub_lbl = QLabel(subtitle)
            self.sub_lbl.setStyleSheet(f"font-size:12px;color:{MUTED};border:none;")
            self.sub_lbl.setWordWrap(True)
            self.main_layout.addWidget(self.sub_lbl)
        else:
            self.sub_lbl = None


def make_badge(text: str, tone: str = "blue", max_chars: int = 0) -> QLabel:
    colors = {
        "blue": ("#EFF6FF", "#1D4ED8", "#BFDBFE"),
        "ok": ("#ECFDF5", SUCCESS, "#BBF7D0"),
        "warn": ("#FFFBEB", WARNING, "#FDE68A"),
        "bad": ("#FEF2F2", DANGER, "#FECACA"),
        "muted": ("#F1F5F9", TEXT_SOFT, BORDER),
    }
    bg, fg, bd = colors.get(tone, colors["blue"])
    full_text = str(text or "")
    disp = full_text
    if max_chars > 3 and len(full_text) > max_chars:
        disp = full_text[: max_chars - 1].rstrip() + "…"
    lbl = QLabel(disp)
    if disp != full_text:
        lbl.setToolTip(full_text)
    lbl.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
    lbl.setStyleSheet(
        f"background:{bg};color:{fg};border:1px solid {bd};border-radius:10px;"
        "padding:2px 8px;font-size:11px;font-weight:700;"
    )
    return lbl


def build_highlighted_snippet_doc(item: dict, query: str, widget: QTextEdit) -> None:
    """Isi QTextEdit dengan cuplikan konteks & highlight kuning tanpa HTML."""
    desk = (item.get("deskripsi") or "").strip()
    judul = (item.get("judul") or "").strip()
    course = item.get("course") or ""
    pert = item.get("pertemuan") or ""
    base = desk if (desk and desk.lower() != judul.lower()) else f"{judul} — {course} ({pert})"

    terms = []
    for cand in ((item.get("matched") or "").strip(), (query or "").strip()):
        if cand and cand.lower() not in [t.lower() for t in terms]:
            terms.append(cand)

    low = base.lower()
    hit_idx = -1
    hit_len = 0
    for t in terms:
        pos = low.find(t.lower())
        if pos != -1:
            hit_idx = pos
            hit_len = len(t)
            break

    win = base
    if hit_idx != -1 and len(base) > 140:
        start = max(0, hit_idx - 45)
        end = min(len(base), hit_idx + hit_len + 85)
        win = ("..." if start > 0 else "") + base[start:end] + ("..." if end < len(base) else "")
    elif len(base) > 150:
        win = base[:150] + "..."

    widget.clear()
    widget.setPlainText(win)

    if terms:
        hl_fmt = QTextCharFormat()
        hl_fmt.setBackground(QColor("#FEF08A"))
        hl_fmt.setForeground(QColor("#713F12"))
        hl_fmt.setFontWeight(QFont.Bold)
        doc = widget.document()
        for t in terms:
            pattern = re.compile(re.escape(t), re.IGNORECASE)
            for m in pattern.finditer(win):
                cur = QTextCursor(doc)
                cur.setPosition(m.start())
                cur.setPosition(m.end(), QTextCursor.KeepAnchor)
                cur.mergeCharFormat(hl_fmt)


class KnowledgeGraphCanvas(QWidget):
    """Canvas graf interaktif berbasis QPainter untuk Knowledge Graph C++."""

    nodeSelected = Signal(dict)
    selectionCleared = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(320)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.ClickFocus)
        self._nodes = []
        self._edges = []
        self._courses = []
        self._filter = "ALL"
        self._hover = None
        self._selected = None

    def clear_selection(self, emit_signal: bool = True) -> None:
        had_sel = self._selected is not None
        self._selected = None
        self.update()
        if had_sel and emit_signal:
            self.selectionCleared.emit()

    def set_graph(self, kg: dict) -> None:
        self._nodes = kg.get("nodes") or []
        self._edges = kg.get("edges") or []
        seen = []
        for n in self._nodes:
            c = n.get("course", "")
            if c not in seen:
                seen.append(c)
        self._courses = seen
        vis = self._visible_ids()
        if self._selected and self._selected.get("id") not in vis:
            self._selected = None
        if self._hover and self._hover.get("id") not in vis:
            self._hover = None
        self.update()

    def set_filter(self, course: str) -> None:
        self._filter = course or "ALL"
        vis = self._visible_ids()
        if self._selected and self._selected.get("id") not in vis:
            self._selected = None
        if self._hover and self._hover.get("id") not in vis:
            self._hover = None
        self.update()

    def _visible_ids(self) -> set:
        return {n["id"] for n in self._nodes if self._filter == "ALL" or n.get("course") == self._filter}

    def _screen_pos(self, node: dict) -> QPointF:
        sx = max(1.0, self.width()) / 480.0
        sy = max(1.0, self.height()) / 360.0
        return QPointF(float(node.get("x", 0)) * sx, float(node.get("y", 0)) * sy)

    def _pick(self, pos: QPointF):
        vis = self._visible_ids()
        for n in self._nodes:
            if n["id"] not in vis:
                continue
            sp = self._screen_pos(n)
            if math.hypot(sp.x() - pos.x(), sp.y() - pos.y()) <= 11.0:
                return n
        return None

    def mouseMoveEvent(self, event) -> None:
        hit = self._pick(event.position())
        if hit != self._hover:
            self._hover = hit
            self.setCursor(Qt.PointingHandCursor if hit else Qt.ArrowCursor)
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        if self._hover is not None:
            self._hover = None
            self.setCursor(Qt.ArrowCursor)
            self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            hit = self._pick(event.position())
            if hit:
                if self._selected is not None and self._selected.get("id") == hit.get("id"):
                    self._hover = None
                    self.clear_selection(emit_signal=True)
                else:
                    self._selected = hit
                    self.update()
                    self.nodeSelected.emit(hit)
            else:
                self._hover = None
                self.clear_selection(emit_signal=True)
        super().mousePressEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape and self._selected is not None:
            self._hover = None
            self.clear_selection(emit_signal=True)
            return
        super().keyPressEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.fillRect(self.rect(), QColor("#0F172A"))

        if not self._nodes:
            p.setPen(QColor("#94A3B8"))
            p.setFont(QFont("Segoe UI", 10))
            p.drawText(self.rect(), Qt.AlignCenter, "Belum ada data materi untuk dipetakan.")
            return

        vis = self._visible_ids()
        focus = self._hover or self._selected
        if focus is not None and focus.get("id") not in vis:
            focus = None
        neighbors = set()
        if focus:
            neighbors.add(focus["id"])
            for e in self._edges:
                if e["a"] == focus["id"]:
                    neighbors.add(e["b"])
                elif e["b"] == focus["id"]:
                    neighbors.add(e["a"])

        node_by_id = {n["id"]: n for n in self._nodes}
        for e in self._edges:
            if e["a"] not in vis or e["b"] not in vis:
                continue
            na = node_by_id.get(e["a"])
            nb = node_by_id.get(e["b"])
            if not na or not nb:
                continue
            hi = focus is not None and (e["a"] == focus["id"] or e["b"] == focus["id"])
            if hi:
                p.setPen(QPen(QColor("#F97316"), 1.8))
            elif focus:
                p.setPen(QPen(QColor(148, 163, 184, 15), 0.8))
            else:
                p.setPen(QPen(QColor(148, 163, 184, 34), 0.9))
            p.drawLine(self._screen_pos(na), self._screen_pos(nb))

        for n in self._nodes:
            if n["id"] not in vis:
                continue
            c_idx = self._courses.index(n.get("course", "")) if n.get("course", "") in self._courses else 0
            col = QColor(KG_PALETTE[c_idx % len(KG_PALETTE)])
            is_sel = self._selected is not None and self._selected["id"] == n["id"]
            is_hov = self._hover is not None and self._hover["id"] == n["id"]
            dimmed = focus is not None and n["id"] not in neighbors
            col.setAlphaF(0.22 if dimmed else 1.0)

            pt = self._screen_pos(n)
            r = 8.0 if is_sel else (7.0 if is_hov else 5.0)
            p.setBrush(col)
            p.setPen(QPen(QColor("#FFFFFF"), 2.0) if (is_sel or is_hov) else Qt.NoPen)
            p.drawEllipse(pt, r, r)

            if is_sel or is_hov:
                p.setPen(QColor("#F8FAFC"))
                p.setFont(QFont("Segoe UI", 9, QFont.Bold))
                lbl = str(n.get("label", ""))[:36]
                tx = max(8.0, min(self.width() - 210.0, pt.x() + 10.0))
                ty = max(18.0, pt.y() - 8.0)
                p.drawText(QPointF(tx, ty), lbl)


class CommandPaletteDialog(QDialog):
    """Command Palette cepat (Ctrl+K / Alt+U) murni Qt Dialog."""

    commandChosen = Signal(str, str)  # action, arg

    COMMANDS = [
        ("radar", "> radar", "Buka Radar Akademik & Peluang Lulus"),
        ("graph", "> graph", "Buka Knowledge Graph Materi SPOT"),
        ("optimizer", "> optimizer", "Buka GPA Optimizer & Kalkulator UAS"),
        ("tugas", "> tugas", "Buka Daftar Tugas SPOT"),
        ("materi", "> materi", "Buka Arsip & Pencarian Materi SPOT (Toleran Typo)"),
        ("unduhan", "> unduhan", "Buka Riwayat Materi yang Pernah Diunduh"),
        ("absensi", "> absensi", "Buka Absensi Per Matkul"),
        ("ipk", "> ipk", "Buka Projector IPK"),
        ("pdf", "> pdf", "Buka Konverter PDF"),
        ("reset", "> reset", "Reset Sesi Portal (jika SPOT/SIAK macet atau 404)"),
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        self._accepted = False
        self.setWindowTitle("Perintah Cepat UPI-Hub")
        self.setFixedWidth(520)
        self.setModal(True)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(8)

        self.inp = QLineEdit()
        self.inp.setCursor(Qt.IBeamCursor)
        self.inp.setPlaceholderText("Ketik perintah atau 'cari <topik>' (misal: cari rekursif)...")
        self.inp.textChanged.connect(self._refresh)
        lay.addWidget(self.inp)

        self.lst = QListWidget()
        self.lst.setCursor(Qt.PointingHandCursor)
        self.lst.setMinimumHeight(270)
        self.lst.itemActivated.connect(self._accept_item)
        self.lst.itemClicked.connect(self._accept_item)
        lay.addWidget(self.lst)

        hint = QLabel("Enter untuk buka · Esc untuk tutup · Ctrl+K / Alt+U")
        hint.setStyleSheet(f"font-size:11px;color:{MUTED};")
        lay.addWidget(hint)

        self._refresh("")
        self.inp.setFocus()

    def _refresh(self, text: str) -> None:
        q = text.strip().lower()
        self.lst.clear()

        if q.startswith("cari ") or q.startswith("> cari "):
            term = re.sub(r"^>?\s*cari\s+", "", text.strip(), flags=re.IGNORECASE)
            it = QListWidgetItem(f"> cari {term}    —    Cari materi \"{term}\"")
            it.setData(Qt.UserRole, ("search", term))
            self.lst.addItem(it)

        for key, label, desc in self.COMMANDS:
            if not q or q in label.lower() or q in desc.lower():
                it = QListWidgetItem(f"{label}    —    {desc}")
                act = "reset" if key == "reset" else "tab"
                it.setData(Qt.UserRole, (act, key))
                self.lst.addItem(it)

        if self.lst.count() > 0:
            self.lst.setCurrentRow(0)

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            cur = self.lst.currentItem()
            if cur:
                self._accept_item(cur)
                return
        if event.key() == Qt.Key_Down:
            row = min(self.lst.count() - 1, self.lst.currentRow() + 1)
            self.lst.setCurrentRow(row)
            return
        if event.key() == Qt.Key_Up:
            row = max(0, self.lst.currentRow() - 1)
            self.lst.setCurrentRow(row)
            return
        super().keyPressEvent(event)

    def _accept_item(self, item: QListWidgetItem) -> None:
        if self._accepted or item is None:
            return
        data = item.data(Qt.UserRole)
        if not data:
            return
        self._accepted = True
        act, arg = data
        self.accept()
        self.commandChosen.emit(act, arg)
