"""Metadane pliku z ffprobe w tle (QProcess, bez wątków)."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, QProcess, Signal

from ..probe import MediaInfo, parse_probe, probe_command
from ..tools import ToolError, find_tools


class MediaProbe(QObject):
    """Odczytuje jeden plik naraz; nowe `read` unieważnia poprzednie."""

    ready = Signal(object)                  # MediaInfo
    failed = Signal(str)

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._process: QProcess | None = None

    def read(self, path: Path, ffmpeg_dir: str | None) -> None:
        self.stop()
        try:
            command = probe_command(find_tools(ffmpeg_dir), path)
        except ToolError:
            self.failed.emit("Nie znaleziono ffprobe. Wskaż katalog ffmpeg w opcjach programu.")
            return
        process = self._process = QProcess(self)
        process.setProgram(command[0])
        process.setArguments(command[1:])
        process.finished.connect(lambda code, _status: self._on_exit(process, path, code))
        process.errorOccurred.connect(lambda e: self._on_error(process, e))
        process.start()

    def stop(self) -> None:
        process, self._process = self._process, None
        if process:
            process.kill()
            process.deleteLater()

    def _on_error(self, process: QProcess, error: QProcess.ProcessError) -> None:
        if process is self._process and error == QProcess.ProcessError.FailedToStart:
            self._process = None
            self.failed.emit("Nie mogę uruchomić ffprobe.")

    def _on_exit(self, process: QProcess, path: Path, code: int) -> None:
        if process is not self._process:
            return
        self._process = None
        process.deleteLater()
        if code != 0:
            self.failed.emit("To nie jest plik, który umie odczytać ffmpeg.")
            return
        try:
            info: MediaInfo = parse_probe(path, bytes(process.readAllStandardOutput()))
        except ValueError:
            self.failed.emit("Nie rozumiem metadanych tego pliku.")
            return
        self.ready.emit(info)
