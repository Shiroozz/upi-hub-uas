"""View utilitas: Konverter PDF lokal (dengan Live Preview QPainter) dan Pengaturan Akun DPAPI."""
import os
import subprocess

from PySide6.QtCore import QObject, QPointF, QRectF, QThread, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QImageReader, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

import config
import credentials
import engine_bridge
import pdf_tools
import store
from ui_qt.portal_panel import PortalPanel
from ui_qt.theme import BORDER, BORDER_STRONG, HERO_BLUE, MUTED, SUCCESS, TEXT, TEXT_SOFT
from ui_qt.widgets import SectionCard


def _set_btn_cursor(*widgets) -> None:
    for w in widgets:
        w.setCursor(Qt.PointingHandCursor)


def _set_input_cursor(*widgets) -> None:
    for w in widgets:
        w.setCursor(Qt.IBeamCursor)


class _PdfPreviewCanvas(QWidget):
    """Canvas QPainter murni untuk pratinjau lembar kertas PDF (Mode Gambar & Teks)."""

    def __init__(self, mode: str = "image", parent=None):
        super().__init__(parent)
        self._mode = mode
        self._page_size = "a4"
        self._orientation = "auto"
        self._margin = "small"

        # State mode gambar
        self._image_path = ""
        self._cached_path = ""
        self._pixmap = QPixmap()
        self._load_error = False
        self._page_idx = 0
        self._total_pages = 0

        # State mode teks
        self._title_lines = []
        self._first_page_lines = []
        self._estimated_pages = 0
        self._font_name = "helvetica"
        self._font_size = 11
        self._text_pw = 595.28
        self._text_ph = 841.89
        self._text_margin = 40.0
        self._text_leading = 11 * 1.45
        self._title_fs = 15
        self._title_leading = 15 * 1.25

        self._info_text = ""
        self.setMinimumSize(210, 220)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def info_text(self) -> str:
        return self._info_text

    def estimated_pages(self) -> int:
        return self._estimated_pages

    def has_image_pixmap(self) -> bool:
        return not self._pixmap.isNull()

    def _load_pixmap_safe(self, path: str) -> QPixmap:
        if not path or not os.path.isfile(path):
            return QPixmap()
        try:
            reader = QImageReader(path)
            reader.setAutoTransform(True)
            sz = reader.size()
            max_dim = 1200
            if sz.isValid() and (sz.width() > max_dim or sz.height() > max_dim):
                sz.scale(max_dim, max_dim, Qt.KeepAspectRatio)
                reader.setScaledSize(sz)
            qimg = reader.read()
            if not qimg.isNull():
                return QPixmap.fromImage(qimg)
        except Exception:
            pass
        if getattr(pdf_tools, "HAS_PIL", False):
            try:
                im = pdf_tools.Image.open(path)
                im = pdf_tools.ImageOps.exif_transpose(im)
                im.thumbnail((1200, 1200))
                if im.mode != "RGBA":
                    im = im.convert("RGBA")
                raw = im.tobytes("raw", "RGBA")
                qimg = QImage(
                    raw, im.width, im.height, im.width * 4, QImage.Format_RGBA8888
                ).copy()
                return QPixmap.fromImage(qimg)
            except Exception:
                return QPixmap()
        return QPixmap(path)

    def set_image_preview(
        self,
        path: str,
        page_size: str = "a4",
        orientation: str = "auto",
        margin: str = "small",
        page_idx: int = 1,
        total_pages: int = 0,
    ) -> str:
        self._mode = "image"
        self._page_size = (page_size or "a4").strip().lower()
        self._orientation = (orientation or "auto").strip().lower()
        self._margin = (margin or "small").strip().lower()
        self._page_idx = max(0, int(page_idx))
        self._total_pages = max(0, int(total_pages))

        if not path or self._total_pages <= 0:
            self._image_path = ""
            self._cached_path = ""
            self._pixmap = QPixmap()
            self._load_error = False
            self._info_text = "Belum ada gambar · Tambahkan gambar untuk pratinjau"
        else:
            self._image_path = path
            if path != self._cached_path or self._pixmap.isNull():
                self._pixmap = self._load_pixmap_safe(path)
                self._cached_path = path
            self._load_error = self._pixmap.isNull()
            disp_idx = min(max(1, self._page_idx), self._total_pages)
            size_label = self._page_size.upper()
            self._info_text = f"Pratinjau Halaman {disp_idx} / {self._total_pages} · {size_label}"

        self.update()
        return self._info_text

    def set_text_preview(
        self,
        title: str,
        text: str,
        page_size: str = "a4",
        font_name: str = "helvetica",
        font_size: int = 11,
    ) -> int:
        self._mode = "text"
        size_key = (page_size or "a4").strip().lower()
        pw, ph = pdf_tools.PAGE_SIZES.get(size_key, pdf_tools.PAGE_SIZES["a4"])
        m_pt = max(24.0, pdf_tools.MARGINS.get("medium", 40.0))
        fs = max(8, min(int(font_size or 11), 24))
        font_key = (font_name or "helvetica").strip().lower()
        is_mono = font_key in ("courier", "mono", "monospace")
        char_w = fs * (0.60 if is_mono else 0.50)
        max_chars = max(20, int((pw - 2 * m_pt) / char_w))
        leading = fs * 1.45

        self._page_size = size_key
        self._font_name = font_key
        self._font_size = fs
        self._text_pw = pw
        self._text_ph = ph
        self._text_margin = m_pt
        self._text_leading = leading

        title_clean = (title or "").strip()
        body_raw = text or ""
        if not title_clean and not body_raw.strip():
            self._title_lines = []
            self._first_page_lines = []
            self._estimated_pages = 0
            self._info_text = "Pratinjau Halaman 1 · Estimasi 0 halaman"
            self.update()
            return 0

        lines = []
        for raw_line in body_raw.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
            expanded = raw_line.replace("\t", "    ")
            lines.extend(pdf_tools._wrap_line(expanded, max_chars))

        title_fs = fs + 4
        title_leading = title_fs * 1.25
        title_char_w = title_fs * (0.60 if is_mono else 0.54)
        title_max_chars = max(12, int((pw - 2 * m_pt) / title_char_w))
        title_lines = []
        if title_clean:
            for tline in title_clean.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
                t_exp = tline.replace("\t", "    ").strip()
                if t_exp:
                    title_lines.extend(pdf_tools._wrap_line(t_exp, title_max_chars))
        title_block_h = (
            title_fs + (len(title_lines) - 1) * title_leading + 18.0
            if title_lines else 0.0
        )

        footer_space = 26.0
        pages_lines = []
        idx = 0
        while idx < len(lines):
            top_offset = title_block_h if (idx == 0 and title_lines) else 0.0
            usable_h = ph - 2 * m_pt - footer_space - top_offset
            per_page = max(1, int((usable_h - fs) // leading) + 1) if usable_h >= fs else 1
            pages_lines.append(lines[idx:idx + per_page])
            idx += per_page

        if not pages_lines:
            pages_lines = [[""]]

        self._title_fs = title_fs
        self._title_leading = title_leading
        self._title_lines = title_lines
        self._first_page_lines = pages_lines[0]
        self._estimated_pages = len(pages_lines)
        self._info_text = f"Pratinjau Halaman 1 · Estimasi {self._estimated_pages} halaman"
        self.update()
        return self._estimated_pages

    def _compute_paper_dims(self) -> tuple:
        if self._mode == "text":
            return self._text_pw, self._text_ph, self._text_margin

        m_pt = pdf_tools.MARGINS.get(self._margin, 20.0)
        if self._page_size == "fit" and not self._pixmap.isNull():
            iw = float(max(1, self._pixmap.width()))
            ih = float(max(1, self._pixmap.height()))
            sc = min(1.0, 595.28 / iw)
            return iw * sc + 2 * m_pt, ih * sc + 2 * m_pt, m_pt

        bw, bh = pdf_tools.PAGE_SIZES.get(self._page_size, pdf_tools.PAGE_SIZES["a4"])
        is_land = self._orientation == "landscape" or (
            self._orientation == "auto"
            and not self._pixmap.isNull()
            and self._pixmap.width() > self._pixmap.height()
        )
        if is_land:
            return max(bw, bh), min(bw, bh), m_pt
        return min(bw, bh), max(bw, bh), m_pt

    def _qt_font(self, pixel_size: float, bold: bool = False) -> QFont:
        if self._font_name in ("courier", "mono", "monospace"):
            f = QFont("Courier New")
            f.setStyleHint(QFont.Monospace)
        elif self._font_name in ("times", "times-roman", "serif"):
            f = QFont("Times New Roman")
            f.setStyleHint(QFont.Serif)
        else:
            f = QFont("Arial")
            f.setStyleHint(QFont.SansSerif)
        f.setPixelSize(max(1, int(round(pixel_size))))
        f.setBold(bold)
        return f

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.TextAntialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)

        outer = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        p.setBrush(QColor("#F1F5F9"))
        p.setPen(QPen(QColor(BORDER), 1.0))
        p.drawRoundedRect(outer, 8.0, 8.0)

        pw, ph, m_pt = self._compute_paper_dims()
        pad = 16.0
        avail_w = max(40.0, outer.width() - 2 * pad)
        avail_h = max(40.0, outer.height() - 2 * pad)
        scale = min(avail_w / max(pw, 1.0), avail_h / max(ph, 1.0))
        sheet_w = pw * scale
        sheet_h = ph * scale
        sheet_x = outer.x() + (outer.width() - sheet_w) / 2.0
        sheet_y = outer.y() + (outer.height() - sheet_h) / 2.0
        paper = QRectF(sheet_x, sheet_y, sheet_w, sheet_h)

        # Bayangan tipis berlapis di belakang lembar kertas
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(15, 23, 42, 14))
        p.drawRoundedRect(paper.translated(3.0, 5.0), 3.0, 3.0)
        p.setBrush(QColor(15, 23, 42, 22))
        p.drawRoundedRect(paper.translated(1.5, 2.5), 2.5, 2.5)

        # Lembar kertas putih + border tipis
        p.setBrush(QColor("#FFFFFF"))
        p.setPen(QPen(QColor(BORDER_STRONG), 1.0))
        p.drawRect(paper)

        # Garis margin halus
        if m_pt > 0.0:
            m_px = m_pt * scale
            margin_rect = paper.adjusted(m_px, m_px, -m_px, -m_px)
            if margin_rect.width() > 6 and margin_rect.height() > 6:
                dash_pen = QPen(QColor(148, 163, 184, 115), 0.8, Qt.DashLine)
                p.setPen(dash_pen)
                p.setBrush(Qt.NoBrush)
                p.drawRect(margin_rect)

        if self._mode == "image":
            self._paint_image_content(p, paper, pw, ph, m_pt, scale)
        else:
            self._paint_text_content(p, paper, pw, ph, m_pt, scale)

    def _paint_image_content(
        self,
        p: QPainter,
        paper: QRectF,
        pw: float,
        ph: float,
        m_pt: float,
        scale: float,
    ) -> None:
        if not self._image_path or self._total_pages <= 0:
            self._paint_empty_placeholder(
                p,
                paper,
                "Tambahkan gambar untuk melihat pratinjau halaman PDF",
                is_image=True,
            )
            return

        if self._load_error or self._pixmap.isNull():
            self._paint_empty_placeholder(
                p,
                paper,
                "Gagal memuat pratinjau gambar terpilih",
                is_image=True,
            )
            return

        iw = float(max(1, self._pixmap.width()))
        ih = float(max(1, self._pixmap.height()))
        avail_w = max(10.0, pw - 2 * m_pt)
        avail_h = max(10.0, ph - 2 * m_pt)
        img_scale = min(avail_w / iw, avail_h / ih)
        dw = iw * img_scale * scale
        dh = ih * img_scale * scale
        dx = paper.x() + (paper.width() - dw) / 2.0
        dy = paper.y() + (paper.height() - dh) / 2.0
        target = QRectF(dx, dy, dw, dh)

        p.save()
        p.setClipRect(paper.adjusted(1.0, 1.0, -1.0, -1.0))
        p.drawPixmap(target, self._pixmap, QRectF(self._pixmap.rect()))
        p.restore()

    def _paint_text_content(
        self,
        p: QPainter,
        paper: QRectF,
        pw: float,
        ph: float,
        m_pt: float,
        scale: float,
    ) -> None:
        if self._estimated_pages <= 0:
            self._paint_empty_placeholder(
                p,
                paper,
                "Ketik teks atau catatan untuk melihat pratinjau halaman PDF",
                is_image=False,
            )
            return

        p.save()
        p.setClipRect(paper.adjusted(1.0, 1.0, -1.0, -1.0))
        p.translate(paper.topLeft())
        p.scale(scale, scale)

        y = m_pt
        content_w = max(10.0, pw - 2 * m_pt)
        if self._title_lines:
            p.setFont(self._qt_font(self._title_fs, bold=True))
            p.setPen(QColor(TEXT))
            for tline in self._title_lines:
                p.drawText(
                    QRectF(m_pt, y, content_w, self._title_leading * 1.15),
                    Qt.AlignLeft | Qt.AlignTop,
                    tline,
                )
                y += self._title_leading
            y += 4.0
            p.setPen(QPen(QColor("#CBD5E1"), 0.9))
            p.drawLine(QPointF(m_pt, y), QPointF(pw - m_pt, y))
            y += 12.0

        p.setFont(self._qt_font(self._font_size, bold=False))
        p.setPen(QColor("#1E293B"))
        max_y = ph - m_pt - 20.0
        for line in self._first_page_lines:
            if y > max_y:
                break
            p.drawText(
                QRectF(m_pt, y, content_w, self._text_leading * 1.15),
                Qt.AlignLeft | Qt.AlignTop,
                line,
            )
            y += self._text_leading

        # Footer nomor halaman identik dengan hasil pdf_tools.text_to_pdf
        foot = f"Halaman 1 / {self._estimated_pages}"
        p.setFont(self._qt_font(9.0, bold=False))
        p.setPen(QColor(MUTED))
        p.drawText(
            QRectF(m_pt, ph - m_pt * 0.78, content_w, 16.0),
            Qt.AlignHCenter | Qt.AlignVCenter,
            foot,
        )
        p.restore()

    def _paint_empty_placeholder(
        self, p: QPainter, paper: QRectF, message: str, is_image: bool
    ) -> None:
        p.save()
        p.setClipRect(paper.adjusted(2.0, 2.0, -2.0, -2.0))
        cx = paper.center().x()
        cy = paper.center().y() - 18.0

        icon_w = min(44.0, paper.width() * 0.24)
        icon_h = icon_w * 0.78
        box = QRectF(cx - icon_w / 2.0, cy - icon_h / 2.0, icon_w, icon_h)

        p.setPen(QPen(QColor("#94A3B8"), 1.3))
        p.setBrush(QColor("#F8FAFC"))
        p.drawRoundedRect(box, 5.0, 5.0)

        if is_image:
            # Ikon gunung & matahari sederhana via QPainter
            sun_r = icon_w * 0.10
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(HERO_BLUE))
            p.drawEllipse(QPointF(box.left() + icon_w * 0.30, box.top() + icon_h * 0.32), sun_r, sun_r)
            path = QPainterPath()
            path.moveTo(box.left() + 4.0, box.bottom() - 3.0)
            path.lineTo(box.left() + icon_w * 0.36, box.top() + icon_h * 0.52)
            path.lineTo(box.left() + icon_w * 0.56, box.bottom() - icon_h * 0.28)
            path.lineTo(box.left() + icon_w * 0.74, box.top() + icon_h * 0.44)
            path.lineTo(box.right() - 4.0, box.bottom() - 3.0)
            path.closeSubpath()
            p.setBrush(QColor("#CBD5E1"))
            p.drawPath(path)
        else:
            # Garis dokumen teks sederhana via QPainter
            p.setPen(QPen(QColor("#94A3B8"), 1.6))
            for idx_l, frac in enumerate((0.55, 0.78, 0.68)):
                ly = box.top() + icon_h * (0.28 + idx_l * 0.22)
                p.drawLine(QPointF(box.left() + 6.0, ly), QPointF(box.left() + 6.0 + (icon_w - 12.0) * frac, ly))

        txt_rect = QRectF(
            paper.left() + 14.0,
            box.bottom() + 10.0,
            max(20.0, paper.width() - 28.0),
            64.0,
        )
        font = QFont("Segoe UI", 9)
        p.setFont(font)
        p.setPen(QColor(MUTED))
        p.drawText(txt_rect, Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, message)
        p.restore()


