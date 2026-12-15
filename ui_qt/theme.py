"""Palet warna, tipografi, dan tema Qt native UPI-Hub (tanpa HTML/CSS)."""
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

BRAND = "#F05228"
BRAND_HOVER = "#D9431C"
BRAND_DARK = "#D1381B"
BRAND_SOFT = "#FFF1EC"
BRAND_BORDER = "#FAD3C8"

HERO_BLUE = "#007CC3"
HERO_BLUE_DARK = "#0066A1"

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


def apply_app_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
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
        }}
        QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QTimeEdit:focus, QDateTimeEdit:focus {{
            border: 2px solid {HERO_BLUE};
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
            background-color: {SURFACE_ALT};
            color: {TEXT};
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
        }}
        QPushButton#BlueBtn {{
            background-color: {HERO_BLUE};
            color: #FFFFFF;
            border: none;
        }}
        QPushButton#BlueBtn:hover {{
            background-color: {HERO_BLUE_DARK};
        }}
        QPushButton#TabPill {{
            background-color: {SURFACE};
            color: {TEXT_SOFT};
            border: 1px solid {BORDER};
            border-radius: 7px;
            padding: 7px 13px;
            font-weight: 600;
        }}
        QPushButton#TabPill:hover {{
            border-color: {HERO_BLUE};
            color: {TEXT};
        }}
        QPushButton#TabPill[active="true"] {{
            background-color: {BRAND};
            color: #FFFFFF;
            border-color: {BRAND};
        }}
        QPushButton#ChipBtn {{
            background-color: {SURFACE_ALT};
            color: {TEXT_SOFT};
            border: 1px solid {BORDER_STRONG};
            border-radius: 14px;
            padding: 4px 12px;
            font-size: 12px;
        }}
        QPushButton#ChipBtn[active="true"] {{
            background-color: {HERO_BLUE};
            color: #FFFFFF;
            border-color: {HERO_BLUE};
        }}
        QTableWidget {{
            background-color: {SURFACE};
            border: 1px solid {BORDER};
            border-radius: 8px;
            gridline-color: {BORDER};
        }}
        QHeaderView::section {{
            background-color: {SURFACE_ALT};
            color: {TEXT_SOFT};
            padding: 7px 8px;
            border: none;
            border-bottom: 1px solid {BORDER};
            font-weight: 700;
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
