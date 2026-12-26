"""Tryb `--events json`: jedno zadanie, którego przebieg czyta inny program (np. GUI).

stdout: wyłącznie linie z `protocol.py`. stdin: linia `cancel` przerywa zadanie; zamknięcie potoku też,
bo oznacza, że program nadrzędny zniknął.
"""
from __future__ import annotations

import os
import stat
import sys
import threading
import traceback
from contextlib import redirect_stdout
from typing import TextIO

from . import __version__, protocol
from .align import AlignError
from .events import Cancelled, Event, Failed, Finished, JobCancelled, Log
from .pipeline import JobError, Options, run_job
from .tools import ToolError


class EventWriter:
    """Słuchacz zapisujący zdarzenia do strumienia; po ustawieniu `cancelled` przerywa zadanie."""

    def __init__(self, stream: TextIO, cancelled: threading.Event):
        self._stream = stream
        self._cancelled = cancelled

    def __call__(self, event: Event) -> None:
        if self._cancelled.is_set():
            raise JobCancelled
        try:
            self.write(event)
        except OSError:                     # odbiorca zamknął potok: nie ma dla kogo pracować
            raise JobCancelled from None

    def log(self, text: str) -> None:
        self(Log(text))

    def write(self, event: Event | protocol.Hello) -> None:
        self._stream.write(protocol.encode(event) + "\n")
        self._stream.flush()

    def write_last(self, event: Event) -> None:
        """Zdarzenie końcowe: idzie także po anulowaniu, a brak odbiorcy już nic nie zmienia."""
        try:
            self.write(event)
        except OSError:
            pass


def _watch_stdin(cancelled: threading.Event, fd: int = 0) -> None:
    # os.read zamiast sys.stdin: wątek zablokowany na buforze sys.stdin wywraca zamykanie interpretera
    pending = b""
    try:
        # /dev/null albo terminal mają EOF, który nic nie mówi o programie nadrzędnym
        mode = os.fstat(fd).st_mode
        eof_cancels = stat.S_ISFIFO(mode) or stat.S_ISSOCK(mode)
        while chunk := os.read(fd, 1024):
            *lines, pending = (pending + chunk).split(b"\n")
            if any(line.strip() == protocol.CANCEL.encode() for line in lines):
                cancelled.set()
                return
    except OSError:                         # brak stdin
        return
    if eof_cancels:
        cancelled.set()


def run_events(opts: Options) -> int:
    """Wykonuje zadanie, zgłaszając przebieg na stdout. Kody wyjścia jak w zwykłym trybie."""
    cancelled = threading.Event()
    threading.Thread(target=_watch_stdin, args=(cancelled,), daemon=True).start()
    writer = EventWriter(sys.stdout, cancelled)
    with redirect_stdout(sys.stderr):       # przypadkowy print nie może zepsuć strumienia zdarzeń
        try:
            writer.write(protocol.Hello(protocol.PROTOCOL, __version__))
            res = run_job(opts, log=writer.log, emit=writer)
        except KeyboardInterrupt:           # także JobCancelled
            writer.write_last(Cancelled())
            return 130
        except (JobError, AlignError, ToolError, OSError) as e:
            writer.write_last(Failed(str(e)))
            return 1
        except Exception as e:
            writer.write_last(Log(traceback.format_exc()))
            writer.write_last(Failed(f"Nieoczekiwany błąd: {e!r}"))
            return 1
        writer.write_last(Finished(res.mode, str(res.output.resolve()) if res.output else None))
        return 0
