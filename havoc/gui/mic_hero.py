"""Hero microphone control with a slow, soft live waveform ring.

The big circular microphone button is the main action on the soundboard: one
click switches the live audio engine on or off.  A responsive ring of rounded
bars moves gently with the microphone level.  Motion is deliberately slow
(40 ms timer, eased level) and there are no bright flashes or rapid changes.
When reduced motion is active the ring is static: it still grows with the
voice level, but nothing animates.
"""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import (
    QBrush,
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QFrame, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from ..i18n import tr
from . import theme

BUTTON_SIZE = 156
STAGE_SIZE = 320
BAR_COUNT = 52


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, float(value)))


def _ring_color(position: float, alpha: int) -> QColor:
    """Smooth colour around the ring: pink -> violet -> teal -> pink."""
    stops = (
        (0.0, theme.ACCENT_2),
        (0.34, theme.ACCENT),
        (0.64, theme.VIOLET),
        (0.86, theme.GREEN),
        (1.0, theme.ACCENT_2),
    )
    pos = _clamp(position) % 1.0
    for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
        if p0 <= pos <= p1:
            t = 0.0 if p1 == p0 else (pos - p0) / (p1 - p0)
            color = QColor(theme.mix(c0, c1, t))
            color.setAlpha(max(0, min(255, int(alpha))))
            return color
    color = QColor(theme.ACCENT_2)
    color.setAlpha(alpha)
    return color


def level_from_db(db: float) -> float:
    """Map a dBFS microphone level to a soft 0..1 waveform response."""
    try:
        value = float(db)
    except (TypeError, ValueError):
        return 0.0
    if value <= -55.0:
        return 0.0
    return _clamp((value + 55.0) / 49.0)


