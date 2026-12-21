"""Dark gaming theme for Havoc (colours + Qt style sheet)."""

from __future__ import annotations

# Palette ---------------------------------------------------------------------
BG = "#070b12"
BG_2 = "#0b111b"
SURFACE = "#0f1724"
CARD = "#121c2c"
CARD_HOVER = "#17243a"
BORDER = "#1f2f49"
BORDER_LIGHT = "#2c4162"
TEXT = "#e8f0fb"
MUTED = "#8b9dbb"
ACCENT = "#22d3ee"          # cyan
ACCENT_2 = "#ff3d81"        # hot pink
VIOLET = "#8b5cf6"
AMBER = "#fbbf24"
GREEN = "#34d399"
RED = "#ff4d5e"
RED_DARK = "#b91c2c"

FONT_FAMILY = '"Segoe UI", "Inter", "Noto Sans", sans-serif'
FONT_DISPLAY = '"Bahnschrift", "Segoe UI", "Inter", sans-serif'
FONT_MONO = '"Cascadia Mono", "Consolas", "DejaVu Sans Mono", monospace'


QSS = f"""
* {{
    font-family: {FONT_FAMILY};
    font-size: 10pt;
    color: {TEXT};
    outline: none;
}}
QMainWindow, QDialog, QWidget#Root {{
    background: {BG};
}}
QWidget#Sidebar {{
    background: {BG_2};
    border-right: 1px solid {BORDER};
}}
QWidget#TopBar {{
    background: {BG_2};
    border-bottom: 1px solid {BORDER};
}}
QToolTip {{
    background: {CARD};
    color: {TEXT};
    border: 1px solid {BORDER_LIGHT};
    padding: 5px 8px;
    border-radius: 6px;
}}

/* Labels */
QLabel#AppTitle {{
    font-family: {FONT_DISPLAY};
    font-size: 20pt;
    font-weight: 800;
    letter-spacing: 3px;
    color: {TEXT};
}}
QLabel#AppTagline {{
    color: {MUTED};
    font-size: 8.5pt;
    letter-spacing: 1px;
}}
QLabel#PageTitle {{
    font-family: {FONT_DISPLAY};
    font-size: 17pt;
    font-weight: 700;
    letter-spacing: 1px;
}}
QLabel#SectionTitle {{
    font-family: {FONT_DISPLAY};
    font-size: 11.5pt;
    font-weight: 700;
    letter-spacing: 1px;
    color: {TEXT};
}}
QLabel#Muted, QLabel#Hint {{
    color: {MUTED};
}}
QLabel#Hint {{
    font-size: 9pt;
}}
QLabel#Value {{
    color: {ACCENT};
    font-weight: 600;
}}
QLabel#Badge {{
    background: {CARD};
    border: 1px solid {BORDER};
    border-radius: 9px;
    padding: 3px 10px;
    color: {MUTED};
    font-size: 9pt;
}}
QLabel#Badge[state="ok"] {{
    color: {GREEN};
    border-color: rgba(52, 211, 153, 0.45);
    background: rgba(52, 211, 153, 0.08);
}}
QLabel#Badge[state="warn"] {{
    color: {AMBER};
    border-color: rgba(251, 191, 36, 0.45);
    background: rgba(251, 191, 36, 0.08);
}}
QLabel#Badge[state="error"] {{
    color: {RED};
    border-color: rgba(255, 77, 94, 0.5);
    background: rgba(255, 77, 94, 0.09);
}}
QLabel#Banner {{
    border-radius: 8px;
    padding: 9px 12px;
    font-size: 9.5pt;
}}
QLabel#Banner[level="info"] {{
    background: rgba(34, 211, 238, 0.09);
    border: 1px solid rgba(34, 211, 238, 0.35);
    color: #bdeef7;
}}
QLabel#Banner[level="warn"] {{
    background: rgba(251, 191, 36, 0.09);
    border: 1px solid rgba(251, 191, 36, 0.4);
    color: #fde7a8;
}}
QLabel#Banner[level="error"] {{
    background: rgba(255, 77, 94, 0.10);
    border: 1px solid rgba(255, 77, 94, 0.5);
    color: #ffc7cd;
}}

/* Cards */
QFrame#Card {{
    background: {CARD};
    border: 1px solid {BORDER};
    border-radius: 12px;
}}
QFrame#PackHeader {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {CARD}, stop:1 {BG_2});
    border: 1px solid {BORDER};
    border-radius: 12px;
}}

/* Sidebar buttons */
QPushButton#NavButton {{
    text-align: left;
    padding: 11px 14px;
    border: 1px solid transparent;
    border-radius: 9px;
    background: transparent;
    color: {MUTED};
    font-size: 10.5pt;
    font-weight: 600;
}}
QPushButton#NavButton:hover {{
    background: {CARD};
    color: {TEXT};
}}
QPushButton#NavButton:checked {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 rgba(34, 211, 238, 0.20), stop:1 rgba(139, 92, 246, 0.12));
    border: 1px solid rgba(34, 211, 238, 0.45);
    color: {TEXT};
}}

/* Buttons */
QPushButton {{
    background: {CARD};
    border: 1px solid {BORDER_LIGHT};
    border-radius: 8px;
    padding: 7px 14px;
    font-weight: 600;
}}
QPushButton:hover {{
    background: {CARD_HOVER};
    border-color: {ACCENT};
}}
QPushButton:pressed {{
    background: {SURFACE};
}}
QPushButton:disabled {{
    color: #5a6b85;
    border-color: {BORDER};
    background: {SURFACE};
}}
QPushButton#PrimaryButton {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0fb6d4, stop:1 #7c5cf6);
    border: none;
    color: #06121d;
    font-weight: 700;
    padding: 8px 18px;
}}
QPushButton#PrimaryButton:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #22d3ee, stop:1 #9575ff);
}}
QPushButton#PrimaryButton:disabled {{
    background: #213047;
    color: #6b7d99;
}}
QPushButton#GhostButton {{
    background: transparent;
    border: 1px solid {BORDER_LIGHT};
}}
QPushButton#GhostButton:hover {{
    background: {CARD};
    border-color: {ACCENT};
}}
QPushButton#DangerButton {{
    background: rgba(255, 77, 94, 0.12);
    border: 1px solid rgba(255, 77, 94, 0.55);
    color: #ff9aa5;
}}
QPushButton#DangerButton:hover {{
    background: rgba(255, 77, 94, 0.25);
    border-color: {RED};
    color: #ffffff;
}}
QPushButton#PanicButton {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #ff4d5e, stop:1 #c2182b);
    border: 1px solid #ff8a95;
    border-radius: 10px;
    color: white;
    font-family: {FONT_DISPLAY};
    font-weight: 800;
    font-size: 10.5pt;
    letter-spacing: 1px;
    padding: 9px 16px;
}}
QPushButton#PanicButton:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #ff6675, stop:1 #d92035);
}}
QPushButton#PanicButton:checked {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #1f2937, stop:1 #111827);
    border: 2px solid {AMBER};
    color: {AMBER};
}}
QPushButton#LinkButton {{
    background: transparent;
    border: none;
    color: {ACCENT};
    padding: 2px 4px;
    font-weight: 600;
    text-align: left;
}}
QPushButton#LinkButton:hover {{
    color: #7be6f7;
    text-decoration: underline;
}}

/* Inputs */
QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
    background: {SURFACE};
    border: 1px solid {BORDER_LIGHT};
    border-radius: 7px;
    padding: 6px 9px;
    selection-background-color: {ACCENT};
    selection-color: #05121b;
}}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{
    border: 1px solid {ACCENT};
}}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {{
    color: #64748b;
    background: {BG_2};
}}
QComboBox::drop-down {{
    border: none;
    width: 24px;
}}
QComboBox QAbstractItemView {{
    background: {CARD};
    border: 1px solid {BORDER_LIGHT};
    selection-background-color: rgba(34, 211, 238, 0.25);
    outline: none;
    padding: 4px;
}}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
    width: 16px;
    background: {CARD};
    border: none;
}}

/* Sliders */
QSlider::groove:horizontal {{
    height: 6px;
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 3px;
}}
QSlider::sub-page:horizontal {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0fb6d4, stop:1 #8b5cf6);
    border-radius: 3px;
}}
QSlider::handle:horizontal {{
    width: 16px;
    height: 16px;
    margin: -6px 0;
    border-radius: 8px;
    background: {TEXT};
    border: 2px solid {ACCENT};
}}
QCheckBox {{
    spacing: 8px;
}}
QCheckBox::indicator {{
    width: 17px;
    height: 17px;
    border-radius: 4px;
    border: 1px solid {BORDER_LIGHT};
    background: {SURFACE};
}}
QCheckBox::indicator:checked {{
    background: {ACCENT};
    border-color: {ACCENT};
    image: none;
}}
QRadioButton::indicator {{
    width: 15px; height: 15px; border-radius: 8px;
    border: 1px solid {BORDER_LIGHT}; background: {SURFACE};
}}
QRadioButton::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}

/* Lists / tables */
QListWidget, QTableWidget, QTreeWidget {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 9px;
    gridline-color: {BORDER};
    alternate-background-color: {BG_2};
    selection-background-color: rgba(34, 211, 238, 0.22);
    selection-color: {TEXT};
}}
QListWidget::item {{
    padding: 8px 10px;
    border-bottom: 1px solid {BORDER};
}}
QListWidget::item:selected {{
    background: rgba(34, 211, 238, 0.16);
    border-left: 3px solid {ACCENT};
}}
QHeaderView::section {{
    background: {BG_2};
    color: {MUTED};
    border: none;
    border-bottom: 1px solid {BORDER};
    padding: 7px 8px;
    font-weight: 700;
    letter-spacing: 0.5px;
}}
QTableWidget::item {{
    padding: 5px 6px;
}}
QTableCornerButton::section {{
    background: {BG_2};
    border: none;
}}

/* Scroll areas: keep the dark theme behind scrolled content and lists */
QScrollArea {{
    background: transparent;
    border: none;
}}
QScrollArea > QWidget#qt_scrollarea_viewport,
QScrollArea > QWidget > QWidget {{
    background: transparent;
}}
QAbstractScrollArea::corner {{
    background: transparent;
}}
QDialog, QMessageBox {{
    background: {BG};
}}
QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: {BORDER_LIGHT};
    border-radius: 4px;
    min-height: 28px;
}}
QScrollBar::handle:vertical:hover {{ background: {ACCENT}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar:horizontal {{
    background: transparent; height: 10px; margin: 2px;
}}
QScrollBar::handle:horizontal {{ background: {BORDER_LIGHT}; border-radius: 4px; min-width: 28px; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}

/* Status bar */
QStatusBar {{
    background: {BG_2};
    border-top: 1px solid {BORDER};
    color: {MUTED};
}}
QStatusBar::item {{ border: none; }}

/* Sound cards */
QFrame#SoundCard {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {CARD}, stop:1 #0e1726);
    border: 1px solid {BORDER};
    border-radius: 12px;
}}
QFrame#SoundCard:hover {{
    border: 1px solid {ACCENT};
    background: {CARD_HOVER};
}}
QFrame#SoundCard[playing="true"] {{
    border: 2px solid {ACCENT_2};
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #241b3a, stop:1 #122033);
}}
QFrame#SoundCard[missing="true"] {{
    border: 1px dashed {AMBER};
}}
QLabel#CardTitle {{
    font-family: {FONT_DISPLAY};
    font-size: 11pt;
    font-weight: 700;
    color: {TEXT};
}}
QLabel#HotkeyBadge {{
    font-family: {FONT_MONO};
    font-size: 8.5pt;
    font-weight: 700;
    color: {ACCENT};
    background: rgba(34, 211, 238, 0.10);
    border: 1px solid rgba(34, 211, 238, 0.35);
    border-radius: 5px;
    padding: 2px 6px;
}}
QLabel#HotkeyBadge[missing="true"] {{
    color: {MUTED};
    background: transparent;
    border: 1px dashed {BORDER_LIGHT};
}}
QLabel#TriggerText {{
    color: {MUTED};
    font-size: 8.5pt;
}}
QLabel#EditMini {{
    color: {MUTED};
}}
QPushButton#MiniButton {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 2px 6px;
    color: {MUTED};
}}
QPushButton#MiniButton:hover {{
    background: {SURFACE};
    border-color: {BORDER_LIGHT};
    color: {TEXT};
}}

/* Drop zone / transcript */
QFrame#DropZone {{
    border: 1px dashed {BORDER_LIGHT};
    border-radius: 10px;
    background: rgba(34, 211, 238, 0.03);
}}
QFrame#DropZone[drag="true"] {{
    border: 2px dashed {ACCENT};
    background: rgba(34, 211, 238, 0.10);
}}
QPlainTextEdit#Transcript {{
    font-family: {FONT_MONO};
    font-size: 10pt;
    background: #060a10;
    border: 1px solid {BORDER};
}}
QGroupBox {{
    border: 1px solid {BORDER};
    border-radius: 10px;
    margin-top: 14px;
    padding: 14px 12px 10px 12px;
    background: {CARD};
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
    color: {ACCENT};
    font-family: {FONT_DISPLAY};
    font-weight: 700;
    letter-spacing: 1px;
}}
QSplitter::handle {{ background: {BORDER}; width: 2px; }}
QMenu {{
    background: {CARD};
    border: 1px solid {BORDER_LIGHT};
    border-radius: 8px;
    padding: 5px;
}}
QMenu::item {{ padding: 6px 18px; border-radius: 5px; }}
QMenu::item:selected {{ background: rgba(34, 211, 238, 0.20); }}
QProgressBar {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 6px;
    text-align: center;
    height: 16px;
}}
QProgressBar::chunk {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0fb6d4, stop:1 #8b5cf6);
    border-radius: 5px;
}}
"""


def apply_theme(app) -> None:
    """Apply the Havoc look to a QApplication."""
    app.setStyleSheet(QSS)
