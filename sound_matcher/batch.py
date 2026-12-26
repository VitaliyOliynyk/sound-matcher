"""Tryb wsadowy: pary (źródło dźwięku, plik z obrazem) z pliku CSV."""
from __future__ import annotations

import csv
import os
import time
import traceback
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Iterable

from .align import AlignError, Piece
from .events import Listener, PieceInfo, ignore
from .pipeline import LOW_CONFIDENCE, MEDIA_EXT, JobError, JobResult, Log, Options, fmt_time, resolve_output, run_job
from .tools import ToolError, find_tools

DELIMITERS = (";", ",")       # przy niejednoznaczności wygrywa średnik (nazwy filmów częściej mają przecinki)
REVIEW_MS = 40.0              # |reszta| 95% powyżej tego progu: wynik do ręcznej kontroli
MODE_TEXT = {"shortcut": "skrót (równe długości)", "copy": "kopia", "encode": "kodowanie", "analysis": "analiza"}


@dataclass
class BatchRow:
    line: int                 # numer wiersza w pliku CSV (od 1)
    source: Path
    target: Path


@dataclass
class BatchItem:
    row: BatchRow
    status: str = "not_run"   # "ok" | "skipped" | "error" | "interrupted" | "not_run"
    result: JobResult | None = None
    message: str = ""
    seconds: float = 0.0


def plural(n: int, one: str, few: str, many: str) -> str:
    """Polska odmiana po liczebniku: 1 para, 2 pary, 5 par."""
    if n == 1:
        return f"{n} {one}"
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return f"{n} {few}"
    return f"{n} {many}"


# ---------------------------------------------------------------- odczyt listy

