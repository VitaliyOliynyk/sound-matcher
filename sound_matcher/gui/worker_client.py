"""Adapter: proces `--events json` jako obiekt Qt z sygnałami."""
from __future__ import annotations

import os
import signal
import subprocess

from PySide6.QtCore import QObject, QProcess, Qt, QTimer, Signal

from .. import protocol
from ..events import Cancelled, Failed, Finished

FINAL = (Finished, Failed, Cancelled)
CANCEL_TIMEOUT_MS = 5000


class WorkerClient(QObject):
    """Jeden proces na jedno zadanie. `finished` przychodzi dokładnie raz, zawsze po zakończeniu procesu."""

    event = Signal(object)                  # zdarzenia w trakcie pracy
    finished = Signal(object)               # Finished | Failed | Cancelled

    def __init__(self, command: list[str], parent: QObject | None = None):
        super().__init__(parent)
        self._pending = b""
        self._errors = b""
        self._final: Finished | Failed | Cancelled | None = None
        self._cancelled = False
        self._ended = False

        self._process = QProcess(self)
        self._process.setProgram(command[0])
        self._process.setArguments(command[1:])
        if os.name == "posix":              # własna grupa procesów: _kill_tree zabierze też ffmpeg
            params = QProcess.UnixProcessParameters()
            params.flags = QProcess.UnixProcessFlag.CreateNewSession
            self._process.setUnixProcessParameters(params)
        self._process.readyReadStandardOutput.connect(self._read_events)
        self._process.readyReadStandardError.connect(self._read_errors)
        # w kolejce zdarzeń: nieudany start zgłasza się jeszcze w trakcie wywołania start()
        self._process.errorOccurred.connect(self._on_error, Qt.ConnectionType.QueuedConnection)
        self._process.finished.connect(self._on_exit)

        self._timeout = QTimer(self, singleShot=True, interval=CANCEL_TIMEOUT_MS)
        self._timeout.timeout.connect(self._kill_tree)

    def start(self) -> None:
        self._process.start()

    def cancel(self) -> None:
        """Prosi o przerwanie; proces, który nie posłucha w 5 s, jest zamykany razem z potomnymi."""
        if self._cancelled or self._ended:
            return
        self._cancelled = True
        self._process.write(f"{protocol.CANCEL}\n".encode())
        self._timeout.start()

    def _read_events(self) -> None:
        *lines, self._pending = (self._pending + bytes(self._process.readAllStandardOutput())).split(b"\n")
        for line in filter(None, (raw.strip() for raw in lines)):
            try:
                event = protocol.decode(line.decode("utf-8", "replace"))
            except protocol.ProtocolError as e:
                self._errors += str(e).encode() + b"\n"
                continue
            if isinstance(event, FINAL):
                self._final = event
            elif not isinstance(event, protocol.Hello):
                self.event.emit(event)

    def _read_errors(self) -> None:
        self._errors = (self._errors + bytes(self._process.readAllStandardError()))[-4000:]

    def _on_error(self, error: QProcess.ProcessError) -> None:
        if error == QProcess.ProcessError.FailedToStart:        # tylko wtedy nie będzie sygnału finished
            self._finish(Failed(f"Nie mogę uruchomić {self._process.program()}: {self._process.errorString()}"))

    def _on_exit(self) -> None:
        self._read_events()
        self._read_errors()
        if self._final is not None:
            self._finish(self._final)
        elif self._cancelled:
            self._finish(Cancelled())
        else:
            details = self._errors.decode("utf-8", "replace").strip()
            self._finish(Failed(f"Proces zakończył się nieoczekiwanie (kod {self._process.exitCode()})."
                                + (f"\n{details}" if details else "")))

    def _finish(self, final: Finished | Failed | Cancelled) -> None:
        if not self._ended:
            self._ended = True
            self._timeout.stop()
            self.finished.emit(final)

    def _kill_tree(self) -> None:
        pid = self._process.processId()
        if not pid:
            return
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], stdin=subprocess.DEVNULL,
                           capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
        else:
            try:
                os.killpg(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        self._process.kill()                # gdyby zamknięcie drzewa się nie powiodło
