from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.image_processor import decimal_to_dms
from app.media_service import ImportCandidate, ImportResult


class UploadDropZone(QFrame):
    choose_requested = Signal()
    files_dropped = Signal(list)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("uploadDropZone")
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName("Seleccionar fotos y vídeos")
        self.setAccessibleDescription(
            "Pulsa Intro o Espacio para elegir archivos, o arrástralos a esta zona"
        )
        self.setToolTip(self.accessibleDescription())
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 42, 28, 42)
        layout.setSpacing(10)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon = QLabel("▣")
        icon.setObjectName("dropZoneIcon")
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title = QLabel(
            'Arrastra fotos aquí o <span style="font-style:italic;color:#852c00">elige</span> '
            "del disco"
        )
        title.setObjectName("dropZoneTitle")
        title.setTextFormat(Qt.TextFormat.RichText)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        copy = QLabel(
            "Importa lotes completos, revisa fecha y coordenadas y confirma antes de procesar."
        )
        copy.setObjectName("dropZoneCopy")
        copy.setAlignment(Qt.AlignmentFlag.AlignCenter)
        copy.setWordWrap(True)
        formats = QLabel("JPG   PNG   WEBP   HEIC   TIFF   BMP   RAW   ·   MP4   MOV   M4V   WEBM")
        formats.setObjectName("dropZoneFormats")
        formats.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(icon)
        layout.addWidget(title)
        layout.addWidget(copy)
        layout.addWidget(formats)

    def mouseReleaseEvent(self, event):  # type: ignore[no-untyped-def]
        if event.button() == Qt.MouseButton.LeftButton:
            self.choose_requested.emit()
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):  # type: ignore[no-untyped-def]
        if event.key() in {Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space}:
            self.choose_requested.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def dragEnterEvent(self, event):  # type: ignore[no-untyped-def]
        if event.mimeData().hasUrls() and any(url.isLocalFile() for url in event.mimeData().urls()):
            self.setProperty("dragActive", True)
            self.style().unpolish(self)
            self.style().polish(self)
            event.acceptProposedAction()

    def dragLeaveEvent(self, event):  # type: ignore[no-untyped-def]
        self._clear_drag_state()
        super().dragLeaveEvent(event)

    def dropEvent(self, event):  # type: ignore[no-untyped-def]
        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        self._clear_drag_state()
        if paths:
            self.files_dropped.emit(paths)
            event.acceptProposedAction()

    def _clear_drag_state(self) -> None:
        self.setProperty("dragActive", False)
        self.style().unpolish(self)
        self.style().polish(self)


