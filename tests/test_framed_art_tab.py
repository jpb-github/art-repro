import os
import threading
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from app import settings  # noqa: E402
from app.framed_art_tab import FramedArtTab  # noqa: E402
from app.front_view import grey_of, number_pixels  # noqa: E402
from app.main_window import MainWindow  # noqa: E402
from app.save_flow import FILTERS  # noqa: E402
from core.cache import Cache  # noqa: E402
from core.catalogue import contour_of, elements_of, height_map_of, paving_of  # noqa: E402
from core.elements import Element  # noqa: E402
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
        form = window.framed_art_tab.form
        form.set_open_sections(form.sections())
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
    draws = iter([111, 9, 8, 7, 3, 5, 4, 222, 9, 8, 7, 3, 5, 4, 222, 333])  # contour, paving, heights, tops, curves, colors; clicks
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


@pytest.mark.parametrize("cells", [False, True])
def test_the_summary_does_not_overlap_the_view_in_the_smallest_window(tmp_path, qapp, cells):
    if qapp.platformName() == "offscreen":
        pytest.skip("text heights need real fonts: run with QT_QPA_PLATFORM=windows")
    window = MainWindow(JobService(Cache(tmp_path / "cache")))
    try:
        tab = window.framed_art_tab
        window.tabs.setCurrentWidget(tab)
        window.resize(window.minimumSize())
        window.show()
        if cells:                                               # with cells the heights line is at its longest
            place(tab, cells="200", height_max="100", height_steps="20")
        for _ in range(10):
            qapp.processEvents()
        assert window.height() == window.minimumHeight()
        assert tab.view.geometry().bottom() < tab.summary_label.geometry().top()
        assert tab.summary_label.height() >= tab.summary_label.heightForWidth(tab.summary_label.width())
    finally:
        window.close()


OUT_OF_DATE = "Paving: out of date, press New paving"


def paving_line(tab):
    return tab.summary_label.text().splitlines()[2]


def drawn(cells):
    return tuple(c.pieces for c in cells)


def place(tab, **fields):
    """Type the fields and a paving seed, press New paving and wait for the cells."""
    fields.setdefault("paving_seed", "5")
    for name, text in fields.items():
        tab.form.set_value(name, text)
    tab.paving_button.click()
    tab.paving_job.wait()
    return paving_of(tab.form.params())


def counting(monkeypatch):
    calls = []
    monkeypatch.setattr("app.framed_art_tab.paving_of", lambda p, stop=None: calls.append(p) or paving_of(p, stop))
    return calls


def test_no_cells_until_new_paving_is_pressed(qapp, monkeypatch):
    calls = counting(monkeypatch)
    tab = FramedArtTab()
    assert tab.view.cells() == () and paving_line(tab) == OUT_OF_DATE
    for name, text in (("cells", "12"), ("rotation", "3"), ("width", "400"), ("seed", "8"), ("paving_seed", "6")):
        tab.form.widget(name).setText(text)
    tab.shape_button.click()
    tab.reset_button.click()
    assert calls == [] and tab.view.cells() == ()
    tab.paving_button.click()
    assert len(calls) == 1 and tab.view.cells()


def test_the_placed_paving_is_shown_and_counted(qapp):
    tab = FramedArtTab()
    r = place(tab, seed="1", paving_seed="5")
    assert tab.view.cells() == drawn(r.cells) and r.cells and tab.form.params()["paving_seed"] == 5
    assert paving_line(tab) == "Paving: %d cells (asked about 25), average %.1f cm\u00b2, seed 5" % (len(r.cells), r.average / 100)


