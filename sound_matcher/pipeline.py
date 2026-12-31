"""Przebieg zadania: probe -> (skrót | analiza) -> mux -> weryfikacja."""
from __future__ import annotations

import os
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np

from . import features as F
from .align import Alignment, Params, Piece, align, residuals
from .events import Analysis, DriftSpan, Listener, PieceInfo, Progress, Stage, Verified, ignore, stage_progress
from .probe import AudioStream, MediaInfo, probe
from .render import (Attachment, Command, Encoder, TrackMeta, attachment_from_stream, can_copy_audio, copy_command,
                     cover_from_stream, encode_command, encoder_for)
from .tools import Tools, decode_mono, find_tools, run, run_ffmpeg_with_progress

MEDIA_EXT = {".mkv", ".mp4", ".avi", ".m4v", ".mov", ".ts", ".m2ts", ".webm", ".mpg", ".mpeg",
             ".wmv", ".flv", ".mka", ".m4a", ".ac3", ".dts", ".wav", ".flac", ".mp3", ".aac", ".opus", ".ogg"}


LOW_CONFIDENCE = 0.25   # segmenty poniżej tej średniej NCC raport oznacza do ręcznej kontroli
DEFAULT_OUT_DIR = Path("out")   # względem katalogu bieżącego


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
    codec: str = "auto"                # auto | aac | ac3 | eac3 | flac (gdy trzeba kodować)
    bitrate: str | None = None
    keep_sub_defaults: bool = False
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
    out_dir = Path(opts.out_dir) if opts.out_dir else DEFAULT_OUT_DIR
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


def part_path(out: Path) -> Path:
    """Plik, do którego powstaje wynik, zanim zastąpi plik docelowy."""
    return out.with_name(out.stem + ".part.mkv")


def fmt_time(t: float) -> str:
    sign = "-" if t < 0 else ""
    t = abs(t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{sign}{int(h):02d}:{int(m):02d}:{s:06.3f}"


def run_job(opts: Options, confirm_overwrite: Callable[[Path], bool] | None = None,
            log: Log = print, emit: Listener = ignore) -> JobResult:
    """log: raport dla człowieka; emit: zdarzenia dla programu (postęp, wynik analizy i weryfikacji)."""
    emit(Progress(Stage.PROBE))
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
        keep_sub_defaults=opts.keep_sub_defaults,
    )
    enc = encoder_for(opts.codec, st, opts.bitrate)

    out = resolve_output(opts)
    if not opts.analyze_only:
        if out.exists() and not opts.overwrite:
            if confirm_overwrite is None or not confirm_overwrite(out):
                raise JobError(f"Plik wynikowy już istnieje: {out} (użyj -y, aby nadpisać)")
        if out.exists():
            _check_replaceable(out)
        out.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="sound-matcher-") as tmp:
        attachments = [] if opts.analyze_only else _extract_attachments(tools, tgt, Path(tmp))
        return _process(opts, tools, src, tgt, st, meta, enc, out, attachments, log, emit)


def _extract_attachments(tools: Tools, tgt: MediaInfo, tmp: Path) -> list[Attachment]:
    """Załączniki i okładki (attached_pic) celu do plików, bez rekompresji, aby dołączyć je do wyniku."""
    attachments = [attachment_from_stream(a, tmp / f"attachment{j}") for j, a in enumerate(tgt.attachments)]
    if attachments:
        dump = [arg for j, a in enumerate(attachments) for arg in (f"-dump_attachment:t:{j}", str(a.path))]
        run([tools.ffmpeg, "-nostdin", "-v", "error", "-y", *dump, "-i", str(tgt.path),
             "-t", "0", "-map", f"0:{tgt.main_video[0].index}", "-c", "copy", "-f", "null", "-"])
    for j, v in enumerate(v for v in tgt.video if v.attached_pic):
        cover = cover_from_stream(v, tmp / f"cover{j}")
        run([tools.ffmpeg, "-nostdin", "-v", "error", "-y", "-i", str(tgt.path), "-map", f"0:{v.index}",
             "-c", "copy", "-frames:v", "1", "-f", "image2", "-update", "1", str(cover.path)])
        attachments.append(cover)
    return attachments


