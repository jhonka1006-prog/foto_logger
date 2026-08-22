from __future__ import annotations

import html
import json
import shutil
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from PySide6.QtCore import QDateTime, QProcess, Qt, QThreadPool, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QPixmap, QResizeEvent
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDateTimeEdit,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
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
from app.database import update_image_capture
from app.desktop.workers import FunctionWorker
from app.ffmpeg_tools import resolve_ffmpeg
from app.image_processor import decimal_to_dms
from app.location_service import (
    COLOMBIAN_CITIES,
    COUNTRY_OPTIONS,
    DEFAULT_COUNTRY,
    GeocodedAddress,
    GeocodingError,
    geocode_address,
)
from app.media_service import ImportCandidate, MediaService
from app.paths import AppPaths
from app.photo_codes import generate_photo_code
from app.settings import Settings
from app.version import APP_NAME, __version__


class ImportConfirmationDialog(QDialog):
    def __init__(self, candidates: list[ImportCandidate], parent: QWidget | None = None):
        super().__init__(parent)
        self.candidates = candidates
        self._resolved_rows: dict[int, GeocodedAddress] = {}
        self._forced_clear_rows: set[int] = set()
        self.setWindowTitle("Confirmar importación")
        self.resize(1080, min(760, 390 + len(candidates) * 42))
        layout = QVBoxLayout(self)
        intro = QLabel(
            "Edita cada fecha o dirección en la tabla, o aplica un mismo valor a todo el lote. "
            "Las coordenadas se calculan automáticamente desde la dirección."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)

        bulk_date_row = QHBoxLayout()
        bulk_date_row.setSpacing(10)
        bulk_date_label = QLabel("Fecha y hora para todo el lote")
        bulk_date_label.setObjectName("metaLabel")
        self.bulk_datetime = QDateTimeEdit()
        self.bulk_datetime.setObjectName("bulkDateTime")
        self.bulk_datetime.setCalendarPopup(True)
        self.bulk_datetime.setDisplayFormat("yyyy-MM-dd HH:mm:ss")
        first_date = QDateTime.fromString(candidates[0].captured_at, "yyyy-MM-dd HH:mm:ss")
        self.bulk_datetime.setDateTime(
            first_date if first_date.isValid() else QDateTime.currentDateTime()
        )
        self.apply_date_button = QPushButton("Aplicar fecha a todos")
        self.apply_date_button.setObjectName("secondaryButton")
        self.apply_date_button.setAccessibleName("Aplicar la misma fecha y hora a todo el lote")
        self.apply_date_button.clicked.connect(self._apply_date_all)
        bulk_date_row.addWidget(bulk_date_label)
        bulk_date_row.addWidget(self.bulk_datetime, 1)
        bulk_date_row.addWidget(self.apply_date_button)
        layout.addLayout(bulk_date_row)

        bulk_address_row = QHBoxLayout()
        bulk_address_row.setSpacing(10)
        bulk_address_label = QLabel("Dirección para todo el lote")
        bulk_address_label.setObjectName("metaLabel")
        self.bulk_address = QLineEdit(self._common_address())
        self.bulk_address.setObjectName("bulkAddress")
        self.bulk_address.setPlaceholderText("Ejemplo: Plaza Botero")
        self.bulk_address.setAccessibleName("Dirección para todo el lote")
        self.bulk_city = QComboBox()
        self.bulk_city.setObjectName("bulkCity")
        self.bulk_city.setEditable(True)
        self.bulk_city.addItems(COLOMBIAN_CITIES)
        self.bulk_city.setCurrentIndex(-1)
        self.bulk_city.setEditText(self._common_location_value("city"))
        city_input = self.bulk_city.lineEdit()
        if city_input is not None:
            city_input.setPlaceholderText("Ciudad")
        self.bulk_city.setAccessibleName("Ciudad para las direcciones del lote")
        self.bulk_country = QComboBox()
        self.bulk_country.setObjectName("bulkCountry")
        self.bulk_country.addItems(COUNTRY_OPTIONS)
        self.bulk_country.setCurrentText(self._common_location_value("country") or DEFAULT_COUNTRY)
        self.bulk_country.setAccessibleName("País para las direcciones del lote")
        self.apply_address_button = QPushButton("Verificar y aplicar a todos")
        self.apply_address_button.setObjectName("secondaryButton")
        self.apply_address_button.setAccessibleName(
            "Verificar la dirección y aplicarla a todo el lote"
        )
        self.apply_address_button.clicked.connect(self._apply_address_all)
        bulk_address_row.addWidget(bulk_address_label)
        bulk_address_row.addWidget(self.bulk_address, 2)
        bulk_address_row.addWidget(self.bulk_city, 1)
        bulk_address_row.addWidget(self.bulk_country, 1)
        bulk_address_row.addWidget(self.apply_address_button)
        layout.addLayout(bulk_address_row)

        self.bulk_status = QLabel(
            "Región predeterminada: Colombia. Código, archivo y tipo se mantienen protegidos."
        )
        self.bulk_status.setObjectName("metaLabel")
        self.bulk_status.setWordWrap(True)
        layout.addWidget(self.bulk_status)

        self.table = QTableWidget(len(candidates), 5)
        self.table.setHorizontalHeaderLabels(
            ["Código", "Archivo", "Tipo", "Fecha y hora", "Dirección"]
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
            self.table.setItem(row, 4, QTableWidgetItem(candidate.address))
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.resizeColumnsToContents()
        self.table.itemChanged.connect(self._table_item_changed)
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

    def _common_address(self) -> str:
        values = {candidate.address.strip() for candidate in self.candidates}
        return values.pop() if len(values) == 1 else ""

    def _common_location_value(self, key: str) -> str:
        values: set[str] = set()
        for candidate in self.candidates:
            location = candidate.metadata.get("location")
            value = str(location.get(key) or "").strip() if isinstance(location, dict) else ""
            if value:
                values.add(value)
        return values.pop() if len(values) == 1 else ""

    def _apply_date_all(self) -> None:
        value = self.bulk_datetime.dateTime().toString("yyyy-MM-dd HH:mm:ss")
        self.table.blockSignals(True)
        try:
            for row in range(self.table.rowCount()):
                item = self.table.item(row, 3)
                assert item is not None
                item.setText(value)
        finally:
            self.table.blockSignals(False)
        self.bulk_status.setText(
            f"Fecha y hora aplicadas a los {self.table.rowCount()} elementos: {value}."
        )

    def _apply_address_all(self) -> None:
        address = self.bulk_address.text().strip()
        if not address:
            self.table.blockSignals(True)
            try:
                for row in range(self.table.rowCount()):
                    item = self.table.item(row, 4)
                    assert item is not None
                    item.setText("")
            finally:
                self.table.blockSignals(False)
            self._resolved_rows.clear()
            self._forced_clear_rows = set(range(self.table.rowCount()))
            self.bulk_status.setText(
                "Dirección eliminada de todo el lote; los elementos se guardarán sin coordenadas."
            )
            return

        city = self.bulk_city.currentText().strip() or None
        country = self.bulk_country.currentText().strip() or DEFAULT_COUNTRY
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            location = geocode_address(address, city=city, country=country)
        except GeocodingError as error:
            QMessageBox.warning(self, "No se encontró la dirección", str(error))
            return
        finally:
            QApplication.restoreOverrideCursor()
        self.bulk_address.setText(location.address)
        if location.city:
            self.bulk_city.setCurrentText(location.city)
        if location.country in COUNTRY_OPTIONS:
            self.bulk_country.setCurrentText(location.country)
        self.table.blockSignals(True)
        try:
            for row in range(self.table.rowCount()):
                item = self.table.item(row, 4)
                assert item is not None
                item.setText(location.address)
        finally:
            self.table.blockSignals(False)
        self._resolved_rows = {row: location for row in range(self.table.rowCount())}
        self._forced_clear_rows.clear()
        self.bulk_status.setText(
            f"Dirección verificada y aplicada a {self.table.rowCount()} elementos · "
            f"{location.latitude:.6f}, {location.longitude:.6f}."
        )

    def _table_item_changed(self, item: QTableWidgetItem) -> None:
        if item.column() == 4:
            self._resolved_rows.pop(item.row(), None)
            self._forced_clear_rows.discard(item.row())

    def _validate(self) -> None:
        prepared: list[tuple[str, str, float | None, float | None, str | None, str | None]] = []
        city = self.bulk_city.currentText().strip() or None
        country = self.bulk_country.currentText().strip() or DEFAULT_COUNTRY
        for row, candidate in enumerate(self.candidates):
            captured_item = self.table.item(row, 3)
            address_item = self.table.item(row, 4)
            assert captured_item is not None
            assert address_item is not None
            captured = captured_item.text().strip()
            address = address_item.text().strip()
            if not QDateTime.fromString(captured, "yyyy-MM-dd HH:mm:ss").isValid():
                QMessageBox.warning(
                    self, "Fecha inválida", f"Revisa la fecha de {candidate.source.name}."
                )
                return
            latitude, longitude = candidate.latitude, candidate.longitude
            existing_location = candidate.metadata.get("location")
            existing_city = (
                str(existing_location.get("city") or "").strip() or None
                if isinstance(existing_location, dict)
                else None
            )
            existing_country = (
                str(existing_location.get("country") or "").strip() or None
                if isinstance(existing_location, dict)
                else None
            )
            resolved_city: str | None = existing_city or city
            resolved_country: str | None = existing_country or country
            location = self._resolved_rows.get(row)
            resolved_context_matches = bool(
                location is not None
                and (not city or location.city.casefold() == city.casefold())
                and (not location.country or location.country.casefold() == country.casefold())
            )
            if location is not None and address == location.address and resolved_context_matches:
                latitude, longitude = location.latitude, location.longitude
                resolved_city = location.city or city
                resolved_country = location.country or country
            elif address and (
                address != candidate.address
                or latitude is None
                or (existing_city and city and existing_city != city)
                or (existing_country and existing_country != country)
            ):
                try:
                    location = geocode_address(address, city=city, country=country)
                except GeocodingError as error:
                    QMessageBox.warning(self, "No se encontró la dirección", str(error))
                    return
                address = location.address
                latitude = location.latitude
                longitude = location.longitude
                resolved_city = location.city or city
                resolved_country = location.country or country
                address_item.setText(address)
            elif not address and (candidate.address or row in self._forced_clear_rows):
                latitude = longitude = None
                resolved_city = resolved_country = None
            prepared.append(
                (captured, address, latitude, longitude, resolved_city, resolved_country)
            )

        for candidate, (
            captured,
            address,
            latitude,
            longitude,
            resolved_city,
            resolved_country,
        ) in zip(self.candidates, prepared, strict=True):
            if candidate.captured_at != captured:
                candidate.photo_code = generate_photo_code(captured)
            candidate.captured_at = captured
            candidate.latitude = latitude
            candidate.longitude = longitude
            candidate.address = address
            candidate.metadata["datetime"] = captured
            candidate.metadata["address"] = address or None
            if address:
                candidate.metadata["location"] = {
                    "city": resolved_city,
                    "country": resolved_country,
                }
            else:
                candidate.metadata.pop("location", None)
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
    metadata_changed = Signal()

    def __init__(
        self,
        records: list[dict[str, Any]],
        current: int,
        db_path: str | Path | None = None,
        service: MediaService | None = None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.records = records
        self.current = current
        self.db_path = db_path
        self.service = service
        self._image_source = QPixmap()
        self._technical_metadata: dict[str, Any] = {}
        self.setWindowTitle("Vista previa")
        self.resize(1050, 720)
        self.setMinimumSize(760, 520)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 16)
        outer.setSpacing(12)
        body = QHBoxLayout()
        body.setSpacing(18)
        self.image = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        # Keep the preview usable on smaller windows; the image itself is
        # always fitted to the live available area without changing ratio.
        self.image.setMinimumSize(320, 240)
        self.image.setStyleSheet("background: transparent; border: none;")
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
        self.metadata.setObjectName("previewMetadata")
        self.metadata.setAccessibleName("Información de la foto")
        self.metadata.setMinimumWidth(260)
        self.metadata.setMaximumWidth(360)
        metadata_column = QVBoxLayout()
        metadata_column.setSpacing(14)
        metadata_column.addWidget(self.metadata, 1)
        self.technical_button = QPushButton("Ver metadatos técnicos")
        self.technical_button.setObjectName("secondaryButton")
        self.technical_button.setAccessibleName("Ver metadatos técnicos")
        self.technical_button.clicked.connect(self._show_technical_metadata)
        self.edit_metadata_button = QPushButton("Editar fecha y ubicación…")
        self.edit_metadata_button.setObjectName("secondaryButton")
        self.edit_metadata_button.setAccessibleName("Editar fecha, hora y coordenadas")
        self.edit_metadata_button.clicked.connect(self._edit_metadata)
        self.edit_metadata_button.setEnabled(db_path is not None or service is not None)
        self.edit_metadata_button.setToolTip(
            "Edita los datos guardados en la biblioteca sin modificar el archivo original"
            if db_path is not None or service is not None
            else "Edición no disponible en esta vista"
        )
        self.edit_metadata_button.setMinimumHeight(38)
        self.technical_button.setMinimumHeight(38)
        metadata_column.addWidget(self.edit_metadata_button)
        metadata_column.addSpacing(4)
        metadata_column.addWidget(self.technical_button)
        body.addLayout(metadata_column, 1)
        outer.addLayout(body, 1)
        controls = QHBoxLayout()
        self.previous_button = QPushButton("‹ Anterior")
        self.next_button = QPushButton("Siguiente ›")
        self.reveal_button = QPushButton("Mostrar en Finder")
        self.export_button = QPushButton("Exportar…")
        self.copy_coords_button = QPushButton("Copiar coordenadas")
        self.previous_button.setAccessibleName("Foto anterior")
        self.next_button.setAccessibleName("Foto siguiente")
        self.reveal_button.setAccessibleName("Mostrar archivo en Finder")
        self.export_button.setAccessibleName("Exportar archivo")
        self.copy_coords_button.setAccessibleName("Copiar coordenadas")
        self.previous_button.clicked.connect(lambda: self._step(-1))
        self.next_button.clicked.connect(lambda: self._step(1))
        self.reveal_button.clicked.connect(self._reveal)
        self.export_button.clicked.connect(lambda: self.export_requested.emit(self.record))
        self.copy_coords_button.clicked.connect(self._copy_coords)
        controls.addWidget(self.previous_button)
        controls.addWidget(self.next_button)
        controls.addStretch()
        controls.addWidget(self.copy_coords_button)
        controls.addWidget(self.reveal_button)
        controls.addWidget(self.export_button)
        outer.addLayout(controls)
        self._load()

    @property
    def record(self) -> dict[str, Any]:
        return self.records[self.current]

    def _load(self) -> None:
        record = self.record
        self.setWindowTitle(record.get("original_name") or record.get("filename") or "Vista previa")
        processed = Path(str(record.get("processed_path") or ""))
        original = Path(str(record.get("original_path") or ""))
        display_path = processed if processed.is_file() else original
        if record.get("media_type") == "video" and display_path.is_file():
            self.image.hide()
            self.video.show()
            self.player.setSource(QUrl.fromLocalFile(str(display_path)))
            self.player.play()
        else:
            self.player.stop()
            self.video.hide()
            self.image.show()
            self._image_source = QPixmap(str(display_path)) if display_path.is_file() else QPixmap()
            if self._image_source.isNull():
                self.image.clear()
                self.image.setText("No se encontró el archivo para la vista previa.")
            else:
                self._fit_image()
        raw_metadata = record.get("metadata_json")
        try:
            parsed = json.loads(raw_metadata) if raw_metadata else {}
            metadata = parsed if isinstance(parsed, dict) else {}
        except (json.JSONDecodeError, TypeError):
            metadata = {}
        self._technical_metadata = metadata
        self.technical_button.setEnabled(bool(metadata))
        self.metadata.setHtml(self._metadata_html(record, metadata))
        lat, lon = record.get("latitude"), record.get("longitude")
        has_coordinates = lat is not None and lon is not None
        self.copy_coords_button.setEnabled(has_coordinates)
        self.copy_coords_button.setText("Copiar coordenadas")
        self.copy_coords_button.setToolTip(
            "Copia latitud y longitud"
            if has_coordinates
            else "Esta foto no contiene coordenadas GPS"
        )
        self.copy_coords_button.setAccessibleDescription(self.copy_coords_button.toolTip())
        self.reveal_button.setEnabled(processed.is_file() or original.is_file())
        self.reveal_button.setToolTip(
            "Revela el archivo en Finder"
            if self.reveal_button.isEnabled()
            else "El archivo ya no está disponible"
        )
        self.export_button.setEnabled(processed.is_file())
        self.export_button.setToolTip(
            "Exporta el archivo procesado"
            if processed.is_file()
            else "El archivo procesado ya no está disponible"
        )
        self.previous_button.setEnabled(self.current > 0)
        self.next_button.setEnabled(self.current < len(self.records) - 1)

    @staticmethod
    def _metadata_html(record: dict[str, Any], metadata: dict[str, Any]) -> str:
        rows: list[tuple[str, str]] = []

        def add(label: str, value: object) -> None:
            if value is not None and str(value).strip():
                rows.append((label, str(value)))

        add("Nombre", record.get("original_name") or record.get("filename") or "Sin nombre")
        add("Código", record.get("photo_code"))
        add("Fecha", _human_capture_date(record.get("created_at")))
        add("Tipo", "Vídeo" if record.get("media_type") == "video" else "Fotografía")
        add("Dirección", record.get("address") or metadata.get("address"))
        add("Cámara", record.get("camera") or metadata.get("camera"))
        add("Lente", record.get("lens") or metadata.get("lens"))
        size = metadata.get("size")
        if isinstance(size, list) and len(size) >= 2 and all(size[:2]):
            add("Resolución", f"{size[0]} × {size[1]}")
        add("Formato", metadata.get("format") or metadata.get("codec"))
        settings = metadata.get("settings")
        if isinstance(settings, str):
            for setting in (part.strip() for part in settings.split("·")):
                if setting.startswith("f/"):
                    add("Apertura", setting.replace("f/", "ƒ/", 1))
                elif setting.startswith("ISO"):
                    add("ISO", setting.removeprefix("ISO "))
                elif setting.endswith("mm"):
                    add("Distancia focal", setting.replace("mm", " mm"))
                elif setting.endswith("s"):
                    add("Velocidad", setting.replace("s", " s"))
        duration = metadata.get("duration_s")
        if isinstance(duration, (int, float)):
            add("Duración", _human_duration(float(duration)))
        lat, lon = record.get("latitude"), record.get("longitude")
        add(
            "GPS",
            decimal_to_dms(lat, lon) if lat is not None and lon is not None else "Sin coordenadas",
        )
        altitude = record.get("altitude")
        if altitude is None and isinstance(metadata.get("gps"), dict):
            altitude = metadata["gps"].get("altitude_m")
        add("Altitud", f"{altitude:g} m" if isinstance(altitude, (int, float)) else "—")
        original = Path(str(record.get("original_path") or ""))
        processed = Path(str(record.get("processed_path") or ""))
        add("Original", "Disponible" if original.is_file() else "No disponible")
        add("Procesado", "Disponible" if processed.is_file() else "No disponible")

        blocks = []
        for label, value in rows:
            blocks.append(
                '<p style="margin:0 0 11px 0">'
                f'<span style="color:#7a736e;font-size:11px">{html.escape(label.upper())}</span><br>'
                f'<span style="color:#201914;font-size:13px">{html.escape(value)}</span></p>'
            )
        return "".join(blocks)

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
        target = self.current + delta
        if 0 <= target < len(self.records):
            self.current = target
            self._load()

    def _reveal(self) -> None:
        processed = Path(str(self.record.get("processed_path") or ""))
        original = Path(str(self.record.get("original_path") or ""))
        target = processed if processed.is_file() else original
        if not target.is_file():
            QMessageBox.information(
                self,
                "Archivo no disponible",
                "No se encontró el original ni el archivo procesado.",
            )
            return
        # `open -R` reveals and selects the file instead of merely opening its folder.
        started = QProcess.startDetached("open", ["-R", str(target)])
        success = started[0] if isinstance(started, tuple) else started
        if not success:
            QMessageBox.warning(self, "Finder", "No se pudo revelar el archivo en Finder.")

    def _copy_coords(self) -> None:
        lat, lon = self.record.get("latitude"), self.record.get("longitude")
        if lat is not None and lon is not None:
            QApplication.clipboard().setText(f"{lat}, {lon}")
            self.copy_coords_button.setText("Coordenadas copiadas")
            QTimer.singleShot(1400, lambda: self.copy_coords_button.setText("Copiar coordenadas"))

    def _show_technical_metadata(self) -> None:
        if not self._technical_metadata:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Metadatos técnicos")
        dialog.resize(620, 480)
        layout = QVBoxLayout(dialog)
        text = QTextEdit(readOnly=True)
        text.setPlainText(json.dumps(self._technical_metadata, ensure_ascii=False, indent=2))
        layout.addWidget(text)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        dialog.exec()

    def _edit_metadata(self) -> None:
        if (self.db_path is None and self.service is None) or self.record.get("id") is None:
            return
        dialog = CaptureMetadataDialog(self.record, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        captured_at, address, latitude, longitude = dialog.values()
        city, country = dialog.location_context()
        try:
            if self.service is not None:
                updated = self.service.update_capture(
                    int(self.record["id"]),
                    captured_at,
                    latitude,
                    longitude,
                    address,
                    city=city,
                    country=country,
                )
            else:
                updated = update_image_capture(
                    int(self.record["id"]),
                    captured_at,
                    latitude,
                    longitude,
                    self.db_path,
                    address=address,
                    city=city,
                    country=country,
                )
        except (ValueError, LookupError, OSError) as error:
            QMessageBox.warning(self, "No se pudieron guardar los cambios", str(error))
            return
        self.records[self.current] = updated
        self._load()
        self.metadata_changed.emit()
        QMessageBox.information(
            self,
            "Datos actualizados",
            "La dirección, las coordenadas, la fecha y la hora se actualizaron. "
            "El archivo original no fue modificado.",
        )

    def keyPressEvent(self, event: Any) -> None:
        if event.key() == Qt.Key.Key_Left:
            self._step(-1)
        elif event.key() == Qt.Key.Key_Right:
            self._step(1)
        elif event.key() == Qt.Key.Key_Escape:
            self.reject()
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


class CaptureMetadataDialog(QDialog):
    """Small validated form for the fields users may safely correct."""

    def __init__(self, record: dict[str, Any], parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Editar fecha y ubicación")
        self.setMinimumWidth(470)
        layout = QVBoxLayout(self)
        intro = QLabel(
            "Corrige la fecha, la dirección o las coordenadas de este elemento. "
            "La búsqueda queda limitada a la ciudad y al país elegidos."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)
        form = QFormLayout()
        self.captured_at = QDateTimeEdit()
        self.captured_at.setCalendarPopup(True)
        self.captured_at.setDisplayFormat("dd/MM/yyyy HH:mm:ss")
        parsed = QDateTime.fromString(str(record.get("created_at") or ""), "yyyy-MM-dd HH:mm:ss")
        self.captured_at.setDateTime(parsed if parsed.isValid() else QDateTime.currentDateTime())
        self._original_address = str(record.get("address") or "").strip()
        self.address = QLineEdit(self._original_address)
        self.address.setPlaceholderText("Ejemplo: Carrera 43A #1-50")
        self.address.setAccessibleName("Dirección")
        saved_city, saved_country = self._saved_location_context(record)
        self.city = QComboBox()
        self.city.setEditable(True)
        self.city.addItems(COLOMBIAN_CITIES)
        self.city.setCurrentIndex(-1)
        self.city.setEditText(saved_city)
        city_input = self.city.lineEdit()
        if city_input is not None:
            city_input.setPlaceholderText("Selecciona o escribe una ciudad")
        self.city.setAccessibleName("Ciudad")
        self.country = QComboBox()
        self.country.addItems(COUNTRY_OPTIONS)
        self.country.setCurrentText(saved_country or DEFAULT_COUNTRY)
        self.country.setAccessibleName("País")
        self.latitude = QLineEdit("" if record.get("latitude") is None else str(record["latitude"]))
        self.longitude = QLineEdit(
            "" if record.get("longitude") is None else str(record["longitude"])
        )
        self.latitude.setPlaceholderText("Ejemplo: 6.25944")
        self.longitude.setPlaceholderText("Ejemplo: -75.59236")
        self.latitude.setAccessibleName("Latitud")
        self.longitude.setAccessibleName("Longitud")
        form.addRow("Fecha y hora", self.captured_at)
        form.addRow("Dirección", self.address)
        form.addRow("Ciudad", self.city)
        form.addRow("País", self.country)
        form.addRow("Latitud", self.latitude)
        form.addRow("Longitud", self.longitude)
        layout.addLayout(form)
        self.search_address_button = QPushButton("Buscar y actualizar coordenadas")
        self.search_address_button.setObjectName("secondaryButton")
        self.search_address_button.setAccessibleName(
            "Buscar la dirección en la ciudad y el país seleccionados"
        )
        self.search_address_button.clicked.connect(self._search_address)
        layout.addWidget(self.search_address_button)
        self.geocode_status = QLabel(
            "Región predeterminada: Colombia. Las coordenadas solo cambian si la "
            "dirección coincide con la ciudad y el país."
        )
        self.geocode_status.setWordWrap(True)
        self.geocode_status.setObjectName("metaLabel")
        layout.addWidget(self.geocode_status)
        self._resolved_signature = (
            self._location_signature()
            if self._original_address
            and record.get("latitude") is not None
            and record.get("longitude") is not None
            else None
        )
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Save
        )
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("Guardar cambios")
        buttons.accepted.connect(self._validate)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def values(self) -> tuple[str, str | None, float | None, float | None]:
        latitude_text = self.latitude.text().strip().replace(",", ".")
        longitude_text = self.longitude.text().strip().replace(",", ".")
        return (
            self.captured_at.dateTime().toString("yyyy-MM-dd HH:mm:ss"),
            self.address.text().strip() or None,
            float(latitude_text) if latitude_text else None,
            float(longitude_text) if longitude_text else None,
        )

    def location_context(self) -> tuple[str | None, str | None]:
        if not self.address.text().strip():
            return None, None
        return (
            self.city.currentText().strip() or None,
            self.country.currentText().strip() or DEFAULT_COUNTRY,
        )

    @staticmethod
    def _saved_location_context(record: dict[str, Any]) -> tuple[str, str]:
        try:
            parsed = json.loads(record.get("metadata_json") or "{}")
        except (json.JSONDecodeError, TypeError):
            parsed = {}
        location = parsed.get("location") if isinstance(parsed, dict) else None
        if isinstance(location, dict):
            city = str(location.get("city") or "").strip()
            country = str(location.get("country") or "").strip()
            return city, country or DEFAULT_COUNTRY
        address = str(record.get("address") or "")
        inferred_city = next(
            (city for city in COLOMBIAN_CITIES if city.casefold() in address.casefold()),
            "",
        )
        return inferred_city, DEFAULT_COUNTRY

    def _location_signature(self) -> tuple[str, str, str]:
        return (
            " ".join(self.address.text().split()).casefold(),
            " ".join(self.city.currentText().split()).casefold(),
            " ".join(self.country.currentText().split()).casefold(),
        )

    def _search_address(self) -> None:
        self._resolve_address(show_success=True)

    def _resolve_address(self, *, show_success: bool) -> bool:
        address = self.address.text().strip()
        if not address:
            QMessageBox.warning(self, "Dirección requerida", "Escribe una dirección para buscar.")
            return False
        city = self.city.currentText().strip()
        country = self.country.currentText().strip() or DEFAULT_COUNTRY
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            location = geocode_address(address, city=city or None, country=country)
        except GeocodingError as error:
            QMessageBox.warning(self, "No se encontró la dirección", str(error))
            return False
        finally:
            QApplication.restoreOverrideCursor()
        self.address.setText(location.address)
        if location.city:
            self.city.setCurrentText(location.city)
        if location.country in COUNTRY_OPTIONS:
            self.country.setCurrentText(location.country)
        self.latitude.setText(f"{location.latitude:.7f}")
        self.longitude.setText(f"{location.longitude:.7f}")
        self._resolved_signature = self._location_signature()
        self.geocode_status.setText(
            f"Ubicación verificada en {self.city.currentText() or 'la ciudad seleccionada'}, "
            f"{self.country.currentText()}: {location.latitude:.6f}, {location.longitude:.6f}"
        )
        if show_success:
            QMessageBox.information(
                self,
                "Dirección verificada",
                "La dirección coincide con la región seleccionada y las coordenadas se actualizaron.",
            )
        return True

    def _validate(self) -> None:
        address = self.address.text().strip()
        if address and self._location_signature() != self._resolved_signature:
            if not self._resolve_address(show_success=False):
                return
        latitude_text = self.latitude.text().strip()
        longitude_text = self.longitude.text().strip()
        if bool(latitude_text) != bool(longitude_text):
            QMessageBox.warning(
                self,
                "Coordenadas incompletas",
                "Escribe latitud y longitud juntas, o deja las dos vacías.",
            )
            return
        try:
            _captured_at, _address, latitude, longitude = self.values()
            if latitude is not None and not -90 <= latitude <= 90:
                raise ValueError("La latitud debe estar entre -90 y 90.")
            if longitude is not None and not -180 <= longitude <= 180:
                raise ValueError("La longitud debe estar entre -180 y 180.")
        except ValueError as error:
            QMessageBox.warning(
                self,
                "Coordenadas inválidas",
                str(error) if str(error) else "Escribe coordenadas numéricas válidas.",
            )
            return
        self.accept()


def _human_capture_date(value: object) -> str:
    if not value:
        return "—"
    try:
        parsed = datetime.strptime(str(value)[:19], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return str(value)
    months = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")
    return f"{parsed.day} {months[parsed.month - 1]} {parsed.year} · {parsed:%H:%M:%S}"


def _human_duration(seconds: float) -> str:
    whole = max(0, round(seconds))
    minutes, remaining = divmod(whole, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{remaining:02d}"
    return f"{minutes}:{remaining:02d}"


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
        location = QLabel("Carpeta de datos de Foto Logger")
        location.setToolTip("Usa “Abrir carpeta” para ver su ubicación en Finder")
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

        integrations = QWidget()
        integrations_form = QFormLayout(integrations)
        api_note = QLabel(
            "La API se activa desde el menú Compartir. Usa este token como "
            "Bearer en bots y automatizaciones."
        )
        api_note.setWordWrap(True)
        self.api_token = QLineEdit(settings.ensure_api_token())
        self.api_token.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_token.setReadOnly(True)
        self.api_token.setAccessibleName("Token de acceso API")
        self.telegram_enabled = QCheckBox("Activar Telegram mientras Foto Logger esté abierto")
        self.telegram_enabled.setChecked(settings.telegram_enabled)
        show_token = QCheckBox("Mostrar token")
        show_token.toggled.connect(
            lambda shown: self.api_token.setEchoMode(
                QLineEdit.EchoMode.Normal if shown else QLineEdit.EchoMode.Password
            )
        )
        copy_token = QPushButton("Copiar token")
        copy_token.clicked.connect(lambda: QApplication.clipboard().setText(self.api_token.text()))
        regenerate_token = QPushButton("Generar token nuevo")
        regenerate_token.clicked.connect(self._regenerate_api_token)
        token_actions = QHBoxLayout()
        token_actions.addWidget(copy_token)
        token_actions.addWidget(regenerate_token)
        integrations_form.addRow(api_note)
        integrations_form.addRow("Telegram", self.telegram_enabled)
        integrations_form.addRow("Token", self.api_token)
        integrations_form.addRow("", show_token)
        integrations_form.addRow("", token_actions)
        tabs.addTab(integrations, "Integraciones")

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
        self.settings.api_token = self.api_token.text()
        self.settings.telegram_enabled = self.telegram_enabled.isChecked()
        self.settings.save(self.paths.settings)
        self.accept()

    def _regenerate_api_token(self) -> None:
        import secrets

        self.api_token.setText(secrets.token_urlsafe(32))

    def _show_diagnostics(self) -> None:
        from app.desktop.application import diagnostic

        QMessageBox.information(
            self,
            "Diagnóstico de Foto Logger",
            json.dumps(diagnostic(self.paths), ensure_ascii=False, indent=2),
        )


class ApiAccessDialog(QDialog):
    def __init__(self, api_url: str, token: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Conexión API")
        self.setMinimumWidth(620)
        layout = QVBoxLayout(self)
        note = QLabel(
            "Usa estos datos en Telegram, Shortcuts, n8n u otro servicio mientras "
            "Foto Logger mantenga activa la conexión de red local."
        )
        note.setWordWrap(True)
        layout.addWidget(note)
        form = QFormLayout()
        self.url = QLineEdit(api_url)
        self.token = QLineEdit(token)
        self.url.setReadOnly(True)
        self.token.setReadOnly(True)
        self.token.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("URL base", self.url)
        form.addRow("Token Bearer", self.token)
        layout.addLayout(form)
        actions = QHBoxLayout()
        copy_url = QPushButton("Copiar URL")
        copy_token = QPushButton("Copiar token")
        copy_curl = QPushButton("Copiar prueba curl")
        copy_url.clicked.connect(lambda: QApplication.clipboard().setText(api_url))
        copy_token.clicked.connect(lambda: QApplication.clipboard().setText(token))
        copy_curl.clicked.connect(
            lambda: QApplication.clipboard().setText(
                f"curl -H 'Authorization: Bearer {token}' '{api_url}/health'"
            )
        )
        actions.addWidget(copy_url)
        actions.addWidget(copy_token)
        actions.addWidget(copy_curl)
        layout.addLayout(actions)
        warning = QLabel(
            "Solo red privada: esta conexión usa HTTP local. No abras el puerto 5000 "
            "directamente a Internet."
        )
        warning.setWordWrap(True)
        layout.addWidget(warning)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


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
