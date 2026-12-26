"""Zdarzenia jako linie JSON: wspólny format trybu `--events json` i jego odbiorców (np. GUI).

Pierwsza linia to `{"event": "hello", "protocol": 1, "version": "…"}`, każda następna to jedno zdarzenie
z `events.py`. Ostatnia to zawsze `finished`, `failed` albo `cancelled`. Na stdin zadanie przyjmuje linię `cancel`.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass

from . import events as E

PROTOCOL = 1
CANCEL = "cancel"


class ProtocolError(ValueError):
    pass


@dataclass(frozen=True)
class Hello:
    protocol: int
    version: str


_TYPES = {
    "hello": Hello,
    "progress": E.Progress,
    "log": E.Log,
    "analysis": E.Analysis,
    "verified": E.Verified,
    "finished": E.Finished,
    "failed": E.Failed,
    "cancelled": E.Cancelled,
}
_NAMES = {cls: name for name, cls in _TYPES.items()}


def encode(event: E.Event | Hello) -> str:
    """Zdarzenie jako jedna linia JSON (bez znaku końca linii)."""
    return json.dumps({"event": _NAMES[type(event)], **asdict(event)}, ensure_ascii=False)


def decode(line: str) -> E.Event | Hello:
    try:
        data = json.loads(line)
        cls = _TYPES[data.pop("event")]
        if cls is E.Progress:
            data["stage"] = E.Stage(data["stage"])
        elif cls is E.Analysis:
            data["pieces"] = tuple(E.PieceInfo(**p) for p in data["pieces"])
        elif cls is E.Verified:
            data["drifts"] = tuple(E.DriftSpan(**d) for d in data["drifts"])
        return cls(**data)
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise ProtocolError(f"Niezrozumiała linia zdarzeń: {line[:200]!r}") from e
