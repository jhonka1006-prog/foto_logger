from __future__ import annotations

from collections import OrderedDict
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

    PIXMAP_CACHE_LIMIT = 160

    def __init__(self, card_width: int = 238, theme: str = "light", parent: Any = None):
        super().__init__(parent)
        self.card_width = card_width
        self.theme = theme
        self._pixmaps: OrderedDict[str, QPixmap] = OrderedDict()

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
        return QSize(self.card_width + 18, self.card_height + 18)

    @property
    def card_height(self) -> int:
        """A portrait-friendly frame that still works for landscape media."""
        return round(self.card_width * 1.25)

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
        bounds = QRect(
            option.rect.x() + 7,
            option.rect.y() + 7,
            self.card_width,
            self.card_height,
        )
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        source = record.get("thumbnail_path") or record.get("processed_path")
        device = painter.device()
        device_ratio = device.devicePixelRatioF() if device is not None else 1.0
        pixmap = self._pixmap(source, bounds.size(), device_ratio)
        media_size = pixmap.deviceIndependentSize().toSize() if not pixmap.isNull() else QSize()
        frame = self._media_frame(bounds, media_size)
        path = QPainterPath()
        path.addRoundedRect(frame, 10, 10)
        # The frame follows the media ratio. Portrait, landscape, and square
        # files therefore never get a false fixed-format card around them.
        painter.setClipPath(path)

        if not pixmap.isNull():
            painter.drawPixmap(frame, pixmap, pixmap.rect())
        else:
            painter.fillPath(path, QColor(colors.paper_tint))
            painter.setPen(QColor(colors.ink_mute))
            painter.setFont(QFont("Helvetica Neue", 11))
            painter.drawText(
                frame.adjusted(12, 12, -12, -12),
                Qt.AlignmentFlag.AlignCenter,
                "Vista no disponible",
            )

        # Do not tint the whole preview. Metadata gets compact local chips so
        # the actual colors and details remain visible.
        created = str(record.get("created_at") or "")[:16]
        latitude, longitude = record.get("latitude"), record.get("longitude")
        coordinates = None
        if latitude is not None and longitude is not None:
            coordinates = decimal_to_dms(latitude, longitude)
        if created:
            self._corner_label(
                painter,
                frame,
                created,
                corner="bottom-left",
                accent=False,
                level=1 if coordinates else 0,
            )
        if coordinates:
            self._corner_label(
                painter,
                frame,
                coordinates,
                corner="bottom-right",
                accent=True,
            )
            address = str(record.get("address") or "").strip()
            if address:
                self._corner_label(
                    painter,
                    frame,
                    address,
                    corner="bottom-right",
                    accent=False,
                    level=1,
                )

        photo_code = str(record.get("photo_code") or "")
        if photo_code:
            self._corner_label(painter, frame, photo_code, corner="top-left", accent=False)
        if record.get("media_type") == "video":
            self._corner_label(
                painter,
                frame,
                "▶ VIDEO",
                corner="top-right",
                accent=False,
                level=1,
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

    @staticmethod
    def _media_frame(bounds: QRect, media_size: QSize) -> QRect:
        """Return a top-aligned frame that hugs the fitted media exactly."""
        if media_size.isEmpty():
            return bounds
        return QRect(
            bounds.center().x() - media_size.width() // 2,
            bounds.top(),
            media_size.width(),
            media_size.height(),
        )

    def _pixmap(self, source: object, size: QSize, device_ratio: float = 1.0) -> QPixmap:
        if not source:
            return QPixmap()
        path = str(Path(str(source)))
        ratio = max(1.0, device_ratio)
        target_size = QSize(round(size.width() * ratio), round(size.height() * ratio))
        key = f"{path}:{target_size.width()}x{target_size.height()}@{ratio:.2f}"
        if key in self._pixmaps:
            self._pixmaps.move_to_end(key)
        else:
            pixmap = QPixmap(path)
            if not pixmap.isNull():
                pixmap = pixmap.scaled(
                    target_size,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                pixmap.setDevicePixelRatio(ratio)
            self._pixmaps[key] = pixmap
            if len(self._pixmaps) > self.PIXMAP_CACHE_LIMIT:
                self._pixmaps.popitem(last=False)
        return self._pixmaps[key]

    @staticmethod
    def _corner_label(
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
            x, y = frame.left() + margin, frame.top() + margin + row_offset
        elif corner == "top-right":
            x = frame.right() - margin - width + 1
            y = frame.top() + margin + row_offset
        elif corner == "bottom-left":
            x = frame.left() + margin
            y = frame.bottom() - margin - height - row_offset + 1
        else:
            x = frame.right() - margin - width + 1
            y = frame.bottom() - margin - height - row_offset + 1
        rect = QRect(x, y, width, height)
        painter.setFont(font)
        alignment = Qt.AlignmentFlag.AlignCenter
        # Transparent label: only a tight text shadow, never a filled panel.
        painter.setPen(QColor(0, 0, 0, 210))
        painter.drawText(rect.translated(1, 1), alignment, visible_text)
        painter.setPen(QColor(255, 190, 135) if accent else QColor(255, 255, 255))
        painter.drawText(rect, alignment, visible_text)
