"""Wiersz poleceń i menu interaktywne."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .align import AlignError
from .pipeline import MEDIA_EXT, JobError, Options, run_job
from .render import CODECS
from .tools import ToolError


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="sound-matcher",
        description="Dopasowuje ścieżkę dźwiękową z jednego pliku do obrazu z drugiego. "
                    "Wynik to MKV: obraz bez ponownej kompresji, nowa ścieżka jako audio #1. "
                    "Bez argumentów uruchamia menu.",
    )
    ap.add_argument("source", type=Path, help="plik, z którego bierzemy dźwięk")
    ap.add_argument("target", type=Path, help="plik z obrazem (docelowy)")
    ap.add_argument("out_dir", type=Path, nargs="?", help="katalog wynikowy (domyślnie bieżący)")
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
    ap.add_argument("-y", "--overwrite", action="store_true", help="nadpisz istniejący plik wynikowy")
    ap.add_argument("--ffmpeg-dir", help="katalog z ffmpeg i ffprobe")
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return ap


def main(argv: list[str] | None = None) -> int:
    _setup_console()
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        return interactive()
    a = build_parser().parse_args(argv)
    opts = Options(
        source=a.source, target=a.target, out_dir=a.out_dir, name=a.name, force=a.force,
        analyze_only=a.analyze_only, tolerance=a.tolerance, src_track=a.src_track, ref_track=a.ref_track,
        fill_gaps=a.fill_gaps, reencode=a.reencode, codec=a.codec, bitrate=a.bitrate,
        keep_sub_defaults=a.keep_sub_defaults, lang=a.lang, title=a.title,
        max_shift=a.max_shift, verify=not a.no_verify, overwrite=a.overwrite, ffmpeg_dir=a.ffmpeg_dir,
    )
    return _run(opts, confirm=None)


def _run(opts: Options, confirm) -> int:
    try:
        run_job(opts, confirm_overwrite=confirm)
        return 0
    except (JobError, AlignError, ToolError) as e:
        print(f"\nBŁĄD: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nPrzerwano.", file=sys.stderr)
        return 130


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


def _media_files() -> list[Path]:
    found: list[Path] = []
    for d in (Path.cwd(), Path.cwd() / "in"):
        if d.is_dir():
            found += sorted(p for p in d.iterdir() if p.is_file() and p.suffix.lower() in MEDIA_EXT)
    return found


def _pick_file(title: str) -> Path | None:
    files = _media_files()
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


def _confirm_overwrite(path: Path) -> bool:
    return input(f"Plik {path} już istnieje. Nadpisać? [t/N]: ").strip().lower() in ("t", "tak", "y", "yes")


def interactive() -> int:
    source: Path | None = None
    target: Path | None = None
    out_dir: Path | None = None
    force = False
    codec = "auto"
    while True:
        print("\n=== Sound Matcher ===")
        print(f" 1. Źródło audio:      {source or '<nie wybrano>'}")
        print(f" 2. Plik z obrazem:    {target or '<nie wybrano>'}")
        print(f" 3. Katalog wynikowy:  {out_dir or str(Path.cwd()) + ' (bieżący)'}")
        print(f" 4. Force (pomiń skrót „równa długość”): {'WŁ' if force else 'WYŁ'}")
        print(f" 5. Kodek, gdy trzeba kodować: {codec}"
              + ("  (rodzina jak źródło)" if codec == "auto" else "") + f"   [{' / '.join(CODECS)}]")
        print(" 6. Tylko analiza (raport)")
        print(" 7. Uruchom")
        print(" 0. Wyjście")
        try:
            choice = input("Wybór: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if choice == "1":
            source = _pick_file("Plik, z którego bierzemy dźwięk:") or source
        elif choice == "2":
            target = _pick_file("Plik z obrazem:") or target
        elif choice == "3":
            ans = input("Katalog (Enter = bieżący): ").strip()
            out_dir = _clean_path(ans) if ans else None
        elif choice == "4":
            force = not force
        elif choice == "5":
            codec = CODECS[(CODECS.index(codec) + 1) % len(CODECS)]
        elif choice in ("6", "7"):
            if not source or not target:
                print("Najpierw wybierz źródło audio (1) i plik z obrazem (2).")
                continue
            opts = Options(source=source, target=target, out_dir=out_dir, force=force, codec=codec,
                           analyze_only=choice == "6")
            _run(opts, confirm=_confirm_overwrite)
        elif choice == "0":
            return 0
        else:
            print("Nieznana opcja.")
