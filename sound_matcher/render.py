"""Budowa poleceń ffmpeg: mux z kopiowaniem albo render dopasowanej ścieżki + mux."""
from __future__ import annotations

import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .align import Piece
from .probe import AudioStream, MediaInfo

MKV_AUDIO_COPY = {"aac", "mp3", "mp2", "ac3", "eac3", "dts", "flac", "opus", "vorbis", "truehd", "alac"}
MKV_SUBS_COPY = {"subrip", "ass", "ssa", "dvd_subtitle", "hdmv_pgs_subtitle", "dvb_subtitle", "webvtt"}
SUBS_TO_SRT = {"mov_text", "text"}
FADE = 0.010
INLINE_GRAPH_LIMIT = 8000
PRESEEK = 2.0
# oś czasu wg znaczników (cisza tam, gdzie audio zaczyna się później niż plik), od zera
TIMELINE = "aresample=async=1:first_pts=0"


@dataclass
class TrackMeta:
    language: str
    title: str | None


@dataclass
class Command:
    args: list[str]
    warnings: list[str] = field(default_factory=list)
    temp_files: list[Path] = field(default_factory=list)


def can_copy_audio(st: AudioStream) -> bool:
    return st.codec in MKV_AUDIO_COPY or st.codec.startswith("pcm_")


def aac_bitrate(channels: int) -> str:
    return {1: "128k", 2: "256k", 6: "512k", 8: "640k"}.get(channels, f"{min(96 * channels, 640)}k")


def _target_input(tgt: MediaInfo) -> list[str]:
    # AVI i MKV w trybie VfW (np. XviD) mają pakiety bez PTS; genpts uzupełnia tylko brakujące
    return ["-fflags", "+genpts", "-i", str(tgt.path)]


def _output_args(tgt: MediaInfo, meta: TrackMeta, new_audio: str, out: Path) -> tuple[list[str], list[str]]:
    """Mapowanie strumieni: wideo celu, nowa ścieżka jako audio #1, reszta audio, napisy, załączniki."""
    warn: list[str] = []
    args = ["-map", "0:v?", "-map", new_audio, "-map", "0:a?"]
    codec_args = ["-c", "copy"]
    k = 0
    for j, codec in enumerate(tgt.subtitle_codecs):
        if codec in MKV_SUBS_COPY:
            args += ["-map", f"0:s:{j}"]
        elif codec in SUBS_TO_SRT:
            args += ["-map", f"0:s:{j}"]
            codec_args += [f"-c:s:{k}", "srt"]
        else:
            warn.append(f"Napisy #{j} ({codec}) pominięte – MKV ich nie obsługuje.")
            continue
        k += 1
    if tgt.attachments:
        args += ["-map", "0:t"]
    for i, vc in enumerate(tgt.video_codecs):
        if vc == "mpeg4":           # XviD/DivX: rozpakowanie "packed B-frames", strumień bez zmian jakości
            codec_args += [f"-bsf:v:{i}", "mpeg4_unpack_bframes"]
    meta_args = ["-map_metadata", "0", "-map_chapters", "0",
                 "-metadata:s:a:0", f"language={meta.language}",
                 "-disposition:a:0", "default"]
    if meta.title is not None:
        meta_args += ["-metadata:s:a:0", f"title={meta.title}"]
    for i in range(1, len(tgt.audio) + 1):
        meta_args += [f"-disposition:a:{i}", "-default"]
    return args + codec_args + meta_args + ["-f", "matroska", str(out)], warn


def copy_command(ffmpeg: str, tgt: MediaInfo, src: MediaInfo, src_track: int, offset: float,
                 meta: TrackMeta, out: Path, trim_to_target: bool = True, ts_shift: float = 0.0) -> Command:
    """Mux bez ponownego kodowania; src = t + offset (offset > 0: odcinamy początek źródła).

    ts_shift: dodatkowa korekta znaczników czasu nowej ścieżki (np. opóźnienie kodeka po cięciu).
    """
    src_in: list[str] = []
    if offset > 0:
        src_in += ["-ss", f"{offset:.6f}"]
        if ts_shift:
            src_in += ["-itsoffset", f"{ts_shift:.6f}"]
    elif -offset + ts_shift:
        src_in += ["-itsoffset", f"{-offset + ts_shift:.6f}"]
    if trim_to_target:
        src_in += ["-t", f"{tgt.duration - max(0.0, -offset):.6f}"]
    args = [ffmpeg, "-y", *_target_input(tgt), *src_in, "-i", str(src.path)]
    out_args, warn = _output_args(tgt, meta, f"1:a:{src_track}", out)
    out_args[out_args.index("-c") + 2:out_args.index("-c") + 2] = ["-copypriorss:a:0", "0"]
    return Command(args + out_args, warn)


