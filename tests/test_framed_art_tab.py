import os
import threading
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from app import settings  # noqa: E402
from app.framed_art_tab import FramedArtTab  # noqa: E402
from app.main_window import MainWindow  # noqa: E402
from app.save_flow import FILTERS  # noqa: E402
from core.cache import Cache  # noqa: E402
from core.catalogue import contour_of, paving_of  # noqa: E402
from core.frame_paving import PavingStopped  # noqa: E402
from core.jobs import JobService  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_the_view_and_the_summary_follow_the_form(qapp):
    tab = FramedArtTab()
    assert tab.view.has_view()
    assert tab.summary_label.text().splitlines()[0] == "Backing 275 x 175 mm, 29 mm in front of it, 15 mm behind (electronics)"
    tab.form.widget("width").setText("40cm")
    assert tab.summary_label.text().startswith("Backing 375 x 175 mm")
    tab.resize(1100, 700)
    assert not tab.view.grab().isNull()                       # painting runs


def test_an_invalid_field_empties_the_view_and_disables_the_buttons(qapp):
    tab = FramedArtTab()
    tab.form.widget("rear_space").setText("60")
    assert not tab.view.has_view() and tab.summary_label.text() == ""
    assert not tab.front_button.isEnabled() and not tab.model_button.isEnabled()
    assert "depth" in tab.form.field_error("rear_space")
    tab.reset_button.click()
    assert tab.view.has_view() and tab.front_button.isEnabled() and tab.model_button.isEnabled()


def test_each_button_asks_for_its_part(qapp):
    tab = FramedArtTab()
    asked = []
    tab.generate_requested.connect(lambda part, params: asked.append((part.key, params["width"])))
    tab.front_button.click()
    tab.model_button.click()
    assert asked == [("framed_art_front", "300mm"), ("framed_art_model", "300mm")]
    tab.set_busy(True)
    assert not tab.front_button.isEnabled() and not tab.model_button.isEnabled()


def test_the_form_is_remembered(qapp):
    FramedArtTab().form.widget("height").setText("250")
    assert FramedArtTab().form.params()["height"] == "250mm"


def test_the_window_connects_the_tab(tmp_path, qapp):
    window = MainWindow(JobService(Cache(tmp_path / "cache")))
    try:
        tab = window.framed_art_tab
        started = []
        window.controller.start = lambda part, params: started.append(part.key) or True
        tab.front_button.click()
        assert started == ["framed_art_front"]
        window._set_busy(True)
        assert not tab.model_button.isEnabled()
        window._set_busy(False)
        assert tab.model_button.isEnabled()
        assert FILTERS[".svg"].startswith("SVG files")
    finally:
        window.close()


def test_the_whole_form_is_visible_in_the_smallest_window(tmp_path, qapp):
    if qapp.platformName() == "offscreen":
        pytest.skip("text widths need real fonts: run with QT_QPA_PLATFORM=windows")
    window = MainWindow(JobService(Cache(tmp_path / "cache")))
    try:
        window.tabs.setCurrentWidget(window.framed_art_tab)
        window.resize(window.minimumSize())
        window.show()
        for _ in range(10):
            qapp.processEvents()
        area = window.framed_art_tab.form_area
        assert window.width() == window.minimumWidth()
        assert area.viewport().width() >= window.framed_art_tab.form.minimumSizeHint().width()
    finally:
        window.close()


def seed_of(tab):
    return tab.form.params()["seed"]


def test_a_new_seed_at_each_launch_and_on_new_shape_and_it_is_on_screen(qapp, monkeypatch):
    draws = iter([111, 9, 222, 9, 222, 333])           # contour and paving at each launch, then the clicks
    monkeypatch.setattr("app.framed_art_tab.random.randrange", lambda n: next(draws))
    tab = FramedArtTab()
    assert seed_of(tab) == 111 and tab.form.widget("seed").text() == "111"
    assert tab.summary_label.text().splitlines()[1] == "Contour: seed 111, covers 50.0 % (216 cm\u00b2)"
    tab = FramedArtTab()                          # the next launch does not take up the old seed
    assert seed_of(tab) == 222
    before = tab.view.beziers()
    tab.shape_button.click()                      # a draw of the same number is drawn again
    assert seed_of(tab) == 333 and tab.view.beziers() != before


