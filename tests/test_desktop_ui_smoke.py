from PySide6.QtWidgets import QApplication, QFileDialog, QListView, QListWidget, QTabWidget

from app.desktop.dialogs import SettingsDialog
from app.desktop.main_window import MainWindow
from app.media_service import MediaService
from app.paths import AppPaths
from app.settings import Settings


def _application() -> QApplication:
    return QApplication.instance() or QApplication(["foto-logger-tests"])


def test_main_window_sidebar_gallery_settings_and_clean_close(monkeypatch, tmp_path):
    application = _application()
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
    sidebar = window.findChild(QListWidget, "sidebar")
    gallery = window.findChild(QListView, "galleryView")
    assert sidebar is not None
    assert {sidebar.item(row).text() for row in range(sidebar.count())} >= {
        "Todas",
        "Fotos",
        "Vídeos",
        "Configuración",
    }
    assert gallery is not None
    assert gallery.model() is window.model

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
