"""Gotowy program w prawdziwym oknie: `docker build --target app-tests .`"""
import os
import re
import subprocess
from pathlib import Path

import pytest

from sound_matcher.tools import find_tools
from synth import dialog, make_media, music, write_wav
from window.webdriver import Window, wait

APP = os.environ.get("SOUND_MATCHER_APP")
pytestmark = pytest.mark.skipif(not APP, reason="brak SOUND_MATCHER_APP (programu okna do sprawdzenia)")
SR = 48000
ROW = "//*[@role='row'][@id]"


@pytest.fixture(scope="module")
def media(tmp_path_factory) -> tuple[Path, Path]:
    tmp = tmp_path_factory.mktemp("pliki ą")
    ffmpeg, m = find_tools().ffmpeg, music(60, SR, seed=8)
    write_wav(tmp / "s.wav", m + dialog(60, SR, 1), SR)
    write_wav(tmp / "t.wav", m[2 * SR:] + dialog(58, SR, 2), SR)
    return (make_media(ffmpeg, tmp / "źródło PL.mp4", [(tmp / "s.wav", "pol")], 60),
            make_media(ffmpeg, tmp / "obraz.mkv", [(tmp / "t.wav", "ger"), (tmp / "t.wav", "eng")], 58, acodec="ac3"))


@pytest.fixture(autouse=True)
def settings(tmp_path, monkeypatch) -> Path:
    """Każdy test zaczyna z domyślnymi ustawieniami."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    return tmp_path / "config" / "sound-matcher" / "gui-tauri.json"


@pytest.fixture
def window(settings):
    with Window(APP) as w:
        yield w
        wait(consoles)                          # sprawdzenie niżej naprawdę widzi procesy konsoli
    wait(lambda: not consoles())                # żaden nie zostaje po zamknięciu okna


def consoles() -> str:
    return subprocess.run(["pgrep", "-af", "sound-matcher .*--(events|serve)"], capture_output=True, text=True).stdout


def add_pair(w: Window, media) -> None:
    w.button("Dodaj parę")
    w.type("Źródło dźwięku", str(media[0]))
    w.type("Plik z obrazem", str(media[1]))
    w.click("//dialog//button[@type='submit' and not(@disabled)]")
    w.element(ROW)


def test_full_run_and_cancel(window, media, tmp_path):
    add_pair(window, media)
    window.type("Katalog wynikowy", str(tmp_path / "wynik"))
    window.button("Start")
    wait(lambda: "Gotowe" in window.text(ROW), timeout=90)
    output = tmp_path / "wynik" / "obraz.mkv"
    assert output.stat().st_size > 1000
    assert "Dźwięk skopiowany" in window.text(ROW)
    [offset] = re.findall(r"([+-]\d+,\d+) s", window.text("//table[@aria-label='Odcinki']"))
    assert float(offset.replace(",", ".")) == pytest.approx(2, abs=0.03)
    window.button("Dziennik")
    assert "Wynik analizy" in window.text("//pre")

    # drugi raz: pytanie o istniejący wynik, a potem przerwanie
    before = output.read_bytes()
    window.button("Start")
    window.button("Nadpisz")
    window.button("Przerwij")
    wait(lambda: "Przerwane" in window.text(ROW))
    assert output.read_bytes() == before
    assert [p.name for p in output.parent.iterdir()] == ["obraz.mkv"]


def test_settings_survive_a_restart(settings, tmp_path):
    with Window(APP) as first:
        first.type("Katalog wynikowy", str(tmp_path / "ąę"))
        wait(lambda: "ąę" in settings.read_text(encoding="utf-8"), errors=(OSError,))
    with Window(APP) as second:
        field = "//input[@aria-label='Katalog wynikowy']"
        assert second.js("return arguments[0].value", second.element(field)) == str(tmp_path / "ąę")


def test_nothing_sticks_out(window):
    """Panel i okno mieszczą się bez poziomego przewijania, także w najmniejszym rozmiarze."""
    for size in ((1240, 860), (940, 600)):
        window.resize(*size)
        assert window.js("""return [...document.querySelectorAll('body, main, aside, header')]
            .filter(e => e.scrollWidth > e.clientWidth + 1).map(e => e.tagName)""") == []