def test_a_typed_seed_brings_its_shape_back(qapp):
    tab = FramedArtTab()
    tab.form.widget("seed").setText("4242")
    first = tab.view.beziers()
    tab.shape_button.click()
    tab.form.widget("seed").setText("4242")
    assert tab.view.beziers() == first == contour_of(tab.form.params()).beziers


def test_the_seed_is_not_remembered_and_reset_keeps_it(qapp):
    tab = FramedArtTab()
    tab.form.widget("segments").setText("11")
    tab.form.widget("seed").setText("4242")
    assert "seed" not in settings.load_form("framed_art") and settings.load_form("framed_art")["segments"] == "11"
    tab.reset_button.click()
    assert seed_of(tab) == 4242 and tab.form.params()["segments"] == 8


@pytest.mark.parametrize("text", ["", "12.5", "abc", "1000000"])
def test_a_bad_seed_is_reported_and_not_replaced_silently(qapp, text):
    tab = FramedArtTab()
    tab.form.widget("seed").setText(text)
    assert tab.form.widget("seed").text() == text and tab.form.field_error("seed")
    assert not tab.front_button.isEnabled() and not tab.view.has_view()
    tab.reset_button.click()                      # reset repairs it with a fresh draw
    assert tab.form.is_valid() and tab.view.has_view()


def test_a_coverage_that_does_not_fit_is_said_on_screen(qapp):
    tab = FramedArtTab()
    for name, text in (("segments", "5"), ("randomness", "100"), ("coverage", "75"), ("seed", "3")):
        tab.form.widget(name).setText(text)
    fits = contour_of(tab.form.params()).coverage
    assert tab.summary_label.text().splitlines()[1].startswith("Contour: seed 3, asked 75 %%, this shape fits %.1f %%" % fits)