def _decode(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1250", errors="replace")   # polski Excel zapisuje „CSV (rozdzielany…)” w ANSI


def _split(lines: list[tuple[int, str]], delimiter: str) -> list[tuple[int, list[str]]]:
    rows = []
    for no, text in lines:
        cells = [c.strip() for c in next(csv.reader([text], delimiter=delimiter, skipinitialspace=True))]
        while cells and not cells[-1]:          # Excel dopisuje puste kolumny („a;b;;”)
            cells.pop()
        rows.append((no, cells))
    return rows


def _valid(cells: list[str]) -> bool:
    return len(cells) == 2 and all(cells)


def _resolve(cell: str, base: Path) -> Path:
    """Ścieżka względna: najpierw względem katalogu listy, potem względem katalogu bieżącego."""
    p = Path(cell).expanduser()
    if p.is_absolute():
        return p
    if not (base / p).is_file() and p.is_file():
        return p
    return base / p


def _is_header(cells: list[str], base: Path) -> bool:
    return all(Path(c).suffix.lower() not in MEDIA_EXT and not _resolve(c, base).is_file() for c in cells)


def read_csv(path: Path) -> list[BatchRow]:
    """Pary z pliku CSV: kolumna 1 to źródło dźwięku, kolumna 2 to plik z obrazem; separator , albo ;."""
    try:
        text = _decode(Path(path).read_bytes())
    except OSError as e:
        raise JobError(f"Nie mogę odczytać listy {path}: {e.strerror}") from None
    base = Path(path).parent
    lines = [(no, t) for no, t in enumerate(text.splitlines(), 1) if t.strip() and not t.lstrip().startswith("#")]
    if not lines:
        raise JobError(f"Lista {path} nie zawiera żadnej pary plików.")

    split = {d: _split(lines, d) for d in DELIMITERS}
    fitting = [d for d in DELIMITERS if all(_valid(c) for _, c in split[d])]
    if not fitting:
        d = ";" if any(";" in t for _, t in lines) else ","
        bad = [f"wiersz {no}: " + (f"jest kolumn: {len(c)}" if len(c) != 2 else "pusta kolumna")
               for no, c in split[d] if not _valid(c)]
        raise JobError(f"Zły format listy {path}: każdy wiersz musi mieć 2 kolumny "
                       f"(źródło dźwięku{d} plik z obrazem), rozdzielone „,” albo „;”.\n  " + "\n  ".join(bad))

    def to_rows(d: str) -> list[BatchRow]:
        cells = split[d]
        if _is_header(cells[0][1], base):
            cells = cells[1:]
        return [BatchRow(no, _resolve(c[0], base), _resolve(c[1], base)) for no, c in cells]

    # oba separatory pasują do każdego wiersza (np. jedna para „Film, The.mkv;Film.mkv”): wygrywa ten,
    # przy którym istnieją wszystkie pliki
    candidates = [to_rows(d) for d in fitting]
    rows = next((rs for rs in candidates if all(r.source.is_file() and r.target.is_file() for r in rs)),
                candidates[0])
    if not rows:
        raise JobError(f"Lista {path} nie zawiera żadnej pary plików.")
    missing = [f"wiersz {r.line}: nie ma pliku {p}" for r in rows for p in (r.source, r.target) if not p.is_file()]
    if missing:
        raise JobError(f"Brakujące pliki w liście {path}:\n  " + "\n  ".join(missing))
    return rows


# ---------------------------------------------------------------- przebieg

def job_options(opts: Options, row: BatchRow) -> Options:
    return replace(opts, source=row.source, target=row.target, name=None)


def duplicate_paths(paths: list[Path]) -> list[tuple[int, int]]:
    """Pary indeksów (pierwszy, kolejny) wskazujących ten sam plik."""
    seen: dict[str, int] = {}
    dup = []
    for k, p in enumerate(paths):
        first = seen.setdefault(os.path.normcase(p.resolve()), k)
        if first != k:
            dup.append((first, k))
    return dup


def plan_outputs(rows: list[BatchRow], opts: Options) -> list[Path]:
    """Pliki wynikowe kolejnych pozycji; dwie pozycje nie mogą pisać do tego samego pliku."""
    outs = [resolve_output(job_options(opts, r)) for r in rows]
    dup = [f"wiersze {rows[i].line} i {rows[k].line}: ten sam plik wynikowy {outs[k]}"
           for i, k in duplicate_paths(outs)]
    if dup:
        raise JobError("Dwie pozycje listy zapisałyby ten sam plik wynikowy (ta sama nazwa pliku z obrazem):\n  "
                       + "\n  ".join(dup))
    return outs


def run_batch(rows: list[BatchRow], opts: Options, log: Log = print, emit: Listener = ignore) -> list[BatchItem]:
    """Kolejne pary po kolei. Błąd jednej pozycji nie przerywa listy; Ctrl+C kończy ją po bieżącej."""
    find_tools(opts.ffmpeg_dir)                 # brak ffmpeg wychodzi od razu, a nie przy każdej pozycji
    outs = plan_outputs(rows, opts)
    items = [BatchItem(r) for r in rows]
    for k, (item, out) in enumerate(zip(items, outs), 1):
        r = item.row
        log(f"\n===== [{k}/{len(rows)}] wiersz {r.line}: {r.source.name} → {r.target.name} =====")
        if out.exists() and not opts.overwrite and not opts.analyze_only:
            item.status, item.message = "skipped", "wynik już istnieje"
            log(f"Pomijam: {out} już istnieje.")
            continue
        t0 = time.monotonic()
        try:
            item.result = run_job(job_options(opts, r), log=log, emit=emit)
            item.status = "ok"
        except (JobError, AlignError, ToolError, OSError) as e:
            item.status, item.message = "error", str(e)
            log(f"\nBŁĄD: {e}")
        except KeyboardInterrupt:
            item.status, item.message = "interrupted", "przerwano"
            log("\nPrzerwano: pozostałe pozycje listy nie zostaną uruchomione.")
            break
        except Exception as e:                  # nieprzewidziany błąd jednej pozycji nie zatrzymuje listy
            item.status, item.message = "error", f"nieoczekiwany błąd: {e!r}"
            log("\n" + traceback.format_exc())
        finally:
            item.seconds = time.monotonic() - t0
    return items


def exit_code(items: list[BatchItem]) -> int:
    if any(i.status == "interrupted" for i in items):
        return 130
    return 1 if any(i.status == "error" for i in items) else 0


def weak_pieces(pieces: Iterable[Piece | PieceInfo]) -> int:
    return sum(p.kind == "src" and p.confidence < LOW_CONFIDENCE for p in pieces)


def needs_review(pieces: Iterable[Piece | PieceInfo], p95_ms: float | None) -> bool:
    """Czy wynik trzeba sprawdzić ręcznie: fragmenty o niskiej pewności albo za duży rozjazd."""
    return weak_pieces(pieces) > 0 or (p95_ms is not None and p95_ms > REVIEW_MS)


def _notes(res: JobResult) -> list[str]:
    pieces = res.alignment.pieces if res.alignment else []
    p95 = res.residual_ms[1] if res.residual_ms else None
    notes = []
    if gaps := sum(p.kind == "gap" for p in pieces):
        notes.append(f"luki: {gaps}")
    if weak := weak_pieces(pieces):
        notes.append(f"niska pewność: {weak} fragm.")
    if p95 is not None:
        notes.append(f"rozjazd 95%: {p95:.1f} ms")
    if needs_review(pieces, p95):
        notes.append("DO SPRAWDZENIA")
    return notes


def print_summary(items: list[BatchItem], log: Log = print) -> None:
    count = {s: sum(i.status == s for i in items) for s in ("ok", "skipped", "error", "interrupted", "not_run")}
    parts = [f"OK: {count['ok']}", f"pominięte: {count['skipped']}", f"błędy: {count['error']}"]
    if count["interrupted"] or count["not_run"]:
        parts.append(f"nieukończone: {count['interrupted'] + count['not_run']}")
    total = fmt_time(sum(i.seconds for i in items)).split(".")[0]
    log(f"\n=== Podsumowanie listy ({plural(len(items), 'pozycja', 'pozycje', 'pozycji')}, czas {total}) ===")
    log("  " + ", ".join(parts))
    for i in items:
        head = f"  wiersz {i.row.line:>3}  {i.row.target.name}: "
        if i.status == "ok":
            res = i.result
            detail = ", ".join([f"OK, {MODE_TEXT.get(res.mode, res.mode)}", fmt_time(i.seconds).split(".")[0],
                                *_notes(res)])
            if res.output:
                detail += f"\n{'':14}→ {res.output}"
        elif i.status == "skipped":
            detail = f"pominięto ({i.message})"
        elif i.status == "not_run":
            detail = "nie uruchomiono"
        else:
            first = i.message.strip().splitlines()[0] if i.message.strip() else ""
            detail = ("PRZERWANO" if i.status == "interrupted" else "BŁĄD") + (f": {first}" if first else "")
        log(head + detail)
