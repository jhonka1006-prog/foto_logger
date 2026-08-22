import json

import pytest
from PySide6.QtCore import QDateTime, QRect, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import (
    QApplication,
    QCalendarWidget,
    QDialog,
    QFileDialog,
    QFrame,
    QLabel,
    QListView,
    QPushButton,
    QStyleOptionViewItem,
    QTabWidget,
    QToolButton,
    QWidget,
)

from app.desktop.application import apply_theme
from app.desktop.dialogs import (
    CaptureMetadataDialog,
    ImportConfirmationDialog,
    PreviewDialog,
    SettingsDialog,
)
from app.desktop.gallery_delegate import GalleryDelegate
from app.desktop.gallery_model import GalleryModel
from app.desktop.main_window import MainWindow
from app.desktop.upload_page import UploadPage
from app.media_service import ImportCandidate, ImportResult, MediaService
from app.paths import AppPaths
from app.settings import Settings


def _application() -> QApplication:
    return QApplication.instance() or QApplication(["foto-logger-tests"])


def test_main_window_web_style_gallery_settings_and_clean_close(monkeypatch, tmp_path):
    application = _application()
    apply_theme(application, "light")
    paths = AppPaths.under(tmp_path / "Application Support" / "Foto Logger")
    settings = Settings(backups_enabled=False, telegram_enabled=False)
    service = MediaService(paths, settings)
    window = MainWindow(service)
    stopped = []
    monkeypatch.setattr(window.lan_server, "stop", lambda: stopped.append(True))

    window.show()
    application.processEvents()

    assert window.isVisible()
    assert window.windowTitle() == "Foto Logger"
    topbar = window.findChild(QFrame, "topbar")
    filter_bar = window.findChild(QFrame, "filterBar")
    gallery = window.findChild(QListView, "galleryView")
    chips = window.findChildren(QPushButton, "filterChip")
    assert topbar is not None
    nav_buttons = window.findChildren(QPushButton, "navButton")
    assert [button.text() for button in nav_buttons] == ["Galería", "Subir fotos"]
    assert window.findChild(QWidget, "themeButton") is None
    assert filter_bar is not None
    assert {chip.text() for chip in chips} == {
        "Todas",
        "Hoy",
        "Este mes",
        "Favoritos",
        "Fotos",
        "Vídeos",
    }
    assert gallery is not None
    assert gallery.model() is window.model
    title = window.findChild(QLabel, "pageTitle")
    calendar = window.findChild(QCalendarWidget, "exportCalendar")
    assert title is not None and "Cada foto" in title.text() and "fechada" in title.text()
    assert calendar is not None
    weekend = calendar.weekdayTextFormat(Qt.DayOfWeek.Sunday).foreground().color()
    weekday = calendar.weekdayTextFormat(Qt.DayOfWeek.Monday).foreground().color()
    assert weekend == weekday == QColor("#4e4640")
    previous_month = calendar.findChild(QToolButton, "qt_calendar_prevmonth")
    next_month = calendar.findChild(QToolButton, "qt_calendar_nextmonth")
    assert previous_month is not None and previous_month.accessibleName() == "Mes anterior"
    assert next_month is not None and next_month.accessibleName() == "Mes siguiente"
    assert previous_month.size() == next_month.size()
    assert 32 <= previous_month.width() <= 36
    assert not previous_month.icon().isNull() and not next_month.icon().isNull()
    original_month = calendar.selectedDate().month()
    calendar.showNextMonth()
    application.processEvents()
    assert calendar.selectedDate().month() == (original_month % 12) + 1
    calendar.showPreviousMonth()
    assert window.minimumWidth() >= 1100
    assert window.hero_title.minimumHeight() > 112
    assert window.gallery_page.verticalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    assert "#faf5ed" in application.styleSheet()

    upload_page = window.findChild(UploadPage, "uploadPage")
    drop_zone = window.findChild(QFrame, "uploadDropZone")
    assert upload_page is window.upload_page
    assert drop_zone is upload_page.drop_zone
    window.upload_nav.click()
    assert window.page_stack.currentWidget() is window.upload_page_scroll
    assert window.upload_nav.isChecked()
    window.gallery_nav.click()
    assert window.page_stack.currentWidget() is window.gallery_page

    selected = tmp_path / "selected.jpg"
    imported = []
    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileNames",
        lambda *_args, **_kwargs: ([str(selected)], "Media admitida"),
    )
    monkeypatch.setattr(window, "begin_import", lambda files: imported.extend(files))
    window.choose_import()
    assert imported == [str(selected)]

    dialog = SettingsDialog(settings, paths, window)
    tabs = dialog.findChild(QTabWidget, "settingsTabs")
    assert tabs is not None
    assert [tabs.tabText(index) for index in range(tabs.count())] == [
        "General",
        "Procesamiento",
        "Datos",
        "Backups",
        "Vídeo",
        "Integraciones",
        "Avanzado",
    ]
    assert len(settings.api_token) >= 40
    dialog.close()

    settings_opened = []
    monkeypatch.setattr(
        SettingsDialog,
        "exec",
        lambda _dialog: settings_opened.append(True) or SettingsDialog.DialogCode.Rejected,
    )
    window.open_settings()
    assert settings_opened == [True]

    assert window.close()
    application.processEvents()
    assert not window.isVisible()
    assert stopped == [True]
    assert paths.settings.is_file()
    assert Settings.load(paths.settings).thumbnail_size == settings.thumbnail_size


