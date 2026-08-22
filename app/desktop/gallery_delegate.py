from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import QModelIndex, QPersistentModelIndex, QRect, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem

from app.desktop.gallery_model import GalleryModel
from app.desktop.theme import palette_for
from app.image_processor import decimal_to_dms


class GalleryDelegate(QStyledItemDelegate):
    """Paint native gallery items using the repository's web ``.frame`` design."""

    def __init__(self, card_width: int = 238, theme: str = "light", parent: Any = None):
        super().__init__(parent)
        self.card_width = card_width
        self.theme = theme
        self._pixmaps: dict[str, QPixmap] = {}

    def set_card_width(self, width: int) -> None:
        self.card_width = max(170, width)
        self.sizeHintChanged.emit(QModelIndex())

    def set_theme(self, theme: str) -> None:
        self.theme = theme
        self._pixmaps.clear()

    def sizeHint(
        self,
        _option: QStyleOptionViewItem,
        _index: QModelIndex | QPersistentModelIndex,
    ) -> QSize:
        return QSize(self.card_width + 18, round(self.card_width * 0.75) + 18)

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        record = index.data(GalleryModel.RecordRole)
        if not isinstance(record, dict):
            return
        colors = palette_for(self.theme)
        frame = QRect(
            option.rect.x() + 7,
            option.rect.y() + 7,
            self.card_width,
            round(self.card_width * 0.75),
        )
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        path = QPainterPath()
        path.addRoundedRect(frame, 10, 10)
        painter.fillPath(path, QColor(colors.paper_deep))
        painter.setClipPath(path)

        source = record.get("thumbnail_path") or record.get("processed_path")
        pixmap = self._pixmap(source, frame.size())
        if not pixmap.isNull():
            left = max(0, (pixmap.width() - frame.width()) // 2)
            top = max(0, (pixmap.height() - frame.height()) // 2)
            source_rect = QRect(left, top, frame.width(), frame.height())
            painter.drawPixmap(frame, pixmap, source_rect)

        gradient = QLinearGradient(frame.left(), frame.center().y(), frame.left(), frame.bottom())
        gradient.setColorAt(0, QColor(0, 0, 0, 0))
        gradient.setColorAt(1, QColor(0, 0, 0, 150))
        painter.fillRect(frame, gradient)

        painter.setFont(QFont("Menlo", 9))
        painter.setPen(QColor(255, 235, 210, 240))
        created = str(record.get("created_at") or "")[:16]
        painter.drawText(
            frame.adjusted(11, 0, -11, -10),
            Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignLeft,
            created,
        )

        latitude, longitude = record.get("latitude"), record.get("longitude")
        if latitude is not None and longitude is not None:
            painter.setPen(QColor(241, 165, 113))
            coordinates = decimal_to_dms(latitude, longitude)
            painter.drawText(
                frame.adjusted(11, 0, -11, -10),
                Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignRight,
                coordinates,
            )

        photo_code = str(record.get("photo_code") or "")
        if photo_code:
            self._badge(
                painter,
                frame.adjusted(10, 10, -self.card_width + 142, -frame.height() + 36),
                photo_code,
            )
        if record.get("media_type") == "video":
            self._badge(
                painter,
                frame.adjusted(self.card_width - 80, 10, -10, -frame.height() + 36),
                "▶ VIDEO",
            )
        if record.get("favorite"):
            painter.setFont(QFont("Helvetica Neue", 14))
            painter.setPen(QColor(255, 235, 210))
            painter.drawText(frame.adjusted(0, 8, -10, 0), Qt.AlignmentFlag.AlignRight, "★")

        painter.setClipping(False)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        border = QColor(colors.accent if selected else colors.line)
        painter.setPen(QPen(border, 3 if selected else (2 if hovered else 1)))
        painter.drawRoundedRect(frame, 10, 10)
        painter.restore()

    def _pixmap(self, source: object, size: QSize) -> QPixmap:
        if not source:
            return QPixmap()
        path = str(Path(str(source)))
        key = f"{path}:{size.width()}x{size.height()}"
        if key not in self._pixmaps:
            pixmap = QPixmap(path)
            if not pixmap.isNull():
                pixmap = pixmap.scaled(
                    size,
                    Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                    Qt.TransformationMode.SmoothTransformation,
                )
            self._pixmaps[key] = pixmap
        return self._pixmaps[key]

    @staticmethod
    def _badge(painter: QPainter, rect: QRect, text: str) -> None:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(20, 14, 8, 190))
        painter.drawRoundedRect(rect, 12, 12)
        painter.setFont(QFont("Menlo", 8))
        painter.setPen(QColor(255, 235, 210))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
