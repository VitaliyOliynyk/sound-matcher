"""Okno główne: lista par, szczegóły zaznaczonej pary i panel opcji."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractButton, QApplication, QFileDialog, QFrame, QHBoxLayout, QLabel, QMainWindow,
                               QMenu, QMessageBox, QSplitter, QStackedWidget, QVBoxLayout, QWidget)

from ...batch import plural
from ...cli import CSV_EXT
from .. import texts
from ..controller import Controller
from ..job import Job, State
from ..settings import Settings
from ..style import icons
from .details import DetailsPane, reveal
from .options_panel import OptionsPanel
from .pair_dialog import PairDialog, guess_roles
from .pair_table import PairTable
from .widgets import CSV_FILTER, IconLabel, button, card, dropped_paths, label, tool_button


class EmptyState(QWidget):
    """Pusta lista: co zrobić najpierw."""

    def __init__(self, on_add, on_csv):
        super().__init__()
        self._picture = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self._picture.setPixmap(icons.app_pixmap(72, self.devicePixelRatioF()))
        title = label("Dodaj pierwszą parę plików", "title")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint = label("Przeciągnij tu dwa pliki: ten, z którego bierzesz dźwięk, i ten z obrazem.\n"
                     "Możesz też upuścić listę par w pliku CSV.", "hint")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        add = button("Dodaj parę", "add", "primary")
        csv = button("Wczytaj CSV", "list")
        add.clicked.connect(lambda: on_add())
        csv.clicked.connect(lambda: on_csv())
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch()
        row.addWidget(add)
        row.addWidget(csv)
        row.addStretch()
        box = QVBoxLayout(self)
        box.addStretch()
        for w in (self._picture, title, hint):
            box.addWidget(w)
            box.addSpacing(8)
        box.addSpacing(6)
        box.addLayout(row)
        box.addStretch()


class Banner(QFrame):
    """Brak ffmpeg: bez niego nic nie da się uruchomić."""

    def __init__(self, on_choose):
        super().__init__()
        self.setObjectName("card")
        choose = button("Wskaż katalog ffmpeg", "folder")
        choose.clicked.connect(on_choose)
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 8, 8, 8)
        row.setSpacing(10)
        row.addWidget(IconLabel("warning", "warning", 20))
        row.addWidget(label("Nie znaleziono programów ffmpeg i ffprobe. Bez nich nie da się odczytać plików.", wrap=True), 1)
        row.addWidget(choose)


class MainWindow(QMainWindow):
    def __init__(self, settings: Settings, controller: Controller | None = None):
        super().__init__()
        self.settings = settings
        self.controller = controller or Controller(settings, self, parent=self)
        self._closing = False
        self.setWindowTitle("Sound Matcher")
        self.setAcceptDrops(True)
        self.setMinimumSize(940, 600)
        self.resize(1240, 860)

        self.add_button = button("Dodaj parę", "add")
        self.csv_button = button("Wczytaj CSV", "list")
        self.remove_button = button("Usuń", "trash", tip="Usuń zaznaczone pary z listy (Delete)")
        self.analyze_button = button("Tylko analiza", "search", tip="Pokaż dopasowanie bez zapisywania pliku")
        self.start_button = button("Start", "play", "primary", tip="Uruchom pary, które nie mają jeszcze wyniku")
        self.cancel_button = button("Przerwij", "stop")
        self.options_button = tool_button("sliders", "Pokaż albo ukryj opcje")
        self.options_button.setCheckable(True)
        self.options_button.setChecked(True)

        self.table = PairTable(self.controller.model)
        self.empty = EmptyState(self.add_pair, self.choose_csv)
        self.summary = label()
        self.summary.setObjectName("footer")
        self.details = DetailsPane()
        self.panel = OptionsPanel(self.controller.options)
        self.banner = Banner(self._choose_ffmpeg)
        self._build_layout()
        self._connect()
        self.splitter.restoreState(settings.layout("splitter"))
        self.restoreGeometry(settings.layout("window"))
        self._refresh()
        self.centralWidget().setFocus()

    # ------------------------------------------------------------ budowa

    def _build_layout(self) -> None:
        header = QFrame()
        header.setObjectName("header")
        bar = QHBoxLayout(header)
        bar.setContentsMargins(16, 10, 12, 10)
        bar.setSpacing(8)
        for w in (self.add_button, self.csv_button, self.remove_button):
            bar.addWidget(w)
        bar.addStretch()
        for w in (self.cancel_button, self.analyze_button, self.start_button, self.options_button):
            bar.addWidget(w)
        for w in header.findChildren(QAbstractButton):
            w.setFocusPolicy(Qt.FocusPolicy.TabFocus)       # kliknięty przycisk nie zostaje podświetlony

        list_card = card()
        box = QVBoxLayout(list_card)
        box.setContentsMargins(1, 4, 1, 1)
        box.setSpacing(0)
        box.addWidget(self.table, 1)
        box.addWidget(self.summary)

        self.splitter = QSplitter(Qt.Orientation.Vertical)
        self.splitter.setHandleWidth(12)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(list_card)
        self.splitter.addWidget(self.details)
        self.splitter.setSizes([316, 470])
        self.splitter.setStretchFactor(1, 1)
        self.pages = QStackedWidget()
        self.pages.addWidget(self.empty)
        self.pages.addWidget(self.splitter)

        work = QVBoxLayout()
        work.setContentsMargins(14, 14, 14, 14)
        work.setSpacing(12)
        work.addWidget(self.banner)
        work.addWidget(self.pages, 1)
        middle = QHBoxLayout()
        middle.setSpacing(0)
        middle.addLayout(work, 1)
        middle.addWidget(self.panel)
        root = QWidget()
        root.setObjectName("plane")
        column = QVBoxLayout(root)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        column.addWidget(header)
        column.addLayout(middle, 1)
        self.setCentralWidget(root)

    def _connect(self) -> None:
        c, model = self.controller, self.controller.model
        self.add_button.clicked.connect(lambda: self.add_pair())
        self.csv_button.clicked.connect(self.choose_csv)
        self.remove_button.clicked.connect(self._remove_selected)
        self.start_button.clicked.connect(lambda: c.start())
        self.analyze_button.clicked.connect(lambda: c.start(analyze_only=True))
        self.cancel_button.clicked.connect(c.cancel)
        self.options_button.toggled.connect(self.panel.setVisible)
        self.panel.changed.connect(c.set_options)
        c.options_changed.connect(self._refresh)

        self.table.remove_requested.connect(self._remove_selected)
        self.table.edit_requested.connect(self._edit_current)
        self.table.selectionModel().selectionChanged.connect(lambda *_: self._refresh())
        self.table.selectionModel().currentChanged.connect(lambda *_: self._show_current())
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._show_menu)
        model.rowsInserted.connect(lambda _parent, first, _last: (self._refresh(), self.table.select(first)))
        model.rowsRemoved.connect(lambda *_: self._refresh())

        c.queue.job_changed.connect(self._on_job_changed)
        c.queue.log_added.connect(self.details.add_log)
        c.queue.running_changed.connect(lambda _running: self._refresh())
        c.queue.drained.connect(lambda: QApplication.alert(self))
        QShortcut(QKeySequence.StandardKey.Open, self, activated=self.choose_csv)
        QShortcut(QKeySequence.StandardKey.New, self, activated=self.add_pair)

    # ------------------------------------------------------------ stan widoku

    def _refresh(self) -> None:
        c = self.controller
        jobs, running = c.model.jobs, c.queue.running
        ffmpeg = c.ffmpeg_folder()
        ready = ffmpeg is not None
        self.panel.show_ffmpeg(ffmpeg)
        self.banner.setVisible(not ready)
        self.pages.setCurrentIndex(1 if jobs else 0)
        self.cancel_button.setVisible(running)
        self.cancel_button.setEnabled(not any(j.state is State.CANCELLING for j in jobs))
        for w in (self.start_button, self.analyze_button):
            w.setVisible(not running)
            w.setEnabled(bool(jobs) and ready)
        self.remove_button.setEnabled(any(not j.active for j in self.table.selected_jobs()))
        self._show_summary()
        self._show_current()

    def _show_summary(self) -> None:
        jobs = self.controller.model.jobs
        done = [j for j in jobs if j.state is State.DONE]
        review = sum(j.suspicious for j in done)
        failed = sum(j.state is State.FAILED for j in jobs)
        parts = [plural(len(jobs), "para", "pary", "par")]
        if done:
            parts.append(f"gotowe: {len(done)}")
        if review:
            parts.append(f"do sprawdzenia: {review}")
        if failed:
            parts.append(f"błędy: {failed}")
        self.summary.setText(" · ".join(parts))

    def _show_current(self) -> None:
        self.details.show_job(self.table.current_job(), self.controller.options.fill_gaps == "silence")

    def _on_job_changed(self, job: Job) -> None:
        if job.state is State.RUNNING and job.stage is None:        # lista idzie za bieżącą parą
            self.table.select(self.controller.model.jobs.index(job))
        if job is self.table.current_job():
            self._show_current()
        if job.state is not State.RUNNING:
            self._refresh()

    # ------------------------------------------------------------ polecenia

    def add_pair(self, source: Path | None = None, target: Path | None = None) -> None:
        dialog = PairDialog(self, self._ffmpeg_dir, lambda: self.settings.last_dir, source=source, target=target)
        if dialog.exec():
            job = dialog.apply()
            self.settings.last_dir = job.target.parent
            self.controller.add(job)

    def choose_csv(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Lista par", self.settings.last_dir, CSV_FILTER)
        if path:
            self.settings.last_dir = Path(path).parent
            self.controller.load_csv(Path(path))

    def _edit_current(self) -> None:
        job = self.table.current_job()
        if job and self.controller.queue.is_waiting(job):
            self.error("Ta para czeka w kolejce", "Edycja będzie możliwa po zakończeniu albo przerwaniu pracy.")
        elif job and not job.active:
            dialog = PairDialog(self, self._ffmpeg_dir, lambda: self.settings.last_dir, job=job)
            if dialog.exec():
                dialog.apply()
                self.controller.model.refresh(job)
                self._refresh()

    def _remove_selected(self) -> None:
        self.controller.remove(self.table.selected_jobs())

    def _show_menu(self, pos) -> None:
        jobs = [j for j in self.table.selected_jobs() if not j.active]
        if not jobs:
            return
        idle = not self.controller.queue.running and self.controller.ffmpeg_folder() is not None
        output = jobs[0].result.output if len(jobs) == 1 and jobs[0].result else None
        menu = QMenu(self)
        for text, enabled, action in (
                ("Uruchom zaznaczone", idle, lambda: self.controller.start(only=jobs)),
                ("Analizuj zaznaczone", idle, lambda: self.controller.start(analyze_only=True, only=jobs)),
                (None, True, None),
                ("Edytuj…", len(jobs) == 1, self._edit_current),
                ("Pokaż wynik w folderze", bool(output), lambda: reveal(Path(output))),
                ("Usuń z listy", True, self._remove_selected)):
            if text is None:
                menu.addSeparator()
                continue
            item = QAction(text, menu)
            item.setEnabled(enabled)
            item.triggered.connect(lambda _checked=False, run=action: run())
            menu.addAction(item)
        menu.exec(self.table.viewport().mapToGlobal(pos))

    def _ffmpeg_dir(self) -> str | None:
        return self.controller.options.ffmpeg_dir

    def _choose_ffmpeg(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Katalog z ffmpeg i ffprobe")
        if not path:
            return
        self.panel.ffmpeg_dir.set_path(Path(path))
        if self.controller.ffmpeg_folder() is None:
            self.error("W tym katalogu nie ma ffmpeg",
                       f"{path}\n\nWskaż katalog, w którym leżą oba programy: ffmpeg i ffprobe.")

    # ------------------------------------------------------------ Dialogs

    def error(self, title: str, text: str) -> None:
        self._message(QMessageBox.Icon.Warning, title, text).exec()

    def ask_overwrite(self, existing: list[Path], total: int) -> bool | None:
        shown = "\n".join(str(p) for p in existing[:8]) + (f"\n… i {len(existing) - 8} innych" if len(existing) > 8 else "")
        box = self._message(QMessageBox.Icon.Question, "Wynik już istnieje" if total == 1 else
                            f"Gotowe wyniki: {len(existing)} z {total}", shown)
        overwrite = box.addButton("Nadpisz", QMessageBox.ButtonRole.DestructiveRole)
        skip = box.addButton("Pomiń gotowe", QMessageBox.ButtonRole.AcceptRole) if total > 1 else None
        cancel = box.addButton("Anuluj", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(skip or cancel)
        box.exec()
        if box.clickedButton() is overwrite:
            return True
        return False if skip and box.clickedButton() is skip else None

    def _message(self, icon: QMessageBox.Icon, title: str, text: str) -> QMessageBox:
        box = QMessageBox(icon, "Sound Matcher", title, parent=self)
        box.setInformativeText(text)
        return box

    # ------------------------------------------------------------ zdarzenia okna

    def dragEnterEvent(self, event) -> None:
        paths = dropped_paths(event.mimeData())
        if paths and all(p.is_file() for p in paths):
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        event.acceptProposedAction()
        self.open_files(dropped_paths(event.mimeData()))

    def open_files(self, paths: list[Path]) -> None:
        """Upuszczone pliki: listy CSV albo jedna para (rola każdego pliku jest zgadywana)."""
        lists = [p for p in paths if p.suffix.lower() in CSV_EXT]
        media = [p for p in paths if p not in lists]
        for p in lists:
            self.controller.load_csv(p)
        if len(media) == 1:
            self.add_pair(source=media[0])
        elif len(media) == 2:
            self.add_pair(*guess_roles(*media))
        elif media:
            self.error("Upuść dwa pliki naraz", "Jeden ze źródłem dźwięku i jeden z obrazem. "
                                                "Większą liczbę par wygodniej wczytać z pliku CSV.")

    def closeEvent(self, event) -> None:
        queue = self.controller.queue
        if queue.running and not self._closing:
            event.ignore()
            box = self._message(QMessageBox.Icon.Question, "Przerwać pracę i zamknąć?",
                                "Niedokończony plik zostanie usunięty.")
            stop = box.addButton("Przerwij i zamknij", QMessageBox.ButtonRole.DestructiveRole)
            box.setDefaultButton(box.addButton("Pracuj dalej", QMessageBox.ButtonRole.RejectRole))
            box.exec()
            if box.clickedButton() is not stop:
                return
            self._closing = True
            if queue.running:                       # okno zamknie się, gdy proces posprząta po sobie
                queue.running_changed.connect(lambda _running: self.close())
                queue.cancel()
            else:
                self.close()
            return
        self.settings.save_layout("window", self.saveGeometry())
        self.settings.save_layout("splitter", self.splitter.saveState())
        super().closeEvent(event)
