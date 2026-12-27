"""Wiersz poleceń i menu interaktywne."""
from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from pathlib import Path

from . import __version__
from .align import AlignError
from .batch import exit_code, plan_outputs, plural, print_summary, read_csv, run_batch
from .events import Event, Progress, Stage
from .pipeline import DEFAULT_OUT_DIR, MEDIA_EXT, JobError, Options, run_job
from .render import CODECS
from .service import serve
from .tools import ToolError
from .worker import run_events

CSV_EXT = {".csv"}
STAGE_LABEL = {
    Stage.DECODE_SOURCE: "dekodowanie źródła",
    Stage.DECODE_TARGET: "dekodowanie celu",
    Stage.SCAN: "skan",
    Stage.MATCH: "dopasowanie",
    Stage.MUX: "mux",
    Stage.VERIFY: "pomiar",
}


class ConsoleReporter:
    """Raport na konsolę: linie dziennika i procent bieżącego etapu w jednej, nadpisywanej linii."""

    def __init__(self) -> None:
        self._shown: tuple[Stage, int] | None = None
        self._width = 0                     # długość niedokończonej linii z procentem (0 = nie ma jej)

    def log(self, text: str) -> None:
        if self._width:
            print("\r" + " " * self._width + "\r", end="")
            self._width = 0
        print(text)

    def __call__(self, event: Event) -> None:
        if not isinstance(event, Progress) or event.fraction is None:
            return
        shown = event.stage, int(event.fraction * 100)
        if shown == self._shown:
            return
        self._shown = shown
        label, pct = STAGE_LABEL[event.stage], shown[1]
        if pct < 100:
            line = f"  {label}: {pct:3d}%"
            print("\r" + line, end="", flush=True)
            self._width = len(line)
        else:
            print(f"\r  {label}: gotowe      ")
            self._width = 0


class _Serve(argparse.Action):
    """Osobny tryb pracy bez plików w argumentach, tak jak `--version`."""

    def __call__(self, parser, namespace, values, option_string=None) -> None:
        parser.exit(serve(sys.stdin.buffer, sys.stdout))


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="sound-matcher",
        usage="%(prog)s <źródło dźwięku> <plik z obrazem> [katalog wynikowy] [opcje]\n"
              "       %(prog)s <lista.csv> [katalog wynikowy] [opcje]",
        description="Dopasowuje ścieżkę dźwiękową z jednego pliku do obrazu z drugiego. "
                    "Wynik to MKV: obraz bez ponownej kompresji, nowa ścieżka jako audio #1. "
                    "Lista .csv (kolumny: źródło dźwięku, plik z obrazem; separator „,” albo „;”) "
                    "przetwarza wiele par po kolei. Bez argumentów uruchamia menu.",
    )
    ap.add_argument("source", type=Path, help="plik, z którego bierzemy dźwięk, albo lista .csv (tryb wsadowy)")
    ap.add_argument("target", type=Path, nargs="?", help="plik z obrazem (docelowy)")
    ap.add_argument("out_dir", type=Path, nargs="?", help=f"katalog wynikowy (domyślnie {DEFAULT_OUT_DIR})")
    ap.add_argument("-o", "--name", help="nazwa pliku wynikowego (domyślnie nazwa pliku z obrazem, .mkv)")
    ap.add_argument("--force", action="store_true", help="pomiń skrót „równa długość” i zawsze analizuj")
    ap.add_argument("--analyze-only", action="store_true", help="tylko raport, bez zapisu")
    ap.add_argument("--tolerance", type=float, default=0.5, help="próg równości długości z metadanych [s] (0.5)")
    ap.add_argument("--src-track", type=int, default=0, help="ścieżka audio źródła (0)")
    ap.add_argument("--ref-track", type=int, help="ścieżka referencyjna celu (domyślnie wybór automatyczny)")
    ap.add_argument("--fill-gaps", choices=["original", "silence"], default="original",
                    help="czym wypełnić fragmenty, których nie ma w źródle (original)")
    ap.add_argument("--reencode", action="store_true", help="koduj nawet przy samym przesunięciu")
    ap.add_argument("--codec", choices=CODECS, default="auto",
                    help="kodek, gdy trzeba kodować (auto = rodzina jak źródło: AC3→AC3, E-AC3→E-AC3, "
                         "DTS→AC3, bezstratne→FLAC, reszta→AAC)")
    ap.add_argument("--bitrate", help="bitrate kodowania, np. 640k (domyślnie wg kodeka i liczby kanałów)")
    ap.add_argument("--keep-sub-defaults", action="store_true",
                    help="nie zdejmuj flagi „domyślne” z napisów")
    ap.add_argument("--lang", help="język nowej ścieżki (domyślnie z źródła, a gdy nieokreślony: pol)")
    ap.add_argument("--title", help="tytuł nowej ścieżki")
    ap.add_argument("--max-shift", type=float, default=300.0, help="maks. zmiana przesunięcia między segmentami [s]")
    ap.add_argument("--no-verify", action="store_true", help="pomiń weryfikację wyniku")
    ap.add_argument("-y", "--overwrite", action="store_true",
                    help="nadpisz istniejący plik wynikowy (lista CSV: bez -y gotowe wyniki są pomijane)")
    ap.add_argument("--ffmpeg-dir", help="katalog z ffmpeg i ffprobe")
    ap.add_argument("--events", choices=["json"],
                    help="dla programów: przebieg zadania jako zdarzenia na stdout, jedna linia JSON na zdarzenie "
                         "(linia „cancel” na stdin przerywa; tylko pojedyncza para)")
    ap.add_argument("--serve", choices=["json"], action=_Serve,
                    help="dla programów: stały proces, który odpowiada na pytania z stdin, jedna linia JSON na pytanie "
                         "(metadane plików, lista CSV, plan zadań); koniec stdin go kończy")
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return ap


