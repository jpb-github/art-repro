"""The transformation "Curving": its parameters, what every element asks for and the arc itself (core/curves.py)."""
import math
from pathlib import Path

import pytest

from core import curves
from core.catalogue import CURVE_KEYS, get_part
from core.params import ParamError

FRONT = get_part("framed_art_front")
MODEL = get_part("framed_art_model")
DEFAULTS = {"curving": "off", "curve_amount": 30, "curve_randomness": 50, "curve_seed": 0}
SQUARE = ((-10, -8), (10, -8), (10, 8), (-10, 8))


def test_the_parameters_and_their_defaults():
    p = MODEL.normalise({})
    assert CURVE_KEYS == tuple(DEFAULTS) and {k: p[k] for k in CURVE_KEYS} == DEFAULTS
    assert dict(MODEL.sections)["Transformation"][:len(CURVE_KEYS)] == CURVE_KEYS


@pytest.mark.parametrize("name, bad", [("curve_amount", "0"), ("curve_amount", "61"), ("curve_randomness", "101"),
                                       ("curve_seed", "1000000")])
def test_a_setting_is_checked_only_when_curving_is_on(name, bad):
    with pytest.raises(ParamError) as e:
        MODEL.normalise({"curving": "on", name: bad})
    assert e.value.param == name
    assert MODEL.normalise({"curving": "off", name: bad}) == MODEL.normalise({})


def test_only_the_model_curves_and_its_name_gets_the_seed_only_when_on():
    raw = {"seed": "1", "paving_seed": "2", "map_seed": "3", "curve_seed": "44"}
    off, on = MODEL.normalise(raw), MODEL.normalise({**raw, "curving": "On", "curve_amount": "20"})
    assert MODEL.output_names(off) == ("Framed Art 300x200x50 seed 1-2-3-0.step",)
    assert MODEL.output_names(on) == ("Framed Art 300x200x50 seed 1-2-3-0-44.step",)
    assert FRONT.output_names(on) == ("Framed Art front 300x200 seed 1-2-3.svg",)
    args = MODEL.invocation(on, Path("out")).args
    assert args[args.index("--curving") + 1] == "on" and args[args.index("--curve-amount") + 1] == "20"
    assert not any(a.startswith("--curv") for a in FRONT.invocation(on, Path("out")).args)


def draws(amount=30, randomness=50, seed=5, outward=1.0, n=400):
    return [curves.asked(seed, i, amount, randomness, outward) for i in range(1, n)]


def test_without_randomness_every_element_asks_the_amount_straight_outwards():
    assert all(share == pytest.approx(0.3) and angle == pytest.approx(1.0) for share, angle in draws(randomness=0))


def test_randomness_spreads_the_amount_and_the_direction_within_its_bounds():
    shares, angles = zip(*draws(randomness=50))
    assert 0.15 - 1e-9 <= min(shares) < 0.17 and 0.43 < max(shares) <= 0.45 + 1e-9
    assert max(abs(a - 1.0) for a in angles) == pytest.approx(math.radians(90), rel=0.02)
    shares, angles = zip(*draws(amount=50, randomness=100))
    assert min(shares) < 0.03 and max(shares) == pytest.approx(0.6)             # twice the value, at most 60 %
    assert max(abs(a - 1.0) for a in angles) > math.radians(175)


def test_a_seed_brings_the_curves_back():
    assert draws() == draws() != draws(seed=6)
    assert len({share for share, _ in draws()}) > 300


@pytest.mark.parametrize("share", [0.01, 0.3, 0.6, 0.7])
def test_the_angle_of_an_arc_moves_its_end_the_share_of_its_length_sideways(share):
    theta = curves.angle_of(share)
    assert (1 - math.cos(theta)) / theta == pytest.approx(share, abs=1e-9)


def test_an_arc_keeps_the_base_and_the_length_of_the_middle_line_and_goes_back():
    arc, limited = curves.arc_of(0.3, 0.0, 40, SQUARE)
    assert not limited
    assert arc.bend(3, 4, 0) == pytest.approx((3, 4, 0))
    x, y, z = arc.bend(0, 0, 40)
    assert x == pytest.approx(0.3 * 40) and y == pytest.approx(0) and 0 < z < 40
    steps = [arc.bend(0, 0, 40 * i / 2000) for i in range(2001)]
    assert sum(math.dist(a, b) for a, b in zip(steps, steps[1:])) == pytest.approx(40, abs=1e-4)
    for point in ((3, -4, 7), (-9, 7, 40), (10, 0, 13)):
        assert arc.back(*arc.bend(*point)) == pytest.approx(point)
    turned, _ = curves.arc_of(0.3, math.pi / 2, 40, SQUARE)
    assert turned.bend(0, 0, 40)[:2] == pytest.approx((0, 0.3 * 40))


def test_a_wide_low_element_is_held_back_so_that_it_never_folds():
    arc, limited = curves.arc_of(0.3, 0.0, 5, SQUARE)
    assert limited and arc.radius == pytest.approx(curves.FOLD * 10)
    assert 0 < curves.share_of(arc, 5) < 0.3
    # every point of the bent element stays on the backing's side of the centre of the arc
    assert all(arc.bend(x, y, z)[2] >= -1e-9 for x, y in SQUARE for z in (0, 2.5, 5))
    assert curves.share_of(curves.arc_of(0.3, 0.0, 40, SQUARE)[0], 40) == pytest.approx(0.3)


def test_nothing_to_bend_gives_no_arc():
    assert curves.arc_of(0.0, 0.0, 20, SQUARE) == (None, False)
    assert curves.arc_of(0.3, 0.0, 0.0, SQUARE) == (None, False)


@pytest.mark.parametrize("line, note", [
    ("curves: 21 elements, 0 curved less, 0 left straight", ""),
    ("curves: 21 elements, 15 curved less, 0 left straight", "Curves: 15 of 21 elements curved less"),
    ("curves: 21 elements, 15 curved less, 2 left straight", "Curves: 15 of 21 elements curved less, 2 left straight"),
    ("curves: 21 elements, 0 curved less, 2 left straight", "Curves: 2 of 21 elements left straight")])
def test_what_the_app_says_of_a_build(line, note):
    assert curves.note_of("wrote x.step\r\n%s\r\nOK\r\n" % line) == note


def test_the_generator_has_an_exact_copy():
    root = Path(__file__).resolve().parent.parent
    copy = root / "generators" / "FramedArt" / "skills" / "framed-art-generator" / "scripts" / "f09_curves.py"
    assert copy.read_bytes() == (root / "core" / "curves.py").read_bytes()
