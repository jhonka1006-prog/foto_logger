from __future__ import annotations

import json
import shutil
import sys
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any, cast

from PySide6.QtCore import (
    QDate,
    QItemSelection,
    QModelIndex,
    QProcess,
    QSize,
    Qt,
    QThreadPool,
    QTimer,
    QUrl,
)
from PySide6.QtGui import (
    QAction,
    QCloseEvent,
    QColor,
    QDesktopServices,
    QFont,
    QKeySequence,
    QShortcut,
    QTextCharFormat,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QCalendarWidget,
    QComboBox,
    QDockWidget,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListView,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QStackedWidget,
    QStatusBar,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app.database import library_summary, query_images, set_favorite
from app.desktop.dialogs import (
    ApiAccessDialog,
    BackupsDialog,
    ImportConfirmationDialog,
    PreviewDialog,
    SettingsDialog,
    about_text,
)
from app.desktop.gallery_delegate import GalleryDelegate
from app.desktop.gallery_model import GalleryModel
from app.desktop.icons import chevron_icon
from app.desktop.theme import palette_for
from app.desktop.upload_page import UploadPage
from app.desktop.workers import CandidateWorker, FunctionWorker, ImportWorker
from app.lan_server import LanServer
from app.media_service import SUPPORTED_EXTENSIONS, ImportCandidate, ImportResult, MediaService
from app.pdf_service import PDF_LAYOUTS, default_pdf_name, generate_pdf_copies
from app.version import APP_NAME, __version__


class MainWindow(QMainWindow):
    def __init__(self, service: MediaService):
        super().__init__()
        self.service = service
        self.settings = service.settings
        self.thread_pool = QThreadPool.globalInstance()
        self.import_worker: ImportWorker | None = None
        self.background_workers: list[FunctionWorker] = []
        self.lan_server = LanServer(service.paths)
        self.telegram_process = QProcess(self)
        allowed_views = {"Todas", "Hoy", "Este mes", "Favoritos", "Fotos", "Vídeos"}
        remembered = self.settings.last_view if self.settings.remember_last_view else "Todas"
        self.current_view = remembered if remembered in allowed_views else "Todas"
        self.setWindowTitle(APP_NAME)
        self.setObjectName("mainWindow")
        self.resize(1250, 820)
        # Below this desktop-sized viewport the filter bar and PDF sidebar
        # cannot remain useful without clipping one another.
        self.setMinimumSize(1100, 740)
        self.setAcceptDrops(True)
        self._build_ui()
        self._build_menus()
        self.refresh()
        self._sync_telegram_service()

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("contentRoot")
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        topbar = QFrame()
        topbar.setObjectName("topbar")
        topbar.setFixedHeight(65)
        topbar_layout = QHBoxLayout(topbar)
        topbar_layout.setContentsMargins(32, 0, 32, 0)
        topbar_layout.setSpacing(10)
        brand_mark = QLabel()
        brand_mark.setObjectName("brandMark")
        brand = QLabel("foto_logger")
        brand.setObjectName("brandName")
        version = QLabel(f"v{__version__.rsplit('.', 1)[0]}")
        version.setObjectName("brandVersion")
        topbar_layout.addWidget(brand_mark)
        topbar_layout.addWidget(brand)
        topbar_layout.addWidget(version)
        topbar_layout.addStretch(1)

        self.gallery_nav = QPushButton("Galería")
        self.gallery_nav.setObjectName("navButton")
        self.gallery_nav.setCheckable(True)
        self.gallery_nav.setAccessibleName("Abrir galería")
        self.gallery_nav.setChecked(True)
        self.gallery_nav.clicked.connect(self.show_gallery)
        self.upload_nav = QPushButton("Subir fotos")
        self.upload_nav.setObjectName("navButton")
        self.upload_nav.setCheckable(True)
        self.upload_nav.setAccessibleName("Abrir subida de fotos")
        self.upload_nav.clicked.connect(self.show_upload)
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_group.addButton(self.gallery_nav)
        self.nav_group.addButton(self.upload_nav)
        topbar_layout.addWidget(self.gallery_nav)
        topbar_layout.addWidget(self.upload_nav)
        topbar_layout.addStretch(1)

        self.clock_label = QLabel()
        self.clock_label.setObjectName("clockLabel")
        topbar_layout.addWidget(self.clock_label)
        root_layout.addWidget(topbar)

        self.clock_timer = QTimer(self)
        self.clock_timer.timeout.connect(self._update_clock)
        self.clock_timer.start(1000)
        self._update_clock()

        content = QWidget()
        content.setObjectName("pageContent")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(42, 36, 42, 18)
        content_layout.setSpacing(18)

        hero = QHBoxLayout()
        hero.setSpacing(28)
        hero_copy = QVBoxLayout()
        hero_copy.setSpacing(8)
        eyebrow = QLabel("GALERÍA")
        eyebrow.setObjectName("eyebrow")
        self.hero_title = QLabel()
        self.hero_title.setObjectName("pageTitle")
        self.hero_title.setTextFormat(Qt.TextFormat.RichText)
        self.hero_title.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self.page_subtitle = QLabel()
        self.page_subtitle.setObjectName("pageSubtitle")
        self.page_subtitle.setWordWrap(True)
        self.page_subtitle.setMaximumWidth(590)
        hero_copy.addWidget(eyebrow)
        hero_copy.addWidget(self.hero_title)
        hero_copy.addWidget(self.page_subtitle)
        hero.addLayout(hero_copy, 1)
        hero.addStretch()
        import_button = QPushButton("＋  Subir fotos")
        import_button.setObjectName("importButton")
        import_button.clicked.connect(self.show_upload)
        hero.addWidget(import_button, 0, Qt.AlignmentFlag.AlignBottom)
        content_layout.addLayout(hero)

        body = QHBoxLayout()
        body.setSpacing(32)
        gallery_column = QVBoxLayout()
        gallery_column.setSpacing(12)

        filter_bar = QFrame()
        filter_bar.setObjectName("filterBar")
        filter_layout = QHBoxLayout(filter_bar)
        filter_layout.setContentsMargins(10, 8, 10, 8)
        filter_layout.setSpacing(5)
        filter_label = QLabel("FILTRO")
        filter_label.setObjectName("filterLabel")
        filter_layout.addWidget(filter_label)
        self.filter_group = QButtonGroup(self)
        self.filter_group.setExclusive(True)
        self.filter_buttons: dict[str, QPushButton] = {}
        for label in ("Todas", "Hoy", "Este mes", "Favoritos", "Fotos", "Vídeos"):
            button = QPushButton(label)
            button.setObjectName("filterChip")
            button.setCheckable(True)
            button.setAccessibleName(f"Filtrar por {label}")
            button.setChecked(label == self.current_view)
            button.clicked.connect(lambda _checked=False, view=label: self._select_filter(view))
            self.filter_group.addButton(button)
            self.filter_buttons[label] = button
            filter_layout.addWidget(button)
        filter_layout.addStretch()
        self.search = QLineEdit(placeholderText="Buscar")
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(165)
        self.search.setObjectName("searchField")
        self.search.setAccessibleName("Buscar en la biblioteca")
        self.search_refresh_timer = QTimer(self)
        self.search_refresh_timer.setSingleShot(True)
        self.search_refresh_timer.setInterval(180)
        self.search_refresh_timer.timeout.connect(self.refresh)
        self.search.textChanged.connect(lambda _text: self.search_refresh_timer.start())
        filter_layout.addWidget(self.search)
        self.sort = QComboBox()
        self.sort.addItems(["Más recientes", "Más antiguos", "Nombre"])
        self.sort.setAccessibleName("Ordenar galería")
        self.sort.setMaximumWidth(145)
        self.sort.currentIndexChanged.connect(self.refresh)
        filter_layout.addWidget(self.sort)
        gallery_column.addWidget(filter_bar)

        self.thumbnail_slider = QSlider(Qt.Orientation.Horizontal)
        self.thumbnail_slider.setRange(130, 280)
        self.thumbnail_slider.setValue(self.settings.thumbnail_size)
        self.thumbnail_slider.valueChanged.connect(self._thumbnail_size)
        self.thumbnail_slider.hide()

        self.model = GalleryModel()
        self.gallery = QListView()
        self.gallery.setObjectName("galleryView")
        self.gallery.setAccessibleName("Galería de fotos y vídeos")
        self.gallery.setModel(self.model)
        self.gallery.setViewMode(QListView.ViewMode.IconMode)
        self.gallery.setResizeMode(QListView.ResizeMode.Adjust)
        self.gallery.setMovement(QListView.Movement.Static)
        self.gallery.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.gallery.setUniformItemSizes(False)
        self.gallery.setMouseTracking(True)
        self.gallery.setSpacing(0)
        self.gallery_delegate = GalleryDelegate(
            card_width=self.settings.thumbnail_size + 45,
            theme=self._resolved_theme(),
            parent=self.gallery,
        )
        self.gallery.setItemDelegate(self.gallery_delegate)
        self.gallery.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.gallery.doubleClicked.connect(self.preview)
        self.gallery.customContextMenuRequested.connect(self._context_menu)
        self.gallery.selectionModel().selectionChanged.connect(self._selection_changed)
        self.gallery_stack = QStackedWidget()
        self.gallery_stack.addWidget(self.gallery)
        self.empty_state = QFrame()
        self.empty_state.setObjectName("emptyState")
        empty_layout = QVBoxLayout(self.empty_state)
        empty_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_title = QLabel("No hay fotos aún")
        self.empty_title.setObjectName("emptyTitle")
        self.empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_subtitle = QLabel(
            "Sube la primera con el botón “Subir fotos” o arrástrala aquí."
        )
        self.empty_subtitle.setObjectName("emptySubtitle")
        self.empty_subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_subtitle.setWordWrap(True)
        empty_layout.addWidget(self.empty_title)
        empty_layout.addWidget(self.empty_subtitle)
        self.gallery_stack.addWidget(self.empty_state)
        self.gallery_stack.setMinimumHeight(280)
        gallery_column.addWidget(self.gallery_stack, 1)
        body.addLayout(gallery_column, 1)

        side = QVBoxLayout()
        side.setSpacing(16)
        export_card = QFrame()
        export_card.setObjectName("surfaceCard")
        export_layout = QVBoxLayout(export_card)
        export_layout.setContentsMargins(20, 18, 20, 18)
        export_layout.setSpacing(9)
        export_title = QLabel("Exportar PDF")
        export_title.setObjectName("cardTitle")
        self.export_subtitle = QLabel("6 fotos por hoja · tamaño carta · marca timestamp + GPS.")
        self.export_subtitle.setObjectName("cardSubtitle")
        self.export_subtitle.setWordWrap(True)
        export_layout.addWidget(export_title)
        export_layout.addWidget(self.export_subtitle)
        self.export_calendar = QCalendarWidget()
        self.export_calendar.setObjectName("exportCalendar")
        self.export_calendar.setGridVisible(False)
        self.export_calendar.setVerticalHeaderFormat(
            QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader
        )
        self.export_calendar.setFixedHeight(240)
        self.export_calendar.setSelectedDate(QDate.currentDate())
        self._style_export_calendar()
        self.export_calendar.currentPageChanged.connect(self._calendar_page_changed)
        self.export_calendar.setAccessibleName("Mes para exportar en PDF")
        export_layout.addWidget(self.export_calendar)
        density_label = QLabel("FOTOS POR PÁGINA")
        density_label.setObjectName("metaLabel")
        export_layout.addWidget(density_label)
        self.pdf_density = QComboBox()
        for density in PDF_LAYOUTS:
            self.pdf_density.addItem(str(density), density)
        self.pdf_density.setCurrentText("6")
        self.pdf_density.setAccessibleName("Fotos por página")
        self.pdf_density.currentTextChanged.connect(self._update_pdf_description)
        export_layout.addWidget(self.pdf_density)
        pdf_button = QPushButton("↓  Generar PDF")
        pdf_button.setObjectName("accentButton")
        pdf_button.clicked.connect(self.export_pdf)
        export_layout.addWidget(pdf_button)
        side.addWidget(export_card)

        summary_card = QFrame()
        summary_card.setObjectName("surfaceCard")
        summary_layout = QVBoxLayout(summary_card)
        summary_layout.setContentsMargins(20, 18, 20, 18)
        summary_layout.setSpacing(4)
        summary_title = QLabel("Resumen")
        summary_title.setObjectName("cardTitle")
        summary_layout.addWidget(summary_title)
        self.summary_values: dict[str, QLabel] = {}
        for key, label in (
            ("total", "registros totales"),
            ("gps", "con coordenadas"),
            ("without_gps", "sin coordenadas"),
            ("latest", "último registro"),
        ):
            row = QHBoxLayout()
            name = QLabel(label)
            name.setObjectName("metaLabel")
            value = QLabel("0")
            value.setObjectName("summaryValue")
            row.addWidget(name)
            row.addStretch()
            row.addWidget(value)
            summary_layout.addLayout(row)
            self.summary_values[key] = value
            if key != "latest":
                divider = QFrame()
                divider.setObjectName("summaryDivider")
                divider.setFrameShape(QFrame.Shape.HLine)
                summary_layout.addWidget(divider)
        side.addWidget(summary_card)
        side.addStretch()
        sidebar_content = QWidget()
        sidebar_content.setObjectName("sidebarContent")
        sidebar_content.setLayout(side)
        self.sidebar_scroll = QScrollArea()
        self.sidebar_scroll.setObjectName("sidebarScroll")
        self.sidebar_scroll.setWidgetResizable(True)
        self.sidebar_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.sidebar_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.sidebar_scroll.setMinimumWidth(286)
        self.sidebar_scroll.setMaximumWidth(330)
        self.sidebar_scroll.setWidget(sidebar_content)
        body.addWidget(self.sidebar_scroll)
        body.setStretch(0, 1)
        body.setStretch(1, 0)
        content_layout.addLayout(body, 1)
        page_scroll = QScrollArea()
        page_scroll.setObjectName("pageScroll")
        page_scroll.setWidgetResizable(True)
        page_scroll.setFrameShape(QFrame.Shape.NoFrame)
        page_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        page_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        page_scroll.setWidget(content)
        self.page_stack = QStackedWidget()
        self.page_stack.setObjectName("mainPages")
        self.gallery_page = page_scroll
        self.page_stack.addWidget(self.gallery_page)
        self.upload_page = UploadPage()
        self.upload_page.choose_requested.connect(self.choose_import)
        self.upload_page.files_dropped.connect(self.begin_import)
        self.upload_page.import_requested.connect(self._confirm_queued_import)
        self.upload_page.gallery_requested.connect(self.show_gallery)
        self.upload_page.cancel_requested.connect(self.cancel_import)
        upload_scroll = QScrollArea()
        upload_scroll.setObjectName("pageScroll")
        upload_scroll.setWidgetResizable(True)
        upload_scroll.setFrameShape(QFrame.Shape.NoFrame)
        upload_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        upload_scroll.setWidget(self.upload_page)
        self.upload_page_scroll = upload_scroll
        self.page_stack.addWidget(upload_scroll)
        root_layout.addWidget(self.page_stack, 1)
        self.setCentralWidget(root)
        self._thumbnail_size(self.settings.thumbnail_size)
        self._update_hero_title()

        self.metadata_dock = QDockWidget("Metadata", self)
        self.metadata_dock.setObjectName("metadataDock")
        self.metadata_text = QTextEdit(readOnly=True)
        self.metadata_dock.setWidget(self.metadata_text)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.metadata_dock)
        self.metadata_dock.hide()

        status = QStatusBar()
        status.setObjectName("statusBar")
        self.progress = QProgressBar()
        self.progress.setMaximumWidth(260)
        self.progress.hide()
        self.cancel_button = QPushButton("Cancelar")
        self.cancel_button.clicked.connect(self.cancel_import)
        self.cancel_button.hide()
        status.addPermanentWidget(self.progress)
        status.addPermanentWidget(self.cancel_button)
        self.setStatusBar(status)

    def _build_menus(self) -> None:
        file_menu = self.menuBar().addMenu("Archivo")
        self.import_action = QAction(
            "Importar…", self, shortcut=QKeySequence(QKeySequence.StandardKey.Open)
        )
        self.import_action.triggered.connect(self.choose_import)
        file_menu.addAction(self.import_action)
        export = QAction("Exportar…", self, shortcut=QKeySequence("Ctrl+E"))
        export.triggered.connect(self.export_selected)
        file_menu.addAction(export)
        pdf = QAction("Generar PDF mensual…", self)
        pdf.triggered.connect(self.export_pdf)
        file_menu.addAction(pdf)
        backup = QAction("Crear backup", self)
        backup.triggered.connect(self.create_backup)
        file_menu.addAction(backup)

        edit_menu = self.menuBar().addMenu("Editar")
        select_all = QAction(
            "Seleccionar todo",
            self,
            shortcut=QKeySequence(QKeySequence.StandardKey.SelectAll),
        )
        select_all.triggered.connect(self.gallery.selectAll)
        edit_menu.addAction(select_all)
        find = QAction("Buscar", self, shortcut=QKeySequence(QKeySequence.StandardKey.Find))
        find.triggered.connect(self.search.setFocus)
        edit_menu.addAction(find)
        edit_menu.addSeparator()
        for label, key, method in (
            ("Deshacer", QKeySequence.StandardKey.Undo, "undo"),
            ("Rehacer", QKeySequence.StandardKey.Redo, "redo"),
            ("Cortar", QKeySequence.StandardKey.Cut, "cut"),
            ("Copiar", QKeySequence.StandardKey.Copy, "copy"),
            ("Pegar", QKeySequence.StandardKey.Paste, "paste"),
        ):
            action = QAction(label, self, shortcut=QKeySequence(key))
            action.triggered.connect(lambda _checked=False, name=method: self._dispatch_edit(name))
            edit_menu.addAction(action)

        view_menu = self.menuBar().addMenu("Ver")
        bigger = QAction("Aumentar miniaturas", self, shortcut=QKeySequence("Ctrl++"))
        smaller = QAction("Reducir miniaturas", self, shortcut=QKeySequence("Ctrl+-"))
        bigger.triggered.connect(
            lambda: self.thumbnail_slider.setValue(self.thumbnail_slider.value() + 20)
        )
        smaller.triggered.connect(
            lambda: self.thumbnail_slider.setValue(self.thumbnail_slider.value() - 20)
        )
        view_menu.addActions([bigger, smaller, self.metadata_dock.toggleViewAction()])
        fullscreen = QAction(
            "Pantalla completa",
            self,
            shortcut=QKeySequence(QKeySequence.StandardKey.FullScreen),
        )
        fullscreen.triggered.connect(
            lambda: self.showNormal() if self.isFullScreen() else self.showFullScreen()
        )
        view_menu.addAction(fullscreen)

        window_menu = self.menuBar().addMenu("Ventana")
        minimize = QAction("Minimizar", self, shortcut=QKeySequence("Ctrl+M"))
        minimize.triggered.connect(self.showMinimized)
        zoom = QAction("Zoom", self)
        zoom.triggered.connect(self.showMaximized)
        window_menu.addActions([minimize, zoom])

        share_menu = self.menuBar().addMenu("Compartir")
        self.lan_action = QAction("API y acceso desde red local", self, checkable=True)
        self.lan_action.setChecked(False)
        self.lan_action.toggled.connect(self._toggle_lan)
        share_menu.addAction(self.lan_action)
        self.api_credentials_action = QAction("Mostrar credenciales API…", self)
        self.api_credentials_action.setEnabled(False)
        self.api_credentials_action.triggered.connect(self._show_api_credentials)
        share_menu.addAction(self.api_credentials_action)

        app_menu = self.menuBar().addMenu(APP_NAME)
        preferences = QAction(
            "Configuración…",
            self,
            shortcut=QKeySequence(QKeySequence.StandardKey.Preferences),
        )
        preferences.setMenuRole(QAction.MenuRole.PreferencesRole)
        preferences.triggered.connect(self.open_settings)
        app_menu.addAction(preferences)
        about = QAction(f"Acerca de {APP_NAME}", self)
        about.setMenuRole(QAction.MenuRole.AboutRole)
        about.triggered.connect(
            lambda: QMessageBox.about(self, f"Acerca de {APP_NAME}", about_text())
        )
        app_menu.addAction(about)
        quit_action = QAction(
            "Salir de Foto Logger",
            self,
            shortcut=QKeySequence(QKeySequence.StandardKey.Quit),
        )
        quit_action.setMenuRole(QAction.MenuRole.QuitRole)
        application_instance = QApplication.instance()
        application = (
            cast(QApplication, application_instance) if application_instance is not None else None
        )
        if application is not None:
            quit_action.triggered.connect(application.quit)
        app_menu.addAction(quit_action)

        help_menu = self.menuBar().addMenu("Ayuda")
        help_action = QAction("Ayuda de Foto Logger", self)
        help_action.triggered.connect(self._show_help)
        help_menu.addAction(help_action)

        QShortcut(QKeySequence(Qt.Key.Key_Space), self.gallery, lambda: self.preview())
        QShortcut(QKeySequence(Qt.Key.Key_Delete), self.gallery, self.delete_selected)
        QShortcut(QKeySequence("Ctrl+Backspace"), self.gallery, self.delete_selected)
        QShortcut(QKeySequence.StandardKey.Close, self, self._close_window)

    def _records_for_view(self) -> list[dict[str, Any]]:
        media_type = None
        prefix = None
        favorites = False
        today = datetime.now().strftime("%Y-%m-%d")
        if self.current_view == "Hoy":
            prefix = today
        elif self.current_view == "Este mes":
            prefix = today[:7]
        elif self.current_view == "Fotos":
            media_type = "image"
        elif self.current_view == "Vídeos":
            media_type = "video"
        elif self.current_view == "Favoritos":
            favorites = True
        records = query_images(
            db_path=self.service.paths.database,
            media_type=media_type,
            created_prefix=prefix,
            search=self.search.text().strip() or None,
            favorites=favorites,
        )
        if self.sort.currentIndex() == 1:
            records.reverse()
        elif self.sort.currentIndex() == 2:
            records.sort(key=lambda item: (item.get("original_name") or item["filename"]).lower())
        return records

    def refresh(self) -> None:
        records = self._records_for_view()
        self.model.set_records(records)
        self.model.set_icon_size(self.thumbnail_slider.value())
        gps_count = sum(
            record.get("latitude") is not None and record.get("longitude") is not None
            for record in records
        )
        total = len(records)
        self.page_subtitle.setText(
            f"{total} registro{'s' if total != 1 else ''} · {gps_count} con coordenadas GPS. "
            "Filtra la biblioteca o exporta un PDF mensual con el diseño original."
        )
        summary = library_summary(self.service.paths.database)
        self.summary_values["total"].setText(str(summary["total"]))
        self.summary_values["gps"].setText(str(summary["gps"]))
        self.summary_values["without_gps"].setText(str(summary["without_gps"]))
        self.summary_values["latest"].setText(str(summary["latest"] or "—")[:10])
        constrained = bool(self.search.text().strip()) or self.current_view != "Todas"
        self.empty_title.setText("Sin resultados" if constrained else "No hay fotos aún")
        self.empty_subtitle.setText(
            "Prueba otra búsqueda o cambia el filtro."
            if constrained
            else "Sube la primera con el botón “Subir fotos” o arrástrala aquí."
        )
        self.gallery_stack.setCurrentWidget(self.gallery if records else self.empty_state)
        self.statusBar().showMessage("Biblioteca actualizada", 2000)

    def _view_changed(self, view: str) -> None:
        if view == "Exportaciones":
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.service.paths.exports)))
            return
        if view == "Backups":
            dialog = BackupsDialog(self.service, self)
            if dialog.exec():
                self.refresh()
            return
        if view == "Configuración":
            self.open_settings()
            return
        self._select_filter(view)

    def _select_filter(self, view: str) -> None:
        if view not in self.filter_buttons:
            return
        self.current_view = view
        button = self.filter_buttons[view]
        if not button.isChecked():
            button.setChecked(True)
        self.settings.last_view = view
        self.settings.save(self.service.paths.settings)
        self.show_gallery()
        self.refresh()

    def show_gallery(self) -> None:
        self.page_stack.setCurrentWidget(self.gallery_page)
        self.gallery_nav.setChecked(True)

    def show_upload(self) -> None:
        self.page_stack.setCurrentWidget(self.upload_page_scroll)
        self.upload_nav.setChecked(True)

    def _thumbnail_size(self, value: int) -> None:
        self.model.set_icon_size(value)
        card_width = value + 45
        self.gallery_delegate.set_card_width(card_width)
        self.gallery.setGridSize(QSize(card_width + 18, self.gallery_delegate.card_height + 18))
        self.settings.thumbnail_size = value

    def _resolved_theme(self) -> str:
        return "light"

    def _style_export_calendar(self) -> None:
        """Apply neutral day colors and consistent native chevron controls."""
        colors = palette_for(self._resolved_theme())
        day_format = QTextCharFormat()
        day_format.setForeground(QColor(colors.ink_soft))
        for day in Qt.DayOfWeek:
            self.export_calendar.setWeekdayTextFormat(day, day_format)
        header_format = QTextCharFormat()
        header_format.setForeground(QColor(colors.ink_mute))
        self.export_calendar.setHeaderTextFormat(header_format)
        for object_name, direction, label in (
            ("qt_calendar_prevmonth", "left", "Mes anterior"),
            ("qt_calendar_nextmonth", "right", "Mes siguiente"),
        ):
            button = self.export_calendar.findChild(QToolButton, object_name)
            if button is None:
                continue
            button.setIcon(chevron_icon(direction, colors.ink))
            button.setIconSize(QSize(16, 16))
            button.setFixedSize(34, 34)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setAccessibleName(label)
            button.setToolTip(label)
        self._calendar_formatted_dates: set[QDate] = set()
        self._update_calendar_dates(
            self.export_calendar.yearShown(), self.export_calendar.monthShown()
        )

    def _update_calendar_dates(self, year: int, month: int) -> None:
        """De-emphasize adjacent months and identify today without red weekends."""
        for date in getattr(self, "_calendar_formatted_dates", set()):
            self.export_calendar.setDateTextFormat(date, QTextCharFormat())
        formatted: set[QDate] = set()
        first = QDate(year, month, 1)
        start = first.addDays(-(first.dayOfWeek() % 7))
        colors = palette_for(self._resolved_theme())
        today = QDate.currentDate()
        for offset in range(42):
            date = start.addDays(offset)
            text_format = QTextCharFormat()
            if date.month() != month:
                text_format.setForeground(QColor(colors.ink_faint))
            elif date == today:
                text_format.setForeground(QColor(colors.accent_ink))
                text_format.setFontWeight(QFont.Weight.DemiBold)
            else:
                continue
            self.export_calendar.setDateTextFormat(date, text_format)
            formatted.add(date)
        self._calendar_formatted_dates = formatted

    def _calendar_page_changed(self, year: int, month: int) -> None:
        """Keep the month used by PDF export in sync with calendar navigation."""
        selected = self.export_calendar.selectedDate()
        if selected.year() != year or selected.month() != month:
            maximum_day = QDate(year, month, 1).daysInMonth()
            self.export_calendar.setSelectedDate(
                QDate(year, month, min(selected.day(), maximum_day))
            )
        self._update_calendar_dates(year, month)

    def _update_hero_title(self) -> None:
        accent = palette_for(self._resolved_theme()).accent_ink
        self.hero_title.setText(
            f'Cada foto, <span style="font-style:italic;color:{accent}">fechada</span><br>'
            "y ubicada."
        )
        # Use the actual rich-text/font metrics instead of a hard-coded height;
        # this prevents ascenders from clipping under Retina/font scaling.
        self.hero_title.setMinimumHeight(self.hero_title.sizeHint().height() + 8)

    def _update_clock(self) -> None:
        self.clock_label.setText(datetime.now().strftime("%H:%M:%S"))

    def _update_pdf_description(self, density: str) -> None:
        self.export_subtitle.setText(
            f"{density} fotos por hoja · tamaño carta · marca timestamp + GPS."
        )

    def choose_import(self) -> None:
        patterns = " ".join(f"*.{extension}" for extension in sorted(SUPPORTED_EXTENSIONS))
        files, _ = QFileDialog.getOpenFileNames(
            self, "Importar fotos y vídeos", str(Path.home()), f"Media admitida ({patterns})"
        )
        if files:
            self.begin_import(files)

    def begin_import(self, files: list[str]) -> None:
        self.show_upload()
        self.statusBar().showMessage("Leyendo metadata…")
        self.import_action.setEnabled(False)
        self.upload_page.set_loading(True)
        worker = CandidateWorker(files)
        worker.signals.finished.connect(self._candidates_ready)
        self.thread_pool.start(worker)

    def _candidates_ready(
        self, candidates: list[ImportCandidate], errors: list[tuple[str, str]]
    ) -> None:
        self.import_action.setEnabled(True)
        self.upload_page.set_loading(False)
        if errors:
            detail = "\n".join(
                f"{Path(path).name}: {_friendly_error(error)}" for path, error in errors
            )
            QMessageBox.warning(self, "Algunos archivos no se pueden importar", detail)
        if not candidates:
            return
        self.upload_page.add_candidates(candidates)
        self.upload_page.set_step(2)

    def _confirm_queued_import(self) -> None:
        candidates = self.upload_page.candidates()
        if not candidates:
            return
        if self.settings.import_behavior == "confirm":
            dialog = ImportConfirmationDialog(candidates, self)
            if dialog.exec() != ImportConfirmationDialog.DialogCode.Accepted:
                return
            self.upload_page.refresh_candidates()
        self._start_import_worker(candidates)

    def _start_import_worker(self, candidates: list[ImportCandidate]) -> None:
        self.import_worker = ImportWorker(self.service, candidates)
        self.import_worker.signals.progress.connect(self._import_progress)
        self.import_worker.signals.finished.connect(self._import_finished)
        self.progress.setRange(0, len(candidates))
        self.progress.setValue(0)
        self.progress.show()
        self.cancel_button.setEnabled(True)
        self.cancel_button.show()
        self.upload_page.begin_processing(len(candidates))
        self.import_action.setEnabled(False)
        self.thread_pool.start(self.import_worker)

    def _import_progress(self, index: int, total: int, result: ImportResult) -> None:
        self.progress.setValue(index)
        status = "Importado" if result.success else "Error"
        self.statusBar().showMessage(f"{status}: {result.source.name} ({index}/{total})")
        self.upload_page.update_progress(index, total, result)

    def _import_finished(self, results: list[ImportResult]) -> None:
        self.progress.hide()
        self.cancel_button.hide()
        self.cancel_button.setEnabled(True)
        self.import_action.setEnabled(True)
        self.import_worker = None
        self.refresh()
        self.upload_page.finish_processing(results)
        failures = [result for result in results if result.error]
        cancelled = any(result.cancelled for result in results)
        success = sum(result.success for result in results)
        message = f"{success} elemento(s) importado(s)."
        if failures:
            message += f"\n{len(failures)} error(es):\n" + "\n".join(
                f"{result.source.name}: {_friendly_error(result.error or '')}"
                for result in failures
            )
        if cancelled:
            message += "\nLa operación fue cancelada sin dejar registros incompletos."
        QMessageBox.information(self, "Importación finalizada", message)

    def cancel_import(self) -> None:
        if self.import_worker:
            self.import_worker.cancel()
            self.cancel_button.setEnabled(False)
            self.upload_page.cancel_button.setEnabled(False)
            self.statusBar().showMessage("Cancelando después del archivo actual…")

    def selected_records(self) -> list[dict[str, Any]]:
        return [
            record
            for index in self.gallery.selectionModel().selectedIndexes()
            if (record := self.model.record(index)) is not None
        ]

    def preview(self, index: QModelIndex | None = None) -> None:
        current = index if index and index.isValid() else self.gallery.currentIndex()
        if not current.isValid() or not self.model.records:
            return
        dialog = PreviewDialog(
            self.model.records,
            current.row(),
            db_path=self.service.paths.database,
            service=self.service,
            parent=self,
        )
        dialog.export_requested.connect(lambda record: self._export_records([record]))
        dialog.metadata_changed.connect(self.refresh)
        dialog.exec()

    def export_selected(self) -> None:
        records = self.selected_records()
        if not records:
            QMessageBox.information(self, "Exportar", "Selecciona uno o más elementos.")
            return
        self._export_records(records)

    def _export_records(self, records: list[dict[str, Any]]) -> None:
        if len(records) == 1:
            source = Path(records[0]["processed_path"])
            destination, _ = QFileDialog.getSaveFileName(
                self,
                "Exportar",
                str(Path.home() / (records[0].get("original_name") or source.name)),
            )
            if destination:
                shutil.copy2(source, destination)
        else:
            destination = QFileDialog.getExistingDirectory(
                self, "Exportar selección", str(Path.home())
            )
            if destination:
                for record in records:
                    source = Path(record["processed_path"])
                    target = Path(destination) / (record.get("original_name") or source.name)
                    if target.exists():
                        target = target.with_name(f"{target.stem}-{record['id']}{target.suffix}")
                    shutil.copy2(source, target)

    def export_pdf(self) -> None:
        month = self.export_calendar.selectedDate().toString("yyyy-MM")
        density = self.pdf_density.currentData()
        if not isinstance(density, int) or density not in PDF_LAYOUTS:
            QMessageBox.information(
                self,
                "Fotos por página",
                "Selecciona una cantidad válida antes de generar el PDF.",
            )
            return
        per_page = density
        records = query_images(db_path=self.service.paths.database, created_prefix=month)
        valid_images = [
            record
            for record in records
            if record.get("media_type", "image") == "image"
            and Path(str(record.get("processed_path") or "")).is_file()
        ]
        if not valid_images:
            QMessageBox.information(
                self,
                "Exportar PDF",
                "No hay fotografías disponibles para "
                f"{self.export_calendar.selectedDate().toString('MMMM yyyy')}.",
            )
            return
        filename = default_pdf_name(month, per_page)
        self._run_background(
            "Generando PDF…",
            lambda: generate_pdf_copies(
                valid_images,
                self.service.paths.pdfs,
                self.service.paths.desktop,
                filename=filename,
                per_page=per_page,
            ),
            lambda result: QMessageBox.information(
                self,
                "PDF generado",
                f"{result[2]} página(s). La copia principal quedó en Backups/PDFs "
                f"y se exportó {result[1].name} al Escritorio.",
            ),
        )

    def create_backup(self) -> None:
        self._run_background(
            "Creando backup…",
            self.service.create_backup,
            lambda backup: (
                QMessageBox.information(self, "Backup creado", backup.name)
                if backup
                else QMessageBox.warning(
                    self, "Backup", "No se pudo crear el backup. Revisa los logs."
                )
            ),
        )

    def delete_selected(self) -> None:
        records = self.selected_records()
        if not records:
            return
        answer = QMessageBox.warning(
            self,
            "Mover a la papelera",
            f"¿Mover {len(records)} elemento(s) y sus derivados a la Papelera?\nSe creará un backup antes.",
            QMessageBox.StandardButton.Cancel | QMessageBox.StandardButton.Yes,
            QMessageBox.StandardButton.Cancel,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        for record in records:
            self.service.delete_record(int(record["id"]), trash=True)
        self.refresh()

    def _context_menu(self, point: Any) -> None:
        index = self.gallery.indexAt(point)
        if index.isValid() and index not in self.gallery.selectionModel().selectedIndexes():
            self.gallery.setCurrentIndex(index)
        menu = QMenu(self)
        menu.addAction("Vista previa", self.preview)
        menu.addAction("Abrir original", lambda: self._open_path("original_path"))
        menu.addAction("Abrir procesado", lambda: self._open_path("processed_path"))
        menu.addAction("Mostrar en Finder", self._reveal_selected)
        menu.addSeparator()
        records = self.selected_records()
        favorite_label = (
            "Quitar de favoritos"
            if records and all(item.get("favorite") for item in records)
            else "Añadir a favoritos"
        )
        menu.addAction(favorite_label, self._toggle_favorite)
        menu.addAction("Exportar…", self.export_selected)
        menu.addAction("Mover a la Papelera…", self.delete_selected)
        menu.exec(self.gallery.viewport().mapToGlobal(point))

    def _open_path(self, key: str) -> None:
        records = self.selected_records()
        if not records:
            return
        target = Path(str(records[0].get(key) or ""))
        if not target.is_file():
            QMessageBox.information(self, "Archivo no disponible", "El archivo ya no existe.")
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(target))):
            QMessageBox.warning(self, "Abrir archivo", "No se pudo abrir el archivo.")

    def _reveal_selected(self) -> None:
        records = self.selected_records()
        if not records:
            return
        processed = Path(str(records[0].get("processed_path") or ""))
        original = Path(str(records[0].get("original_path") or ""))
        target = processed if processed.is_file() else original
        if not target.is_file():
            QMessageBox.information(
                self,
                "Archivo no disponible",
                "No se encontró el original ni el archivo procesado.",
            )
            return
        started = QProcess.startDetached("open", ["-R", str(target)])
        success = started[0] if isinstance(started, tuple) else started
        if not success:
            QMessageBox.warning(self, "Finder", "No se pudo revelar el archivo en Finder.")

    def _selection_changed(self, _selected: QItemSelection, _deselected: QItemSelection) -> None:
        records = self.selected_records()
        if not records:
            self.metadata_text.clear()
            return
        record = records[0]
        try:
            parsed = json.loads(record.get("metadata_json") or "{}")
            details = parsed if isinstance(parsed, dict) else {}
        except (json.JSONDecodeError, TypeError):
            details = {}
        self.metadata_text.setHtml(PreviewDialog._metadata_html(record, details))

    def open_settings(self) -> None:
        if SettingsDialog(self.settings, self.service.paths, self).exec():
            from app.desktop.application import apply_theme

            application = QApplication.instance()
            if application is not None:
                desktop_application = cast(QApplication, application)
                desktop_application.setProperty("fotoLoggerTheme", "light")
                apply_theme(desktop_application, "light")
            self.gallery_delegate.set_theme("light")
            self._update_hero_title()
            self.gallery.viewport().update()
            self.refresh()
            self._sync_telegram_service()

    def _sync_telegram_service(self) -> None:
        should_run = self.settings.telegram_enabled
        running = self.telegram_process.state() != QProcess.ProcessState.NotRunning
        if should_run and not running:
            if getattr(sys, "frozen", False):
                program = sys.executable
                arguments = ["--telegram-service"]
            else:
                program = sys.executable
                arguments = [
                    str(Path(__file__).resolve().parents[2] / "run_desktop.py"),
                    "--telegram-service",
                ]
            self.telegram_process.setProgram(program)
            self.telegram_process.setArguments(arguments)
            self.telegram_process.start()
        elif not should_run and running:
            self._stop_telegram_service()

    def _stop_telegram_service(self) -> None:
        if self.telegram_process.state() == QProcess.ProcessState.NotRunning:
            return
        self.telegram_process.terminate()
        if not self.telegram_process.waitForFinished(3_000):
            self.telegram_process.kill()
            self.telegram_process.waitForFinished(2_000)

    def _toggle_favorite(self) -> None:
        records = self.selected_records()
        favorite = not bool(records and all(item.get("favorite") for item in records))
        for record in records:
            set_favorite(int(record["id"]), favorite, self.service.paths.database)
        self.refresh()

    def _dispatch_edit(self, method: str) -> None:
        focused = QApplication.focusWidget()
        handler = getattr(focused, method, None)
        if callable(handler):
            handler()

    def _run_background(
        self,
        label: str,
        operation: Callable[[], Any],
        on_result: Callable[[Any], object],
    ) -> None:
        worker = FunctionWorker(operation)
        self.background_workers.append(worker)
        self.progress.setRange(0, 0)
        self.progress.show()
        self.statusBar().showMessage(label)
        worker.signals.result.connect(on_result)
        worker.signals.error.connect(
            lambda message: QMessageBox.warning(self, "Operación fallida", _friendly_error(message))
        )
        worker.signals.finished.connect(lambda: self._background_finished(worker))
        self.thread_pool.start(worker)

    def _background_finished(self, worker: FunctionWorker) -> None:
        if worker in self.background_workers:
            self.background_workers.remove(worker)
        if not self.background_workers and self.import_worker is None:
            self.progress.hide()
        self.statusBar().showMessage("Operación finalizada", 2000)

    def _close_window(self) -> None:
        self.close()

    def _toggle_lan(self, enabled: bool) -> None:
        if enabled:
            answer = QMessageBox.warning(
                self,
                "Compartir en red local",
                "Foto Logger será accesible desde otros dispositivos de esta red WiFi. ¿Continuar?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if answer != QMessageBox.StandardButton.Yes:
                self.lan_action.blockSignals(True)
                self.lan_action.setChecked(False)
                self.lan_action.blockSignals(False)
                return
            try:
                self.lan_server.api_token = self.settings.ensure_api_token()
                self.settings.save(self.service.paths.settings)
                url = self.lan_server.start()
                self.api_credentials_action.setEnabled(True)
                QApplication.clipboard().setText(url)
                self._show_api_credentials()
            except OSError as exc:
                self.lan_action.setChecked(False)
                QMessageBox.critical(
                    self, "No se pudo compartir", f"El puerto 5000 no está disponible: {exc}"
                )
        else:
            self.lan_server.stop()
            self.api_credentials_action.setEnabled(False)

    def _show_api_credentials(self) -> None:
        if not self.lan_server.running:
            QMessageBox.information(
                self,
                "API desactivada",
                "Activa “API y acceso desde red local” en el menú Compartir.",
            )
            return
        ApiAccessDialog(
            self.lan_server.address.api_url,
            self.settings.ensure_api_token(),
            self,
        ).exec()

    def _show_help(self) -> None:
        QMessageBox.information(
            self,
            "Ayuda de Foto Logger",
            "Arrastra fotos o vídeos a la ventana, o usa ⌘O.\n"
            "Pulsa Espacio para previsualizar, ⌘F para buscar y ⌘E para exportar.",
        )

    def dragEnterEvent(self, event: Any) -> None:
        if event.mimeData().hasUrls() and any(url.isLocalFile() for url in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event: Any) -> None:
        files = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        if files:
            self.begin_import(files)
            event.acceptProposedAction()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.background_workers:
            QMessageBox.information(
                self,
                "Operación en curso",
                "Espera a que termine la exportación o el backup antes de cerrar.",
            )
            event.ignore()
            return
        if self.import_worker:
            answer = QMessageBox.question(
                self, "Cerrar Foto Logger", "Hay una importación en curso. ¿Cancelar y salir?"
            )
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self.import_worker.cancel()
            self.thread_pool.waitForDone(30_000)
        self.lan_server.stop()
        self._stop_telegram_service()
        self.settings.save(self.service.paths.settings)
        event.accept()


def _friendly_error(message: str) -> str:
    """Keep technical paths/tool output in logs instead of user dialogs."""
    compact = " ".join(str(message).split())
    if not compact:
        return "La operación no pudo completarse. Revisa los logs para más detalles."
    if len(compact) > 180 or "/Users/" in compact or "Traceback" in compact:
        return "La operación no pudo completarse. Revisa los logs para más detalles."
    return compact