def _seek_input(path: Path, start: float, length: float) -> tuple[list[str], float]:
    """Zgrubne przewinięcie wejścia (dokładne cięcie robi atrim); zwraca (argumenty, start względny).

    Bez -ss przy samym początku pliku: tam przewijanie gubi priming kodera (np. AAC w MP4).
    """
    x = max(0.0, start - PRESEEK)
    args = (["-ss", f"{x:.6f}"] if x > 0 else []) + ["-t", f"{start - x + length + 0.5:.6f}", "-i", str(path)]
    return args, start - x


def encode_command(ffmpeg: str, tgt: MediaInfo, src: MediaInfo, src_track: int, ref_track: int,
                   pieces: list[Piece], speed: float, fill_gaps: str, meta: TrackMeta,
                   bitrate: str | None, out: Path) -> Command:
    st = src.audio[src_track]
    sr, layout = st.sample_rate, st.layout
    fmt = f"aformat=sample_fmts=fltp:sample_rates={sr}:channel_layouts={layout}"
    inputs: list[str] = []
    chains: list[str] = []
    labels: list[str] = []
    n_in = 1
    total = len(pieces)
    for k, pc in enumerate(pieces):
        n = round(pc.t1 * sr) - round(pc.t0 * sr)
        if n <= 0:
            continue
        fades = []
        f = min(FADE, pc.duration / 2)
        if k > 0:
            fades.append(f"afade=t=in:d={f:.4f}")
        if k < total - 1:
            fades.append(f"afade=t=out:st={n / sr - f:.6f}:d={f:.4f}")
        tail = ["apad", f"atrim=end_sample={n}", *fades, "asetpts=PTS-STARTPTS"]
        if pc.kind == "src":
            u0 = speed * pc.t0 + pc.offset
            lead = 0
            if u0 < 0:                  # segment zaczyna się przed początkiem źródła: dopełniamy ciszą
                lead = round(-u0 / speed * sr)
                u0 = 0.0
            args, rel = _seek_input(src.path, u0, pc.duration * speed)
            inputs += args
            chain = [f"[{n_in}:a:{src_track}]{TIMELINE}", f"atrim=start={rel:.6f}", "asetpts=PTS-STARTPTS"]
            if abs(speed - 1.0) > 1e-12:
                hi = 192000
                chain += [f"aresample={hi}:resampler=soxr:precision=28",
                          f"asetrate={round(hi * speed)}",
                          f"aresample={sr}:resampler=soxr:precision=28"]
            if lead:
                chain.append(f"adelay=delays={lead}S:all=1")
            chain += [fmt, *tail]
            n_in += 1
        elif fill_gaps == "original" and tgt.audio:
            args, rel = _seek_input(tgt.path, pc.t0, pc.duration)
            inputs += args
            chain = [f"[{n_in}:a:{ref_track}]{TIMELINE}", f"atrim=start={rel:.6f}", "asetpts=PTS-STARTPTS",
                     f"aresample={sr}", fmt, *tail]
            n_in += 1
        else:
            chain = [f"anullsrc=r={sr}:cl={layout}", fmt, *tail]
        label = f"p{k}"
        chains.append(",".join(chain) + f"[{label}]")
        labels.append(f"[{label}]")
    if len(labels) == 1:
        graph = ";".join(chains).replace(f"{labels[0]}", "[aout]")
    else:
        graph = ";".join(chains) + ";" + "".join(labels) + f"concat=n={len(labels)}:v=0:a=1[aout]"

    cmd = Command([])
    if len(graph) > INLINE_GRAPH_LIMIT:
        tmp = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8")
        tmp.write(graph)
        tmp.close()
        cmd.temp_files.append(Path(tmp.name))
        graph_args = ["-/filter_complex", tmp.name]
    else:
        graph_args = ["-filter_complex", graph]
    out_args, warn = _output_args(tgt, meta, "[aout]", out)
    i = out_args.index("-c") + 2
    out_args[i:i] = ["-c:a:0", "aac", "-b:a:0", bitrate or aac_bitrate(st.channels)]
    cmd.args = [ffmpeg, "-y", *_target_input(tgt), *inputs, *graph_args, *out_args]
    cmd.warnings = warn
    return cmd