def test_new_paving_draws_a_seed_unless_one_was_typed_since_the_last_press(qapp, monkeypatch):
    draws = iter([1, 41, 7, 6, 3, 5, 4, 41, 77, 88])       # launch: contour, paving, heights, tops, curves, colors; presses
    monkeypatch.setattr("app.framed_art_tab.random.randrange", lambda n: next(draws))
    tab = FramedArtTab()
    contour = tab.view.beziers()
    tab.paving_button.click()                           # nothing typed since launch: a new seed
    assert tab.form.params()["paving_seed"] == 77 and tab.view.cells() == drawn(paving_of(tab.form.params()).cells)
    tab.form.widget("paving_seed").setText("4242")
    tab.paving_button.click()                           # typed: used as it is
    assert tab.form.params()["paving_seed"] == 4242 and tab.view.cells() == drawn(paving_of(tab.form.params()).cells)
    tab.paving_button.click()                           # not typed since: a new one
    assert tab.form.params()["paving_seed"] == 88 and tab.view.beziers() == contour


def test_a_seed_typed_before_the_first_press_is_used(qapp):
    tab = FramedArtTab()
    tab.form.widget("paving_seed").setText("1234")
    tab.paving_button.click()
    assert tab.form.params()["paving_seed"] == 1234 and tab.view.cells()


@pytest.mark.parametrize("name, text", [("width", "400"), ("height", "250"), ("border", "20"), ("segments", "9"),
                                        ("coverage", "40"), ("randomness", "10"), ("seed", "2"), ("cells", "12"),
                                        ("cell_segments", "9"), ("cell_randomness", "5"), ("cell_outline", "Geometric"),
                                        ("fit", "0"), ("rotation", "2"), ("paving_seed", "6")])
def test_a_change_that_affects_the_cells_hides_them_and_changing_back_shows_them(qapp, name, text):
    tab = FramedArtTab()
    tab.form.set_value("seed", 1)
    place(tab, cells="8")
    cells, old = tab.view.cells(), tab.form.raw()[name]
    tab.form.set_value(name, text)
    assert tab.view.cells() == () and paving_line(tab) == OUT_OF_DATE and tab.view.has_view()
    tab.form.set_value(name, old)
    assert tab.view.cells() == cells


@pytest.mark.parametrize("name, text", [("depth", "60"), ("backing", "5"), ("groove", "5"), ("rear_space", "10")])
def test_a_change_that_does_not_affect_the_cells_keeps_them(qapp, name, text):
    tab = FramedArtTab()
    place(tab, cells="8")
    cells = tab.view.cells()
    tab.form.widget(name).setText(text)
    assert tab.view.cells() == cells and paving_line(tab).startswith("Paving: ") and paving_line(tab) != OUT_OF_DATE


def test_an_invalid_form_disables_new_paving_and_keeps_the_cells_for_later(qapp):
    tab = FramedArtTab()
    place(tab, cells="8")
    cells = tab.view.cells()
    tab.form.widget("fit").setText("-0.5")
    assert not tab.paving_button.isEnabled() and not tab.view.has_view() and "fitted" in tab.form.field_error("fit")
    tab.form.widget("fit").setText("-1")
    assert tab.paving_button.isEnabled() and tab.view.cells() == cells


def test_the_paving_seed_is_drawn_at_launch_not_remembered_and_kept_by_reset(qapp, monkeypatch):
    draws = iter([1, 41, 7, 6, 3, 5, 4, 2, 42, 7, 6, 3, 5, 4])
    monkeypatch.setattr("app.framed_art_tab.random.randrange", lambda n: next(draws))
    tab = FramedArtTab()
    tab.form.widget("cells").setText("30")
    tab.form.widget("paving_seed").setText("4242")
    assert "paving_seed" not in settings.load_form("framed_art") and settings.load_form("framed_art")["cells"] == "30"
    tab.reset_button.click()
    assert tab.form.params()["paving_seed"] == 4242 and tab.form.params()["cells"] == 25 and tab.form.params()["seed"] == 1
    assert FramedArtTab().form.params()["paving_seed"] == 42