class _PdfImageWorker(QObject):
    finished = Signal(bool, str, int, str)
    done = Signal()

    def __init__(self, paths: list, out_path: str, page_size: str, orientation: str, margin: str):
        super().__init__()
        self.paths = list(paths)
        self.out_path = out_path
        self.page_size = page_size
        self.orientation = orientation
        self.margin = margin
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:
        try:
            items = []
            for p in self.paths[:50]:
                if self._cancelled:
                    return
                with open(p, "rb") as f:
                    items.append({"name": os.path.basename(p), "bytes": f.read()})
            if self._cancelled:
                return
            pdf_bytes, pages = pdf_tools.images_to_pdf(
                items,
                page_size=self.page_size,
                orientation=self.orientation,
                margin=self.margin,
                cancel_check=lambda: self._cancelled,
            )
            if self._cancelled:
                return
            with open(self.out_path, "wb") as f:
                f.write(pdf_bytes)
            if not self._cancelled:
                self.finished.emit(True, self.out_path, pages, "")
        except InterruptedError:
            return
        except Exception as e:
            if not self._cancelled:
                self.finished.emit(False, self.out_path, 0, str(e))
        finally:
            self.done.emit()


class PdfView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._image_paths = []
        self._img_thread = None
        self._img_worker = None
        self._closing = False

        self._txt_preview_timer = QTimer(self)
        self._txt_preview_timer.setSingleShot(True)
        self._txt_preview_timer.setInterval(120)
        self._txt_preview_timer.timeout.connect(self._update_text_preview)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)

        self.tabs = QTabWidget()
        lay.addWidget(self.tabs)

        # ── Tab 1: Gambar ke PDF (2 Kolom: Kontrol + Live Preview) ──────────
        img_scroll = QScrollArea()
        img_scroll.setWidgetResizable(True)
        img_scroll.setFrameShape(QFrame.NoFrame)
        img_tab = QWidget()
        il = QVBoxLayout(img_tab)
        il.setContentsMargins(10, 10, 10, 10)
        il.setSpacing(8)
        img_scroll.setWidget(img_tab)

        img_split = QSplitter(Qt.Horizontal)
        img_split.setChildrenCollapsible(False)
        img_split.setHandleWidth(8)

        card1 = SectionCard("Gabungkan Gambar ke PDF", "PNG, JPEG, WEBP, BMP, dan GIF.")
        bar1 = QHBoxLayout()
        bar1.setSpacing(4)
        btn_pick = QPushButton("Tambah")
        btn_pick.setObjectName("BlueBtn")
        btn_pick.clicked.connect(self._pick_images)
        btn_up = QPushButton("Naik")
        btn_up.clicked.connect(lambda: self._move_image(-1))
        btn_down = QPushButton("Turun")
        btn_down.clicked.connect(lambda: self._move_image(1))
        btn_rem = QPushButton("Hapus")
        btn_rem.clicked.connect(self._remove_selected_image)
        btn_clr = QPushButton("Kosongkan")
        btn_clr.clicked.connect(self._clear_images)
        _set_btn_cursor(btn_pick, btn_up, btn_down, btn_rem, btn_clr)
        for b in (btn_pick, btn_up, btn_down, btn_rem, btn_clr):
            b.setStyleSheet("padding: 5px 8px;")
            bar1.addWidget(b)
        bar1.addStretch()
        card1.main_layout.addLayout(bar1)

        self.lst_images = QListWidget()
        self.lst_images.setMinimumHeight(110)
        self.lst_images.currentRowChanged.connect(lambda _row: self._update_image_preview())
        card1.main_layout.addWidget(self.lst_images, 1)

        opt1 = QHBoxLayout()
        opt1.setSpacing(8)
        self.cb_img_size = QComboBox()
        self.cb_img_size.addItems(["a4", "f4", "letter", "fit"])
        self.cb_img_ori = QComboBox()
        self.cb_img_ori.addItems(["auto", "portrait", "landscape"])
        self.cb_img_margin = QComboBox()
        self.cb_img_margin.addItems(["small", "none", "medium"])
        _set_btn_cursor(self.cb_img_size, self.cb_img_ori, self.cb_img_margin)
        self.cb_img_size.currentTextChanged.connect(lambda _: self._update_image_preview())
        self.cb_img_ori.currentTextChanged.connect(lambda _: self._update_image_preview())
        self.cb_img_margin.currentTextChanged.connect(lambda _: self._update_image_preview())
        for lbl_txt, cb in (
            ("Ukuran", self.cb_img_size),
            ("Orientasi", self.cb_img_ori),
            ("Margin", self.cb_img_margin),
        ):
            col_opt = QVBoxLayout()
            col_opt.setSpacing(2)
            lbl_o = QLabel(lbl_txt)
            lbl_o.setStyleSheet(f"font-size:11px;color:{MUTED};font-weight:600;")
            col_opt.addWidget(lbl_o)
            col_opt.addWidget(cb)
            opt1.addLayout(col_opt, 1)
        card1.main_layout.addLayout(opt1)

        opt2 = QHBoxLayout()
        opt2.setSpacing(6)
        self.inp_img_out = QLineEdit("gambar-ke-pdf.pdf")
        _set_input_cursor(self.inp_img_out)
        self.btn_make_img = QPushButton("Simpan PDF...")
        self.btn_make_img.setObjectName("PrimaryBtn")
        _set_btn_cursor(self.btn_make_img)
        self.btn_make_img.clicked.connect(self._convert_images)
        opt2.addWidget(self.inp_img_out, 1)
        opt2.addWidget(self.btn_make_img)
        card1.main_layout.addLayout(opt2)

        self.lbl_img_status = QLabel("")
        self.lbl_img_status.setStyleSheet(f"font-size:12px;color:{MUTED};")
        self.lbl_img_status.setWordWrap(True)
        self.lbl_img_status.setVisible(False)
        card1.main_layout.addWidget(self.lbl_img_status)

        preview_card1 = SectionCard("Pratinjau PDF")
        self.lbl_img_preview_info = QLabel("Belum ada gambar · Tambahkan gambar untuk pratinjau")
        self.lbl_img_preview_info.setStyleSheet(f"font-size:12px;color:{TEXT_SOFT};font-weight:600;")
        self.lbl_img_preview_info.setWordWrap(True)
        preview_card1.main_layout.addWidget(self.lbl_img_preview_info)

        self.img_preview_canvas = _PdfPreviewCanvas(mode="image")
        preview_card1.main_layout.addWidget(self.img_preview_canvas, 1)

        nav_row = QHBoxLayout()
        nav_row.setSpacing(6)
        self.btn_prev_img = QPushButton("◀ Sebelumnya")
        self.btn_prev_img.setStyleSheet("padding: 5px 8px;")
        self.btn_prev_img.clicked.connect(lambda: self._step_image_preview(-1))
        self.lbl_img_page = QLabel("Hal 0 / 0")
        self.lbl_img_page.setAlignment(Qt.AlignCenter)
        self.lbl_img_page.setStyleSheet(f"font-size:12px;color:{TEXT_SOFT};font-weight:700;")
        self.btn_next_img = QPushButton("Berikutnya ▶")
        self.btn_next_img.setStyleSheet("padding: 5px 8px;")
        self.btn_next_img.clicked.connect(lambda: self._step_image_preview(1))
        _set_btn_cursor(self.btn_prev_img, self.btn_next_img)
        nav_row.addWidget(self.btn_prev_img)
        nav_row.addWidget(self.lbl_img_page, 1)
        nav_row.addWidget(self.btn_next_img)
        preview_card1.main_layout.addLayout(nav_row)

        img_split.addWidget(card1)
        img_split.addWidget(preview_card1)
        img_split.setStretchFactor(0, 5)
        img_split.setStretchFactor(1, 4)
        il.addWidget(img_split, 1)
        self.tabs.addTab(img_scroll, "Gambar ke PDF")

        # ── Tab 2: Teks / Kode ke PDF (2 Kolom: Editor + Live Preview Hal. 1) ──
        txt_scroll = QScrollArea()
        txt_scroll.setWidgetResizable(True)
        txt_scroll.setFrameShape(QFrame.NoFrame)
        txt_tab = QWidget()
        tl = QVBoxLayout(txt_tab)
        tl.setContentsMargins(10, 10, 10, 10)
        tl.setSpacing(8)
        txt_scroll.setWidget(txt_tab)

        txt_split = QSplitter(Qt.Horizontal)
        txt_split.setChildrenCollapsible(False)
        txt_split.setHandleWidth(8)

        card2 = SectionCard("Teks / Kode ke PDF")
        row_meta = QHBoxLayout()
        row_meta.setSpacing(6)
        self.inp_txt_title = QLineEdit()
        self.inp_txt_title.setPlaceholderText("Judul dokumen (opsional)...")
        _set_input_cursor(self.inp_txt_title)
        self.cb_txt_size = QComboBox()
        self.cb_txt_size.addItems(["a4", "f4", "letter"])
        self.cb_txt_font = QComboBox()
        self.cb_txt_font.addItems(["helvetica", "courier", "times"])
        self.sp_txt_size = QSpinBox()
        self.sp_txt_size.setRange(8, 24)
        self.sp_txt_size.setValue(11)
        self.sp_txt_size.setSuffix(" pt")
        _set_btn_cursor(self.cb_txt_size, self.cb_txt_font)

        self.inp_txt_title.textChanged.connect(self._schedule_text_preview)
        self.cb_txt_size.currentTextChanged.connect(lambda _: self._update_text_preview())
        self.cb_txt_font.currentTextChanged.connect(lambda _: self._update_text_preview())
        self.sp_txt_size.valueChanged.connect(lambda _: self._update_text_preview())

        row_meta.addWidget(self.inp_txt_title, 1)
        row_meta.addWidget(self.cb_txt_size)
        row_meta.addWidget(self.cb_txt_font)
        row_meta.addWidget(self.sp_txt_size)
        card2.main_layout.addLayout(row_meta)

        self.txt_body = QPlainTextEdit()
        self.txt_body.setPlaceholderText("Tempel catatan kuliah atau potongan kode di sini...")
        self.txt_body.setMinimumHeight(180)
        _set_input_cursor(self.txt_body)
        self.txt_body.textChanged.connect(self._schedule_text_preview)
        card2.main_layout.addWidget(self.txt_body, 1)

        row_save = QHBoxLayout()
        row_save.setSpacing(6)
        self.inp_txt_out = QLineEdit("dokumen-teks.pdf")
        _set_input_cursor(self.inp_txt_out)
        self.btn_make_txt = QPushButton("Simpan PDF...")
        self.btn_make_txt.setObjectName("PrimaryBtn")
        _set_btn_cursor(self.btn_make_txt)
        self.btn_make_txt.clicked.connect(self._convert_text)
        row_save.addWidget(self.inp_txt_out, 1)
        row_save.addWidget(self.btn_make_txt)
        card2.main_layout.addLayout(row_save)

        preview_card2 = SectionCard("Pratinjau Halaman 1")
        self.lbl_txt_preview_info = QLabel("Pratinjau Halaman 1 · Estimasi 0 halaman")
        self.lbl_txt_preview_info.setStyleSheet(f"font-size:12px;color:{TEXT_SOFT};font-weight:600;")
        self.lbl_txt_preview_info.setWordWrap(True)
        preview_card2.main_layout.addWidget(self.lbl_txt_preview_info)

        self.txt_preview_canvas = _PdfPreviewCanvas(mode="text")
        preview_card2.main_layout.addWidget(self.txt_preview_canvas, 1)

        txt_split.addWidget(card2)
        txt_split.addWidget(preview_card2)
        txt_split.setStretchFactor(0, 5)
        txt_split.setStretchFactor(1, 4)
        tl.addWidget(txt_split, 1)
        self.tabs.addTab(txt_scroll, "Teks / Kode ke PDF")

        self._update_image_preview()
        self._update_text_preview()

    def _schedule_text_preview(self) -> None:
        if not self._closing:
            self._txt_preview_timer.start()

    def _update_text_preview(self) -> None:
        self.txt_preview_canvas.set_text_preview(
            title=self.inp_txt_title.text(),
            text=self.txt_body.toPlainText(),
            page_size=self.cb_txt_size.currentText(),
            font_name=self.cb_txt_font.currentText(),
            font_size=self.sp_txt_size.value(),
        )
        self.lbl_txt_preview_info.setText(self.txt_preview_canvas.info_text())

    def _update_image_preview(self) -> None:
        total = len(self._image_paths)
        if total == 0:
            info = self.img_preview_canvas.set_image_preview(
                "",
                self.cb_img_size.currentText(),
                self.cb_img_ori.currentText(),
                self.cb_img_margin.currentText(),
                0,
                0,
            )
            self.lbl_img_preview_info.setText(info)
            self.lbl_img_page.setText("Hal 0 / 0")
            self.btn_prev_img.setEnabled(False)
            self.btn_next_img.setEnabled(False)
            return

        row = self.lst_images.currentRow()
        if row < 0 or row >= total:
            row = 0
            self.lst_images.blockSignals(True)
            self.lst_images.setCurrentRow(0)
            self.lst_images.blockSignals(False)

        info = self.img_preview_canvas.set_image_preview(
            self._image_paths[row],
            self.cb_img_size.currentText(),
            self.cb_img_ori.currentText(),
            self.cb_img_margin.currentText(),
            row + 1,
            total,
        )
        self.lbl_img_preview_info.setText(info)
        self.lbl_img_page.setText(f"Hal {row + 1} / {total}")
        self.btn_prev_img.setEnabled(row > 0)
        self.btn_next_img.setEnabled(row < total - 1)

    def _step_image_preview(self, delta: int) -> None:
        total = len(self._image_paths)
        if total <= 0:
            return
        row = self.lst_images.currentRow()
        if row < 0:
            row = 0
        nxt = max(0, min(total - 1, row + delta))
        self.lst_images.setCurrentRow(nxt)

    def _refresh_image_list(self, select_row: int = -1) -> None:
        self.lst_images.blockSignals(True)
        self.lst_images.clear()
        for p in self._image_paths:
            self.lst_images.addItem(os.path.basename(p))
        if 0 <= select_row < len(self._image_paths):
            self.lst_images.setCurrentRow(select_row)
        elif self._image_paths:
            self.lst_images.setCurrentRow(0)
        self.lst_images.blockSignals(False)
        self._update_image_preview()

    def _pick_images(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self, "Pilih Gambar", "", "Gambar (*.png *.jpg *.jpeg *.webp *.bmp *.gif)"
        )
        if files:
            self._image_paths.extend(files)
            self._refresh_image_list(len(self._image_paths) - 1)
            if len(self._image_paths) > 50:
                msg = (
                    f"Anda memilih {len(self._image_paths)} gambar. "
                    "Konverter memproses maksimal 50 gambar pertama per berkas PDF."
                )
                self.lbl_img_status.setText(msg)
                self.lbl_img_status.setStyleSheet("font-size:12px;color:#B45309;font-weight:600;")
                self.lbl_img_status.setVisible(True)
                QMessageBox.information(self, "UPI-Hub", msg)

    def _move_image(self, delta: int) -> None:
        row = self.lst_images.currentRow()
        nxt = row + delta
        if row < 0 or nxt < 0 or nxt >= len(self._image_paths):
            return
        self._image_paths[row], self._image_paths[nxt] = self._image_paths[nxt], self._image_paths[row]
        self._refresh_image_list(nxt)

    def _remove_selected_image(self) -> None:
        row = self.lst_images.currentRow()
        if 0 <= row < len(self._image_paths):
            self._image_paths.pop(row)
            self._refresh_image_list(min(row, len(self._image_paths) - 1))

    def _clear_images(self) -> None:
        self._image_paths.clear()
        self._refresh_image_list(-1)

    def _convert_images(self) -> None:
        if self._img_thread is not None and self._img_thread.isRunning():
            return
        if not self._image_paths:
            QMessageBox.information(self, "UPI-Hub", "Pilih minimal 1 gambar terlebih dahulu.")
            return
        if len(self._image_paths) > 50:
            QMessageBox.information(
                self,
                "UPI-Hub",
                f"Terdapat {len(self._image_paths)} gambar di daftar. Hanya 50 gambar pertama yang akan dikonversi ke PDF.",
            )
        default_name = pdf_tools.sanitize_filename(self.inp_img_out.text().strip() or "gambar-ke-pdf.pdf")
        out, _ = QFileDialog.getSaveFileName(self, "Simpan PDF", default_name, "PDF (*.pdf)")
        if not out:
            return
        self.btn_make_img.setEnabled(False)
        self.btn_make_img.setText("Mengonversi...")
        self.lbl_img_status.setText(f"Mengonversi {min(len(self._image_paths), 50)} gambar ke PDF...")
        self.lbl_img_status.setStyleSheet(f"font-size:12px;color:{TEXT_SOFT};font-weight:600;")
        self.lbl_img_status.setVisible(True)

        thread = QThread(self)
        worker = _PdfImageWorker(
            self._image_paths,
            out,
            self.cb_img_size.currentText(),
            self.cb_img_ori.currentText(),
            self.cb_img_margin.currentText(),
        )
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.finished.connect(self._on_images_converted)
        worker.done.connect(thread.quit)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._on_img_thread_done)
        self._img_thread = thread
        self._img_worker = worker
        thread.start()

    def _on_img_thread_done(self) -> None:
        self._img_thread = None
        self._img_worker = None

    def _on_images_converted(self, ok: bool, out: str, pages: int, err: str) -> None:
        if self._closing:
            return
        self.btn_make_img.setEnabled(True)
        self.btn_make_img.setText("Simpan PDF...")
        if ok:
            self.lbl_img_status.setText(f"Selesai: {pages} halaman tersimpan ke {os.path.basename(out)}")
            self.lbl_img_status.setStyleSheet(f"font-size:12px;color:{SUCCESS};font-weight:600;")
            QMessageBox.information(self, "UPI-Hub", f"PDF berhasil disimpan ({pages} halaman):\n{out}")
        else:
            self.lbl_img_status.setText(f"Gagal membuat PDF: {err}")
            self.lbl_img_status.setStyleSheet("font-size:12px;color:#DC2626;font-weight:600;")
            QMessageBox.warning(self, "UPI-Hub", f"Gagal membuat PDF: {err}")

    def shutdown(self) -> None:
        self._closing = True
        if self._txt_preview_timer.isActive():
            self._txt_preview_timer.stop()
        worker = self._img_worker
        thread = self._img_thread
        if worker is not None:
            worker.cancel()
            try:
                worker.finished.disconnect(self._on_images_converted)
            except Exception:
                pass
        if thread is not None and thread.isRunning():
            thread.quit()
            thread.wait(5000)

    def _convert_text(self) -> None:
        txt = self.txt_body.toPlainText()
        if not txt.strip():
            QMessageBox.information(self, "UPI-Hub", "Isi teks dokumen terlebih dahulu.")
            return
        default_name = pdf_tools.sanitize_filename(self.inp_txt_out.text().strip() or "dokumen-teks.pdf")
        out, _ = QFileDialog.getSaveFileName(self, "Simpan PDF", default_name, "PDF (*.pdf)")
        if not out:
            return
        try:
            pdf_bytes, pages = pdf_tools.text_to_pdf(
                text=txt,
                title=self.inp_txt_title.text().strip(),
                page_size=self.cb_txt_size.currentText(),
                margin="medium",
                font=self.cb_txt_font.currentText(),
                font_size=self.sp_txt_size.value(),
            )
            with open(out, "wb") as f:
                f.write(pdf_bytes)
            QMessageBox.information(self, "UPI-Hub", f"PDF berhasil disimpan ({pages} halaman):\n{out}")
        except Exception as e:
            QMessageBox.warning(self, "UPI-Hub", f"Gagal membuat PDF: {e}")


