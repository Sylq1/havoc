"""Reusable Havoc widgets: dB meters, hotkey capture, sound cards."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QAction,
    QBrush,
    QColor,
    QFont,
    QFontMetrics,
    QKeyEvent,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..hotkeys import HotkeyError, canonical_hotkey, parse_hotkey
from ..i18n import tr
from . import theme
from .icon import make_icon


def fmt_db(value: float) -> str:
    if value is None or value <= -100.0:
        return "-inf dB"
    return f"{value:+.1f} dB" if value > 0 else f"{value:.1f} dB"


class WrapLabel(QLabel):
    """Word-wrapped label that keeps enough height in Qt layouts.

    Qt layouts ignore ``heightForWidth`` for wrapped QLabels in several
    containers (QFormLayout, QHBoxLayout, scroll areas), which clips long
    translations.  This label updates its minimum height from the actual width
    whenever the text, font, style or width changes.
    """

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self._syncing = False
        self.setWordWrap(True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)

    def _sync_height(self) -> None:
        if self._syncing or not self.wordWrap():
            return
        width = self.width()
        if width <= 0:
            return
        self._syncing = True
        try:
            # QLabel.heightForWidth() already includes style-sheet padding and
            # borders, but it also returns at least minimumHeight().  Reset the
            # previous minimum first so repeated resize events never add the
            # padding again (that used to make labels grow without bound).
            if self.minimumHeight() != 0:
                self.setMinimumHeight(0)
            needed = self.heightForWidth(width) if self.text() else 0
            if needed < 0:
                needed = 0
            if self.minimumHeight() != needed or self.property("havocWrappedHeight") != needed:
                self.setProperty("havocWrappedHeight", needed)
                self.setMinimumHeight(needed)
                self.updateGeometry()
        finally:
            self._syncing = False

    def setText(self, text: str) -> None:  # noqa: N802 (Qt naming)
        super().setText(text)
        self._sync_height()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._sync_height()

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() in (QEvent.FontChange, QEvent.StyleChange, QEvent.LayoutDirectionChange):
            self._sync_height()



class WrapCheckBox(QWidget):
    """Check box whose label wraps instead of forcing a wide minimum layout.

    Qt's QCheckBox paints a single line and reports the full text width as its
    minimum width, which made translated sound-editor forms wider than their
    scroll card (clipping fields and buttons).  This keeps a real QCheckBox for
    focus/keyboard state and shows the text in a wrapping WrapLabel.
    """

    toggled = Signal(bool)

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._check = QCheckBox(self)
        self._label = WrapLabel(text, self)
        self._label.setStyleSheet("background: transparent;")
        self._label.setCursor(Qt.PointingHandCursor)
        self._label.installEventFilter(self)
        self._check.setAccessibleName(text)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(self._check, 0, Qt.AlignTop)
        layout.addWidget(self._label, 1)
        self._check.toggled.connect(self.toggled.emit)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if obj is self._label and event.type() == QEvent.MouseButtonRelease:
            if self.isEnabled():
                self._check.toggle()
            return True
        return super().eventFilter(obj, event)

    def text(self) -> str:
        return self._label.text()

    def setText(self, text: str) -> None:  # noqa: N802
        self._label.setText(text)
        self._check.setAccessibleName(text)

    def isChecked(self) -> bool:  # noqa: N802
        return self._check.isChecked()

    def setChecked(self, checked: bool) -> None:  # noqa: N802
        self._check.setChecked(checked)

    def toggle(self) -> None:
        self._check.toggle()


class MeterBar(QWidget):
    """Horizontal dB meter (-60..0 dBFS) with peak marker and numeric readout."""

    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.title = title
        self._value = -120.0
        self._peak = -120.0
        self._smooth_peak = -120.0
        self.setMinimumHeight(54)
        self.setMinimumWidth(200)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_levels(self, rms_db: float, peak_db: float = -120.0) -> None:
        self._value = max(-120.0, min(0.0, float(rms_db)))
        self._peak = max(-120.0, min(0.0, float(peak_db)))
        if self._peak > self._smooth_peak:
            self._smooth_peak = self._peak
        else:
            self._smooth_peak = max(self._peak, self._smooth_peak - 1.2)
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(260, 54)

    @staticmethod
    def _frac(db: float) -> float:
        return max(0.0, min(1.0, (db + 60.0) / 60.0))

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        # Title + value row
        f = QFont(self.font())
        f.setPointSizeF(8.6)
        f.setBold(True)
        p.setFont(f)
        rtl = self.layoutDirection() == Qt.RightToLeft
        p.setPen(QColor(theme.MUTED))
        title_rect = QRectF(70 if rtl else 0, 0, max(1, w - 70), 16)
        title_align = (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignVCenter
        title_text = QFontMetrics(f).elidedText(self.title.upper(), Qt.ElideRight, max(20, int(w - 74)))
        p.drawText(title_rect, title_align, title_text)
        f.setBold(False)
        p.setFont(f)
        col = QColor(theme.GREEN if self._value < -9 else (theme.AMBER if self._value < -3 else theme.RED))
        p.setPen(col)
        text = "-inf dB" if self._value <= -100 else f"{self._value:5.1f} dB"
        value_rect = QRectF(0 if rtl else w - 80, 0, 80, 16)
        value_align = (Qt.AlignLeft if rtl else Qt.AlignRight) | Qt.AlignVCenter
        p.drawText(value_rect, value_align, text)
        # Bar
        top = 20.0
        bar_h = 16.0
        bar = QRectF(0, top, w, bar_h)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(theme.SURFACE))
        p.drawRoundedRect(bar, 5, 5)
        frac = self._frac(self._value)
        if frac > 0.001:
            fill_w = max(4.0, w * frac)
            fill = QRectF(0, top, fill_w, bar_h)
            grad = QLinearGradient(0, 0, w, 0)
            grad.setColorAt(0.0, QColor("#10b981"))
            grad.setColorAt(0.55, QColor("#22d3ee"))
            grad.setColorAt(0.80, QColor("#fbbf24"))
            grad.setColorAt(1.0, QColor("#ff4d5e"))
            p.setBrush(grad)
            p.drawRoundedRect(fill, 5, 5)
        # Tick marks
        p.setPen(QPen(QColor(255, 255, 255, 36), 1))
        for db in (-48, -36, -24, -12, -6):
            x = w * self._frac(db)
            p.drawLine(int(x), int(top + bar_h - 5), int(x), int(top + bar_h - 1))
        # Peak marker
        if self._smooth_peak > -99:
            x = w * self._frac(self._smooth_peak)
            p.setPen(QPen(QColor(255, 255, 255, 220), 2))
            p.drawLine(int(x), int(top + 1), int(x), int(top + bar_h - 1))
        # Labels
        f.setPointSizeF(7.2)
        p.setFont(f)
        p.setPen(QColor(theme.MUTED))
        for db, label in ((-60, "-60"), (-36, "-36"), (-24, "-24"), (-12, "-12"), (0, "0 dB")):
            x = w * self._frac(db)
            align = Qt.AlignLeft if db == -60 else (Qt.AlignRight if db == 0 else Qt.AlignHCenter)
            p.drawText(QRectF(x - 16, top + bar_h + 2, 32, 12), align | Qt.AlignVCenter, label)
        p.end()


# Qt key -> Havoc key name (for the hotkey capture field).
# Shifted symbols report their shifted character as key; map them back to
# the physical key so Shift+1 can be captured as "Ctrl+Alt+Shift+1".
_SHIFTED_KEYS = {
    Qt.Key_Exclam: "1", Qt.Key_At: "2", Qt.Key_NumberSign: "3", Qt.Key_Dollar: "4",
    Qt.Key_Percent: "5", Qt.Key_AsciiCircum: "6", Qt.Key_Ampersand: "7",
    Qt.Key_Asterisk: "8", Qt.Key_ParenLeft: "9", Qt.Key_ParenRight: "0",
    Qt.Key_Underscore: "Minus", Qt.Key_BraceLeft: "BracketLeft",
    Qt.Key_BraceRight: "BracketRight", Qt.Key_Bar: "Backslash", Qt.Key_Colon: "Semicolon",
    Qt.Key_QuoteDbl: "Quote", Qt.Key_Less: "Comma", Qt.Key_Greater: "Period",
    Qt.Key_Question: "Slash", Qt.Key_AsciiTilde: "Backquote",
}


def qt_key_name(key: int, modifiers: Qt.KeyboardModifier = Qt.NoModifier) -> str | None:
    """Map a Qt key code to a canonical Havoc key name."""
    if key in _SHIFTED_KEYS:
        return _SHIFTED_KEYS[key]
    special = {
        Qt.Key_Space: "Space", Qt.Key_Tab: "Tab", Qt.Key_Return: "Enter",
        Qt.Key_Enter: "Enter", Qt.Key_Escape: "Esc", Qt.Key_Insert: "Insert",
        Qt.Key_Delete: "Delete", Qt.Key_Home: "Home", Qt.Key_End: "End",
        Qt.Key_PageUp: "PageUp", Qt.Key_PageDown: "PageDown", Qt.Key_Up: "Up",
        Qt.Key_Down: "Down", Qt.Key_Left: "Left", Qt.Key_Right: "Right",
        Qt.Key_Pause: "Pause", Qt.Key_Print: "PrintScreen",
        Qt.Key_Comma: "Comma", Qt.Key_Period: "Period", Qt.Key_Slash: "Slash",
        Qt.Key_Semicolon: "Semicolon", Qt.Key_Minus: "Minus", Qt.Key_Equal: "Plus",
        Qt.Key_BracketLeft: "BracketLeft", Qt.Key_BracketRight: "BracketRight",
        Qt.Key_Backslash: "Backslash", Qt.Key_Apostrophe: "Quote", Qt.Key_QuoteLeft: "Backquote",
        Qt.Key_Plus: "NumpadAdd",
    }
    if key in special:
        return special[key]
    if Qt.Key_A <= key <= Qt.Key_Z:
        return chr(ord("A") + (key - Qt.Key_A))
    if Qt.Key_0 <= key <= Qt.Key_9:
        return chr(ord("0") + (key - Qt.Key_0))
    if Qt.Key_F1 <= key <= Qt.Key_F24:
        return f"F{1 + key - Qt.Key_F1}"
    return None


def _modifiers_from_qt(mods: Qt.KeyboardModifier) -> list[str]:
    out: list[str] = []
    if mods & Qt.ControlModifier:
        out.append("Ctrl")
    if mods & Qt.AltModifier:
        out.append("Alt")
    if mods & Qt.ShiftModifier:
        out.append("Shift")
    if mods & Qt.MetaModifier:
        out.append("Win")
    return out


class HotkeyEdit(QLineEdit):
    """Read-only field: click, press a key combination, it becomes the hotkey."""

    hotkeyChanged = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setReadOnly(True)
        self.setPlaceholderText(tr("Click here and press keys (e.g. Ctrl+Alt+5)"))
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumWidth(190)
        self.setToolTip(tr("Click and press a key combination. Backspace or Delete clears the hotkey."))

    def set_hotkey(self, text: str) -> None:
        try:
            canon = canonical_hotkey(text) if text else ""
        except HotkeyError:
            canon = ""
        self.setText(canon)

    def hotkey(self) -> str:
        return self.text().strip()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        key = event.key()
        if key in (Qt.Key_Backspace, Qt.Key_Delete):
            self.setText("")
            self.hotkeyChanged.emit("")
            event.accept()
            return
        if key in (Qt.Key_Control, Qt.Key_Alt, Qt.Key_Shift, Qt.Key_Meta, Qt.Key_AltGr, Qt.Key_Super_L, Qt.Key_Super_R):
            event.accept()
            return
        name = qt_key_name(key, event.modifiers())
        if name is None:
            event.accept()
            return
        mods = _modifiers_from_qt(event.modifiers())
        # Shift is implicit for symbols (e.g. "+") and for upper-case letters;
        # keep whatever modifiers the user held.
        raw = "+".join(mods + [name])
        try:
            canon = canonical_hotkey(raw)
        except HotkeyError:
            self.setText("")
            self.hotkeyChanged.emit("")
            event.accept()
            return
        self.setText(canon)
        self.hotkeyChanged.emit(canon)
        event.accept()


TILE_PALETTES = (
    ("#8b5cf6", "#ff4d9d"),
    ("#2dd4bf", "#3b82f6"),
    ("#ff7a59", "#ffd166"),
    ("#f472b6", "#a78bfa"),
    ("#34d399", "#22d3ee"),
    ("#facc15", "#ff7a59"),
    ("#60a5fa", "#c084fc"),
    ("#fb7185", "#f472b6"),
)


def tile_tone(sound_id: str) -> tuple[str, str]:
    """Stable bright gradient pair for a sound tile."""
    seed = sum((index + 1) * ord(ch) for index, ch in enumerate(str(sound_id or "havoc")))
    return TILE_PALETTES[seed % len(TILE_PALETTES)]


class SoundCard(QFrame):
    """One large rounded sound tile on the soundboard."""

    play_requested = Signal(str)
    edit_requested = Signal(str)

    def __init__(self, sound, has_audio: bool = True, taken_hotkey: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.sound_id = sound.id
        self.setObjectName("SoundCard")
        self.setProperty("playing", "false")
        self.setProperty("missing", "true" if not has_audio else "false")
        self.setFixedHeight(theme.CARD_MIN_HEIGHT)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(sound.title)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._context_menu)
        self._tone = tile_tone(self.sound_id)
        self._hover = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 12, 10)
        lay.setSpacing(3)

        top = QHBoxLayout()
        top.setSpacing(6)
        self.orb_holder = QWidget()
        self.orb_holder.setFixedSize(58, 58)
        self.orb_holder.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        top.addWidget(self.orb_holder)
        top.addStretch(1)
        self.edit_button = QPushButton()
        self.edit_button.setObjectName("MiniButton")
        self.edit_button.setIcon(make_icon("edit", theme.MUTED, 14))
        self.edit_button.setFixedSize(30, 30)
        self.edit_button.setToolTip(tr("Edit hotkey, volume trim, cooldown and on/off"))
        self.edit_button.setAccessibleName(tr("Edit sound"))
        self.edit_button.clicked.connect(lambda: self.edit_requested.emit(self.sound_id))
        top.addWidget(self.edit_button, 0, Qt.AlignTop)
        lay.addLayout(top)

        self.title_label = QLabel()
        self.title_label.setObjectName("CardTitle")
        self.title_label.setTextFormat(Qt.PlainText)
        self.title_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.title_label.setMinimumWidth(10)
        self.title_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        lay.addWidget(self.title_label)

        self.trigger_label = QLabel()
        self.trigger_label.setObjectName("TriggerText")
        self.trigger_label.setTextFormat(Qt.PlainText)
        self.trigger_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.trigger_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        lay.addWidget(self.trigger_label)

        lay.addStretch(1)
        self.hotkey_label = QLabel()
        self.hotkey_label.setObjectName("HotkeyBadge")
        self.hotkey_label.setTextFormat(Qt.PlainText)
        self.hotkey_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.hotkey_label.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        lay.addWidget(self.hotkey_label, 0, Qt.AlignLeading)

        self._sound = sound
        self._has_audio = has_audio
        self._taken_hotkey = taken_hotkey
        self.set_sound(sound, has_audio, taken_hotkey)

    def set_sound(self, sound, has_audio: bool, taken_hotkey: bool = False) -> None:
        self._sound = sound
        self._has_audio = has_audio
        self._taken_hotkey = taken_hotkey
        self.setToolTip("")
        fm = QFontMetrics(self.title_label.font())
        elide = Qt.ElideLeft if self.layoutDirection() == Qt.RightToLeft else Qt.ElideRight
        self.title_label.setText(fm.elidedText(sound.title, elide, max(120, self.width() - 48)))
        if sound.hotkey:
            self.hotkey_label.setText(sound.hotkey)
            self.hotkey_label.setProperty("missing", "false")
        else:
            self.hotkey_label.setText(tr("no hotkey"))
            self.hotkey_label.setProperty("missing", "true")
        self.hotkey_label.style().unpolish(self.hotkey_label)
        self.hotkey_label.style().polish(self.hotkey_label)
        trig = sound.triggers[0] if sound.triggers else ""
        more = f"  +{len(sound.triggers) - 1}" if len(sound.triggers) > 1 else ""
        flags = []
        if sound.scream:
            flags.append(tr("scream"))
        if not sound.trigger_on_partial:
            flags.append(tr("final only"))
        if taken_hotkey:
            flags.append(tr("hotkey taken"))
        extra = ("  ·  " + ", ".join(flags)) if flags else ""
        line = f"“{trig}”{more}{extra}" if trig else (extra.strip(" ·") or tr("no trigger words"))
        if not has_audio:
            line = tr("⚠ audio file missing — reinstall the pack")
        fm2 = QFontMetrics(self.trigger_label.font())
        self.trigger_label.setText(fm2.elidedText(line, elide, max(140, self.width() - 26)))
        tip = [sound.title]
        if sound.triggers:
            tip.append(tr("Triggers: {list}", list=", ".join(sound.triggers)))
        if sound.hotkey:
            tip.append(tr("Hotkey: {hotkey}", hotkey=sound.hotkey))
        tip.append(tr("Overlap: {overlap} · Cooldown: {cooldown:.1f}s · Trim: {trim:+.1f} dB", overlap=sound.overlap, cooldown=sound.cooldown_s, trim=sound.volume_trim_db))
        if not has_audio:
            tip.append(tr("The audio file is missing on disk."))
        if taken_hotkey:
            tip.append(tr("This hotkey is registered by another app or game; choose a different one in the editor."))
        self.setToolTip("\n".join(tip))
        self.setAccessibleName(sound.title)
        self.setAccessibleDescription(line)
        self.update()

    def set_playing(self, playing: bool) -> None:
        val = "true" if playing else "false"
        if self.property("playing") != val:
            self.setProperty("playing", val)
            self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self.play_requested.emit(self.sound_id)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self.edit_requested.emit(self.sound_id)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.play_requested.emit(self.sound_id)
            event.accept()
            return
        if event.key() == Qt.Key_F2:
            self.edit_requested.emit(self.sound_id)
            event.accept()
            return
        if event.key() == Qt.Key_Menu or (
            event.key() == Qt.Key_F10 and bool(event.modifiers() & Qt.ShiftModifier)
        ):
            self._context_menu(self.rect().center())
            event.accept()
            return
        super().keyPressEvent(event)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if hasattr(self, "_sound"):
            self.set_sound(self._sound, self._has_audio, self._taken_hotkey)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        playing = self.property("playing") == "true"
        missing = not self._has_audio
        tone_a, tone_b = self._tone
        accent_mix = 0.40 if playing else 0.12
        card = QRectF(self.rect()).adjusted(1.5, 1.0, -1.5, -5.0)
        radius = float(theme.RADIUS_3)

        # Soft drop shadow.
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(4, 2, 14, 90))
        p.drawRoundedRect(card.translated(0.0, 4.0), radius, radius)

        path = QPainterPath()
        path.addRoundedRect(card, radius, radius)
        body = QLinearGradient(card.topLeft(), card.bottomRight())
        body.setColorAt(0.0, QColor(theme.mix(theme.CARD, tone_a, accent_mix + (0.10 if self._hover else 0.0))))
        body.setColorAt(0.60, QColor(theme.mix(theme.CARD, theme.BG_2, 0.32)))
        body.setColorAt(1.0, QColor(theme.mix(theme.BG_2, tone_b, accent_mix * 0.65)))
        p.fillPath(path, QBrush(body))

        # Soft glow from the tile colour in the top-left corner.
        p.save()
        p.setClipPath(path)
        glow = QRadialGradient(QPointF(card.left() + 46.0, card.top() + 38.0), max(90.0, card.width() * 0.62))
        g0 = QColor(tone_a)
        g0.setAlpha(82 if playing else (48 if self._hover else 32))
        g1 = QColor(tone_a)
        g1.setAlpha(0)
        glow.setColorAt(0.0, g0)
        glow.setColorAt(1.0, g1)
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawRect(card)
        p.restore()

        # Border / focus ring.
        if missing:
            border = QPen(QColor(theme.AMBER), 1.6, Qt.DashLine)
        elif self.hasFocus():
            border = QPen(QColor(theme.TEXT), 2.4)
        elif playing:
            border = QPen(QColor(theme.lighten(tone_b, 0.20)), 2.2)
        else:
            border = QPen(QColor(theme.mix(theme.BORDER, tone_a, 0.50 if self._hover else 0.28)), 1.3)
        p.setPen(border)
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)

        # Top highlight line for a soft glassy edge.
        highlight = QColor("#ffffff")
        highlight.setAlpha(22)
        p.setPen(QPen(highlight, 1.0))
        p.drawLine(int(card.left() + radius * 0.6), int(card.top() + 1.0), int(card.right() - radius * 0.6), int(card.top() + 1.0))

        # Round gradient orb with play glyph or live bars.
        orb = QRectF(16.0, 14.0, 58.0, 58.0)
        orb_center = orb.center()
        orb_glow = QRadialGradient(orb_center, 39.0)
        og = QColor(tone_b if playing else tone_a)
        og.setAlpha(100 if playing else 52)
        og0 = QColor(theme.BG)
        og0.setAlpha(0)
        orb_glow.setColorAt(0.55, og)
        orb_glow.setColorAt(1.0, og0)
        p.setPen(Qt.NoPen)
        p.setBrush(orb_glow)
        p.drawEllipse(orb_center, 39.0, 39.0)
        orb_grad = QRadialGradient(QPointF(orb.left() + 20.0, orb.top() + 16.0), 62.0)
        orb_grad.setColorAt(0.0, QColor(theme.lighten(tone_a, 0.26)))
        orb_grad.setColorAt(0.55, QColor(tone_a))
        orb_grad.setColorAt(1.0, QColor(tone_b))
        p.setBrush(orb_grad)
        p.setPen(QPen(QColor(theme.lighten(tone_a, 0.38)), 1.2))
        p.drawEllipse(orb)

        glyph = QColor("#ffffff")
        p.setPen(Qt.NoPen)
        p.setBrush(glyph)
        if missing:
            p.setPen(QPen(glyph, 3.0, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(orb.center().x(), orb.center().y() - 11), QPointF(orb.center().x(), orb.center().y() + 4))
            p.drawPoint(QPointF(orb.center().x(), orb.center().y() + 13))
        elif playing:
            # Three steady rounded bars (static live indicator, no flicker).
            for dx, height in ((-10.0, 16.0), (0.0, 26.0), (10.0, 20.0)):
                bar = QRectF(orb.center().x() + dx - 3.2, orb.center().y() - height / 2.0, 6.4, height)
                p.drawRoundedRect(bar, 3.2, 3.2)
        else:
            tri = QPainterPath()
            cx, cy = orb.center().x(), orb.center().y()
            tri.moveTo(QPointF(cx - 8.0, cy - 12.0))
            tri.lineTo(QPointF(cx + 12.0, cy))
            tri.lineTo(QPointF(cx - 8.0, cy + 12.0))
            tri.closeSubpath()
            p.setBrush(glyph)
            p.drawPath(tri)
        p.end()

    def _context_menu(self, pos: QPoint) -> None:
        menu = QMenu(self)
        act_play = QAction(tr("Play"), menu)
        act_edit = QAction(tr("Edit sound"), menu)
        act_play.triggered.connect(lambda: self.play_requested.emit(self.sound_id))
        act_edit.triggered.connect(lambda: self.edit_requested.emit(self.sound_id))
        menu.addAction(act_play)
        menu.addAction(act_edit)
        menu.exec(self.mapToGlobal(pos))


class SoundboardGrid(QWidget):
    """Responsive grid of large rounded SoundCards (no upload/drop in the free edition)."""

    play_requested = Signal(str)
    edit_requested = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._grid = _FlowGrid(self)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self._grid)
        self._cards: dict[str, SoundCard] = {}
        self._order: list[str] = []
        self._columns = 4
        self._sounds: list = []
        self._missing: set[str] = set()
        self._taken: set[str] = set()

    def clear(self) -> None:
        self._grid.clear()
        self._cards.clear()
        self._order.clear()

    def set_sounds(self, sounds: list, missing_ids: set[str] | None = None, taken_hotkeys: set[str] | None = None) -> None:
        self._sounds = list(sounds)
        self._missing = set(missing_ids or set())
        self._taken = set(taken_hotkeys or set())
        self._rebuild()

    def _rebuild(self) -> None:
        self._grid.clear()
        self._cards.clear()
        self._order = []
        for sound in self._sounds:
            card = SoundCard(sound, has_audio=sound.id not in self._missing, taken_hotkey=bool(sound.hotkey and sound.hotkey in self._taken))
            card.play_requested.connect(self.play_requested)
            card.edit_requested.connect(self.edit_requested)
            self._cards[sound.id] = card
            self._order.append(sound.id)
        self._relayout()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        cols = max(1, min(6, self.width() // 192))
        if cols != self._columns:
            self._columns = cols
            self._relayout()

    def _relayout(self) -> None:
        self._grid.relayout(self._order, self._cards, self._columns)

    def set_playing_ids(self, playing: set[str]) -> None:
        for sid, card in self._cards.items():
            card.set_playing(sid in playing)

    def refresh_theme(self) -> None:
        for card in self._cards.values():
            card.update()

class _FlowGrid(QWidget):
    """Tiny helper that places widgets in a grid with uniform column widths."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        from PySide6.QtWidgets import QGridLayout

        self._layout = QGridLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setHorizontalSpacing(theme.SPACE_4)
        self._layout.setVerticalSpacing(theme.SPACE_4)
        self._placed: list[QWidget] = []

    def clear(self) -> None:
        while self._layout.count():
            item = self._layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
        self._placed.clear()

    def relayout(self, order: list[str], cards: dict[str, SoundCard], columns: int) -> None:
        from PySide6.QtWidgets import QGridLayout

        for i in range(self._layout.count()):
            pass
        # Remove items from layout (cards stay alive in ``cards``).
        while self._layout.count():
            self._layout.takeAt(0)
        columns = max(1, columns)
        for col in range(8):
            self._layout.setColumnStretch(col, 1 if col < columns else 0)
        for idx, sid in enumerate(order):
            card = cards.get(sid)
            if card is None:
                continue
            self._layout.addWidget(card, idx // columns, idx % columns)
