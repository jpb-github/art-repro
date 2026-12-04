"""The transformation "Shaping": what every element asks for and how wide it is at every height (core/shaping.py)."""
from pathlib import Path

import pytest

from core import shaping

ROOT = Path(__file__).resolve().parent.parent
HEIGHTS = [i / 400 for i in range(401)]


def widths(p):
    return [p.width(t) for t in HEIGHTS]


def test_a_waist_in_the_middle():
    p = shaping.profile(0.5, 0.3, 1.2)
    assert p.width(0) == 1 and p.width(0.5) == pytest.approx(0.7) and p.width(1) == pytest.approx(1.2)
    w = widths(p)
    assert min(w) == pytest.approx(0.7) and w.index(min(w)) == 200
    assert all(b <= a + 1e-12 for a, b in zip(w[:200], w[1:201])) and all(b >= a - 1e-12 for a, b in zip(w[200:], w[201:]))
    assert p.width(0.25) == pytest.approx(0.85) and p.width(0.75) == pytest.approx(0.95)


@pytest.mark.parametrize("level", [0.0, 0.15, 0.5, 0.85, 1.0])
def test_the_curve_is_smooth_with_the_foot_unchanged(level):
    p = shaping.profile(level, 0.3, 1.4)
    w = widths(p)
    assert w[0] == 1 and abs(w[1] - 1) < 0.001                      # it leaves the foot gently
    assert max(abs(b - a) for a, b in zip(w, w[1:])) < 0.03          # no step
    slopes = [b - a for a, b in zip(w, w[1:])]
    assert max(abs(b - a) for a, b in zip(slopes, slopes[1:])) < 0.003   # no kink, not even at the waist
    assert p.width(1.3) == p.width(1) and p.width(-0.2) == 1         # above the height the top size stays


def test_level_0_only_grows_and_level_100_only_narrows():
    grows = shaping.profile(0.0, 0.3, 1.4)
    assert (grows.neck, grows.top) == (1.0, 1.4) and widths(grows) == sorted(widths(grows))
    narrows = shaping.profile(1.0, 0.3, 1.4)
    assert narrows.top == pytest.approx(0.7) and widths(narrows) == sorted(widths(narrows), reverse=True)
    assert shaping.profile(0.0, 0.3, 0.8).plain                       # nothing grows: nothing to do


def test_a_top_is_never_narrower_than_the_waist():
    assert shaping.profile(0.5, 0.3, 0.5).top == pytest.approx(0.7)
    assert shaping.profile(0.5, 0.3, 0.8).top == pytest.approx(0.8)
    assert shaping.profile(0.5, 0.0, 1.0).plain and not shaping.profile(0.5, 0.01, 1.0).plain


def test_the_phase_runs_through_the_two_curves():
    p = shaping.profile(0.2, 0.3, 1.2)
    assert [p.phase(t) for t in (0, 0.1, 0.2, 0.6, 1, 1.5)] == pytest.approx([0, 0.5, 1, 1.5, 2, 2])
    assert shaping.profile(0.0, 0.3, 1.2).phase(0.5) == pytest.approx(1.5)
    assert shaping.profile(1.0, 0.3, 1.2).phase(0.5) == pytest.approx(0.5)


def test_without_randomness_all_ask_the_same():
    assert {shaping.asked(7, n, 50, 30, 120, 0) for n in range(1, 30)} == {(0.5, 0.3, 1.2)}


def test_randomness_spreads_within_the_limits_and_repeats():
    found = [shaping.asked(7, n, 50, 30, 120, 40) for n in range(1, 200)]
    assert found == [shaping.asked(7, n, 50, 30, 120, 40) for n in range(1, 200)]
    assert found != [shaping.asked(8, n, 50, 30, 120, 40) for n in range(1, 200)]
    for values, middle in zip(zip(*found), (0.5, 0.3, 1.2)):
        assert middle * 0.6 - 1e-9 <= min(values) < middle * 0.8 and middle * 1.2 < max(values) <= middle * 1.4 + 1e-9
    wild = [shaping.asked(7, n, 85, 60, 180, 100) for n in range(1, 400)]
    levels, waists, tops = zip(*wild)
    assert 0 <= min(levels) and max(levels) == 1 and max(waists) == 0.6 and min(waists) >= 0
    assert max(tops) == 1.8 and min(tops) == 0.5


@pytest.mark.parametrize("level", [0, 100])
def test_randomness_leaves_an_extreme_level_alone(level):
    assert {shaping.asked(7, n, level, 30, 120, 100)[0] for n in range(1, 100)} == {level / 100}


def test_the_note_after_saving():
    line = "wrote x\n" + shaping.REPORT % (25, 20, 2) + "\nOK\n"
    assert shaping.note_of(line) == "Shapes: 20 of 25 elements with a smaller top, 2 with a smaller waist"
    assert shaping.note_of(shaping.REPORT % (25, 0, 2)) == "Shapes: 2 of 25 elements with a smaller waist"
    assert shaping.note_of(shaping.REPORT % (25, 3, 0)) == "Shapes: 3 of 25 elements with a smaller top"
    assert shaping.note_of(shaping.REPORT % (25, 0, 0)) == "" == shaping.note_of("OK")


def test_the_generator_has_an_exact_copy():
    copy = ROOT / "generators" / "FramedArt" / "skills" / "framed-art-generator" / "scripts" / "f13_shaping.py"
    assert copy.read_bytes() == (ROOT / "core" / "shaping.py").read_bytes()