class UploadPage(QWidget):
    choose_requested = Signal()
    import_requested = Signal()
    gallery_requested = Signal()
    cancel_requested = Signal()
    files_dropped = Signal(list)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("uploadPage")
        self._candidates: list[ImportCandidate] = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(42, 30, 42, 28)
        layout.setSpacing(18)

        stepper = QHBoxLayout()
        stepper.setSpacing(8)
        self.steps: list[QLabel] = []
        for index, label in enumerate(("Seleccionar", "Confirmar datos", "Guardar"), start=1):
            pill = QLabel(f"{index}  {label}")
            pill.setObjectName("uploadStep")
            pill.setProperty("active", index == 1)
            self.steps.append(pill)
            stepper.addWidget(pill)
            if index < 3:
                line = QFrame()
                line.setObjectName("stepLine")
                line.setFrameShape(QFrame.Shape.HLine)
                stepper.addWidget(line, 1)
        stepper.addStretch()
        layout.addLayout(stepper)

        hero = QHBoxLayout()
        copy = QVBoxLayout()
        title = QLabel("Sube tus fotos.")
        title.setObjectName("uploadTitle")
        subtitle = QLabel(
            "Selecciona varias fotos o vídeos. Verás su metadata, código y ubicación antes "
            "de crear cualquier derivado."
        )
        subtitle.setObjectName("pageSubtitle")
        subtitle.setWordWrap(True)
        copy.addWidget(title)
        copy.addWidget(subtitle)
        hero.addLayout(copy, 1)
        hero.addStretch()
        back = QPushButton("Galería")
        back.setObjectName("uploadBackButton")
        back.clicked.connect(self.gallery_requested.emit)
        hero.addWidget(back, 0, Qt.AlignmentFlag.AlignBottom)
        layout.addLayout(hero)

        self.drop_zone = UploadDropZone()
        self.drop_zone.choose_requested.connect(self.choose_requested.emit)
        self.drop_zone.files_dropped.connect(self._forward_dropped)
        layout.addWidget(self.drop_zone)

        queue_header = QHBoxLayout()
        self.queue_label = QLabel("COLA · 0 ARCHIVOS")
        self.queue_label.setObjectName("eyebrow")
        queue_header.addWidget(self.queue_label)
        queue_header.addStretch()
        add_more = QPushButton("＋ Añadir más")
        add_more.clicked.connect(self.choose_requested.emit)
        self.remove_button = QPushButton("Quitar seleccionados")
        self.remove_button.clicked.connect(self.remove_selected)
        clear = QPushButton("Vaciar")
        clear.clicked.connect(self.clear)
        queue_header.addWidget(add_more)
        queue_header.addWidget(self.remove_button)
        queue_header.addWidget(clear)
        layout.addLayout(queue_header)

        self.table = QTableWidget(0, 8)
        self.table.setObjectName("uploadQueue")
        self.table.setHorizontalHeaderLabels(
            ["Vista", "Archivo", "Tipo", "Fecha", "Coordenadas", "Código", "Tamaño", "Estado"]
        )
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setIconSize(QSize(58, 44))
        self.table.setMinimumHeight(235)
        header = self.table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for column in (2, 3, 4, 5, 6, 7):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.table, 1)

        self.progress = QProgressBar()
        self.progress.setObjectName("uploadProgress")
        self.progress.hide()
        self.result_label = QLabel("Selecciona al menos un archivo para comenzar.")
        self.result_label.setObjectName("uploadHint")
        self.result_label.setWordWrap(True)
        layout.addWidget(self.progress)

        actions = QHBoxLayout()
        actions.addWidget(self.result_label, 1)
        self.cancel_button = QPushButton("Cancelar")
        self.cancel_button.clicked.connect(self.cancel_requested.emit)
        self.cancel_button.hide()
        self.continue_button = QPushButton("Confirmar e importar  →")
        self.continue_button.setObjectName("accentButton")
        self.continue_button.setEnabled(False)
        self.continue_button.clicked.connect(self.import_requested.emit)
        actions.addWidget(self.cancel_button)
        actions.addWidget(self.continue_button)
        layout.addLayout(actions)

    def _forward_dropped(self, paths: list[str]) -> None:
        self.files_dropped.emit(paths)

    def candidates(self) -> list[ImportCandidate]:
        return list(self._candidates)

    def refresh_candidates(self) -> None:
        """Refresh metadata edited in the confirmation dialog."""
        self._render()

    def add_candidates(self, candidates: list[ImportCandidate]) -> None:
        known = {candidate.source for candidate in self._candidates}
        for candidate in candidates:
            if candidate.source not in known:
                self._candidates.append(candidate)
                known.add(candidate.source)
        self._render()

    def remove_selected(self) -> None:
        rows = sorted({index.row() for index in self.table.selectedIndexes()}, reverse=True)
        for row in rows:
            if 0 <= row < len(self._candidates):
                self._candidates.pop(row)
        self._render()

    def clear(self) -> None:
        self._candidates.clear()
        self._render()
        self.set_step(1)

    def set_step(self, active: int) -> None:
        for index, pill in enumerate(self.steps, start=1):
            pill.setProperty("active", index == active)
            pill.style().unpolish(pill)
            pill.style().polish(pill)

    def set_loading(self, loading: bool) -> None:
        self.continue_button.setEnabled(bool(self._candidates) and not loading)
        self.result_label.setText("Leyendo metadata de los archivos…" if loading else self._hint())

    def begin_processing(self, total: int) -> None:
        self.set_step(3)
        self.progress.setRange(0, total)
        self.progress.setValue(0)
        self.progress.show()
        self.cancel_button.show()
        self.continue_button.setEnabled(False)
        self.result_label.setText(f"Procesando 0 de {total}…")

    def update_progress(self, index: int, total: int, result: ImportResult) -> None:
        self.progress.setValue(index)
        state = "Importado" if result.success else ("Cancelado" if result.cancelled else "Error")
        for row, candidate in enumerate(self._candidates):
            if candidate.source == result.source:
                item = self.table.item(row, 7)
                if item is not None:
                    item.setText(state)
                break
        self.result_label.setText(f"{state}: {result.source.name} · {index} de {total}")

    def finish_processing(self, results: list[ImportResult]) -> None:
        success = sum(result.success for result in results)
        failures = sum(bool(result.error) for result in results)
        successful_sources = {result.source for result in results if result.success}
        self._candidates = [
            candidate
            for candidate in self._candidates
            if candidate.source not in successful_sources
        ]
        self._render()
        self.progress.hide()
        self.cancel_button.hide()
        self.cancel_button.setEnabled(True)
        self.continue_button.setEnabled(bool(self._candidates))
        self.result_label.setText(
            f"Lote terminado: {success} importado{'s' if success != 1 else ''}, "
            f"{failures} error{'es' if failures != 1 else ''}."
        )

    def _render(self) -> None:
        self.table.setRowCount(len(self._candidates))
        for row, candidate in enumerate(self._candidates):
            preview = QTableWidgetItem()
            pixmap = QPixmap(str(candidate.source))
            if not pixmap.isNull():
                preview.setIcon(
                    QIcon(
                        pixmap.scaled(
                            QSize(58, 44),
                            Qt.AspectRatioMode.KeepAspectRatio,
                            Qt.TransformationMode.SmoothTransformation,
                        )
                    )
                )
            self.table.setItem(row, 0, preview)
            self.table.setItem(row, 1, QTableWidgetItem(candidate.source.name))
            self.table.setItem(
                row, 2, QTableWidgetItem("Vídeo" if candidate.media_type == "video" else "Foto")
            )
            self.table.setItem(row, 3, QTableWidgetItem(candidate.captured_at))
            coordinates = (
                decimal_to_dms(candidate.latitude, candidate.longitude)
                if candidate.latitude is not None and candidate.longitude is not None
                else "Por confirmar"
            )
            self.table.setItem(row, 4, QTableWidgetItem(coordinates))
            self.table.setItem(row, 5, QTableWidgetItem(candidate.photo_code))
            self.table.setItem(
                row, 6, QTableWidgetItem(_human_size(candidate.source.stat().st_size))
            )
            self.table.setItem(row, 7, QTableWidgetItem("Listo"))
            self.table.setRowHeight(row, 54)
        count = len(self._candidates)
        self.queue_label.setText(f"COLA · {count} ARCHIVO{'S' if count != 1 else ''}")
        self.continue_button.setEnabled(bool(count))
        self.result_label.setText(self._hint())

    def _hint(self) -> str:
        count = len(self._candidates)
        if not count:
            return "Selecciona al menos un archivo para comenzar."
        return f"{count} archivo{'s' if count != 1 else ''} listo{'s' if count != 1 else ''} para revisar."


def _human_size(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024
    return f"{size} B"
