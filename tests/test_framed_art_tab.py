import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from app import settings  # noqa: E402
from app.framed_art_tab import FramedArtTab  # noqa: E402
from app.main_window import MainWindow  # noqa: E402
from app.save_flow import FILTERS  # noqa: E402
from core.cache import Cache  # noqa: E402
from core.catalogue import contour_of  # noqa: E402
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
    draws = iter([111, 222, 222, 333])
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
