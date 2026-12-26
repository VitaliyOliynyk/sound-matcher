"""Okna: stan przycisków, oś czasu, okno pary i pełny przebieg z ffmpeg."""
from pathlib import Path

import pytest

pytest.importorskip("PySide6", reason="testy okna wymagają dodatku gui")
pytest.importorskip("pytestqt", reason="testy okna wymagają grupy gui-dev")

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QFont, QWheelEvent
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton, QScrollArea
from synth import dialog, make_media, music, write_wav

from sound_matcher.events import Analysis, DriftSpan, Finished, PieceInfo, Verified
from sound_matcher.gui import texts
from sound_matcher.gui.controller import Controller
from sound_matcher.gui.job import Job, State
from sound_matcher.gui.settings import DEFAULTS
from sound_matcher.gui.style import theme
from sound_matcher.gui.views.main_window import MainWindow
from sound_matcher.gui.views.options_panel import OptionsPanel
from sound_matcher.gui.views.pair_dialog import PairDialog, guess_roles
from sound_matcher.gui.views.timeline import LANE, LINK, TOP, Timeline
from sound_matcher.gui.views.widgets import IconLabel
from sound_matcher.tools import ToolError, find_tools

try:
    TOOLS = find_tools()
except ToolError:
    TOOLS = None
needs_ffmpeg = pytest.mark.skipif(TOOLS is None, reason="brak ffmpeg")

ANALYSIS = Analysis(1.0, 0, 0.9, 100.0, 100.0, (PieceInfo("src", 0, 40, 5, 45, 5.0, 0.8), PieceInfo("gap", 40, 50),
                                                PieceInfo("src", 50, 100, 45, 95, -5.0, 0.1)))


@pytest.fixture(params=[False, True], ids=["light", "dark"])
def themed(request, qapp):
    theme.apply(qapp, request.param)


def show(qtbot, w: MainWindow) -> MainWindow:
    """Po nieudanym teście kończy pracę, zanim okno zapyta o jej przerwanie i zatrzyma testy."""
    def stop(_window) -> None:
        if w.controller.queue.running:
            w.controller.cancel()
            qtbot.waitUntil(lambda: not w.controller.queue.running, timeout=10000)

    qtbot.addWidget(w, before_close_func=stop)
    w.show()
    return w


@pytest.fixture
def window(qtbot, settings, dialogs, queue, themed, monkeypatch):
    monkeypatch.setattr(Controller, "ffmpeg_folder", lambda self: Path("/auto/bin"))
    w = MainWindow(settings, Controller(settings, dialogs, queue))
    w.errors = []
    monkeypatch.setattr(w, "error", lambda title, text: w.errors.append(f"{title}: {text}"))
    return show(qtbot, w)


# ---------------------------------------------------------------- okno główne

def test_buttons_follow_the_state(qtbot, window, tmp_path):
    assert window.pages.currentIndex() == 0 and not window.start_button.isEnabled()
    window.controller.add(Job(tmp_path / "slow-0.mp4", tmp_path / "o.mkv"))
    assert window.pages.currentIndex() == 1 and window.start_button.isEnabled()
    qtbot.mouseClick(window.start_button, Qt.MouseButton.LeftButton)
    assert window.cancel_button.isVisible() and not window.start_button.isVisible()
    job = window.controller.model.jobs[0]
    qtbot.waitUntil(lambda: job.fraction == 0.5, timeout=10000)
    assert not window.remove_button.isEnabled()                         # trwającej pary nie da się usunąć
    with qtbot.waitSignal(window.controller.queue.running_changed, timeout=10000):
        qtbot.mouseClick(window.cancel_button, Qt.MouseButton.LeftButton)
    assert window.start_button.isVisible() and not window.cancel_button.isVisible()
    qtbot.mouseClick(window.remove_button, Qt.MouseButton.LeftButton)
    assert window.pages.currentIndex() == 0


