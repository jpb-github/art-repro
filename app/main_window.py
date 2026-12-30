"""Main window of the Art Frame Generator app: tabs, status bar with the cache size and a clear action, and a log dock.

A thin layer over the core: it gets a JobService (and through it the Cache) and knows nothing about parts or forms; the
tab emits generate_requested(params). Worker threads write to the log through the log_requested signal.

Generating: the dialog says what is wanted (app.generate_dialog), then the folder, once, and whether files there may be
replaced. The configuration file (app.configuration) is written into the subfolder at once and stays whatever happens next. Then
the color match file is written and the parts run one after the other (app.outputs); when all are done their files are saved
together into that subfolder, so a failure or Cancel saves none of them. "Save again" saves that last set, the configuration
among them, into the same subfolder of a folder asked anew.
"""
import shutil
import tempfile
import time
from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (QDockWidget, QFileDialog, QLabel, QMainWindow, QMessageBox, QPlainTextEdit, QPushButton, QTabWidget, QToolButton, QWidget)

from app import configuration
from app.framed_art_tab import FramedArtTab
from app.about import APP_NAME, show_about
from app.job_controller import JobController
from app.theme import STYLESHEET, app_icon
from app.generate_dialog import REMEMBERED as OUTPUT_CHOICES, ask_outputs
from app.outputs import CHOICES, folder_name, plan, saved_name
from app.wait_cursor import WaitCursor
from app.save_flow import choose_file, choose_folder, confirm_load, confirm_overwrite, report_load_error, report_save_error, show_notes
from app.settings import data_dir, last_dir, remember_dir, remember_form
from core.cache import CacheError
from core.colors import decode_filaments
from core.catalogue import Part
from core.filament_match import DATABASE_NAME, DatabaseError, load_database, match, write_extract
from core.jobs import JobResult, JobService, SaveConflict, SaveError, existing_targets, save_files
from core.curves import note_of as curves_note
from core.printers import note_of as print_note
from core.shaping import note_of as shapes_note
from core.tops import note_of as tops_note

MAX_LOG_LINES = 5000
STANDARD_DATABASE = Path(__file__).resolve().parent / "assets" / DATABASE_NAME      # the user's, in the settings folder, replaces it


def format_size(n: int) -> str:
    if n < 1024:
        return "%d B" % n
    size = float(n)
    for unit in ("KB", "MB", "GB"):
        size /= 1024
        if size < 1024 or unit == "GB":
            return "%.1f %s" % (size, unit)


