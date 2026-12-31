"""Testy całego przebiegu z prawdziwym ffmpeg: kontenery MKV, MP4, AVI."""
import subprocess
from pathlib import Path

import numpy as np
import pytest
from synth import FONT_MIME, dialog, make_cover, make_media, make_sup, music, speedup, write_wav

from sound_matcher import features as F
from sound_matcher import render
from sound_matcher.align import residuals
from sound_matcher.pipeline import JobResult, Options, run_job
from sound_matcher.probe import probe
from sound_matcher.tools import ToolError, decode_mono, find_tools, run

SR = 48000
D = 90.0

try:
    TOOLS = find_tools()
except ToolError:
    TOOLS = None
pytestmark = pytest.mark.skipif(TOOLS is None, reason="brak ffmpeg")

M = music(D + 10, SR, seed=3)


def quiet(_msg: str) -> None:
    pass


def wav(tmp: Path, name: str, x: np.ndarray, dlg_seed: int, channels: int = 2) -> Path:
    p = tmp / f"{name}.wav"
    write_wav(p, x + dialog(len(x) / SR, SR, dlg_seed), SR, channels)
    return p


@pytest.fixture
def source(tmp_path: Path) -> Path:
    w = wav(tmp_path, "src", M[: int(D * SR)], 1)
    return make_media(TOOLS.ffmpeg, tmp_path / "zrodlo PL’.mp4", [(w, "und")], D)


def target(tmp_path: Path, ext: str, x: np.ndarray, channels: int = 2, **kw) -> Path:
    dur = len(x) / SR
    eng = wav(tmp_path, "eng", x, 2, channels)
    rus = wav(tmp_path, "rus", x, 3, channels)
    return make_media(TOOLS.ffmpeg, tmp_path / f"cel{ext}", [(rus, "rus"), (eng, "eng")], dur, **kw)


def srt(tmp_path: Path) -> Path:
    p = tmp_path / "sub.srt"
    p.write_text("1\n00:00:01,000 --> 00:00:03,000\nTest\n", encoding="utf-8")
    return p


def sync_p95_ms(res: JobResult) -> float:
    """Synchronizacja wewnątrz wyniku: nowa ścieżka #1 vs skopiowany oryginał (ścieżka referencyjna)."""
    new = decode_mono(TOOLS, res.output, 0, F.SR)
    orig = decode_mono(TOOLS, res.output, 1 + res.alignment.ref_track, F.SR)
    r = residuals(new, orig, res.alignment.pieces)
    assert len(r) >= 3
    return float(np.percentile(np.abs([x[1] for x in r]), 95))


def check_layout(out: Path, tgt: Path, new_codec: str) -> None:
    """Wideo jak w celu, nowa ścieżka jako audio #1 (pol), dalej oryginalne ścieżki w tej samej kolejności."""
    info, orig = probe(TOOLS, out), probe(TOOLS, tgt)
    assert info.video_codecs == orig.video_codecs == ["mpeg4"]
    assert info.audio[0].codec == new_codec
    assert info.audio[0].language == "pol"
    assert [(a.codec, a.language) for a in info.audio[1:]] == [(a.codec, a.language) for a in orig.audio]


def test_offset_into_mkv_is_copied(tmp_path, source):
    tgt = target(tmp_path, ".mkv", M[int(1.5 * SR): int((D - 0.5) * SR)], acodec="libmp3lame",
                 srt=srt(tmp_path))
    res = run_job(Options(source, tgt, tmp_path / "out"), log=quiet)
    assert res.mode == "copy"
    check_layout(res.output, tgt, "aac")
    assert probe(TOOLS, res.output).subtitle_codecs == ["subrip"]
    assert res.residual_ms is not None and res.residual_ms[1] < 25


def test_cut_into_avi_is_encoded(tmp_path, source):
    x = np.concatenate([M[: int(30 * SR)], M[int(36 * SR): int(D * SR)]])
    tgt = target(tmp_path, ".avi", x, acodec="libmp3lame")
    res = run_job(Options(source, tgt, tmp_path / "out"), log=quiet)
    assert res.mode == "encode"
    # MP3 w AVI gra z opóźnieniem kodera (~20 ms); dopasowujemy do tego, co faktycznie słychać
    assert [p.offset for p in res.alignment.segments] == [pytest.approx(0.0, abs=0.03), pytest.approx(6.0, abs=0.03)]
    check_layout(res.output, tgt, "aac")
    assert res.residual_ms is not None and res.residual_ms[1] < 25


