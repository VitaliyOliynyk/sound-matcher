"""Tryb `--events json` jako osobny proces: kolejność zdarzeń, błędy i anulowanie."""
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np
import pytest
from synth import dialog, make_media, music, write_wav

from sound_matcher import cli, protocol
from sound_matcher import events as E
from sound_matcher.tools import ToolError, find_tools

try:
    TOOLS = find_tools()
except ToolError:
    TOOLS = None
needs_ffmpeg = pytest.mark.skipif(TOOLS is None, reason="brak ffmpeg")

SR = 48000
D = 60.0


@pytest.fixture(scope="module")
def pair(tmp_path_factory) -> tuple[Path, Path]:
    """Cel bez fragmentu 25–31 s źródła: dwa segmenty, więc nowa ścieżka jest kodowana."""
    tmp = tmp_path_factory.mktemp("worker")
    m = music(D, SR, seed=5)
    x = np.concatenate([m[: 25 * SR], m[31 * SR:]])
    write_wav(tmp / "s.wav", m + dialog(D, SR, 1), SR)
    write_wav(tmp / "t.wav", x + dialog(len(x) / SR, SR, 2), SR)
    return (make_media(TOOLS.ffmpeg, tmp / "źródło.mp4", [(tmp / "s.wav", "pol")], D),
            make_media(TOOLS.ffmpeg, tmp / "obraz.mkv", [(tmp / "t.wav", "eng")], len(x) / SR, acodec="libmp3lame"))


class Worker:
    def __init__(self, *args, **kw):
        kw.setdefault("stdin", subprocess.PIPE)
        self.proc = subprocess.Popen([sys.executable, "-m", "sound_matcher", *map(str, args), "--events", "json"],
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kw)
        self.events: list = []

    def read(self, until=lambda e: False) -> None:
        """Czyta zdarzenia do pierwszego spełniającego `until` albo do końca. Każda linia musi być zdarzeniem."""
        for raw in self.proc.stdout:
            self.events.append(protocol.decode(raw.decode("utf-8")))
            if until(self.events[-1]):
                return

    def finish(self) -> int:
        self.read()
        return self.proc.wait(timeout=30)


@needs_ffmpeg
def test_events_of_a_full_job(pair, tmp_path):
    w = Worker(*pair, tmp_path)
    assert w.finish() == 0, w.proc.stderr.read()
    ev = w.events
    assert isinstance(ev[0], protocol.Hello) and ev[0].protocol == protocol.PROTOCOL
    assert ev[-1] == E.Finished("encode", str(tmp_path / "obraz.mkv"))

    stages = list(dict.fromkeys(e.stage for e in ev if isinstance(e, E.Progress)))
    assert stages == list(E.Stage)
    for s in stages[1:]:
        assert [e.fraction for e in ev if isinstance(e, E.Progress) and e.stage == s][-1] == 1.0

    (analysis,) = [e for e in ev if isinstance(e, E.Analysis)]
    src = [p for p in analysis.pieces if p.kind == "src"]
    assert [p.offset for p in src] == [pytest.approx(0, abs=0.05), pytest.approx(6, abs=0.05)]
    assert src[1].source_t0 == pytest.approx(src[1].t0 + 6, abs=0.05)
    (verified,) = [e for e in ev if isinstance(e, E.Verified)]
    assert verified.p95_ms < 25
    assert any("Wynik analizy" in e.text for e in ev if isinstance(e, E.Log))


@needs_ffmpeg
def test_failure_is_the_last_event(pair, tmp_path):
    (tmp_path / "obraz.mkv").write_bytes(b"stary wynik")
    w = Worker(*pair, tmp_path)
    assert w.finish() == 1
    assert isinstance(w.events[-1], E.Failed) and "już istnieje" in w.events[-1].message


@needs_ffmpeg
def test_devnull_stdin_does_not_cancel(pair, tmp_path):
    w = Worker(*pair, tmp_path, "--analyze-only", stdin=subprocess.DEVNULL)
    assert w.finish() == 0
    assert w.events[-1] == E.Finished("analysis")


def _send_cancel(w: Worker) -> None:
    w.proc.stdin.write(b"cancel\n")
    w.proc.stdin.flush()


def _close_stdin(w: Worker) -> None:
    w.proc.stdin.close()


@needs_ffmpeg
@pytest.mark.parametrize("stage", [E.Stage.SCAN, E.Stage.MUX])
@pytest.mark.parametrize("stop", [_send_cancel, _close_stdin])
def test_cancel_leaves_nothing_behind(pair, tmp_path, stage, stop):
    w = Worker(*pair, tmp_path)
    w.read(until=lambda e: isinstance(e, E.Progress) and e.stage == stage)
    t0 = time.monotonic()
    stop(w)
    assert w.finish() == 130
    assert time.monotonic() - t0 < 5
    assert w.events[-1] == E.Cancelled()
    assert list(tmp_path.iterdir()) == []


def test_events_mode_rejects_csv():
    with pytest.raises(SystemExit) as e:
        cli.main(["lista.csv", "--events", "json"])
    assert e.value.code == 2


# ---------------------------------------------------------------- proces potomny

def test_child_process_dies_with_the_listener():
    """Wyjątek słuchacza (np. JobCancelled) w trakcie pracy kończy proces potomny, a nie tylko odczyt."""
    from sound_matcher.tools import _streaming
    cmd = [sys.executable, "-c", "import time; print('x', flush=True); time.sleep(60)"]
    before = threading.active_count()
    t0 = time.monotonic()
    with pytest.raises(E.JobCancelled):
        with _streaming(cmd) as out:
            out.readline()
            raise E.JobCancelled
    assert time.monotonic() - t0 < 10
    assert threading.active_count() == before


def test_failed_child_reports_stderr():
    from sound_matcher.tools import _streaming
    with pytest.raises(ToolError, match="kodem 3:\nźle"):
        with _streaming([sys.executable, "-c",
                         "import sys; sys.stderr.buffer.write('źle'.encode()); sys.exit(3)"]) as out:
            out.read()
