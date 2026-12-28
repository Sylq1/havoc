"""Havoc logo + app/tray icon + painted line icons (no external image files)."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF


LOGO_BG = "#221650"
LOGO_BORDER = "#8b5cf6"
LOGO_ACCENT = "#ff4d9d"
LOGO_TEXT = "#f7f4ff"


def make_logo_pixmap(size: int = 64, *, bg: str = LOGO_BG, accent: str = LOGO_ACCENT) -> QPixmap:
    """Neon rounded-square emblem with a soft glow, lightning slash and 'H'."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    rect = QRectF(size * 0.06, size * 0.06, size * 0.88, size * 0.88)
    path = QPainterPath()
    path.addRoundedRect(rect, size * 0.26, size * 0.26)
    grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
    grad.setColorAt(0.0, QColor("#341b6b"))
    grad.setColorAt(0.55, QColor(bg))
    grad.setColorAt(1.0, QColor("#4a175e"))
    p.fillPath(path, QBrush(grad))
    border = QLinearGradient(rect.topLeft(), rect.bottomRight())
    border.setColorAt(0.0, QColor("#8b5cf6"))
    border.setColorAt(1.0, QColor(accent))
    p.setPen(QPen(QBrush(border), max(1.5, size * 0.06)))
    p.drawPath(path)

    # Lightning slash behind the letter.
    bolt = QPolygonF(
        [
            QPointF(size * 0.62, size * 0.15),
            QPointF(size * 0.39, size * 0.53),
            QPointF(size * 0.52, size * 0.53),
            QPointF(size * 0.41, size * 0.85),
            QPointF(size * 0.69, size * 0.44),
            QPointF(size * 0.55, size * 0.44),
        ]
    )
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 77, 157, 90))
    p.drawPolygon(bolt)

    font = QFont("Nunito")
    font.setBold(True)
    font.setPixelSize(int(size * 0.52))
    p.setFont(font)
    p.setPen(QColor(LOGO_TEXT))
    p.drawText(rect.adjusted(0, -int(size * 0.02), 0, 0), Qt.AlignCenter, "H")
    # Accent dot.
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#2dd4bf"))
    p.drawEllipse(QPointF(size * 0.76, size * 0.23), size * 0.06, size * 0.06)
    p.end()
    return pm


def make_app_icon() -> QIcon:
    icon = QIcon()
    for s in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(make_logo_pixmap(s))
    return icon


