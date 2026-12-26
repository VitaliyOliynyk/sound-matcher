"""Drobne, wspólne elementy interfejsu."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, QSize, Qt, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QToolButton, QWidget

from ...pipeline import MEDIA_EXT
from ..style import icons, theme

MEDIA_FILTER = f"Pliki wideo i audio ({' '.join('*' + e for e in sorted(MEDIA_EXT))});;Wszystkie pliki (*)"
CSV_FILTER = "Lista par (*.csv);;Wszystkie pliki (*)"


def label(text: str = "", role: str = "", wrap: bool = False) -> QLabel:
    w = QLabel(text)
    if role:
        w.setProperty("role", role)
    w.setWordWrap(wrap)
    return w


def card() -> QFrame:
    w = QFrame()
    w.setObjectName("card")
    return w


class ThemedIcon(QObject):
    """Trzyma ikonę w kolorze bieżącego motywu; znika razem ze swoim przyciskiem."""

    def __init__(self, owner, name: str, tone: str = "ink2"):
        super().__init__(owner)
        self._name, self._tone = name, tone
        self._paint()
        theme.manager.changed.connect(self._paint)

    def _paint(self) -> None:
        t = theme.current()
        self.parent().setIcon(icons.icon(self._name, getattr(t, self._tone), t.ink3))


class IconLabel(QLabel):
    """Sama ikona w kolorze bieżącego motywu."""

    def __init__(self, name: str, tone: str, size: int):
        super().__init__()
        self._name, self._tone, self._size = name, tone, size
        self._paint()
        theme.manager.changed.connect(self._paint)

    def _paint(self) -> None:
        self.setPixmap(icons.pixmap(self._name, getattr(theme.current(), self._tone), self._size, self.devicePixelRatioF()))


def button(text: str, icon: str = "", role: str = "", tip: str = "") -> QPushButton:
    w = QPushButton(f" {text}" if icon else text)       # spacja: Qt nie ma odstępu między ikoną a tekstem
    w.setAccessibleName(text)
    w.setToolTip(tip)
    if role:
        w.setProperty("role", role)
    if icon:
        w.setIconSize(QSize(18, 18))
        ThemedIcon(w, icon, "on_accent" if role == "primary" else "ink2")
    return w


def tool_button(icon: str, tip: str) -> QToolButton:
    w = QToolButton()
    w.setIconSize(QSize(18, 18))
    ThemedIcon(w, icon)
    w.setToolTip(tip)
    w.setAccessibleName(tip)
    return w


def dropped_paths(mime) -> list[Path]:
    return [Path(u.toLocalFile()) for u in mime.urls() if u.isLocalFile()] if mime.hasUrls() else []


class PathField(QWidget):
    """Pole ścieżki z przyciskiem wyboru; przyjmuje też upuszczony plik albo katalog."""

    changed = Signal()

    def __init__(self, title: str, directory: bool = False, placeholder: str = "", start_dir=lambda: ""):
        super().__init__()
        self._title, self._directory, self._start_dir = title, directory, start_dir
        self.edit = QLineEdit()
        self.edit.setPlaceholderText(placeholder)
        self.edit.setAccessibleName(title)
        self.edit.setClearButtonEnabled(True)
        ThemedIcon(self.edit.findChild(QAction, "_q_qlineeditclearaction"), "close")
        self.edit.setAcceptDrops(False)                 # upuszczenie obsługuje całe pole
        self.edit.textChanged.connect(self.changed)
        browse = tool_button("folder", "Wybierz katalog" if directory else "Wybierz plik")
        browse.clicked.connect(self._browse)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        row.addWidget(self.edit, 1)
        row.addWidget(browse)
        self.setFocusProxy(self.edit)
        self.setAcceptDrops(True)

    def path(self) -> Path | None:
        text = self.edit.text().strip().strip('"')
        return Path(text).expanduser() if text else None

    def set_path(self, path: Path | None) -> None:
        self.edit.setText(str(path) if path else "")        # kursor na końcu: widać nazwę pliku

    def _browse(self) -> None:
        current = self.path()
        start = str(current if current and current.exists() else self._start_dir())
        if self._directory:
            chosen = QFileDialog.getExistingDirectory(self, self._title, start)
        else:
            chosen, _ = QFileDialog.getOpenFileName(self, self._title, start, MEDIA_FILTER)
        if chosen:
            self.set_path(Path(chosen))

    def dragEnterEvent(self, event) -> None:
        paths = dropped_paths(event.mimeData())
        if len(paths) == 1 and paths[0].is_dir() == self._directory:
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        self.set_path(dropped_paths(event.mimeData())[0])
        event.acceptProposedAction()


class ElidedLabel(QLabel):
    """Jedna linia tekstu, skracana w środku, gdy brakuje miejsca."""

    def __init__(self, role: str = ""):
        super().__init__()
        self._full = ""
        if role:
            self.setProperty("role", role)

    def set_text(self, text: str) -> None:
        self._full = text
        self.setToolTip(text)
        self._fit()
        self.updateGeometry()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit()

    def _fit(self) -> None:
        self.setText(self.fontMetrics().elidedText(self._full, Qt.TextElideMode.ElideMiddle, max(0, self.width() - 2)))

    def minimumSizeHint(self) -> QSize:
        return QSize(40, self.fontMetrics().height() + 2)

    def sizeHint(self) -> QSize:
        return QSize(self.fontMetrics().horizontalAdvance(self._full) + 6, self.fontMetrics().height() + 2)