def test_mp4_target_with_mov_text(tmp_path, source):
    tgt = target(tmp_path, ".mp4", M[int(2.0 * SR): int(D * SR)], srt=srt(tmp_path), scodec="mov_text")
    res = run_job(Options(source, tgt, tmp_path / "out"), log=quiet)
    assert res.mode == "copy"
    check_layout(res.output, tgt, "aac")
    assert probe(TOOLS, res.output).subtitle_codecs == ["subrip"]


def test_equal_durations_shortcut_and_force(tmp_path, source):
    tgt = target(tmp_path, ".mkv", M[: int(D * SR)], acodec="libmp3lame")
    res = run_job(Options(source, tgt, tmp_path / "out"), log=quiet)
    assert res.mode == "shortcut" and res.alignment is None
    check_layout(res.output, tgt, "aac")
    res = run_job(Options(source, tgt, tmp_path / "out", force=True, overwrite=True), log=quiet)
    assert res.mode == "copy"
    # MP3: zależnie od wersji ffmpeg opóźnienie kodera (~23 ms) bywa kompensowane albo nie
    assert res.alignment.segments[0].offset == pytest.approx(0.0, abs=0.03)


def test_existing_output_requires_overwrite(tmp_path, source):
    from sound_matcher.pipeline import JobError
    tgt = target(tmp_path, ".mkv", M[: int(D * SR)], acodec="libmp3lame")
    run_job(Options(source, tgt, tmp_path / "out"), log=quiet)
    with pytest.raises(JobError):
        run_job(Options(source, tgt, tmp_path / "out"), log=quiet)


def test_pal_speed_is_resampled(tmp_path, source):
    tgt = target(tmp_path, ".mkv", speedup(M[int(2.0 * SR): int(D * SR)], 3125, 2997), acodec="libmp3lame")
    res = run_job(Options(source, tgt, tmp_path / "out"), log=quiet)
    assert res.mode == "encode"
    assert res.alignment.speed == pytest.approx(25 / 23.976, rel=1e-12)
    check_layout(res.output, tgt, "aac")
    assert sync_p95_ms(res) < 25


def test_target_audio_starting_after_video(tmp_path, source):
    tgt = target(tmp_path, ".mkv", M[int(1.0 * SR): int(D * SR)], acodec="libmp3lame", audio_delay=0.3)
    res = run_job(Options(source, tgt, tmp_path / "out", reencode=True), log=quiet)
    assert res.alignment.segments[0].offset == pytest.approx(0.7, abs=0.01)
    assert sync_p95_ms(res) < 25


# ---------------------------------------------------------------- wielokanałowość

@pytest.fixture
def source51(tmp_path: Path) -> Path:
    w = wav(tmp_path, "src51", M[: int(D * SR)], 1, channels=6)
    return make_media(TOOLS.ffmpeg, tmp_path / "zrodlo51.mkv", [(w, "pol")], D, acodec="ac3", abitrate="448k")


def target51(tmp_path: Path, x: np.ndarray, **kw) -> Path:
    return target(tmp_path, ".mkv", x, channels=6, acodec="eac3", abitrate="384k", **kw)


def cut(a: float, b: float) -> np.ndarray:
    """Materiał źródła bez fragmentu [a, b): w celu jest cięcie, więc trzeba kodować."""
    return np.concatenate([M[: int(a * SR)], M[int(b * SR): int(D * SR)]])


def new_track(res: JobResult):
    return probe(TOOLS, res.output).audio[0]


def test_51_offset_is_copied(tmp_path, source51):
    tgt = target51(tmp_path, M[int(1.5 * SR): int(D * SR)])
    res = run_job(Options(source51, tgt, tmp_path / "out"), log=quiet)
    assert res.mode == "copy"
    a = new_track(res)
    assert (a.codec, a.channels) == ("ac3", 6)
    check_layout(res.output, tgt, "ac3")
    assert res.residual_ms is not None and res.residual_ms[1] < 25


def test_51_cut_auto_keeps_ac3(tmp_path, source51):
    tgt = target51(tmp_path, cut(30, 36))
    res = run_job(Options(source51, tgt, tmp_path / "out"), log=quiet)
    assert res.mode == "encode"
    a = new_track(res)
    assert (a.codec, a.channels, a.bit_rate) == ("ac3", 6, 640000)
    assert sync_p95_ms(res) < 25


