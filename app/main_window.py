"""Main window of the Cutsheet Generator app: tabs, status bar with the cache size and a clear action, and a log dock.

A thin layer over the core: it gets a JobService (and through it the Cache) and knows nothing about parts or forms; the
tabs emit generate_requested. Worker threads write to the log through the log_requested signal.
"""
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices
from PySide6.QtWidgets import (QDockWidget, QFileDialog, QLabel, QMainWindow, QMessageBox, QPlainTextEdit, QPushButton, QTabWidget, QToolButton, QWidget)

from app.cutsheet_flow import CutsheetFlow, FlowResult, total_score
from app.cutsheet_pdf import write_pdf
from app.drawer_blocks_tab import DrawerBlocksTab
from app.framed_art_tab import FramedArtTab
from app.about import APP_NAME, show_about
from app.job_controller import JobController
from app.theme import STYLESHEET, app_icon
from app.wait_cursor import WaitCursor
from app.save_flow import choose_destination, confirm_overwrite, report_save_error, run_save
from app.settings import data_dir, last_dir, remember_dir
from core.cache import CacheError
from core.catalogue import Part, drawer_block_hardware, drawer_block_pieces, get_part
from core.cutsheet import build_cutsheet
from core.filament_match import DATABASE_NAME, DatabaseError, load_database, match, write_extract
from core.jobs import JobResult, JobService
from core.curves import note_of as curves_note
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


def _choose_cutsheet_file(parent: QWidget | None, start: Path) -> Path | None:
    name, _ = QFileDialog.getSaveFileName(parent, "Save the cutsheet", str(start), "PDF files (*.pdf);;All files (*)")
    return Path(name) if name else None


def _choose_match_file(parent: QWidget | None, start: Path) -> Path | None:
    name, _ = QFileDialog.getSaveFileName(parent, "Save the filament list", str(start), "Excel files (*.xlsx);;All files (*)")
    return Path(name) if name else None


