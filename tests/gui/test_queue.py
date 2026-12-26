"""Kolejka, proces roboczy i kontroler, bez okien."""
import time
from dataclasses import fields, replace
from pathlib import Path

import pytest

pytest.importorskip("PySide6", reason="testy okna wymagają dodatku gui")
pytest.importorskip("pytestqt", reason="testy okna wymagają grupy gui-dev")

from sound_matcher import cli
from sound_matcher.gui import worker_client
from sound_matcher.gui.job import Job, State
from sound_matcher.gui.job_args import to_argv, worker_command
from sound_matcher.gui.settings import DEFAULTS, Settings
from sound_matcher.pipeline import Options, part_path


def jobs(tmp: Path, *scenarios: str) -> list[Job]:
    return [Job(tmp / f"{s}-{i}.mp4", tmp / f"obraz {i}.mkv") for i, s in enumerate(scenarios)]


def run(qtbot, controller, **kw) -> None:
    with qtbot.waitSignal(controller.queue.drained, timeout=20000):
        controller.start(**kw)


# ---------------------------------------------------------------- opcje

FULL = Options(source=Path("/a/źródło.mp4"), target=Path("/b/obraz.mkv"), out_dir=Path("/wynik dir"), name="-x.mkv",
               force=True, analyze_only=True, tolerance=0.7, src_track=2, ref_track=0, fill_gaps="silence",
               reencode=True, codec="ac3", bitrate="448k", keep_sub_defaults=True, lang="pol", title="-Dubbing „A”",
               max_shift=120.0, verify=False, overwrite=True, ffmpeg_dir="/ff bin")


@pytest.mark.parametrize("opts", [FULL, Options(source=Path("/a.mp4"), target=Path("/b.mkv"))], ids=["full", "default"])
def test_cli_restores_the_same_options(opts):
    a = cli.build_parser().parse_args(to_argv(opts))
    assert cli._options(a, a.source, a.target, a.out_dir) == opts


def test_full_options_differ_from_defaults_everywhere():
    """Nowe pole w Options musi trafić do to_argv: bez tego powyższy test by go nie zauważył."""
    assert [f.name for f in fields(Options) if getattr(FULL, f.name) == getattr(DEFAULTS, f.name)] == []


def test_settings_round_trip(settings):
    assert settings.options() == DEFAULTS
    opts = replace(DEFAULTS, out_dir=Path("/x/ą"), codec="flac", verify=False, max_shift=90.0, ffmpeg_dir="/ff")
    settings.save_options(replace(opts, overwrite=True, analyze_only=True, name="x"))
    assert settings.options() == opts                 # bez ustawień pojedynczego przebiegu


@pytest.mark.parametrize("saved", ["{zepsute", "[]", '{"codec": "nieznany", "obce": 1}'])
def test_damaged_settings_fall_back_to_defaults(settings, saved):
    settings._store.setValue("options", saved)
    assert Settings(settings._store).options() == DEFAULTS


def test_worker_is_a_console_program():
    assert Path(worker_command()[0]).stem.lower() == "python"


# ---------------------------------------------------------------- przebieg

def test_list_runs_in_order_and_survives_errors(qtbot, controller, tmp_path):
    controller.add(*jobs(tmp_path, "ok", "fail", "crash", "weak"))
    order = []
    controller.queue.job_changed.connect(lambda j: order.append(j) if j.active and j not in order else None)
    run(qtbot, controller)
    ok, fail, crash, weak = controller.model.jobs
    assert order == controller.model.jobs
    assert [j.state for j in controller.model.jobs] == [State.DONE, State.FAILED, State.FAILED, State.DONE]
    assert ok.log == ["„start” zażółć", "druga linia"]
    assert ok.analysis and ok.verified.p95_ms == 1.2 and not ok.suspicious
    assert fail.message.startswith("Brak dopasowania")
    assert "kod 7" in crash.message and "coś się wysypało" in crash.message
    assert weak.suspicious


def test_start_runs_only_pairs_without_result(qtbot, controller, tmp_path):
    controller.add(*jobs(tmp_path, "ok", "fail"))
    run(qtbot, controller)
    first = controller.model.jobs[0].result
    run(qtbot, controller)
    assert controller.model.jobs[0].result is first             # gotowa para nie liczy się drugi raz


def test_start_after_analysis_saves_the_file(qtbot, controller, tmp_path):
    controller.add(*jobs(tmp_path, "ok"))
    run(qtbot, controller, analyze_only=True)
    assert controller.model.jobs[0].result.mode == "analysis"
    run(qtbot, controller)
    assert controller.model.jobs[0].result.mode == "encode"


