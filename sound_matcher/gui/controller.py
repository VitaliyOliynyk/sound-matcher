"""Łączy listę par, kolejkę i ustawienia. O decyzje pyta przez `Dialogs`, więc nie zna okien."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Protocol

from PySide6.QtCore import QObject, Signal

from ..batch import read_csv
from ..pipeline import JobError, Options, resolve_output
from ..tools import ToolError, find_tools
from .job import Job, State, jobs_to_run, plan
from .job_queue import JobQueue
from .pair_model import PairModel
from .settings import Settings


class Dialogs(Protocol):
    def error(self, title: str, text: str) -> None: ...

    def ask_overwrite(self, existing: list[Path], total: int) -> bool | None:
        """True: nadpisz, False: pomiń gotowe, None: nie uruchamiaj."""


class Controller(QObject):
    options_changed = Signal()

    def __init__(self, settings: Settings, dialogs: Dialogs, queue: JobQueue | None = None,
                 parent: QObject | None = None):
        super().__init__(parent)
        self.settings = settings
        self.model = PairModel(self)
        self.queue = queue or JobQueue(self)
        self.options: Options = settings.options()
        self._dialogs = dialogs
        self.queue.job_changed.connect(self.model.refresh)

    def set_options(self, options: Options) -> None:
        self.options = options
        self.settings.save_options(options)
        self.options_changed.emit()

    def ffmpeg_folder(self) -> Path | None:
        """Katalog, z którego program weźmie ffmpeg (nie zawsze ten z opcji); None, gdy go nie ma."""
        try:
            return Path(find_tools(self.options.ffmpeg_dir).ffmpeg).parent
        except ToolError:
            return None

    def add(self, *jobs: Job) -> None:
        self.model.add(list(jobs))

    def load_csv(self, path: Path) -> bool:
        try:
            rows = read_csv(path)
        except JobError as e:
            self._dialogs.error("Nie mogę wczytać listy", str(e))
            return False
        self.add(*(Job(r.source, r.target) for r in rows))
        return True

    def remove(self, jobs: list[Job]) -> None:
        jobs = [j for j in jobs if not j.active]
        self.queue.discard(jobs)
        self.model.remove(jobs)

    def start(self, analyze_only: bool = False, only: list[Job] | None = None) -> None:
        """Uruchamia pary bez wyniku albo dokładnie te z `only`."""
        if self.queue.running:
            return
        jobs = only or jobs_to_run(self.model.jobs, analyze_only)
        shared = replace(self.options, analyze_only=analyze_only)
        try:
            tasks, existing = plan(jobs, shared)
        except JobError as e:
            self._dialogs.error("Dwie pary mają ten sam plik wynikowy", str(e))
            return
        if existing:
            overwrite = self._dialogs.ask_overwrite(existing, len(tasks))
            if overwrite is None:
                return
            if overwrite:
                tasks = [(j, replace(o, overwrite=True)) for j, o in tasks]
            else:
                tasks = self._skip_existing(tasks)
        self.queue.start(tasks)

    def cancel(self) -> None:
        self.queue.cancel()

    def _skip_existing(self, tasks: list[tuple[Job, Options]]) -> list[tuple[Job, Options]]:
        left = []
        for job, opts in tasks:
            if not resolve_output(opts).exists():
                left.append((job, opts))
            elif job.state is not State.DONE:       # wynik z tej sesji zostaje na liście jako gotowy
                job.reset()
                job.state = State.SKIPPED
                self.model.refresh(job)
        return left
