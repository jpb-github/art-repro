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
            "top_border": 1.2, "top_depth": 15.0, "top_border_edge": "flat", "top_bevel": 1.0, "top_follow": 100, "top_seed": 0}


def test_the_parameters_and_their_defaults():
    p = MODEL.normalise({})
    assert TOP_KEYS == tuple(DEFAULTS) and {k: p[k] for k in TOP_KEYS} == DEFAULTS
    assert tops.SHAPES == ("flat", "oblique", "faceted", "rounded", "funnel", "beveled", "follow map")


@pytest.mark.parametrize("shape, name, bad", [("oblique", "top_angle", "61"), ("oblique", "top_angle", "0"),
                                              ("faceted", "top_facets", "13"), ("faceted", "top_cut_depth", "0.4"),
                                              ("rounded", "top_bulge", "31"), ("rounded", "top_edge_radius", "6"),
                                              ("funnel", "top_border", "0.3"), ("funnel", "top_depth", "101"),
                                              ("funnel", "top_border_edge", "sharp"), ("beveled", "top_bevel", "0.1"),
                                              ("follow map", "top_follow", "0"), ("follow map", "top_follow", "101"),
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
