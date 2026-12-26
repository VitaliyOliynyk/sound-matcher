"""Kolory i arkusz stylów. Motyw (jasny/ciemny) idzie za ustawieniem systemu."""
from __future__ import annotations

from dataclasses import dataclass
from string import Template

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QStyleFactory

from . import icons


@dataclass(frozen=True)
class Theme:
    dark: bool
    plane: str              # tło okna
    surface: str            # panele, pola, lista
    raised: str             # nagłówki, przyciski pod kursorem
    line: str               # cienkie linie podziału
    border: str             # obramowanie pól i przycisków
    ink: str                # tekst
    ink2: str               # tekst pomocniczy
    ink3: str               # tekst nieaktywny, podpowiedzi
    accent: str             # dźwięk ze źródła, wybór
    button: str             # główny przycisk (biały tekst wymaga ciemniejszego tonu)
    button_hover: str
    accent_wash: str        # zaznaczony wiersz
    gap: str                # luka wypełniona oryginałem
    good: str
    warning: str
    critical: str
    on_accent: str = "#ffffff"


LIGHT = Theme(dark=False, plane="#f4f5f7", surface="#ffffff", raised="#eef0f3", line="#e3e5e9", border="#cdd1d8",
              ink="#191b1f", ink2="#5d636d", ink3="#8a909b", accent="#2370cd", button="#2370cd", button_hover="#1b64be",
              accent_wash="#e6f0fc", gap="#a4abb6", good="#00870f", warning="#b26a00", critical="#c92f30")
DARK = Theme(dark=True, plane="#121316", surface="#1b1d21", raised="#272a30", line="#2b2e34", border="#3e434c",
             ink="#eceef1", ink2="#a3a9b4", ink3="#737a86", accent="#338ced", button="#2370cd", button_hover="#257de0",
             accent_wash="#1d3047", gap="#666d79", good="#53c556", warning="#f0ab2e", critical="#f0686a",
             on_accent="#ffffff")

_QSS = Template("""
* { outline: 0; }
QWidget { color: $ink; }
QMainWindow, QDialog, #plane { background: $plane; }
QToolTip { background: $raised; color: $ink; border: 1px solid $border; padding: 5px 7px; }

#card { background: $surface; border: 1px solid $line; border-radius: 10px; }
#footer { border-top: 1px solid $line; color: $ink2; padding: 7px 13px 8px 13px; }
#header { background: $surface; border-bottom: 1px solid $line; }
#sidebar { background: $surface; border-left: 1px solid $line; }
#sidebar QScrollArea, #sidebar QScrollArea > QWidget > QWidget { background: $surface; }
QScrollArea { border: 0; }

QLabel[role="title"] { font-size: 13pt; font-weight: 600; }
QLabel[role="section"] { font-weight: 600; }
QLabel[role="hint"], QLabel[role="caption"] { color: $ink2; }
QLabel[role="caption"] { font-size: 8.5pt; }
QLabel[role="value"] { font-size: 12pt; font-weight: 600; }
QLabel[role="error"] { color: $critical; }
QLabel:disabled { color: $ink3; }

QPushButton { background: $surface; border: 1px solid $border; border-radius: 6px; padding: 6px 14px; min-height: 18px; }
QPushButton:hover { background: $raised; }
QPushButton:pressed { background: $line; }
QPushButton:focus { border-color: $accent; }
QPushButton:disabled { color: $ink3; border-color: $line; background: transparent; }
QPushButton[role="primary"] { background: $button; border-color: $button; color: $on_accent; font-weight: 600; }
QPushButton[role="primary"]:hover { background: $button_hover; border-color: $button_hover; }
QPushButton[role="primary"]:focus { border-color: $ink; }
QPushButton[role="primary"]:disabled { background: $raised; border-color: $raised; color: $ink3; }
QPushButton[role="quiet"], QToolButton { background: transparent; border: 1px solid transparent; border-radius: 6px; padding: 5px 8px; }
QPushButton[role="quiet"]:hover, QToolButton:hover { background: $raised; }
QPushButton[role="quiet"]:focus, QToolButton:focus { border-color: $accent; }
QToolButton[role="section"] { font-weight: 600; padding: 5px 4px; text-align: left; }

QLineEdit, QComboBox, QDoubleSpinBox {
    background: $surface; border: 1px solid $border; border-radius: 6px; padding: 5px 8px; min-height: 18px;
    selection-background-color: $accent; selection-color: $on_accent; }
QLineEdit:hover, QComboBox:hover, QDoubleSpinBox:hover { border-color: $ink3; }
QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus { border-color: $accent; }
QLineEdit:disabled, QComboBox:disabled, QDoubleSpinBox:disabled { color: $ink3; background: $plane; }
QComboBox::drop-down { border: 0; width: 24px; }
QComboBox::down-arrow { image: url("$chevron"); width: 12px; height: 12px; }
QComboBox QAbstractItemView { background: $surface; border: 1px solid $border; padding: 4px; outline: 0;
    selection-background-color: $accent_wash; selection-color: $ink; }
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button { width: 0; border: 0; }

QCheckBox { spacing: 8px; padding: 3px 0; }
QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid $border; border-radius: 4px; background: $surface; }
QCheckBox::indicator:hover, QCheckBox::indicator:focus { border-color: $accent; }
QCheckBox::indicator:checked { background: $accent; border-color: $accent; image: url("$check"); }

QTableView { background: $surface; border: 0; gridline-color: $line; alternate-background-color: $surface;
    selection-background-color: $accent_wash; selection-color: $ink; }
QTableView::item { padding: 0 10px; border: 0; }
QHeaderView { background: $surface; }
QHeaderView::section { background: $surface; color: $ink2; border: 0; border-bottom: 1px solid $line;
    padding: 6px 12px; font-size: 8.5pt; }
#pieces QHeaderView::section { padding: 6px 9px; }
#pieces::item { padding: 0 6px; }
QTableCornerButton::section { background: $surface; border: 0; }

QTabWidget::pane { border: 0; border-top: 1px solid $line; }
QTabBar { qproperty-drawBase: 0; }
QTabBar::tab { background: transparent; color: $ink2; padding: 8px 2px; margin-right: 18px; border-bottom: 2px solid transparent; }
QTabBar::tab:hover { color: $ink; }
QTabBar::tab:selected { color: $ink; border-bottom-color: $accent; }
QTabBar::tab:focus { color: $accent; }

QPlainTextEdit { background: $surface; border: 0; selection-background-color: $accent; selection-color: $on_accent; }
QSplitter::handle { background: transparent; }
QMenu { background: $surface; border: 1px solid $border; padding: 4px; }
QMenu::item { padding: 6px 24px 6px 12px; border-radius: 4px; }
QMenu::item:selected { background: $accent_wash; }
QMenu::item:disabled { color: $ink3; }
QMenu::separator { height: 1px; background: $line; margin: 4px 6px; }

QScrollBar { background: transparent; border: 0; }
QScrollBar:vertical { width: 12px; }
QScrollBar:horizontal { height: 12px; }
QScrollBar::handle { background: $border; border-radius: 4px; margin: 2px; }
QScrollBar::handle:vertical { min-height: 28px; }
QScrollBar::handle:horizontal { min-width: 28px; }
QScrollBar::handle:hover { background: $ink3; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
""")


class _Manager(QObject):
    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.theme = LIGHT


manager = _Manager()


def current() -> Theme:
    return manager.theme


def color(value: str, alpha: float = 1.0) -> QColor:
    c = QColor(value)
    c.setAlphaF(alpha)
    return c


def install(app: QApplication) -> None:
    """Ustawia motyw systemu i pilnuje jego zmian."""
    app.setStyle(QStyleFactory.create("Fusion"))
    font = app.font()
    if font.pointSizeF() < 9.5:
        font.setPointSizeF(9.5)
        app.setFont(font)
    hints = app.styleHints()
    hints.colorSchemeChanged.connect(lambda scheme: apply(app, scheme == Qt.ColorScheme.Dark))
    apply(app, hints.colorScheme() == Qt.ColorScheme.Dark)


def apply(app: QApplication, dark: bool) -> None:
    t = manager.theme = DARK if dark else LIGHT
    app.setPalette(_palette(t))
    tokens = {name: getattr(t, name) for name in t.__dataclass_fields__ if name != "dark"}
    app.setStyleSheet(_QSS.substitute(tokens, chevron=icons.file("chevron", t.ink2),
                                      check=icons.file("check_bold", t.on_accent)))
    manager.changed.emit()


def _palette(t: Theme) -> QPalette:
    p = QPalette()
    role = QPalette.ColorRole
    for r, c in ((role.Window, t.plane), (role.Base, t.surface), (role.AlternateBase, t.raised),
                 (role.Button, t.surface), (role.ToolTipBase, t.raised), (role.WindowText, t.ink),
                 (role.Text, t.ink), (role.ButtonText, t.ink), (role.ToolTipText, t.ink),
                 (role.PlaceholderText, t.ink3), (role.Highlight, t.accent), (role.HighlightedText, t.on_accent),
                 (role.Link, t.accent), (role.Mid, t.line), (role.Dark, t.border), (role.Light, t.raised)):
        p.setColor(r, QColor(c))
    for r in (role.WindowText, role.Text, role.ButtonText):
        p.setColor(QPalette.ColorGroup.Disabled, r, QColor(t.ink3))
    return p
