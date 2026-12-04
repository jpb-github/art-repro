"""Who gets which waist and top: the planner of the generator (f14_waisting.py), without any solid."""
import math
import sys
from dataclasses import astuple
from pathlib import Path

import pytest

from core import curves, shaping
from core.catalogue import elements_of, frame_of, get_part

pytest.importorskip("numpy")
SCRIPTS = Path(__file__).resolve().parent.parent / "generators" / "FramedArt" / "skills" / "framed-art-generator" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import f10_bending as bending  # noqa: E402
import f14_waisting as waisting  # noqa: E402

PART = get_part("framed_art_model")
FREE = (-1000, 1000, -1000, 1000)
ASK = (0.5, 0.3, 1.4)


def square(number, x, y, side=10, height=30, top=None):
    h = side / 2
    return bending.Body(number, (x, y), ((-h, -h), (h, -h), (h, h), (-h, h)), height, height if top is None else top)


def decide(bodies, wishes, arcs=None, opening=FREE):
    return waisting.decide(bodies, arcs or [None] * len(bodies), wishes, opening, 40)


def test_a_lone_element_gets_what_it_asks():
    (got,) = decide([square(1, 0, 0)], [ASK])
    assert astuple(got.profile) == astuple(shaping.profile(*ASK)) and not got.small_top and not got.small_waist


def test_two_that_touch_cannot_widen_but_both_pinch():
    found = decide([square(1, 0, 0), square(2, 10, 0)], [ASK, ASK])
    for got in found:
        assert got.profile.neck == pytest.approx(0.7) and not got.small_waist
        assert got.profile.top <= 1.04 and got.small_top                   # 0.1 mm of overlap is not counted


def test_room_between_two_is_shared_with_the_outer_one_first():
    found = decide([square(1, 0, 0), square(2, 12, 0), square(3, 40, 0)], [ASK, ASK, (0.5, 0.0, 1.0)])
    first, second = found[0].profile.top, found[1].profile.top
    assert first == pytest.approx(1.4, abs=0.01) and 1.0 <= second <= 1.06      # 2 mm apart: one takes it, the other none
    assert found[2].profile.plain and not found[2].small_top


def test_a_top_beside_a_shorter_neighbour_widens_over_it():
    tall, low = decide([square(1, 0, 0, height=30), square(2, 10, 0, height=8)], [ASK, (0.5, 0.0, 1.0)])
    assert tall.profile.top > 1.1                     # above the low one, and pinched beside it


def test_no_top_goes_into_a_side_of_the_frame():
    (got,) = decide([square(1, 0, 0)], [ASK], opening=(-6, 1000, -1000, 1000))
    assert got.small_top and got.profile.top == pytest.approx(1.22, abs=0.02) and got.profile.neck == pytest.approx(0.7)


def test_a_narrow_top_and_the_extreme_levels():
    narrow, grows, narrows = decide([square(1, 0, 0), square(2, 100, 0), square(3, 200, 0)],
                                    [(0.5, 0.3, 0.8), (0.0, 0.3, 1.4), (1.0, 0.3, 1.4)])
    assert (narrow.profile.neck, narrow.profile.top) == pytest.approx((0.7, 0.8)) and not narrow.small_top
    assert (grows.profile.neck, grows.profile.top) == pytest.approx((1.0, 1.4))
    assert (narrows.profile.neck, narrows.profile.top) == pytest.approx((0.7, 0.7)) and not narrows.small_top


def test_an_element_of_no_height_is_left_alone():
    (got,) = decide([square(1, 0, 0, height=0)], [ASK])
    assert got.profile.plain and not got.small_top and not got.small_waist


def test_a_curved_element_does_not_widen_into_a_fold():
    body = square(1, 0, 0, side=20, height=20)
    arc = curves.Arc(1.0, 0.0, 12.6)                       # just clear of the 10 mm reach
    (got,) = decide([body], [(0.5, 0.0, 1.8)], arcs=[arc])
    assert got.small_top and got.profile.top * 10 <= arc.radius / waisting.CLEAR + 0.01


@pytest.mark.parametrize("raw", [{}, {"cells": "4", "cell_randomness": "100", "seed": "4", "randomness": "90"},
                                 {"cells": "16", "fit": "3", "paving_seed": "2"}, {"coverage": "75", "cells": "40"}],
                         ids=["default", "concave", "loose", "near the frame"])
@pytest.mark.parametrize("curved", [False, True], ids=["straight", "curved"])
def test_real_pavings_have_no_overlap(raw, curved):
    p = PART.normalise({"seed": "3", "paving_seed": "4", "map_seed": "5", **raw})
    frame, elements = frame_of(p), elements_of(p)
    bodies = [bending.body_of(e, e.height) for e in elements]
    opening = bending.opening_of(frame)
    arcs = [None] * len(bodies)
    if curved:
        arcs = [c.arc for c in bending.decide(bodies, bending.wishes_of(bodies, 6, 30, 50), opening, frame.backing_y)]
    wishes = [shaping.asked(7, b.number, 50, 30, 140, 30) for b in bodies]
    found = waisting.decide(bodies, arcs, wishes, opening, frame.backing_y)
    placed = []
    for body, arc, got in zip(bodies, arcs, found):
        one = bending._Placed(body)
        one.set(arc, got.profile)
        placed.append(one)
    clashes = [(a.body.number, b.body.number) for i, a in enumerate(placed) for b in placed[i + 1:] if a.holds(b.cloud) or b.holds(a.cloud)]
    assert not clashes
    assert not any(bending._in_frame(one.cloud, opening, frame.backing_y) for one in placed)
    assert sum(got.small_waist for got in found) <= len(found) // 5
    assert sum(got.profile.neck < 0.95 for got in found) >= len(found) * 3 // 4
    print("elements", len(found), "small top", sum(g.small_top for g in found), "small waist", sum(g.small_waist for g in found),
          "tops", sorted(round(g.profile.top, 2) for g in found))