def test_upload_page_queues_batches_shows_code_and_forwards_drops(tmp_path):
    _application()
    source = tmp_path / "lote.jpg"
    source.write_bytes(b"preview not required")
    candidate = ImportCandidate(
        source=source,
        media_type="image",
        captured_at="2026-08-22 09:15:00",
        latitude=6.25944,
        longitude=-75.59236,
        metadata={},
        photo_code="FL-20260822-ABC123",
    )
    page = UploadPage()

    dropped = []
    page.files_dropped.connect(dropped.extend)
    page._forward_dropped([str(source)])
    assert dropped == [str(source)]

    page.add_candidates([candidate, candidate])
    assert page.table.rowCount() == 1
    assert page.table.item(0, 1).text() == "lote.jpg"
    assert page.table.item(0, 4).text().endswith("O")
    assert page.table.item(0, 5).text() == "FL-20260822-ABC123"
    assert page.continue_button.isEnabled()

    page.table.selectRow(0)
    page.remove_selected()
    assert page.table.rowCount() == 0
    assert not page.continue_button.isEnabled()


def test_confirmation_keeps_code_and_metadata_in_sync_and_success_leaves_queue(tmp_path):
    _application()
    source = tmp_path / "editable.jpg"
    source.write_bytes(b"preview not required")
    candidate = ImportCandidate(
        source=source,
        media_type="image",
        captured_at="2026-08-21 09:15:00",
        latitude=41.4033889,
        longitude=2.1740278,
        metadata={"gps": {}},
        photo_code="FL-20260821-ABC123",
    )
    dialog = ImportConfirmationDialog([candidate])
    assert dialog.table.columnCount() == 5
    assert [
        dialog.table.horizontalHeaderItem(column).text()
        for column in range(dialog.table.columnCount())
    ] == ["Código", "Archivo", "Tipo", "Fecha y hora", "Dirección"]
    dialog.table.item(0, 3).setText("2026-08-22 10:30:00")

    dialog._validate()

    assert candidate.photo_code.startswith("FL-20260822-")
    assert candidate.metadata["datetime"] == "2026-08-22 10:30:00"
    assert candidate.metadata["gps"]["dms"] == "41° 24' 12.2\" N, 2° 10' 26.5\" E"

    page = UploadPage()
    page.add_candidates([candidate])
    page.cancel_button.setEnabled(False)
    page.finish_processing([ImportResult(source=source, record_id=1)])
    assert page.table.rowCount() == 0
    assert not page.continue_button.isEnabled()
    assert page.cancel_button.isEnabled()


def test_confirmation_applies_same_date_to_entire_batch(tmp_path):
    _application()
    candidates = []
    for index in range(3):
        source = tmp_path / f"batch-{index}.jpg"
        source.write_bytes(b"preview not required")
        candidates.append(
            ImportCandidate(
                source=source,
                media_type="image",
                captured_at=f"2026-08-{20 + index} 09:15:00",
                latitude=None,
                longitude=None,
                metadata={"gps": {}},
                photo_code=f"FL-202608{20 + index:02d}-ABC12{index}",
            )
        )
    dialog = ImportConfirmationDialog(candidates)
    chosen = QDateTime.fromString("2026-09-03 18:42:09", "yyyy-MM-dd HH:mm:ss")
    dialog.bulk_datetime.setDateTime(chosen)

    dialog._apply_date_all()

    assert [dialog.table.item(row, 3).text() for row in range(3)] == ["2026-09-03 18:42:09"] * 3
    dialog._validate()
    assert {candidate.captured_at for candidate in candidates} == {"2026-09-03 18:42:09"}
    assert all(candidate.photo_code.startswith("FL-20260903-") for candidate in candidates)
    assert len({candidate.photo_code for candidate in candidates}) == 3


def test_confirmation_verifies_and_applies_address_to_entire_batch(monkeypatch, tmp_path):
    from app.location_service import GeocodedAddress

    _application()
    candidates = []
    for index in range(2):
        source = tmp_path / f"location-{index}.jpg"
        source.write_bytes(b"preview not required")
        candidates.append(
            ImportCandidate(
                source=source,
                media_type="image",
                captured_at="2026-08-22 09:15:00",
                latitude=None,
                longitude=None,
                metadata={"gps": {}},
                photo_code=f"FL-20260822-ABC12{index}",
            )
        )
    dialog = ImportConfirmationDialog(candidates)
    dialog.bulk_address.setText("Plaza Botero")
    dialog.bulk_city.setCurrentText("Medellín")
    calls = []
    monkeypatch.setattr(
        "app.desktop.dialogs.geocode_address",
        lambda address, **context: (
            calls.append((address, context))
            or GeocodedAddress(
                6.2518468,
                -75.5686386,
                "Plaza Botero, Medellín, Antioquia, Colombia",
                "Medellín",
                "Colombia",
                "co",
            )
        ),
    )

    dialog._apply_address_all()

    canonical = "Plaza Botero, Medellín, Antioquia, Colombia"
    assert [dialog.table.item(row, 4).text() for row in range(2)] == [canonical, canonical]
    dialog._validate()
    assert calls == [("Plaza Botero", {"city": "Medellín", "country": "Colombia"})]
    assert {candidate.address for candidate in candidates} == {canonical}
    assert all(candidate.latitude == pytest.approx(6.2518468) for candidate in candidates)
    assert all(candidate.longitude == pytest.approx(-75.5686386) for candidate in candidates)
    assert all(
        candidate.metadata["location"] == {"city": "Medellín", "country": "Colombia"}
        for candidate in candidates
    )


def test_confirmation_can_clear_address_and_hidden_coordinates_for_all(tmp_path):
    _application()
    source = tmp_path / "located.jpg"
    source.write_bytes(b"preview not required")
    candidate = ImportCandidate(
        source=source,
        media_type="image",
        captured_at="2026-08-22 09:15:00",
        latitude=6.2518468,
        longitude=-75.5686386,
        address="Plaza Botero, Medellín, Colombia",
        metadata={
            "gps": {"lat": 6.2518468, "lon": -75.5686386},
            "address": "Plaza Botero, Medellín, Colombia",
            "location": {"city": "Medellín", "country": "Colombia"},
        },
        photo_code="FL-20260822-ABC123",
    )
    dialog = ImportConfirmationDialog([candidate])
    dialog.bulk_address.clear()

    dialog._apply_address_all()
    dialog._validate()

    assert candidate.address == ""
    assert candidate.latitude is None
    assert candidate.longitude is None
    assert candidate.metadata["gps"]["dms"] is None
    assert "location" not in candidate.metadata


def test_gallery_preview_shows_full_portrait_with_transparent_labels(tmp_path):
    _application()
    portrait = QImage(300, 600, QImage.Format.Format_RGB32)
    portrait.fill(QColor("#00ff00"))
    painter = QPainter(portrait)
    painter.fillRect(QRect(0, 0, 300, 100), QColor("#ff0000"))
    painter.fillRect(QRect(0, 500, 300, 100), QColor("#0000ff"))
    painter.end()
    source = tmp_path / "portrait.png"
    assert portrait.save(str(source))

    model = GalleryModel(
        [
            {
                "thumbnail_path": str(source),
                "photo_code": "FL-20260822-ABC123",
                "created_at": "2026-08-22 10:30:00",
            }
        ]
    )
    delegate = GalleryDelegate(card_width=300)
    rendered = QImage(330, 410, QImage.Format.Format_RGB32)
    rendered.fill(QColor("#faf5ed"))
    painter = QPainter(rendered)
    option = QStyleOptionViewItem()
    option.rect = QRect(0, 0, 330, 410)
    delegate.paint(painter, option, model.index(0))
    painter.end()

    # The full portrait is visible: neither the top nor bottom band is cropped.
    assert rendered.pixelColor(157, 12).red() > 220
    center = rendered.pixelColor(157, 195)
    assert center.green() > 220 and center.red() < 30 and center.blue() < 30
    assert rendered.pixelColor(157, 378).blue() > 220

    # A point inside the old black badge area keeps the source color: labels
    # now have a completely transparent background.
    transparent_label_area = rendered.pixelColor(150, 22)
    assert transparent_label_area.red() > 220 and transparent_label_area.green() < 30


