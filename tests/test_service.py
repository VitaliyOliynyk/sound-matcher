"""Tryb `--serve json`: odpowiedzi na pytania i zachowanie procesu."""
import json
import subprocess
import sys
from pathlib import Path

import pytest
from synth import make_media, music, write_wav

from sound_matcher import __version__, cli, service
from sound_matcher.argv import to_argv
from sound_matcher.batch import REVIEW_MS
from sound_matcher.pipeline import LOW_CONFIDENCE, Options
from sound_matcher.tools import ToolError, find_tools

try:
    TOOLS = find_tools()
except ToolError:
    TOOLS = None
needs_ffmpeg = pytest.mark.skipif(TOOLS is None, reason="brak ffmpeg")


def ask(method: str, **params) -> dict:
    """Pytanie i odpowiedź po przejściu przez JSON, tak jak widzi je drugi program."""
    line = json.dumps({"id": 7, "method": method, "params": params})
    response = json.loads(json.dumps(service.answer(line), ensure_ascii=False))
    assert response.pop("id") == 7
    return response


def plan(*pairs: dict, **options) -> dict:
    return ask("plan", pairs=[{k: str(v) for k, v in p.items()} for p in pairs], options=options)


# ---------------------------------------------------------------- pytania

def test_hello_describes_the_core():
    hello = ask("hello")["result"]
    assert hello["version"] == __version__
    assert (hello["low_confidence"], hello["review_ms"]) == (LOW_CONFIDENCE, REVIEW_MS)
    assert "auto" in hello["codecs"] and hello["defaults"]["codec"] == "auto"
    assert hello["defaults"]["source"] is None


def test_default_options_make_a_valid_plan(tmp_path):
    """Program nadrzędny odsyła opcje w tej samej postaci, w jakiej je dostał."""
    defaults = ask("hello")["result"]["defaults"]
    pair = {"source": str(tmp_path / "a.mp4"), "target": str(tmp_path / "b.mkv")}
    (task,) = ask("plan", pairs=[pair], options=defaults)["result"]
    a = cli.build_parser().parse_args(task["args"])
    assert a.events == "json"
    assert cli._options(a, a.source, a.target, a.out_dir) == Options(
        tmp_path / "a.mp4", tmp_path / "b.mkv", tmp_path / "out")


def test_tools_reports_the_folder_in_use(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "find_tools", lambda d: find_fake(d, tmp_path))
    assert ask("tools", ffmpeg_dir=str(tmp_path)) == {"result": str(tmp_path)}
    assert ask("tools", ffmpeg_dir="/nie ma") == {"result": None}


def find_fake(ffmpeg_dir, good: Path):
    if ffmpeg_dir != str(good):
        raise ToolError("brak")
    return type("T", (), {"ffmpeg": str(good / "ffmpeg"), "ffprobe": str(good / "ffprobe")})


@needs_ffmpeg
def test_probe(tmp_path):
    write_wav(tmp_path / "s.wav", music(2.0, 48000, seed=1), 48000)
    path = make_media(TOOLS.ffmpeg, tmp_path / "plik ą.mkv", [(tmp_path / "s.wav", "pol"), (tmp_path / "s.wav", "eng")], 2.0)
    info = ask("probe", path=str(path))["result"]
    assert info["duration"] == pytest.approx(2.0, abs=0.2) and info["size"] == path.stat().st_size
    assert info["video"] and info["hdr"] == ""
    assert [(s["index"], s["language"]) for s in info["audio"]] == [(0, "pol"), (1, "eng")]

    (tmp_path / "tekst.mkv").write_text("to nie film", encoding="utf-8")
    assert "umie odczytać ffmpeg" in ask("probe", path=str(tmp_path / "tekst.mkv"))["error"]


def test_probe_without_ffmpeg(monkeypatch, tmp_path):
    monkeypatch.setattr(service, "find_tools", lambda d: find_fake(d, tmp_path))
    assert "Nie znaleziono ffprobe" in ask("probe", path="x.mkv", ffmpeg_dir="/nie ma")["error"]