def main(argv: list[str] | None = None) -> int:
    _setup_console()
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        return interactive()
    ap = build_parser()
    a = ap.parse_args(argv)
    if a.source.suffix.lower() in CSV_EXT:
        if a.out_dir is not None:
            ap.error("przy liście CSV podaj po niej najwyżej katalog wynikowy")
        if a.name:
            ap.error("opcja -o/--name nie działa z listą CSV (nazwy wyników pochodzą od plików z obrazem)")
        if a.events:
            ap.error("opcja --events nie działa z listą CSV (uruchom osobno każdą parę)")
        # source/target szablonu są nadpisywane dla każdej pary z listy
        return _run_batch(a.source, _options(a, a.source, a.source, a.target), confirm=None)
    if a.target is None:
        ap.error("brak pliku z obrazem")
    opts = _options(a, a.source, a.target, a.out_dir)
    return run_events(opts) if a.events else _run(opts, confirm=None)


def _options(a: argparse.Namespace, source: Path, target: Path, out_dir: Path | None) -> Options:
    return Options(
        source=source, target=target, out_dir=out_dir, name=a.name, force=a.force,
        analyze_only=a.analyze_only, tolerance=a.tolerance, src_track=a.src_track, ref_track=a.ref_track,
        fill_gaps=a.fill_gaps, reencode=a.reencode, codec=a.codec, bitrate=a.bitrate,
        keep_sub_defaults=a.keep_sub_defaults, lang=a.lang, title=a.title,
        max_shift=a.max_shift, verify=not a.no_verify, overwrite=a.overwrite, ffmpeg_dir=a.ffmpeg_dir,
    )


def _run(opts: Options, confirm) -> int:
    try:
        console = ConsoleReporter()
        run_job(opts, confirm_overwrite=confirm, log=console.log, emit=console)
        return 0
    except (JobError, AlignError, ToolError) as e:
        print(f"\nBŁĄD: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nPrzerwano.", file=sys.stderr)
        return 130


def _run_batch(csv_path: Path, opts: Options, confirm) -> int:
    """Lista CSV; `confirm(istniejące)` pyta raz o nadpisanie gotowych wyników (None: decyduje -y)."""
    try:
        rows = read_csv(csv_path)
        outs = plan_outputs(rows, opts)
        print(f"Lista {csv_path}: {plural(len(rows), 'para', 'pary', 'par')} plików, "
              f"katalog wynikowy: {opts.out_dir or DEFAULT_OUT_DIR}")
        existing = [o for o in outs if o.exists()]
        if existing and not opts.overwrite and not opts.analyze_only:
            if confirm is not None and confirm(existing):
                opts = replace(opts, overwrite=True)
            else:
                print(f"Gotowe wyniki ({len(existing)}) zostaną pominięte"
                      + (" (-y nadpisuje)." if confirm is None else "."))
        console = ConsoleReporter()
        items = run_batch(rows, opts, log=console.log, emit=console)
    except (JobError, ToolError) as e:
        print(f"\nBŁĄD: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nPrzerwano.", file=sys.stderr)
        return 130
    print_summary(items)
    return exit_code(items)


def _setup_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


# ---------------------------------------------------------------- menu

def _clean_path(text: str) -> Path:
    t = text.strip()
    if t.startswith("& "):          # przeciągnięcie pliku do PowerShell
        t = t[2:].strip()
    t = t.strip("\"'")
    return Path(t).expanduser()


def _candidate_files(exts: set[str]) -> list[Path]:
    found: list[Path] = []
    for d in (Path.cwd(), Path.cwd() / "in"):
        if d.is_dir():
            found += sorted(p for p in d.iterdir() if p.is_file() and p.suffix.lower() in exts)
    return found


