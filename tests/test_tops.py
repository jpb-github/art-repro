"""The top shapes of the elements: their parameters and the random draw of every element (core/tops.py)."""
import math
from pathlib import Path

import pytest

from core import tops
from core.catalogue import TOP_KEYS, get_part
from core.params import ParamError
from core.tops import note_of

FRONT = get_part("framed_art_front")
MODEL = get_part("framed_art_model")
SQUARE = ((0, 0), (30, 0), (30, 20), (0, 20))
PEAK = (12, 9)
DEFAULTS = {"top_shape": "flat", "top_angle": 25.0, "top_facets": 5, "top_cut_depth": 6.0, "top_bulge": 4.0, "top_edge_radius": 1.0,
            "top_border": 1.2, "top_depth": 15.0, "top_border_edge": "flat", "top_bevel": 1.0, "top_follow": 100,
            "top_dish_depth": 7.0, "top_rim": 1.2, "top_cup_size": 10.0, "top_wall": 1.2, "top_cup_depth": 12.0, "top_seed": 0}


def test_the_parameters_and_their_defaults():
    p = MODEL.normalise({})
    assert TOP_KEYS == tuple(DEFAULTS) and {k: p[k] for k in TOP_KEYS} == DEFAULTS
    assert tops.SHAPES == ("flat", "oblique", "faceted", "rounded", "funnel", "beveled", "follow map", "dish", "tube cluster")
    assert {"dish", "tube cluster"} < set(tops.RANDOM_SHAPES)


@pytest.mark.parametrize("shape, name, bad", [("oblique", "top_angle", "61"), ("oblique", "top_angle", "0"),
                                              ("faceted", "top_facets", "13"), ("faceted", "top_cut_depth", "0.4"),
                                              ("rounded", "top_bulge", "31"), ("rounded", "top_edge_radius", "6"),
                                              ("funnel", "top_border", "0.3"), ("funnel", "top_depth", "101"),
                                              ("funnel", "top_border_edge", "sharp"), ("beveled", "top_bevel", "0.1"),
                                              ("follow map", "top_follow", "0"), ("follow map", "top_follow", "101"),
                                              ("dish", "top_dish_depth", "0.4"), ("dish", "top_rim", "11"),
                                              ("tube cluster", "top_cup_size", "2"), ("tube cluster", "top_wall", "6"),
                                              ("tube cluster", "top_cup_depth", "101"),
                                              ("rounded", "top_seed", "1000000")])
def test_a_setting_is_checked_only_for_its_shape(shape, name, bad):
    with pytest.raises(ParamError) as e:
        MODEL.normalise({"top_shape": shape, name: bad})
    assert e.value.param == name
    other = "flat"
    assert MODEL.normalise({"top_shape": other, name: bad}) == MODEL.normalise({})       # hidden: neither blocks nor counts


def test_only_the_model_takes_the_tops_and_its_name_carries_their_seed():
    p = MODEL.normalise({"top_shape": "Follow Map", "top_follow": "40", "seed": "1", "paving_seed": "2", "map_seed": "3"})
    assert p["top_shape"] == "follow map" and p["top_follow"] == 40
    q = MODEL.normalise({"top_shape": "funnel", "top_seed": "77", "seed": "1", "paving_seed": "2", "map_seed": "3"})
    assert MODEL.output_names(q) == ("Framed Art 300x200x50 seed 1-2-3-77.step",)
    assert FRONT.output_names(q) == ("Framed Art front 300x200 seed 1-2-3.svg",)
    model, front = MODEL.invocation(q, Path("out")).args, FRONT.invocation(q, Path("out")).args
    assert model[model.index("--top-shape") + 1] == "funnel" and model[model.index("--top-border") + 1] == "1.2"
    assert not any(a.startswith("--top-") for a in front)


def top_at(cuts, height, p):
    return min([height] + [height - c.slope * max(0.0, p[0] * c.nx + p[1] * c.ny - c.start) for c in cuts])


