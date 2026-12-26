"""Testy okna. Bez dodatku „gui” (PySide6, pytest-qt) są pomijane."""
import os
import sys
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings  # noqa: E402

from sound_matcher.gui.controller import Controller  # noqa: E402
from sound_matcher.gui.job_queue import JobQueue  # noqa: E402
from sound_matcher.gui.settings import Settings  # noqa: E402

FAKE_WORKER = Path(__file__).with_name("fake_worker.py")


class FakeDialogs:
    """Zapisuje pytania i odpowiada tak, jak ustawi test."""

    def __init__(self):
        self.errors: list[str] = []
        self.asked: list[list[Path]] = []
        self.overwrite: bool | None = None

    def error(self, title, text):
        self.errors.append(f"{title}: {text}")

    def ask_overwrite(self, existing, total):
        self.asked.append(existing)
        return self.overwrite


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(QSettings(str(tmp_path / "ustawienia.ini"), QSettings.Format.IniFormat))


@pytest.fixture
def dialogs() -> FakeDialogs:
    return FakeDialogs()


@pytest.fixture
def queue(qtbot) -> JobQueue:
    """Kolejka z udawanym procesem: scenariusz to początek nazwy pliku źródłowego."""
    q = JobQueue(command=lambda o: [sys.executable, str(FAKE_WORKER), o.source.stem.split("-")[0], str(o.target),
                                    str(int(o.overwrite)), str(int(o.analyze_only))])
    yield q
    if q.running:
        with qtbot.waitSignal(q.running_changed, timeout=15000):
            q.cancel()


@pytest.fixture
def controller(settings, dialogs, queue) -> Controller:
    return Controller(settings, dialogs, queue)
