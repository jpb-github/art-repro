"""End-to-end smoke test of the window with the real JobService and the bundled generators: generate and save."""
import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from app.main_window import MainWindow  # noqa: E402
from app.outputs import MODEL, SVG  # noqa: E402
from core.cache import Cache  # noqa: E402
from core.jobs import JobService  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_framed_art_saves_the_svg_and_the_step_and_generates_every_time(tmp_path, qapp):
    wanted = [(SVG,), (MODEL,), (MODEL,)]
    folders = [tmp_path / "front", tmp_path / "frame", tmp_path / "again"]
    failures, save_errors = [], []
    w = MainWindow(JobService(Cache(tmp_path / "cache")), report_failure=lambda *a: failures.append(a),
                   ask_outputs=lambda parent, p: wanted.pop(0), choose_folder=lambda parent, start: folders.pop(0),
                   report_save_error=lambda parent, m: save_errors.append(m))
    try:
        w.show()

        def run():
            w.framed_art_tab.generate_button.click()
            end = time.monotonic() + 120
            while w._batch is not None and time.monotonic() < end:
                qapp.processEvents()
                time.sleep(0.02)
            assert w._batch is None, "job did not finish"
            assert failures == [] and save_errors == []
            assert all(r.ok and not r.from_cache for r in w.last_batch.results)

        run()
        assert next((tmp_path / "front").glob("*/2D map.svg")).read_text(encoding="utf-8").startswith("<?xml")
        run()
        assert next((tmp_path / "frame").glob("*/Full 3D model.step")).read_text(errors="replace").startswith("ISO-10303-21")
        run()
        assert next((tmp_path / "again").glob("*/Full 3D model.step")).stat().st_size > 0
        assert w.service.cache.entries() == []
    finally:
        w.controller.cancel()
        w.controller.wait(30)
        w.close()
