"""Who curves how much: the planner of the generator (f10_bending.py), without any solid."""
import math
import sys
from pathlib import Path

import pytest

from core import curves
from core.catalogue import elements_of, frame_of, get_part
from core.frame_paving import flatten

pytest.importorskip("numpy")
SCRIPTS = Path(__file__).resolve().parent.parent / "generators" / "FramedArt" / "skills" / "framed-art-generator" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import f10_bending as bending  # noqa: E402

PART = get_part("framed_art_model")
FREE = (-1000, 1000, -1000, 1000)                     # an opening far from everything


def square(number, x, y, side=10, height=30, top=None):
    h = side / 2
    return bending.Body(number, (x, y), ((-h, -h), (h, -h), (h, h), (-h, h)), height, height if top is None else top)


def decide(bodies, wishes, opening=FREE, side_depth=40, **more):
    return bending.decide(bodies, wishes, opening, side_depth, **more)


def test_a_lone_element_curves_as_it_asks():
    (choice,) = decide([square(1, 0, 0)], [(0.3, 1.0)])
    assert choice.note == "" and math.atan2(choice.arc.uy, choice.arc.ux) == pytest.approx(1.0)
    assert curves.share_of(choice.arc, 30) == pytest.approx(0.3)


def test_a_wide_low_element_curves_less_and_one_of_no_height_not_at_all():
    low, none = decide([square(1, 0, 0, side=30, height=5), square(2, 100, 0, height=0)], [(0.3, 0.0), (0.3, 0.0)])
    assert low.note == "less" and 0 < curves.share_of(low.arc, 5) < 0.3
    assert none.arc is None and none.note == ""


def test_an_element_that_would_run_into_a_neighbour_takes_the_nearest_free_way():
    # the neighbour does not curve; the element asks to go straight into it
    first, second = decide([square(1, 10, 0), square(2, 0, 0)], [(0.0, 0.0), (0.3, 0.0)])
    assert first.arc is None and first.note == ""
    turned = abs(math.degrees(math.atan2(second.arc.uy, second.arc.ux)))
    assert second.note == "" and 75 <= turned <= 105


def test_an_element_shut_in_by_straight_neighbours_stays_straight():
    around = [square(i + 2, 10 * x, 10 * y) for i, (x, y) in
              enumerate((x, y) for x in (-1, 0, 1) for y in (-1, 0, 1) if x or y)]
    found = decide([square(1, 0, 0), *around], [(0.3, 0.0)] + [(0.0, 0.0)] * 8)
    assert found[0].arc is None and found[0].note == "straight"


def test_the_outside_elements_curve_first_and_make_way():
    row = [square(1, -10, 0), square(2, 0, 0), square(3, 10, 0)]
    found = decide(row, [(0.3, math.pi), (0.3, 0.0), (0.3, 0.0)])
    assert [c.note for c in found] == ["", "", ""]
    assert abs(found[0].arc.uy) < 1e-9 and abs(found[2].arc.uy) < 1e-9   # the outer ones: straight outwards
    # the middle one curves towards the neighbour that made way; its inner side bends tighter, so it has to turn aside
    assert 0 < found[1].arc.ux < 0.9
    alone = decide([square(2, 0, 0), square(3, 10, 0)], [(0.3, 0.0), (0.0, 0.0)])
    assert alone[0].arc.ux < found[1].arc.ux                              # against a straight neighbour it turns further


def test_nothing_goes_into_a_side_of_the_frame_but_may_pass_in_front_of_it():
    body = square(1, 0, 0)
    opening = (-20, 5.5, -20, 20)                                       # half a mm beside the element
    (choice,) = decide([body], [(0.3, 0.0)], opening, side_depth=40)
    assert choice.arc.ux < 0.5
    (choice,) = decide([body], [(0.3, 0.0)], opening, side_depth=2)      # the sides end low: above them it may overhang
    assert choice.arc.ux == pytest.approx(1)


def test_a_curve_that_is_banned_is_replaced_by_the_next():
    (first,) = decide([square(1, 0, 0)], [(0.3, 0.0)])
    (second,) = decide([square(1, 0, 0)], [(0.3, 0.0)], banned={(1, first.arc)})
    assert second.arc != first.arc and abs(math.degrees(math.atan2(second.arc.uy, second.arc.ux))) == pytest.approx(15)