def lowest(cuts, height):
    return min(top_at(cuts, height, p) for p in SQUARE)


def draw(shape, number=1, seed=5, height=20.0, **changes):
    return tops.cuts(shape, SQUARE, PEAK, height, **{**dict(angle=25, facets=5, depth=6, seed=seed, number=number), **changes})


def test_an_oblique_cut_slopes_from_one_side_by_a_third_of_the_angle_or_more():
    angles = []
    for number in range(1, 40):
        (cut,) = draw("oblique", number, height=60)
        assert math.hypot(cut.nx, cut.ny) == pytest.approx(1)
        assert cut.start == pytest.approx(min(x * cut.nx + y * cut.ny for x, y in SQUARE))       # the near side stays at the height
        angles.append(math.degrees(math.atan(cut.slope)))
    assert min(angles) >= 25 / 3 - 1e-9 and max(angles) <= 25 + 1e-9 and max(angles) - min(angles) > 8


def test_facets_leave_the_peak_at_the_height():
    for number in range(1, 40):
        cuts = draw("faceted", number, facets=12)
        assert len(cuts) == 12 and top_at(cuts, 20, PEAK) == 20
        assert all(c.slope > 0 for c in cuts)
        assert 20 - 6 - 1e-9 <= lowest(cuts, 20) < 20                                              # no deeper than asked


@pytest.mark.parametrize("shape, changes", [("oblique", dict(angle=60)), ("faceted", dict(facets=12, depth=50))])
def test_a_cut_never_takes_more_than_seven_tenths_of_the_height(shape, changes):
    for number in range(1, 40):
        assert lowest(draw(shape, number, height=4, **changes), 4) >= 0.3 * 4 - 1e-9


def test_every_element_draws_its_own_variation_and_a_seed_brings_it_back():
    assert draw("faceted", 1) == draw("faceted", 1) != draw("faceted", 2)
    assert draw("faceted", 1, seed=6) != draw("faceted", 1, seed=5)
    a, b = tops.dome(5, 1, PEAK, 8), tops.dome(5, 2, PEAK, 8)
    assert a == tops.dome(5, 1, PEAK, 8) != b
    assert math.dist((a.cx, a.cy), PEAK) <= 0.6 * 8 and 0.6 <= a.oval <= 1
    assert tops.lean(5, 1) == tops.lean(5, 1) != tops.lean(5, 2) and all(-1 <= v <= 1 for v in tops.lean(5, 1))


def test_the_generator_has_an_exact_copy():
    root = Path(__file__).resolve().parent.parent
    copy = root / "generators" / "FramedArt" / "skills" / "framed-art-generator" / "scripts" / "f07_tops.py"
    assert copy.read_bytes() == (root / "core" / "tops.py").read_bytes()


@pytest.mark.parametrize("line, note", [
    ("tops funnel: 26 elements, 0 reduced, 0 left flat, 0 with a slightly changed outline", ""),
    ("tops funnel: 26 elements, 3 reduced, 0 left flat, 5 with a slightly changed outline", "Tops: 3 of 26 elements reduced"),
    ("tops follow map: 26 elements, 0 reduced, 2 left flat, 0 with a slightly changed outline", "Tops: 2 of 26 elements left flat"),
    ("tops beveled: 26 elements, 3 reduced, 1 left flat, 0 with a slightly changed outline",
     "Tops: 3 of 26 elements reduced, 1 left flat"),
])
def test_what_the_app_says_of_a_build(line, note):
    assert note_of("wrote x.step (4 sides, the backing, 26 elements)\r\n%s\r\nOK\r\n" % line) == note


def test_a_build_without_a_report_says_nothing():
    assert note_of("wrote x.step\nOK\n") == "" == note_of("")


# ---- dish and tube cluster ----

