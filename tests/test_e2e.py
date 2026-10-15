"""Testy całego przebiegu z prawdziwym ffmpeg: kontenery MKV, MP4, AVI."""
from pathlib import Path

import numpy as np
import pytest
from synth import dialog, make_media, music, speedup, write_wav

from sound_matcher import features as F
from sound_matcher.align import residuals
from sound_matcher.pipeline import JobResult, Options, run_job
from sound_matcher.probe import probe
from sound_matcher.tools import ToolError, decode_mono, find_tools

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


def wav(tmp: Path, name: str, x: np.ndarray, dlg_seed: int) -> Path:
    p = tmp / f"{name}.wav"
    write_wav(p, x + dialog(len(x) / SR, SR, dlg_seed), SR)
    return p


@pytest.fixture
def source(tmp_path: Path) -> Path:
    w = wav(tmp_path, "src", M[: int(D * SR)], 1)
    return make_media(TOOLS.ffmpeg, tmp_path / "zrodlo PL’.mp4", [(w, "und")], D)


def target(tmp_path: Path, ext: str, x: np.ndarray, **kw) -> Path:
    dur = len(x) / SR
    eng = wav(tmp_path, "eng", x, 2)
    rus = wav(tmp_path, "rus", x, 3)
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
