"""Tryb wsadowy: odczyt listy CSV, argumenty CLI i przebieg listy z prawdziwym ffmpeg."""
from pathlib import Path

import numpy as np
import pytest
from synth import dialog, make_media, music, write_wav

from sound_matcher import batch, cli
from sound_matcher.batch import plan_outputs, plural, read_csv
from sound_matcher.pipeline import JobError, Options, resolve_output
from sound_matcher.tools import ToolError, find_tools


def touch(*paths: Path) -> None:
    for p in paths:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"")


def pairs(rows) -> list[tuple[str, str]]:
    return [(r.source.name, r.target.name) for r in rows]


@pytest.fixture
def media(tmp_path: Path) -> Path:
    touch(*(tmp_path / n for n in ("a.mp4", "b.mkv", "c.mp4", "d.mkv", "Film, The.mp4", "Film.mkv")))
    return tmp_path


# ---------------------------------------------------------------- odczyt listy

def test_semicolon_and_comma(media):
    (media / "s.csv").write_text("a.mp4;b.mkv\nc.mp4 ; d.mkv\n", encoding="utf-8")
    (media / "c.csv").write_text("a.mp4,b.mkv\nc.mp4, d.mkv\n", encoding="utf-8")
    for name in ("s.csv", "c.csv"):
        rows = read_csv(media / name)
        assert pairs(rows) == [("a.mp4", "b.mkv"), ("c.mp4", "d.mkv")]
        assert [r.line for r in rows] == [1, 2]


def test_comma_in_name(media):
    (media / "s.csv").write_text("Film, The.mp4;Film.mkv\na.mp4;b.mkv\n", encoding="utf-8")
    assert pairs(read_csv(media / "s.csv")) == [("Film, The.mp4", "Film.mkv"), ("a.mp4", "b.mkv")]
    (media / "q.csv").write_text('"Film, The.mp4",Film.mkv\n', encoding="utf-8")
    assert pairs(read_csv(media / "q.csv")) == [("Film, The.mp4", "Film.mkv")]
    # jedna para: oba separatory dają 2 kolumny, wygrywa ten, przy którym pliki istnieją
    (media / "one.csv").write_text("Film, The.mp4;Film.mkv\n", encoding="utf-8")
    assert pairs(read_csv(media / "one.csv")) == [("Film, The.mp4", "Film.mkv")]


def test_header_comments_blank_lines_trailing_columns(media):
    (media / "l.csv").write_text("źródło;obraz\n\n# komentarz\na.mp4;b.mkv;;\n  \nc.mp4;d.mkv\n", encoding="utf-8")
    rows = read_csv(media / "l.csv")
    assert pairs(rows) == [("a.mp4", "b.mkv"), ("c.mp4", "d.mkv")]
    assert [r.line for r in rows] == [4, 6]


@pytest.mark.parametrize("encoding", ["utf-8-sig", "cp1250"])
def test_excel_encodings(tmp_path, encoding):
    touch(tmp_path / "Żółć.mp4", tmp_path / "Gęś.mkv")
    (tmp_path / "l.csv").write_bytes("Źródło;Obraz\r\nŻółć.mp4;Gęś.mkv\r\n".encode(encoding))
    assert pairs(read_csv(tmp_path / "l.csv")) == [("Żółć.mp4", "Gęś.mkv")]


