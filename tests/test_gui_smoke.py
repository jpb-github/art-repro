"""End-to-end smoke test of the window with the real JobService and the bundled generators: generate and save."""
import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from app.main_window import MainWindow  # noqa: E402
from core.cache import Cache  # noqa: E402
from core.jobs import JobService  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_framed_art_saves_the_svg_and_the_step_and_generates_every_time(tmp_path, qapp):
    targets = [tmp_path / "front.svg", tmp_path / "frame.step", tmp_path / "again.step"]
    failures, save_errors = [], []
    w = MainWindow(JobService(Cache(tmp_path / "cache")), report_failure=lambda *a: failures.append(a),
                   choose_destination=lambda parent, start, is_folder: targets.pop(0), confirm_overwrite=lambda parent, paths: True,
                   report_save_error=lambda parent, m: save_errors.append(m))
    try:
        w.show()
        tab = w.framed_art_tab

        def run(button):
            button.click()
            end = time.monotonic() + 120
            while w.controller.is_running() and time.monotonic() < end:
                qapp.processEvents()
                time.sleep(0.02)
            qapp.processEvents()
            assert not w.controller.is_running(), "job did not finish"
            assert failures == [] and save_errors == []
            assert w.last_result.ok

        run(tab.front_button)
        assert (tmp_path / "front.svg").read_text(encoding="utf-8").startswith("<?xml")
        run(tab.model_button)
        assert not w.last_result.from_cache and (tmp_path / "frame.step").read_text(errors="replace").startswith("ISO-10303-21")
        run(tab.model_button)
        assert not w.last_result.from_cache and (tmp_path / "again.step").stat().st_size > 0
        assert w.service.cache.entries() == []
    finally:
        w.controller.cancel()
        w.controller.wait(30)
        w.close()
