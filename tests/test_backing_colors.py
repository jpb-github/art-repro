"""The paint colors of the backing, worked out from a swatch."""
import re
from pathlib import Path

import pytest

from core import colors

SAMPLE = colors.load_library(Path(__file__).resolve().parent.parent / "app" / "assets" / "filaments.csv").filaments
CHOICES = ("white", "black", "harmony light", "harmony dark", "contrast light", "contrast dark")


def lib(*values):
    return tuple(colors.Filament("f%d" % i, value, "matte") for i, value in enumerate(values))


def gap(first, second):
    return abs((first - second + 180) % 360 - 180)


def hue(color):
    return colors.oklch(color)[2]


def check(found, main):
    """Six valid choices; with a main hue the four are tints and shades of it and of its opposite."""
    assert tuple(b.choice for b in found) == CHOICES == colors.BACKINGS
    assert all(re.fullmatch("#[0-9A-F]{6}", b.color) for b in found)
    assert (found[0].name, found[0].color, found[1].name, found[1].color) == ("White", "#FFFFFF", "Black", "#000000")
    for b, light, turn in zip(found[2:], (0.90, 0.30, 0.90, 0.30), (0, 0, 180, 180)):
        got = colors.oklch(b.color)
        assert got[0] == pytest.approx(light, abs=0.015), b
        assert 0.02 < got[1] < 0.075, b
        if main is not None:
            assert gap(got[2], main + turn) < 8, (b, main)


def test_one_filament_gives_tints_of_its_hue_and_of_the_opposite():
    found = colors.backings(lib("#D7342A"))
    check(found, hue("#D7342A"))
    assert [b.name for b in found[2:]] == ["Harmony light", "Harmony dark", "Contrast light", "Contrast dark"]


@pytest.mark.parametrize("swatch", [("#D7342A", "#168C8C"), ("#D7342A", "#3C9A47", "#2456B0")])
def test_a_swatch_of_far_hues_takes_one_of_them_never_a_hue_in_between(swatch):
    main = colors.main_hue(lib(*swatch))
    assert min(gap(main, hue(c)) for c in swatch) < 0.5
    check(colors.backings(lib(*swatch)), main)


def test_two_near_hues_outweigh_one_stronger():
    blues, red = ("#3F6CB4", "#5A82C4"), "#D7342A"
    assert colors.oklch(red)[1] > max(colors.oklch(c)[1] for c in blues)
    main = colors.main_hue(lib(red, *blues))
    assert min(hue(c) for c in blues) - 0.5 <= main <= max(hue(c) for c in blues) + 0.5


def test_hues_on_both_sides_of_zero_are_averaged_the_short_way():
    pinks = ("#C23B78", "#C83A4E")
    assert hue(pinks[0]) > 300 or hue(pinks[1]) > 300 or gap(hue(pinks[0]), hue(pinks[1])) < 40
    assert max(gap(colors.main_hue(lib(*pinks)), hue(c)) for c in pinks) < gap(hue(pinks[0]), hue(pinks[1]))


@pytest.mark.parametrize("swatch", [("#FFFFFF",), ("#000000",), ("#F4F4F0", "#808080", "#111111")])
def test_a_swatch_without_hue_gets_warm_and_cool_tones(swatch):
    assert colors.main_hue(lib(*swatch)) is None
    found = colors.backings(lib(*swatch))
    check(found, None)
    assert [b.name for b in found[2:]] == ["Warm light", "Warm dark", "Cool light", "Cool dark"]
    assert all(gap(hue(b.color), want) < 8 for b, want in zip(found[2:], (70, 70, 250, 250)))


@pytest.mark.parametrize("finish", colors.FINISHES)
@pytest.mark.parametrize("count", [1, 4, 6])
def test_every_swatch_of_the_sample_has_its_six(count, finish):
    for s in colors.swatches(SAMPLE, count, "any", finish).swatches:
        check(colors.backings(s.filaments), colors.main_hue(s.filaments))
        assert colors.backings(tuple(reversed(s.filaments))) == colors.backings(s.filaments), s


def test_a_color_no_screen_can_show_loses_strength_not_hue():
    shown = colors.screen_color(0.90, 0.30, 25)
    light, chroma, got = colors.oklch(shown)
    assert chroma < 0.15 and gap(got, 25) < 3 and light == pytest.approx(0.90, abs=0.01)
    assert colors.oklch(colors.screen_color(*colors.oklch("#168C8C")))[:2] == pytest.approx(colors.oklch("#168C8C")[:2], abs=0.005)


def test_a_choice_is_found_by_its_place_and_an_unknown_one_is_white():
    swatch = lib("#D7342A")
    assert colors.backing_of(swatch, "contrast dark") == colors.backings(swatch)[5]
    assert colors.backing_of(swatch, "mauve") == colors.backings(swatch)[0]