def _process(opts: Options, tools: Tools, src: MediaInfo, tgt: MediaInfo, st: AudioStream, meta: TrackMeta,
             enc: Encoder, out: Path, attachments: list[Attachment], log: Log, emit: Listener) -> JobResult:
    diff = abs(src.duration - tgt.duration)
    if diff <= opts.tolerance and not opts.force:
        log(f"\nDługości są równe (różnica {diff:.3f} s ≤ {opts.tolerance} s): zwykły mux bez dopasowania.")
        log("  (--force wymusza pełną analizę)")
        if opts.analyze_only:
            return JobResult(None, "analysis")
        copy = can_copy_audio(st) and not opts.reencode
        log("Tryb: " + _mode_text(copy, st, enc, opts.codec))
        if copy:
            cmd = copy_command(tools.ffmpeg, tgt, src, opts.src_track, 0.0, meta, out, trim_to_target=False,
                               attachments=attachments)
        else:
            cmd = encode_command(tools.ffmpeg, tgt, src, opts.src_track, 0, [Piece("src", 0.0, tgt.duration)],
                                 1.0, opts.fill_gaps, meta, enc, out, attachments)
        _check_space(out, tgt, st, enc if not copy else None)
        out = _execute(cmd, tgt.duration, out, log, emit)
        _show_output(tools, out, tgt, log)
        return JobResult(out, "shortcut")

    if not tgt.audio:
        raise JobError("Plik z obrazem nie ma żadnej ścieżki audio, więc nie ma do czego dopasować dźwięku.")
    log(f"\nRóżnica długości {src.duration - tgt.duration:+.3f} s: analiza widma.")
    log("  dekodowanie audio…")
    src_audio = decode_mono(tools, src.path, opts.src_track, F.SR, src.duration,
                            stage_progress(emit, Stage.DECODE_SOURCE))
    tracks = [opts.ref_track] if opts.ref_track is not None else range(len(tgt.audio))
    progress = stage_progress(emit, Stage.DECODE_TARGET)
    targets = {i: decode_mono(tools, tgt.path, i, F.SR, tgt.duration, _part(progress, k, len(tracks)))
               for k, i in enumerate(tracks)}
    al = align(src_audio, targets, Params(max_shift=opts.max_shift), log=log,
               ref_track=opts.ref_track, duration=tgt.duration, emit=emit)
    emit(analysis_event(al))
    copy_ok = al.is_pure_offset() and can_copy_audio(st) and not opts.reencode
    print_report(al, tgt, opts.fill_gaps, log)
    log("Tryb: " + _mode_text(copy_ok, st, enc, opts.codec))
    if opts.analyze_only:
        return JobResult(None, "analysis", al)

    _check_space(out, tgt, st, None if copy_ok else enc)
    if copy_ok:
        # Po cięciu skopiowanego strumienia opóźnienie kodeka (np. priming AAC zapisany jako
        # CodecDelay) potrafi przesunąć dźwięk o kilkadziesiąt ms: mierzymy i poprawiamy.
        shift = 0.0
        for attempt in range(3):
            cmd = copy_command(tools.ffmpeg, tgt, src, opts.src_track, al.segments[0].offset, meta, out,
                               ts_shift=shift, attachments=attachments)
            written = _execute(cmd, tgt.duration, out, log, emit)
            res = verify(tools, written, al, log, emit)
            if res is None or abs(res[0]) <= 2.0 or attempt == 2:
                break
            shift -= res[0] / 1000.0
            log(f"  korekta znaczników czasu nowej ścieżki: {shift * 1000:+.1f} ms, ponowny mux")
        _show_output(tools, written, tgt, log)
        return JobResult(written, "copy", al, res)

    cmd = encode_command(tools.ffmpeg, tgt, src, opts.src_track, al.ref_track, al.pieces, al.speed,
                         opts.fill_gaps, meta, enc, out, attachments)
    out = _execute(cmd, tgt.duration, out, log, emit)
    _show_output(tools, out, tgt, log)
    res = verify(tools, out, al, log, emit) if opts.verify else None
    return JobResult(out, "encode", al, res)


