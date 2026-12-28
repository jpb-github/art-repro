"""The framed art is never cached: every request runs the generator, and its temporary files do not stay behind."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from app.main_window import MainWindow  # noqa: E402
from core.cache import Cache  # noqa: E402
from core.catalogue import get_part  # noqa: E402
from core.jobs import JobService  # noqa: E402

FRONT = get_part("framed_art_front")


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_neither_part_is_cached():
    assert not FRONT.cached and not get_part("framed_art_model").cached


def test_every_request_runs_the_generator_and_nothing_enters_the_cache(tmp_path):
    cache = Cache(tmp_path / "cache")
    service = JobService(cache)
    first, second = service.get(FRONT, {"seed": "5"}), service.get(FRONT, {"seed": "5"})
    try:
        for r in (first, second):
            assert r.ok and not r.from_cache and r.run is not None and r.transient and not r.warning
            assert r.entry.outputs[0].name == "Framed Art front 300x200 seed 5-0-0.svg" and r.entry.outputs[0].is_file()
        assert first.entry.outputs[0] != second.entry.outputs[0]
        assert cache.entries() == []
    finally:
        first.cleanup()
        second.cleanup()
    assert not first.entry.outputs[0].parent.exists() and not second.entry.outputs[0].parent.exists()


def test_closing_the_window_removes_the_last_result(tmp_path, qapp):
    window = MainWindow(JobService(Cache(tmp_path / "cache")), ask_outputs=lambda parent, p: ("svg",),
                        choose_folder=lambda parent, start: tmp_path)
    assert window.generate(FRONT.normalise({}))
    assert window.controller.wait(60)
    folder = window.last_batch.results[0].entry.outputs[0].parent
    assert folder.is_dir() and list(tmp_path.glob("*/2D map.svg"))
    window.close()
    assert not folder.exists()