def match_file_name(swatch: str, finish: str) -> str:
    """The suggested name; what a file name cannot hold becomes a space."""
    return " ".join(re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", "Match %s %s" % (swatch, finish)).split()) + ".xlsx"


def _open_pdf(path: Path) -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


@dataclass(frozen=True)
class CutsheetState:
    """The last cutsheet: the form it was made for, the best layouts, their score, the PDF (None when none was written)."""
    params: dict
    solutions: dict
    score: tuple
    path: Path | None


# module-level defaults: the constructor arguments of the same names shadow the imported functions inside __init__
_choose_destination, _confirm_overwrite, _report_save_error = choose_destination, confirm_overwrite, report_save_error


class MainWindow(QMainWindow):
    log_requested = Signal(str)
    result_ready = Signal(object, object)       # Part, JobResult: only for successful jobs

    def __init__(self, service: JobService, *, confirm_clear: Callable[[QWidget, str], bool] | None = None,
                 report_failure: Callable[[QWidget, str, str], None] | None = None,
                 choose_destination: Callable | None = None, confirm_overwrite: Callable | None = None,
                 report_save_error: Callable | None = None, choose_cutsheet: Callable | None = None,
                 open_pdf: Callable | None = None, choose_match: Callable | None = None):
        super().__init__()
        self._choose_match = choose_match or _choose_match_file
        self._choose_cutsheet = choose_cutsheet or _choose_cutsheet_file
        self._open_pdf = open_pdf or _open_pdf
        self._cutsheet: CutsheetState | None = None
        self._refines = 0
        self._best_text = ""
        self.service = service
        self._confirm_clear = confirm_clear or _ask_clear
        self._report_failure = report_failure or _show_failure
        self._choose = choose_destination or _choose_destination
        self._confirm_overwrite = confirm_overwrite or _confirm_overwrite
        self._report_save_error = report_save_error or _report_save_error
        self.last_part: Part | None = None
        self.last_result: JobResult | None = None
        self._busy = False
        self._wait_cursor = WaitCursor()
        self._job_start = 0.0
        self._job_label = ""
        self._pieces_done = 0
        self.setWindowTitle("Cutsheet Generator")
        self.setMinimumSize(930, 640)           # the two rows of draw buttons of the framed art, beside and under its form
        self.setStyleSheet(STYLESHEET)
        self.setWindowIcon(app_icon())

        self.tabs = QTabWidget()
        brand = QLabel("Cutsheet Generator")
        brand.setObjectName("brand")
        self.tabs.setCornerWidget(brand, Qt.TopLeftCorner)
        self.setCentralWidget(self.tabs)
        self.drawer_blocks_tab = DrawerBlocksTab()
        self.add_tab(self.drawer_blocks_tab, "Drawer Blocks")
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
        self.drawer_blocks_tab.generate_requested.connect(self.start_job)
        self.framed_art_tab.generate_requested.connect(self.start_job)
        self.framed_art_tab.match_requested.connect(self.match_filaments)
        self.cutsheet_flow = CutsheetFlow(self)
        self.drawer_blocks_tab.cutsheet_requested.connect(lambda params: self.start_cutsheet(params, refine=False))
        self.drawer_blocks_tab.refine_requested.connect(lambda params: self.start_cutsheet(params, refine=True))
        self.drawer_blocks_tab.form.changed.connect(self._update_refine)
        self.cutsheet_flow.progress.connect(self._on_search_progress)
        self.cutsheet_flow.finished.connect(self._on_cutsheet_found)
        self.cutsheet_flow.failed.connect(self._on_cutsheet_failed)
        self.cancel_button.clicked.connect(self.controller.cancel)
        self.cancel_button.clicked.connect(self.cutsheet_flow.cancel)
        self.controller.job_started.connect(self._on_job_started)
        self.controller.job_line.connect(self.append_log)
        self.controller.job_line.connect(self._count_pieces)
        self.controller.job_finished.connect(self._on_job_finished)
        self.result_ready.connect(self._on_result_ready)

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

    # ---- jobs ----
    def start_job(self, part: Part, params) -> bool:
        if self.controller.is_running():
            return False
        self.append_log("Generating %s with %s" % (part.label, dict(params)))
        return self.controller.start(part, params)

    # ---- filaments ----
    def match_filaments(self, swatch: str, finish: str, wanted) -> Path | None:
        """Write the Excel list of the filaments near the colors of a swatch, where the user says; None when nothing was written."""
        try:
            database = load_database(STANDARD_DATABASE, data_dir() / DATABASE_NAME)
        except DatabaseError as e:
            self.show_status("Filaments not matched: %s" % e)
            self.append_log("Filaments not matched: %s" % e)
            self._report_save_error(self, str(e))
            return None
        result = match(database.entries, wanted)
        start = Path(self.last_save_dir) / match_file_name(swatch, finish)
        while True:
            target = self._choose_match(self, start)
            if target is None:
                self.show_status("Filament list cancelled, nothing written")
                return None
            try:
                write_extract(Path(target), result)
                break
            except OSError as e:
                message = "Cannot write %s: %s. If it is open, close it or give another name." % (target, e.strerror or e)
                self.append_log(message)
                self._report_save_error(self, message)
                start = Path(target)
        self.last_save_dir = Path(target).parent
        text = "Saved %s. Colors without a close filament anywhere: %d of %d" % (target, len(result.uncovered), len(result.wanted))
        if database.skipped:
            text += ". Rows of the workbook without a maker or a color: %d" % database.skipped
        self.show_status(text)
        self.append_log("Matched with %s" % database.path)
        self.append_log(text)
        return Path(target)

    # ---- cutsheet ----
    def start_cutsheet(self, params, *, refine: bool) -> bool:
        if self.controller.is_running() or self.cutsheet_flow.is_running():
            return False
        state = self._cutsheet
        usable = refine and state is not None and state.params == dict(params)
        if refine and not usable:
            return False
        self._refines = self._refines + 1 if refine else 0
        self.append_log("%s %s" % ("Refining the cutsheet of" if refine else "Cutsheet of", dict(params)))
        self._best_text = ""
        self._job_label, self._job_start, self._pieces_done = "cutsheet", time.monotonic(), 0
        self._set_busy(True)
        self._tick()
        self._timer.start()
        return self.cutsheet_flow.start(params, refine=refine, start=state.solutions if usable else None, seed=self._refines)

    def _update_refine(self, *_args) -> None:
        state = self._cutsheet
        self.drawer_blocks_tab.set_refine_enabled(
            state is not None and self.drawer_blocks_tab.form.params() == state.params)

    def _on_search_progress(self, text: str) -> None:
        self._best_text = text

    def _end_search(self) -> None:
        self._timer.stop()
        self._set_busy(False)

    def _on_cutsheet_failed(self, message: str) -> None:
        self._end_search()
        self.show_status("Cutsheet failed: %s" % message)
        self.append_log("Cutsheet failed: %s" % message)
        self._report_save_error(self, message)

    def _on_cutsheet_found(self, result: FlowResult) -> None:
        self._end_search()
        old, params, score = self._cutsheet, result.params, total_score(result.solutions)
        path = old.path if old is not None and result.refine else None
        if result.refine and old is not None and score == old.score:
            self._cutsheet = old
            self._update_refine()
            self.show_status("Refine: no better layout found (%s)" % self._summary_text(old))
            self.append_log("Refine: no better layout")
            return
        pieces, hardware = drawer_block_pieces(params), drawer_block_hardware(params)
        sheet = build_cutsheet(pieces, hardware, params, result.solutions)
        written = self._write_cutsheet(sheet, path, get_part("drawer_blocks").output_names(params)[0])
        self._cutsheet = CutsheetState(params, result.solutions, score, written or path)
        self._update_refine()
        text = self._summary_text(self._cutsheet)
        if written:
            self.show_status("Cutsheet saved: %s" % text)
            self.append_log("Saved %s" % written)
            self._open_pdf(written)
        else:
            self.show_status("Cutsheet cancelled, nothing written (%s)" % text)

    def _summary_text(self, state: CutsheetState) -> str:
        sheet = build_cutsheet(drawer_block_pieces(state.params), drawer_block_hardware(state.params), state.params, state.solutions)
        area = sum(s.length * s.width for s in sheet.sheets)
        waste = 100.0 * sum(s.waste for s in sheet.sheets) / area if area else 0.0
        return "%d %s, waste %.1f %%" % (len(sheet.sheets), "sheet" if len(sheet.sheets) == 1 else "sheets", waste)

    def _write_cutsheet(self, sheet, path: Path | None, list_name: str) -> Path | None:
        """Write the PDF: to `path` when given (a refine), else ask. A failure is reported and another name is offered."""
        start = Path(self.last_save_dir) / (Path(list_name).stem + " cutsheet.pdf")
        while True:
            target = path if path is not None else self._choose_cutsheet(self, start)
            if target is None:
                return None
            try:
                write_pdf(sheet, Path(target))
            except OSError as e:
                self.append_log("Cutsheet not written: %s" % e)
                self._report_save_error(self, str(e))
                path, start = None, Path(target)
                continue
            self.last_save_dir = Path(target).parent
            return Path(target)

    @property
    def last_save_dir(self) -> Path:
        """The folder every save dialog starts in: remembered between launches, My Documents the first time (app.settings)."""
        return last_dir()

    @last_save_dir.setter
    def last_save_dir(self, folder) -> None:
        remember_dir(Path(folder))

    def _set_busy(self, busy: bool) -> None:
        self.drawer_blocks_tab.set_busy(busy)
        self.framed_art_tab.set_busy(busy)
        self.cancel_button.setVisible(busy)
        self.clear_cache_action.setEnabled(not busy)
        self._busy = busy
        self._wait_cursor.set(busy)
        self._update_save_button()

    def _update_save_button(self) -> None:
        self.save_button.setEnabled(self.last_result is not None and not self._busy)
        if self.last_part is not None:
            self.save_button.setToolTip("Save %s again" % self.last_part.label)

    def save_last(self) -> list[Path] | None:
        if self.last_result is None or self.last_result.entry is None:
            return None
        errors = []

        def report(parent, message):
            errors.append(message)
            self._report_save_error(parent, message)

        written = run_save(self.last_result.entry, self.last_save_dir, parent=self, choose=self._choose,
                           confirm=self._confirm_overwrite, report=report)
        if not written:
            self.append_log("Save failed: %s" % errors[0] if errors else "Save cancelled")
            return None
        first = written[0]
        main = self.last_result.entry.outputs[0]
        self.last_save_dir = first.parent.parent if main.is_dir() else first.parent
        self.show_status("Saved %d files in %s" % (len(written), first.parent) if main.is_dir() and len(written) > 1 else "Saved %s" % first)
        for path in written:
            self.append_log("Saved %s" % path)
        log = self.last_result.run.log if self.last_result.run else ""
        for note in filter(None, (tops_note(log), curves_note(log), shapes_note(log))):          # what could not be done as asked
            self.show_status("%s. %s" % (self.statusBar().currentMessage(), note))
            self.append_log(note)
        return written

    def _on_result_ready(self, part: Part, result: JobResult) -> None:
        self.save_last()

    def _on_job_started(self, label: str) -> None:
        self._job_label, self._job_start, self._pieces_done = label, time.monotonic(), 0
        self._set_busy(True)
        self._tick()
        self._timer.start()

    def _tick(self) -> None:
        if self._job_label == "cutsheet":
            text = "Searching the cutsheet ... %d s" % int(time.monotonic() - self._job_start)
            self.show_status(text + (" (best: %s)" % self._best_text if self._best_text else ""))
            return
        text = "Generating %s ... %d s" % (self._job_label, int(time.monotonic() - self._job_start))
        if self._pieces_done:
            text += ", %d %s done" % (self._pieces_done, "piece" if self._pieces_done == 1 else "pieces")
        self.show_status(text)

    def _count_pieces(self, line: str) -> None:
        if line.startswith("wrote Piece"):
            self._pieces_done += 1

    def _on_job_finished(self, part: Part, result: JobResult) -> None:
        self._timer.stop()
        self._set_busy(False)
        self.refresh_cache_info()
        label = part.label
        if result.ok:
            text = "%s: from cache" % label if result.from_cache else "%s: done in %.1f s" % (label, result.elapsed)
            if result.warning:
                text += " (warning: %s)" % result.warning
                self.append_log("warning: %s" % result.warning)
            self.show_status(text)
            self.append_log(text)
            if self.last_result is not None:
                self.last_result.cleanup()
            self.last_part, self.last_result = part, result
            self._update_save_button()
            self.result_ready.emit(part, result)
        elif result.status == "cancelled":
            self.show_status("Cancelled")
            self.append_log("%s: cancelled" % label)
        else:
            details = result.tail(20)
            self.show_status("%s failed: %s" % (label, result.error))
            self.append_log("%s failed: %s" % (label, result.error))
            if details:
                self.append_log(details)
            self._report_failure(self, result.error, details)

    def closeEvent(self, event) -> None:
        self.framed_art_tab.shutdown()
        if self.cutsheet_flow.is_running():
            self.cutsheet_flow.cancel()
            self.cutsheet_flow.wait(30)
        if self.controller.is_running():
            self.controller.cancel()
            self.controller.wait(30)
        if self.last_result is not None:
            self.last_result.cleanup()          # the temp folder of a result that is not cached
        self._wait_cursor.set(False)
        super().closeEvent(event)
