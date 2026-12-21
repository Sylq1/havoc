"""Havoc logo + app/tray icon drawn in code (no external image files)."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
)


def make_logo_pixmap(size: int = 64) -> QPixmap:
    """Neon rounded-square emblem with a lightning bolt + 'H' monogram."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    rect = QRectF(size * 0.05, size * 0.05, size * 0.9, size * 0.9)
    path = QPainterPath()
    path.addRoundedRect(rect, size * 0.22, size * 0.22)
    grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
    grad.setColorAt(0.0, QColor("#0c1a2b"))
    grad.setColorAt(0.55, QColor("#131a35"))
    grad.setColorAt(1.0, QColor("#2a0f3d"))
    p.fillPath(path, QBrush(grad))
    border = QLinearGradient(rect.topLeft(), rect.bottomRight())
    border.setColorAt(0.0, QColor("#22d3ee"))
    border.setColorAt(1.0, QColor("#ff3d81"))
    p.setPen(QPen(QBrush(border), max(1.5, size * 0.055)))
    p.drawPath(path)

    # Lightning slash behind the letter.
    bolt = QPolygonF(
        [
            QPointF(size * 0.60, size * 0.17),
            QPointF(size * 0.40, size * 0.52),
            QPointF(size * 0.53, size * 0.52),
            QPointF(size * 0.43, size * 0.83),
            QPointF(size * 0.67, size * 0.45),
            QPointF(size * 0.54, size * 0.45),
        ]
    )
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(34, 211, 238, 70))
    p.drawPolygon(bolt)

    font = QFont("Bahnschrift")
    font.setBold(True)
    font.setPixelSize(int(size * 0.52))
    p.setFont(font)
    p.setPen(QColor("#f2f7ff"))
    p.drawText(rect.adjusted(0, -int(size * 0.02), 0, 0), Qt.AlignCenter, "H")
    # Accent dot.
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#22d3ee"))
    p.drawEllipse(QPointF(size * 0.76, size * 0.24), size * 0.055, size * 0.055)
    p.end()
    return pm


def make_app_icon() -> QIcon:
    icon = QIcon()
    for s in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(make_logo_pixmap(s))
    return icon