def test_queued_pair_cannot_be_edited(qtbot, window, tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr(PairDialog, "exec", lambda self: opened.append(self.windowTitle()))
    window.controller.add(Job(tmp_path / "slow-0.mp4", tmp_path / "a.mkv"), Job(tmp_path / "ok-1.mp4", tmp_path / "b.mkv"))
    window.controller.start()
    window.table.select(1)
    window._edit_current()
    assert not opened and "kolejce" in window.errors[0]
    with qtbot.waitSignal(window.controller.queue.running_changed, timeout=10000):
        window.controller.cancel()
    window.table.select(1)
    window._edit_current()
    assert opened == ["Edycja pary"]


def test_details_show_result_and_log(qtbot, window, tmp_path):
    window.controller.add(Job(tmp_path / "ok-0.mp4", tmp_path / "a.mkv"), Job(tmp_path / "fail-1.mp4", tmp_path / "b.mkv"))
    with qtbot.waitSignal(window.controller.queue.drained, timeout=20000):
        window.controller.start()
    d = window.details
    assert d.title.toolTip() == "b.mkv" and "Brak dopasowania" in d.placeholder.text()
    window.table.select(0)
    assert d.stack.currentIndex() == 2 and d.pieces.rowCount() == 3
    assert d.log.toPlainText() == "„start” zażółć\ndruga linia"
    assert "błędy: 1" in window.summary.text()
    window.grab()                                                       # samo malowanie nie może rzucić wyjątku


def test_options_are_remembered(window, settings):
    window.panel.codec.setCurrentIndex(window.panel.codec.findData("flac"))
    window.panel.title.setText("Dubbing")
    assert not window.panel.bitrate.isEnabled()
    assert (settings.options().codec, settings.options().title) == ("flac", "Dubbing")
    window.panel._reset()
    assert settings.options().codec == "auto" and settings.options().title is None


def test_empty_window_opens_blank_pair(qtbot, window, monkeypatch):
    opened = []
    monkeypatch.setattr(PairDialog, "exec", lambda self: opened.append((self.source.field.path(), self.target.field.path())))
    for b in window.empty.findChildren(QPushButton):
        if b.accessibleName() == "Dodaj parę":
            qtbot.mouseClick(b, Qt.MouseButton.LeftButton)
    assert opened == [(None, None)]


def test_icons_follow_the_theme(qtbot, qapp, window):
    picture = window.banner.findChild(IconLabel)
    dark = theme.current() is theme.DARK
    before = picture.pixmap().toImage()
    theme.apply(qapp, not dark)
    assert picture.pixmap().toImage() != before


def test_options_fit_the_panel(qtbot, qapp):
    """Szerokość tekstu zależy od czcionki systemu; panel ma ją dostać w całości."""
    old = qapp.font()
    wide = QFont(old)
    wide.setStretch(150)
    qapp.setFont(wide)
    try:
        panel = OptionsPanel(DEFAULTS)
        qtbot.addWidget(panel)
        panel.show()
        scroll = panel.findChild(QScrollArea)
        assert scroll.viewport().width() >= scroll.widget().minimumSizeHint().width()
    finally:
        qapp.setFont(old)


@pytest.mark.parametrize("answer, closed", [("Pracuj dalej", False), ("Przerwij i zamknij", True)])
def test_closing_during_work_asks_first(qtbot, window, tmp_path, monkeypatch, answer, closed):
    window.controller.add(Job(tmp_path / "slow-0.mp4", tmp_path / "o.mkv"))
    window.controller.start()
    qtbot.waitUntil(lambda: window.controller.model.jobs[0].fraction == 0.5, timeout=10000)
    monkeypatch.setattr(QMessageBox, "exec", lambda self: None)
    monkeypatch.setattr(QMessageBox, "clickedButton",
                        lambda self: next(b for b in self.buttons() if b.text() == answer))
    window.close()
    if closed:
        qtbot.waitUntil(lambda: not window.isVisible(), timeout=10000)
        assert not window.controller.queue.running
        return
    assert window.isVisible() and window.controller.queue.running
    with qtbot.waitSignal(window.controller.queue.running_changed, timeout=10000):
        window.controller.cancel()


def test_missing_ffmpeg_blocks_start(qtbot, settings, dialogs, queue, monkeypatch, tmp_path):
    monkeypatch.setattr(Controller, "ffmpeg_folder", lambda self: None)
    w = MainWindow(settings, Controller(settings, dialogs, queue))
    show(qtbot, w)
    w.controller.add(Job(tmp_path / "ok-0.mp4", tmp_path / "o.mkv"))
    assert w.banner.isVisible() and not w.start_button.isEnabled()
    assert "Nie znaleziono" in w.panel.ffmpeg_used.toolTip()


def test_panel_shows_ffmpeg_in_use(window):
    used = window.panel.ffmpeg_used.toolTip
    auto = str(Path("/auto/bin"))
    assert used() == auto and window.panel.ffmpeg_dir.path() is None
    window.panel.ffmpeg_dir.set_path(Path("/zły/katalog"))
    assert used() == f"Tu go nie ma. Używany: {auto}"
    window.panel.ffmpeg_dir.set_path(Path("/auto/bin"))
    assert used() == ""


# ---------------------------------------------------------------- oś czasu

@pytest.fixture
def timeline(qtbot, themed) -> Timeline:
    t = Timeline()
    qtbot.addWidget(t)
    t.resize(800, t.sizeHint().height())
    t.set_data(ANALYSIS, Verified(0, 50, (DriftSpan(60, 70, 55.0),)))
    t.show()
    return t


def test_timeline_finds_pieces(qtbot, timeline):
    picture, sound = TOP + LANE / 2, TOP + LANE + LINK + LANE / 2
    at = lambda time, y: timeline._piece_at(QPointF(timeline._x(time), y))
    assert [at(20, picture), at(45, picture), at(80, picture)] == [0, 1, 2]
    assert [at(2, sound), at(20, sound), at(60, sound), at(98, sound)] == [-1, 0, 2, -1]     # brzegi nieużyte
    with qtbot.waitSignal(timeline.piece_clicked) as clicked:
        qtbot.mouseClick(timeline, Qt.MouseButton.LeftButton, pos=QPoint(round(timeline._x(45)), round(picture)))
    assert clicked.args == [1]
    timeline.grab()


def test_timeline_zoom_keeps_the_point_under_cursor(timeline):
    x = timeline._x(30)
    pos = QPointF(x, 40)
    for _ in range(4):
        QApplication.sendEvent(timeline, QWheelEvent(pos, timeline.mapToGlobal(pos), QPoint(), QPoint(0, 120),
                                                     Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                                                     Qt.ScrollPhase.NoScrollPhase, False))
    a, b = timeline._view
    assert b - a < 50 and timeline._x(30) == pytest.approx(x, abs=0.5)
    timeline.zoom(1e-6)
    assert timeline._view == (0.0, 100.0)
    timeline.zoom(1e9)
    assert timeline._view[1] - timeline._view[0] == pytest.approx(2.0)


@pytest.mark.parametrize("value, expected", [(0, "0:00"), (59.6, "1:00"), (75, "1:15"), (3725, "1:02:05")])
def test_clock(value, expected):
    assert texts.clock(value) == expected
    assert texts.clock(1.25, tenths=True) == "0:01,3" and texts.number(-1.5, 1) == "−1,5"


# ---------------------------------------------------------------- pliki i pełny przebieg

SR = 48000


@pytest.fixture(scope="module")
def media(tmp_path_factory) -> tuple[Path, Path]:
    tmp = tmp_path_factory.mktemp("gui")
    m = music(60, SR, seed=8)
    write_wav(tmp / "s.wav", m + dialog(60, SR, 1), SR)
    write_wav(tmp / "t.wav", m[2 * SR:] + dialog(58, SR, 2), SR)
    src = make_media(TOOLS.ffmpeg, tmp / "źródło PL.mp4", [(tmp / "s.wav", "pol")], 60)
    tgt = make_media(TOOLS.ffmpeg, tmp / "obraz.mkv", [(tmp / "t.wav", "ger"), (tmp / "t.wav", "eng")], 58, acodec="ac3")
    return src, tgt


def pair_dialog(qtbot, **kw) -> PairDialog:
    d = PairDialog(None, lambda: None, lambda: "", **kw)
    qtbot.addWidget(d)
    return d


def test_bigger_file_is_the_picture(tmp_path):
    small, big = tmp_path / "a.mkv", tmp_path / "b.mkv"
    small.write_bytes(b"1")
    big.write_bytes(b"123")
    assert guess_roles(big, small) == guess_roles(small, big) == (small, big)


@needs_ffmpeg
def test_pair_dialog_reads_files(qtbot, media, tmp_path):
    d = pair_dialog(qtbot, source=media[0], target=media[1])
    assert not d.ok.isEnabled()
    qtbot.waitUntil(d.ok.isEnabled, timeout=10000)
    assert d.target.track.count() == 3 and "ścieżki audio: 2" in d.target.details.toolTip()
    d.target.track.setCurrentIndex(2)
    d.name.setText("inna nazwa")
    job = d.apply()
    assert (job.source, job.target, job.src_track, job.ref_track, job.name) == (*media, 0, 1, "inna nazwa")

    job.state, job.result = State.DONE, Finished("copy", "x")
    again = pair_dialog(qtbot, job=job)                                 # edycja pamięta wybraną ścieżkę
    qtbot.waitUntil(again.ok.isEnabled, timeout=10000)
    assert again.target.selected_track() == 1
    assert again.apply() is job and job.state is State.WAITING

    text = tmp_path / "notatki.mkv"
    text.write_text("to nie film")
    again.source.set(text, None)
    qtbot.waitUntil(lambda: bool(again.message.text()), timeout=10000)
    assert not again.ok.isEnabled()
    again.source.set(media[1], None)
    qtbot.waitUntil(lambda: "ten sam plik" in again.message.text(), timeout=10000)


@needs_ffmpeg
def test_full_run(qtbot, settings, dialogs, media, tmp_path):
    """Prawdziwy proces `--events json` i ffmpeg."""
    controller = Controller(settings, dialogs)
    w = MainWindow(settings, controller)
    show(qtbot, w)
    w.panel.out_dir.set_path(tmp_path / "wynik")
    controller.add(Job(*media))
    with qtbot.waitSignal(controller.queue.drained, timeout=90000):
        qtbot.mouseClick(w.start_button, Qt.MouseButton.LeftButton)
    job = controller.model.jobs[0]
    assert job.state is State.DONE, job.message
    assert job.result == Finished("copy", str(tmp_path / "wynik" / "obraz.mkv"))
    assert Path(job.result.output).exists() and job.verified.p95_ms < 25
    assert [p.offset for p in job.analysis.pieces if p.kind == "src"] == [pytest.approx(2.0, abs=0.05)]
    assert w.details.play.isVisible() and "Wynik analizy" in w.details.log.toPlainText()
