"""Havoc visual theme: deep midnight base, neon candy accents and soft depth.

The layout keeps the golden-ratio window (1364 x 843), the 8-pt spacing grid
and the golden split helper (382 / 618).  The look is playful and modern:
large rounded cards, soft gradients, pill buttons and glowing accents, using
the same deep midnight + neon palette as Havoc Pro (the free edition has no
seasonal themes).

Motion is intentionally gentle: the stylesheet has no flashing effects and
the animated widgets use a slow timer with smooth interpolation so the app is
safe for people with photosensitive epilepsy.
"""

from __future__ import annotations

from string import Template
from types import SimpleNamespace

_PALETTE = SimpleNamespace(
    key="neon",
    bg="#080617", bg2="#0e0b24", surface="#15112f", card="#1a153c",
    card_hover="#251e55", border="#30285f", border_light="#4a3f8f",
    text="#f7f4ff", muted="#b0a8d4", accent="#8b5cf6", accent2="#ff4d9d",
    violet="#a78bfa", amber="#facc15", green="#2dd4bf", red="#fb5e7e",
    red_dark="#7a1f42", art1="#f3e8ff", art2="#221a55", art3="#ff4d9d",
)

# Golden ratio + 8-pt grid layout tokens --------------------------------------
PHI = 1.618033988749895
SPACE_1 = 4
SPACE_2 = 8
SPACE_3 = 12
SPACE_4 = 16
SPACE_5 = 24
SPACE_6 = 32
SPACE_7 = 48

RADIUS_1 = 8
RADIUS_2 = 16
RADIUS_3 = 24
RADIUS_4 = 32

WINDOW_WIDTH = 1364                 # 843 x phi (golden window)
WINDOW_HEIGHT = 843
MIN_WINDOW_WIDTH = 1072
MIN_WINDOW_HEIGHT = 664
SIDEBAR_WIDTH = 232                 # 29 x 8, slim icon + label rail
SIDEBAR_COLLAPSED_WIDTH = 72        # 9 x 8
CONTENT_WIDTH = WINDOW_WIDTH - SIDEBAR_WIDTH
HERO_WIDTH = round(CONTENT_WIDTH * 0.382)  # golden split: mic stage
TILE_WIDTH = CONTENT_WIDTH - HERO_WIDTH    # golden split: sound tiles
LEFT_PANE_WIDTH = 320               # 40 x 8
CARD_MIN_HEIGHT = 168               # 21 x 8, large rounded sound tile
WAVE_INTERVAL_MS = 40               # 25 fps max: smooth, slow waveform


def golden_cut(total: float, *, smaller: float = 0.382) -> tuple[float, float]:
    """Split *total* into two golden parts (0.382 / 0.618 by default)."""
    first = float(total) * float(smaller)
    return first, float(total) - first


FONT_FAMILY = (
    '"Nunito", "Segoe UI Variable Text", "Segoe UI", "Nirmala UI", "Leelawadee UI", '
    '"Malgun Gothic", "Microsoft YaHei UI", "Microsoft JhengHei UI", '
    '"Yu Gothic UI", "Tahoma", "Inter", "Noto Sans", "Noto Sans Arabic", '
    '"Noto Sans Hebrew", "DejaVu Sans", sans-serif'
)
FONT_DISPLAY = (
    '"Nunito", "Segoe UI Variable Display", "Trebuchet MS", "Segoe UI", "Nirmala UI", '
    '"Leelawadee UI", "Malgun Gothic", "Microsoft YaHei UI", "Microsoft JhengHei UI", '
    '"Yu Gothic UI", "Tahoma", "Inter", "DejaVu Sans", sans-serif'
)
FONT_MONO = '"Cascadia Mono", "Consolas", "DejaVu Sans Mono", "Noto Sans Mono", monospace'

# Palette globals (kept for the custom-painted widgets such as MeterBar).
BG = "#0a0818"
BG_2 = "#0f0c24"
SURFACE = "#15112e"
CARD = "#1a1638"
CARD_HOVER = "#241e4d"
BORDER = "#2c2658"
BORDER_LIGHT = "#453c80"
TEXT = "#f7f4ff"
MUTED = "#b0a8d4"
ACCENT = "#8b5cf6"
ACCENT_2 = "#ff4d9d"
VIOLET = "#a78bfa"
AMBER = "#facc15"
GREEN = "#2dd4bf"
RED = "#fb5e7e"
RED_DARK = "#7a1f42"


