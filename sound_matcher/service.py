"""Tryb `--serve json`: stały proces, który odpowiada innemu programowi (np. GUI) na pytania do rdzenia.

stdin:  jedna linia na pytanie, `{"id": 1, "method": "probe", "params": {"path": "…"}}`
stdout: jedna linia na odpowiedź, `{"id": 1, "result": …}` albo `{"id": 1, "error": "…"}`

Odpowiedzi mogą przyjść w innej kolejności niż pytania. Po końcu stdin program odpowiada na to, co już dostał,
i kończy pracę. Zadań nie wykonuje: `plan` zwraca argumenty, z którymi program nadrzędny uruchamia konsolę
osobno dla każdej pary (tryb `--events json`).
"""
from __future__ import annotations

import json
import sys
import threading
import traceback
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from dataclasses import asdict, replace
from pathlib import Path
from typing import BinaryIO, TextIO

from . import __version__
from .argv import to_argv
from .batch import REVIEW_MS, duplicate_paths, read_csv
from .pipeline import LOW_CONFIDENCE, MEDIA_EXT, JobError, Options, part_path, resolve_output
from .probe import probe
from .render import CODECS
from .tools import ToolError, find_tools

PARALLEL = 4                            # wolny plik (np. z sieci) nie wstrzymuje innych odpowiedzi


class RequestError(Exception):
    """Pytanie, na które nie ma odpowiedzi; tekst trafia do użytkownika."""


# ---------------------------------------------------------------- metody

def _hello() -> dict:
    """Wartości, których program nadrzędny nie powinien powtarzać u siebie."""
    return {"version": __version__, "defaults": asdict(replace(Options(Path(), Path()), source=None, target=None)),
            "codecs": list(CODECS), "media": sorted(e[1:] for e in MEDIA_EXT), "low_confidence": LOW_CONFIDENCE, "review_ms": REVIEW_MS}


def _tools(ffmpeg_dir: str | None = None) -> str | None:
    """Katalog, z którego program weźmie ffmpeg (nie zawsze ten podany); None, gdy go nie ma."""
    try:
        return str(Path(find_tools(_expand(ffmpeg_dir)).ffmpeg).parent)
    except ToolError:
        return None


def _probe(path: str, ffmpeg_dir: str | None = None) -> dict:
    try:
        tools = find_tools(_expand(ffmpeg_dir))
    except ToolError:
        raise RequestError("Nie znaleziono ffprobe. Wskaż katalog ffmpeg w opcjach programu.") from None
    try:
        info = probe(tools, Path(path).expanduser())
    except ToolError:
        raise RequestError("To nie jest plik, który umie odczytać ffmpeg.") from None
    except ValueError:
        raise RequestError("Nie rozumiem metadanych tego pliku.") from None
    return {"duration": info.duration, "size": info.size, "video": next(iter(info.video_codecs), None),
            "hdr": info.hdr_description(),
            "audio": [{"index": s.a_index, "codec": s.codec, "layout": s.layout, "language": s.language,
                       "title": s.title} for s in info.audio]}


def _read_csv(path: str) -> list[dict]:
    return [{"source": str(r.source), "target": str(r.target)} for r in read_csv(Path(path))]


def _plan(pairs: list[dict], options: dict) -> list[dict]:
    """Zadania dla par: `options` są wspólne, a pola pary mają pierwszeństwo."""
    jobs = [_job_options({**options, **pair}) for pair in pairs]
    outs = [resolve_output(o) for o in jobs]
    analysis = [o.analyze_only for o in jobs]
    if not all(analysis) and (dup := duplicate_paths(outs)):
        raise RequestError("Te pary zapisałyby ten sam plik wynikowy:\n"
                           + "\n".join(f"• {jobs[i].source.name} i {jobs[k].source.name} → {outs[k]}" for i, k in dup)
                           + "\n\nZmień nazwę wyniku jednej z nich (dwuklik na parze).")
    return [{"output": str(out), "part": str(part_path(out)), "exists": not o.analyze_only and out.exists(),
             "args": [*to_argv(o), "--events", "json"]} for o, out in zip(jobs, outs)]


def _job_options(values: dict) -> Options:
    paths = {k: Path(values[k]).expanduser() for k in ("source", "target", "out_dir") if values.get(k)}
    opts = Options(**{**values, **paths, "ffmpeg_dir": _expand(values.get("ffmpeg_dir"))})
    # program okienkowy nie ma sensownego katalogu bieżącego, więc domyślnie zapisuje obok pliku z obrazem
    return opts if opts.out_dir else replace(opts, out_dir=opts.target.parent / "out")


def _expand(folder: str | None) -> str | None:
    return str(Path(folder).expanduser()) if folder else None


METHODS = {"hello": _hello, "tools": _tools, "probe": _probe, "read_csv": _read_csv, "plan": _plan}


# ---------------------------------------------------------------- pętla

def answer(line: str) -> dict:
    """Odpowiedź na jedno pytanie; żaden błąd nie kończy programu."""
    request_id = None
    try:
        request = json.loads(line)
        request_id = request["id"]
        result = METHODS[request["method"]](**request.get("params", {}))
        return {"id": request_id, "result": result}
    except (RequestError, JobError) as e:
        return {"id": request_id, "error": str(e)}
    except Exception as e:
        traceback.print_exc()
        return {"id": request_id, "error": f"Nieoczekiwany błąd: {e!r}"}


def serve(requests: BinaryIO, responses: TextIO) -> int:
    lock = threading.Lock()

    def handle(line: str) -> None:
        text = json.dumps(answer(line), ensure_ascii=False)
        with lock:
            responses.write(text + "\n")
            responses.flush()

    with redirect_stdout(sys.stderr), ThreadPoolExecutor(PARALLEL) as pool:
        for raw in requests:
            if line := raw.decode("utf-8", "replace").strip():
                pool.submit(handle, line)
    return 0
