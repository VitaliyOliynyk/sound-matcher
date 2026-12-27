"""Opcje → argumenty → parser konsoli muszą dać te same opcje."""
from dataclasses import fields
from pathlib import Path

import pytest

from sound_matcher import cli
from sound_matcher.argv import to_argv
from sound_matcher.pipeline import Options

DEFAULT = Options(source=Path("/a.mp4"), target=Path("/b.mkv"))
FULL = Options(source=Path("/a/źródło.mp4"), target=Path("/b/obraz.mkv"), out_dir=Path("/wynik dir"), name="-x.mkv",
               force=True, analyze_only=True, tolerance=0.7, src_track=2, ref_track=0, fill_gaps="silence",
               reencode=True, codec="ac3", bitrate="448k", keep_sub_defaults=True, lang="pol", title="-Dubbing „A”",
               max_shift=120.0, verify=False, overwrite=True, ffmpeg_dir="/ff bin")


@pytest.mark.parametrize("opts", [FULL, DEFAULT], ids=["full", "default"])
def test_cli_restores_the_same_options(opts):
    a = cli.build_parser().parse_args(to_argv(opts))
    assert cli._options(a, a.source, a.target, a.out_dir) == opts


def test_full_options_differ_from_defaults_everywhere():
    """Nowe pole w Options musi trafić do to_argv: bez tego powyższy test by go nie zauważył."""
    assert [f.name for f in fields(Options) if getattr(FULL, f.name) == getattr(DEFAULT, f.name)] == []