def _draw_icon(p: QPainter, name: str, s: float) -> None:
    """Draw a 24x24 line icon scaled to *s* pixels."""
    k = s / 24.0

    def pt(x: float, y: float) -> QPointF:
        return QPointF(x * k, y * k)

    def line(x1: float, y1: float, x2: float, y2: float) -> None:
        p.drawLine(pt(x1, y1), pt(x2, y2))

    def rect(x: float, y: float, w: float, h: float, r: float = 1.5) -> None:
        p.drawRoundedRect(QRectF(x * k, y * k, w * k, h * k), r * k, r * k)

    if name == "soundboard":
        for x in (4, 13):
            for y in (4, 13):
                rect(x, y, 7, 7)
    elif name == "sounds":
        line(5, 10, 5, 14)
        line(9, 7, 9, 17)
        line(13, 4, 13, 20)
        line(17, 8, 17, 16)
        line(21, 10, 21, 14)
    elif name == "packs":
        path = QPainterPath()
        path.moveTo(pt(3, 7))
        path.lineTo(pt(12, 3))
        path.lineTo(pt(21, 7))
        path.lineTo(pt(21, 17))
        path.lineTo(pt(12, 21))
        path.lineTo(pt(3, 17))
        path.closeSubpath()
        p.drawPath(path)
        line(3, 7, 12, 11)
        line(21, 7, 12, 11)
        line(12, 11, 12, 21)
    elif name == "dashboard":
        line(4, 20, 20, 20)
        line(6, 20, 6, 12)
        line(12, 20, 12, 6)
        line(18, 20, 18, 10)
    elif name == "settings":
        for y, c in ((7, 9), (12, 15), (17, 7)):
            line(4, y, 20, y)
            p.setBrush(p.pen().color())
            p.drawEllipse(pt(c, y), 2.2 * k, 2.2 * k)
            p.setBrush(Qt.NoBrush)
    elif name == "menu":
        for y in (7, 12, 17):
            line(4, y, 20, y)
    elif name == "play":
        path = QPainterPath()
        path.moveTo(pt(8, 5))
        path.lineTo(pt(19, 12))
        path.lineTo(pt(8, 19))
        path.closeSubpath()
        p.setBrush(p.pen().color())
        p.drawPath(path)
    elif name == "stop":
        p.setBrush(p.pen().color())
        rect(6, 6, 12, 12, 1.0)
    elif name == "panic":
        line(5, 5, 19, 19)
        line(19, 5, 5, 19)
        p.drawEllipse(QRectF(4 * k, 4 * k, 16 * k, 16 * k))
    elif name == "debug":
        p.drawEllipse(QRectF(7 * k, 8 * k, 10 * k, 11 * k))
        p.drawEllipse(QRectF(9 * k, 4 * k, 6 * k, 6 * k))
        line(12, 12, 12, 19)
        line(7, 11, 3, 9)
        line(17, 11, 21, 9)
        line(7, 15, 3, 17)
        line(17, 15, 21, 17)
    elif name == "chevron-left":
        path = QPainterPath()
        path.moveTo(pt(15, 5))
        path.lineTo(pt(8, 12))
        path.lineTo(pt(15, 19))
        p.drawPath(path)
    elif name == "chevron-right":
        path = QPainterPath()
        path.moveTo(pt(9, 5))
        path.lineTo(pt(16, 12))
        path.lineTo(pt(9, 19))
        p.drawPath(path)
    elif name == "edit":
        path = QPainterPath()
        path.moveTo(pt(4, 20))
        path.lineTo(pt(5, 15))
        path.lineTo(pt(16, 4))
        path.lineTo(pt(20, 8))
        path.lineTo(pt(9, 19))
        path.closeSubpath()
        p.drawPath(path)
        line(14, 6, 18, 10)
    elif name == "trash":
        line(4, 7, 20, 7)
        line(9, 7, 9, 4)
        line(15, 7, 15, 4)
        line(6, 7, 7, 20)
        line(18, 7, 17, 20)
        line(7, 20, 17, 20)
        line(10, 11, 10, 16)
        line(14, 11, 14, 16)
    elif name == "refresh":
        p.drawArc(QRectF(5 * k, 5 * k, 14 * k, 14 * k), 40 * 16, 280 * 16)
        p.drawLine(pt(17, 4), pt(18, 8))
        p.drawLine(pt(18, 8), pt(14, 8))
    elif name == "undo":
        p.drawArc(QRectF(6 * k, 7 * k, 13 * k, 12 * k), -80 * 16, 250 * 16)
        line(8, 7, 4, 7)
        line(4, 7, 4, 11)
    elif name == "replay":
        p.drawArc(QRectF(5 * k, 5 * k, 14 * k, 14 * k), -20 * 16, 300 * 16)
        line(15, 4, 19, 7)
        line(19, 7, 15, 9)
    elif name == "plus":
        line(12, 5, 12, 19)
        line(5, 12, 19, 12)
    elif name == "lock":
        rect(5, 11, 14, 9, 2.0)
        p.drawArc(QRectF(8 * k, 4 * k, 8 * k, 11 * k), 0, 180 * 16)
    elif name == "key":
        p.drawEllipse(QRectF(3.5 * k, 7.5 * k, 9.5 * k, 9.5 * k))
        line(13, 12.25, 21, 12.25)
        line(18, 12.25, 18, 16)
        line(21, 12.25, 21, 15)
    elif name == "bolt":
        path = QPainterPath()
        path.moveTo(pt(13, 3))
        path.lineTo(pt(5, 13))
        path.lineTo(pt(11, 13))
        path.lineTo(pt(10, 21))
        path.lineTo(pt(19, 10))
        path.lineTo(pt(13, 10))
        path.closeSubpath()
        p.drawPath(path)
    elif name == "bolt-off":
        path = QPainterPath()
        path.moveTo(pt(13, 3))
        path.lineTo(pt(5, 13))
        path.lineTo(pt(11, 13))
        path.lineTo(pt(10, 21))
        path.lineTo(pt(19, 10))
        path.lineTo(pt(13, 10))
        path.closeSubpath()
        p.drawPath(path)
        line(4, 4, 20, 20)
    elif name == "wave":
        path = QPainterPath()
        path.moveTo(pt(3, 12))
        path.cubicTo(pt(6, 5), pt(8, 19), pt(12, 12))
        path.cubicTo(pt(15, 5), pt(18, 19), pt(21, 12))
        p.drawPath(path)
    elif name == "close":
        line(6, 6, 18, 18)
        line(18, 6, 6, 18)
    else:
        p.drawEllipse(QRectF(5 * k, 5 * k, 14 * k, 14 * k))


def make_icon(name: str, color: str = "#c5ccd1", size: int = 20) -> QIcon:
    """Return a crisp monochrome line icon for buttons and navigation."""
    icon = QIcon()
    for px in sorted({size, int(round(size * 1.5)), size * 2}):
        scale = px / float(size)
        pm = QPixmap(px, px)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)
        pen = QPen(QColor(color), 1.8 * scale)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        _draw_icon(p, name, float(px))
        p.end()
        icon.addPixmap(pm)
    return icon


def make_pixmap_icon(name: str, color: str = "#c5ccd1", size: int = 20) -> QPixmap:
    """Return a single painted icon pixmap (used by QLabel chrome)."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    pen = QPen(QColor(color), 1.8)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    _draw_icon(p, name, float(size))
    p.end()
    return pm