def _part(on_progress: Callable[[float], None], k: int, n: int) -> Callable[[float], None]:
    """Postęp k-tej z n równych części etapu."""
    return lambda fraction: on_progress((k + min(1.0, fraction)) / n)


def analysis_event(al: Alignment) -> Analysis:
    def info(p: Piece) -> PieceInfo:
        if p.kind != "src":
            return PieceInfo(p.kind, float(p.t0), float(p.t1))
        return PieceInfo(p.kind, float(p.t0), float(p.t1), float(al.speed * p.t0 + p.offset),
                         float(al.speed * p.t1 + p.offset), float(p.offset), float(p.confidence))
    return Analysis(float(al.speed), al.ref_track, float(al.reliable_ratio), float(al.src_duration),
                    float(al.tgt_duration), tuple(info(p) for p in al.pieces))


def _describe(src: MediaInfo, tgt: MediaInfo, log: Log) -> None:
    log(f"Źródło dźwięku: {src.path.name}")
    log(f"  czas {fmt_time(src.duration)}, audio: " + "; ".join(a.describe() for a in src.audio))
    log(f"Plik z obrazem: {tgt.path.name}")
    hdr = tgt.hdr_description()
    log(f"  czas {fmt_time(tgt.duration)}, wideo: {', '.join(tgt.video_codecs) or 'brak'}"
        + (f" ({hdr})" if hdr else "") + ", audio: " + ("; ".join(a.describe() for a in tgt.audio) or "brak"))


def _mode_text(copy: bool, st: AudioStream, enc: Encoder, requested: str) -> str:
    if copy:
        return f"kopiowanie bez kompresji ({st.codec.upper()} {st.layout} bez zmian)"
    how = "auto: rodzina jak źródło" if requested == "auto" else "wybrany kodek"
    return f"kodowanie {enc.label} ({how})"


def print_report(al: Alignment, tgt: MediaInfo, fill_gaps: str, log: Log) -> None:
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
    gaps = [p for p in al.pieces if p.kind == "gap"]
    if gaps:
        fill = (f"oryginalny dźwięk celu, ścieżka {ref.describe()}" if fill_gaps == "original"
                else "cisza")
        log(f"Luki: {len(gaps)}, łącznie {sum(p.duration for p in gaps):.1f} s; wypełnienie: {fill}"
            + (" (--fill-gaps silence: cisza)" if fill_gaps == "original" else ""))


def _check_replaceable(out: Path) -> None:
    """Na Windows plik otwarty w odtwarzaczu nie da się zastąpić: sprawdzamy to przed długą pracą."""
    probe_name = out.with_name(out.name + ".sm-check")
    try:
        os.replace(out, probe_name)
    except OSError:
        raise JobError(f"Nie mogę nadpisać {out}: plik jest otwarty w innym programie (np. odtwarzaczu). "
                       "Zamknij go albo podaj inną nazwę (-o).") from None
    os.replace(probe_name, out)


def _execute(cmd: Command, duration: float, out: Path, log: Log, emit: Listener) -> Path:
    """Zapis przez plik .part; zwraca ścieżkę faktycznie zapisanego wyniku."""
    for w in cmd.warnings:
        log(f"UWAGA: {w}")
    part = part_path(out)
    args = list(cmd.args)
    args[-1] = str(part)
    log("\nZapis: " + str(out))
    try:
        try:
            run_ffmpeg_with_progress(args, duration, stage_progress(emit, Stage.MUX))
        except BaseException:
            part.unlink(missing_ok=True)
            raise
        try:
            os.replace(part, out)
            return out
        except OSError as e:
            # gotowego wyniku nie wyrzucamy: zostaje pod inną nazwą
            alt = out.with_name(out.stem + ".new.mkv")
            os.replace(part, alt)
            log(f"UWAGA: nie mogę zastąpić {out.name} ({e.strerror}); plik jest pewnie otwarty w innym "
                f"programie. Wynik zapisany jako {alt.name}.")
            return alt
    finally:
        for f in cmd.temp_files:
            f.unlink(missing_ok=True)