def test_relative_paths(tmp_path, monkeypatch):
    lists = tmp_path / "listy"
    touch(lists / "a.mp4", tmp_path / "in" / "b.mkv")
    (lists / "l.csv").write_text("a.mp4;in/b.mkv\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    rows = read_csv(Path("listy/l.csv"))
    assert rows[0].source.resolve() == (lists / "a.mp4").resolve()      # względem katalogu listy
    assert rows[0].target.resolve() == (tmp_path / "in" / "b.mkv").resolve()   # względem bieżącego


def test_errors_name_the_lines(media):
    (media / "m.csv").write_text("a.mp4;b.mkv\nbrak.mp4;d.mkv\nc.mp4;tez-brak.mkv\n", encoding="utf-8")
    with pytest.raises(JobError) as e:
        read_csv(media / "m.csv")
    assert "wiersz 2" in str(e.value) and "brak.mp4" in str(e.value)
    assert "wiersz 3" in str(e.value) and "tez-brak.mkv" in str(e.value)
    (media / "k.csv").write_text("a.mp4;b.mkv\nc.mp4;d.mkv;x.mkv\nc.mp4\n", encoding="utf-8")
    with pytest.raises(JobError, match="2 kolumny") as e:
        read_csv(media / "k.csv")
    assert "wiersz 2: jest kolumn: 3" in str(e.value) and "wiersz 3: jest kolumn: 1" in str(e.value)
    (media / "e.csv").write_text("# tylko komentarz\n\n", encoding="utf-8")
    with pytest.raises(JobError, match="żadnej pary"):
        read_csv(media / "e.csv")


def test_duplicate_outputs(media):
    touch(media / "x" / "b.mkv")
    (media / "d.csv").write_text("a.mp4;b.mkv\nc.mp4;x/b.mkv\n", encoding="utf-8")
    rows = read_csv(media / "d.csv")
    with pytest.raises(JobError, match="wiersze 1 i 2"):
        plan_outputs(rows, Options(Path(), Path(), media / "out"))


def test_default_out_dir(tmp_path):
    assert resolve_output(Options(tmp_path / "a.mp4", tmp_path / "b.mp4")) == Path("out") / "b.mkv"


def test_plural():
    assert [plural(n, "para", "pary", "par") for n in (1, 2, 5, 12, 22, 25)] == \
        ["1 para", "2 pary", "5 par", "12 par", "22 pary", "25 par"]


@pytest.mark.parametrize("argv", [["l.csv", "out", "inne"], ["l.csv", "--name", "x.mkv"], ["a.mp4"]])
def test_cli_argument_errors(argv):
    with pytest.raises(SystemExit) as e:
        cli.main(argv)
    assert e.value.code == 2


# ---------------------------------------------------------------- przebieg listy (ffmpeg)

try:
    TOOLS = find_tools()
except ToolError:
    TOOLS = None
needs_ffmpeg = pytest.mark.skipif(TOOLS is None, reason="brak ffmpeg")

SR = 48000
D = 60.0


def make_pair(tmp: Path, k: int) -> tuple[Path, Path]:
    m = music(D + 5, SR, seed=10 + k)
    src_wav, tgt_wav = tmp / f"s{k}.wav", tmp / f"t{k}.wav"
    write_wav(src_wav, m[: int(D * SR)] + dialog(D, SR, 1), SR, 2)
    x = m[int(1.5 * SR): int(D * SR)]
    write_wav(tgt_wav, x + dialog(len(x) / SR, SR, 2), SR, 2)
    src = make_media(TOOLS.ffmpeg, tmp / "in" / f"zrodlo {k}.mp4", [(src_wav, "und")], D)
    tgt = make_media(TOOLS.ffmpeg, tmp / "in" / f"obraz {k}.mkv", [(tgt_wav, "eng")], len(x) / SR,
                     acodec="libmp3lame")
    return src, tgt


@needs_ffmpeg
def test_batch_runs_skips_and_continues_after_error(tmp_path, monkeypatch, capsys):
    (tmp_path / "in").mkdir()
    (s1, t1), (s2, t2) = make_pair(tmp_path, 1), make_pair(tmp_path, 2)
    (tmp_path / "lista.csv").write_text(f"źródło;obraz\nin/{s1.name};in/{t1.name}\nin/{s2.name};in/{t2.name}\n",
                                        encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    out = tmp_path / "out"                      # domyślny katalog wynikowy

    assert cli.main(["lista.csv"]) == 0
    assert sorted(p.name for p in out.iterdir()) == ["obraz 1.mkv", "obraz 2.mkv"]
    assert "OK: 2" in capsys.readouterr().out

    # ponowne uruchomienie: gotowe wyniki są pomijane
    assert cli.main(["lista.csv"]) == 0
    assert "pominięte: 2" in capsys.readouterr().out

    # błąd jednej pozycji nie zatrzymuje listy
    real = batch.run_job

    def failing(opts, *a, **kw):
        if opts.target.name == t1.name:
            raise JobError("testowy błąd")
        return real(opts, *a, **kw)
    monkeypatch.setattr(batch, "run_job", failing)
    (out / "obraz 2.mkv").unlink()
    assert cli.main(["lista.csv", "-y"]) == 1
    text = capsys.readouterr().out
    assert "BŁĄD: testowy błąd" in text and "błędy: 1" in text and "OK: 1" in text
    assert (out / "obraz 2.mkv").exists()