def _hex_to_rgb(value: str) -> tuple[int, int, int]:
    text = str(value or "").strip().lstrip("#")
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    if len(text) != 6:
        return (0, 0, 0)
    try:
        return int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16)
    except ValueError:
        return (0, 0, 0)


def mix(color_a: str, color_b: str, amount: float) -> str:
    """Blend two hex colours into one opaque hex colour.

    Qt style sheets render reliably with opaque hex stops, so alpha tints are
    pre-blended against the card/background colour instead of using rgba().
    """
    t = max(0.0, min(1.0, float(amount)))
    a = _hex_to_rgb(color_a)
    b = _hex_to_rgb(color_b)
    out = tuple(int(round(a[i] * (1.0 - t) + b[i] * t)) for i in range(3))
    return f"#{out[0]:02x}{out[1]:02x}{out[2]:02x}"


def lighten(color: str, amount: float) -> str:
    return mix(color, "#ffffff", amount)


def darken(color: str, amount: float) -> str:
    return mix(color, "#080612", amount)


_QSS_TEMPLATE = Template(
    """
* {
    font-family: $FONT_FAMILY;
    font-size: 9.6pt;
    color: $TEXT;
}
QMainWindow, QDialog, QMessageBox {
    background: $BG;
}
/* The central SeasonalBackdrop paints the glowing background itself. */
QWidget#Root {
    background: transparent;
}
QWidget#FloatingSoundboard, QWidget#DebuggerWindow {
    background: $BG;
}
QWidget#Sidebar {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 $SIDEBAR_TOP, stop:0.55 $SIDEBAR_MID, stop:1 $SIDEBAR_BOTTOM);
    border-right: 1px solid $BORDER;
}
QWidget#Sidebar[rtl="true"] {
    border-right: none;
    border-left: 1px solid $BORDER;
}
QWidget#TopBar {
    background: qradialgradient(cx:0.86, cy:0.0, radius:0.7, fx:0.86, fy:0.0, stop:0 $ACCENT_SOFT, stop:0.5 $TOPBAR_BG, stop:1 $TOPBAR_BG);
    border-bottom: 1px solid $BORDER;
}
QToolTip {
    background: $CARD_HOVER;
    color: $TEXT;
    border: 1px solid $ACCENT_BORDER;
    border-radius: ${R1PX};
    padding: 6px 10px;
}

/* Typography: playful, big and light on text. */
QLabel#AppTitle {
    font-family: $FONT_DISPLAY;
    font-size: 21pt;
    font-weight: 800;
    letter-spacing: 0.5px;
    color: $TEXT;
}
QLabel#AppTagline {
    color: $MUTED;
    font-family: $FONT_MONO;
    font-size: 7.4pt;
    letter-spacing: 1px;
}
QLabel#PageTitle {
    font-family: $FONT_DISPLAY;
    font-size: 21pt;
    font-weight: 800;
    letter-spacing: 0.4px;
    color: $TEXT;
}
QLabel#SectionTitle {
    font-family: $FONT_DISPLAY;
    font-size: 12.5pt;
    font-weight: 700;
    letter-spacing: 0.3px;
    color: $TEXT;
}
QLabel#Muted, QLabel#Hint {
    color: $MUTED;
}
QLabel#Hint {
    font-size: 8.8pt;
}
QLabel#Value {
    color: $ACCENT_2;
    font-weight: 700;
    font-family: $FONT_MONO;
}
QLabel[tone="ok"] { color: $GREEN; }
QLabel[tone="warn"] { color: $AMBER; }
QLabel[tone="error"] { color: $RED; }
QLabel[tone="muted"] { color: $MUTED; }
QLabel#Badge {
    background: $PILL_BG;
    border: 1px solid $BORDER;
    border-radius: 13px;
    padding: 4px 11px;
    color: $MUTED;
    font-family: $FONT_DISPLAY;
    font-size: 8pt;
    font-weight: 700;
    letter-spacing: 0.3px;
}
QLabel#Badge[state="ok"] {
    color: $GREEN;
    border-color: $GREEN_BORDER;
    background: $GREEN_SOFT;
}
QLabel#Badge[state="warn"] {
    color: $AMBER;
    border-color: $AMBER_BORDER;
    background: $AMBER_SOFT;
}
QLabel#Badge[state="error"] {
    color: $RED;
    border-color: $RED_BORDER;
    background: $RED_SOFT;
}
QLabel#HeroChip {
    background: $PILL_BG;
    border: 1px solid $ACCENT_BORDER;
    border-radius: 15px;
    padding: 5px 15px;
    color: $ACCENT_2;
    font-family: $FONT_DISPLAY;
    font-size: 9pt;
    font-weight: 800;
    letter-spacing: 0.5px;
}
QLabel#HeroChip[state="ok"] {
    color: $GREEN;
    border-color: $GREEN_BORDER;
    background: $GREEN_SOFT;
}
QLabel#HeroChip[state="error"] {
    color: $RED;
    border-color: $RED_BORDER;
    background: $RED_SOFT;
}
QLabel#HeroMeta {
    color: $MUTED;
    font-size: 8.6pt;
}
QLabel#Banner {
    border-radius: ${R2PX};
    padding: ${P3PX} ${P4PX};
    font-size: 9pt;
}
QLabel#Banner[level="info"] {
    background: $ACCENT_SOFT;
    border: 1px solid $ACCENT_BORDER;
    color: $TEXT;
}
QLabel#Banner[level="warn"] {
    background: $AMBER_SOFT;
    border: 1px solid $AMBER_BORDER;
    color: $AMBER_TEXT;
}
QLabel#Banner[level="error"] {
    background: $RED_SOFT;
    border: 1px solid $RED_BORDER;
    color: $RED_TEXT;
}

/* Big soft cards with depth. */
QFrame#Card, QGroupBox {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 $CARD, stop:1 $CARD_DEEP);
    border: 1px solid $BORDER;
    border-radius: ${R3PX};
}
QFrame#PackHeader {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 $CARD, stop:1 $CARD_DEEP);
    border: 1px solid $ACCENT_BORDER;
    border-radius: ${R3PX};
}
QFrame#MicHero {
    background: transparent;
    border: none;
}
QFrame#DropZone {
    border: 1px dashed $BORDER_LIGHT;
    border-radius: ${R2PX};
    background: $CARD_DEEP;
}
QFrame#DropZone[drag="true"] {
    border: 1px dashed $ACCENT;
    background: $ACCENT_SOFT;
}

/* Slim sidebar navigation with glowing active pill. */
QPushButton#NavButton, QPushButton#SidebarLicenseButton {
    text-align: left;
    padding: 11px 14px;
    border: 1px solid transparent;
    border-radius: 14px;
    background: transparent;
    color: $MUTED;
    font-family: $FONT_DISPLAY;
    font-size: 10pt;
    font-weight: 700;
    letter-spacing: 0.2px;
}
QPushButton#NavButton[collapsed="true"], QPushButton#SidebarLicenseButton[collapsed="true"] {
    padding: 11px;
    text-align: center;
}
QPushButton#NavButton:hover, QPushButton#SidebarLicenseButton:hover {
    background: $PILL_BG;
    color: $TEXT;
}
QPushButton#NavButton:checked {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 $NAV_ACTIVE_A, stop:1 $NAV_ACTIVE_B);
    border: 1px solid $ACCENT_BORDER;
    color: $TEXT;
}
QPushButton#SidebarLicenseButton {
    color: $AMBER;
    border: 1px solid $ACCENT_BORDER;
    background: $ACCENT_SOFT;
}
QPushButton#SidebarLicenseButton:hover {
    color: $TEXT;
    border-color: $AMBER;
    background: $CARD_HOVER;
}
QPushButton#SidebarToggle {
    background: $PILL_BG;
    border: 1px solid $BORDER;
    border-radius: 14px;
    padding: 6px;
    color: $MUTED;
}
QPushButton#SidebarToggle:hover {
    background: $CARD_HOVER;
    border-color: $ACCENT_BORDER;
    color: $TEXT;
}

/* Pill buttons with bright gradient primary actions. */
QPushButton {
    background: $SURFACE;
    border: 1px solid $BORDER_LIGHT;
    border-radius: 14px;
    padding: 8px 16px;
    font-family: $FONT_DISPLAY;
    font-weight: 700;
}
QPushButton:hover {
    background: $CARD_HOVER;
    border-color: $ACCENT;
}
QPushButton:pressed {
    background: $CARD_DEEP;
    border-color: $BORDER_LIGHT;
}
QPushButton:disabled {
    color: $MUTED;
    border-color: $BORDER;
    background: $SURFACE;
}
QPushButton#PrimaryButton {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 $ACCENT, stop:1 $ACCENT_2);
    border: 1px solid $ACCENT_2;
    color: $BTN_TEXT;
    font-weight: 800;
    padding: 9px 18px;
}
QPushButton#PrimaryButton:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 $ACCENT_HOVER, stop:1 $ACCENT2_HOVER);
    border-color: $TEXT;
    color: $BTN_TEXT;
}
QPushButton#PrimaryButton:disabled {
    background: $SURFACE;
    border-color: $BORDER;
    color: $MUTED;
}
QPushButton#GhostButton {
    background: $PILL_BG;
    border: 1px solid $BORDER_LIGHT;
    color: $TEXT;
}
QPushButton#GhostButton:hover {
    background: $CARD_HOVER;
    border-color: $ACCENT;
}
QPushButton#DangerButton {
    background: $RED_SOFT;
    border: 1px solid $RED_BORDER;
    color: $RED_TEXT;
}
QPushButton#DangerButton:hover {
    background: $RED;
    border-color: $RED;
    color: #ffffff;
}
QPushButton#PanicButton {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 $RED, stop:1 $RED_DARK);
    border: 1px solid $RED_BORDER;
    border-radius: 14px;
    color: #ffffff;
    font-family: $FONT_DISPLAY;
    font-weight: 800;
    font-size: 9pt;
    letter-spacing: 0.4px;
    padding: 8px 14px;
}
QPushButton#PanicButton:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 $RED_HOVER, stop:1 $RED_DARK);
    border-color: $TEXT;
    color: #ffffff;
}
QPushButton#PanicButton:checked {
    background: $AMBER_SOFT;
    border: 2px solid $AMBER;
    color: $AMBER;
}
QPushButton#LinkButton {
    background: transparent;
    border: none;
    border-bottom: 1px solid transparent;
    color: $ACCENT_2;
    padding: 2px 4px;
    font-weight: 700;
    text-align: left;
}
QPushButton#LinkButton:hover {
    color: $TEXT;
    border-bottom-color: $ACCENT;
}
QPushButton#MiniButton {
    background: $PILL_BG;
    border: 1px solid $BORDER;
    border-radius: 12px;
    padding: 3px 7px;
    color: $MUTED;
}
QPushButton#MiniButton:hover {
    background: $CARD_HOVER;
    border-color: $ACCENT;
    color: $TEXT;
}

/* Inputs and pickers: soft rounded pills. */
QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QComboBox {
    background: $INPUT_BG;
    border: 1px solid $BORDER_LIGHT;
    border-radius: 12px;
    padding: 7px 12px;
    selection-background-color: $ACCENT;
    selection-color: $BTN_TEXT;
}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {
    border: 2px solid $ACCENT;
}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {
    color: $MUTED;
    background: $CARD_DEEP;
}
QComboBox::drop-down {
    border: none;
    width: 24px;
}
QComboBox QAbstractItemView {
    background: $CARD;
    border: 1px solid $ACCENT_BORDER;
    border-radius: 12px;
    selection-background-color: $CARD_HOVER;
    selection-color: $TEXT;
    outline: none;
    padding: 6px;
}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
    width: 18px;
    background: $SURFACE;
    border: none;
    border-radius: 6px;
}

/* Sliders */
QSlider::groove:horizontal {
    height: 6px;
    background: $SURFACE;
    border: 1px solid $BORDER;
    border-radius: 3px;
}
QSlider::sub-page:horizontal {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 $ACCENT, stop:1 $ACCENT_2);
    border-radius: 3px;
}
QSlider::handle:horizontal {
    width: 16px;
    height: 16px;
    margin: -7px 0;
    border-radius: 8px;
    background: $TEXT;
    border: 2px solid $ACCENT;
}
QCheckBox {
    spacing: ${P2PX};
}
QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border-radius: 6px;
    border: 1px solid $BORDER_LIGHT;
    background: $SURFACE;
}
QCheckBox::indicator:checked {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 $ACCENT, stop:1 $ACCENT_2);
    border-color: $ACCENT_2;
    image: none;
}
QRadioButton::indicator {
    width: 16px; height: 16px; border-radius: 8px;
    border: 1px solid $BORDER_LIGHT; background: $SURFACE;
}
QRadioButton::indicator:checked { background: $ACCENT; border-color: $ACCENT_2; }

/* Lists / tables */
QListWidget, QTableWidget, QTreeWidget {
    background: $CARD_DEEP;
    border: 1px solid $BORDER;
    border-radius: ${R2PX};
    gridline-color: $BORDER;
    alternate-background-color: $SURFACE;
    selection-color: $TEXT;
}
QListWidget::item {
    padding: ${P2PX} ${P3PX};
    border-bottom: 1px solid $BORDER;
}
QListWidget::item:selected {
    background: $CARD_HOVER;
    border-left: 3px solid $ACCENT_2;
}
QHeaderView::section {
    background: $BG_2;
    color: $MUTED;
    border: none;
    border-bottom: 1px solid $BORDER;
    padding: ${P2PX} ${P2PX};
    font-family: $FONT_DISPLAY;
    font-weight: 700;
    letter-spacing: 0.3px;
}
QTableWidget::item {
    padding: ${P1PX} ${P2PX};
}
QTableCornerButton::section {
    background: $BG_2;
    border: none;
}

/* Scroll areas keep the glowing seasonal backdrop visible behind their content */
QScrollArea {
    background: transparent;
    border: none;
}
QScrollArea > QWidget#qt_scrollarea_viewport,
QScrollArea > QWidget > QWidget {
    background: transparent;
}
QAbstractScrollArea::corner {
    background: transparent;
}
QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: $BORDER_LIGHT;
    border-radius: 5px;
    min-height: 32px;
}
QScrollBar::handle:vertical:hover { background: $ACCENT; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal {
    background: transparent; height: 10px; margin: 2px;
}
QScrollBar::handle:horizontal { background: $BORDER_LIGHT; border-radius: 5px; min-width: 32px; }
QScrollBar::handle:horizontal:hover { background: $ACCENT; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }

/* Slim status bar */
QStatusBar {
    background: $BG_2;
    border-top: 1px solid $BORDER;
    color: $MUTED;
    font-size: 8.6pt;
}
QStatusBar::item { border: none; }

/* Sound tiles are custom-painted in widgets.SoundCard; QSS keeps them transparent. */
QFrame#SoundCard {
    background: transparent;
    border: none;
}
QLabel#CardTitle {
    font-family: $FONT_DISPLAY;
    font-size: 11pt;
    font-weight: 800;
    color: $TEXT;
}
QLabel#HotkeyBadge {
    font-family: $FONT_MONO;
    font-size: 7.8pt;
    font-weight: 700;
    color: $ACCENT_2;
    background: $PILL_BG;
    border: 1px solid $ACCENT_BORDER;
    border-radius: 10px;
    padding: 3px 8px;
}
QLabel#HotkeyBadge[missing="true"] {
    color: $MUTED;
    background: transparent;
    border: 1px dashed $BORDER_LIGHT;
}
QLabel#TriggerText {
    color: $MUTED;
    font-size: 8.3pt;
}
QLabel#EditMini {
    color: $MUTED;
}

/* Transcript */
QPlainTextEdit#Transcript {
    font-family: $FONT_MONO;
    font-size: 9.5pt;
    background: $BG_2;
    border: 1px solid $BORDER;
    border-radius: 14px;
}
QGroupBox {
    margin-top: ${P5PX};
    padding: ${P5PX} ${P5PX} ${P5PX} ${P5PX};
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: ${P4PX};
    padding: 0 ${P2PX};
    color: $ACCENT_2;
    font-family: $FONT_DISPLAY;
    font-size: 11pt;
    font-weight: 800;
    letter-spacing: 0.4px;
}
QSplitter::handle { background: $BORDER; width: 2px; }
QMenu {
    background: $CARD;
    border: 1px solid $ACCENT_BORDER;
    border-radius: 14px;
    padding: 6px;
}
QMenu::item { padding: 7px 18px; border-radius: 9px; }
QMenu::item:selected { background: $CARD_HOVER; color: $TEXT; }
QProgressBar {
    background: $SURFACE;
    border: 1px solid $BORDER;
    border-radius: 8px;
    text-align: center;
    height: 16px;
}
QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 $ACCENT, stop:1 $ACCENT_2);
    border-radius: 7px;
}

/* Keyboard focus - clearly visible on every control (static, no motion). */
QPushButton:focus {
    border: 2px solid $TEXT;
    background: $CARD_HOVER;
}
QPushButton#NavButton:focus {
    border: 2px solid $ACCENT_2;
    color: $TEXT;
    background: $CARD_HOVER;
}
QPushButton#SidebarLicenseButton:focus {
    border: 2px solid $ACCENT_2;
    color: $TEXT;
    background: $CARD_HOVER;
}
QPushButton#PrimaryButton:focus {
    border: 2px solid $TEXT;
    padding: 9px 18px;
}
QPushButton#GhostButton:focus {
    border: 2px solid $ACCENT_2;
    background: $CARD_HOVER;
}
QPushButton#DangerButton:focus {
    border: 2px solid $TEXT;
}
QPushButton#PanicButton:focus {
    border: 2px solid $TEXT;
}
QPushButton#LinkButton:focus, QPushButton#MiniButton:focus {
    border: 2px solid $ACCENT_2;
    background: $CARD_HOVER;
}
QCheckBox:focus, QRadioButton:focus {
    color: $ACCENT_2;
}
QCheckBox::indicator:focus, QRadioButton::indicator:focus {
    border: 2px solid $TEXT;
}
QSlider:focus::handle:horizontal {
    border: 2px solid $TEXT;
}
QListWidget:focus, QTableWidget:focus, QTreeWidget:focus {
    border: 2px solid $ACCENT;
}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {
    border: 2px solid $ACCENT;
}
QFrame#SoundCard:focus {
    border: none;
    background: transparent;
}
QMenu::item:focus, QMenu::item:selected {
    background: $CARD_HOVER;
}
QAbstractItemView::item:focus {
    border: 1px solid $ACCENT_2;
}
"""
)


