"""Złożenie aplikacji: motyw, język, okno."""
from __future__ import annotations

import sys

from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator
from PySide6.QtWidgets import QApplication

from .. import __version__
from .settings import Settings
from .style import icons, theme
from .views.main_window import MainWindow


def create_app(argv: list[str]) -> QApplication:
    app = QApplication(argv)
    app.setApplicationName("sound-matcher")
    app.setApplicationDisplayName("Sound Matcher")
    app.setApplicationVersion(__version__)
    app.setDesktopFileName("sound-matcher")
    app.setWindowIcon(icons.app_icon())
    QLocale.setDefault(QLocale(QLocale.Language.Polish))
    translator = QTranslator(app)               # standardowe przyciski i menu Qt po polsku
    if translator.load("qtbase_pl", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(translator)
    theme.install(app)
    return app


def run(argv: list[str]) -> int:
    if sys.platform == "win32":                 # własna ikona na pasku zadań zamiast ikony Pythona
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("sound-matcher.gui")
    app = create_app(argv)
    window = MainWindow(Settings())
    window.show()
    return app.exec()