class MicButton(QPushButton):
    """Large round microphone button painted in code (no external images)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._live = False
        self._panic = False
        self._hover = False
        self.setFixedSize(BUTTON_SIZE, BUTTON_SIZE)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setFlat(True)
        self.setStyleSheet("QPushButton { background: transparent; border: none; padding: 0; }")
        self.setAccessibleName(tr("▶ Start audio"))
        self.setAccessibleDescription(tr("Start or stop the microphone / virtual cable / monitor audio engine"))
        self.setToolTip(tr("Start or stop the microphone / virtual cable / monitor audio engine"))

    @property
    def live(self) -> bool:
        return self._live

    def set_live(self, live: bool, *, panic: bool = False) -> None:
        live = bool(live) and not bool(panic)
        if live == self._live and bool(panic) == self._panic:
            return
        self._live = live
        self._panic = bool(panic)
        self.setAccessibleName(tr("■ Stop audio") if live else tr("▶ Start audio"))
        self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        center = QPointF(w / 2.0, h / 2.0)
        radius = min(w, h) / 2.0 - 9.0
        if self.isDown():
            radius -= 2.0
        accent = theme.ACCENT
        accent2 = theme.ACCENT_2
        violet = theme.VIOLET
        green = theme.GREEN
        red = theme.RED

        # Soft outer halo: static alpha, brighter only while live.
        halo_color = red if self._panic else (accent2 if self._live else accent)
        halo_alpha = 110 if self._live else (70 if self._hover else 42)
        halo = QRadialGradient(center, radius + 10.0)
        c0 = QColor(halo_color)
        c0.setAlpha(halo_alpha)
        c1 = QColor(halo_color)
        c1.setAlpha(0)
        halo.setColorAt(0.66, c0)
        halo.setColorAt(1.0, c1)
        p.setPen(Qt.NoPen)
        p.setBrush(halo)
        p.drawEllipse(center, radius + 10.0, radius + 10.0)

        # Main circle.
        body = QLinearGradient(center.x() - radius, center.y() - radius, center.x() + radius, center.y() + radius)
        if self._panic:
            body.setColorAt(0.0, QColor(theme.mix(red, "#ffffff", 0.12)))
            body.setColorAt(0.55, QColor(red))
            body.setColorAt(1.0, QColor(theme.darken(red, 0.55)))
        elif self._live:
            body.setColorAt(0.0, QColor(theme.lighten(accent2, 0.10)))
            body.setColorAt(0.48, QColor(accent))
            body.setColorAt(1.0, QColor(theme.mix(violet, green, 0.35)))
        else:
            body.setColorAt(0.0, QColor(theme.lighten(accent, 0.06)))
            body.setColorAt(0.50, QColor(theme.mix(accent, theme.BG_2, 0.22)))
            body.setColorAt(1.0, QColor(theme.mix(accent, theme.BG, 0.58)))
        p.setBrush(body)
        rim = QColor(theme.lighten(accent2 if self._live else accent, 0.35))
        p.setPen(QPen(rim, 3.0 if self._live else 2.0))
        p.drawEllipse(center, radius, radius)

        # Inner highlight ring.
        inner_pen = QColor("#ffffff")
        inner_pen.setAlpha(70 if self._live else 46)
        p.setPen(QPen(inner_pen, 1.4))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(center, radius - 7.0, radius - 7.0)

        # Microphone glyph (capsule, cradle, stem and base).
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#ffffff"))
        glyph_w = 25.0
        glyph_h = 39.0
        capsule = QRectF(center.x() - glyph_w / 2.0, center.y() - 31.0, glyph_w, glyph_h)
        p.drawRoundedRect(capsule, glyph_w / 2.0, glyph_w / 2.0)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor("#ffffff"), 4.4, Qt.SolidLine, Qt.RoundCap))
        cradle = QRectF(center.x() - 21.0, center.y() - 16.0, 42.0, 35.0)
        p.drawArc(cradle, 190 * 16, 160 * 16)
        p.drawLine(QPointF(center.x(), center.y() + 19.0), QPointF(center.x(), center.y() + 32.0))
        p.drawLine(QPointF(center.x() - 13.0, center.y() + 32.0), QPointF(center.x() + 13.0, center.y() + 32.0))

        if self._live:
            # Small steady live indicator (static, no pulse).
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#ffffff"))
            p.drawEllipse(QPointF(center.x(), center.y() - radius + 15.0), 3.2, 3.2)

        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(theme.TEXT), 2.5))
            p.drawEllipse(center, radius + 5.0, radius + 5.0)
        p.end()


class WaveformStage(QWidget):
    """Responsive waveform ring around the :class:`MicButton`."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("WaveformStage")
        self.setFixedSize(STAGE_SIZE, STAGE_SIZE)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.button = MicButton(self)
        self._live = False
        self._panic = False
        self._reduce_motion = False
        self._target_level = 0.0
        self._level = 0.0
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(theme.WAVE_INTERVAL_MS)
        self._timer.timeout.connect(self._tick)
        self._place_button()

    @property
    def motion_enabled(self) -> bool:
        return not self._reduce_motion

    @property
    def level(self) -> float:
        return self._level

    @property
    def phase(self) -> float:
        return self._phase

    def set_reduce_motion(self, reduced: bool) -> None:
        self._reduce_motion = bool(reduced)
        if self._reduce_motion:
            self._timer.stop()
            self._level = self._target_level
        elif self._live and self.isVisible():
            self._timer.start()
        self.update()

    def set_live(self, live: bool, *, panic: bool = False) -> None:
        self._panic = bool(panic)
        self._live = bool(live) and not bool(panic)
        self.button.set_live(self._live, panic=self._panic)
        if self._live and not self._reduce_motion and self.isVisible():
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()
        if not self._live:
            self._target_level = 0.0
            if self._reduce_motion:
                self._level = 0.0
        self.update()

    def set_level_db(self, db: float) -> None:
        self._target_level = level_from_db(db) if self._live else 0.0
        if self._reduce_motion:
            self._level = self._target_level
            self.update()

    def advance(self, seconds: float) -> None:
        """Advance the slow animation clock (also used by tests)."""
        if self._reduce_motion:
            return
        dt = max(0.0, float(seconds))
        self._phase = (self._phase + dt * 1.35) % 1000.0
        self._level += (self._target_level - self._level) * min(1.0, dt * 4.5)
        self.update()

    def _tick(self) -> None:
        if self._reduce_motion or not self._live or not self.isVisible():
            return
        self.advance(self._timer.interval() / 1000.0)

    def _place_button(self) -> None:
        x = (self.width() - self.button.width()) // 2
        y = (self.height() - self.button.height()) // 2
        self.button.move(x, y)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._place_button()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self._live and not self._reduce_motion:
            self._timer.start()

    def hideEvent(self, event) -> None:  # noqa: N802
        super().hideEvent(event)
        self._timer.stop()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        center = QPointF(w / 2.0, h / 2.0)
        base_r = BUTTON_SIZE / 2.0 + 15.0
        max_extra = max(14.0, min(w, h) / 2.0 - base_r - 10.0)
        accent = theme.RED if self._panic else theme.ACCENT
        accent2 = theme.RED if self._panic else theme.ACCENT_2
        violet = theme.VIOLET
        green = theme.GREEN

        # Soft static glow behind the ring.
        glow = QRadialGradient(center, base_r + max_extra)
        c0 = QColor(accent2 if self._live else accent)
        c0.setAlpha(46 if self._live else (28 if self._panic else 18))
        c1 = QColor(c0)
        c1.setAlpha(0)
        glow.setColorAt(0.58, c0)
        glow.setColorAt(1.0, c1)
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawEllipse(center, base_r + max_extra, base_r + max_extra)

        # Thin inner orbit line.
        orbit = QColor(theme.lighten(accent, 0.30))
        orbit.setAlpha(110 if self._live else 70)
        p.setPen(QPen(orbit, 1.2))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(center, base_r - 4.0, base_r - 4.0)

        # Round waveform bars around the button.
        energy = _clamp(self._level)
        phase = 0.0 if self._reduce_motion else self._phase
        if self._panic:
            accent2 = theme.RED
        for i in range(BAR_COUNT):
            angle = (i / BAR_COUNT) * math.tau - math.pi / 2.0
            wave = 0.5 + 0.5 * math.sin(i * 0.47 + phase * 1.6 + math.sin(phase * 0.6) * 0.5)
            if self._live:
                length = 6.0 + energy * (max_extra * 0.72) * (0.28 + 0.72 * wave)
                alpha = 185 + int(55 * energy)
            else:
                length = 5.0 + 2.0 * (0.5 + 0.5 * math.sin(i * 0.31 + phase * 0.4))
                alpha = 90 if self._panic else 115
            cos_a, sin_a = math.cos(angle), math.sin(angle)
            r0 = base_r + 3.0
            r1 = r0 + max(2.0, length)
            start = QPointF(center.x() + cos_a * r0, center.y() + sin_a * r0)
            end = QPointF(center.x() + cos_a * r1, center.y() + sin_a * r1)
            pos = (i / BAR_COUNT + 0.25) % 1.0
            color = QColor(theme.RED) if self._panic else _ring_color(pos, alpha)
            if self._panic:
                color.setAlpha(alpha)
            pen = QPen(color, 6.0, Qt.SolidLine, Qt.RoundCap)
            p.setPen(pen)
            p.drawLine(start, end)
        p.end()