def _template_values(palette) -> dict[str, str]:
    bg = palette.bg
    bg2 = palette.bg2
    surface = palette.surface
    card = palette.card
    accent = palette.accent
    accent2 = palette.accent2
    return {
        "FONT_FAMILY": FONT_FAMILY,
        "FONT_DISPLAY": FONT_DISPLAY,
        "FONT_MONO": FONT_MONO,
        "BG": bg,
        "BG_2": bg2,
        "SURFACE": surface,
        "CARD": card,
        "CARD_HOVER": palette.card_hover,
        "CARD_DEEP": mix(bg2, card, 0.35),
        "BORDER": palette.border,
        "BORDER_LIGHT": palette.border_light,
        "TEXT": palette.text,
        "MUTED": palette.muted,
        "ACCENT": accent,
        "ACCENT_2": accent2,
        "ACCENT_HOVER": lighten(accent, 0.14),
        "ACCENT2_HOVER": lighten(accent2, 0.14),
        "VIOLET": palette.violet,
        "AMBER": palette.amber,
        "GREEN": palette.green,
        "RED": palette.red,
        "RED_DARK": palette.red_dark,
        "RED_HOVER": lighten(palette.red, 0.12),
        "BTN_TEXT": "#140b2a",
        "SIDEBAR_TOP": mix(bg2, palette.violet, 0.07),
        "SIDEBAR_MID": mix(bg2, bg, 0.35),
        "SIDEBAR_BOTTOM": mix(bg, "#05040c", 0.30),
        "TOPBAR_BG": mix(bg2, bg, 0.35),
        "PILL_BG": mix(card, bg2, 0.35),
        "INPUT_BG": mix(surface, bg2, 0.30),
        "ACCENT_SOFT": mix(card, accent, 0.18),
        "ACCENT_BORDER": mix(card, accent, 0.55),
        "NAV_ACTIVE_A": mix(card, accent, 0.38),
        "NAV_ACTIVE_B": mix(card, accent2, 0.22),
        "GREEN_SOFT": mix(card, palette.green, 0.18),
        "GREEN_BORDER": mix(card, palette.green, 0.55),
        "AMBER_SOFT": mix(card, palette.amber, 0.18),
        "AMBER_BORDER": mix(card, palette.amber, 0.55),
        "AMBER_TEXT": mix(palette.amber, "#ffffff", 0.20),
        "RED_SOFT": mix(card, palette.red, 0.20),
        "RED_BORDER": mix(card, palette.red, 0.60),
        "RED_TEXT": mix(palette.red, "#ffffff", 0.18),
        "P1": str(SPACE_1),
        "P2": str(SPACE_2),
        "P3": str(SPACE_3),
        "P4": str(SPACE_4),
        "P5": str(SPACE_5),
        "R1": str(RADIUS_1),
        "R2": str(RADIUS_2),
        "P1PX": f"{SPACE_1}px",
        "P2PX": f"{SPACE_2}px",
        "P3PX": f"{SPACE_3}px",
        "P4PX": f"{SPACE_4}px",
        "P5PX": f"{SPACE_5}px",
        "R1PX": f"{RADIUS_1}px",
        "R2PX": f"{RADIUS_2}px",
        "R3PX": f"{RADIUS_3}px",
    }


