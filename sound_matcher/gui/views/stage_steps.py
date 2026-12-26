"""Etapy bieżącego zadania: co już za nami, co trwa i ile zostało."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from ...events import Stage
from .. import texts
from ..style import icons, theme

STAGES = list(Stage)
RADIUS = 13
TEXT_HEIGHT = 36


class StageSteps(QWidget):
    def __init__(self):
        super().__init__()
        self._current: Stage | None = None
        self._fraction: float | None = None
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:
        return QSize(600, 2 * RADIUS + 14 + TEXT_HEIGHT)

    def show_progress(self, stage: Stage | None, fraction: float | None) -> None:
        self._current, self._fraction = stage, fraction
        self.setAccessibleName(f"Etap: {texts.STAGE_TEXT[stage]}" if stage else "Zadanie jeszcze nie ruszyło")
        self.update()

    def paintEvent(self, _event) -> None:
        t = theme.current()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = p.font()
        font.setPointSizeF(font.pointSizeF() * 0.92)
        p.setFont(font)
        width = self.width() / len(STAGES)
        y = RADIUS + 2.0
        now = STAGES.index(self._current) if self._current else -1
        for i, stage in enumerate(STAGES):
            center = QPointF((i + 0.5) * width, y)
            if i:
                p.setPen(QPen(theme.color(t.accent if i <= now else t.border), 2))
                p.drawLine(QPointF(center.x() - width + RADIUS + 6, y), QPointF(center.x() - RADIUS - 6, y))
            circle = QRectF(center.x() - RADIUS, y - RADIUS, 2 * RADIUS, 2 * RADIUS)
            if i < now:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(theme.color(t.accent))
                p.drawEllipse(circle)
                p.drawPixmap(QPointF(center.x() - 8, y - 8),
                             icons.pixmap("check_bold", t.on_accent, 16, self.devicePixelRatioF()))
            else:
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(theme.color(t.accent, 0.25) if i == now else theme.color(t.border), 2.5 if i == now else 1.5))
                p.drawEllipse(circle.adjusted(1.5, 1.5, -1.5, -1.5))
                if i == now and self._fraction is not None:
                    p.setPen(QPen(theme.color(t.accent), 2.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                    p.drawArc(circle.adjusted(1.5, 1.5, -1.5, -1.5), 90 * 16, -round(self._fraction * 360 * 16))
            p.setPen(theme.color(t.ink if i == now else t.ink2 if i < now else t.ink3))
            p.drawText(QRectF(center.x() - width / 2 + 3, y + RADIUS + 8, width - 6, TEXT_HEIGHT),
                       Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap,
                       texts.STAGE_TEXT[stage])
        p.end()
