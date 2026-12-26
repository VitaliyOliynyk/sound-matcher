"""Zdarzenia zadania, protokół JSON i konsolowy słuchacz postępu."""
import json
import subprocess
import sys

import pytest

from sound_matcher import events as E
from sound_matcher import protocol
from sound_matcher.cli import ConsoleReporter

PIECES = (E.PieceInfo("src", 0.0, 30.0, 1.5, 31.5, 1.5, 0.8), E.PieceInfo("gap", 30.0, 31.0))


@pytest.mark.parametrize("event", [
    protocol.Hello(protocol.PROTOCOL, "1.2.3"),
    E.Progress(E.Stage.MUX, 0.25),
    E.Progress(E.Stage.PROBE),
    E.Log("„zażółć”\ndruga linia"),
    E.Analysis(1.0, 1, 0.9, 90.0, 88.0, PIECES),
    E.Verified(-0.5, 3.2, (E.DriftSpan(10.0, 40.0, 55.0),)),
    E.Finished("copy", "C:\\Filmy\\wynik.mkv"),
    E.Finished("analysis"),
    E.Failed("coś poszło źle"),
    E.Cancelled(),
], ids=lambda e: type(e).__name__)
def test_protocol_round_trip(event):
    line = protocol.encode(event)
    assert "\n" not in line and isinstance(json.loads(line)["event"], str)
    assert protocol.decode(line) == event


@pytest.mark.parametrize("line", ["", "tekst", "[1]", "{}", '{"event": "inne"}', '{"event": "log"}',
                                  '{"event": "progress", "stage": "nieznany"}'])
def test_protocol_rejects_garbage(line):
    with pytest.raises(protocol.ProtocolError):
        protocol.decode(line)


def test_stage_progress_is_throttled_and_clamped():
    got = []
    report = E.stage_progress(got.append, E.Stage.SCAN)
    for f in (-1, 0.0, 0.0001, 0.5, 0.50001, 2.0, 3.0):
        report(f)
    assert [e.fraction for e in got] == [None, 0.0, 0.5, 1.0]


def test_console_progress(capsys):
    console = ConsoleReporter()
    for e in (E.Progress(E.Stage.MUX), E.Progress(E.Stage.MUX, 0.101), E.Progress(E.Stage.MUX, 0.105),
              E.Log("x"), E.Progress(E.Stage.MUX, 1.0)):
        console(e)
    assert capsys.readouterr().out == "\r  mux:  10%\r  mux: gotowe      \n"


def test_console_log_does_not_stick_to_progress(capsys):
    console = ConsoleReporter()
    console(E.Progress(E.Stage.SCAN, 0.5))
    console.log("wiersz")
    console.log("następny")
    assert capsys.readouterr().out == "\r  skan:  50%\r" + " " * 12 + "\rwiersz\nnastępny\n"


def test_console_does_not_load_gui():
    """Zależności idą tylko od GUI do rdzenia: konsola działa bez Qt."""
    code = ("import sys, sound_matcher.cli; "
            "bad = [m for m in sys.modules if m.startswith(('PySide6', 'sound_matcher.gui'))]; sys.exit(str(bad) if bad else 0)")
    assert subprocess.run([sys.executable, "-c", code], stdin=subprocess.DEVNULL).returncode == 0
