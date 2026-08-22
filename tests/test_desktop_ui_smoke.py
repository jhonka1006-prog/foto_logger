from PySide6.QtWidgets import (
    QApplication,
    QCalendarWidget,
    QFileDialog,
    QFrame,
    QLabel,
    QListView,
    QPushButton,
    QTabWidget,
)

from app.desktop.application import apply_theme
from app.desktop.dialogs import SettingsDialog
from app.desktop.main_window import MainWindow
from app.media_service import MediaService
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
