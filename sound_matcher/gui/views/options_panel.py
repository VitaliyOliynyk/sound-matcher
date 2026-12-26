"""Panel opcji wspólnych dla całej listy."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QLocale, Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFrame, QHBoxLayout, QLineEdit, QScrollArea,
                               QVBoxLayout, QWidget)

from ...pipeline import Options
from ..settings import DEFAULTS
from .widgets import ElidedLabel, PathField, button, label

CODEC_TEXT = {"auto": "Jak w źródle (zalecane)", "aac": "AAC", "ac3": "AC3", "eac3": "E-AC3", "flac": "FLAC (bezstratny)"}
GAP_TEXT = {"original": "Oryginalnym dźwiękiem", "silence": "Ciszą"}
BITRATES = ("192k", "256k", "384k", "448k", "640k", "768k")


def _combo(items: dict) -> QComboBox:
    w = QComboBox()
    for value, text in items.items():
        w.addItem(text, value)
    return w


def _spin(top: float, step: float, digits: int) -> QDoubleSpinBox:
    w = QDoubleSpinBox()
    w.setLocale(QLocale(QLocale.Language.Polish))
    w.setRange(0.0, top)
    w.setSingleStep(step)
    w.setDecimals(digits)
    w.setSuffix(" s")
    return w


class OptionsPanel(QFrame):
    changed = Signal(object)                # Options

    def __init__(self, options: Options):
        super().__init__()
        self.setObjectName("sidebar")
        self._options = options
        self._loading = False

        self.out_dir = PathField("Katalog wynikowy", directory=True, placeholder="„out” obok pliku z obrazem")
        self.codec = _combo(CODEC_TEXT)
        self.bitrate = _combo({None: "Domyślny dla kodeka", **{b: f"{b[:-1]} kb/s" for b in BITRATES}})
        self.fill_gaps = _combo(GAP_TEXT)
        self.lang = QLineEdit()
        self.lang.setPlaceholderText("ze źródła, np. pol")
        self.title = QLineEdit()
        self.title.setPlaceholderText("ze źródła")
        self.force = QCheckBox("Analizuj także przy równych długościach")
        self.reencode = QCheckBox("Zawsze koduj dźwięk od nowa")
        self.keep_subs = QCheckBox("Zostaw flagę „domyślne” w napisach")
        self.verify = QCheckBox("Zmierz synchronizację wyniku")
        self.tolerance = _spin(60, 0.1, 1)
        self.max_shift = _spin(3600, 10, 0)
        self.ffmpeg_dir = PathField("Katalog z ffmpeg", directory=True)
        self.ffmpeg_used = ElidedLabel("caption")

        body = QWidget()
        self._column = QVBoxLayout(body)
        self._column.setContentsMargins(18, 16, 14, 18)
        self._column.setSpacing(5)
        self._section("Zapis", first=True)
        self._field("Katalog wynikowy", self.out_dir)
        self._field("Kodek, gdy trzeba kodować", self.codec)
        self._field("Bitrate", self.bitrate)
        self._field("Luki wypełnij", self.fill_gaps)
        self._section("Nowa ścieżka")
        self._field("Język", self.lang)
        self._field("Tytuł", self.title)
        self._section("Dopasowanie")
        for box in (self.force, self.reencode, self.keep_subs, self.verify):
            self._column.addWidget(box)
        self._column.addSpacing(4)
        self._field("Długości są równe, gdy różnica nie przekracza", self.tolerance)
        self._field("Największa zmiana przesunięcia", self.max_shift)
        self._section("Program")
        self._field("Katalog z ffmpeg", self.ffmpeg_dir)
        self._column.addWidget(self.ffmpeg_used)
        self._column.addSpacing(10)
        reset = button("Przywróć domyślne", role="quiet")
        reset.clicked.connect(self._reset)
        row = QHBoxLayout()
        row.addWidget(reset)
        row.addStretch()
        self._column.addLayout(row)
        self._column.addStretch()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(body)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)
        self.ensurePolished()                   # czcionka i marginesy ze stylu, od których zależy szerokość treści
        around = scroll.verticalScrollBar().sizeHint().width() + 2 * scroll.frameWidth()
        self.setFixedWidth(max(318, body.minimumSizeHint().width() + around))

        self.set_options(options)
        for w in (self.out_dir, self.ffmpeg_dir):
            w.changed.connect(self._on_edit)
        for w in (self.codec, self.bitrate, self.fill_gaps):
            w.currentIndexChanged.connect(self._on_edit)
        for w in (self.lang, self.title):
            w.textChanged.connect(self._on_edit)
        for w in (self.force, self.reencode, self.keep_subs, self.verify):
            w.toggled.connect(self._on_edit)
        for w in (self.tolerance, self.max_shift):
            w.valueChanged.connect(self._on_edit)

    def _section(self, title: str, first: bool = False) -> None:
        if not first:
            self._column.addSpacing(16)
        self._column.addWidget(label(title, "section"))
        self._column.addSpacing(2)

    def _field(self, title: str, widget: QWidget) -> None:
        caption = label(title, "caption", wrap=True)
        caption.setBuddy(widget)
        self._column.addWidget(caption)
        self._column.addWidget(widget)
        self._column.addSpacing(5)

    def set_options(self, o: Options) -> None:
        self._loading = True
        self._options = o
        self.out_dir.set_path(o.out_dir)
        self.codec.setCurrentIndex(self.codec.findData(o.codec))
        if o.bitrate and self.bitrate.findData(o.bitrate) < 0:
            self.bitrate.addItem(o.bitrate, o.bitrate)
        self.bitrate.setCurrentIndex(max(0, self.bitrate.findData(o.bitrate)))
        self.fill_gaps.setCurrentIndex(self.fill_gaps.findData(o.fill_gaps))
        self.lang.setText(o.lang or "")
        self.title.setText(o.title or "")
        self.force.setChecked(o.force)
        self.reencode.setChecked(o.reencode)
        self.keep_subs.setChecked(o.keep_sub_defaults)
        self.verify.setChecked(o.verify)
        self.tolerance.setValue(o.tolerance)
        self.max_shift.setValue(o.max_shift)
        self.ffmpeg_dir.set_path(o.ffmpeg_dir)
        self._loading = False
        self._sync_enabled()

    def show_ffmpeg(self, folder: Path | None) -> None:
        """Pokazuje ffmpeg, którego program naprawdę użyje: sam go wyszukuje, gdy pole jest puste albo błędne."""
        chosen = self.ffmpeg_dir.path()
        self.ffmpeg_dir.edit.setPlaceholderText("znaleziony automatycznie" if folder else "wskaż katalog")
        if folder is None:
            text = "Nie znaleziono ffmpeg i ffprobe"
        elif chosen is None:
            text = str(folder)
        else:
            text = "" if chosen == folder else f"Tu go nie ma. Używany: {folder}"
        self.ffmpeg_used.set_text(text)

    def options(self) -> Options:
        ffmpeg = self.ffmpeg_dir.path()
        return replace(
            self._options, out_dir=self.out_dir.path(), codec=self.codec.currentData(),
            bitrate=self.bitrate.currentData() if self.codec.currentData() != "flac" else None,
            fill_gaps=self.fill_gaps.currentData(), lang=self.lang.text().strip() or None,
            title=self.title.text().strip() or None, force=self.force.isChecked(),
            reencode=self.reencode.isChecked(), keep_sub_defaults=self.keep_subs.isChecked(),
            verify=self.verify.isChecked(), tolerance=round(self.tolerance.value(), 3),
            max_shift=self.max_shift.value(), ffmpeg_dir=str(ffmpeg) if ffmpeg else None)

    def _on_edit(self) -> None:
        if not self._loading:
            self._sync_enabled()
            self.changed.emit(self.options())

    def _sync_enabled(self) -> None:
        self.bitrate.setEnabled(self.codec.currentData() != "flac")

    def _reset(self) -> None:
        self.set_options(DEFAULTS)
        self.changed.emit(self.options())