def _check_space(out: Path, tgt: MediaInfo, st: AudioStream, enc: Encoder | None) -> None:
    """Czy w katalogu wynikowym zmieści się kopia obrazu celu i nowa ścieżka (+2% zapasu)."""
    if enc is None:
        audio_bps = st.bit_rate or 1_500_000
    elif enc.codec == "flac":
        audio_bps = 48000 * 16 * max(2, st.channels)        # górne oszacowanie
    else:
        audio_bps = enc.kbps * 1000
    need = (tgt.size + audio_bps / 8 * tgt.duration) * 1.02
    free = shutil.disk_usage(out.parent).free
    if free < need:
        raise JobError(f"Za mało miejsca w {out.parent}: potrzeba ok. {need / 1e9:.1f} GB, "
                       f"wolne {free / 1e9:.1f} GB.")


def _show_output(tools, out: Path, tgt: MediaInfo, log: Log) -> None:
    info = probe(tools, out)
    log(f"Ścieżki w wyniku: wideo {', '.join(info.video_codecs)}; audio: "
        + "; ".join(a.describe() for a in info.audio))
    want, got = tgt.hdr_description(), info.hdr_description()
    if want:
        log(f"  {want}: " + ("zachowane" if want == got else f"UWAGA: w wyniku jest „{got or 'SDR'}”"))
    covers = sum(v.attached_pic for v in tgt.video)
    if covers and sum(v.attached_pic for v in info.video) < covers:
        log("  UWAGA: okładka z pliku z obrazem nie została przeniesiona.")


def verify(tools, out: Path, al: Alignment, log: Log, emit: Listener = ignore) -> tuple[float, float] | None:
    """Nowa ścieżka #1 vs skopiowana ścieżka referencyjna w tym samym pliku wynikowym.

    Porównanie wewnątrz jednego pliku nie zależy od tego, jak dana wersja ffmpeg ustala
    początek osi czasu (np. ujemny start AAC z CodecDelay).
    """
    log("Weryfikacja synchronizacji wyniku…")
    progress = stage_progress(emit, Stage.VERIFY)
    new_audio = decode_mono(tools, out, 0, F.SR, al.tgt_duration, _part(progress, 0, 2))
    ref_audio = decode_mono(tools, out, 1 + al.ref_track, F.SR, al.tgt_duration, _part(progress, 1, 2))
    res = residuals(new_audio, ref_audio, al.pieces)
    if not res:
        log("  brak pewnych fragmentów do pomiaru")
        return None
    ms = np.array([r[1] for r in res])
    a = np.abs(ms)
    log(f"  {len(res)} pomiarów: mediana {np.median(ms):+.1f} ms, |reszta| 95%: {np.percentile(a, 95):.1f} ms, "
        f"maks: {a.max():.1f} ms")
    # odcinki, w których kolejne pomiary zgodnie pokazują rozjazd > 40 ms (pojedyncze okna to zwykle szum)
    spans: list[list[tuple[float, float]]] = []
    for t, lag, _ in res:
        if abs(lag) <= 40:
            continue
        if spans and t - spans[-1][-1][0] <= 9.0 and np.sign(lag) == np.sign(spans[-1][-1][1]):
            spans[-1].append((t, lag))
        else:
            spans.append([(t, lag)])
    drifts = tuple(DriftSpan(float(sp[0][0] - 6), float(sp[-1][0] + 6), float(np.median([lag for _, lag in sp])))
                   for sp in spans if len(sp) >= 2)
    for d in drifts:
        log(f"  UWAGA: {fmt_time(d.t0)}–{fmt_time(d.t1)}: rozjazd ok. {d.ms:+.0f} ms. Sprawdź ten fragment ręcznie.")
    median, p95 = float(np.median(ms)), float(np.percentile(a, 95))
    emit(Verified(median, p95, drifts))
    return median, p95