@pytest.mark.parametrize("codec", ["flac", "eac3"])
def test_51_explicit_codec(tmp_path, source51, codec):
    tgt = target51(tmp_path, cut(30, 36))
    res = run_job(Options(source51, tgt, tmp_path / "out", codec=codec), log=quiet)
    a = new_track(res)
    assert (a.codec, a.channels) == (codec, 6)
    assert sync_p95_ms(res) < 25


def test_stereo_source_into_51_target_with_gap(tmp_path, source):
    other = music(8, SR, seed=42)
    x = np.concatenate([M[: int(40 * SR)], other[: int(6 * SR)], M[int(40 * SR): int(D * SR)]])
    tgt = target51(tmp_path, x)
    res = run_job(Options(source, tgt, tmp_path / "out"), log=quiet)
    assert [p.kind for p in res.alignment.pieces] == ["src", "gap", "src"]
    a = new_track(res)
    assert (a.codec, a.channels) == ("aac", 2)          # źródło stereo zostaje stereo
    assert sync_p95_ms(res) < 25


def test_cover_and_subtitle_flags(tmp_path, source):
    cover = make_cover(TOOLS.ffmpeg, tmp_path / "cover.jpg")
    tgt = target(tmp_path, ".mkv", M[int(1.0 * SR): int(D * SR)], acodec="libmp3lame",
                 srt=srt(tmp_path), sub_disposition="default+forced", cover=cover)
    assert any(v.attached_pic for v in probe(TOOLS, tgt).video)
    res = run_job(Options(source, tgt, tmp_path / "out"), log=quiet)
    info = probe(TOOLS, res.output)
    assert not info.video[0].attached_pic                 # główne wideo pierwsze
    assert len(info.main_video) == 1                      # okładka nie jest drugą ścieżką wideo
    assert sum(v.attached_pic for v in info.video) == 1   # tylko załącznikiem
    assert (info.subtitles[0].forced, info.subtitles[0].default) == (True, False)
    res = run_job(Options(source, tgt, tmp_path / "out", overwrite=True, keep_sub_defaults=True), log=quiet)
    assert probe(TOOLS, res.output).subtitles[0].default


def test_filter_graph_from_file(tmp_path, source, monkeypatch):
    monkeypatch.setattr(render, "INLINE_GRAPH_LIMIT", 0)
    tgt = target(tmp_path, ".mkv", cut(30, 36), acodec="libmp3lame")
    res = run_job(Options(source, tgt, tmp_path / "out"), log=quiet)
    assert res.mode == "encode"
    assert sync_p95_ms(res) < 25


# ---------------------------------------------------------------- rozłożenie ścieżek w pliku (płynne odtwarzanie)

def packets(path: Path) -> list[tuple[int, float]]:
    """(indeks strumienia, czas) wszystkich pakietów w kolejności, w jakiej leżą w pliku."""
    lines = run([TOOLS.ffprobe, "-v", "error", "-show_entries", "packet=stream_index,pts_time", "-of", "csv=p=0",
                 str(path)]).stdout.decode().split()
    rows = [line.split(",")[:2] for line in lines]
    return [(int(i), float(t)) for i, t in rows if t != "N/A"]


def interleave_lag(out: Path) -> float:
    """O ile sekund najdalej nowa ścieżka jest w pliku za obrazem.

    Odtwarzacz sieciowy musi wczytać z wyprzedzeniem cały ten obraz, zanim zagra dźwięk; inaczej staje.
    """
    new = probe(TOOLS, out).audio[0].index
    shown = lag = 0.0
    for i, t in packets(out):
        if i == 0:
            shown = max(shown, t)
        elif i == new:
            lag = max(lag, shown - t)
    return lag


# przesunięcie początku źródła -> kopiowanie; cięcie w środku -> kodowanie
MODES = [("copy", M[int(1.5 * SR): int(D * SR)]), ("encode", np.concatenate([M[: 30 * SR], M[36 * SR: int(D * SR)]]))]


@pytest.mark.parametrize("mode, x, ext, scodec", [(*MODES[0], ".mkv", None), (*MODES[1], ".mkv", None),
                                                  (*MODES[0], ".mp4", "mov_text")], ids=["copy", "encode", "mp4"])
def test_sparse_subtitles_do_not_delay_new_track(tmp_path, source, mode, x, ext, scodec):
    tgt = target(tmp_path, ext, x, acodec="libmp3lame", srt=srt(tmp_path), scodec=scodec)
    res = run_job(Options(source, tgt, tmp_path / "out"), log=quiet)
    assert res.mode == mode
    info = probe(TOOLS, res.output)
    assert info.subtitle_codecs == ["subrip"]
    assert [t for i, t in packets(res.output) if i == info.audio[-1].index + 1] == [pytest.approx(1.0, abs=0.05)]
    assert interleave_lag(res.output) < 2


