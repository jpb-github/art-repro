"""The backing and frame colors on the screen of the framed art."""
import pytest
from test_colors_screen import on, pick, qapp  # noqa: F401  (qapp is a fixture)

from app import settings
from app.framed_art_tab import FramedArtTab
from core import colors

WOOD, BACKING = "#CFA877", "#DDC598"


def swatch(tab):
    return colors.decode_filaments(tab.form.params()["swatch_filaments"])


def listed(tab):
    combo = tab.backing_box.combo
    return [combo.itemText(i) for i in range(combo.count())]


def choose(tab, row):
    tab.backing_box.combo.setCurrentIndex(row)


def chosen(tab):
    return tab.backing_box.combo.currentIndex()


def surface(tab, where):
    """The color on screen of the "frame" (left side) or the "backing" (its top left corner, outside the contour)."""
    tab.resize(1100, 800)
    image = tab.view.grab().toImage()
    scale, ox, oy = tab.view.placing()
    fine = image.devicePixelRatio()
    x, y = (4, 100) if where == "frame" else (23, 23)
    return image.pixelColor(round(fine * (ox + scale * x)), round(fine * (oy + scale * y))).name().upper()


def test_the_frame_color_is_always_offered_and_the_backing_right_after_it_with_colors_on(qapp):
    tab = FramedArtTab()
    assert tab.form.line_visible("Frame color") and not tab.form.line_visible("Backing color")
    titles = [title for title, _ in tab.form.lines()]
    assert titles.index("Backing color") == titles.index("Frame color") + 1
    tab.form.set_value("colors", "On")
    assert tab.form.line_visible("Backing color")


def test_six_chips_follow_the_swatch_and_the_choice_keeps_its_place(qapp):
    tab = on()
    pick(tab, "Forest")
    forest = colors.backings(swatch(tab))
    assert listed(tab) == ["%s  %s" % (b.name, b.color) for b in forest]
    assert tab.form.params()["backing_color"] == "white" and chosen(tab) == 0
    assert not tab.backing_box.combo.itemIcon(3).isNull()
    choose(tab, 5)
    assert tab.form.params()["backing_color"] == "contrast dark"
    pick(tab, "Coral reef")
    reef = colors.backings(swatch(tab))
    assert reef[5].color != forest[5].color and listed(tab)[5] == "Contrast dark  " + reef[5].color
    assert tab.form.params()["backing_color"] == "contrast dark" and chosen(tab) == 5
    assert "backing Contrast dark " + reef[5].color in tab.summary_label.text()


def test_the_choices_are_remembered_and_reset_gives_white_and_light_wood(qapp):
    tab = on(frame_color="Dark Wood")
    choose(tab, 3)
    again = FramedArtTab()
    assert (again.form.params()["backing_color"], again.form.params()["frame_color"]) == ("harmony dark", "dark wood")
    assert chosen(again) == 3
    again.form.set_value("backing_color", "mauve")
    assert again.form.params()["backing_color"] == "harmony dark"
    again.form.set_value("colors", "Off")
    again.form.set_value("colors", "On")
    assert again.form.params()["backing_color"] == "harmony dark"
    again.reset_button.click()
    assert (again.form.params()["backing_color"], again.form.params()["frame_color"]) == ("white", "light wood")
    assert settings.load_form("framed_art")["backing_color"] == "white"


@pytest.mark.parametrize("placed", [False, True])
def test_the_view_paints_the_backing_in_the_colors_view_only_and_the_frame_in_every_view(qapp, placed):
    tab = on(seed="1", coverage="30", frame_color="Black")
    if placed:
        tab.place_paving()
        tab.paving_job.wait()
    choose(tab, 3)
    paint = colors.backings(swatch(tab))[3].color
    assert (surface(tab, "frame"), surface(tab, "backing")) == ("#000000", paint)
    for toggle in (tab.map_toggle, tab.elements_toggle):
        toggle.setChecked(True)
        assert (surface(tab, "frame"), surface(tab, "backing")) == ("#000000", BACKING)
    tab.form.set_value("colors", "Off")
    assert (surface(tab, "frame"), surface(tab, "backing")) == ("#000000", BACKING)
    tab.form.set_value("frame_color", "Light Wood")
    assert surface(tab, "frame") == WOOD


def test_without_a_swatch_there_are_no_chips_and_the_backing_stays_wood(qapp):
    mine = settings.data_dir() / "filaments.csv"
    mine.write_text("Mine red,#D7342A,matte\n", encoding="utf-8")
    try:
        tab = on(seed="1", coverage="30", color_finish="Silk")
        assert listed(tab) == [] and surface(tab, "backing") == BACKING and "backing" not in tab.summary_label.text().split("Colors:")[1]
        tab.form.set_value("color_finish", "Matte")
        assert len(listed(tab)) == 6 and surface(tab, "backing") == "#FFFFFF"
    finally:
        mine.unlink()
