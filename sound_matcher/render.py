"""Budowa poleceń ffmpeg: mux z kopiowaniem albo render dopasowanej ścieżki + mux."""
from __future__ import annotations

import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .align import Piece
from .probe import AttachmentStream, AudioStream, MediaInfo, VideoStream

MKV_AUDIO_COPY = {"aac", "mp3", "mp2", "ac3", "eac3", "dts", "flac", "opus", "vorbis", "truehd", "alac"}
MKV_SUBS_COPY = {"subrip", "ass", "ssa", "dvd_subtitle", "hdmv_pgs_subtitle", "dvb_subtitle", "webvtt"}
SUBS_TO_SRT = {"mov_text", "text"}
FADE = 0.010
INLINE_GRAPH_LIMIT = 8000
PRESEEK = 2.0
# Napisy są rzadkie, a ffmpeg czeka na najbardziej opóźnioną ścieżkę: czyta wtedy tylko jej plik, wstrzymuje wejście
# z nowym dźwiękiem i po 10 s różnicy zapisuje obraz bez niego. Dlatego napisy mają osobne wejście.
# W tych formatach ffmpeg liczy początek pliku z używanych ścieżek i osobne wejście przesunęłoby napisy;
# zostają w głównym, a muxer dłużej czeka na dźwięk (obraz z tego czasu trzyma w pamięci).
SHARED_SUBS_FORMATS = {"mpegts", "mpeg", "ogg"}
SHARED_SUBS_WAIT = 300                  # s
# oś czasu wg znaczników (cisza tam, gdzie audio zaczyna się później niż plik), od zera
TIMELINE = "aresample=async=1:first_pts=0"

CODECS = ("auto", "aac", "ac3", "eac3", "flac")
LOSSLESS = {"truehd", "mlp", "flac", "alac"}
AC3_RATES = (192, 224, 256, 320, 384, 448, 512, 576, 640)
DOLBY_RATES = (32000, 44100, 48000)
DEFAULT_KBPS = {
    "aac": {1: 128, 2: 256, 6: 512, 8: 640},
    "ac3": {1: 192, 2: 384, 6: 640},
    "eac3": {1: 192, 2: 256, 6: 768},
}
IMAGE_MIME = {"mjpeg": ("image/jpeg", "jpg"), "png": ("image/png", "png"), "webp": ("image/webp", "webp")}


@dataclass
class TrackMeta:
    language: str
    title: str | None
    keep_sub_defaults: bool = False     # False: z napisów zdejmujemy flagę "default" (forced zostaje)


@dataclass
class Encoder:
    """Ustawienia kodowania nowej ścieżki."""
    codec: str
    layout: str
    sample_rate: int
    args: list[str]                     # opcje dla wyjściowego strumienia a:0
    label: str                          # np. "AC3 stereo 384k"
    kbps: int = 0                       # 0 dla FLAC
    warnings: list[str] = field(default_factory=list)


@dataclass
class Attachment:
    """Załącznik albo okładka celu wyciągnięta do pliku; w wyniku trafia jako załącznik MKV."""
    path: Path
    filename: str
    mimetype: str


def cover_from_stream(v: VideoStream, path: Path) -> Attachment:
    mime, ext = IMAGE_MIME.get(v.codec, ("image/jpeg", "jpg"))
    return Attachment(path, _file_name(v.filename) or f"cover.{ext}", v.mimetype or mime)


def attachment_from_stream(a: AttachmentStream, path: Path) -> Attachment:
    return Attachment(path, _file_name(a.filename) or path.name, a.mimetype or "application/octet-stream")


def _file_name(tag: str) -> str:
    """Sama nazwa: ffmpeg na Windows zapisuje w tagu załącznika całą ścieżkę pliku."""
    return tag.replace("\\", "/").rsplit("/", 1)[-1]


@dataclass
class Command:
    args: list[str]
    warnings: list[str] = field(default_factory=list)
    temp_files: list[Path] = field(default_factory=list)


def can_copy_audio(st: AudioStream) -> bool:
    return st.codec in MKV_AUDIO_COPY or st.codec.startswith("pcm_")


def is_lossless(st: AudioStream) -> bool:
    return st.codec in LOSSLESS or st.codec.startswith("pcm_") or (st.codec == "dts" and "MA" in st.profile)


def choose_codec(requested: str, st: AudioStream) -> str:
    """auto = rodzina jak źródło: AC3/E-AC3 zostają, DTS -> AC3, bezstratne -> FLAC, reszta -> AAC."""
    if requested != "auto":
        return requested
    if is_lossless(st):
        return "flac"
    if st.codec in ("ac3", "eac3"):
        return st.codec
    if st.codec == "dts":
        return "ac3"
    return "aac"


def _kbps(codec: str, channels: int, src_kbps: int) -> int:
    table = DEFAULT_KBPS[codec]
    base = table.get(channels) or table[min(table, key=lambda c: abs(c - channels))]
    k = max(base, src_kbps)
    if codec == "ac3":
        return next((r for r in AC3_RATES if r >= k), AC3_RATES[-1])
    if codec == "eac3":
        return min(k, 1536)
    return min(k, max(base, 160 * channels))