@pytest.mark.parametrize("mode, x", MODES, ids=["copy", "encode"])
def test_attachments_do_not_delay_new_track(tmp_path, source, mode, x):
    font = tmp_path / "Czcionka ąę.ttf"
    font.write_bytes(bytes(range(256)) * 20)
    cover = make_cover(TOOLS.ffmpeg, tmp_path / "cover.jpg")
    tgt = target(tmp_path, ".mkv", x, acodec="libmp3lame", srt=srt(tmp_path), font=font, cover=cover)
    res = run_job(Options(source, tgt, tmp_path / "out"), log=quiet)
    assert res.mode == mode
    info = probe(TOOLS, res.output)
    assert [(a.filename, a.mimetype) for a in info.attachments] == [(font.name, FONT_MIME)]
    assert [v.filename for v in info.video if v.attached_pic] == ["cover.jpg"]
    dumped = tmp_path / "dumped"
    run([TOOLS.ffmpeg, "-nostdin", "-v", "error", "-dump_attachment:t:0", str(dumped), "-i", str(res.output),
         "-t", "0", "-map", "0:v:0", "-c", "copy", "-f", "null", "-"])
    assert dumped.read_bytes() == font.read_bytes()
    assert interleave_lag(res.output) < 2


def test_transport_stream_keeps_subtitle_times(tmp_path, source):
    """W .ts ffmpeg liczy początek pliku z używanych ścieżek: same napisy przesunęłyby się na zero."""
    plain = target(tmp_path, ".mkv", M[int(1.5 * SR): int(D * SR)], acodec="libmp3lame")
    times = [3.0, 5.0, 70.0]
    sup = make_sup(tmp_path / "sub.sup", times)
    tgt = tmp_path / "cel.ts"
    subprocess.run([TOOLS.ffmpeg, "-nostdin", "-v", "error", "-y", "-i", str(plain), "-itsoffset", str(times[0]),
                    "-i", str(sup), "-map", "0", "-map", "1", "-c:v", "mpeg2video", "-c:a", "ac3", "-c:s", "copy",
                    "-mpegts_m2ts_mode", "1", "-f", "mpegts", str(tgt)], check=True, timeout=120)
    assert probe(TOOLS, tgt).subtitle_codecs == ["hdmv_pgs_subtitle"]
    res = run_job(Options(source, tgt, tmp_path / "out"), log=quiet)
    subs = probe(TOOLS, res.output).audio[-1].index + 1
    shown = [t for i, t in packets(res.output) if i == subs]
    assert shown[::2] == [pytest.approx(t, abs=0.1) for t in times]
    assert interleave_lag(res.output) < 2


# ---------------------------------------------------------------- plik wynikowy zablokowany (np. otwarty w odtwarzaczu)

def _deny_replace(monkeypatch, when):
    from sound_matcher import pipeline
    real = pipeline.os.replace

    def fake(src, dst, *a, **kw):
        if when(Path(src), Path(dst)):
            raise PermissionError(13, "Odmowa dostępu")
        return real(src, dst, *a, **kw)
    monkeypatch.setattr(pipeline.os, "replace", fake)


def test_locked_output_is_detected_before_work(tmp_path, source, monkeypatch):
    from sound_matcher.pipeline import JobError
    tgt = target(tmp_path, ".mkv", M[int(1.5 * SR): int(D * SR)], acodec="libmp3lame")
    first = run_job(Options(source, tgt, tmp_path / "out"), log=quiet).output
    _deny_replace(monkeypatch, lambda s, d: s == first)
    with pytest.raises(JobError, match="otwarty"):
        run_job(Options(source, tgt, tmp_path / "out", overwrite=True), log=quiet)


def test_finished_output_is_kept_when_replace_fails(tmp_path, source, monkeypatch):
    tgt = target(tmp_path, ".mkv", M[int(1.5 * SR): int(D * SR)], acodec="libmp3lame")
    _deny_replace(monkeypatch, lambda s, d: s.name.endswith(".part.mkv") and d.name == "cel.mkv")
    res = run_job(Options(source, tgt, tmp_path / "out"), log=quiet)
    assert res.output.name == "cel.new.mkv" and res.output.exists()
    assert not list((tmp_path / "out").glob("*.part.mkv"))
    assert res.residual_ms is not None and res.residual_ms[1] < 25