def _build_qss(palette) -> str:
    return _QSS_TEMPLATE.substitute(_template_values(palette))


def set_palette(palette) -> None:
    """Update the module palette globals used by custom-painted widgets."""
    globals().update(
        BG=palette.bg,
        BG_2=palette.bg2,
        SURFACE=palette.surface,
        CARD=palette.card,
        CARD_HOVER=palette.card_hover,
        BORDER=palette.border,
        BORDER_LIGHT=palette.border_light,
        TEXT=palette.text,
        MUTED=palette.muted,
        ACCENT=palette.accent,
        ACCENT_2=palette.accent2,
        VIOLET=palette.violet,
        AMBER=palette.amber,
        GREEN=palette.green,
        RED=palette.red,
        RED_DARK=palette.red_dark,
        QSS=_build_qss(palette),
        ACTIVE_SEASON=palette,
    )


set_palette(_PALETTE)


def set_tone(widget, tone: str) -> None:
    """Set the semantic colour tone (ok, warn, error, muted) on a QLabel."""
    widget.setProperty("tone", str(tone or ""))
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


def apply_theme(app) -> None:
    """Apply the neon Havoc look to a QApplication."""
    set_palette(_PALETTE)
    if app.styleSheet() != QSS:
        app.setStyleSheet(QSS)


