from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import QDateTime, Qt, QThreadPool, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QPixmap, QResizeEvent
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.backup import list_backups, restore_backup
from app.desktop.workers import FunctionWorker
from app.ffmpeg_tools import resolve_ffmpeg
from app.image_processor import decimal_to_dms
from app.media_service import ImportCandidate, MediaService
from app.paths import AppPaths
from app.photo_codes import generate_photo_code
from app.settings import Settings
from app.version import APP_NAME, __version__


class ImportConfirmationDialog(QDialog):
    def __init__(self, candidates: list[ImportCandidate], parent: QWidget | None = None):
        super().__init__(parent)
        self.candidates = candidates
        self.setWindowTitle("Confirmar importación")
        self.resize(900, min(650, 240 + len(candidates) * 45))
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Revisa la fecha y las coordenadas antes de crear derivados."))
        self.table = QTableWidget(len(candidates), 6)
        self.table.setHorizontalHeaderLabels(
            ["Código", "Archivo", "Tipo", "Fecha y hora", "Latitud", "Longitud"]
        )
        self.table.setObjectName("importConfirmationTable")
        for row, candidate in enumerate(candidates):
            code = QTableWidgetItem(candidate.photo_code)
            code.setFlags(code.flags() & ~Qt.ItemFlag.ItemIsEditable)
            name = QTableWidgetItem(candidate.source.name)
            name.setFlags(name.flags() & ~Qt.ItemFlag.ItemIsEditable)
            kind = QTableWidgetItem("Vídeo" if candidate.media_type == "video" else "Foto")
            kind.setFlags(kind.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(row, 0, code)
            self.table.setItem(row, 1, name)
            self.table.setItem(row, 2, kind)
            self.table.setItem(row, 3, QTableWidgetItem(candidate.captured_at))
            self.table.setItem(
                row,
                4,
                QTableWidgetItem("" if candidate.latitude is None else str(candidate.latitude)),
            )
            self.table.setItem(
                row,
                5,
                QTableWidgetItem("" if candidate.longitude is None else str(candidate.longitude)),
            )
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.resizeColumnsToContents()
        layout.addWidget(self.table)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Ok
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(
            f"Importar {len(candidates)} elemento{'s' if len(candidates) != 1 else ''}"
        )
        buttons.accepted.connect(self._validate)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _validate(self) -> None:
        for row, candidate in enumerate(self.candidates):
            captured_item = self.table.item(row, 3)
            latitude_item = self.table.item(row, 4)
            longitude_item = self.table.item(row, 5)
            assert captured_item is not None
            assert latitude_item is not None
            assert longitude_item is not None
            captured = captured_item.text().strip()
            if not QDateTime.fromString(captured, "yyyy-MM-dd HH:mm:ss").isValid():
                QMessageBox.warning(
                    self, "Fecha inválida", f"Revisa la fecha de {candidate.source.name}."
                )
                return
            try:
                lat_text = latitude_item.text().strip()
                lon_text = longitude_item.text().strip()
                latitude = float(lat_text) if lat_text else None
                longitude = float(lon_text) if lon_text else None
                if latitude is not None and not -90 <= latitude <= 90:
                    raise ValueError
                if longitude is not None and not -180 <= longitude <= 180:
                    raise ValueError
            except ValueError:
                QMessageBox.warning(
                    self,
                    "Coordenadas inválidas",
                    f"Revisa las coordenadas de {candidate.source.name}.",
                )
                return
            if candidate.captured_at != captured:
                candidate.photo_code = generate_photo_code(captured)
            candidate.captured_at = captured
            candidate.latitude = latitude
            candidate.longitude = longitude
            candidate.metadata["datetime"] = captured
            gps = candidate.metadata.setdefault("gps", {})
            gps.update(
                {
                    "lat": latitude,
                    "lon": longitude,
                    "dms": (
                        decimal_to_dms(latitude, longitude)
                        if latitude is not None and longitude is not None
                        else None
                    ),
                }
            )
        self.accept()


class PreviewDialog(QDialog):
    export_requested = Signal(dict)

    def __init__(
        self,
        records: list[dict[str, Any]],
        current: int,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.records = records
        self.current = current
        self._image_source = QPixmap()
        self.setWindowTitle("Vista previa")
        self.resize(1050, 720)
        outer = QVBoxLayout(self)
        body = QHBoxLayout()
        self.image = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.image.setMinimumSize(600, 450)
        self.image.setStyleSheet("background: palette(dark); border-radius: 8px;")
        self.video = QVideoWidget()
        self.video.hide()
        self.audio = QAudioOutput(self)
        self.player = QMediaPlayer(self)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(self.video)
        media = QVBoxLayout()
        media.addWidget(self.image, 1)
        media.addWidget(self.video, 1)
        body.addLayout(media, 3)
        self.metadata = QTextEdit(readOnly=True)
        self.metadata.setMinimumWidth(300)
        body.addWidget(self.metadata, 1)
        outer.addLayout(body, 1)
        controls = QHBoxLayout()
        previous = QPushButton("‹ Anterior")
        next_button = QPushButton("Siguiente ›")
        reveal = QPushButton("Mostrar en Finder")
        export = QPushButton("Exportar…")
        copy_coords = QPushButton("Copiar coordenadas")
        previous.clicked.connect(lambda: self._step(-1))
        next_button.clicked.connect(lambda: self._step(1))
        reveal.clicked.connect(self._reveal)
        export.clicked.connect(lambda: self.export_requested.emit(self.record))
        copy_coords.clicked.connect(self._copy_coords)
        controls.addWidget(previous)
        controls.addWidget(next_button)
        controls.addStretch()
        controls.addWidget(copy_coords)
        controls.addWidget(reveal)
        controls.addWidget(export)
        outer.addLayout(controls)
        self._load()

    @property
    def record(self) -> dict[str, Any]:
        return self.records[self.current]

    def _load(self) -> None:
        record = self.record
        self.setWindowTitle(record.get("original_name") or record.get("filename") or "Vista previa")
        if record.get("media_type") == "video":
            self.image.hide()
            self.video.show()
            self.player.setSource(QUrl.fromLocalFile(record["processed_path"]))
            self.player.play()
        else:
            self.player.stop()
            self.video.hide()
            self.image.show()
            self._image_source = QPixmap(record["processed_path"])
            self._fit_image()
        raw_metadata = record.get("metadata_json")
        try:
            metadata = json.loads(raw_metadata) if raw_metadata else {}
        except json.JSONDecodeError:
            metadata = {}
        lat, lon = record.get("latitude"), record.get("longitude")
        dms = decimal_to_dms(lat, lon) if lat is not None and lon is not None else "Sin coordenadas"
        lines = [
            f"Nombre: {record.get('original_name') or record.get('filename')}",
            f"Fecha: {record.get('created_at') or '—'}",
            f"Coordenadas: {dms}",
            f"Altitud: {record.get('altitude') if record.get('altitude') is not None else '—'}",
            f"Cámara: {record.get('camera') or '—'}",
            f"Lente: {record.get('lens') or '—'}",
            "",
            f"Original: {record.get('original_path')}",
            f"Procesado: {record.get('processed_path')}",
            "",
            json.dumps(metadata, ensure_ascii=False, indent=2),
        ]
        self.metadata.setPlainText("\n".join(lines))

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if self.image.isVisible() and not self._image_source.isNull():
            self._fit_image()

    def _fit_image(self) -> None:
        if self._image_source.isNull():
            self.image.clear()
            self.image.setText("No se pudo cargar la previsualización.")
            return
        available = self.image.contentsRect().size()
        if available.width() <= 0 or available.height() <= 0:
            return
        self.image.setPixmap(
            self._image_source.scaled(
                available,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    def _step(self, delta: int) -> None:
        self.current = (self.current + delta) % len(self.records)
        self._load()

    def _reveal(self) -> None:
        subprocess.Popen(["open", "-R", self.record["processed_path"]])

    def _copy_coords(self) -> None:
        lat, lon = self.record.get("latitude"), self.record.get("longitude")
        if lat is not None and lon is not None:
            from PySide6.QtWidgets import QApplication

            QApplication.clipboard().setText(f"{lat}, {lon}")

    def keyPressEvent(self, event: Any) -> None:
        if event.key() == Qt.Key.Key_Left:
            self._step(-1)
        elif event.key() == Qt.Key.Key_Right:
            self._step(1)
        elif event.key() == Qt.Key.Key_Space and self.record.get("media_type") == "video":
            if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
                self.player.pause()
            else:
                self.player.play()
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event: Any) -> None:
        self.player.stop()
        super().closeEvent(event)


class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, paths: AppPaths, parent: QWidget | None = None):
        super().__init__(parent)
        self.settings = settings
        self.paths = paths
        self.setWindowTitle("Configuración")
        self.resize(620, 470)
        layout = QVBoxLayout(self)
        tabs = QTabWidget()
        tabs.setObjectName("settingsTabs")
        layout.addWidget(tabs)

        general = QWidget()
        form = QFormLayout(general)
        self.remember = QCheckBox("Abrir en la última vista")
        self.remember.setChecked(settings.remember_last_view)
        self.import_behavior = QComboBox()
        self.import_behavior.addItems(["Confirmar metadata", "Importar directamente"])
        self.import_behavior.setCurrentIndex(0 if settings.import_behavior == "confirm" else 1)
        form.addRow("Inicio", self.remember)
        form.addRow("Importación", self.import_behavior)
        tabs.addTab(general, "General")

        processing = QWidget()
        process_form = QFormLayout(processing)
        self.position = QComboBox()
        self.position.addItems(["Inferior", "Superior"])
        self.position.setCurrentIndex(0 if settings.overlay_position == "bottom" else 1)
        self.scale = QDoubleSpinBox()
        self.scale.setRange(0.5, 2.0)
        self.scale.setSingleStep(0.1)
        self.scale.setValue(settings.overlay_scale)
        self.scale.setSuffix("×")
        self.quality = QSpinBox()
        self.quality.setRange(70, 100)
        self.quality.setValue(settings.jpeg_quality)
        process_form.addRow("Posición del overlay", self.position)
        process_form.addRow("Tamaño relativo", self.scale)
        process_form.addRow("Calidad JPEG", self.quality)
        tabs.addTab(processing, "Procesamiento")

        data = QWidget()
        data_form = QFormLayout(data)
        location = QLabel(str(paths.root))
        location.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        open_data = QPushButton("Abrir carpeta")
        open_data.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(paths.root)))
        )
        data_form.addRow("Ubicación", location)
        data_form.addRow("Espacio ocupado", QLabel(_human_size(paths.size_bytes())))
        data_form.addRow("", open_data)
        tabs.addTab(data, "Datos")

        backups = QWidget()
        backup_form = QFormLayout(backups)
        self.backups_enabled = QCheckBox("Crear backups automáticos")
        self.backups_enabled.setChecked(settings.backups_enabled)
        self.retention = QSpinBox()
        self.retention.setRange(1, 100)
        self.retention.setValue(settings.backup_retention)
        backup_form.addRow("Automáticos", self.backups_enabled)
        backup_form.addRow("Retención", self.retention)
        tabs.addTab(backups, "Backups")

        video = QWidget()
        video_form = QFormLayout(video)
        installation = resolve_ffmpeg()
        video_form.addRow(
            "Disponibilidad", QLabel("Disponible" if installation.available else "No disponible")
        )
        video_form.addRow("Origen", QLabel(installation.source))
        video_form.addRow("Versión", QLabel(installation.version() or "—"))
        tabs.addTab(video, "Vídeo")

        advanced = QWidget()
        advanced_form = QFormLayout(advanced)
        logs = QPushButton("Abrir logs")
        logs.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(paths.logs))))
        application_directory = QPushButton("Abrir directorio de la aplicación")
        application_directory.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(paths.root)))
        )
        diagnostics = QPushButton("Mostrar diagnóstico")
        diagnostics.clicked.connect(self._show_diagnostics)
        advanced_form.addRow("Logs", logs)
        advanced_form.addRow("Datos", application_directory)
        advanced_form.addRow("Estado", diagnostics)
        tabs.addTab(advanced, "Avanzado")

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Save
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _save(self) -> None:
        self.settings.theme = "light"
        self.settings.remember_last_view = self.remember.isChecked()
        self.settings.import_behavior = (
            "confirm" if self.import_behavior.currentIndex() == 0 else "direct"
        )
        self.settings.overlay_position = "bottom" if self.position.currentIndex() == 0 else "top"
        self.settings.overlay_scale = self.scale.value()
        self.settings.jpeg_quality = self.quality.value()
        self.settings.backups_enabled = self.backups_enabled.isChecked()
        self.settings.backup_retention = self.retention.value()
        self.settings.save(self.paths.settings)
        self.accept()

    def _show_diagnostics(self) -> None:
        from app.desktop.application import diagnostic

        QMessageBox.information(
            self,
            "Diagnóstico de Foto Logger",
            json.dumps(diagnostic(self.paths), ensure_ascii=False, indent=2),
        )


