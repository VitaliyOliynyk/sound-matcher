"""Para plików na liście: ustawienia, stan i wynik. Bez Qt."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import Enum, auto
from pathlib import Path

from ..batch import duplicate_paths, needs_review
from ..events import Analysis, Finished, Stage, Verified
from ..pipeline import JobError, Options, resolve_output


class State(Enum):
    WAITING = auto()
    RUNNING = auto()
    CANCELLING = auto()
    DONE = auto()
    SKIPPED = auto()
    FAILED = auto()
    CANCELLED = auto()


ACTIVE = {State.RUNNING, State.CANCELLING}


@dataclass(eq=False)
class Job:
    source: Path
    target: Path
    src_track: int = 0
    ref_track: int | None = None
    name: str | None = None

    state: State = State.WAITING
    stage: Stage | None = None
    fraction: float | None = None
    analysis: Analysis | None = None
    verified: Verified | None = None
    result: Finished | None = None
    message: str = ""
    seconds: float = 0.0
    log: list[str] = field(default_factory=list)

    @property
    def active(self) -> bool:
        return self.state in ACTIVE

    @property
    def suspicious(self) -> bool:
        """Gotowe, ale do ręcznego sprawdzenia."""
        return (self.state is State.DONE and self.analysis is not None
                and needs_review(self.analysis.pieces, self.verified.p95_ms if self.verified else None))

    def reset(self) -> None:
        """Czyści wynik poprzedniego przebiegu; ustawienia pary zostają."""
        self.state, self.stage, self.fraction = State.WAITING, None, None
        self.analysis = self.verified = self.result = None
        self.message, self.seconds, self.log = "", 0.0, []

    def needs_run(self, analyze_only: bool) -> bool:
        if self.state is not State.DONE:
            return True
        return not analyze_only and self.result is not None and self.result.mode == "analysis"

    def options(self, shared: Options) -> Options:
        """Opcje wspólne listy uzupełnione o ustawienia tej pary."""
        return replace(shared, source=self.source, target=self.target, src_track=self.src_track,
                       ref_track=self.ref_track, name=self.name,
                       out_dir=shared.out_dir or self.target.parent / "out")


def jobs_to_run(jobs: list[Job], analyze_only: bool) -> list[Job]:
    """Pary bez wyniku; gdy wszystkie są gotowe, ponownie cała lista."""
    return [j for j in jobs if j.needs_run(analyze_only)] or list(jobs)


def plan(jobs: list[Job], shared: Options) -> tuple[list[tuple[Job, Options]], list[Path]]:
    """Zwraca zadania z pełnymi opcjami i listę wyników, które już istnieją."""
    tasks = [(j, j.options(shared)) for j in jobs]
    if shared.analyze_only:
        return tasks, []
    outs = [resolve_output(o) for _, o in tasks]
    if dup := duplicate_paths(outs):
        raise JobError("Te pary zapisałyby ten sam plik wynikowy:\n"
                       + "\n".join(f"• {jobs[i].source.name} i {jobs[k].source.name} → {outs[k]}" for i, k in dup)
                       + "\n\nZmień nazwę wyniku jednej z nich (dwuklik na parze).")
    return tasks, [o for o in outs if o.exists()]
