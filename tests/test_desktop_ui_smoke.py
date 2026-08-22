from PySide6.QtCore import QRect
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import (
    QApplication,
    QCalendarWidget,
    QFileDialog,
    QFrame,
    QLabel,
    QListView,
    QPushButton,
    QStyleOptionViewItem,
    QTabWidget,
    QWidget,
)

from app.desktop.application import apply_theme
from app.desktop.dialogs import ImportConfirmationDialog, SettingsDialog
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
    settings = Settings(backups_enabled=False)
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
        "Avanzado",
    ]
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
        latitude=None,
        longitude=None,
        metadata={"gps": {}},
        photo_code="FL-20260821-ABC123",
    )
    dialog = ImportConfirmationDialog([candidate])
    dialog.table.item(0, 3).setText("2026-08-22 10:30:00")
    dialog.table.item(0, 4).setText("41.4033889")
    dialog.table.item(0, 5).setText("2.1740278")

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