def _pick_file(title: str, exts: set[str] = MEDIA_EXT) -> Path | None:
    files = _candidate_files(exts)
    print(f"\n{title}")
    for i, p in enumerate(files, 1):
        rel = p.relative_to(Path.cwd()) if p.is_relative_to(Path.cwd()) else p
        print(f"  {i:2d}. {rel}")
    ans = input("Numer albo ścieżka (Enter = anuluj): ").strip()
    if not ans:
        return None
    if ans.isdigit() and 1 <= int(ans) <= len(files):
        return files[int(ans) - 1]
    p = _clean_path(ans)
    if not p.is_file():
        print(f"Nie ma pliku: {p}")
        return None
    return p


def _yes(prompt: str) -> bool:
    return input(prompt).strip().lower() in ("t", "tak", "y", "yes")


def _confirm_overwrite(path: Path) -> bool:
    return _yes(f"Plik {path} już istnieje. Nadpisać? [t/N]: ")


def _confirm_overwrite_many(paths: list[Path]) -> bool:
    print(f"\nPliki wynikowe, które już istnieją ({len(paths)}):")
    for p in paths[:10]:
        print(f"  {p}")
    if len(paths) > 10:
        print(f"  … i {len(paths) - 10} innych")
    return _yes("Nadpisać? [t/N] (N = pomiń te pozycje): ")


def interactive() -> int:
    batch = False
    source: Path | None = None
    target: Path | None = None
    csv_path: Path | None = None
    csv_info = ""
    out_dir: Path | None = None
    force = False
    codec = "auto"
    while True:
        if batch:
            items = [("Tryb: lista CSV   [pojedynczy plik / lista CSV]", "mode"),
                     (f"Lista CSV:         {csv_path or '<nie wybrano>'}{csv_info}", "csv")]
        else:
            items = [("Tryb: pojedynczy plik   [pojedynczy plik / lista CSV]", "mode"),
                     (f"Źródło audio:      {source or '<nie wybrano>'}", "source"),
                     (f"Plik z obrazem:    {target or '<nie wybrano>'}", "target")]
        items += [
            (f"Katalog wynikowy:  {out_dir or f'{DEFAULT_OUT_DIR} (domyślny)'}", "out"),
            (f"Force (pomiń skrót „równa długość”): {'WŁ' if force else 'WYŁ'}", "force"),
            (f"Kodek, gdy trzeba kodować: {codec}" + ("  (rodzina jak źródło)" if codec == "auto" else "")
             + f"   [{' / '.join(CODECS)}]", "codec"),
            ("Tylko analiza (raport)", "analyze"),
            ("Uruchom", "run"),
        ]
        num = {action: k for k, (_, action) in enumerate(items, 1)}
        print("\n=== Sound Matcher ===")
        for k, (label, _) in enumerate(items, 1):
            print(f" {k}. {label}")
        print(" 0. Wyjście")
        try:
            choice = input("Wybór: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if choice == "0":
            return 0
        if not (choice.isdigit() and 1 <= int(choice) <= len(items)):
            print("Nieznana opcja.")
            continue
        action = items[int(choice) - 1][1]
        if action == "mode":
            batch = not batch
        elif action == "source":
            source = _pick_file("Plik, z którego bierzemy dźwięk:") or source
        elif action == "target":
            target = _pick_file("Plik z obrazem:") or target
        elif action == "csv":
            p = _pick_file("Lista CSV (kolumny: źródło dźwięku, plik z obrazem; separator „,” albo „;”):",
                           CSV_EXT)
            if p:
                try:
                    n = len(read_csv(p))
                except JobError as e:
                    print(f"BŁĄD: {e}")
                    continue
                csv_path, csv_info = p, f" ({plural(n, 'para', 'pary', 'par')})"
        elif action == "out":
            ans = input(f"Katalog (Enter = {DEFAULT_OUT_DIR}): ").strip()
            out_dir = _clean_path(ans) if ans else None
        elif action == "force":
            force = not force
        elif action == "codec":
            codec = CODECS[(CODECS.index(codec) + 1) % len(CODECS)]
        elif action in ("analyze", "run"):
            analyze = action == "analyze"
            if batch:
                if not csv_path:
                    print(f"Najpierw wybierz listę CSV ({num['csv']}).")
                    continue
                opts = Options(source=csv_path, target=csv_path, out_dir=out_dir, force=force, codec=codec,
                               analyze_only=analyze)
                _run_batch(csv_path, opts, confirm=_confirm_overwrite_many)
            else:
                if not source or not target:
                    print(f"Najpierw wybierz źródło audio ({num['source']}) i plik z obrazem ({num['target']}).")
                    continue
                opts = Options(source=source, target=target, out_dir=out_dir, force=force, codec=codec,
                               analyze_only=analyze)
                _run(opts, confirm=_confirm_overwrite)
