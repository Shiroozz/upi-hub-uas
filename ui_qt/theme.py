"""Palet warna, tipografi, dan tema Qt native UPI-Hub (tanpa HTML/CSS)."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPalette, QPen
from PySide6.QtWidgets import QApplication, QProxyStyle, QStyle

BRAND = "#F05228"
BRAND_HOVER = "#D9431C"
BRAND_DARK = "#D1381B"
BRAND_SOFT = "#FFF1EC"
BRAND_BORDER = "#FAD3C8"

HERO_BLUE = "#007CC3"
HERO_BLUE_DARK = "#0066A1"
HERO_BLUE_DEEP = "#005487"
HOVER_BLUE_BG = "#F0F7FF"
INPUT_HOVER_BG = "#F8FBFF"
SELECTION_BG = "#E0F2FE"

BG = "#F5F7FA"
SURFACE = "#FFFFFF"
SURFACE_ALT = "#F8FAFC"
BORDER = "#E2E8F0"
BORDER_STRONG = "#CBD5E1"

TEXT = "#0F172A"
TEXT_SOFT = "#475569"
MUTED = "#64748B"

SUCCESS = "#16A34A"
SUCCESS_BG = "#ECFDF5"
SUCCESS_BORDER = "#BBF7D0"

WARNING = "#D97706"
WARNING_BG = "#FFFBEB"
WARNING_BORDER = "#FDE68A"

DANGER = "#DC2626"
DANGER_BG = "#FEF2F2"
DANGER_BORDER = "#FECACA"

KG_PALETTE = [
    "#38BDF8",
    "#34D399",
    "#FBBF24",
    "#F472B6",
    "#A78BFA",
    "#FB7185",
    "#2DD4BF",
]


class _UpiFusionStyle(QProxyStyle):
    """Turunan Fusion yang menggambar indikator QCheckBox berkontras tinggi & centang tajam."""

    def pixelMetric(self, metric, option=None, widget=None):  # noqa: N802
        if metric in (QStyle.PM_IndicatorWidth, QStyle.PM_IndicatorHeight):
            return 16
        return super().pixelMetric(metric, option, widget)

    def drawPrimitive(self, element, option, painter, widget=None):  # noqa: N802
        if element == QStyle.PE_IndicatorCheckBox:
            r = QRectF(option.rect)
            side = min(r.width(), r.height(), 16.0)
            cx, cy = r.center().x(), r.center().y()
            box = QRectF(cx - side / 2.0, cy - side / 2.0, side, side).adjusted(0.8, 0.8, -0.8, -0.8)

            enabled = bool(option.state & QStyle.State_Enabled)
            checked = bool(option.state & QStyle.State_On)
            partial = bool(option.state & QStyle.State_NoChange)
            hover = bool(option.state & QStyle.State_MouseOver)

            painter.save()
            painter.setRenderHint(QPainter.Antialiasing, True)

            if not enabled:
                bg = QColor(SURFACE_ALT)
                border = QColor(BORDER_STRONG)
                tick = QColor(MUTED)
            elif checked or partial:
                bg = QColor(HERO_BLUE_DARK if hover else HERO_BLUE)
                border = QColor(HERO_BLUE_DARK if hover else HERO_BLUE)
                tick = QColor("#FFFFFF")
            else:
                bg = QColor(HOVER_BLUE_BG if hover else SURFACE)
                border = QColor(HERO_BLUE if hover else "#94A3B8")
                tick = None

            painter.setBrush(bg)
            painter.setPen(QPen(border, 1.5))
            painter.drawRoundedRect(box, 3.5, 3.5)

            if checked and tick is not None:
                path = QPainterPath()
                path.moveTo(box.left() + box.width() * 0.22, box.top() + box.height() * 0.52)
                path.lineTo(box.left() + box.width() * 0.42, box.top() + box.height() * 0.72)
                path.lineTo(box.left() + box.width() * 0.78, box.top() + box.height() * 0.30)
                painter.setBrush(Qt.NoBrush)
                painter.setPen(QPen(tick, 2.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                painter.drawPath(path)
            elif partial and tick is not None:
                y = box.center().y()
                painter.setPen(QPen(tick, 2.0, Qt.SolidLine, Qt.RoundCap))
                painter.drawLine(
                    QPointF(box.left() + box.width() * 0.24, y),
                    QPointF(box.right() - box.width() * 0.24, y),
                )

            painter.restore()
            return
        super().drawPrimitive(element, option, painter, widget)


def apply_app_theme(app: QApplication) -> None:
    app.setStyle(_UpiFusionStyle("Fusion"))
    font = QFont("Segoe UI", 10)
    app.setFont(font)

    pal = QPalette()
    pal.setColor(QPalette.Window, QColor(BG))
    pal.setColor(QPalette.WindowText, QColor(TEXT))
    pal.setColor(QPalette.Base, QColor(SURFACE))
    pal.setColor(QPalette.AlternateBase, QColor(SURFACE_ALT))
    pal.setColor(QPalette.Text, QColor(TEXT))
    pal.setColor(QPalette.Button, QColor(SURFACE))
    pal.setColor(QPalette.ButtonText, QColor(TEXT))
    pal.setColor(QPalette.Highlight, QColor(HERO_BLUE))
    pal.setColor(QPalette.HighlightedText, QColor("#FFFFFF"))
    app.setPalette(pal)

    app.setStyleSheet(
        f"""
        QMainWindow, QDialog {{
            background-color: {BG};
            color: {TEXT};
        }}
        QScrollArea {{
            border: none;
            background-color: transparent;
        }}
        QFrame#Card {{
            background-color: {SURFACE};
            border: 1px solid {BORDER};
            border-radius: 10px;
        }}
        QFrame#HeroBanner {{
            background-color: {HERO_BLUE};
            border-radius: 10px;
        }}
        QFrame#BrandBanner {{
            background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {BRAND}, stop:1 {BRAND_DARK});
            border-radius: 10px;
        }}
        QFrame#StatCard {{
            background-color: {SURFACE};
            border: 1px solid {BORDER};
            border-top: 3px solid {HERO_BLUE};
            border-radius: 8px;
        }}
        QFrame#RowItem {{
            background-color: {SURFACE};
            border: 1px solid {BORDER};
            border-radius: 8px;
        }}
        QLineEdit, QPlainTextEdit, QTextEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTimeEdit, QDateTimeEdit {{
            background-color: {SURFACE};
            color: {TEXT};
            border: 1px solid {BORDER_STRONG};
            border-radius: 6px;
            padding: 6px 10px;
            selection-background-color: {HERO_BLUE};
            selection-color: #FFFFFF;
        }}
        QLineEdit:hover, QPlainTextEdit:hover, QTextEdit:hover, QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover, QTimeEdit:hover, QDateTimeEdit:hover {{
            border: 1px solid {HERO_BLUE};
            background-color: {INPUT_HOVER_BG};
        }}
        QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QTimeEdit:focus, QDateTimeEdit:focus {{
            border: 2px solid {HERO_BLUE};
            background-color: {SURFACE};
        }}
        QPushButton {{
            background-color: {SURFACE};
            color: {TEXT_SOFT};
            border: 1px solid {BORDER_STRONG};
            border-radius: 6px;
            padding: 6px 13px;
            font-weight: 600;
        }}
        QPushButton:hover {{
            background-color: {HOVER_BLUE_BG};
            color: {TEXT};
            border-color: {HERO_BLUE};
        }}
        QPushButton:pressed {{
            background-color: {SELECTION_BG};
            color: {TEXT};
            border-color: {HERO_BLUE_DARK};
        }}
        QPushButton:disabled {{
            background-color: {SURFACE_ALT};
            color: {MUTED};
            border-color: {BORDER};
        }}
        QPushButton#PrimaryBtn {{
            background-color: {BRAND};
            color: #FFFFFF;
            border: none;
        }}
        QPushButton#PrimaryBtn:hover {{
            background-color: {BRAND_HOVER};
            color: #FFFFFF;
        }}
        QPushButton#PrimaryBtn:pressed {{
            background-color: {BRAND_DARK};
            color: #FFFFFF;
        }}
        QPushButton#PrimaryBtn:disabled {{
            background-color: {BORDER};
            color: {MUTED};
        }}
        QPushButton#BlueBtn {{
            background-color: {HERO_BLUE};
            color: #FFFFFF;
            border: none;
        }}
        QPushButton#BlueBtn:hover {{
            background-color: {HERO_BLUE_DARK};
            color: #FFFFFF;
        }}
        QPushButton#BlueBtn:pressed {{
            background-color: {HERO_BLUE_DEEP};
            color: #FFFFFF;
        }}
        QPushButton#BlueBtn:disabled {{
            background-color: {BORDER};
            color: {MUTED};
        }}
        QPushButton#TabPill {{
            background-color: {SURFACE};
            color: {TEXT_SOFT};
            border: 1px solid {BORDER};
            border-radius: 7px;
            padding: 6px 13px;
            font-weight: 600;
        }}
        QPushButton#TabPill:hover {{
            background-color: {HOVER_BLUE_BG};
            border-color: {HERO_BLUE};
            color: {TEXT};
        }}
        QPushButton#TabPill:pressed {{
            background-color: {SELECTION_BG};
            border-color: {HERO_BLUE_DARK};
            color: {TEXT};
        }}
        QPushButton#TabPill[active="true"] {{
            background-color: {BRAND};
            color: #FFFFFF;
            border-color: {BRAND};
        }}
        QPushButton#TabPill[active="true"]:hover {{
            background-color: {BRAND_HOVER};
            color: #FFFFFF;
            border-color: {BRAND_HOVER};
        }}
        QPushButton#TabPill[active="true"]:pressed {{
            background-color: {BRAND_DARK};
            color: #FFFFFF;
            border-color: {BRAND_DARK};
        }}
        QPushButton#ChipBtn {{
            background-color: {SURFACE_ALT};
            color: {TEXT_SOFT};
            border: 1px solid {BORDER_STRONG};
            border-radius: 10px;
            padding: 5px 12px;
            font-size: 12px;
            font-weight: 600;
        }}
        QPushButton#ChipBtn[wide="true"] {{
            border-radius: 12px;
            padding: 7px 16px;
            font-size: 13px;
            font-weight: 600;
        }}
        QPushButton#ChipBtn:hover {{
            background-color: {HOVER_BLUE_BG};
            color: {TEXT};
            border-color: {HERO_BLUE};
        }}
        QPushButton#ChipBtn:pressed {{
            background-color: {SELECTION_BG};
            color: {TEXT};
            border-color: {HERO_BLUE_DARK};
        }}
        QPushButton#ChipBtn[active="true"] {{
            background-color: {HERO_BLUE};
            color: #FFFFFF;
            border-color: {HERO_BLUE};
        }}
        QPushButton#ChipBtn[active="true"]:hover {{
            background-color: {HERO_BLUE_DARK};
            color: #FFFFFF;
            border-color: {HERO_BLUE_DARK};
        }}
        QPushButton#ChipBtn[active="true"]:pressed {{
            background-color: {HERO_BLUE_DEEP};
            color: #FFFFFF;
            border-color: {HERO_BLUE_DEEP};
        }}
        QTableWidget {{
            background-color: {SURFACE};
            alternate-background-color: {SURFACE_ALT};
            border: 1px solid {BORDER};
            border-radius: 8px;
            gridline-color: {BORDER};
            selection-background-color: {SELECTION_BG};
            selection-color: {TEXT};
        }}
        QTableWidget::item {{
            padding: 5px 8px;
        }}
        QTableWidget::item:hover {{
            background-color: {HOVER_BLUE_BG};
            color: {TEXT};
        }}
        QTableWidget::item:selected {{
            background-color: {SELECTION_BG};
            color: {TEXT};
        }}
        QHeaderView::section {{
            background-color: {SURFACE_ALT};
            color: {TEXT};
            padding: 8px 10px;
            border: none;
            border-bottom: 2px solid {BORDER_STRONG};
            border-right: 1px solid {BORDER};
            font-weight: 700;
        }}
        QHeaderView::section:last {{
            border-right: none;
        }}
        QHeaderView::section:hover {{
            background-color: {HOVER_BLUE_BG};
            color: {HERO_BLUE_DARK};
        }}
        QProgressBar {{
            background-color: {BORDER};
            border: none;
            border-radius: 4px;
            height: 8px;
            text-align: center;
        }}
        QProgressBar::chunk {{
            background-color: {HERO_BLUE};
            border-radius: 4px;
        }}
        """
    )
