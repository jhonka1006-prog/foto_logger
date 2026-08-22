from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import traceback
from pathlib import Path
from types import TracebackType

from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor, QIcon, QPalette
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton, QWidget

from app.database import integrity_check
from app.desktop.main_window import MainWindow
from app.desktop.theme import desktop_stylesheet, palette_for
from app.ffmpeg_tools import resolve_ffmpeg
from app.logging_config import configure_logging
from app.media_service import MediaService
from app.migration import detect_legacy_data, migrate_legacy_data
from app.paths import AppPaths, legacy_data_candidates
from app.resources import resource_path
from app.settings import Settings
from app.version import APP_ID, APP_NAME, __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=APP_NAME)
    parser.add_argument("--smoke-test", action="store_true", help="launch and exit after UI checks")
    parser.add_argument(
        "--diagnose", action="store_true", help="print a non-interactive diagnostic"
    )
    parser.add_argument("--telegram-service", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("files", nargs="*", help="media files to import")
    return parser


def diagnostic(paths: AppPaths) -> dict[str, object]:
    installation = resolve_ffmpeg()
    paths.ensure()
    service = MediaService(paths)
    del service
    return {
        "app": APP_NAME,
        "version": __version__,
        "architecture": platform.machine(),
        "python": platform.python_version(),
        "data_root": str(paths.root),
        "logs": str(paths.logs),
        "database_ok": integrity_check(paths.database),
        "write_paths_outside_bundle": paths.is_outside_bundle(sys.executable),
        "ffmpeg": str(installation.ffmpeg) if installation.ffmpeg else None,
        "ffprobe": str(installation.ffprobe) if installation.ffprobe else None,
        "ffmpeg_source": installation.source,
        "ffmpeg_version": installation.version(),
    }


def apply_theme(application: QApplication, _theme: str = "light") -> None:
    """Apply the single supported visual theme."""
    colors = palette_for("light")
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(colors.paper))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(colors.ink))
    palette.setColor(QPalette.ColorRole.Base, QColor(colors.card))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(colors.paper_tint))
    palette.setColor(QPalette.ColorRole.Text, QColor(colors.ink))
    palette.setColor(QPalette.ColorRole.Button, QColor(colors.card))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(colors.ink))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(colors.accent))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor(colors.accent_fg))
    application.setPalette(palette)
    application.setStyleSheet(desktop_stylesheet("light"))


def _offer_migration(paths: AppPaths) -> None:
    if os.environ.get("FOTO_LOGGER_SKIP_MIGRATION") == "1" or paths.database.exists():
        return
    project_root = Path(__file__).resolve().parents[2]
    legacy = detect_legacy_data(legacy_data_candidates(project_root))
    if not legacy or legacy == paths.root:
        return
    answer = QMessageBox.question(
        None,
        "Migrar datos anteriores",
        f"Se encontraron datos de la versión web en:\n{legacy}\n\n"
        "¿Copiarlos a Application Support? El origen no se modificará.",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.Yes,
    )
    if answer == QMessageBox.StandardButton.Yes:
        try:
            result = migrate_legacy_data(legacy, paths)
            QMessageBox.information(
                None,
                "Migración completada",
                f"Se copiaron {result.copied_files} archivos. El origen permanece intacto.",
            )
        except Exception as exc:
            QMessageBox.critical(None, "Migración fallida", str(exc))


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    paths = AppPaths.default().ensure()
    if args.telegram_service:
        from app.telegram_service import run_telegram_service

        configure_logging(paths)
        return run_telegram_service(paths)
    if args.diagnose:
        print(json.dumps(diagnostic(paths), ensure_ascii=False, indent=2))
        return 0

    application = QApplication(sys.argv[:1])
    application.setApplicationName(APP_NAME)
    application.setApplicationDisplayName(APP_NAME)
    application.setApplicationVersion(__version__)
    application.setOrganizationDomain(APP_ID)
    application.setQuitOnLastWindowClosed(True)
    # QApplication's window icon also becomes the live Dock icon on macOS.
    # Use the alpha-masked app asset; the opaque web icon would turn it square
    # again as soon as the process starts.
    icon = resource_path("resources", "app-icon-1024.png")
    if icon.exists():
        application.setWindowIcon(QIcon(str(icon)))

    logger = configure_logging(paths)

    def exception_hook(
        exception_type: type[BaseException], value: BaseException, tb: TracebackType | None
    ) -> None:
        detail = "".join(traceback.format_exception(exception_type, value, tb))
        logger.critical("Unhandled exception\n%s", detail)
        QMessageBox.critical(
            None,
            "Foto Logger encontró un error",
            "La operación no pudo completarse. Revisa los logs para detalles.",
        )

    sys.excepthook = exception_hook
    try:
        from pillow_heif import register_heif_opener

        register_heif_opener()
    except ImportError:
        logger.warning("pillow-heif is unavailable; HEIC import is disabled")

    _offer_migration(paths)
    settings = Settings.load(paths.settings)
    settings.theme = "light"
    settings.save(paths.settings)
    apply_theme(application, "light")
    service = MediaService(paths, settings)
    window = MainWindow(service)
    window.show()
    if args.files:
        QTimer.singleShot(0, lambda: window.begin_import(args.files))

    if args.smoke_test:
        marker = paths.logs / "smoke-ok.json"
        marker.unlink(missing_ok=True)

        def finish_smoke() -> None:
            nav_labels = [button.text() for button in window.findChildren(QPushButton, "navButton")]
            checks = {
                "window_visible": window.isVisible(),
                "topbar": window.findChild(QWidget, "topbar") is not None,
                "primary_nav": nav_labels == ["Galería", "Subir fotos"],
                "filters": window.findChild(QWidget, "filterBar") is not None,
                "gallery": window.findChild(QWidget, "galleryView") is not None,
                "import_button": window.findChild(QWidget, "importButton") is not None,
                "upload_page": window.findChild(QWidget, "uploadPage") is not None,
                "upload_drop_zone": window.findChild(QWidget, "uploadDropZone") is not None,
                "settings_action": bool(window.menuBar().actions()),
                "database_ok": integrity_check(paths.database),
                "write_paths_outside_bundle": paths.is_outside_bundle(sys.executable),
            }
            marker.write_text(json.dumps(checks, indent=2), encoding="utf-8")
            logger.info("SMOKE_TEST %s", checks)
            application.exit(0 if all(checks.values()) else 2)

        QTimer.singleShot(1800, finish_smoke)
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())
