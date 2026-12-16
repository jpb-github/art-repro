"""The group "Fabrication": the print method and the printer."""
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from app.framed_art_tab import FramedArtTab  # noqa: E402
from core.catalogue import get_part  # noqa: E402
from core.params import ParamError  # noqa: E402
from core.printers import bed_of  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_the_beds_of_the_printers():
    normalise = get_part("framed_art_front").normalise
    p1s = bed_of(normalise({}))
    assert (p1s.width, p1s.depth, p1s.keep_width, p1s.keep_depth, p1s.short) == (256, 256, 18, 28, "P1S")
    kobra = bed_of(normalise({"printer": "Anycubic Kobra 3 Max"}))
    assert (kobra.width, kobra.depth, kobra.keep_width, kobra.keep_depth, kobra.short) == (420, 420, 0, 0, "Kobra 3 Max")
    own = bed_of(normalise({"printer": "custom", "bed_width": "35cm", "bed_depth": "200"}))
    assert (own.width, own.depth, own.keep_width, own.keep_depth, own.short) == (350, 200, 0, 0, "350x200 bed")


@pytest.mark.parametrize("value", ["40", "1001"])
def test_a_custom_bed_has_limits_and_a_listed_printer_ignores_what_was_typed(value):
    normalise = get_part("framed_art_front").normalise
    with pytest.raises(ParamError) as e:
        normalise({"printer": "custom", "bed_width": value})
    assert e.value.param == "bed_width"
    assert normalise({"bed_width": value}) == normalise({})


def test_the_print_settings_change_no_name_and_no_command_line():
    for key in ("framed_art_front", "framed_art_model"):
        part = get_part(key)
        plain, other = part.normalise({}), part.normalise({"print_method": "inside lighting", "printer": "custom",
                                                           "bed_width": "500"})
        assert part.output_names(plain) == part.output_names(other)
        assert part.invocation(plain, Path("x")).args == part.invocation(other, Path("x")).args


def test_the_custom_bed_shows_only_for_custom_and_the_settings_are_remembered(qapp):
    form = FramedArtTab().form
    form.set_open("Fabrication", True)
    assert not form.line_visible("Bed")
    form.set_value("printer", "custom")
    assert form.line_visible("Bed")
    form.set_value("bed_depth", "180")
    again = FramedArtTab().form.params()
    assert (again["printer"], again["bed_depth"]) == ("custom", "180mm")


def test_the_lighting_settings_show_only_for_inside_lighting_and_have_limits(qapp):
    normalise = get_part("framed_art_print").normalise
    plain = normalise({})
    assert (plain["print_skin"], plain["print_bottom"], plain["print_border"]) == ("1.2mm", "2mm", "5mm")
    assert normalise({"print_skin": "2"}) == plain                      # ignored with the opaque method
    lit = normalise({"print_method": "inside lighting", "print_skin": "1.6", "print_border": "8mm"})
    assert (lit["print_skin"], lit["print_bottom"], lit["print_border"]) == ("1.6mm", "2mm", "8mm")
    for key, value in (("print_skin", "0.5"), ("print_skin", "4"), ("print_bottom", "6"), ("print_border", "2"), ("print_border", "16")):
        with pytest.raises(ParamError) as e:
            normalise({"print_method": "inside lighting", key: value})
        assert e.value.param == key
    form = FramedArtTab().form
    form.set_open("Fabrication", True)
    assert not form.line_visible("Lighting")
    form.set_value("print_method", "inside lighting")
    assert form.line_visible("Lighting")
    form.set_value("print_skin", "1.5")
    assert FramedArtTab().form.params()["print_skin"] == "1.5mm"


def test_the_opaque_print_keeps_its_name_and_command_line_and_lighting_adds_its_own():
    part = get_part("framed_art_print")
    plain, lit = part.normalise({}), part.normalise({"print_method": "inside lighting", "print_skin": "1.5"})
    assert "--inside-lighting" not in part.invocation(plain, Path("x")).args
    assert part.output_names(lit)[0] == part.output_names(plain)[0] + " inside lighting"
    args = part.invocation(lit, Path("x")).args
    at = args.index("--inside-lighting")
    assert args[at:at + 7] == ("--inside-lighting", "--light-skin", "1.5", "--light-bottom", "2", "--light-border", "5")


def test_inside_lighting_needs_straight_elements():
    from app import outputs
    part = get_part("framed_art_print")
    assert outputs.print_missing(part.normalise({"print_method": "inside lighting", "curving": "off", "shaping": "off"})) == ""
    for key in ("curving", "shaping"):
        why = outputs.print_missing(part.normalise({"print_method": "inside lighting", key: "on"}))
        assert "straight" in why
    assert outputs.print_missing(part.normalise({"curving": "on"})) == ""            # opaque is not concerned