def test_gallery_frame_adapts_to_landscape_and_square_media(tmp_path):
    _application()
    delegate = GalleryDelegate(card_width=300)

    for name, source_size, expected_frame in (
        ("landscape", (600, 300), QRect(7, 7, 300, 150)),
        ("square", (400, 400), QRect(7, 7, 300, 300)),
    ):
        source = tmp_path / f"{name}.png"
        media = QImage(*source_size, QImage.Format.Format_RGB32)
        media.fill(QColor("#19a974"))
        assert media.save(str(source))
        model = GalleryModel([{"thumbnail_path": str(source)}])
        rendered = QImage(330, 410, QImage.Format.Format_RGB32)
        rendered.fill(QColor("#faf5ed"))
        painter = QPainter(rendered)
        option = QStyleOptionViewItem()
        option.rect = QRect(0, 0, 330, 410)
        delegate.paint(painter, option, model.index(0))
        painter.end()

        # Paper remains outside the natural media frame; the frame itself is
        # sized from the file's aspect ratio instead of a fixed portrait box.
        assert rendered.pixelColor(160, expected_frame.bottom() + 8) == QColor("#faf5ed")
        assert rendered.pixelColor(expected_frame.center()) == QColor("#19a974")


def test_preview_presents_human_metadata_and_safe_missing_gps_state(tmp_path):
    application = _application()
    original = tmp_path / "IMG_20260819_095538.jpg"
    processed = tmp_path / "processed.jpg"
    image = QImage(1080, 1920, QImage.Format.Format_RGB32)
    image.fill(QColor("#4287f5"))
    assert image.save(str(original))
    assert image.save(str(processed))
    record = {
        "original_name": original.name,
        "photo_code": "FL-20260819-ABC123",
        "created_at": "2026-08-19 09:55:38",
        "media_type": "image",
        "camera": "Xiaomi Redmi 14C",
        "original_path": str(original),
        "processed_path": str(processed),
        "metadata_json": json.dumps(
            {
                "size": [1080, 1920],
                "format": "JPEG",
                "settings": "f/1.8 · 1/462s · ISO 50 · 4.0mm",
            }
        ),
    }
    dialog = PreviewDialog([record], 0)
    dialog.show()
    application.processEvents()

    visible = dialog.metadata.toPlainText()
    assert "19 ago 2026 · 09:55:38" in visible
    assert "1080 × 1920" in visible
    assert "Xiaomi Redmi 14C" in visible
    assert "ƒ/1.8" in visible
    assert "Sin coordenadas" in visible
    assert str(tmp_path) not in visible
    assert '"size"' not in visible
    assert not dialog.copy_coords_button.isEnabled()
    assert dialog.copy_coords_button.toolTip() == "Esta foto no contiene coordenadas GPS"
    assert not dialog.previous_button.isEnabled()
    assert not dialog.next_button.isEnabled()
    assert dialog.export_button.isEnabled()
    button_gap = (
        dialog.technical_button.geometry().top() - dialog.edit_metadata_button.geometry().bottom()
    )
    assert button_gap >= 10
    dialog.close()


def test_capture_location_defaults_to_colombia_and_resolves_inside_medellin(monkeypatch):
    from app.location_service import GeocodedAddress

    _application()
    dialog = CaptureMetadataDialog(
        {
            "created_at": "2026-08-22 10:00:00",
            "address": "",
            "latitude": None,
            "longitude": None,
            "metadata_json": "{}",
        }
    )
    assert dialog.country.currentText() == "Colombia"
    dialog.address.setText("Carrera 43A #1-50")
    dialog.city.setCurrentText("Medellín")
    calls = []
    monkeypatch.setattr(
        "app.desktop.dialogs.geocode_address",
        lambda address, **context: (
            calls.append((address, context))
            or GeocodedAddress(
                6.2093857,
                -75.5708593,
                "Carrera 43A, El Poblado, Medellín, Antioquia, Colombia",
                "Medellín",
                "Colombia",
                "co",
            )
        ),
    )
    monkeypatch.setattr("app.desktop.dialogs.QMessageBox.information", lambda *_args: None)

    dialog._search_address()

    assert calls == [
        (
            "Carrera 43A #1-50",
            {"city": "Medellín", "country": "Colombia"},
        )
    ]
    assert float(dialog.latitude.text()) == pytest.approx(6.2093857)
    assert float(dialog.longitude.text()) == pytest.approx(-75.5708593)
    assert dialog.location_context() == ("Medellín", "Colombia")
    assert "Ubicación verificada en Medellín, Colombia" in dialog.geocode_status.text()
    dialog.close()


