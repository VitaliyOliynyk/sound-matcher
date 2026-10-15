"""Przebieg zadania: probe -> (skrót | analiza) -> mux -> weryfikacja."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np

from . import features as F
from .align import Alignment, Params, Piece, align, residuals
from .probe import MediaInfo, probe
from .render import Command, TrackMeta, can_copy_audio, copy_command, encode_command
from .tools import decode_mono, find_tools, run_ffmpeg_with_progress

MEDIA_EXT = {".mkv", ".mp4", ".avi", ".m4v", ".mov", ".ts", ".m2ts", ".webm", ".mpg", ".mpeg",
             ".wmv", ".flv", ".mka", ".m4a", ".ac3", ".dts", ".wav", ".flac", ".mp3", ".aac", ".opus", ".ogg"}


LOW_CONFIDENCE = 0.25   # segmenty poniżej tej średniej NCC raport oznacza do ręcznej kontroli


class JobError(RuntimeError):
    pass


@dataclass
class Options:
    source: Path
    target: Path
    out_dir: Path | None = None
    name: str | None = None
    force: bool = False
    analyze_only: bool = False
    tolerance: float = 0.5
    src_track: int = 0
    ref_track: int | None = None
    fill_gaps: str = "original"
    reencode: bool = False
    bitrate: str | None = None
    lang: str | None = None
    title: str | None = None
    max_shift: float = 300.0
    verify: bool = True
    overwrite: bool = False
    ffmpeg_dir: str | None = None


Log = Callable[[str], None]


@dataclass
class JobResult:
    output: Path | None
    mode: str                          # "shortcut" | "copy" | "encode" | "analysis"
    alignment: Alignment | None = None
    residual_ms: tuple[float, float] | None = None   # (mediana, 95. percentyl |reszty|)


def resolve_output(opts: Options) -> Path:
    out_dir = Path(opts.out_dir) if opts.out_dir else Path.cwd()
    name = Path(opts.name) if opts.name else Path(opts.target.stem + ".mkv")
    if name.suffix.lower() in MEDIA_EXT - {".mkv"}:
        name = name.with_suffix(".mkv")
    elif name.suffix.lower() != ".mkv":
        name = Path(str(name) + ".mkv")
    out = out_dir / name
    inputs = {opts.source.resolve(), opts.target.resolve()}
    if out.resolve() in inputs:
        out = out.with_name(out.stem + ".matched.mkv")
    return out


def fmt_time(t: float) -> str:
    sign = "-" if t < 0 else ""
    t = abs(t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{sign}{int(h):02d}:{int(m):02d}:{s:06.3f}"


def run_job(opts: Options, confirm_overwrite: Callable[[Path], bool] | None = None,
            log: Log = print) -> JobResult:
    tools = find_tools(opts.ffmpeg_dir)
    for p in (opts.source, opts.target):
        if not p.is_file():
            raise JobError(f"Nie ma pliku: {p}")
    src = probe(tools, opts.source)
    tgt = probe(tools, opts.target)
    _describe(src, tgt, log)
    if not src.audio:
        raise JobError("Plik źródłowy nie ma ścieżek audio.")
    if not 0 <= opts.src_track < len(src.audio):
        raise JobError(f"Źródło nie ma ścieżki audio #{opts.src_track}.")
    if not tgt.video_codecs:
        raise JobError("Plik z obrazem nie zawiera wideo.")
    if opts.ref_track is not None and not 0 <= opts.ref_track < len(tgt.audio):
        raise JobError(f"Plik z obrazem nie ma ścieżki audio #{opts.ref_track}.")
    st = src.audio[opts.src_track]
    meta = TrackMeta(
        language=opts.lang or (st.language if st.language not in ("", "und") else "pol"),
        title=opts.title if opts.title is not None else (st.title or None),
    )

    out = resolve_output(opts)
    if not opts.analyze_only:
        if out.exists() and not opts.overwrite:
            if confirm_overwrite is None or not confirm_overwrite(out):
                raise JobError(f"Plik wynikowy już istnieje: {out} (użyj -y, aby nadpisać)")
        out.parent.mkdir(parents=True, exist_ok=True)

    diff = abs(src.duration - tgt.duration)
    if diff <= opts.tolerance and not opts.force:
        log(f"\nDługości są równe (różnica {diff:.3f} s ≤ {opts.tolerance} s): zwykły mux bez dopasowania.")
        log("  (--force wymusza pełną analizę)")
        if opts.analyze_only:
            return JobResult(None, "analysis")
        if can_copy_audio(st) and not opts.reencode:
            cmd = copy_command(tools.ffmpeg, tgt, src, opts.src_track, 0.0, meta, out, trim_to_target=False)
        else:
            cmd = encode_command(tools.ffmpeg, tgt, src, opts.src_track, 0, [Piece("src", 0.0, tgt.duration)],
                                 1.0, opts.fill_gaps, meta, opts.bitrate, out)
        _execute(cmd, tgt.duration, out, log)
        _show_output(tools, out, log)
        return JobResult(out, "shortcut")

    if not tgt.audio:
        raise JobError("Plik z obrazem nie ma żadnej ścieżki audio, więc nie ma do czego dopasować dźwięku.")
    log(f"\nRóżnica długości {src.duration - tgt.duration:+.3f} s: analiza widma.")
    log("  dekodowanie audio…")
    src_audio = decode_mono(tools, src.path, opts.src_track, F.SR)
    tracks = [opts.ref_track] if opts.ref_track is not None else range(len(tgt.audio))
    targets = {i: decode_mono(tools, tgt.path, i, F.SR) for i in tracks}
    al = align(src_audio, targets, Params(max_shift=opts.max_shift), log=log,
               ref_track=opts.ref_track, duration=tgt.duration)
    copy_ok = al.is_pure_offset() and can_copy_audio(st) and not opts.reencode
    print_report(al, tgt, opts.fill_gaps, copy_ok, log)
    if opts.analyze_only:
        return JobResult(None, "analysis", al)

    if copy_ok:
        # Po cięciu skopiowanego strumienia opóźnienie kodeka (np. priming AAC zapisany jako
        # CodecDelay) potrafi przesunąć dźwięk o kilkadziesiąt ms: mierzymy i poprawiamy.
        shift = 0.0
        for attempt in range(3):
            cmd = copy_command(tools.ffmpeg, tgt, src, opts.src_track, al.segments[0].offset, meta, out,
                               ts_shift=shift)
            _execute(cmd, tgt.duration, out, log)
            res = verify(tools, out, al, log)
            if res is None or abs(res[0]) <= 2.0 or attempt == 2:
                break
            shift -= res[0] / 1000.0
            log(f"  korekta znaczników czasu nowej ścieżki: {shift * 1000:+.1f} ms, ponowny mux")
        _show_output(tools, out, log)
        return JobResult(out, "copy", al, res)

    cmd = encode_command(tools.ffmpeg, tgt, src, opts.src_track, al.ref_track, al.pieces, al.speed,
                         opts.fill_gaps, meta, opts.bitrate, out)
    _execute(cmd, tgt.duration, out, log)
    _show_output(tools, out, log)
    res = verify(tools, out, al, log) if opts.verify else None
    return JobResult(out, "encode", al, res)


def _describe(src: MediaInfo, tgt: MediaInfo, log: Log) -> None:
    log(f"Źródło dźwięku: {src.path.name}")
    log(f"  czas {fmt_time(src.duration)}, audio: " + "; ".join(a.describe() for a in src.audio))
    log(f"Plik z obrazem: {tgt.path.name}")
    log(f"  czas {fmt_time(tgt.duration)}, wideo: {', '.join(tgt.video_codecs) or 'brak'}, audio: "
        + ("; ".join(a.describe() for a in tgt.audio) or "brak"))


def print_report(al: Alignment, tgt: MediaInfo, fill_gaps: str, copy_ok: bool, log: Log) -> None:
    ref = tgt.audio[al.ref_track]
    log("\n=== Wynik analizy ===")
    log(f"Ścieżka referencyjna celu: {ref.describe()}")
    log(f"Prędkość źródła: {al.speed:.6f}" + (" (bez zmiany)" if al.speed == 1.0 else
        f" (zmiana razem z tonem, {(al.speed - 1) * 100:+.3f}%)"))
    log(f"Pewne okna: {al.reliable_ratio:.0%}")
    log(f"{'':3}{'cel od':>13} {'cel do':>13}   {'źródło od':>13} {'źródło do':>13}  {'przesunięcie':>12}  pewność")
    for k, p in enumerate(al.pieces, 1):
        if p.kind == "src":
            u0, u1 = al.speed * p.t0 + p.offset, al.speed * p.t1 + p.offset
            weak = "  <- niska pewność, sprawdź ręcznie" if p.confidence < LOW_CONFIDENCE else ""
            log(f"{k:<3}{fmt_time(p.t0):>13} {fmt_time(p.t1):>13}   {fmt_time(u0):>13} {fmt_time(u1):>13}"
                f"  {p.offset:+11.3f}s  {p.confidence:.2f}{weak}")
        else:
            fill = f"oryginał #{al.ref_track}" if fill_gaps == "original" else "cisza"
            log(f"{k:<3}{fmt_time(p.t0):>13} {fmt_time(p.t1):>13}   luka {p.duration:.2f} s (wypełnienie: {fill})")
    log("Tryb: " + ("kopiowanie bez kompresji (samo przesunięcie)" if copy_ok else "kodowanie AAC (segmenty/prędkość/luki)"))


def _execute(cmd: Command, duration: float, out: Path, log: Log) -> None:
    for w in cmd.warnings:
        log(f"UWAGA: {w}")
    part = out.with_name(out.stem + ".part.mkv")
    args = list(cmd.args)
    args[-1] = str(part)
    log("\nZapis: " + str(out))
    try:
        run_ffmpeg_with_progress(args, duration, "mux")
        os.replace(part, out)
    finally:
        if part.exists():
            part.unlink()
        for f in cmd.temp_files:
            f.unlink(missing_ok=True)


def _show_output(tools, out: Path, log: Log) -> None:
    info = probe(tools, out)
    log(f"Ścieżki w wyniku: wideo {', '.join(info.video_codecs)}; audio: "
        + "; ".join(a.describe() for a in info.audio))


def verify(tools, out: Path, al: Alignment, log: Log) -> tuple[float, float] | None:
    """Nowa ścieżka #1 vs skopiowana ścieżka referencyjna w tym samym pliku wynikowym.

    Porównanie wewnątrz jednego pliku nie zależy od tego, jak dana wersja ffmpeg ustala
    początek osi czasu (np. ujemny start AAC z CodecDelay).
    """
    log("Weryfikacja synchronizacji wyniku…")
    new_audio = decode_mono(tools, out, 0, F.SR)
    ref_audio = decode_mono(tools, out, 1 + al.ref_track, F.SR)
    res = residuals(new_audio, ref_audio, al.pieces)
    if not res:
        log("  brak pewnych fragmentów do pomiaru")
        return None
    ms = np.array([r[1] for r in res])
    a = np.abs(ms)
    log(f"  {len(res)} pomiarów: mediana {np.median(ms):+.1f} ms, |reszta| 95%: {np.percentile(a, 95):.1f} ms, "
        f"maks: {a.max():.1f} ms")
    if np.percentile(a, 95) > 40:
        log("  UWAGA: część fragmentów odbiega o ponad 40 ms. Sprawdź wynik ręcznie.")
    return float(np.median(ms)), float(np.percentile(a, 95))
