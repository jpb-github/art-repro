"""The list of swatches made from the filament library."""
from itertools import combinations
from pathlib import Path

import pytest

from core import colors

SAMPLE = colors.load_library(Path(__file__).resolve().parent.parent / "app" / "assets" / "filaments.csv").filaments


def lib(*pairs, finish="matte"):
    return tuple(colors.Filament(name, color, finish) for name, color in pairs)


@pytest.mark.parametrize("finish", colors.FINISHES)
@pytest.mark.parametrize("kind", colors.VIVIDNESS)
@pytest.mark.parametrize("count", [2, 4, 6])
def test_every_swatch_keeps_to_the_choices(count, kind, finish):
    found = colors.swatches(SAMPLE, count, kind, finish)
    assert found.asked == count and found.count <= count and (found.swatches or found.count == 0)
    for s in found.swatches:
        assert len(s.filaments) == found.count, s
        assert all(f.finish == finish and colors.suits(f, kind) for f in s.filaments), s
        assert sum(colors.is_neutral(f.color) for f in s.filaments) <= 1, s
        assert all(colors.difference(a.color, b.color) >= colors.APART for a, b in combinations(s.filaments, 2)), s
        light = [colors.oklab(f.color)[0] for f in s.filaments]
        assert light == sorted(light, reverse=True), s
    names = [s.name for s in found.swatches]
    sets = [frozenset(f.name for f in s.filaments) for s in found.swatches]
    assert len(set(names)) == len(names) and len(set(sets)) == len(sets)


@pytest.mark.parametrize("finish, kind, least", [("matte", "any", 60), ("normal", "any", 55), ("silk", "any", 40),
                                                 ("metallic", "any", 30), ("matte", "muted", 24), ("normal", "vivid", 24),
                                                 ("matte", "deep", 24), ("matte", "pastel", 15)])
def test_the_sample_gives_dozens(finish, kind, least):
    found = colors.swatches(SAMPLE, 4, kind, finish)
    assert found.count == 4 and len(found.swatches) >= least, len(found.swatches)


def test_nature_comes_first_then_artists_periods_and_harmonies():
    found = colors.swatches(SAMPLE, 4, "any", "matte").swatches
    groups = [s.group for s in found]
    nature = [s.name for s in found if s.group == "Nature"]
    assert groups == sorted(groups, key=["Nature", "Artists", "Periods", "Harmonies"].index)
    assert len(colors.THEMES) >= 35 and len(nature) >= 28, nature
    assert {"Forest", "Coral reef", "Moss", "Desert dunes", "Mountains", "Wildflowers", "Lavender field"} <= set(nature), nature


@pytest.mark.parametrize("finish", colors.FINISHES)
def test_the_standard_colors_make_nearly_every_painter_and_period(finish):
    names = {s.name for s in colors.swatches(SAMPLE, 4, "any", finish).swatches}
    for group, themes in colors.THEME_GROUPS[1:]:
        missing = [name for name, _ in themes if name not in names]
        assert len(missing) <= 2, (group, missing)
    every = [name for _, themes in colors.THEME_GROUPS for name, _ in themes]
    assert len(set(every)) == len(every)


def test_the_list_is_not_random_and_does_not_depend_on_the_order_of_the_library():
    once = colors.swatches(SAMPLE, 5, "any", "silk")
    assert colors.swatches(SAMPLE, 5, "any", "silk") == once
    assert colors.swatches(tuple(reversed(SAMPLE)), 5, "any", "silk") == once


def test_a_theme_that_the_library_cannot_make_is_left_out():
    blues = lib(("a", "#1B2547"), ("b", "#2456B0"), ("c", "#6FB1E4"), ("d", "#BBD7EC"), ("e", "#14606E"), ("f", "#F4F4F0"))
    names = [s.name for s in colors.swatches(blues, 3, "any", "matte").swatches]
    assert "Ocean depths" in names
    assert not {"Forest", "Poppy field", "Sunflower", "Red canyon", "Autumn leaves"} & set(names), names


def test_a_small_library_gives_the_longest_swatches_it_can():
    found = colors.swatches(lib(("red", "#D7342A"), ("blue", "#2456B0"), ("white", "#FFFFFF")), 6, "any", "matte")
    assert found.asked == 6 and found.count == 3 and found.swatches
    twins = colors.swatches(lib(("red", "#D7342A"), ("same red", "#D7352B")), 4, "any", "matte")
    assert twins.count == 1


def test_no_filament_of_the_choice_gives_no_swatch():
    found = colors.swatches(lib(("red", "#D7342A")), 4, "any", "silk")
    assert found.count == 0 and found.swatches == () and colors.chosen(found, "Forest") is None


def test_one_color_lists_every_matching_filament():
    found = colors.swatches(SAMPLE, 1, "pastel", "matte")
    expected = {f.name for f in SAMPLE if f.finish == "matte" and colors.suits(f, "pastel")}
    assert found.count == 1 and {s.name for s in found.swatches} == expected
    assert all(s.filaments[0].name == s.name for s in found.swatches)


def test_the_swatch_is_kept_by_its_name():
    found = colors.swatches(SAMPLE, 4, "any", "matte")
    assert colors.chosen(found, "Moss").name == "Moss"
    assert colors.chosen(found, "not there") == found.swatches[0] and colors.chosen(found, "") == found.swatches[0]
