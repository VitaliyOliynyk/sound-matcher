"""Start okna: polecenie `sound-matcher-gui` albo `python -m sound_matcher.gui`."""
import sys

MISSING = "Okno programu wymaga dodatku „gui” (PySide6). Instalacja z katalogu programu: uv tool install \".[gui]\""


def main() -> int:
    try:
        import PySide6  # noqa: F401
    except ImportError:
        if sys.platform == "win32":             # program okienkowy nie ma konsoli, w której widać by było błąd
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, MISSING, "Sound Matcher", 0x10)
        else:
            print(MISSING, file=sys.stderr)
        return 1
    from .app import run
    return run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
