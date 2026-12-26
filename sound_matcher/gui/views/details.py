"""Szczegóły zaznaczonej pary: liczby, oś czasu, tabela odcinków i dziennik."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QFont
from PySide6.QtWidgets import (QAbstractItemView, QFrame, QHBoxLayout, QHeaderView, QPlainTextEdit, QStackedWidget,
                               QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from ...pipeline import fmt_time
from .. import texts
from ..job import Job, State
from .stage_steps import StageSteps
from .timeline import Timeline, is_weak
from .widgets import ElidedLabel, button, label, tool_button

MONOSPACE = ("Consolas", "Cascadia Mono", "Ubuntu Mono", "DejaVu Sans Mono", "monospace")
COLUMNS = ("Obraz od", "Obraz do", "Źródło od", "Źródło do", "Przesunięcie", "Pewność")


class Figure(QWidget):
    """Podpis i wartość jedna pod drugą."""

    def __init__(self, caption: str):
        super().__init__()
        self._value = label("–", "value")
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        box.addWidget(label(caption, "caption"))
        box.addWidget(self._value)

    def show_value(self, text: str) -> None:
        self._value.setText(text or "–")


class LogView(QPlainTextEdit):
    def __init__(self):
        super().__init__()
        self.setReadOnly(True)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        font = QFont(MONOSPACE)
        font.setStyleHint(QFont.StyleHint.Monospace)
        font.setPointSizeF(9)
        self.setFont(font)
        self.setAccessibleName("Dziennik")


class PieceTable(QTableWidget):
    def __init__(self):
        super().__init__(0, len(COLUMNS))
        self.setObjectName("pieces")
        self.setHorizontalHeaderLabels(COLUMNS)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setShowGrid(False)
        self.setTabKeyNavigation(False)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(28)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.horizontalHeader().setHighlightSections(False)
        self.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.setAccessibleName("Odcinki")

    def show_pieces(self, pieces, silence: bool) -> None:
        self.setRowCount(0)                             # razem z zaznaczeniem z poprzedniej pary
        self.clearSpans()
        self.setRowCount(len(pieces))
        for row, p in enumerate(pieces):
            cells = [fmt_time(p.t0), fmt_time(p.t1)]
            if p.kind == "gap":
                cells.append("luka: cisza" if silence else "luka: zostaje oryginalny dźwięk")
                self.setSpan(row, 2, 1, len(COLUMNS) - 2)
            else:
                cells += [fmt_time(p.source_t0), fmt_time(p.source_t1), f"{texts.number(p.offset, 3, sign=True)} s",
                          texts.number(p.confidence, 2) + ("  niska" if is_weak(p) else "")]
            for column, text in enumerate(cells):
                self.setItem(row, column, QTableWidgetItem(text))


class DetailsPane(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName("card")
        self._job: Job | None = None
        self._silence = False
        self._shown_analysis = None

        self.title = ElidedLabel("title")
        self.play = button("Odtwórz wynik", "play", "quiet")
        self.reveal = button("Pokaż w folderze", "folder", "quiet")
        self.figures = {k: Figure(c) for k, c in (("speed", "Prędkość źródła"), ("segments", "Odcinki"),
                                                  ("gaps", "Luki"), ("ratio", "Pewne fragmenty"),
                                                  ("sync", "Rozjazd (95%)"))}
        self.timeline = Timeline()
        self.zoom_out, self.zoom_in, self.zoom_fit = (
            tool_button("minus", "Oddal (−)"), tool_button("add", "Przybliż (+)"), tool_button("fit", "Pokaż całość (0)"))
        self.steps = StageSteps()
        self.placeholder = label("", "hint", wrap=True)
        self.placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.placeholder.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.pieces = PieceTable()
        self.log = LogView()

        head = QHBoxLayout()
        head.setSpacing(4)
        head.addWidget(self.title, 1)
        head.addWidget(self.play)
        head.addWidget(self.reveal)
        numbers = QHBoxLayout()
        numbers.setSpacing(26)
        for figure in self.figures.values():
            numbers.addWidget(figure)
        numbers.addStretch()
        tools = QHBoxLayout()
        tools.setSpacing(2)
        for tool in (self.zoom_out, self.zoom_in, self.zoom_fit):
            tools.addWidget(tool, 0, Qt.AlignmentFlag.AlignBottom)
        numbers.addLayout(tools)

        result = QWidget()
        chart = QVBoxLayout(result)
        chart.setContentsMargins(0, 0, 0, 0)
        chart.setSpacing(6)
        chart.addLayout(numbers)
        chart.addWidget(self.timeline)
        self.stack = QStackedWidget()
        waiting = QWidget()
        column = QVBoxLayout(waiting)
        column.addStretch()
        column.addWidget(self.steps)
        column.addStretch()
        self.stack.addWidget(self.placeholder)
        self.stack.addWidget(waiting)
        self.stack.addWidget(result)
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.addTab(self.pieces, "Odcinki")
        self.tabs.addTab(self.log, "Dziennik")

        body = QVBoxLayout(self)
        body.setContentsMargins(18, 12, 14, 10)
        body.setSpacing(8)
        body.addLayout(head)
        body.addWidget(self.stack)
        body.addWidget(self.tabs, 1)

        self.tabs.setTabVisible(0, False)
        self.zoom_in.clicked.connect(lambda: self.timeline.zoom(1.5))
        self.zoom_out.clicked.connect(lambda: self.timeline.zoom(1 / 1.5))
        self.zoom_fit.clicked.connect(self.timeline.fit)
        self.timeline.piece_clicked.connect(self.pieces.selectRow)
        self.pieces.currentCellChanged.connect(lambda row, *_: self.timeline.select(row))
        self.play.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self._job.result.output)))
        self.reveal.clicked.connect(lambda: reveal(Path(self._job.result.output)))

    def show_job(self, job: Job | None, silence: bool = False) -> None:
        """Pokazuje inną parę albo odświeża bieżącą."""
        if job is not self._job:
            self._job = job
            self.log.setPlainText("\n".join(job.log) if job else "")
        elif job and not job.log:                       # ponowne uruchomienie czyści dziennik
            self.log.clear()
        if not job:
            return
        self.title.set_text(job.target.name)
        output = job.result.output if job.result else None
        for w in (self.play, self.reveal):
            w.setVisible(bool(output))
        self._silence = silence
        self._show_result(job)

    def add_log(self, job: Job, line: str) -> None:
        if job is self._job:
            self.log.appendPlainText(line)

    def _show_result(self, job: Job) -> None:
        a, v = job.analysis, job.verified
        self.timeline.set_data(a, v, self._silence)
        if a is not self._shown_analysis:
            self._shown_analysis = a
            self.pieces.show_pieces(a.pieces if a else (), self._silence)
            self.tabs.setTabVisible(0, a is not None)
            self.tabs.setCurrentIndex(0 if a else 1)
        if job.active and not a:
            self.steps.show_progress(job.stage, job.fraction)
            self.stack.setCurrentIndex(1)
            return
        if not a or job.state is State.FAILED:
            self.placeholder.setText(self._explain(job))
            self.placeholder.setProperty("role", "error" if job.state is State.FAILED else "hint")
            self.placeholder.style().polish(self.placeholder)
            self.stack.setCurrentIndex(0)
            return
        gaps = texts.gaps(a)
        self.figures["speed"].show_value("bez zmiany" if a.speed == 1.0 else f"{texts.number((a.speed - 1) * 100, 3, True)}%")
        self.figures["segments"].show_value(str(len(a.pieces) - len(gaps)))
        self.figures["gaps"].show_value(f"{len(gaps)} · {texts.number(sum(g.t1 - g.t0 for g in gaps))} s" if gaps else "brak")
        self.figures["ratio"].show_value(f"{a.reliable_ratio:.0%}")
        self.figures["sync"].show_value(f"{texts.number(v.p95_ms)} ms" if v else "")
        self.stack.setCurrentIndex(2)

    @staticmethod
    def _explain(job: Job) -> str:
        if job.state is State.FAILED:
            return job.message
        if job.state is State.DONE:
            return "Pliki mają równą długość, więc dźwięk został dołączony bez analizy."
        if job.state is State.SKIPPED:
            return "Plik wynikowy już istniał, więc ta para została pominięta."
        return "Oś czasu pojawi się tu po analizie."


def reveal(path: Path) -> None:
    """Otwiera katalog; na Windows z zaznaczonym plikiem."""
    if os.name == "nt" and path.exists():
        subprocess.Popen(f'explorer /select,"{path}"')
    else:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))
