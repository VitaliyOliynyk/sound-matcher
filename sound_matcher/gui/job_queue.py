"""Kolejka: wykonuje pary po kolei i przekłada zdarzenia procesu na stan pary."""
from __future__ import annotations

import time
from typing import Callable

from PySide6.QtCore import QObject, Signal

from ..events import Analysis, Cancelled, Event, Failed, Finished, Log, Progress, Verified
from ..pipeline import Options, part_path, resolve_output
from .job import Job, State
from .job_args import to_argv, worker_command
from .worker_client import WorkerClient

Task = tuple[Job, Options]


class JobQueue(QObject):
    job_changed = Signal(object)            # Job: zmienił się stan, postęp albo wynik
    log_added = Signal(object, str)         # Job, linia dziennika
    running_changed = Signal(bool)
    drained = Signal()                      # kolejka skończyła się sama (bez anulowania)

    def __init__(self, parent: QObject | None = None,
                 command: Callable[[Options], list[str]] | None = None):
        super().__init__(parent)
        self._command = command or (lambda o: [*worker_command(), *to_argv(o), "--events", "json"])
        self._tasks: list[Task] = []
        self._current: Task | None = None
        self._client: WorkerClient | None = None
        self._started = 0.0

    @property
    def running(self) -> bool:
        return self._current is not None

    def start(self, tasks: list[Task]) -> None:
        if self.running or not tasks:
            return
        for job, _ in tasks:
            job.reset()
            self.job_changed.emit(job)
        self._tasks = list(tasks)
        self._next()
        self.running_changed.emit(True)

    def is_waiting(self, job: Job) -> bool:
        """Para ma już ustalone opcje i czeka na swoją kolej."""
        return any(j is job for j, _ in self._tasks)

    def discard(self, jobs: list[Job]) -> None:
        """Czekające pary, które już się nie uruchomią (np. usunięte z listy)."""
        self._tasks = [(j, o) for j, o in self._tasks if j not in jobs]

    def cancel(self) -> None:
        """Przerywa bieżącą parę; pozostałe wracają do oczekujących."""
        self._tasks.clear()
        if self._current:
            job = self._current[0]
            job.state = State.CANCELLING
            self.job_changed.emit(job)
            self._client.cancel()

    def _next(self) -> None:
        job, opts = self._current = self._tasks.pop(0)
        job.state = State.RUNNING
        self._started = time.monotonic()
        self._client = WorkerClient(self._command(opts), self)
        self._client.event.connect(self._on_event)
        self._client.finished.connect(self._on_finished)
        self.job_changed.emit(job)
        self._client.start()

    def _on_event(self, event: Event) -> None:
        job = self._current[0]
        match event:
            case Log(text):
                lines = text.splitlines() or [""]
                job.log += lines
                for line in lines:
                    self.log_added.emit(job, line)
                return
            case Progress(stage, fraction):
                job.stage, job.fraction = stage, fraction
            case Analysis():
                job.analysis = event
            case Verified():
                job.verified = event
        self.job_changed.emit(job)

    def _on_finished(self, final: Finished | Failed | Cancelled) -> None:
        job, opts = self._current
        job.seconds = time.monotonic() - self._started
        job.stage = job.fraction = None
        match final:
            case Finished():
                job.state, job.result = State.DONE, final
            case Failed(message):
                job.state, job.message = State.FAILED, message
            case Cancelled():
                job.state = State.CANCELLED
                if not opts.analyze_only:           # zostaje tylko po procesie zamkniętym siłą
                    _remove(part_path(resolve_output(opts)))
        self._client.deleteLater()
        self._client = self._current = None
        self.job_changed.emit(job)
        if self._tasks:
            self._next()
            return
        self.running_changed.emit(False)
        if not isinstance(final, Cancelled):
            self.drained.emit()


def _remove(path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass
