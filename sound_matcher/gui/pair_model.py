"""Model listy par dla QTableView."""
from __future__ import annotations

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt

from . import texts
from .job import Job

JOB_ROLE = Qt.ItemDataRole.UserRole
PAIR, STATUS, RESULT = range(3)
HEADERS = ("Para", "Stan", "Wynik")


class PairModel(QAbstractTableModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.jobs: list[Job] = []

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.jobs)

    def columnCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(HEADERS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal:
            if role == Qt.ItemDataRole.DisplayRole:
                return HEADERS[section]
            if role == Qt.ItemDataRole.TextAlignmentRole:
                return Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        job = self.jobs[index.row()]
        if role == JOB_ROLE:
            return job
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.AccessibleTextRole):
            if index.column() == PAIR:
                return f"{job.source.name}\n{job.target.name}"
            if index.column() == STATUS:
                return texts.status(job)
            return "\n".join(filter(None, texts.result(job)))
        if role == Qt.ItemDataRole.ToolTipRole:
            if index.column() == PAIR:
                return f"Dźwięk: {job.source}\nObraz: {job.target}"
            return job.message or None
        return None

    def add(self, jobs: list[Job]) -> None:
        if jobs:
            first = len(self.jobs)
            self.beginInsertRows(QModelIndex(), first, first + len(jobs) - 1)
            self.jobs += jobs
            self.endInsertRows()

    def remove(self, jobs: list[Job]) -> None:
        for job in jobs:
            row = self.jobs.index(job)
            self.beginRemoveRows(QModelIndex(), row, row)
            del self.jobs[row]
            self.endRemoveRows()

    def refresh(self, job: Job) -> None:
        if job in self.jobs:
            row = self.jobs.index(job)
            self.dataChanged.emit(self.index(row, 0), self.index(row, len(HEADERS) - 1))
