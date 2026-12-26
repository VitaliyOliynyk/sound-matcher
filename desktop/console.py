"""Program konsolowy w paczce PyInstaller; okno uruchamia go jako proces roboczy."""
import sys

from sound_matcher.cli import main

sys.exit(main())