def encoder_for(requested: str, st: AudioStream, bitrate: str | None = None) -> Encoder:
    codec = choose_codec(requested, st)
    layout, channels, sr = st.layout, st.channels, st.sample_rate
    warn: list[str] = []
    if codec in ("ac3", "eac3"):
        if channels > 6:
            warn.append(f"{codec.upper()} obsługuje maks. 5.1: ścieżka {st.layout} zostanie zmiksowana do 5.1.")
            layout, channels = "5.1(side)", 6
        if sr not in DOLBY_RATES:
            sr = 48000
    if "atmos" in st.profile.lower():
        warn.append("Kodowanie usuwa Dolby Atmos (zostaje sam dźwięk kanałowy).")
    if is_lossless(st) and codec != "flac":
        warn.append(f"Bezstratne źródło ({st.codec}) zostanie zakodowane stratnie ({codec.upper()}).")
    if codec == "flac":
        hi_res = is_lossless(st) and st.bits_per_raw_sample != 16
        args = ["-c:a:0", "flac", "-sample_fmt:a:0", "s32" if hi_res else "s16"]
        if hi_res:
            args += ["-bits_per_raw_sample:a:0", "24"]
        return Encoder("flac", layout, sr, args, f"FLAC {layout} {'24' if hi_res else '16'}-bit", 0, warn)
    if bitrate:
        kbps = int(float(bitrate.lower().rstrip("k")))
        rate = bitrate
    else:
        kbps = _kbps(codec, channels, st.bit_rate // 1000)
        rate = f"{kbps}k"
    args = ["-c:a:0", codec, "-b:a:0", rate]
    return Encoder(codec, layout, sr, args, f"{codec.upper()} {layout} {rate}", kbps, warn)


def _target_input(tgt: MediaInfo) -> list[str]:
    # AVI i MKV w trybie VfW (np. XviD) mają pakiety bez PTS; genpts uzupełnia tylko brakujące
    return ["-fflags", "+genpts", "-i", str(tgt.path)]


def _subs_input(tgt: MediaInfo, n: int) -> tuple[list[str], int]:
    """Osobne wejście n z napisami celu; zwraca (argumenty, numer wejścia, z którego brać napisy)."""
    kept = any(s.codec in MKV_SUBS_COPY | SUBS_TO_SRT for s in tgt.subtitles)
    if not kept or tgt.format_name in SHARED_SUBS_FORMATS:
        return [], 0
    return _target_input(tgt), n


def _output_args(tgt: MediaInfo, meta: TrackMeta, new_audio: str, out: Path, subs_input: int,
                 attachments: list[Attachment]) -> tuple[list[str], list[str]]:
    """Mapowanie: główne wideo celu, nowa ścieżka jako audio #1, reszta audio, napisy, załączniki i okładki."""
    warn: list[str] = []
    main = tgt.main_video
    args: list[str] = []
    for v in main:
        args += ["-map", f"0:{v.index}"]
    args += ["-map", new_audio, "-map", "0:a?"]
    codec_args = ["-c", "copy"]
    meta_args = ["-map_metadata", "0", "-map_chapters", "0",
                 "-metadata:s:a:0", f"language={meta.language}",
                 "-disposition:a:0", "default"]
    k = 0
    for j, sub in enumerate(tgt.subtitles):
        if sub.codec in MKV_SUBS_COPY:
            args += ["-map", f"{subs_input}:s:{j}"]
        elif sub.codec in SUBS_TO_SRT:
            args += ["-map", f"{subs_input}:s:{j}"]
            codec_args += [f"-c:s:{k}", "srt"]
        else:
            warn.append(f"Napisy #{j} ({sub.codec}) pominięte – MKV ich nie obsługuje.")
            continue
        if not meta.keep_sub_defaults and sub.default:
            meta_args += [f"-disposition:s:{k}", "-default"]
        k += 1
    if k and subs_input == 0:
        codec_args += ["-max_interleave_delta", str(SHARED_SUBS_WAIT * 1_000_000)]
    # Załączniki z plików, a nie przez -map: na ścieżkę bez pakietów ffmpeg czekałby do końca filmu (jak na napisy),
    # a okładkę (attached_pic) muxer MKV zapisałby jako zwykłą ścieżkę wideo.
    for t, a in enumerate(attachments):
        args += ["-attach", str(a.path)]
        meta_args += [f"-metadata:s:t:{t}", f"mimetype={a.mimetype}", f"-metadata:s:t:{t}", f"filename={a.filename}"]
    for i, v in enumerate(main):
        if v.codec == "mpeg4":              # XviD/DivX: rozpakowanie "packed B-frames", bez rekompresji
            codec_args += [f"-bsf:v:{i}", "mpeg4_unpack_bframes"]
    if meta.title is not None:
        meta_args += ["-metadata:s:a:0", f"title={meta.title}"]
    for i in range(1, len(tgt.audio) + 1):
        meta_args += [f"-disposition:a:{i}", "-default"]
    return args + codec_args + meta_args + ["-f", "matroska", str(out)], warn


def copy_command(ffmpeg: str, tgt: MediaInfo, src: MediaInfo, src_track: int, offset: float,
                 meta: TrackMeta, out: Path, trim_to_target: bool = True, ts_shift: float = 0.0,
                 attachments: list[Attachment] = ()) -> Command:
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
    subs_args, subs_input = _subs_input(tgt, 2)
    args = [ffmpeg, "-y", *_target_input(tgt), *src_in, "-i", str(src.path), *subs_args]
    out_args, warn = _output_args(tgt, meta, f"1:a:{src_track}", out, subs_input, list(attachments))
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
                   enc: Encoder, out: Path, attachments: list[Attachment] = ()) -> Command:
    sr, layout = enc.sample_rate, enc.layout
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
    subs_args, subs_input = _subs_input(tgt, n_in)
    out_args, warn = _output_args(tgt, meta, "[aout]", out, subs_input, list(attachments))
    i = out_args.index("-c") + 2
    out_args[i:i] = enc.args
    cmd.args = [ffmpeg, "-y", *_target_input(tgt), *inputs, *subs_args, *graph_args, *out_args]
    cmd.warnings = enc.warnings + warn
    return cmd
