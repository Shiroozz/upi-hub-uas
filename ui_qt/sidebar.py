"""Sidebar navigasi bulat UPI-Hub (QPainter anti-aliased, menggantikan rail GDI+)."""
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from ui_qt.theme import BORDER, BRAND, BRAND_DARK, BRAND_SOFT, MUTED, SURFACE_ALT, TEXT_SOFT


class NavRail(QWidget):
    actionTriggered = Signal(str)

    BUTTONS = [
        ("ui", "Dash", 94, 18),
        ("siak", "SIAK", 158, 18),
        ("spot", "SPOT", 222, 18),
        ("sync", "Sync", 304, 18),
        ("back", "Back", 368, 18),
        ("reset", "Reset", 432, 18),
        ("settings", "Akun", 496, 18),
    ]

    TOOLTIPS = {
        "ui": "Dashboard Akademik",
        "siak": "Portal SIAK UPI",
        "spot": "Portal SPOT UPI",
        "sync": "Sinkronisasi SPOT Sekarang",
        "back": "Kembali ke halaman sebelumnya (portal aktif / dashboard)",
        "reset": "Reset sesi & muat ulang portal aktif (jika macet atau 404)",
        "settings": "Pengaturan Akun SSO & Utilitas",
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(78)
        self.setMinimumHeight(360)
        self.setMouseTracking(True)
        self.active_portal = "ui"
        self._hover_idx = -1
        self._down_idx = -1
        self._sync_busy = False

    def _compute_layout(self):
        """Hitung posisi vertikal tombol adaptif agar 7 tombol tidak terpotong pada tinggi 420-720 px."""
        h = max(360, self.height() or 600)
        if h >= 560:
            header_h = 58.0
            divider_y = 272.0
            items = [(key, label, float(cy), float(r)) for key, label, cy, r in self.BUTTONS]
            return header_h, divider_y, items

        header_h = max(40.0, min(56.0, h * 0.10))
        top_pad = 8.0
        bottom_pad = 10.0
        group_gap = max(8.0, min(16.0, (h - header_h) * 0.03))
        usable = max(240.0, h - header_h - top_pad - bottom_pad - group_gap)
        slot_h = usable / len(self.BUTTONS)
        r = max(12.0, min(18.0, (slot_h - 20.0) / 2.0))

        items = []
        y = header_h + top_pad + r
        for idx, (key, label, _, _) in enumerate(self.BUTTONS):
            if idx == 3:
                y += group_gap
            items.append((key, label, y, r))
            y += slot_h
        divider_y = ((items[2][2] + r + 17.0) + (items[3][2] - r)) / 2.0
        return header_h, divider_y, items

    def set_active_portal(self, key: str) -> None:
        if self.active_portal != key:
            self.active_portal = key
            self.update()

    def set_sync_busy(self, busy: bool) -> None:
        busy = bool(busy)
        if self._sync_busy != busy:
            self._sync_busy = busy
            self.update()

    def _hit_test(self, pos) -> int:
        w = float(self.width())
        cx = w / 2.0
        _, _, items = self._compute_layout()
        for idx, (_, _, cy, r) in enumerate(items):
            dx = pos.x() - cx
            dy = pos.y() - cy
            in_circle = dx * dx + dy * dy <= (r + 5.0) * (r + 5.0)
            next_top = (items[idx + 1][2] - items[idx + 1][3] - 1.0) if idx + 1 < len(items) else float(self.height())
            lbl_bottom = min(cy + r + 19.0, next_top)
            in_label = (4.0 <= pos.x() <= w - 4.0) and (cy + r - 1.0 <= pos.y() <= lbl_bottom)
            if in_circle or in_label:
                return idx
        return -1

    def mouseMoveEvent(self, event) -> None:
        hit = self._hit_test(event.position())
        if hit != self._hover_idx:
            self._hover_idx = hit
            self.setCursor(Qt.PointingHandCursor if hit != -1 else Qt.ArrowCursor)
            if hit != -1:
                key = self.BUTTONS[hit][0]
                if key == "sync" and self._sync_busy:
                    self.setToolTip("Sinkronisasi SPOT sedang berjalan...")
                else:
                    self.setToolTip(self.TOOLTIPS.get(key, ""))
            else:
                self.setToolTip("")
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover_idx = -1
        self._down_idx = -1
        self.setCursor(Qt.ArrowCursor)
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            hit = self._hit_test(event.position())
            if hit != -1:
                self._down_idx = hit
                self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self._down_idx != -1:
            was = self._down_idx
            self._down_idx = -1
            hit = self._hit_test(event.position())
            self.update()
            if hit == was:
                self.actionTriggered.emit(self.BUTTONS[hit][0])
        super().mouseReleaseEvent(event)

    def _draw_icon(self, p: QPainter, key: str, cx: float, cy: float, color: QColor) -> None:
        pen = QPen(color, 1.85, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)

        if key == "ui":  # 2x2 grid
            p.drawRoundedRect(QRectF(cx - 7.5, cy - 7.5, 6, 6), 1.5, 1.5)
            p.drawRoundedRect(QRectF(cx + 1.5, cy - 7.5, 6, 6), 1.5, 1.5)
            p.drawRoundedRect(QRectF(cx - 7.5, cy + 1.5, 6, 6), 1.5, 1.5)
            p.drawRoundedRect(QRectF(cx + 1.5, cy + 1.5, 6, 6), 1.5, 1.5)
        elif key == "siak":  # graduation cap
            diamond = QPainterPath()
            diamond.moveTo(cx, cy - 7.5)
            diamond.lineTo(cx + 9.0, cy - 2.0)
            diamond.lineTo(cx, cy + 3.0)
            diamond.lineTo(cx - 9.0, cy - 2.0)
            diamond.closeSubpath()
            p.drawPath(diamond)
            p.drawLine(QPointF(cx - 5.0, cy + 1.5), QPointF(cx - 5.0, cy + 6.5))
            p.drawLine(QPointF(cx + 5.0, cy + 1.5), QPointF(cx + 5.0, cy + 6.5))
            p.drawLine(QPointF(cx - 5.0, cy + 6.5), QPointF(cx + 5.0, cy + 6.5))
        elif key == "spot":  # open book
            p.drawRoundedRect(QRectF(cx - 8.0, cy - 6.5, 8.0, 13.0), 1.5, 1.5)
            p.drawRoundedRect(QRectF(cx, cy - 6.5, 8.0, 13.0), 1.5, 1.5)
        elif key == "sync":  # refresh arcs + arrows
            p.drawArc(QRectF(cx - 7.5, cy - 7.5, 15.0, 15.0), 30 * 16, 130 * 16)
            p.drawArc(QRectF(cx - 7.5, cy - 7.5, 15.0, 15.0), 210 * 16, 130 * 16)
            p.drawLine(QPointF(cx + 6.5, cy - 3.5), QPointF(cx + 7.5, cy - 8.0))
            p.drawLine(QPointF(cx + 6.5, cy - 3.5), QPointF(cx + 2.5, cy - 3.5))
            p.drawLine(QPointF(cx - 6.5, cy + 3.5), QPointF(cx - 7.5, cy + 8.0))
            p.drawLine(QPointF(cx - 6.5, cy + 3.5), QPointF(cx - 2.5, cy + 3.5))
        elif key == "back":  # left arrow
            p.drawLine(QPointF(cx + 7.0, cy), QPointF(cx - 7.0, cy))
            p.drawLine(QPointF(cx - 7.0, cy), QPointF(cx - 1.5, cy - 5.5))
            p.drawLine(QPointF(cx - 7.0, cy), QPointF(cx - 1.5, cy + 5.5))
        elif key == "reset":  # counter-clockwise rewind arc + center dot
            p.drawArc(QRectF(cx - 7.2, cy - 7.2, 14.4, 14.4), 220 * 16, 280 * 16)
            p.drawLine(QPointF(cx - 5.5, cy - 4.6), QPointF(cx - 5.5, cy - 8.3))
            p.drawLine(QPointF(cx - 5.5, cy - 4.6), QPointF(cx - 1.8, cy - 4.6))
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawEllipse(QPointF(cx, cy), 2.0, 2.0)
        elif key == "settings":  # user silhouette
            p.drawEllipse(QPointF(cx, cy - 3.5), 3.6, 3.6)
            p.drawArc(QRectF(cx - 7.0, cy + 1.0, 14.0, 10.0), 15 * 16, 150 * 16)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.TextAntialiasing, True)

        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, QColor("#FFFFFF"))

        header_h, divider_y, items = self._compute_layout()

        # Header brand badge
        p.fillRect(QRectF(0, 0, w, header_h), QColor(BRAND_DARK))
        badge_d = min(34.0, header_h - 14.0)
        badge_y = (header_h - badge_d) / 2.0
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 52))
        p.drawEllipse(QRectF((w - badge_d) / 2.0, badge_y, badge_d, badge_d))
        p.setPen(QColor("#FFFFFF"))
        p.setFont(QFont("Segoe UI", 9, QFont.Bold))
        p.drawText(QRectF(0, badge_y, w, badge_d), Qt.AlignCenter, "UPI")

        # Divider lines
        p.setPen(QPen(QColor(BORDER), 1.0))
        p.drawLine(QPointF(16, divider_y), QPointF(w - 16, divider_y))
        p.drawLine(QPointF(w - 1, header_h), QPointF(w - 1, h))

        cx = w / 2.0
        for idx, (key, label, cy, r) in enumerate(items):
            is_active = key in ("ui", "siak", "spot", "settings") and self.active_portal == key
            is_busy_sync = key == "sync" and self._sync_busy
            is_pressed = idx == self._down_idx
            is_hover = idx == self._hover_idx
            fx, fy, fd = cx - r, float(cy - r), float(r * 2)

            if is_active:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(BRAND))
                p.drawRoundedRect(QRectF(0, cy - 14, 3.5, 28), 1.5, 1.5)
                p.setBrush(QColor("#FAD3C8"))
                p.drawEllipse(QRectF(fx - 3, fy - 3, fd + 6, fd + 6))
                p.setBrush(QColor(BRAND))
                p.drawEllipse(QRectF(fx, fy, fd, fd))
                self._draw_icon(p, key, cx, float(cy), QColor("#FFFFFF"))
                txt_col = QColor(BRAND_DARK)
                txt_font = QFont("Segoe UI", 8, QFont.Bold)
            elif is_busy_sync:
                p.setPen(QPen(QColor("#2563EB"), 1.6))
                p.setBrush(QColor("#DBEAFE"))
                p.drawEllipse(QRectF(fx, fy, fd, fd))
                self._draw_icon(p, key, cx, float(cy), QColor("#1D4ED8"))
                txt_col = QColor("#1D4ED8")
                txt_font = QFont("Segoe UI", 8, QFont.Bold)
            elif is_pressed:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor("#D9431C"))
                p.drawEllipse(QRectF(fx, fy, fd, fd))
                self._draw_icon(p, key, cx, float(cy), QColor("#FFFFFF"))
                txt_col = QColor(BRAND_DARK)
                txt_font = QFont("Segoe UI", 8, QFont.Bold)
            elif is_hover:
                p.setPen(QPen(QColor(BRAND), 1.4))
                p.setBrush(QColor(BRAND_SOFT))
                p.drawEllipse(QRectF(fx, fy, fd, fd))
                self._draw_icon(p, key, cx, float(cy), QColor(BRAND_DARK))
                txt_col = QColor(BRAND_DARK)
                txt_font = QFont("Segoe UI", 8, QFont.Bold)
            else:
                p.setPen(QPen(QColor(BORDER), 1.0))
                p.setBrush(QColor(SURFACE_ALT))
                p.drawEllipse(QRectF(fx, fy, fd, fd))
                self._draw_icon(p, key, cx, float(cy), QColor(TEXT_SOFT))
                txt_col = QColor(MUTED)
                txt_font = QFont("Segoe UI", 8, QFont.Normal)

            p.setPen(txt_col)
            p.setFont(txt_font)
            p.drawText(QRectF(0, cy + r + 3, w, 16), Qt.AlignCenter, label)
