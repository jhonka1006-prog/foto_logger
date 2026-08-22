from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import QModelIndex, QPersistentModelIndex, QRect, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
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
            target = QRect(
                frame.center().x() - pixmap.width() // 2,
                frame.center().y() - pixmap.height() // 2,
                pixmap.width(),
                pixmap.height(),
            )
            painter.drawPixmap(target, pixmap, pixmap.rect())

        # Do not tint the whole preview. Metadata gets compact local chips so
        # the actual colors and details remain visible.
        created = str(record.get("created_at") or "")[:16]
        latitude, longitude = record.get("latitude"), record.get("longitude")
        coordinates = None
        if latitude is not None and longitude is not None:
            coordinates = decimal_to_dms(latitude, longitude)
        if created:
            self._corner_chip(
                painter,
                frame,
                created,
                corner="bottom-left",
                accent=False,
                level=1 if coordinates else 0,
            )
        if coordinates:
            self._corner_chip(
                painter,
                frame,
                coordinates,
                corner="bottom-right",
                accent=True,
            )

        photo_code = str(record.get("photo_code") or "")
        if photo_code:
            self._corner_chip(painter, frame, photo_code, corner="top-left", accent=False)
        if record.get("media_type") == "video":
            self._corner_chip(painter, frame, "▶ VIDEO", corner="top-right", accent=False)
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
    def _corner_chip(
        painter: QPainter,
        frame: QRect,
        text: str,
        *,
        corner: str,
        accent: bool,
        level: int = 0,
    ) -> None:
        font = QFont("Menlo", 9, QFont.Weight.DemiBold)
        metrics = QFontMetrics(font)
        horizontal_padding = 9
        height = max(24, metrics.height() + 8)
        maximum_width = max(40, frame.width() - 20)
        width = min(maximum_width, metrics.horizontalAdvance(text) + horizontal_padding * 2)
        available_text_width = max(10, width - horizontal_padding * 2)
        visible_text = metrics.elidedText(
            text,
            Qt.TextElideMode.ElideRight,
            available_text_width,
        )
        margin = 10
        row_offset = level * (height + 5)
        if corner == "top-left":
            x, y = frame.left() + margin, frame.top() + margin
        elif corner == "top-right":
            x, y = frame.right() - margin - width + 1, frame.top() + margin
        elif corner == "bottom-left":
            x = frame.left() + margin
            y = frame.bottom() - margin - height - row_offset + 1
        else:
            x = frame.right() - margin - width + 1
            y = frame.bottom() - margin - height - row_offset + 1
        rect = QRect(x, y, width, height)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(20, 14, 8, 178))
        painter.drawRoundedRect(rect, 12, 12)
        painter.setFont(font)
        painter.setPen(QColor(255, 190, 135) if accent else QColor(255, 255, 255))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, visible_text)
