"""The paving computed beside the window, one at a time: starting another or cancelling tells the running one to stop.

The thread touches nothing of Qt: it leaves its result in its own record, and a timer of the window's thread picks it up and emits
finished(params, paving, error) (paving None when it failed). A cancelled computation emits nothing. The thread is a daemon, so an
unfinished one never keeps the app from closing.
"""
import threading
from typing import Callable

from PySide6.QtCore import QObject, QTimer, Signal

POLL_MS = 50


class _Run:
    def __init__(self, compute: Callable, params: dict):
        self.params = params
        self.stop = threading.Event()
        self.paving, self.error = None, ""
        self.thread = threading.Thread(target=self._work, args=(compute,), daemon=True)

    def _work(self, compute) -> None:
        try:
            self.paving = compute(self.params, self.stop.is_set)
        except Exception as e:              # never let a thread die silently (a stopped one is not looked at)
            self.error = str(e) or type(e).__name__


class PavingJob(QObject):
    finished = Signal(object, object, str)

    def __init__(self, compute: Callable, parent: QObject | None = None):
        """compute(params, stop) returns the paving; stop() true: give up (by raising)."""
        super().__init__(parent)
        self._compute = compute
        self._run: _Run | None = None
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(POLL_MS)
        self._poll_timer.timeout.connect(self._poll)

    def is_running(self) -> bool:
        return self._run is not None

    def params(self) -> dict | None:
        """The parameters of the running computation."""
        return self._run.params if self._run else None

    def start(self, params: dict) -> None:
        self.cancel()
        self._run = _Run(self._compute, params)
        self._run.thread.start()
        self._poll_timer.start()

    def cancel(self) -> None:
        if self._run:
            self._run.stop.set()
            self._run = None
        self._poll_timer.stop()

    def wait(self, seconds: float = 120) -> None:
        """Block until the running computation has ended, and report it."""
        if self._run:
            self._run.thread.join(seconds)
            self._poll()

    def shutdown(self, seconds: float = 5) -> None:
        run = self._run
        self.cancel()
        if run:
            run.thread.join(seconds)

    def _poll(self) -> None:
        run = self._run
        if run is None or run.thread.is_alive():
            return
        self._run = None
        self._poll_timer.stop()
        self.finished.emit(run.params, run.paving, run.error)
