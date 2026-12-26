"""Zdarzenia zadania dla obserwatorów: konsoli, trybu `--events json`, GUI.

Rdzeń wywołuje `emit(zdarzenie)` i nie wie, kto słucha. Słuchacz działa w wątku zadania,
więc może je przerwać: wystarczy, że rzuci `JobCancelled`.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Callable


class JobCancelled(KeyboardInterrupt):
    """Zadanie przerwane na życzenie. Dla rdzenia to to samo co Ctrl+C: sprząta i kończy."""


class Stage(StrEnum):
    """Etapy zadania w kolejności wykonywania (skrót „równe długości” ma tylko PROBE i MUX)."""
    PROBE = "probe"
    DECODE_SOURCE = "decode_source"
    DECODE_TARGET = "decode_target"
    SCAN = "scan"
    MATCH = "match"
    MUX = "mux"
    VERIFY = "verify"


STAGE_TEXT = {
    Stage.PROBE: "odczyt plików",
    Stage.DECODE_SOURCE: "dekodowanie źródła",
    Stage.DECODE_TARGET: "dekodowanie celu",
    Stage.SCAN: "skan prędkości",
    Stage.MATCH: "dopasowanie",
    Stage.MUX: "zapis",
    Stage.VERIFY: "weryfikacja",
}


@dataclass(frozen=True)
class Progress:
    stage: Stage
    fraction: float | None = None       # 0..1; None = etap trwa, procent nieznany


@dataclass(frozen=True)
class Log:
    text: str


@dataclass(frozen=True)
class PieceInfo:
    """Element osi czasu celu; `source_*` to odpowiadający mu fragment źródła (dla luki 0)."""
    kind: str                           # "src" albo "gap"
    t0: float
    t1: float
    source_t0: float = 0.0
    source_t1: float = 0.0
    offset: float = 0.0
    confidence: float = 0.0


@dataclass(frozen=True)
class Analysis:
    speed: float
    ref_track: int
    reliable_ratio: float
    source_duration: float
    target_duration: float
    pieces: tuple[PieceInfo, ...]


@dataclass(frozen=True)
class DriftSpan:
    """Odcinek wyniku, w którym pomiary zgodnie pokazują rozjazd."""
    t0: float
    t1: float
    ms: float


@dataclass(frozen=True)
class Verified:
    median_ms: float
    p95_ms: float
    drifts: tuple[DriftSpan, ...] = ()


@dataclass(frozen=True)
class Finished:
    mode: str                           # jak JobResult.mode
    output: str | None = None


@dataclass(frozen=True)
class Failed:
    message: str


@dataclass(frozen=True)
class Cancelled:
    pass


Event = Progress | Log | Analysis | Verified | Finished | Failed | Cancelled
Listener = Callable[[Event], None]


def ignore(_event: Event) -> None:
    """Domyślny słuchacz: nikt nie słucha."""


def stage_progress(emit: Listener, stage: Stage) -> Callable[[float], None]:
    """Zgłasza początek etapu i zwraca funkcję przyjmującą jego postęp 0..1.

    Zdarzenia idą co 0,1%: dość rzadko, by nie zalać słuchacza, i dość często, by szybko zauważył anulowanie.
    """
    emit(Progress(stage))
    last = -1

    def on_progress(fraction: float) -> None:
        nonlocal last
        step = int(min(1.0, max(0.0, fraction)) * 1000)
        if step != last:
            last = step
            emit(Progress(stage, step / 1000))
    return on_progress
