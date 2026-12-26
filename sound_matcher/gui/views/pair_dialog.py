"""Dodawanie i edycja jednej pary: pliki, ścieżki audio, nazwa wyniku."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Signal
from PySide6.QtWidgets import QComboBox, QDialog, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from ...probe import AudioStream, MediaInfo
from .. import texts
from ..job import Job
from ..media_probe import MediaProbe
from .widgets import ElidedLabel, IconLabel, PathField, button, card, label, tool_button


def guess_roles(a: Path, b: Path) -> tuple[Path, Path]:
    """(źródło dźwięku, plik z obrazem): większy plik to zwykle lepszy obraz."""
    try:
        return (a, b) if a.stat().st_size <= b.stat().st_size else (b, a)
    except OSError:
        return a, b


def track_text(s: AudioStream) -> str:
    text = f"{s.a_index + 1}. {s.language or 'język nieznany'}, {s.codec.upper()} {s.layout}"
    return text + (f", „{s.title}”" if s.title else "")


class FileCard(QWidget):
    """Plik z podpowiedzią, co w nim jest, i wyborem ścieżki audio."""

    changed = Signal()

    def __init__(self, icon: str, title: str, hint: str, example: str, track_title: str, any_track: str,
                 ffmpeg_dir, start_dir):
        super().__init__()
        self._ffmpeg_dir = ffmpeg_dir
        self._example = example
        self._wanted: int | None = None
        self.info: MediaInfo | None = None
        self.error = ""

        self.field = PathField(title, start_dir=start_dir, placeholder="Przeciągnij plik albo wybierz")
        self.details = ElidedLabel("hint")
        self.track = QComboBox()
        self._any_track = any_track
        head = QHBoxLayout()
        head.setSpacing(10)
        head.addWidget(IconLabel(icon, "accent", 22))
        head.addWidget(label(title, "section"))
        head.addWidget(label(hint, "hint"))
        head.addStretch()
        track_row = QHBoxLayout()
        track_label = label(track_title, "hint")
        track_label.setBuddy(self.track)
        track_row.addWidget(track_label)
        track_row.addWidget(self.track, 1)

        frame = card()
        body = QVBoxLayout(frame)
        body.setContentsMargins(16, 14, 16, 14)
        body.setSpacing(9)
        body.addLayout(head)
        body.addWidget(self.field)
        body.addWidget(self.details)
        body.addLayout(track_row)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(frame)

        self._probe = MediaProbe(self)
        self._probe.ready.connect(self._on_ready)
        self._probe.failed.connect(self._on_failed)
        self.field.changed.connect(self._on_path)
        self._on_path()

    def set(self, path: Path | None, track: int | None) -> None:
        """Ustawia plik; ścieżka audio zostanie wybrana, gdy będzie znana lista ścieżek."""
        self.field.set_path(path)
        self._wanted = track

    def selected_track(self) -> int | None:
        return self.track.currentData() if self.info else self._wanted

    def _on_path(self) -> None:
        self.info, self.error, self._wanted = None, "", None
        self._probe.stop()
        path = self.field.path()
        if path and path.is_file():
            self.details.set_text("Odczytuję plik…")
            self._probe.read(path, self._ffmpeg_dir())
        else:
            self.error = "Nie ma takiego pliku." if path else ""
            self.details.set_text(self.error or self._example)
        self._show_tracks()
        self.changed.emit()

    def _on_ready(self, info: MediaInfo) -> None:
        self.info = info
        wanted = self._wanted
        parts = [texts.clock(info.duration)]
        if info.video_codecs:
            parts.append(info.video_codecs[0].upper() + (f" {hdr}" if (hdr := info.hdr_description()) else ""))
        parts.append(f"ścieżki audio: {len(info.audio)}")
        parts.append(f"{texts.number(info.size / 1e9, 2)} GB" if info.size > 1e8 else f"{texts.number(info.size / 1e6)} MB")
        self.details.set_text(" · ".join(parts))
        self._show_tracks()
        self.track.setCurrentIndex(max(0, self.track.findData(wanted)))
        self.changed.emit()

    def _on_failed(self, message: str) -> None:
        self.error = message
        self.details.set_text(message)
        self.changed.emit()

    def _show_tracks(self) -> None:
        self.track.clear()
        if self._any_track:
            self.track.addItem(self._any_track, None)
        for s in self.info.audio if self.info else ():
            self.track.addItem(track_text(s), s.a_index)
        if not self.track.count():
            self.track.addItem("–", None)
        self.track.setEnabled(self.info is not None and self.track.count() > 1)


class PairDialog(QDialog):
    def __init__(self, parent: QWidget | None, ffmpeg_dir, start_dir, job: Job | None = None,
                 source: Path | None = None, target: Path | None = None):
        super().__init__(parent)
        self._job = job
        self.setWindowTitle("Edycja pary" if job else "Nowa para")
        self.source = FileCard("sound", "Źródło dźwięku", "plik, z którego bierzemy ścieżkę",
                               "Na przykład polska wersja filmu w 720p", "Ścieżka", "", ffmpeg_dir, start_dir)
        self.target = FileCard("film", "Plik z obrazem", "do niego dopasujemy dźwięk",
                               "Na przykład wydanie 2160p bez polskiej ścieżki", "Wzorzec",
                               "Automatycznie, najlepiej pasująca", ffmpeg_dir, start_dir)
        self.name = QLineEdit()
        self.swap = tool_button("swap", "Zamień pliki miejscami")
        self.message = label("", "error", wrap=True)
        self.ok = button("Zapisz" if job else "Dodaj parę", role="primary")
        self.ok.setDefault(True)
        cancel = button("Anuluj")

        name_label = label("Nazwa wyniku", "hint")
        name_label.setBuddy(self.name)
        name_row = QHBoxLayout()
        name_row.setSpacing(10)
        name_row.addWidget(name_label)
        name_row.addWidget(self.name, 1)
        swap_row = QHBoxLayout()
        swap_row.addStretch()
        swap_row.addWidget(self.swap)
        swap_row.addStretch()
        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addWidget(self.message, 1)
        buttons.addWidget(cancel)
        buttons.addWidget(self.ok)
        body = QVBoxLayout(self)
        body.setContentsMargins(18, 18, 18, 16)
        body.setSpacing(6)
        body.addWidget(self.source)
        body.addLayout(swap_row)
        body.addWidget(self.target)
        body.addSpacing(10)
        body.addLayout(name_row)
        body.addSpacing(14)
        body.addLayout(buttons)

        self.source.changed.connect(self._refresh)
        self.target.changed.connect(self._refresh)
        self.swap.clicked.connect(self._swap)
        self.ok.clicked.connect(self.accept)
        cancel.clicked.connect(self.reject)
        if job:
            source, target = job.source, job.target
            self.name.setText(job.name or "")
        self.source.set(source, job.src_track if job else None)
        self.target.set(target, job.ref_track if job else None)
        self._refresh()

    def sizeHint(self) -> QSize:
        return QSize(660, super().sizeHint().height())

    def problem(self) -> str | None:
        """Powód, dla którego pary nie można zapisać; "" gdy trzeba jeszcze coś uzupełnić."""
        s, t = self.source, self.target
        if s.error or t.error:
            return s.error or t.error
        if not s.info or not t.info:
            return ""
        if s.field.path().resolve() == t.field.path().resolve():
            return "Oba pola wskazują ten sam plik."
        if not s.info.audio:
            return "Źródło nie ma ścieżek audio."
        if not t.info.video_codecs:
            return "Plik z obrazem nie zawiera wideo."
        return None

    def apply(self) -> Job:
        """Para z okna: nowa albo ta edytowana (wtedy bez starego wyniku)."""
        job = self._job or Job(self.source.field.path(), self.target.field.path())
        job.source, job.target = self.source.field.path(), self.target.field.path()
        job.src_track = self.source.selected_track() or 0
        job.ref_track = self.target.selected_track()
        job.name = self.name.text().strip() or None
        job.reset()
        return job

    def _refresh(self) -> None:
        problem = self.problem()
        self.ok.setEnabled(problem is None)
        self.message.setText(problem or "")
        target = self.target.field.path()
        self.name.setPlaceholderText(f"{target.stem}.mkv" if target else "jak plik z obrazem, .mkv")

    def _swap(self) -> None:
        source, target = self.source.field.path(), self.target.field.path()
        self.source.set(target, None)
        self.target.set(source, None)