def test_read_csv(tmp_path):
    for name in ("a.mp4", "b.mkv"):
        (tmp_path / name).touch()
    good, bad = tmp_path / "dobra.csv", tmp_path / "zła.csv"
    good.write_text("źródło;obraz\na.mp4;b.mkv\n", encoding="utf-8")
    bad.write_text("a.mp4;nie-ma.mkv\n", encoding="utf-8")
    assert ask("read_csv", path=str(good))["result"] == [
        {"source": str(tmp_path / "a.mp4"), "target": str(tmp_path / "b.mkv")}]
    assert "nie-ma.mkv" in ask("read_csv", path=str(bad))["error"]


def test_window_has_the_current_constants():
    """Okno ma tę odpowiedź wbudowaną, żeby pokazać opcje bez czekania na konsolę."""
    hello = ask("hello")["result"]
    del hello["version"]
    saved = Path(__file__).parents[1] / "gui" / "src" / "core" / "console.json"
    assert json.loads(saved.read_text(encoding="utf-8")) == hello


# ---------------------------------------------------------------- plan

def test_plan_merges_shared_options_with_the_pair(tmp_path):
    a = {"source": tmp_path / "a.mp4", "target": tmp_path / "x.mkv", "name": "nowa"}
    (task,) = plan(a, codec="flac", out_dir=str(tmp_path / "wynik"), overwrite=True)["result"]
    out = tmp_path / "wynik" / "nowa.mkv"
    assert (task["output"], task["part"], task["exists"]) == (str(out), str(out.with_name("nowa.part.mkv")), False)
    assert task["args"] == [*to_argv(Options(tmp_path / "a.mp4", tmp_path / "x.mkv", tmp_path / "wynik", "nowa",
                                             codec="flac", overwrite=True)), "--events", "json"]


def test_home_folder_shortcut(tmp_path):
    (task,) = plan({"source": "~/a.mp4", "target": tmp_path / "x.mkv"}, out_dir="~/wynik", ffmpeg_dir="~/ff")["result"]
    assert task["output"] == str(Path.home() / "wynik" / "x.mkv")
    assert {str(Path.home() / "a.mp4"), f"--ffmpeg-dir={Path.home() / 'ff'}"} <= set(task["args"])


def test_plan_reports_existing_results(tmp_path):
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "x.mkv").touch()
    pairs = [{"source": tmp_path / "a.mp4", "target": tmp_path / f"{n}.mkv"} for n in "xy"]
    assert [t["exists"] for t in plan(*pairs)["result"]] == [True, False]
    assert [t["exists"] for t in plan(*pairs, analyze_only=True)["result"]] == [False, False]


def test_two_pairs_with_the_same_output(tmp_path):
    pairs = [{"source": tmp_path / f"{n}.mp4", "target": tmp_path / "x.mkv"} for n in "ab"]
    assert f"• a.mp4 i b.mp4 → {tmp_path / 'out' / 'x.mkv'}" in plan(*pairs)["error"]
    assert len(plan(*pairs, analyze_only=True)["result"]) == 2         # sama analiza nic nie zapisuje


# ---------------------------------------------------------------- proces

@pytest.mark.parametrize("line, wanted", [
    ("to nie json", None), ("[]", None), ('{"id": 3, "method": "obca"}', 3), ('{"id": 4, "method": "probe"}', 4),
    ('{"id": 5, "method": "plan", "params": {"pairs": [{"obce": 1}], "options": {}}}', 5)])
def test_bad_request_gets_an_error(line, wanted, capsys):
    response = service.answer(line)
    assert response["id"] == wanted and response["error"].startswith("Nieoczekiwany błąd")
    assert "Traceback" in capsys.readouterr().err


def test_process_answers_and_ends_with_stdin():
    requests = ["zepsute"] + [json.dumps({"id": k, "method": "hello"}) for k in range(20)]
    p = subprocess.run([sys.executable, "-m", "sound_matcher", "--serve", "json"], input="\n".join(requests).encode(),
                       capture_output=True, timeout=60)
    responses = [json.loads(line) for line in p.stdout.decode("utf-8").splitlines()]
    assert p.returncode == 0
    assert {r["id"] for r in responses} == {None, *range(20)}
