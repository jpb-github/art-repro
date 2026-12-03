import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from app.framed_art_tab import FramedArtTab  # noqa: E402
from app.main_window import MainWindow  # noqa: E402
from app.save_flow import FILTERS  # noqa: E402
from core.cache import Cache  # noqa: E402
from core.jobs import JobService  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_the_view_and_the_summary_follow_the_form(qapp):
    tab = FramedArtTab()
    assert tab.view.has_view()
    assert tab.summary_label.text() == "Backing 275 x 175 mm, 29 mm in front of it, 15 mm behind (electronics)"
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