class MicHero(QFrame):
    """Big rounded microphone card: the primary action on the soundboard."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("MicHero")
        self.setMinimumWidth(320)
        self.setMinimumHeight(430)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 22, 22, 22)
        root.setSpacing(8)
        root.addStretch(1)
        self.stage = WaveformStage(self)
        self.button = self.stage.button
        root.addWidget(self.stage, 0, Qt.AlignHCenter)
        root.addSpacing(4)
        self.status_label = QLabel(tr("○ AUDIO OFF"))
        self.status_label.setObjectName("HeroChip")
        self.status_label.setProperty("state", "warn")
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        root.addWidget(self.status_label, 0, Qt.AlignHCenter)
        self.meta_label = QLabel(tr("Audio engine is stopped."))
        self.meta_label.setObjectName("HeroMeta")
        self.meta_label.setAlignment(Qt.AlignCenter)
        self.meta_label.setWordWrap(True)
        root.addWidget(self.meta_label)
        root.addStretch(1)

    @property
    def live(self) -> bool:
        return self.stage._live

    def set_reduce_motion(self, reduced: bool) -> None:
        self.stage.set_reduce_motion(reduced)

    def refresh_theme(self) -> None:
        self.update()
        self.stage.update()
        self.button.update()

    def set_audio_state(self, metrics) -> None:
        """Update ring, button and labels from engine metrics."""
        running = bool(getattr(metrics, "running", False))
        panic = bool(getattr(metrics, "panic", False))
        live = running and not panic
        if panic:
            self.stage.set_live(False, panic=True)
        else:
            self.stage.set_live(live)
        level_db = getattr(metrics, "input_rms_db", -120.0) if running else -120.0
        self.stage.set_level_db(level_db)
        if panic:
            state, text = "error", tr("PANIC MUTE ACTIVE — output silenced")
        elif live:
            state, text = "ok", tr("● AUDIO LIVE")
        else:
            state, text = "warn", tr("○ AUDIO OFF")
        if self.status_label.property("state") != state:
            self.status_label.setProperty("state", state)
            style = self.status_label.style()
            if style is not None:
                style.unpolish(self.status_label)
                style.polish(self.status_label)
        if self.status_label.text() != text:
            self.status_label.setText(text)
        if live:
            name = getattr(metrics, "primary_name", "") or "—"
            meta = f"{float(getattr(metrics, 'latency_ms', 0.0) or 0.0):.0f} ms  ·  {name}"
        else:
            meta = tr("Audio engine is stopped.")
        if self.meta_label.text() != meta:
            self.meta_label.setText(meta)

    def sizeHint(self) -> QSize:
        return QSize(400, 600)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        radius = float(theme.RADIUS_3) + 6.0
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)

        accent = theme.RED if self.stage._panic else theme.ACCENT
        accent2 = theme.RED if self.stage._panic else theme.ACCENT_2
        body = QLinearGradient(rect.topLeft(), rect.bottomRight())
        body.setColorAt(0.0, QColor(theme.mix(theme.CARD, accent, 0.24)))
        body.setColorAt(0.48, QColor(theme.mix(theme.CARD, theme.BG_2, 0.30)))
        body.setColorAt(1.0, QColor(theme.mix(theme.BG_2, accent2, 0.18)))
        p.fillPath(path, QBrush(body))

        # Soft glow blobs inside the card (static, slow, low contrast).
        p.save()
        p.setClipPath(path)
        p.setPen(Qt.NoPen)
        for cx, cy, r, color, alpha in (
            (rect.width() * 0.20, rect.height() * 0.16, rect.width() * 0.58, accent, 52 if self.stage._live else 30),
            (rect.width() * 0.86, rect.height() * 0.76, rect.width() * 0.56, accent2, 40 if self.stage._live else 24),
            (rect.width() * 0.72, rect.height() * 0.20, rect.width() * 0.34, theme.GREEN, 22),
        ):
            g = QRadialGradient(QPointF(cx, cy), max(1.0, r))
            c0 = QColor(color)
            c0.setAlpha(alpha)
            c1 = QColor(color)
            c1.setAlpha(0)
            g.setColorAt(0.0, c0)
            g.setColorAt(1.0, c1)
            p.setBrush(g)
            p.drawEllipse(QPointF(cx, cy), r, r)
        p.restore()

        border_color = QColor(theme.mix(theme.BORDER, accent2 if self.stage._live else accent, 0.55))
        p.setPen(QPen(border_color, 1.5))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        p.end()
