from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DesktopPalette:
    paper: str
    paper_tint: str
    paper_deep: str
    card: str
    ink: str
    ink_soft: str
    ink_mute: str
    ink_faint: str
    line: str
    line_strong: str
    accent: str
    accent_ink: str
    accent_soft: str
    accent_fg: str
    danger: str


LIGHT = DesktopPalette(
    paper="#faf5ed",
    paper_tint="#f6efe5",
    paper_deep="#f0e6db",
    card="#fefbf6",
    ink="#201914",
    ink_soft="#4e4640",
    ink_mute="#7a736e",
    ink_faint="#afaaa4",
    line="#d6d0c9",
    line_strong="#beb6ae",
    accent="#ba5c2d",
    accent_ink="#852c00",
    accent_soft="#fcdecd",
    accent_fg="#ffffff",
    danger="#a43c2f",
)

DARK = DesktopPalette(
    paper="#211d1a",
    paper_tint="#29231f",
    paper_deep="#332b26",
    card="#302925",
    ink="#f2eee7",
    ink_soft="#d0c8be",
    ink_mute="#9f968d",
    ink_faint="#6f665f",
    line="#493e37",
    line_strong="#62544a",
    accent="#e48b5c",
    accent_ink="#f4aa7b",
    accent_soft="#5b3327",
    accent_fg="#211d1a",
    danger="#ef8b7c",
)


def palette_for(theme: str) -> DesktopPalette:
    return DARK if theme == "dark" else LIGHT


