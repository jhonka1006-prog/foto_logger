from __future__ import annotations

from typing import Any

from PySide6.QtCore import QAbstractListModel, QModelIndex, QPersistentModelIndex, QSize, Qt
from PySide6.QtGui import QIcon


class GalleryModel(QAbstractListModel):
    RecordRole = Qt.ItemDataRole.UserRole + 1

    def __init__(self, records: list[dict[str, Any]] | None = None):
        super().__init__()
        self.records = records or []
        self.icon_size = 190

    def rowCount(self, parent: QModelIndex | QPersistentModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.records)

    def data(
        self,
        index: QModelIndex | QPersistentModelIndex,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> Any:
        if not index.isValid() or not 0 <= index.row() < len(self.records):
            return None
        record = self.records[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            name = record.get("original_name") or record.get("filename") or "Sin nombre"
            date = (record.get("created_at") or "")[:16]
            badge = "  ▶" if record.get("media_type") == "video" else ""
            return f"{name}{badge}\n{date}"
        if role == Qt.ItemDataRole.DecorationRole:
            # GalleryDelegate owns the bounded pixmap cache and paints from
            # RecordRole. Avoid decoding every image a second time here.
            return QIcon()
        if role == Qt.ItemDataRole.SizeHintRole:
            return QSize(self.icon_size + 28, self.icon_size + 55)
        if role == self.RecordRole:
            return record
        if role == Qt.ItemDataRole.ToolTipRole:
            name = record.get("original_name") or record.get("filename") or "Sin nombre"
            details = [str(name)]
            if record.get("photo_code"):
                details.append(str(record["photo_code"]))
            if record.get("created_at"):
                details.append(str(record["created_at"]))
            if record.get("address"):
                details.append(str(record["address"]))
            latitude, longitude = record.get("latitude"), record.get("longitude")
            if latitude is not None and longitude is not None:
                details.append(f"{latitude}, {longitude}")
            return "\n".join(details)
        if role == Qt.ItemDataRole.AccessibleTextRole:
            name = record.get("original_name") or record.get("filename") or "Sin nombre"
            media = "Vídeo" if record.get("media_type") == "video" else "Fotografía"
            return f"{media}: {name}"
        return None

    def set_records(self, records: list[dict[str, Any]]) -> None:
        self.beginResetModel()
        self.records = records
        self.endResetModel()

    def set_icon_size(self, size: int) -> None:
        self.icon_size = size
        if self.records:
            self.dataChanged.emit(
                self.index(0),
                self.index(len(self.records) - 1),
                [Qt.ItemDataRole.DecorationRole, Qt.ItemDataRole.SizeHintRole],
            )

    def record(self, index: QModelIndex) -> dict[str, Any] | None:
        if index.isValid() and 0 <= index.row() < len(self.records):
            return self.records[index.row()]
        return None
