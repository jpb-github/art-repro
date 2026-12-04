"""The colors on the screen of the framed art."""
import os
import re

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app import settings  # noqa: E402
from app.framed_art_tab import FramedArtTab  # noqa: E402
from app.main_window import MainWindow  # noqa: E402
from core import colors  # noqa: E402
from core.cache import Cache  # noqa: E402
from core.catalogue import contour_of, elements_of, paint_of  # noqa: E402
from core.jobs import JobService  # noqa: E402

LINES = ("Color count", "Vividness", "Shininess", "Swatch", "Color by", "Color order", "Color regions", "Color map")


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def on(**fields):
    tab = FramedArtTab()
    for name, value in {"colors": "On", "cells": "12", **fields}.items():
        tab.form.set_value(name, value)
    return tab


def rows(tab):
    """The names of the swatches listed (not the headings)."""
    listed = tab.swatch_list.list
    return [listed.item(i).text() for i in range(listed.count()) if listed.item(i).flags() & Qt.ItemIsSelectable]


def pick(tab, name):
    listed = tab.swatch_list.list
    listed.setCurrentItem(next(listed.item(i) for i in range(listed.count()) if listed.item(i).text() == name
                               and listed.item(i).flags() & Qt.ItemIsSelectable))


def test_the_settings_show_when_they_apply(qapp):
    tab = FramedArtTab()
    shown = lambda: [t for t in LINES if tab.form.line_visible(t)]
    assert shown() == [] and tab.colors_toggle.isHidden() and not tab.colors_button.isEnabled()
    tab.form.set_value("colors", "On")
    assert shown() == ["Color count", "Vividness", "Shininess", "Swatch", "Color by", "Color regions", "Color map"]
    assert tab.colors_button.isEnabled()
    tab.form.set_value("color_by", "Height")
    assert shown() == ["Color count", "Vividness", "Shininess", "Swatch", "Color by", "Color order"]
    assert not tab.colors_button.isEnabled()
    tab.form.set_value("color_count", "1")
    assert shown() == ["Color count", "Vividness", "Shininess", "Swatch"] and tab.form.is_valid()


def test_the_list_holds_dozens_and_a_click_chooses(qapp):
    tab = on()
    names = rows(tab)
    assert len(names) >= 60 and "Forest" in names and "%d swatches" % len(names) in tab.swatch_list.head.text()
    assert tab.form.raw()["swatch"] == names[0]
    pick(tab, "Moss")
    p = tab.form.params()
    assert p["swatch"] == "Moss"
    swatch = colors.chosen(colors.swatches(tab.library.filaments, 4, "any", "matte"), "Moss")
    assert colors.decode_filaments(p["swatch_filaments"]) == swatch.filaments
    item = tab.swatch_list.list.currentItem()
    assert all(f.name in item.toolTip() for f in swatch.filaments) and not item.icon().isNull()


def test_the_chosen_swatch_is_kept_by_name_and_remembered(qapp):
    tab = on()
    pick(tab, "Moss")
    tab.form.set_value("color_count", "3")
    assert tab.form.raw()["swatch"] == "Moss" and len(colors.decode_filaments(tab.form.params()["swatch_filaments"])) == 3
    again = FramedArtTab()
    assert again.form.raw()["swatch"] == "Moss" and again.swatch_list.list.currentItem().text() == "Moss"
    assert "swatch_filaments" not in settings.load_form("framed_art")
    again.form.set_value("swatch", "no such swatch")
    assert again.form.raw()["swatch"] == rows(again)[0]


def test_switching_colors_on_shows_them_and_off_goes_back(qapp):
    tab = FramedArtTab()
    tab.elements_toggle.setChecked(True)
    tab.form.set_value("colors", "On")
    assert not tab.colors_toggle.isHidden() and tab.colors_toggle.isChecked() and tab.view.shade() == "colors"
    tab.map_toggle.setChecked(True)
    assert tab.view.shade() == "map"
    tab.colors_toggle.setChecked(True)
    tab.form.set_value("colors", "Off")
    assert tab.colors_toggle.isHidden() and tab.view.shade() in ("map", "elements") and not tab.colors_toggle.isChecked()
    assert tab.view.fills() == () and "Colors" not in tab.summary_label.text()
    assert FramedArtTab().view.shade() == "map"


