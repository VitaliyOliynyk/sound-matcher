"""Sound Matcher: dopasowanie ścieżki dźwiękowej do obrazu z innego pliku."""
from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("sound-matcher")
except PackageNotFoundError:        # uruchomienie z katalogu źródeł bez instalacji
    __version__ = "0+unknown"