# ---- real pavings ----

def inside(p, poly):
    crossings, nearest = 0, math.inf
    for a, b in zip(poly, poly[1:] + poly[:1]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        t = min(max(((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / max(dx * dx + dy * dy, 1e-18), 0), 1)
        nearest = min(nearest, math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy))
        if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < a[0] + (p[1] - a[1]) * dx / dy:
            crossings += 1
    return nearest if crossings % 2 else -nearest


def planned(raw):
    p = PART.normalise({"curving": "on", "seed": "3", "paving_seed": "4", "map_seed": "5", "curve_seed": "6", **raw})
    f, elements = frame_of(p), elements_of(p)
    bodies = [bending.body_of(e, e.height) for e in elements]
    wishes = bending.wishes_of(bodies, p["curve_seed"], p["curve_amount"], p["curve_randomness"])
    return f, elements, bodies, wishes, bending.decide(bodies, wishes, bending.opening_of(f), f.backing_y)


def overlap(bodies, choices):
    """The deepest that a point on the side of one bent element is inside another, worked out without the planner."""
    worst = 0.0
    for i, (a, choice) in enumerate(zip(bodies, choices)):
        ring = [(p[0] + (q[0] - p[0]) * k / 4, p[1] + (q[1] - p[1]) * k / 4)
                for p, q in zip(a.outline, a.outline[1:] + a.outline[:1]) for k in range(4)]
        for level in (0.31, 0.62, 0.93):
            for x, y in ring[::3]:
                point = choice.arc.bend(x, y, level * a.top) if choice.arc else (x, y, level * a.top)
                world = (point[0] + a.axis[0], point[1] + a.axis[1], point[2])
                for j, (b, other) in enumerate(zip(bodies, choices)):
                    if i == j or math.dist(a.axis, b.axis) > 90:
                        continue
                    q = (world[0] - b.axis[0], world[1] - b.axis[1], world[2])
                    q = other.arc.back(*q) if other.arc else q
                    if 0 < q[2] < b.top:
                        worst = max(worst, min(inside(q[:2], list(b.outline)), q[2], b.top - q[2]))
    return worst


@pytest.mark.parametrize("raw", [{}, {"curve_amount": "60", "curve_randomness": "100"},
                                 {"fit": "0", "cells": "16", "cell_randomness": "100"}, {"coverage": "75", "randomness": "90"}])
def test_on_a_paving_no_element_runs_into_another_or_into_the_frame(raw):
    f, elements, bodies, wishes, choices = planned(raw)
    curved = [c for c in choices if c.arc]
    print("curved", len(curved), "of", len(choices), "less", sum(c.note == "less" for c in choices),
          "straight", sum(c.note == "straight" for c in choices))
    assert len(curved) > len(choices) / 2
    assert overlap(bodies, choices) < 0.2
    x0, x1, y0, y1 = bending.opening_of(f)
    for body, choice in zip(bodies, choices):
        for x, y in body.outline:
            for level in (0.5, 1.0):
                p = choice.arc.bend(x, y, level * body.top) if choice.arc else (x, y, level * body.top)
                assert p[2] >= -1e-6
                if p[2] < f.backing_y:
                    assert x0 - 0.2 <= p[0] + body.axis[0] <= x1 + 0.2 and y0 - 0.2 <= p[1] + body.axis[1] <= y1 + 0.2


def test_without_randomness_the_paving_opens_outwards():
    f, elements, bodies, wishes, choices = planned({"curve_randomness": "0", "curve_amount": "20"})
    middle = (sum(b.axis[0] for b in bodies) / len(bodies), sum(b.axis[1] for b in bodies) / len(bodies))
    out = [(c.arc.ux * (b.axis[0] - middle[0]) + c.arc.uy * (b.axis[1] - middle[1])) / math.dist(b.axis, middle)
           for b, c in zip(bodies, choices) if c.arc and math.dist(b.axis, middle) > 15]
    assert sum(v > 0.7 for v in out) > 0.7 * len(out)


def test_the_same_seed_gives_the_same_curves():
    assert planned({})[4] == planned({})[4]