def test_the_contour_is_painted(qapp):
    tab = FramedArtTab()
    tab.resize(1100, 700)
    image = tab.view.grab().toImage()
    accent = sum(1 for x in range(0, image.width(), 1) for y in range(image.height() // 2, image.height() // 2 + 1)
                 if image.pixelColor(x, y).red() > image.pixelColor(x, y).green() * 1.6)
    assert accent >= 2                            # the middle row crosses the accent line on both sides


def test_the_summary_does_not_overlap_the_view_in_the_smallest_window(tmp_path, qapp):
    if qapp.platformName() == "offscreen":
        pytest.skip("text heights need real fonts: run with QT_QPA_PLATFORM=windows")
    window = MainWindow(JobService(Cache(tmp_path / "cache")))
    try:
        tab = window.framed_art_tab
        window.tabs.setCurrentWidget(tab)
        window.resize(window.minimumSize())
        window.show()
        for _ in range(10):
            qapp.processEvents()
        assert window.height() == window.minimumHeight()
        assert tab.view.geometry().bottom() < tab.summary_label.geometry().top()
        assert tab.summary_label.height() >= tab.summary_label.heightForWidth(tab.summary_label.width())
    finally:
        window.close()


def test_the_paving_is_shown_and_counted(qapp):
    tab = FramedArtTab()
    tab.form.widget("seed").setText("1")
    tab.form.widget("paving_seed").setText("5")
    r = paving_of(tab.form.params())
    assert tab.view.cells() == tuple(c.pieces for c in r.cells) and r.cells
    assert tab.summary_label.text().splitlines()[2] == "Paving: %d cells (asked about 25), average %.1f cm\u00b2, seed 5" % (
        len(r.cells), r.average / 100)


def test_new_paving_draws_the_cells_again_and_keeps_the_contour(qapp):
    tab = FramedArtTab()
    contour, cells, seed = tab.view.beziers(), tab.view.cells(), tab.form.params()["paving_seed"]
    tab.paving_button.click()
    assert tab.form.params()["paving_seed"] != seed and tab.view.cells() != cells and tab.view.beziers() == contour
    cells, seed = tab.view.cells(), tab.form.params()["paving_seed"]
    tab.shape_button.click()
    assert tab.form.params()["paving_seed"] == seed and tab.view.beziers() != contour


def test_the_paving_seed_is_drawn_at_launch_not_remembered_and_kept_by_reset(qapp, monkeypatch):
    draws = iter([1, 41, 2, 42])
    monkeypatch.setattr("app.framed_art_tab.random.randrange", lambda n: next(draws))
    tab = FramedArtTab()
    tab.form.widget("cells").setText("30")
    tab.form.widget("paving_seed").setText("4242")
    assert "paving_seed" not in settings.load_form("framed_art") and settings.load_form("framed_art")["cells"] == "30"
    tab.reset_button.click()
    assert tab.form.params()["paving_seed"] == 4242 and tab.form.params()["cells"] == 25 and tab.form.params()["seed"] == 1
    assert FramedArtTab().form.params()["paving_seed"] == 42


def test_reset_computes_the_paving_once(qapp, monkeypatch):
    tab = FramedArtTab()
    for name, text in (("cells", "12"), ("rotation", "3"), ("cell_segments", "9"), ("width", "400")):
        tab.form.widget(name).setText(text)
    calls = []
    monkeypatch.setattr("app.framed_art_tab.paving_of", lambda p, stop=None: calls.append(p) or paving_of(p, stop))
    tab.reset_button.click()
    assert len(calls) == 1 and calls[0]["cells"] == 25


def test_many_cells_are_computed_after_a_pause(qapp, monkeypatch):
    tab = FramedArtTab()
    calls = []
    monkeypatch.setattr("app.framed_art_tab.paving_of", lambda p, stop=None: calls.append(p) or paving_of(p, stop))
    tab.form.widget("cells").setText("30")
    assert len(calls) == 1 and not tab.paving_timer.isActive()          # a few fitted cells are quick
    tab.form.widget("fit").setText("0")                  # loose cells take about a second: they wait
    tab.form.widget("cells").setText("61")
    assert len(calls) == 1 and tab.paving_timer.isActive() and tab.view.cells() == ()
    assert tab.summary_label.text().splitlines()[2] == "Paving: computing ..."
    assert tab.front_button.isEnabled()                  # the file does not wait for the view
    finish_paving(tab)
    assert len(calls) == 2 and calls[-1]["cells"] == 61 and tab.view.cells() and not tab.paving_timer.isActive()
    tab.form.widget("fit").setText("-1")
    tab.form.widget("cells").setText("120")
    assert tab.paving_timer.isActive()                   # many fitted cells wait too


def test_an_invalid_field_stops_a_waiting_paving(qapp):
    tab = FramedArtTab()
    tab.form.widget("cells").setText("150")
    assert tab.paving_timer.isActive()
    tab.form.widget("fit").setText("-0.5")
    assert not tab.paving_timer.isActive() and not tab.view.has_view() and "fitted" in tab.form.field_error("fit")


def test_a_paving_without_any_cell_is_said_on_screen(qapp):
    tab = FramedArtTab()
    for name, text in (("seed", "1"), ("paving_seed", "1"), ("coverage", "10"), ("cells", "4"), ("fit", "20"), ("width", "50"),
                       ("height", "3000")):
        tab.form.widget(name).setText(text)
    finish_paving(tab)
    r = paving_of(tab.form.params())
    line = tab.summary_label.text().splitlines()[2]
    assert (line == "Paving: no cell fits (asked about 4), seed 1") if not r.cells else line.startswith("Paving: %d cell" % len(r.cells))


def finish_paving(tab):
    """The pause is over and the background computation has ended."""
    if tab.paving_timer.isActive():
        tab.paving_timer.timeout.emit()
    tab.paving_job.wait()


class Held:
    """Stands for paving_of: every computation waits until it is released or told to stop."""

    def __init__(self, monkeypatch):
        self.calls = []                                      # (params, release, stopped)
        monkeypatch.setattr("app.framed_art_tab.paving_of", self)

    def __call__(self, params, stop=None):
        if stop is None:                                     # quick pavings are computed at once
            return paving_of(params)
        release, stopped = threading.Event(), threading.Event()
        self.calls.append((params, release, stopped))
        while not release.wait(0.005):
            if stop():
                stopped.set()
                raise PavingStopped()
        return paving_of(params)

    def started(self, n):
        for _ in range(1000):
            if len(self.calls) >= n:
                return self.calls[n - 1]
            time.sleep(0.005)
        raise AssertionError("computation %d did not start" % n)


def slow_tab(monkeypatch):
    tab, held = FramedArtTab(), Held(monkeypatch)
    tab.form.widget("cells").setText("6")
    tab.form.widget("fit").setText("0")
    tab.paving_timer.timeout.emit()
    return tab, held


def test_slow_cells_are_computed_beside_the_window(qapp, monkeypatch):
    tab, held = slow_tab(monkeypatch)
    params, release, _ = held.started(1)                     # the timeout came back while the computation still runs
    assert tab.paving_job.is_running() and tab.view.cells() == ()
    assert tab.summary_label.text().splitlines()[2] == "Paving: computing ..."
    assert tab.front_button.isEnabled() and params["cells"] == 6
    release.set()
    for _ in range(2000):                                    # the result arrives through the event loop, without help
        qapp.processEvents()
        if tab.view.cells():
            break
        time.sleep(0.005)
    assert tab.view.cells() == tuple(c.pieces for c in paving_of(params).cells) and not tab.paving_job.is_running()


def test_an_edit_stops_the_running_computation_and_its_result_is_not_shown(qapp, monkeypatch):
    tab, held = slow_tab(monkeypatch)
    _, _, first_stopped = held.started(1)
    tab.form.widget("cells").setText("7")
    assert first_stopped.wait(5) and not tab.paving_job.is_running() and tab.paving_timer.isActive()
    tab.paving_timer.timeout.emit()
    params, release, _ = held.started(2)
    release.set()
    tab.paving_job.wait()
    assert params["cells"] == 7 and tab.view.cells() == tuple(c.pieces for c in paving_of(params).cells)


def test_a_change_that_changes_nothing_leaves_the_computation_running(qapp, monkeypatch):
    tab, held = slow_tab(monkeypatch)
    _, release, stopped = held.started(1)
    tab.form.widget("cells").setText("06")
    assert not stopped.is_set() and tab.paving_job.is_running() and not tab.paving_timer.isActive()
    release.set()
    tab.paving_job.wait()
    assert tab.view.cells() and len(held.calls) == 1


def test_an_invalid_field_and_a_quick_paving_stop_the_computation(qapp, monkeypatch):
    tab, held = slow_tab(monkeypatch)
    _, _, stopped = held.started(1)
    tab.form.widget("fit").setText("-0.5")
    assert stopped.wait(5) and not tab.paving_job.is_running() and not tab.view.has_view()
    tab.form.widget("fit").setText("0")
    tab.paving_timer.timeout.emit()
    _, _, stopped = held.started(2)
    tab.form.widget("fit").setText("-1")                     # 6 fitted cells: at once
    assert stopped.wait(5) and not tab.paving_job.is_running() and tab.view.cells()


def test_a_computation_that_fails_is_said_on_screen(qapp, monkeypatch):
    tab = FramedArtTab()

    def broken(params, stop=None):
        raise RuntimeError("out of luck")

    monkeypatch.setattr("app.framed_art_tab.paving_of", broken)
    tab.form.widget("fit").setText("0")
    finish_paving(tab)
    assert tab.summary_label.text().splitlines()[2] == "Paving: failed: out of luck" and tab.view.has_view()


def test_closing_the_window_stops_the_computation(tmp_path, qapp, monkeypatch):
    window = MainWindow(JobService(Cache(tmp_path / "cache")))
    held = Held(monkeypatch)
    tab = window.framed_art_tab
    tab.form.widget("fit").setText("0")
    tab.paving_timer.timeout.emit()
    _, _, stopped = held.started(1)
    window.close()
    assert stopped.is_set() and not tab.paving_job.is_running()
