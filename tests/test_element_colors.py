"""Which element gets which color of the swatch."""
import random
from collections import Counter
from dataclasses import replace

import pytest

from core import colors, curves, height_map
from core.catalogue import contour_of, elements_of, get_part

PART = get_part("framed_art_model")
PARAMS = PART.normalise({"seed": "3", "paving_seed": "4", "map_seed": "5", "cells": "40"})
CONTOUR = contour_of(PARAMS)
ELEMENTS = elements_of(PARAMS)


def colour_map(count, style="curved bands", regions=8, seed=1):
    return colors.plan_color_map(CONTOUR.beziers, style, regions, count, seed)


@pytest.mark.parametrize("style", height_map.STYLES)
@pytest.mark.parametrize("count, regions", [(2, 8), (6, 8), (6, 2), (4, 40)])
def test_a_color_map_uses_every_color(style, count, regions):
    m = colour_map(count, style, regions)
    assert set(m.colors) == set(range(count)) and len(m.colors) == max(regions, count)
    assert set(v for v in m.index if v >= 0) <= set(range(count))
    assert m.count == count


@pytest.mark.parametrize("seed", range(5))
def test_regions_that_touch_differ_when_there_are_colors_enough(seed):
    m = colour_map(6, "patches", 12, seed)
    regions = height_map.plan_regions(CONTOUR.beziers, "patches", 12, random.Random(seed))
    same = [p for p in regions.touching if m.colors[p[0]] == m.colors[p[1]]]
    assert not same, same


def test_the_same_seed_gives_the_same_map_and_another_seed_another():
    assert colour_map(4, seed=7) == colour_map(4, seed=7)
    assert len({colour_map(4, seed=s).index for s in range(4)}) > 1


def test_an_element_takes_the_color_that_covers_most_of_it():
    m = colour_map(3, seed=2)
    found = colors.by_map(ELEMENTS, m)
    assert len(found) == len(ELEMENTS) and set(found) == {0, 1, 2}
    for e, color in zip(ELEMENTS, found):
        x, y = e.label                                        # the middle of the element mostly has the color of most of it
        inside = Counter(m.color_at(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1))
        assert inside[color] or inside[-1] or len([c for c in inside if c >= 0]) < 2 or e.room > 1


def test_an_element_smaller_than_the_grid_still_has_a_color():
    m = colour_map(3)
    e = ELEMENTS[0]
    x, y = e.centre
    speck = replace(e, pieces=(((x, y), (x + 0.01, y)), ((x + 0.01, y), (x, y + 0.01)), ((x, y + 0.01), (x, y))))
    assert colors.by_map((speck,), m)[0] in (0, 1, 2)


def test_values_are_cut_in_equal_bands():
    assert colors.bands((5, 10, 15, 20, 25), 4) == (0, 1, 2, 3, 3)
    assert colors.bands((5, 5.5, 25), 4) == (0, 0, 3)
    assert colors.bands((7, 7, 7), 4) == (0, 0, 0) and colors.bands((), 3) == ()


def test_by_height_the_lowest_gets_the_lightest_or_the_darkest():
    heights = [e.height for e in ELEMENTS]
    up = colors.element_colors(ELEMENTS, 4, "height", order="light to dark")
    down = colors.element_colors(ELEMENTS, 4, "height", order="dark to light")
    low, high = heights.index(min(heights)), heights.index(max(heights))
    assert (up[low], up[high]) == (0, 3) and (down[low], down[high]) == (3, 0)
    assert all(a + b == 3 for a, b in zip(up, down))


def test_by_curving_the_amount_asked_decides():
    curve = (True, 6, 30, 50)
    found = colors.element_colors(ELEMENTS, 3, "curving", curve=curve)
    shares = [curves.asked(6, e.number, 30, 50, 0.0)[0] for e in ELEMENTS]
    assert found == colors.bands(shares, 3) and len(set(found)) == 3


@pytest.mark.parametrize("curve, words", [((False, 6, 30, 50), "curving is off"), ((True, 6, 30, 0), "same curve")])
def test_when_all_ask_the_same_they_get_one_color_and_it_is_said(curve, words):
    found = colors.element_colors(ELEMENTS, 4, "curving", curve=curve)
    assert len(set(found)) == 1
    assert words in colors.one_color_note("curving", found, curve[0])
    flat = tuple(replace(e, height=5.0) for e in ELEMENTS)
    assert "same height" in colors.one_color_note("height", colors.element_colors(flat, 4, "height"), True)
    assert colors.one_color_note("height", (0, 1), True) == "" and colors.one_color_note("color map", (0, 0), True) == ""


def test_one_color_is_every_elements_color():
    assert set(colors.element_colors(ELEMENTS, 1, "color map")) == {0}
    assert set(colors.element_colors(ELEMENTS, 1, "curving", curve=(False, 0, 30, 50))) == {0}
    assert colors.one_color_note("curving", (0, 0), False) != "" and colors.element_colors((), 4, "height") == ()
