"""Sidebar navigasi bulat UPI-Hub (QPainter anti-aliased, menggantikan rail GDI+)."""
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from ui_qt.theme import BORDER, BRAND, BRAND_DARK, BRAND_SOFT, MUTED, SURFACE_ALT, TEXT_SOFT


class NavRail(QWidget):
    actionTriggered = Signal(str)

    BUTTONS = [
        ("ui", "Dash", 96, 18),
        ("siak", "SIAK", 162, 18),
        ("spot", "SPOT", 228, 18),
        ("sync", "Sync", 312, 18),
        ("back", "Back", 378, 18),
        ("settings", "Akun", 444, 18),
    ]

    TOOLTIPS = {
        "ui": "Dashboard Akademik",
        "siak": "Portal SIAK UPI",
        "spot": "Portal SPOT UPI",
        "sync": "Sinkronisasi SPOT Sekarang",
        "back": "Kembali di Portal",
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

    def _compute_layout(self):
        """Hitung posisi vertikal tombol adaptif agar tidak terpotong pada tinggi 420-720 px."""
        h = max(360, self.height() or 600)
        if h >= 510:
            header_h = 58.0
            divider_y = 274.0
            items = [(key, label, float(cy), float(r)) for key, label, cy, r in self.BUTTONS]
            return header_h, divider_y, items

        header_h = max(44.0, min(56.0, h * 0.115))
        top_pad = 12.0
        bottom_pad = 12.0
        group_gap = max(10.0, min(18.0, (h - header_h) * 0.035))
        usable = max(240.0, h - header_h - top_pad - bottom_pad - group_gap)
        slot_h = usable / len(self.BUTTONS)
        r = max(13.0, min(18.0, (slot_h - 20.0) / 2.0))

        items = []
        y = header_h + top_pad + r
        divider_y = header_h + top_pad + 3 * slot_h
        for idx, (key, label, _, _) in enumerate(self.BUTTONS):
            if idx == 3:
                divider_y = y - r - (group_gap / 2.0) + (group_gap * 0.15)
                y += group_gap
            items.append((key, label, y, r))
            y += slot_h
        return header_h, divider_y, items

    def set_active_portal(self, key: str) -> None:
        if self.active_portal != key:
            self.active_portal = key
            self.update()

    def _hit_test(self, pos) -> int:
        cx = self.width() / 2.0
        _, _, items = self._compute_layout()
        for idx, (_, _, cy, r) in enumerate(items):
            dx = pos.x() - cx
            dy = pos.y() - cy
            if dx * dx + dy * dy <= (r + 5) * (r + 5):
                return idx
        return -1

    def mouseMoveEvent(self, event) -> None:
        hit = self._hit_test(event.position())
        if hit != self._hover_idx:
            self._hover_idx = hit
            self.setCursor(Qt.PointingHandCursor if hit != -1 else Qt.ArrowCursor)
            if hit != -1:
                self.setToolTip(self.TOOLTIPS.get(self.BUTTONS[hit][0], ""))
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
