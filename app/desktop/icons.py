from __future__ import annotations

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QIconEngine, QPainter, QPen, QPixmap


class _ChevronIconEngine(QIconEngine):
    """Small resolution-independent chevron for native Qt controls."""

    def __init__(self, direction: str, color: str):
        super().__init__()
        self.direction = direction
        self.color = color

    def clone(self) -> _ChevronIconEngine:
        return _ChevronIconEngine(self.direction, self.color)

    def pixmap(self, size: QSize, mode: QIcon.Mode, state: QIcon.State) -> QPixmap:
        pixmap = QPixmap(size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        self.paint(painter, pixmap.rect(), mode, state)
        painter.end()
        return pixmap

    def paint(
        self,
        painter: QPainter,
        rect: QRect,
        mode: QIcon.Mode,
        _state: QIcon.State,
    ) -> None:
        color = QColor(self.color)
        if mode == QIcon.Mode.Disabled:
            color.setAlpha(90)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(
            QPen(
                color,
                1.8,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )
        center = rect.center()
        offset = max(3, min(rect.width(), rect.height()) // 5)
        if self.direction == "left":
            points = (
                (center.x() + offset // 2, center.y() - offset),
                (center.x() - offset // 2, center.y()),
                (center.x() + offset // 2, center.y() + offset),
            )
        else:
            points = (
                (center.x() - offset // 2, center.y() - offset),
                (center.x() + offset // 2, center.y()),
                (center.x() - offset // 2, center.y() + offset),
            )
        painter.drawLine(*points[0], *points[1])
        painter.drawLine(*points[1], *points[2])
        painter.restore()


def chevron_icon(direction: str, color: str) -> QIcon:
    if direction not in {"left", "right"}:
        raise ValueError(f"Dirección de chevron inválida: {direction}")
    return QIcon(_ChevronIconEngine(direction, color))
