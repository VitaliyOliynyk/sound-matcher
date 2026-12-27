"""Uruchamianie aplikacji konsolowej: polecenie."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from ..argv import to_argv  # noqa: F401

EXE = ".exe" if os.name == "nt" else ""


def worker_command() -> list[str]:
    """Zawsze program konsolowy: ffmpeg dziedziczy wtedy jego ukrytą konsolę i na Windows nic nie miga."""
    exe = Path(sys.executable)
    if getattr(sys, "frozen", False):               # paczka PyInstaller: obok okna leży program konsolowy
        return [str(exe.with_name("sound-matcher" + EXE))]
    if exe.name.lower() == "pythonw.exe":
        exe = exe.with_name("python.exe")
    return [str(exe), "-m", "sound_matcher"]