@pytest.mark.parametrize("fields", [{}, {"color_by": "Height", "color_order": "Dark To Light"}, {"color_count": "1"}])
def test_the_placed_elements_have_the_colors_the_files_will_have(qapp, fields):
    tab = on(**fields)
    tab.place_paving()
    tab.paving_job.wait()
    params = tab.form.params()
    want = colors.painted(paint_of(params), contour_of(params).beziers, tab.view.elements())
    assert tab.view.elements() and tab.view.fills() == tuple(f.color for f in want)
    assert [e.number for e in tab.view.elements()] == [e.number for e in elements_of(params)]
    line = tab.summary_label.text()[tab.summary_label.text().index("Colors: " + params["swatch"]):]
    assert sum(int(n) for n in re.findall("×(\\d+)", line)) == len(want)
    assert all(f.name in line for f in set(want))
    tab.resize(1000, 700)
    assert not tab.view.grab().isNull()


def test_before_the_cells_a_color_map_shows_its_regions(qapp):
    tab = on()
    assert not tab.view.elements() and tab.view.color_map() is not None and tab.view.fills() == ()
    tab.resize(1000, 700)
    assert not tab.view.grab().isNull()
    tab.form.set_value("color_by", "Height")
    assert tab.view.color_map() is None


def test_by_curving_without_curving_says_one_color(qapp):
    tab = on(color_by="Curving")
    tab.place_paving()
    tab.paving_job.wait()
    assert "curving is off" in tab.summary_label.text() and len(set(tab.view.fills())) == 1


def test_new_colors_draws_another_map_and_reset_keeps_it(qapp):
    tab = on()
    before = tab.form.raw()["color_seed"]
    tab.colors_button.click()
    seed = tab.form.raw()["color_seed"]
    assert seed != before
    tab.reset_button.click()
    assert tab.form.raw()["color_seed"] == seed


@pytest.mark.parametrize("width, height", [(930, 640), (1100, 800), (1400, 900)])
def test_nothing_overlaps_at_any_window_size(qapp, tmp_path, width, height):
    if qapp.platformName() == "offscreen":
        pytest.skip("needs real fonts")
    window = MainWindow(JobService(Cache(tmp_path / "cache")))
    tab = next(window.tabs.widget(i) for i in range(window.tabs.count()) if window.tabs.tabText(i) == "Framed Art")
    window.tabs.setCurrentWidget(tab)
    tab.form.set_value("colors", "On")
    tab.form.set_value("color_count", "6")
    tab.form.set_value("cells", "25")
    tab.form.set_open_sections(("Colors",))
    tab.place_paving()
    tab.paving_job.wait()
    window.resize(width, height)
    window.show()
    for _ in range(30):
        qapp.processEvents()
    try:
        assert (window.width(), window.height()) == (width, height)
        label = tab.summary_label
        assert tab.view.geometry().bottom() < label.geometry().top()
        assert label.height() >= label.heightForWidth(label.width())
        listed, note = tab.swatch_list.list.geometry(), tab.swatch_list.note.geometry()
        assert listed.bottom() < note.top() and note.bottom() < tab.swatch_list.height()
        assert note.height() >= tab.swatch_list.note.heightForWidth(note.width())
        rows = tab.backing_list
        assert rows.count() == 6 and rows.viewport().height() >= sum(rows.sizeHintForRow(i) for i in range(6))
        assert rows.horizontalScrollBar().maximum() == 0 and rows.verticalScrollBar().maximum() == 0
    finally:
        window.close()


def test_the_users_filaments_are_listed_and_a_choice_without_any_says_so(qapp):
    folder = settings.data_dir()
    mine = folder / "filaments.csv"
    mine.write_text("Mine red,#D7342A,matte\nMine blue,#2456B0,matte\nbroken\n", encoding="utf-8")
    try:
        tab = on()
        assert "Your filaments: 2" in tab.swatch_list.note.text() and "line 3" in tab.swatch_list.note.text()
        assert len(colors.decode_filaments(tab.form.params()["swatch_filaments"])) == 2
        assert "only 2 colors" in tab.summary_label.text()
        tab.form.set_value("color_finish", "Silk")
        assert rows(tab) == [] and tab.form.params()["swatch_filaments"] == ""
        assert "no filament" in tab.summary_label.text() and tab.front_button.isEnabled() and tab.view.color_map() is None
    finally:
        mine.unlink()
    assert "Sample filaments" in on().swatch_list.note.text()