def test_preview_edits_capture_time_and_coordinates_in_library(monkeypatch, tmp_path):
    from app.database import get_image_by_id, init_db, insert_image

    _application()
    database = tmp_path / "library.db"
    init_db(database)
    image_path = tmp_path / "editable.jpg"
    image = QImage(40, 30, QImage.Format.Format_RGB32)
    image.fill(QColor("#ffffff"))
    assert image.save(str(image_path))
    record_id = insert_image(
        image_path.name,
        str(image_path),
        str(image_path),
        "2026-08-22 10:00:00",
        "2026-08-22 10:01:00",
        db_path=database,
    )
    record = get_image_by_id(record_id, database)
    assert record is not None
    dialog = PreviewDialog([record], 0, db_path=database)
    changed = []
    dialog.metadata_changed.connect(lambda: changed.append(True))

    def edit(form):
        form.captured_at.setDateTime(
            QDateTime.fromString("2026-07-03 18:42:09", "yyyy-MM-dd HH:mm:ss")
        )
        form.latitude.setText("6,25184")
        form.longitude.setText("-75,56359")
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(CaptureMetadataDialog, "exec", edit)
    monkeypatch.setattr("app.desktop.dialogs.QMessageBox.information", lambda *_args: None)
    dialog._edit_metadata()

    assert changed == [True]
    assert dialog.record["created_at"] == "2026-07-03 18:42:09"
    assert dialog.record["latitude"] == pytest.approx(6.25184)
    assert "3 jul 2026 · 18:42:09" in dialog.metadata.toPlainText()
    assert dialog.copy_coords_button.isEnabled()
    dialog.close()


def test_preview_navigation_copy_and_finder_use_available_file(monkeypatch, tmp_path):
    application = _application()
    paths = []
    for name in ("one.jpg", "two.jpg"):
        path = tmp_path / name
        image = QImage(32, 24, QImage.Format.Format_RGB32)
        image.fill(QColor("#ffffff"))
        assert image.save(str(path))
        paths.append(path)
    records = [
        {
            "original_name": path.name,
            "created_at": "2026-08-22 12:00:00",
            "media_type": "image",
            "original_path": str(path),
            "processed_path": str(path),
            "latitude": 6.25 if index == 0 else None,
            "longitude": -75.56 if index == 0 else None,
        }
        for index, path in enumerate(paths)
    ]
    dialog = PreviewDialog(records, 0)
    assert not dialog.previous_button.isEnabled()
    assert dialog.next_button.isEnabled()
    dialog._copy_coords()
    assert application.clipboard().text() == "6.25, -75.56"
    assert dialog.copy_coords_button.text() == "Coordenadas copiadas"

    launched = []
    monkeypatch.setattr(
        "app.desktop.dialogs.QProcess.startDetached",
        lambda program, arguments: launched.append((program, arguments)) or (True, 123),
    )
    dialog._reveal()
    assert launched == [("open", ["-R", str(paths[0])])]

    dialog._step(1)
    assert dialog.current == 1
    assert dialog.previous_button.isEnabled()
    assert not dialog.next_button.isEnabled()
    assert not dialog.copy_coords_button.isEnabled()
    dialog._step(1)
    assert dialog.current == 1
    dialog.close()


def test_preview_handles_missing_files_without_exposing_paths(monkeypatch, tmp_path):
    _application()
    missing_original = tmp_path / "missing-original.jpg"
    missing_processed = tmp_path / "missing-processed.jpg"
    dialog = PreviewDialog(
        [
            {
                "original_name": "missing.jpg",
                "media_type": "image",
                "original_path": str(missing_original),
                "processed_path": str(missing_processed),
            }
        ],
        0,
    )
    assert dialog.image.text() == "No se encontró el archivo para la vista previa."
    assert not dialog.reveal_button.isEnabled()
    assert not dialog.export_button.isEnabled()
    assert str(tmp_path) not in dialog.metadata.toPlainText()

    messages = []
    monkeypatch.setattr(
        "app.desktop.dialogs.QMessageBox.information",
        lambda *_args: messages.append(_args[2]),
    )
    dialog._reveal()
    assert messages == ["No se encontró el original ni el archivo procesado."]
    dialog.close()
