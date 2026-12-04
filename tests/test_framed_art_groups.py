"""The settings of the framed art are in collapsible groups."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from app.framed_art_tab import FramedArtTab  # noqa: E402
from core.catalogue import CONTOUR_INTS, CURVE_KEYS, FRAME_LENGTHS, MAP_KEYS, PAVING, TOP_KEYS, get_part  # noqa: E402

TITLES = ["Frame", "Contour", "Shapes", "Height map", "Element top shapes", "Transformation", "Colors"]


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_the_groups_hold_every_setting_once_and_in_order():
    for key in ("framed_art_front", "framed_art_model"):
        part = get_part(key)
        assert [title for title, _ in part.sections] == TITLES
        assert [name for _, names in part.sections for name in names] == [p.name for p in part.params]
        names = dict(part.sections)
        assert (names["Frame"], names["Contour"], names["Shapes"], names["Height map"]) == (FRAME_LENGTHS, CONTOUR_INTS, PAVING, MAP_KEYS)
        assert names["Element top shapes"] == TOP_KEYS and names["Transformation"] == CURVE_KEYS and names["Colors"] == ()


def test_the_drawer_blocks_have_no_groups():
    assert get_part("drawer_blocks").sections == ()


def test_only_the_frame_is_open_at_first_and_a_click_opens_or_closes_a_group(qapp):
    form = FramedArtTab().form
    assert form.sections() == TITLES and [t for t in TITLES if form.is_open(t)] == ["Frame"]
    assert form.widget("width").isVisibleTo(form) and not form.widget("segments").isVisibleTo(form)
    form.section_button("Contour").click()
    form.section_button("Frame").click()
    assert form.widget("segments").isVisibleTo(form) and not form.widget("width").isVisibleTo(form)


def test_a_closed_group_keeps_its_values(qapp):
    tab = FramedArtTab()
    tab.form.set_value("map_regions", "12")
    assert not tab.form.is_open("Height map") and tab.form.params()["map_regions"] == 12


@pytest.mark.parametrize("title", ["Colors"])
def test_a_group_without_settings_says_so(qapp, title):
    form = FramedArtTab().form
    form.section_button(title).click()
    note = form.section_note(title)
    assert note.isVisibleTo(form) and note.text() == "No settings yet."


def test_the_open_groups_are_remembered_and_reset_leaves_them(qapp):
    tab = FramedArtTab()
    tab.form.section_button("Frame").click()
    tab.form.section_button("Colors").click()
    tab.reset_button.click()
    assert [t for t in TITLES if tab.form.is_open(t)] == ["Colors"]
    assert [t for t in TITLES if FramedArtTab().form.is_open(t)] == ["Colors"]
    tab.form.section_button("Colors").click()                           # all closed is remembered too
    assert not any(FramedArtTab().form.is_open(t) for t in TITLES)


def test_an_invalid_field_opens_its_group_once(qapp):
    tab = FramedArtTab()
    tab.form.set_value("height_max", "1")                              # less than the min height
    assert tab.form.is_open("Height map") and tab.form.field_error("height_max")
    tab.form.section_button("Height map").click()                      # may be closed again while the error stays
    tab.form.set_value("depth", "60")
    assert not tab.form.is_open("Height map")
    assert not tab.form.is_open("Contour")


def test_the_group_of_the_top_shapes_shows_the_settings_of_the_chosen_shape_only(qapp):
    form = FramedArtTab().form
    form.set_open("Element top shapes", True)
    lines = ("Oblique", "Facets", "Dome", "Funnel", "Border edge", "Bevel", "Follow", "Dish", "Cups", "Cup depth", "Variation")
    shown = lambda: [t for t in lines if form.line_visible(t)]
    assert shown() == []
    for shape, expected in (("Oblique", ["Oblique", "Variation"]), ("Faceted", ["Facets", "Variation"]),
                            ("Rounded", ["Dome", "Variation"]), ("Funnel", ["Funnel", "Border edge", "Variation"]),
                            ("Beveled", ["Bevel"]), ("Follow Map", ["Follow"]), ("Dish", ["Dish", "Variation"]),
                            ("Tube cluster", ["Cups", "Cup depth", "Variation"]), ("Flat", [])):
        form.set_value("top_shape", shape)
        assert shown() == expected and form.is_valid()


def test_the_settings_of_curving_show_only_when_it_is_on(qapp):
    form = FramedArtTab().form
    form.set_open("Transformation", True)
    shown = lambda: [t for t in ("Bend", "Bend variation") if form.line_visible(t)]
    assert shown() == []
    form.set_value("curving", "On")
    assert shown() == ["Bend", "Bend variation"] and form.is_valid()
    form.set_value("curving", "Off")
    assert shown() == []