def desktop_stylesheet(theme: str) -> str:
    p = palette_for(theme)
    return f"""
    QWidget {{
        color: {p.ink};
        font-family: "Helvetica Neue", Arial;
        font-size: 14px;
    }}
    QMainWindow, QWidget#contentRoot, QWidget#pageContent, QScrollArea#pageScroll,
    QScrollArea#pageScroll > QWidget > QWidget, QDialog {{ background: {p.paper}; }}
    QFrame#topbar {{
        background: {p.paper};
        border: none;
        border-bottom: 1px solid {p.line};
    }}
    QLabel#brandMark {{
        min-width: 14px; max-width: 14px;
        min-height: 14px; max-height: 14px;
        background: {p.accent};
        border: 2px solid {p.paper};
        border-radius: 3px;
        outline: 1px solid {p.accent};
    }}
    QLabel#brandName {{
        color: {p.ink};
        font-family: Georgia;
        font-size: 22px;
    }}
    QLabel#brandVersion, QLabel#clockLabel, QLabel#eyebrow,
    QLabel#filterLabel, QLabel#sortLabel, QLabel#metaLabel {{
        color: {p.ink_mute};
        font-family: Menlo, monospace;
        font-size: 11px;
    }}
    QLabel#brandVersion, QLabel#eyebrow, QLabel#filterLabel {{
        letter-spacing: 1px;
    }}
    QPushButton#navButton {{
        min-height: 36px;
        padding: 0 14px;
        border: 1px solid transparent;
        border-radius: 18px;
        background: transparent;
        color: {p.ink_soft};
        font-size: 13px;
    }}
    QPushButton#navButton:hover {{ background: {p.paper_tint}; color: {p.ink}; }}
    QPushButton#navButton:focus {{ border-color: {p.accent}; }}
    QPushButton#navButton:checked {{
        background: {p.paper_deep};
        border-color: {p.line};
        color: {p.ink};
    }}
    QPushButton#themeButton {{
        min-width: 36px; max-width: 36px;
        min-height: 36px; max-height: 36px;
        border: 1px solid {p.line};
        border-radius: 18px;
        background: {p.card};
        color: {p.ink_soft};
        font-size: 16px;
    }}
    QPushButton#themeButton:hover {{ background: {p.paper_tint}; color: {p.ink}; }}
    QLabel#pageTitle {{
        color: {p.ink};
        font-family: Georgia;
        font-size: 48px;
        font-weight: 700;
    }}
    QLabel#pageSubtitle {{ color: {p.ink_mute}; font-size: 14px; }}
    QPushButton#accentButton, QPushButton#importButton {{
        min-height: 40px;
        padding: 0 17px;
        border: none;
        border-radius: 10px;
        background: {p.accent};
        color: {p.accent_fg};
        font-weight: 600;
    }}
    QPushButton#accentButton:hover, QPushButton#importButton:hover {{ background: {p.accent_ink}; }}
    QPushButton#accentButton:disabled, QPushButton#importButton:disabled {{
        background: {p.line_strong}; color: {p.paper_tint};
    }}
    QFrame#filterBar, QFrame#surfaceCard {{
        background: {p.card};
        border: 1px solid {p.line};
        border-radius: 13px;
    }}
    QPushButton#filterChip {{
        min-height: 30px;
        padding: 0 11px;
        border: 1px solid transparent;
        border-radius: 15px;
        background: transparent;
        color: {p.ink_soft};
        font-size: 12px;
    }}
    QPushButton#filterChip:hover {{ background: {p.paper_tint}; color: {p.ink}; }}
    QPushButton#filterChip:focus {{ border-color: {p.accent}; }}
    QPushButton#filterChip:checked {{ background: {p.ink}; color: {p.paper}; }}
    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
        min-height: 36px;
        padding: 0 10px;
        border: 1px solid {p.line};
        border-radius: 8px;
        background: {p.card};
        color: {p.ink};
        selection-background-color: {p.accent};
        selection-color: {p.accent_fg};
    }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
        border-color: {p.accent};
    }}
    QComboBox::drop-down {{ border: 0; width: 24px; }}
    QFrame#emptyState {{
        background: {p.paper_tint};
        border: 1px dashed {p.line_strong};
        border-radius: 14px;
    }}
    QWidget#uploadPage {{ background: {p.paper}; }}
    QLabel#uploadStep {{
        min-height: 28px;
        padding: 0 12px;
        border: 1px solid {p.line};
        border-radius: 14px;
        background: {p.card};
        color: {p.ink_mute};
        font-family: Menlo, monospace;
        font-size: 11px;
    }}
    QLabel#uploadStep[active="true"] {{
        background: {p.ink};
        border-color: {p.ink};
        color: {p.paper};
    }}
    QFrame#stepLine {{ background: {p.line}; border: 0; max-height: 1px; }}
    QLabel#uploadTitle {{
        color: {p.ink};
        font-family: Georgia;
        font-size: 48px;
        font-weight: 700;
    }}
    QFrame#uploadDropZone {{
        background: {p.paper_tint};
        border: 2px dashed {p.line_strong};
        border-radius: 18px;
    }}
    QFrame#uploadDropZone:hover, QFrame#uploadDropZone[dragActive="true"] {{
        background: {p.accent_soft};
        border-color: {p.accent};
    }}
    QFrame#uploadDropZone:focus {{ border-color: {p.accent}; }}
    QLabel#dropZoneIcon {{
        min-width: 54px; max-width: 54px;
        min-height: 54px; max-height: 54px;
        border: 1px solid {p.line};
        border-radius: 14px;
        background: {p.card};
        color: {p.accent_ink};
        font-size: 25px;
    }}
    QLabel#dropZoneTitle {{ color: {p.ink}; font-family: Georgia; font-size: 25px; }}
    QLabel#dropZoneCopy {{ color: {p.ink_mute}; font-size: 13px; }}
    QLabel#dropZoneFormats {{
        color: {p.ink_mute};
        font-family: Menlo, monospace;
        font-size: 10px;
        letter-spacing: 1px;
    }}
    QTableWidget#uploadQueue {{
        background: {p.card};
        alternate-background-color: {p.paper_tint};
        border: 1px solid {p.line};
        border-radius: 11px;
        gridline-color: {p.line};
        selection-background-color: {p.accent_soft};
        selection-color: {p.ink};
    }}
    QLabel#uploadHint {{ color: {p.ink_mute}; font-size: 13px; }}
    QLabel#emptyTitle, QLabel#cardTitle {{
        color: {p.ink};
        font-family: Georgia;
        font-size: 22px;
    }}
    QLabel#emptyTitle {{ font-size: 28px; }}
    QLabel#emptySubtitle, QLabel#cardSubtitle {{ color: {p.ink_mute}; font-size: 13px; }}
    QLabel#summaryValue {{
        color: {p.ink};
        font-family: Menlo, monospace;
        font-size: 12px;
    }}
    QFrame#summaryDivider {{ background: {p.line}; border: 0; max-height: 1px; }}
    QListView#galleryView {{
        border: none;
        background: transparent;
        outline: none;
        padding: 0;
    }}
    QScrollArea#sidebarScroll, QWidget#sidebarContent,
    QScrollArea#sidebarScroll > QWidget > QWidget {{ background: transparent; }}
    QListView#galleryView::item {{ background: transparent; border: none; }}
    QTextEdit, QTableWidget, QListWidget, QTabWidget::pane {{
        background: {p.card};
        color: {p.ink};
        border: 1px solid {p.line};
        border-radius: 9px;
        selection-background-color: {p.accent};
        selection-color: {p.accent_fg};
    }}
    QHeaderView::section {{
        background: {p.paper_tint};
        color: {p.ink_soft};
        border: 0;
        border-bottom: 1px solid {p.line};
        padding: 8px;
        font-family: Menlo, monospace;
        font-size: 11px;
    }}
    QPushButton {{
        min-height: 34px;
        padding: 0 12px;
        border: 1px solid {p.line_strong};
        border-radius: 8px;
        background: {p.card};
        color: {p.ink};
    }}
    QPushButton:hover {{ background: {p.paper_tint}; }}
    QPushButton:focus {{ border-color: {p.accent}; }}
    QPushButton:pressed {{ background: {p.paper_deep}; }}
    QPushButton:disabled {{ color: {p.ink_faint}; border-color: {p.line}; }}
    QTabBar::tab {{
        padding: 8px 13px;
        background: transparent;
        color: {p.ink_mute};
        border: 0;
        border-bottom: 2px solid transparent;
    }}
    QTabBar::tab:selected {{ color: {p.ink}; border-bottom-color: {p.accent}; }}
    QProgressBar {{
        border: 1px solid {p.line};
        border-radius: 5px;
        background: {p.paper_deep};
        text-align: center;
    }}
    QProgressBar::chunk {{ background: {p.accent}; border-radius: 4px; }}
    QScrollBar:vertical {{
        width: 10px; margin: 2px; border: 0; background: transparent;
    }}
    QScrollBar::handle:vertical {{
        min-height: 32px; border-radius: 3px; background: {p.line_strong};
    }}
    QScrollBar::handle:vertical:hover {{ background: {p.ink_mute}; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; border: 0; }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
    QScrollBar:horizontal {{
        height: 10px; margin: 2px; border: 0; background: transparent;
    }}
    QScrollBar::handle:horizontal {{
        min-width: 32px; border-radius: 3px; background: {p.line_strong};
    }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; border: 0; }}
    QStatusBar {{ background: {p.paper}; color: {p.ink_mute}; border-top: 1px solid {p.line}; }}
    QDockWidget {{ color: {p.ink}; }}
    QMenu {{ background: {p.card}; color: {p.ink}; border: 1px solid {p.line}; padding: 6px; }}
    QMenu::item {{ padding: 6px 24px 6px 10px; border-radius: 5px; }}
    QMenu::item:selected {{ background: {p.accent_soft}; color: {p.accent_ink}; }}
    QCalendarWidget QWidget#qt_calendar_navigationbar {{ background: {p.card}; }}
    QCalendarWidget QToolButton {{
        border: 1px solid transparent; background: transparent; color: {p.ink};
        font-family: Georgia; font-size: 17px;
    }}
    QCalendarWidget QToolButton#qt_calendar_prevmonth,
    QCalendarWidget QToolButton#qt_calendar_nextmonth {{
        min-width: 34px; max-width: 34px;
        min-height: 34px; max-height: 34px;
        padding: 0; border-radius: 17px;
    }}
    QCalendarWidget QToolButton#qt_calendar_prevmonth:hover,
    QCalendarWidget QToolButton#qt_calendar_nextmonth:hover {{ background: {p.paper_tint}; }}
    QCalendarWidget QToolButton#qt_calendar_prevmonth:pressed,
    QCalendarWidget QToolButton#qt_calendar_nextmonth:pressed {{ background: {p.paper_deep}; }}
    QCalendarWidget QToolButton#qt_calendar_prevmonth:focus,
    QCalendarWidget QToolButton#qt_calendar_nextmonth:focus {{ border-color: {p.accent}; }}
    QCalendarWidget QToolButton::menu-indicator {{ image: none; width: 0; height: 0; }}
    QCalendarWidget QAbstractItemView {{
        background: {p.card}; color: {p.ink_soft}; border: 0;
        selection-background-color: {p.ink}; selection-color: {p.paper};
        font-family: Menlo, monospace; font-size: 11px;
    }}
    """