class BackupsDialog(QDialog):
    def __init__(self, service: MediaService, parent: QWidget | None = None):
        super().__init__(parent)
        self.service = service
        self.thread_pool = QThreadPool.globalInstance()
        self.active_worker: FunctionWorker | None = None
        self.setWindowTitle("Backups")
        self.resize(620, 430)
        layout = QVBoxLayout(self)
        self.list = QListWidget()
        self.list.setObjectName("backupsList")
        layout.addWidget(self.list)
        self.status = QLabel()
        layout.addWidget(self.status)
        row = QHBoxLayout()
        create = QPushButton("Crear ahora")
        restore = QPushButton("Restaurar…")
        reveal = QPushButton("Abrir carpeta")
        delete = QPushButton("Eliminar")
        create.clicked.connect(self._create)
        restore.clicked.connect(self._restore)
        reveal.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(service.paths.backups)))
        )
        delete.clicked.connect(self._delete)
        for button in (create, restore, reveal, delete):
            row.addWidget(button)
        layout.addLayout(row)
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.reject)
        layout.addWidget(close)
        self._reload()

    def _reload(self) -> None:
        self.list.clear()
        for path in list_backups(self.service.paths.backups):
            self.list.addItem(path.name)

    def _selected(self) -> Path | None:
        item = self.list.currentItem()
        return self.service.paths.backups / item.text() if item else None

    def _create(self) -> None:
        self._run_operation(
            "Creando backup…",
            self.service.create_backup,
            lambda backup: self._reload() if backup else None,
        )

    def _restore(self) -> None:
        selected = self._selected()
        if not selected:
            return
        answer = QMessageBox.warning(
            self,
            "Restaurar backup",
            "Se creará un backup del estado actual antes de restaurar. ¿Continuar?",
            QMessageBox.StandardButton.Cancel | QMessageBox.StandardButton.Yes,
            QMessageBox.StandardButton.Cancel,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._run_operation(
            "Restaurando backup…",
            lambda: restore_backup(
                selected,
                self.service.paths.database,
                self.service.paths.processed,
                self.service.paths.backups,
                originals_dir=self.service.paths.originals,
                thumbnails_dir=self.service.paths.thumbnails,
                keep=self.service.settings.backup_retention,
            ),
            lambda _result: self.accept(),
        )

    def _delete(self) -> None:
        selected = self._selected()
        if (
            selected
            and QMessageBox.question(self, "Eliminar backup", f"¿Eliminar {selected.name}?")
            == QMessageBox.StandardButton.Yes
        ):
            self._run_operation(
                "Eliminando backup…",
                lambda: shutil.rmtree(selected),
                lambda _result: self._reload(),
            )

    def _run_operation(
        self,
        label: str,
        operation: Callable[[], Any],
        on_result: Callable[[Any], None],
    ) -> None:
        if self.active_worker is not None:
            return
        self.status.setText(label)
        self.setEnabled(False)
        worker = FunctionWorker(operation)
        self.active_worker = worker
        worker.signals.result.connect(on_result)
        worker.signals.error.connect(
            lambda message: QMessageBox.warning(self, "Operación fallida", message)
        )
        worker.signals.finished.connect(self._operation_finished)
        self.thread_pool.start(worker)

    def _operation_finished(self) -> None:
        self.active_worker = None
        self.status.clear()
        self.setEnabled(True)


def about_text() -> str:
    ffmpeg = resolve_ffmpeg()
    return (
        f"<h2>{APP_NAME} {__version__}</h2>"
        "<p>Biblioteca local para documentar fotos y vídeos con fecha y GPS.</p>"
        f"<p>FFmpeg: {ffmpeg.version() or 'no disponible'} ({ffmpeg.source})</p>"
        "<p>Este software usa FFmpeg; el binario distribuido conserva su licencia correspondiente.</p>"
    )


def _human_size(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TB"
