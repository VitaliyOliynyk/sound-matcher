"""Teksty i formaty liczb używane w kilku widokach."""
from __future__ import annotations

from ..batch import plural
from ..events import Analysis, PieceInfo, Stage
from .job import Job, State

STAGE_TEXT = {
    Stage.PROBE: "Odczyt plików",
    Stage.DECODE_SOURCE: "Dekodowanie dźwięku",
    Stage.DECODE_TARGET: "Dekodowanie wzorca",
    Stage.SCAN: "Szukanie prędkości",
    Stage.MATCH: "Dopasowanie",
    Stage.MUX: "Zapis pliku",
    Stage.VERIFY: "Pomiar synchronizacji",
}
MODE_TEXT = {
    "shortcut": "Połączono bez analizy",
    "copy": "Dźwięk skopiowany",
    "encode": "Dźwięk zakodowany",
    "analysis": "Sama analiza",
}


def number(value: float, digits: int = 1, sign: bool = False) -> str:
    return f"{value:{'+' if sign else ''}.{digits}f}".replace("-", "−").replace(".", ",")


def clock(seconds: float, tenths: bool = False) -> str:
    """1:02:03 albo 2:03; na życzenie z dziesiątymi sekundy."""
    total = int(seconds * 10 + 0.5) if tenths else int(seconds + 0.5) * 10
    s, d = divmod(total, 10)
    text = f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"
    return f"{text},{d}" if tenths else text


def gaps(analysis: Analysis) -> list[PieceInfo]:
    return [p for p in analysis.pieces if p.kind == "gap"]


def status(job: Job) -> str:
    match job.state:
        case State.RUNNING:
            return STAGE_TEXT[job.stage] if job.stage else "Uruchamianie"
        case State.CANCELLING:
            return "Przerywanie…"
        case State.DONE:
            return "Do sprawdzenia" if job.suspicious else "Gotowe"
        case State.SKIPPED:
            return "Pominięte"
        case State.FAILED:
            return "Błąd"
        case State.CANCELLED:
            return "Przerwane"
    return "Czeka"


def result(job: Job) -> tuple[str, str]:
    """Dwie linie kolumny „Wynik”."""
    if job.state is State.FAILED:
        lines = job.message.strip().splitlines() or [""]
        return lines[0], ""
    if job.state is State.SKIPPED:
        return "Wynik już istnieje", ""
    if job.state is not State.DONE or not job.result:
        return "", ""
    notes = []
    if job.analysis and (n := len(gaps(job.analysis))):
        notes.append(plural(n, "luka", "luki", "luk"))
    if job.verified:
        notes.append(f"rozjazd {number(job.verified.p95_ms)} ms")
    notes.append(f"czas {clock(job.seconds)}")
    return MODE_TEXT[job.result.mode], " · ".join(notes)