def _ask_clear(parent: QWidget, size_text: str) -> bool:
    answer = QMessageBox.question(parent, "Clear cache", "Delete all generated models (%s) from the cache?" % size_text,
                                  QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
    return answer == QMessageBox.Yes


def _show_failure(parent: QWidget, error: str, details: str) -> None:
    box = QMessageBox(QMessageBox.Critical, "Generation failed", error, QMessageBox.Ok, parent)
    box.setDetailedText(details)
    box.exec()


# module-level defaults: the constructor arguments of the same names shadow the imported functions inside __init__
_ask_outputs, _choose_folder = ask_outputs, choose_folder
_confirm_overwrite, _report_save_error = confirm_overwrite, report_save_error
_choose_file, _report_load_error, _show_notes = choose_file, report_load_error, show_notes
_confirm_load = confirm_load


class _Batch:
    """One press of "Generate" while it runs."""

    def __init__(self, params, parts, keep, folder: Path, allowed):
        self.params, self.parts, self.keep, self.folder = params, list(parts), keep, folder
        self.subfolder = folder_name(params)
        self.allowed = set(allowed)                      # the files the user agreed to replace
        self.staging = Path(tempfile.mkdtemp(prefix="artframe_"))
        self.files: list[tuple[Path, str]] = []          # what will be saved: (source, name in the subfolder)
        self.results: list[JobResult] = []
        self.cancelled = False

    def cleanup(self) -> None:
        for result in self.results:
            result.cleanup()                             # the temp folder of a result that is not cached
        shutil.rmtree(self.staging, ignore_errors=True)


class MainWindow(QMainWindow):
    log_requested = Signal(str)

    def __init__(self, service: JobService, *, confirm_clear: Callable[[QWidget, str], bool] | None = None,
                 report_failure: Callable[[QWidget, str, str], None] | None = None,
                 ask_outputs: Callable | None = None, choose_folder: Callable | None = None,
                 confirm_overwrite: Callable | None = None, report_save_error: Callable | None = None,
                 choose_file: Callable | None = None, report_load_error: Callable | None = None,
                 show_notes: Callable | None = None, confirm_load: Callable | None = None):
        super().__init__()
        self.service = service
        self._confirm_clear = confirm_clear or _ask_clear
        self._report_failure = report_failure or _show_failure
        self._ask_outputs = ask_outputs or _ask_outputs
        self._choose_folder = choose_folder or _choose_folder
        self._confirm_overwrite = confirm_overwrite or _confirm_overwrite
        self._report_save_error = report_save_error or _report_save_error
        self._choose_file = choose_file or _choose_file
        self._report_load_error = report_load_error or _report_load_error
        self._show_notes = show_notes or _show_notes
        self._confirm_load = confirm_load or _confirm_load
        self.last_batch: _Batch | None = None            # the files of the last complete generation, for "Save again"
        self._batch: _Batch | None = None                # the one that is running
        self._busy = False
        self._wait_cursor = WaitCursor()
        self._job_start = 0.0
        self._job_label = ""
        self._pieces_done = 0
        self.setWindowTitle("Art Frame Generator")
        self.setMinimumSize(930, 640)           # the form beside the view
        self.setStyleSheet(STYLESHEET)
        self.setWindowIcon(app_icon())

        self.tabs = QTabWidget()
        brand = QLabel("Art Frame Generator")
        brand.setObjectName("brand")
        self.tabs.setCornerWidget(brand, Qt.TopLeftCorner)
        self.setCentralWidget(self.tabs)
        self.framed_art_tab = FramedArtTab()
        self.add_tab(self.framed_art_tab, "Framed Art")

        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(MAX_LOG_LINES)
        self.log_dock = QDockWidget("Log", self)
        self.log_dock.setFeatures(QDockWidget.DockWidgetClosable | QDockWidget.DockWidgetMovable)
        self.log_dock.setWidget(self.log_view)
        self.addDockWidget(Qt.BottomDockWidgetArea, self.log_dock)
        self.resizeDocks([self.log_dock], [120], Qt.Vertical)
        self.log_dock.hide()                      # collapsed by default; View > Log shows it
        self.log_requested.connect(self.append_log)

        self.load_action = QAction("&Load configuration...", self)
        self.load_action.setShortcut(QKeySequence("Ctrl+O"))
        self.load_action.triggered.connect(self.load_configuration)
        self.menuBar().addMenu("&File").addAction(self.load_action)
        self.clear_cache_action = QAction("Clear cache", self)
        self.clear_cache_action.triggered.connect(self.clear_cache)
        self.clear_log_action = QAction("Clear log", self)
        self.clear_log_action.triggered.connect(self.log_view.clear)
        self.menuBar().addMenu("&Cache").addAction(self.clear_cache_action)
        view = self.menuBar().addMenu("&View")
        view.addAction(self.log_dock.toggleViewAction())
        view.addAction(self.clear_log_action)
        self.about_action = QAction("&About %s" % APP_NAME, self)
        self.about_action.triggered.connect(self.show_about)
        self.menuBar().addMenu("&Help").addAction(self.about_action)

        self.cache_label = QLabel()
        button = QToolButton()
        button.setDefaultAction(self.clear_cache_action)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setObjectName("danger")
        self.cancel_button.setVisible(False)
        self.save_button = QPushButton("Save again")
        self.save_button.setEnabled(False)
        self.save_button.clicked.connect(self.save_last)
        self.statusBar().addPermanentWidget(self.cancel_button)
        self.statusBar().addPermanentWidget(self.save_button)
        self.statusBar().addPermanentWidget(self.cache_label)
        self.statusBar().addPermanentWidget(button)
        self.refresh_cache_info()

        self.controller = JobController(service, self)
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._tick)
        self.framed_art_tab.generate_requested.connect(self.generate)
        self.cancel_button.clicked.connect(self.cancel)
        self.controller.job_started.connect(self._on_job_started)
        self.controller.job_line.connect(self.append_log)
        self.controller.job_line.connect(self._count_pieces)
        self.controller.job_finished.connect(self._on_job_finished)

    def show_about(self) -> None:
        show_about(self)

    def add_tab(self, widget: QWidget, title: str) -> int:
        return self.tabs.addTab(widget, title)

    def show_status(self, text: str, timeout_ms: int = 0) -> None:
        self.statusBar().showMessage(text, timeout_ms)

    def append_log(self, text: str) -> None:
        self.log_view.appendPlainText(text)

    def cache_summary(self) -> str:
        try:
            cache = self.service.cache
            n, size = len(cache.entries()), cache.size()
        except (OSError, CacheError) as e:
            return "Cache: unavailable (%s)" % e
        return "Cache: %s in %d %s" % (format_size(size), n, "entry" if n == 1 else "entries")

    def refresh_cache_info(self) -> None:
        self.cache_label.setText(self.cache_summary())

    def clear_cache(self) -> bool:
        try:
            size_text = format_size(self.service.cache.size())
        except (OSError, CacheError):
            size_text = "unknown size"
        if not self._confirm_clear(self, size_text):
            return False
        try:
            freed = self.service.cache.clear()
        except (OSError, CacheError) as e:
            message = "Cannot clear the cache: %s" % e
            self.show_status(message)
            self.append_log(message)
            self.refresh_cache_info()
            return False
        message = "Cache cleared (%s freed)" % format_size(freed)
        self.show_status(message)
        self.append_log(message)
        self.refresh_cache_info()
        return True

    # ---- loading ----
    def load_configuration(self) -> bool:
        """"File > Load configuration...": the form and the checked outputs as an earlier "Generate" kept them."""
        if self._busy:
            return False
        path = self._choose_file(self, self.last_save_dir)
        if path is None:
            return False
        path = Path(path)
        try:
            loaded = configuration.read(path)
        except configuration.ConfigurationError as e:
            self.show_status("Not loaded: %s" % e)
            self.append_log("Not loaded: %s" % e)
            self._report_load_error(self, str(e))
            return False
        if self.framed_art_tab.unsaved_changes(loaded.values) and not self._confirm_load(self):
            self.show_status("Nothing loaded: the parameters stay")
            return False
        notes = loaded.notes + self.framed_art_tab.load_configuration(loaded.values)
        self.framed_art_tab.mark_saved()
        remember_form(OUTPUT_CHOICES, {key: key in loaded.outputs for key, _ in CHOICES})
        folder = path.parent                     # beside the run's subfolder, so the next run does not go inside it
        self.last_save_dir = folder.parent if folder.name.startswith("Framed Art print ") else folder
        self.show_status("Loaded %s" % path)
        self.append_log("Loaded %s" % path)
        for note in notes:
            self.append_log(note)
        if notes:
            self._show_notes(self, notes)
        return True

    # ---- generating ----
    def generate(self, params) -> bool:
        """Ask what and where, then make it; False when nothing was started."""
        if self._batch is not None or self.controller.is_running():
            return False
        chosen = self._ask_outputs(self, params)
        if not chosen:
            return False
        parts, keep, match_name = plan(params, chosen)
        names = [saved_name(part.key, name) for part in parts for name in keep[part.key]] + ([match_name] if match_name else [])
        if not names:
            return False
        folder = self._choose_folder(self, self.last_save_dir)
        if folder is None:
            self.show_status("Cancelled, nothing generated")
            return False
        folder = Path(folder)
        prints = any(part.key == "framed_art_print" for part in parts)
        existing = existing_targets(folder / folder_name(params), [*filter(None, names), configuration.NAME], prints)
        if existing and not self._confirm_overwrite(self, existing):
            self.show_status("Nothing generated: the existing files stay")
            return False
        self.last_save_dir = folder
        batch = _Batch(params, parts, keep, folder, existing)
        if not self._write_configuration(batch, chosen):
            batch.cleanup()
            return False
        if match_name and not self._write_match(batch, match_name):
            batch.cleanup()
            return False
        self._batch = batch
        self._next_job()
        return True

    def _write_configuration(self, batch: _Batch, outputs: tuple) -> bool:
        """The configuration file into the subfolder, at once: it stays when the generation fails or is cancelled. The copy in
        the staging folder is for "Save again"."""
        target = batch.folder / batch.subfolder / configuration.NAME
        try:
            configuration.write(target, self.framed_art_tab.form.raw(), outputs)
            shutil.copyfile(target, batch.staging / configuration.NAME)
        except OSError as e:
            self.show_status("Configuration not saved: %s" % e)
            self.append_log("Configuration not saved: %s" % e)
            self._report_save_error(self, str(e))
            return False
        self.append_log("Saved %s" % target)
        self.framed_art_tab.mark_saved()
        return True

    def _write_match(self, batch: _Batch, name: str) -> bool:
        """The Excel list of the filaments near the colors of the swatch, into the staging folder."""
        try:
            database = load_database(STANDARD_DATABASE, data_dir() / DATABASE_NAME)
            result = match(database.entries, decode_filaments(batch.params["swatch_filaments"]))
            write_extract(batch.staging / name, result)
        except (DatabaseError, OSError) as e:
            self.show_status("Filaments not matched: %s" % e)
            self.append_log("Filaments not matched: %s" % e)
            self._report_save_error(self, str(e))
            return False
        batch.files.append((batch.staging / name, name))
        text = "Colors without a close filament anywhere: %d of %d" % (len(result.uncovered), len(result.wanted))
        if database.skipped:
            text += ". Rows of the workbook without a maker or a color: %d" % database.skipped
        self.append_log("Matched with %s" % database.path)
        self.append_log(text)
        return True

    def _next_job(self) -> None:
        """Run the next part of the batch; with none left, save what was made."""
        batch = self._batch
        if batch.parts:
            part = batch.parts.pop(0)
            self.append_log("Generating %s with %s" % (part.label, dict(batch.params)))
            self.controller.start(part, batch.params)
            return
        self._batch = None
        self._set_busy(False)
        if self.last_batch is not None:
            self.last_batch.cleanup()
        self.last_batch = batch
        self._update_save_button()
        self._save(batch, batch.folder, batch.allowed)

    def cancel(self) -> None:
        if self._batch is not None:
            self._batch.cancelled = True
        self.controller.cancel()

    def _save(self, batch: _Batch, folder: Path, allowed: set, more: tuple = ()) -> list[Path] | None:
        """Copy the files of the batch (and `more`) into its subfolder of folder; files not in `allowed` are replaced only after
        asking."""
        target = folder / batch.subfolder
        files = [*batch.files, *more]
        try:
            try:
                written = save_files(files, target)
            except SaveConflict as conflict:
                appeared = [p for p in conflict.paths if p not in allowed]
                if appeared and not self._confirm_overwrite(self, appeared):
                    self.show_status("Nothing saved: the existing files stay. Save again chooses another folder")
                    return None
                written = save_files(files, target, overwrite=True)
        except SaveError as e:
            self.show_status("Save failed: %s" % e)
            self.append_log("Save failed: %s" % e)
            self._report_save_error(self, str(e))
            return None
        self.last_save_dir = folder
        self.show_status("Saved %s" % written[0] if len(written) == 1 else "Saved %d files in %s" % (len(written), target))
        for path in written:
            self.append_log("Saved %s" % path)
        logs = {r.entry.type: r.run.log for r in batch.results if r.run}
        printed = logs.get("framed_art_print", "")
        log = logs.get("framed_art_model", printed)                     # both build the same elements: said once
        for note in filter(None, (tops_note(log), curves_note(log), shapes_note(log), print_note(printed))):    # not as asked
            self.show_status("%s. %s" % (self.statusBar().currentMessage(), note))
            self.append_log(note)
        return written

    @property
    def last_save_dir(self) -> Path:
        """The folder every save dialog starts in: remembered between launches, My Documents the first time (app.settings)."""
        return last_dir()

    @last_save_dir.setter
    def last_save_dir(self, folder) -> None:
        remember_dir(Path(folder))

    def _set_busy(self, busy: bool) -> None:
        self.framed_art_tab.set_busy(busy)
        self.cancel_button.setVisible(busy)
        self.clear_cache_action.setEnabled(not busy)
        self.load_action.setEnabled(not busy)
        self._busy = busy
        self._wait_cursor.set(busy)
        self._update_save_button()

    def _update_save_button(self) -> None:
        self.save_button.setEnabled(self.last_batch is not None and not self._busy)
        if self.last_batch is not None:
            self.save_button.setToolTip("Save again: %s" % ", ".join(n or "print files" for _, n in self.last_batch.files))

    def save_last(self) -> list[Path] | None:
        if self.last_batch is None:
            return None
        folder = self._choose_folder(self, self.last_save_dir)
        if folder is None:
            self.append_log("Save cancelled")
            return None
        config = (self.last_batch.staging / configuration.NAME, configuration.NAME)
        return self._save(self.last_batch, Path(folder), set(), (config,))

    def _on_job_started(self, label: str) -> None:
        self._job_label, self._job_start, self._pieces_done = label, time.monotonic(), 0
        self._set_busy(True)
        self._tick()
        self._timer.start()

    def _tick(self) -> None:
        text = "Generating %s ... %d s" % (self._job_label, int(time.monotonic() - self._job_start))
        if self._pieces_done:
            text += ", %d %s done" % (self._pieces_done, "piece" if self._pieces_done == 1 else "pieces")
        self.show_status(text)

    def _count_pieces(self, line: str) -> None:
        if line.startswith("wrote Piece"):
            self._pieces_done += 1

    def _on_job_finished(self, part: Part, result: JobResult) -> None:
        self._timer.stop()
        self.refresh_cache_info()
        batch, label = self._batch, part.label
        if batch is None:                                   # the window is closing
            result.cleanup()
            return
        if result.ok:
            text = "%s: from cache" % label if result.from_cache else "%s: done in %.1f s" % (label, result.elapsed)
            if result.warning:
                text += " (warning: %s)" % result.warning
                self.append_log("warning: %s" % result.warning)
            self.show_status(text)
            self.append_log(text)
            batch.results.append(result)
            made = {p.name: p for p in result.entry.outputs}
            batch.files += [(made[name], saved_name(part.key, name)) for name in batch.keep[part.key]]
            if not batch.cancelled:
                self._next_job()
                return
        self._batch = None
        self._set_busy(False)
        if result.ok or result.status == "cancelled":
            self.show_status("Cancelled, nothing saved")
            self.append_log("%s: cancelled" % label)
        else:
            result.cleanup()
            details = result.tail(20)
            self.show_status("%s failed: %s" % (label, result.error))
            self.append_log("%s failed: %s" % (label, result.error))
            if details:
                self.append_log(details)
            self._report_failure(self, result.error, details)
        batch.cleanup()

    def closeEvent(self, event) -> None:
        self.framed_art_tab.shutdown()
        batch, self._batch = self._batch, None
        if self.controller.is_running():
            self.controller.cancel()
            self.controller.wait(30)
        for held in (batch, self.last_batch):
            if held is not None:
                held.cleanup()
        self.last_batch = None
        self._wait_cursor.set(False)
        super().closeEvent(event)