def test_a_paving_without_any_cell_is_said_on_screen(qapp):
    tab = FramedArtTab()
    r = place(tab, seed="1", paving_seed="1", coverage="10", cells="4", fit="20", width="50", height="3000")
    line = paving_line(tab)
    assert (line == "Paving: no cell fits (asked about 4), seed 1") if not r.cells else line.startswith("Paving: %d cell" % len(r.cells))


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


def slow_tab(monkeypatch, **fields):
    tab, held = FramedArtTab(), Held(monkeypatch)
    for name, text in {"cells": "6", "fit": "0", "paving_seed": "5", **fields}.items():
        tab.form.set_value(name, text)
    tab.paving_button.click()
    return tab, held


@pytest.mark.parametrize("fields", [{}, {"fit": "-1", "cells": "120"}])
def test_slow_cells_are_computed_beside_the_window(qapp, monkeypatch, fields):
    tab, held = slow_tab(monkeypatch, **fields)
    params, release, _ = held.started(1)                     # the click came back while the computation still runs
    assert tab.paving_job.is_running() and tab.view.cells() == () and paving_line(tab) == "Paving: computing ..."
    assert tab.front_button.isEnabled()
    release.set()
    for _ in range(4000):                                    # the result arrives through the event loop, without help
        qapp.processEvents()
        if tab.view.cells():
            break
        time.sleep(0.005)
    assert tab.view.cells() == drawn(paving_of(params).cells) and not tab.paving_job.is_running()


def test_an_edit_of_the_cells_stops_the_computation_and_changing_back_brings_nothing_stale(qapp, monkeypatch):
    tab, held = slow_tab(monkeypatch)
    _, _, stopped = held.started(1)
    tab.form.widget("width").setText("400")
    assert stopped.wait(5) and not tab.paving_job.is_running() and paving_line(tab) == OUT_OF_DATE
    tab.form.widget("width").setText("300")
    assert tab.view.cells() == () and paving_line(tab) == OUT_OF_DATE and len(held.calls) == 1


def test_an_edit_that_leaves_the_cells_alone_leaves_the_computation_running(qapp, monkeypatch):
    tab, held = slow_tab(monkeypatch)
    _, release, stopped = held.started(1)
    tab.form.widget("depth").setText("60")
    tab.form.widget("cells").setText("06")
    assert not stopped.is_set() and tab.paving_job.is_running() and paving_line(tab) == "Paving: computing ..."
    release.set()
    tab.paving_job.wait()
    assert tab.view.cells() and tab.summary_label.text().startswith("Backing 275 x 175 mm, 39 mm in front")


def test_a_second_press_and_an_invalid_field_stop_the_computation(qapp, monkeypatch):
    tab, held = slow_tab(monkeypatch)
    _, _, first = held.started(1)
    tab.paving_button.click()
    _, _, second = held.started(2)
    assert first.wait(5) and not second.is_set()
    tab.form.widget("fit").setText("-0.5")
    assert second.wait(5) and not tab.paving_job.is_running() and not tab.view.has_view()


def test_a_computation_that_fails_is_said_on_screen(qapp, monkeypatch):
    tab = FramedArtTab()

    def broken(params, stop=None):
        raise RuntimeError("out of luck")

    monkeypatch.setattr("app.framed_art_tab.paving_of", broken)
    tab.form.widget("fit").setText("0")
    tab.paving_button.click()
    tab.paving_job.wait()
    assert paving_line(tab) == "Paving: failed: out of luck" and tab.view.has_view()


def test_closing_the_window_stops_the_computation(tmp_path, qapp, monkeypatch):
    window = MainWindow(JobService(Cache(tmp_path / "cache")))
    held = Held(monkeypatch)
    tab = window.framed_art_tab
    tab.form.widget("fit").setText("0")
    tab.paving_button.click()
    _, _, stopped = held.started(1)
    window.close()
    assert stopped.is_set() and not tab.paving_job.is_running()


# ---- the height map ----

def heights_line(tab):
    return tab.summary_label.text().splitlines()[3]