class SettingsView(QWidget):
    credentialsUpdated = Signal()
    accountDataCleared = Signal()
    backToDash = Signal()
    restartRequested = Signal()

    def __init__(self, get_store, save_store, parent=None):
        super().__init__(parent)
        self.get_store = get_store
        self.save_store = save_store

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        outer.addWidget(scroll)

        host = QWidget()
        lay = QVBoxLayout(host)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)
        scroll.setWidget(host)

        card = SectionCard(
            "Pengaturan Akun SSO UPI (DPAPI Terenkripsi)",
            "NIM dan kata sandi dienkripsi dengan Windows DPAPI (CryptProtectData) dan hanya tersimpan lokal di perangkat ini.",
        )
        btn_back = QPushButton("Kembali ke Dashboard")
        _set_btn_cursor(btn_back)
        btn_back.clicked.connect(self.backToDash.emit)
        card.header_layout.addWidget(btn_back)

        self.lbl_status = QLabel("")
        self.lbl_status.setStyleSheet(f"font-size:12px;color:{TEXT_SOFT};font-weight:600;")
        self.lbl_status.setWordWrap(True)
        card.main_layout.addWidget(self.lbl_status)

        self.inp_nim = QLineEdit()
        self.inp_nim.setPlaceholderText("NIM mahasiswa (misal 2400001)")
        self.inp_pass = QLineEdit()
        self.inp_pass.setPlaceholderText("Kata sandi SSO UPI (wajib diisi saat mengganti NIM)")
        self.inp_pass.setEchoMode(QLineEdit.Password)
        _set_input_cursor(self.inp_nim, self.inp_pass)

        card.main_layout.addWidget(QLabel("NIM:"))
        card.main_layout.addWidget(self.inp_nim)
        card.main_layout.addWidget(QLabel("Kata Sandi SSO:"))
        card.main_layout.addWidget(self.inp_pass)

        row_btn = QHBoxLayout()
        btn_save = QPushButton("Simpan Kredensial")
        btn_save.setObjectName("PrimaryBtn")
        btn_save.clicked.connect(self._save_creds)
        btn_del = QPushButton("Hapus Kredensial")
        btn_del.clicked.connect(self._clear_creds)
        self.btn_reset_account = QPushButton("Hapus Data Akun (Reset Fresh)")
        self.btn_reset_account.setStyleSheet(
            "QPushButton { background-color: #FEF2F2; color: #DC2626; border: 1px solid #FECACA; font-weight: 700; }"
            "QPushButton:hover { background-color: #FEE2E2; color: #B91C1C; border-color: #F87171; }"
            "QPushButton:pressed { background-color: #FECACA; color: #991B1B; border-color: #DC2626; }"
        )
        self.btn_reset_account.clicked.connect(self._reset_account_data)
        _set_btn_cursor(btn_save, btn_del, self.btn_reset_account)
        row_btn.addWidget(btn_save)
        row_btn.addWidget(btn_del)
        row_btn.addStretch()
        row_btn.addWidget(self.btn_reset_account)
        card.main_layout.addLayout(row_btn)

        # Banner konfirmasi restart pasca-simpan akun baru
        self.restart_banner = QFrame()
        self.restart_banner.setObjectName("RestartBanner")
        self.restart_banner.setStyleSheet(
            "QFrame#RestartBanner {"
            "background-color: #EFF6FF;"
            "border: 1px solid #93C5FD;"
            "border-radius: 10px;"
            "}"
        )
        rb_lay = QHBoxLayout(self.restart_banner)
        rb_lay.setContentsMargins(12, 10, 12, 10)
        rb_lay.setSpacing(10)
        self.lbl_restart_hint = QLabel(
            "Kredensial tersimpan. Restart aplikasi agar sesi login SPOT & SIAK langsung memakai akun baru."
        )
        self.lbl_restart_hint.setWordWrap(True)
        self.lbl_restart_hint.setStyleSheet("font-size:12px;color:#1E3A8A;font-weight:600;border:none;background:transparent;")
        self.btn_restart_now = QPushButton("Restart Aplikasi Sekarang")
        self.btn_restart_now.setObjectName("BlueBtn")
        _set_btn_cursor(self.btn_restart_now)
        self.btn_restart_now.clicked.connect(self.restartRequested.emit)
        rb_lay.addWidget(self.lbl_restart_hint, 1)
        rb_lay.addWidget(self.btn_restart_now)
        self.restart_banner.setVisible(False)
        card.main_layout.addWidget(self.restart_banner)

        lay.addWidget(card)

        pref_card = SectionCard("Preferensi & Utilitas Lokal")
        self.cb_notify = QCheckBox("Aktifkan notifikasi pengingat tugas && tenggat ≤ 24 jam")
        _set_btn_cursor(self.cb_notify)
        self.cb_notify.toggled.connect(self._toggle_notify)
        pref_card.main_layout.addWidget(self.cb_notify)

        self.lbl_data_path = QLabel("")
        self.lbl_data_path.setStyleSheet(f"font-size:12px;color:{MUTED};")
        self.lbl_data_path.setWordWrap(True)
        pref_card.main_layout.addWidget(self.lbl_data_path)

        u_row = QHBoxLayout()
        btn_folder = QPushButton("Buka Folder Data")
        btn_folder.clicked.connect(self._open_data_dir)
        btn_cli = QPushButton("Buka Engine CLI (C++)")
        btn_cli.setObjectName("BlueBtn")
        btn_cli.clicked.connect(self._open_engine_cli)
        self.btn_restart_util = QPushButton("Restart Aplikasi")
        self.btn_restart_util.clicked.connect(self.restartRequested.emit)
        _set_btn_cursor(btn_folder, btn_cli, self.btn_restart_util)
        u_row.addWidget(btn_folder)
        u_row.addWidget(btn_cli)
        u_row.addWidget(self.btn_restart_util)
        u_row.addStretch()
        pref_card.main_layout.addLayout(u_row)
        lay.addWidget(pref_card)
        lay.addStretch()

        self.refresh()

    def refresh(self) -> None:
        creds = credentials.load_credentials()
        if creds and creds.get("nim"):
            self.lbl_status.setText(f"Tersimpan aman untuk NIM: {creds['nim']}")
            self.lbl_status.setStyleSheet(f"font-size:12px;color:{SUCCESS};font-weight:700;")
            self.inp_nim.setText(creds["nim"])
        else:
            self.lbl_status.setText("Belum ada kredensial tersimpan.")
            self.lbl_status.setStyleSheet(f"font-size:12px;color:{MUTED};font-weight:600;")

        st = self.get_store()
        self.cb_notify.blockSignals(True)
        self.cb_notify.setChecked(bool(st.get("notify_enabled", True)))
        self.cb_notify.blockSignals(False)
        self.lbl_data_path.setText(f"Lokasi penyimpanan lokal: {store.store_path(st.get('user') or 'default')}")

    def _open_data_dir(self) -> None:
        try:
            os.makedirs(config.DATA_DIR, exist_ok=True)
            os.startfile(config.DATA_DIR)
        except Exception as e:
            QMessageBox.warning(self, "UPI-Hub", f"Gagal membuka folder data:\n{e}")

    def _save_creds(self) -> None:
        nim = self.inp_nim.text().strip()
        pw = self.inp_pass.text()
        if not nim:
            QMessageBox.information(self, "UPI-Hub", "NIM wajib diisi.")
            return
        if not pw:
            existing = credentials.load_credentials()
            if existing and existing.get("password") and existing.get("nim") == nim:
                pw = existing["password"]
            elif existing and existing.get("nim") and existing.get("nim") != nim:
                QMessageBox.information(
                    self,
                    "UPI-Hub",
                    "Anda mengganti NIM ke akun baru. Masukkan kata sandi SSO untuk NIM baru tersebut.",
                )
                return
            else:
                QMessageBox.information(self, "UPI-Hub", "Kata sandi SSO wajib diisi untuk penyimpanan pertama.")
                return
        try:
            ok = credentials.save_credentials(nim, pw)
            if not ok:
                raise RuntimeError("Penyimpanan kredensial DPAPI mengembalikan gagal.")
        except Exception as e:
            QMessageBox.warning(self, "UPI-Hub", f"Gagal menyimpan kredensial:\n{e}")
            return
        self.inp_pass.clear()
        self.refresh()
        self.restart_banner.setVisible(True)
        self.credentialsUpdated.emit()

    def _clear_creds(self) -> None:
        try:
            credentials.clear_credentials()
        except Exception as e:
            QMessageBox.warning(self, "UPI-Hub", f"Gagal menghapus kredensial:\n{e}")
            return
        PortalPanel.clear_session_cookies()
        self.inp_nim.clear()
        self.inp_pass.clear()
        self.restart_banner.setVisible(False)
        self.refresh()
        self.lbl_status.setText("Kredensial tersimpan & sesi login portal (cookie/cache) telah dibersihkan.")
        self.lbl_status.setStyleSheet(f"font-size:12px;color:{SUCCESS};font-weight:600;")
        self.credentialsUpdated.emit()

    def _reset_account_data(self) -> None:
        st = self.get_store()
        cur_user = str(st.get("user") or "default").strip() or "default"
        ans = QMessageBox.warning(
            self,
            "Hapus Data Akun (Reset Fresh)",
            "Hapus seluruh data akun ini dan kembalikan aplikasi seperti baru?\n\n"
            "Yang akan dihapus:\n"
            "• Kredensial SSO tersimpan (creds.dpapi)\n"
            f"• Database JSON lokal akun ini ({os.path.basename(store.store_path(cur_user))})\n"
            "  (tugas, materi, jadwal, absensi, IPK, & riwayat unduhan)\n"
            "• Sesi login / cookie browser SPOT & SIAK\n\n"
            "(File materi yang sudah tersimpan di folder komputer Anda TIDAK ikut dihapus.)",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if ans != QMessageBox.Yes:
            return
        try:
            credentials.clear_credentials()
            store.delete_account_data(cur_user)
        except Exception as e:
            QMessageBox.warning(self, "UPI-Hub", f"Gagal menghapus data akun:\n{e}")
            return
        PortalPanel.clear_session_cookies()
        self.inp_nim.clear()
        self.inp_pass.clear()
        self.restart_banner.setVisible(False)
        self.accountDataCleared.emit()
        self.refresh()
        self.lbl_status.setText("Semua data akun, database JSON, kredensial, dan sesi login telah dihapus (reset fresh).")
        self.lbl_status.setStyleSheet(f"font-size:12px;color:{SUCCESS};font-weight:700;")

    def _toggle_notify(self, checked: bool = None) -> None:
        st = self.get_store()
        st["notify_enabled"] = bool(self.cb_notify.isChecked() if checked is None else checked)
        self.save_store(st)

    def _open_engine_cli(self) -> None:
        exe = config.find_resource("engine.exe")
        if not os.path.isfile(exe):
            QMessageBox.warning(self, "UPI-Hub", "engine.exe belum ditemukan. Jalankan build.bat terlebih dahulu.")
            return
        args = [exe]
        exporter = getattr(engine_bridge, "export_tsv_for_cli", None)
        if callable(exporter):
            try:
                tsv_path = exporter(self.get_store())
                if tsv_path and os.path.isfile(tsv_path):
                    args.append(tsv_path)
            except Exception:
                pass
        try:
            subprocess.Popen(
                args,
                cwd=os.path.dirname(exe),
                creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
            )
        except Exception as e:
            QMessageBox.warning(
                self,
                "UPI-Hub",
                f"Gagal membuka Engine CLI (engine.exe mungkin diblokir antivirus atau tidak dapat dijalankan):\n{e}",
            )
