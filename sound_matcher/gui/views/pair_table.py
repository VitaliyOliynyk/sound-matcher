"""Lista par: dwie linie na parę, stan z paskiem postępu, skrót wyniku."""
from __future__ import annotations

from PySide6.QtCore import QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QStyle, QStyledItemDelegate, QTableView

from .. import texts
from ..job import Job, State
from ..pair_model import JOB_ROLE, PAIR, RESULT, STATUS, PairModel
from ..style import icons, theme

ROW_HEIGHT = 58
PAD = 14
_ICON = {
    State.WAITING: ("clock", "ink3"), State.DONE: ("check", "good"), State.SKIPPED: ("skip", "ink3"),
    State.FAILED: ("error", "critical"), State.CANCELLED: ("stop", "ink3"),
}
_ALIGN = Qt.AlignmentFlag


class PairDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index) -> QSize:
        return QSize(120, ROW_HEIGHT)

    def paint(self, painter: QPainter, option, index) -> None:
        t = theme.current()
        rect = option.rect
        painter.save()
        painter.setFont(option.font)
        if option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(rect, theme.color(t.accent_wash))
            if index.column() == PAIR:
                painter.fillRect(QRect(rect.left(), rect.top(), 3, rect.height()), theme.color(t.accent))
        painter.setPen(theme.color(t.line))
        painter.drawLine(rect.bottomLeft(), rect.bottomRight())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        area = rect.adjusted(PAD, 8, -PAD, -9)
        top = QRect(area.left(), area.top(), area.width(), area.height() // 2)
        bottom = top.translated(0, area.height() // 2)
        draw = {PAIR: self._pair, STATUS: self._status, RESULT: self._result}[index.column()]
        draw(painter, index.data(JOB_ROLE), top, bottom)
        painter.restore()

    def _pair(self, p: QPainter, job: Job, top: QRect, bottom: QRect) -> None:
        t = theme.current()
        for rect, icon, text, tone in ((top, "sound", job.source.name, t.ink), (bottom, "film", job.target.name, t.ink2)):
            self._icon(p, icon, t.ink3, rect, 16)
            self._text(p, rect.adjusted(24, 0, 0, 0), text, tone, elide=Qt.TextElideMode.ElideMiddle)

    def _status(self, p: QPainter, job: Job, top: QRect, bottom: QRect) -> None:
        t = theme.current()
        text = texts.status(job)
        if not job.active:
            icon, tone = ("warning", "warning") if job.suspicious else _ICON[job.state]
            whole = top.united(bottom)
            self._icon(p, icon, getattr(t, tone), whole, 18)
            self._text(p, whole.adjusted(26, 0, 0, 0), text, t.ink2 if job.state is State.WAITING else t.ink)
            return
        self._text(p, top, text, t.ink)
        if job.fraction is not None:
            self._text(p, top, f"{int(job.fraction * 100)}%", t.ink2, align=_ALIGN.AlignRight)
        tone = t.accent if job.state is State.RUNNING else t.ink3
        bar = QRectF(bottom.left(), bottom.center().y() - 2, bottom.width(), 5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(theme.color(tone, 0.2))
        p.drawRoundedRect(bar, 2.5, 2.5)
        if job.fraction:
            bar.setWidth(max(5.0, bar.width() * job.fraction))
            p.setBrush(theme.color(tone))
            p.drawRoundedRect(bar, 2.5, 2.5)

    def _result(self, p: QPainter, job: Job, top: QRect, bottom: QRect) -> None:
        t = theme.current()
        first, second = texts.result(job)
        self._text(p, top if second else top.united(bottom), first,
                   t.critical if job.state is State.FAILED else t.ink)
        self._text(p, bottom, second, t.ink2)

    @staticmethod
    def _icon(p: QPainter, name: str, color: str, rect: QRect, size: int) -> None:
        p.drawPixmap(rect.left(), rect.center().y() - size // 2 + 1,
                     icons.pixmap(name, color, size, p.device().devicePixelRatioF()))

    @staticmethod
    def _text(p: QPainter, rect: QRect, text: str, color: str, align=_ALIGN.AlignLeft,
              elide=Qt.TextElideMode.ElideRight) -> None:
        p.setPen(theme.color(color))
        p.drawText(rect, align | _ALIGN.AlignVCenter | Qt.TextFlag.TextSingleLine,
                   p.fontMetrics().elidedText(text, elide, rect.width()))


class PairTable(QTableView):
    remove_requested = Signal()
    edit_requested = Signal()

    def __init__(self, model: PairModel):
        super().__init__()
        self.setModel(model)
        self.setItemDelegate(PairDelegate(self))
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setShowGrid(False)
        self.setTabKeyNavigation(False)
        self.setCornerButtonEnabled(False)
        self.setAccessibleName("Lista par")
        self.verticalHeader().hide()
        self.verticalHeader().setMinimumSectionSize(ROW_HEIGHT)
        self.verticalHeader().setDefaultSectionSize(ROW_HEIGHT)
        header = self.horizontalHeader()
        header.setHighlightSections(False)
        header.setSectionsClickable(False)
        header.setSectionResizeMode(PAIR, QHeaderView.ResizeMode.Stretch)
        for column in (STATUS, RESULT):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Fixed)
        self.doubleClicked.connect(lambda _index: self.edit_requested.emit())

    def resizeEvent(self, event) -> None:
        """W wąskim oknie ustępują kolumny stanu i wyniku, a nie nazwy plików."""
        super().resizeEvent(event)
        width = self.viewport().width()
        self.setColumnWidth(STATUS, min(210, max(170, width // 4)))
        self.setColumnWidth(RESULT, min(270, max(160, width * 3 // 10)))

    def selected_jobs(self) -> list[Job]:
        return [i.data(JOB_ROLE) for i in sorted(self.selectionModel().selectedRows(), key=lambda i: i.row())]

    def current_job(self) -> Job | None:
        index = self.currentIndex()
        return index.data(JOB_ROLE) if index.isValid() else None

    def select(self, row: int) -> None:
        self.setCurrentIndex(self.model().index(row, PAIR))

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Delete:
            self.remove_requested.emit()
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.edit_requested.emit()
        else:
            super().keyPressEvent(event)