def test_the_height_map_is_drawn_at_once_and_follows_the_form(qapp):
    tab = FramedArtTab()
    tab.form.set_value("seed", 1)
    tab.form.set_value("map_seed", 3)
    assert tab.view.height_map() == height_map_of(tab.form.params())
    assert heights_line(tab) == "Heights: 8 regions, levels 5 / 10 / 15 / 20 / 25 mm, seed 3"
    for name, text in (("map_style", "Rings"), ("map_order", "Random"), ("height_max", "40"), ("map_regions", "5"),
                       ("map_smoothness", "80"), ("width", "400"), ("seed", "2")):
        before = tab.view.height_map()
        tab.form.set_value(name, text)
        assert tab.view.height_map() != before and tab.view.height_map() == height_map_of(tab.form.params())
    tab.form.set_value("height_steps", "20")
    assert heights_line(tab) == "Heights: 5 regions, 22 levels from 5 to 40 mm, seed 3"
    tab.form.set_value("height_max", "5")
    assert heights_line(tab) == "Heights: 5 regions, flat at 5 mm, seed 3"
    tab.form.set_value("height_max", "4")
    assert tab.view.height_map() is None and "min height" in tab.form.field_error("height_max")


def test_the_map_parameters_leave_the_cells_alone(qapp, monkeypatch):
    tab = FramedArtTab()
    place(tab, cells="8")
    cells, calls = tab.view.cells(), counting(monkeypatch)
    for name, text in (("map_style", "Spiral"), ("map_order", "Ordered"), ("height_min", "2"), ("height_steps", "5"),
                       ("map_regions", "4"), ("map_smoothness", "0"), ("map_seed", "5")):
        tab.form.set_value(name, text)
    tab.heights_button.click()
    assert tab.view.cells() == cells and calls == []


def test_the_map_is_computed_only_when_it_changes(qapp, monkeypatch):
    tab = FramedArtTab()
    calls = []
    monkeypatch.setattr("app.framed_art_tab.height_map_of", lambda p: calls.append(p) or height_map_of(p))
    tab.form.set_value("depth", "60")
    tab.form.set_value("cells", "12")
    tab.paving_button.click()
    assert calls == []
    tab.form.set_value("map_regions", "12")
    assert len(calls) == 1
    tab.reset_button.click()
    assert len(calls) == 2


def test_new_heights_redraws_the_map_only_and_its_seed_behaves_like_the_others(qapp, monkeypatch):
    draws = iter([1, 41, 7, 6, 3, 5, 4, 7, 99, 2, 42, 8, 6, 3, 5, 4])
    monkeypatch.setattr("app.framed_art_tab.random.randrange", lambda n: next(draws))
    tab = FramedArtTab()
    contour, before = tab.view.beziers(), tab.view.height_map()
    tab.heights_button.click()                      # a draw of the same number is drawn again
    assert tab.form.params()["map_seed"] == 99 and tab.view.height_map() != before and tab.view.beziers() == contour
    tab.form.set_value("map_regions", "9")
    assert "map_seed" not in settings.load_form("framed_art")
    tab.reset_button.click()
    assert tab.form.params()["map_seed"] == 99 and tab.form.params()["map_regions"] == 8
    assert FramedArtTab().form.params()["map_seed"] == 8