L_SHAPE = ((0, 0), (60, 0), (60, 20), (20, 20), (20, 60), (0, 60))
FORK = ((0, 0), (40, 0), (40, 40), (28, 40), (28, 8), (12, 8), (12, 40), (0, 40))          # two arms: a cell can fall in both


def area(poly):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(poly, poly[1:] + poly[:1]))) / 2


def to_edge(p, poly):
    best = math.inf
    for a, b in zip(poly, poly[1:] + poly[:1]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        t = min(max(((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / max(dx * dx + dy * dy, 1e-18), 0), 1)
        best = min(best, math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy))
    return best


def inside(p, poly):
    crossings = 0
    for a, b in zip(poly, poly[1:] + poly[:1]):
        if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < a[0] + (p[1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1]):
            crossings += 1
    return crossings % 2 == 1


def along(poly, n=20):
    return [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for a, b in zip(poly, poly[1:] + poly[:1]) for i in range(n)]


def test_the_low_point_of_a_dish_is_near_the_middle_and_follows_the_seed():
    a = tops.low_point(5, 1, PEAK, 8)
    assert a == tops.low_point(5, 1, PEAK, 8) != tops.low_point(5, 2, PEAK, 8) and tops.low_point(6, 1, PEAK, 8) != a
    assert all(math.dist(tops.low_point(5, n, PEAK, 8), PEAK) <= 0.4 * 8 for n in range(40))


@pytest.mark.parametrize("outline", [SQUARE, L_SHAPE, FORK])
def test_cups_stay_inside_and_keep_the_wall_between_them(outline):
    for number in range(1, 6):
        found, limited = tops.cups(7, number, outline, 8, 1.2)
        assert found and not limited
        for i, cup in enumerate(found):
            for p in along(cup):
                assert inside(p, outline) or to_edge(p, outline) < 1e-6, (number, i, p)
            for other in found[i + 1:]:
                assert min(to_edge(p, other) for p in along(cup)) >= 1.2 - 1e-6
                assert not any(inside(p, other) for p in along(cup))


def test_cups_are_about_the_asked_size():
    square = ((0, 0), (60, 0), (60, 60), (0, 60))
    for size in (6, 12):
        found, _ = tops.cups(7, 1, square, size, 1.2)
        assert len(found) == pytest.approx(3600 / (0.87 * (size + 1.2) ** 2), rel=0.15)
        assert sum(map(area, found)) > 0.65 * 3600


def test_a_small_area_has_one_cup_and_a_sliver_none():
    found, limited = tops.cups(7, 1, ((0, 0), (8, 0), (8, 7), (0, 7)), 10, 1.2)
    assert len(found) == 1 and area(found[0]) == pytest.approx(56) and not limited
    assert tops.cups(7, 1, ((0, 0), (30, 0), (30, 0.4), (0, 0.4)), 10, 1.2)[0] == ()


def test_very_many_cups_are_made_larger_and_said_so():
    found, limited = tops.cups(7, 1, ((0, 0), (200, 0), (200, 200), (0, 200)), 3, 1.2)
    assert limited and 100 < len(found) <= tops.MOST_CUPS


def test_the_same_seed_gives_the_same_cups():
    assert tops.cups(7, 1, L_SHAPE, 8, 1.2) == tops.cups(7, 1, L_SHAPE, 8, 1.2)
    assert tops.cups(7, 1, L_SHAPE, 8, 1.2) != tops.cups(8, 1, L_SHAPE, 8, 1.2)
    assert tops.cups(7, 1, L_SHAPE, 8, 1.2) != tops.cups(7, 2, L_SHAPE, 8, 1.2)


def test_the_mouth_of_a_cup_has_rounded_corners_inside_the_cell():
    mouth = tops.rounded(SQUARE, 36)
    assert len(mouth) == 36
    assert all(inside(p, SQUARE) or to_edge(p, SQUARE) < 1e-6 for p in mouth)
    assert min(math.dist(p, (0, 0)) for p in mouth) > 0.5 and area(tuple(mouth)) > 0.9 * 600