def test_cancel_stops_current_and_keeps_the_rest_waiting(qtbot, controller, tmp_path):
    controller.add(*jobs(tmp_path, "slow", "ok"))
    controller.start()
    job = controller.model.jobs[0]
    qtbot.waitUntil(lambda: job.fraction == 0.5, timeout=10000)
    with qtbot.waitSignal(controller.queue.running_changed, timeout=10000):
        controller.cancel()
        assert job.state is State.CANCELLING
    assert [j.state for j in controller.model.jobs] == [State.CANCELLED, State.WAITING]


def test_removed_pair_leaves_the_queue(qtbot, controller, tmp_path):
    controller.add(*jobs(tmp_path, "slow", "ok", "ok"))
    controller.start()
    first, second, third = controller.model.jobs
    assert controller.queue.is_waiting(second) and not controller.queue.is_waiting(first)
    controller.remove([first, second])                          # trwająca para zostaje
    assert controller.model.jobs == [first, third]
    started = []
    controller.queue.job_changed.connect(lambda j: started.append(j) if j.active else None)
    qtbot.waitUntil(lambda: first.fraction == 0.5, timeout=10000)
    with qtbot.waitSignal(controller.queue.drained, timeout=15000):
        controller.queue._client.cancel()                       # kończy tylko bieżącą parę
    assert second not in started and second.state is State.WAITING
    assert third.state is State.DONE


def test_deaf_process_is_killed_and_part_file_removed(qtbot, controller, tmp_path, monkeypatch):
    monkeypatch.setattr(worker_client, "CANCEL_TIMEOUT_MS", 300)
    controller.add(*jobs(tmp_path, "deaf"))
    job = controller.model.jobs[0]
    controller.start()
    part = part_path(tmp_path / "out" / job.target.name)
    part.parent.mkdir()
    part.write_bytes(b"x")
    qtbot.waitUntil(lambda: job.fraction == 0.5, timeout=10000)
    t0 = time.monotonic()
    with qtbot.waitSignal(controller.queue.running_changed, timeout=10000):
        controller.cancel()
    assert time.monotonic() - t0 < 8
    assert job.state is State.CANCELLED and not part.exists()


def test_missing_program_is_reported(qtbot, controller, tmp_path):
    controller.queue._command = lambda o: [str(tmp_path / "nie-ma-mnie")]
    controller.add(*jobs(tmp_path, "ok", "ok"))
    running = []
    controller.queue.running_changed.connect(running.append)
    run(qtbot, controller)
    assert running == [True, False]
    assert controller.model.jobs[1].state is State.FAILED
    assert "Nie mogę uruchomić" in controller.model.jobs[0].message


# ---------------------------------------------------------------- istniejące wyniki

@pytest.fixture
def one_done(controller, tmp_path):
    controller.add(*jobs(tmp_path, "ok", "ok"))
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "obraz 0.mkv").write_bytes(b"stary")
    return controller


def test_existing_output_question_can_stop_the_start(one_done, dialogs, tmp_path):
    one_done.start()
    assert dialogs.asked == [[tmp_path / "out" / "obraz 0.mkv"]]
    assert not one_done.queue.running


def test_existing_output_is_skipped(qtbot, one_done, dialogs):
    dialogs.overwrite = False
    run(qtbot, one_done)
    assert [j.state for j in one_done.model.jobs] == [State.SKIPPED, State.DONE]


def test_existing_output_is_overwritten(qtbot, one_done, dialogs):
    dialogs.overwrite = True
    run(qtbot, one_done)
    assert all(j.result.output.endswith("|1") for j in one_done.model.jobs)


def test_analysis_does_not_ask_about_outputs(qtbot, one_done, dialogs):
    run(qtbot, one_done, analyze_only=True)
    assert dialogs.asked == []


def test_two_pairs_with_the_same_output(controller, dialogs, tmp_path):
    a, b = jobs(tmp_path, "ok", "ok")
    b.target = a.target
    controller.add(a, b)
    controller.start()
    assert not controller.queue.running and "obraz 0.mkv" in dialogs.errors[0]


def test_csv(controller, dialogs, tmp_path):
    for name in ("a.mp4", "b.mkv"):
        (tmp_path / name).touch()
    good, bad = tmp_path / "dobra.csv", tmp_path / "zła.csv"
    good.write_text("źródło;obraz\na.mp4;b.mkv\n", encoding="utf-8")
    bad.write_text("a.mp4;nie-ma.mkv\n", encoding="utf-8")
    assert controller.load_csv(good) and not controller.load_csv(bad)
    assert [(j.source, j.target) for j in controller.model.jobs] == [(tmp_path / "a.mp4", tmp_path / "b.mkv")]
    assert "nie-ma.mkv" in dialogs.errors[0]