def test_the_map_is_painted_in_greys_neither_black_nor_white_inside_the_contour(qapp):
    tab = FramedArtTab()
    for name, text in (("seed", "1"), ("map_style", "Rings"), ("map_order", "Ordered"), ("map_smoothness", "0")):
        tab.form.set_value(name, text)
    tab.resize(1100, 700)
    image = tab.view.grab().toImage()
    row = [image.pixelColor(x, image.height() // 2) for x in range(image.width())]
    greys = [c.red() for c in row if abs(c.red() - c.green()) < 8 and abs(c.red() - c.blue()) < 8 and 60 < c.red() < 235]
    assert greys and max(greys) - min(greys) > 80
    middle = image.pixelColor(image.width() // 2, image.height() // 2)
    assert 200 < middle.red() < 235                   # the middle of ordered rings is the highest: the light grey


# ---- the elements ----

def grab(tab):
    """(image, at): the view as painted, and where in it a point of the frame (mm) is; the image may be finer than the widget."""
    image = tab.view.grab().toImage()
    scale, ox, oy = tab.view.placing()
    fine = image.devicePixelRatio()
    return image, lambda p: (round(fine * (ox + scale * p[0])), round(fine * (oy + scale * p[1])))


def pixel(tab, point):
    """The colour on screen of a point of the frame, in mm."""
    image, at = grab(tab)
    return image.pixelColor(*at(point))


def beside(element):
    """A point of the element clear of its number."""
    return element.label[0] + 0.75 * element.room, element.label[1]


def test_the_placed_cells_are_numbered_elements_with_their_heights(qapp):
    tab = FramedArtTab()
    assert tab.view.elements() == ()
    place(tab, seed="1")
    elements = elements_of(tab.form.params())
    assert tab.view.elements() == elements and len(elements) == len(tab.view.cells())
    heights = [e.height for e in elements]
    assert heights_line(tab) == "Heights: elements %.1f to %.1f mm, 8 regions, seed %d" % (
        min(heights), max(heights), tab.form.params()["map_seed"])
    tab.form.set_value("cells", "12")                    # the cells go, their elements and heights with them
    assert tab.view.elements() == () and "elements" not in heights_line(tab)


def test_a_change_of_the_map_changes_the_element_heights_without_placing_cells(qapp, monkeypatch):
    tab = FramedArtTab()
    place(tab, seed="1", cells="12")
    before = tab.view.elements()
    calls = counting(monkeypatch)
    numbered = []
    monkeypatch.setattr("app.framed_art_tab.number_elements", lambda cells: numbered.append(cells))
    for name, text in (("map_style", "Rings"), ("map_order", "Ordered"), ("height_max", "60")):
        tab.form.set_value(name, text)
        assert tab.view.elements() == elements_of(tab.form.params())
    tab.form.set_value("depth", "60")
    assert calls == [] and numbered == []
    assert [e.number for e in tab.view.elements()] == [e.number for e in before]
    assert [e.height for e in tab.view.elements()] != [e.height for e in before]


def test_slow_cells_arrive_as_elements(qapp):
    tab = FramedArtTab()
    place(tab, seed="1", cells="8", fit="0")
    assert tab.view.elements() == elements_of(tab.form.params()) and tab.view.elements()


def test_the_toggle_starts_on_the_height_map_and_is_not_remembered(qapp):
    tab = FramedArtTab()
    assert tab.map_toggle.isChecked() and not tab.elements_toggle.isChecked() and tab.view.shade() == "map"
    assert (tab.map_toggle.text(), tab.elements_toggle.text()) == ("Height map", "Element heights")
    place(tab, seed="1", cells="8")
    cells = tab.view.cells()
    tab.elements_toggle.click()
    assert tab.view.shade() == "elements" and tab.view.cells() == cells and tab.view.height_map() is not None
    tab.reset_button.click()
    assert tab.view.shade() == "elements"
    assert FramedArtTab().view.shade() == "map"
    tab.map_toggle.click()
    assert tab.view.shade() == "map"


def test_element_heights_fill_each_element_with_the_grey_of_its_height(qapp):
    tab = FramedArtTab()
    tab.resize(1100, 700)
    place(tab, seed="1", cells="6", cell_randomness="0", map_style="Radial", map_order="Ordered", map_smoothness="0")
    tab.elements_toggle.click()
    m, elements = tab.view.height_map(), tab.view.elements()
    greys = set()
    for e in elements:
        c = pixel(tab, beside(e))
        assert c.red() == c.green() == c.blue(), (e.number, c.getRgb())
        assert abs(c.red() - grey_of(m, e.height)) <= 1
        greys.add(c.red())
    assert len(greys) > 2
    assert grey_of(m, m.levels[0]) == 98 and grey_of(m, m.levels[-1]) == 218


def test_element_heights_without_cells_fill_nothing(qapp):
    tab = FramedArtTab()
    tab.resize(1100, 700)
    tab.form.set_value("seed", 1)
    middle = (150, 100)
    assert pixel(tab, middle).red() == pixel(tab, middle).blue()            # the map: a grey
    tab.elements_toggle.click()
    assert pixel(tab, middle).name().upper() == "#DDC598"                   # the bare backing


def test_the_map_stays_under_the_cells_in_height_map_mode(qapp):
    tab = FramedArtTab()
    tab.resize(1100, 700)
    place(tab, seed="1", cells="6", cell_randomness="0", map_smoothness="100")
    m = tab.view.height_map()
    for e in tab.view.elements():
        point = beside(e)
        height = m.height_at(*point)
        if height is not None:
            assert abs(pixel(tab, point).red() - grey_of(m, height)) <= 4


@pytest.mark.parametrize("room, scale, pixels", [(10.0, 4.0, 14), (2.9, 2.0, 12), (2.5, 1.0, 0), (1.0, 0.5, 0)])
def test_a_number_too_small_to_read_is_left_out_on_screen(room, scale, pixels):
    element = Element(7, (), 1.0, (0, 0), (0, 0), room, 5.0)
    assert number_pixels(element, scale) == pixels


@pytest.mark.parametrize("shade", ["map_toggle", "elements_toggle"])
def test_the_numbers_are_written_in_the_elements_on_screen(qapp, shade):
    if qapp.platformName() == "offscreen":
        pytest.skip("text needs real fonts: run with QT_QPA_PLATFORM=windows")
    tab = FramedArtTab()
    tab.resize(1100, 700)
    place(tab, seed="1", cells="6", cell_randomness="0")
    getattr(tab, shade).click()
    image, at = grab(tab)
    for e in tab.view.elements():
        x, y = at(e.label)
        around = [image.pixelColor(x + i, y + j).red() for i in range(-5, 6) for j in range(-5, 6)]
        assert max(around) - min(around) > 60, e.number                     # ink on a light grey, white on a dark one



# ---- the top shapes ----

def test_new_tops_is_for_the_random_shapes_and_its_seed_behaves_like_the_others(qapp, monkeypatch):
    draws = iter([1, 41, 7, 6, 3, 5, 4, 6, 55, 2, 42, 8, 9, 3, 5, 4])
    monkeypatch.setattr("app.framed_art_tab.random.randrange", lambda n: next(draws))
    tab = FramedArtTab()
    asked = []
    tab.generate_requested.connect(lambda part, params: asked.append(params))
    assert not tab.tops_button.isEnabled()                       # flat: nothing is drawn
    tab.form.set_value("top_shape", "Follow map")
    assert not tab.tops_button.isEnabled()
    tab.form.set_value("top_shape", "Faceted")
    place(tab, cells="8")
    cells, contour = tab.view.cells(), tab.view.beziers()
    assert tab.tops_button.isEnabled() and tab.form.params()["top_seed"] == 6
    tab.tops_button.click()                                      # a draw of the same number is drawn again
    assert tab.form.params()["top_seed"] == 55
    assert tab.view.cells() == cells and tab.view.beziers() == contour
    tab.model_button.click()
    assert asked[-1]["top_seed"] == 55 and "top_seed" not in settings.load_form("framed_art")
    tab.reset_button.click()
    tab.form.set_value("top_shape", "Faceted")
    assert tab.form.params()["top_seed"] == 55
    again = FramedArtTab()
    assert again.form.params()["top_seed"] == 9


@pytest.mark.parametrize("shape, name", [("Dish", "top_rim"), ("Tube cluster", "top_cup_size")])
def test_dish_and_tube_cluster_draw_new_tops_and_check_their_own_settings(qapp, shape, name):
    tab = FramedArtTab()
    asked = []
    tab.generate_requested.connect(lambda part, params: asked.append((part, params)))
    tab.form.set_value("top_shape", shape)
    assert tab.tops_button.isEnabled()
    seed = tab.form.params()["top_seed"]
    tab.tops_button.click()
    assert tab.form.params()["top_seed"] != seed
    tab.form.set_value(name, "0.1")
    assert not tab.model_button.isEnabled() and tab.form.field_error(name)
    tab.form.set_value(name, "5")
    tab.model_button.click()
    part, params = asked[-1]
    assert params["top_shape"] == shape.lower() and params[name] == 5
    assert part.output_names(params)[0].endswith("-%d.step" % params["top_seed"])


def test_new_curves_is_for_curving_and_its_seed_behaves_like_the_others(qapp):
    tab = FramedArtTab()
    asked = []
    tab.generate_requested.connect(lambda part, params: asked.append((part, params)))
    assert not tab.curves_button.isEnabled()                      # off: nothing is drawn
    tab.form.set_value("curving", "On")
    assert tab.curves_button.isEnabled()
    seed = tab.form.params()["curve_seed"]
    tab.curves_button.click()
    drawn = tab.form.params()["curve_seed"]
    assert drawn != seed and "curve_seed" not in settings.load_form("framed_art")
    tab.reset_button.click()
    tab.form.set_value("curving", "On")
    assert tab.form.params()["curve_seed"] == drawn
    tab.model_button.click()
    part, params = asked[-1]
    assert part.output_names(params)[0].endswith("-%d.step" % drawn)
    tab.form.set_value("curve_amount", "90")
    assert not tab.model_button.isEnabled() and not tab.curves_button.isEnabled()


def test_after_saving_a_curved_model_the_window_says_how_many_curved_less(tmp_path, qapp):
    window = MainWindow(JobService(Cache(tmp_path / "cache")))
    try:
        window.last_save_dir = tmp_path
        window._choose = lambda parent, start, is_folder: start
        tab = window.framed_art_tab
        for name, text in (("curving", "On"), ("curve_amount", "60"), ("cells", "6"), ("height_min", "4"), ("height_max", "6")):
            tab.form.set_value(name, text)
        tab.paving_button.click()
        tab.model_button.click()
        for _ in range(30000):
            qapp.processEvents()
            if window.last_result is not None and not window._busy:
                break
            time.sleep(0.01)
        assert list(tmp_path.glob("*.step"))
        said = window.statusBar().currentMessage()
        assert said.startswith("Saved ") and "Curves: " in said and "curved less" in said, said
    finally:
        window.close()


def test_a_bad_tops_seed_blocks_only_a_shape_that_uses_it(qapp):
    tab = FramedArtTab()
    tab.form.set_value("top_shape", "Oblique")
    tab.form.set_value("top_seed", "abc")
    assert not tab.model_button.isEnabled() and tab.tops_button.isEnabled() is False
    tab.form.set_value("top_shape", "Flat")
    assert tab.model_button.isEnabled()


def test_after_saving_the_window_says_how_many_elements_were_reduced(tmp_path, qapp):
    window = MainWindow(JobService(Cache(tmp_path / "cache")))
    try:
        window.last_save_dir = tmp_path
        window._choose = lambda parent, start, is_folder: start
        tab = window.framed_art_tab
        for name, text in (("top_shape", "Beveled"), ("top_bevel", "5"), ("cells", "8"), ("height_min", "2"), ("height_max", "6")):
            tab.form.set_value(name, text)
        tab.paving_button.click()
        tab.model_button.click()
        for _ in range(30000):
            qapp.processEvents()
            if window.last_result is not None and not window._busy:
                break
            time.sleep(0.01)
        assert list(tmp_path.glob("*.step"))
        said = window.statusBar().currentMessage()
        assert said.startswith("Saved ") and "Tops: " in said and "reduced" in said, said
    finally:
        window.close()
