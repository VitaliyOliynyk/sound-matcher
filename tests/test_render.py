"""Wybór kodeka i parametrów kodowania (bez ffmpeg)."""
import pytest

from sound_matcher.probe import AudioStream
from sound_matcher.render import encoder_for


def stream(codec, channels=2, layout="", profile="", kbps=0, bits=0, sr=48000):
    return AudioStream(0, 0, codec, sr, channels, layout, "", "", 0, profile, kbps * 1000, bits)


@pytest.mark.parametrize("st, codec, rate, layout", [
    (stream("ac3", 2, "stereo", kbps=384), "ac3", "384k", "stereo"),
    (stream("ac3", 6, "5.1(side)", kbps=448), "ac3", "640k", "5.1(side)"),
    (stream("eac3", 6, "5.1(side)", kbps=768), "eac3", "768k", "5.1(side)"),
    (stream("dts", 6, "5.1(side)", profile="DTS", kbps=1509), "ac3", "640k", "5.1(side)"),
    (stream("aac", 2, "stereo", kbps=128), "aac", "256k", "stereo"),
    (stream("mp3", 2, "stereo", kbps=192), "aac", "256k", "stereo"),
])
def test_auto_keeps_codec_family(st, codec, rate, layout):
    enc = encoder_for("auto", st)
    assert (enc.codec, enc.layout) == (codec, layout)
    assert enc.args[enc.args.index("-b:a:0") + 1] == rate


def test_lossless_sources_become_flac():
    ma = encoder_for("auto", stream("dts", 8, "7.1", profile="DTS-HD MA"))
    assert (ma.codec, ma.layout) == ("flac", "7.1")
    assert "s32" in ma.args and "24" in ma.args
    pcm16 = encoder_for("auto", stream("pcm_s16le", 2, "stereo", bits=16))
    assert pcm16.codec == "flac" and "s16" in pcm16.args


def test_71_into_ac3_is_downmixed_with_warnings():
    enc = encoder_for("ac3", stream("truehd", 8, "7.1", profile="Dolby TrueHD + Dolby Atmos", sr=96000))
    assert (enc.codec, enc.layout, enc.sample_rate) == ("ac3", "5.1(side)", 48000)
    text = " ".join(enc.warnings)
    assert "5.1" in text and "Atmos" in text and "stratnie" in text


def test_bitrate_override():
    enc = encoder_for("eac3", stream("ac3", 6, "5.1(side)"), bitrate="448k")
    assert enc.args == ["-c:a:0", "eac3", "-b:a:0", "448k"]
