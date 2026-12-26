"""Oś czasu wyniku: skąd w źródle pochodzi dźwięk każdego fragmentu obrazu.

Górny tor to obraz, dolny to źródło dźwięku. Wstęga łączy fragment obrazu z użytym fragmentem źródła,
więc przesunięcie widać jako skos, a cięcie albo lukę jako przerwę.
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QBrush, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from ...events import Analysis, DriftSpan, PieceInfo, Verified
from ...pipeline import LOW_CONFIDENCE, fmt_time
from .. import texts
from ..style import icons, theme

LEFT, RIGHT = 62, 16                # miejsce na nazwy torów i margines
TOP = 24                            # pas znaczników nad obrazem
LANE, LINK = 24, 40
AXIS, LEGEND = 28, 24
STEPS = (0.1, 0.2, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200)
MIN_VIEW = 2.0                      # najmniejszy widoczny zakres [s]


def is_weak(p: PieceInfo) -> bool:
    return p.kind == "src" and p.confidence < LOW_CONFIDENCE


class Timeline(QWidget):
    piece_clicked = Signal(int)

    def __init__(self):
        super().__init__()
        self._analysis: Analysis | None = None
        self._drifts: tuple[DriftSpan, ...] = ()
        self._silence = False
        self._view = (0.0, 1.0)
        self._selected = self._hovered = -1
        self._drag: tuple[float, tuple[float, float]] | None = None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName("Oś czasu dopasowania")

    def sizeHint(self) -> QSize:
        return QSize(640, TOP + 2 * LANE + LINK + AXIS + LEGEND)

    def minimumSizeHint(self) -> QSize:
        return QSize(320, self.sizeHint().height())

    # ------------------------------------------------------------ dane i widok

    def set_data(self, analysis: Analysis | None, verified: Verified | None, silence: bool = False) -> None:
        """silence: luki wypełnia cisza zamiast oryginalnego dźwięku."""
        if analysis is not self._analysis:
            self._analysis = analysis
            self._selected = self._hovered = -1
            self.fit()
        self._drifts = verified.drifts if verified else ()
        self._silence = silence
        self.update()

    def select(self, piece: int) -> None:
        if piece != self._selected:
            self._selected = piece
            self.update()

    def fit(self) -> None:
        self._set_view(0.0, self._total())

    def zoom(self, factor: float, center: float | None = None) -> None:
        """factor > 1 przybliża; `center` [s] zostaje w tym samym miejscu ekranu."""
        a, b = self._view
        if center is None:
            center = (a + b) / 2
        span = min(self._total(), max(MIN_VIEW, (b - a) / factor))
        self._set_view(center - (center - a) / (b - a) * span, span)

    def _set_view(self, start: float, span: float) -> None:
        start = min(max(0.0, start), self._total() - span)
        self._view = (start, start + span)
        self.update()

    def _total(self) -> float:
        a = self._analysis
        return max(a.target_duration, a.source_duration, MIN_VIEW) if a else 1.0

    # ------------------------------------------------------------ geometria

    def _plot_width(self) -> float:
        return max(1.0, self.width() - LEFT - RIGHT)

    def _x(self, t: float) -> float:
        a, b = self._view
        return LEFT + (t - a) / (b - a) * self._plot_width()

    def _time(self, x: float) -> float:
        a, b = self._view
        return a + (x - LEFT) / self._plot_width() * (b - a)

    def _span(self, t0: float, t1: float, top: float) -> QRectF:
        """Prostokąt na torze; 2 px przerwy między sąsiadami, a krótkie fragmenty zawsze widoczne."""
        x0, x1 = self._x(t0), self._x(t1)
        return QRectF(x0, top, max(2.0, x1 - x0 - 2), LANE)

    def _link(self, p: PieceInfo) -> QPainterPath:
        upper = self._span(p.t0, p.t1, TOP)
        lower = self._span(p.source_t0, p.source_t1, TOP + LANE + LINK)
        path = QPainterPath(QPointF(upper.left(), upper.bottom() + 2))
        path.lineTo(upper.right(), upper.bottom() + 2)
        path.lineTo(lower.right(), lower.top() - 2)
        path.lineTo(lower.left(), lower.top() - 2)
        path.closeSubpath()
        return path

    def _piece_at(self, pos: QPointF) -> int:
        if not self._analysis or not LEFT <= pos.x() <= self.width() - RIGHT:
            return -1
        t = self._time(pos.x())
        pieces = list(enumerate(self._analysis.pieces))
        if pos.y() <= TOP + LANE + 1:
            slack = 3 * (self._view[1] - self._view[0]) / self._plot_width()    # wąską lukę łatwiej trafić
            hits = [i for i, p in pieces if p.kind == "gap" and p.t0 - slack <= t <= p.t1 + slack]
            hits += [i for i, p in pieces if p.t0 <= t <= p.t1]
        elif pos.y() < TOP + LANE + LINK:
            hits = [i for i, p in pieces if p.kind == "src" and self._link(p).contains(pos)]
        elif pos.y() <= TOP + 2 * LANE + LINK:
            hits = [i for i, p in pieces if p.kind == "src" and p.source_t0 <= t <= p.source_t1]
        else:
            hits = []
        return hits[0] if hits else -1

    # ------------------------------------------------------------ rysowanie

    def paintEvent(self, _event) -> None:
        a = self._analysis
        if not a:
            return
        t = theme.current()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        source_top = TOP + LANE + LINK
        font = p.font()
        font.setPointSizeF(font.pointSizeF() * 0.92)
        p.setFont(font)
        p.setPen(theme.color(t.ink2))
        for top, name in ((TOP, "Obraz"), (source_top, "Dźwięk")):
            p.drawText(QRectF(0, top, LEFT - 10, LANE),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, name)
        self._draw_axis(p, source_top + LANE)
        self._draw_legend(p, source_top + LANE + AXIS)

        p.setClipRect(QRectF(LEFT - 1, 0, self._plot_width() + 2, source_top + LANE + 1))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(theme.color(t.raised))
        p.drawRoundedRect(self._span(0, a.source_duration, source_top), 4, 4)
        for i, piece in enumerate(a.pieces):
            if piece.kind == "src":
                strong = i in (self._selected, self._hovered)
                p.fillPath(self._link(piece), theme.color(t.accent, 0.34 if strong else 0.15))
        for piece in a.pieces:
            if piece.kind == "src":
                self._draw_source(p, self._span(piece.t0, piece.t1, TOP), is_weak(piece))
                self._draw_source(p, self._span(piece.source_t0, piece.source_t1, source_top), is_weak(piece))
        for piece in texts.gaps(a):             # na wierzchu, bo bywają węższe niż piksel
            self._draw_gap(p, self._span(piece.t0, piece.t1, TOP))
        self._draw_markers(p)
        self._draw_selection(p, source_top)
        p.end()

    def _draw_source(self, p: QPainter, rect: QRectF, weak: bool) -> None:
        t = theme.current()
        radius = min(4.0, rect.width() / 2)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(theme.color(t.accent, 0.4 if weak else 1.0))
        p.drawRoundedRect(rect, radius, radius)
        if weak:
            p.setBrush(QBrush(theme.color(t.accent), Qt.BrushStyle.BDiagPattern))
            p.drawRoundedRect(rect, radius, radius)

    def _draw_gap(self, p: QPainter, rect: QRectF) -> None:
        t = theme.current()
        radius = min(4.0, rect.width() / 2)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(theme.color(t.surface))
        p.drawRect(rect.adjusted(-2, 0, 2, 0) if rect.width() <= 4 else rect)
        if self._silence:
            p.setPen(QPen(theme.color(t.gap), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
            return
        p.setBrush(theme.color(t.gap, 0.45 if rect.width() > 4 else 1.0))
        p.drawRoundedRect(rect, radius, radius)
        p.setBrush(QBrush(theme.color(t.gap), Qt.BrushStyle.FDiagPattern))
        p.drawRoundedRect(rect, radius, radius)

    def _draw_markers(self, p: QPainter) -> None:
        t = theme.current()
        for piece in filter(is_weak, self._analysis.pieces):
            x = (max(self._x(piece.t0), LEFT) + min(self._x(piece.t1), self.width() - RIGHT)) / 2
            p.drawPixmap(QPointF(x - 8, 3), icons.pixmap("warning", t.warning, 16, self.devicePixelRatioF()))
        for d in self._drifts:
            x0, x1 = self._x(d.t0), max(self._x(d.t1), self._x(d.t0) + 4)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(theme.color(t.critical))
            p.drawRoundedRect(QRectF(x0, TOP - 5, x1 - x0, 3), 1.5, 1.5)
            p.setPen(theme.color(t.ink))
            p.drawText(QRectF(x0 - 100, 0, x1 - x0 + 200, TOP - 6), Qt.AlignmentFlag.AlignCenter,
                       f"{texts.number(d.ms, 0, sign=True)} ms")

    def _draw_selection(self, p: QPainter, source_top: float) -> None:
        if not 0 <= self._selected < len(self._analysis.pieces):
            return
        piece = self._analysis.pieces[self._selected]
        rects = [self._span(piece.t0, piece.t1, TOP)]
        if piece.kind == "src":
            rects.append(self._span(piece.source_t0, piece.source_t1, source_top))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(theme.color(theme.current().ink), 1.5))
        for rect in rects:
            p.drawRoundedRect(rect.adjusted(0.75, 0.75, -0.75, -0.75) if rect.width() > 4 else rect, 3.5, 3.5)

    def _draw_axis(self, p: QPainter, top: float) -> None:
        t = theme.current()
        a, b = self._view
        step = next((s for s in STEPS if s / (b - a) * self._plot_width() >= 78), STEPS[-1])
        for k in range(int(a / step), int(b / step) + 1):
            x = self._x(k * step)
            if LEFT - 1 <= x <= self.width() - RIGHT + 1:
                p.setPen(theme.color(t.border))
                p.drawLine(QPointF(x, top + 4), QPointF(x, top + 8))
                p.setPen(theme.color(t.ink2))
                p.drawText(QRectF(x - 45, top + 9, 90, 16), Qt.AlignmentFlag.AlignCenter,
                           texts.clock(k * step, tenths=step < 1))

    def _draw_legend(self, p: QPainter, top: float) -> None:
        a = self._analysis
        entries = [("dźwięk ze źródła", lambda r: self._draw_source(p, r, False))]
        if any(map(is_weak, a.pieces)):
            entries.append(("niska pewność", lambda r: self._draw_source(p, r, True)))
        if texts.gaps(a):
            entries.append(("luka: cisza" if self._silence else "luka: oryginalny dźwięk",
                            lambda r: self._draw_gap(p, r)))
        if self._drifts:
            entries.append(("rozjazd > 40 ms", lambda r: self._draw_drift_key(p, r)))
        x = float(LEFT)
        for text, draw in entries:
            draw(QRectF(x, top + 7, 16, 10))
            width = p.fontMetrics().horizontalAdvance(text)
            p.setPen(theme.color(theme.current().ink2))
            p.drawText(QRectF(x + 22, top, width + 4, LEGEND), Qt.AlignmentFlag.AlignVCenter, text)
            x += width + 34

    @staticmethod
    def _draw_drift_key(p: QPainter, rect: QRectF) -> None:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(theme.color(theme.current().critical))
        p.drawRoundedRect(QRectF(rect.left(), rect.center().y() - 1.5, rect.width(), 3), 1.5, 1.5)

    # ------------------------------------------------------------ obsługa

    def _describe(self, i: int) -> str:
        p = self._analysis.pieces[i]
        rows = [f"Obraz: {fmt_time(p.t0)} – {fmt_time(p.t1)}  ({texts.number(p.t1 - p.t0, 2)} s)"]
        if p.kind == "gap":
            rows.append("Brak w źródle: " + ("cisza" if self._silence else "zostaje oryginalny dźwięk"))
        else:
            rows += [f"Źródło: {fmt_time(p.source_t0)} – {fmt_time(p.source_t1)}",
                     f"Przesunięcie: {texts.number(p.offset, 3, sign=True)} s",
                     f"Pewność: {texts.number(p.confidence, 2)}" + (" (niska, sprawdź ręcznie)" if is_weak(p) else "")]
        return "\n".join(rows)

    def mouseMoveEvent(self, event) -> None:
        pos = event.position()
        if self._drag:
            x0, (a, b) = self._drag
            self._set_view(a - (pos.x() - x0) / self._plot_width() * (b - a), b - a)
            return
        i = self._piece_at(pos)
        if i != self._hovered:
            self._hovered = i
            self.update()
        if i >= 0:
            QToolTip.showText(event.globalPosition().toPoint(), self._describe(i), self)
        else:
            QToolTip.hideText()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._analysis:
            i = self._piece_at(event.position())
            if i >= 0:
                self.select(i)
                self.piece_clicked.emit(i)
            self._drag = event.position().x(), self._view

    def mouseReleaseEvent(self, _event) -> None:
        self._drag = None

    def mouseDoubleClickEvent(self, event) -> None:
        """Na fragmencie: przybliża go; obok: pokazuje całość."""
        i = self._piece_at(event.position())
        if i < 0:
            self.fit()
            return
        p = self._analysis.pieces[i]
        span = min(self._total(), max(MIN_VIEW, (p.t1 - p.t0) * 1.6))
        self._set_view((p.t0 + p.t1 - span) / 2, span)

    def wheelEvent(self, event) -> None:
        if not self._analysis:
            event.ignore()
            return
        delta = event.angleDelta()
        if abs(delta.x()) > abs(delta.y()):
            a, b = self._view
            self._set_view(a - delta.x() / 1200 * (b - a), b - a)
        else:
            self.zoom(1.25 ** (delta.y() / 120), self._time(event.position().x()))
        event.accept()

    def keyPressEvent(self, event) -> None:
        n = len(self._analysis.pieces) if self._analysis else 0
        step = {Qt.Key.Key_Right: 1, Qt.Key.Key_Left: -1}.get(event.key())
        if step and n:
            self.select(min(n - 1, max(0, self._selected + step)))
            self.piece_clicked.emit(self._selected)
        elif event.text() == "+":
            self.zoom(1.5)
        elif event.text() == "-":
            self.zoom(1 / 1.5)
        elif event.text() == "0":
            self.fit()
        else:
            super().keyPressEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        self._hovered = -1
        self.update()
        super().leaveEvent(event)