__all__ = [
    "ACCENT",
    "ACCENT_2",
    "ACTIVE_SEASON",
    "AMBER",
    "BG",
    "BG_2",
    "BORDER",
    "BORDER_LIGHT",
    "CARD",
    "CARD_HOVER",
    "CARD_MIN_HEIGHT",
    "CONTENT_WIDTH",
    "FONT_DISPLAY",
    "FONT_FAMILY",
    "FONT_MONO",
    "GREEN",
    "HERO_WIDTH",
    "LEFT_PANE_WIDTH",
    "MIN_WINDOW_HEIGHT",
    "MIN_WINDOW_WIDTH",
    "MUTED",
    "PHI",
    "QSS",
    "RADIUS_1",
    "RADIUS_2",
    "RADIUS_3",
    "RADIUS_4",
    "RED",
    "RED_DARK",
    "SIDEBAR_COLLAPSED_WIDTH",
    "SIDEBAR_WIDTH",
    "SPACE_1",
    "SPACE_2",
    "SPACE_3",
    "SPACE_4",
    "SPACE_5",
    "SPACE_6",
    "SPACE_7",
    "SURFACE",
    "TEXT",
    "TILE_WIDTH",
    "VIOLET",
    "WAVE_INTERVAL_MS",
    "WINDOW_HEIGHT",
    "WINDOW_WIDTH",
    "apply_theme",
    "darken",
    "golden_cut",
    "lighten",
    "mix",
    "set_palette",
    "set_tone",
]
