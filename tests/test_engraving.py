"""The number engraved under the foot of an element."""
import math
import sys
from pathlib import Path

import pytest

from core.elements import Element

cq = pytest.importorskip("cadquery")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "generators" / "FramedArt" / "skills" / "framed-art-generator" / "scripts"))

from f08_shapes import local, prism, volume_of, wire_of  # noqa: E402
from f15_engrave import CUT_FAILED, DEPTH, NO_ROOM, TOO_LOW, engrave, layout, on_foot  # noqa: E402


def square(number, side, height, at=(100.0, 50.0)):
    """A square element in the coordinates of the front view."""
    x, y = at
    h = side / 2
    points = ((x - h, y - h), (x + h, y - h), (x + h, y + h), (x - h, y + h))
    pieces = tuple((a, b) for a, b in zip(points, points[1:] + points[:1]))
    return Element(number, pieces, side * side, at, at, h, height)


def solid_of(e):
    return prism(wire_of(local(e.pieces)), e.height)


def area_of(rects):
    """The area of the union of rectangles."""
    xs = sorted({v for r in rects for v in (r[0], r[2])})
    ys = sorted({v for r in rects for v in (r[1], r[3])})
    return sum((x1 - x0) * (y1 - y0) for x0, x1 in zip(xs, xs[1:]) for y0, y1 in zip(ys, ys[1:])
               if any(r[0] <= x0 and x1 <= r[2] and r[1] <= y0 and y1 <= r[3] for r in rects))


@pytest.mark.parametrize("number", [1, 8, 69, 188])
@pytest.mark.parametrize("room", [3.4, 5.0, 40.0])
def test_the_number_fits_the_room_within_the_limits(number, room):
    found = layout(number, room)
    if found is None:                                                  # only a long number in little room
        assert room < 5 and number > 9
        return
    height, stroke, rects = found
    assert 3 <= height <= 8 and stroke >= 0.6
    assert max(math.hypot(x, y) for r in rects for x in (r[0], r[2]) for y in (r[1], r[3])) <= room - 0.4 + 1e-6
    if room == 40:
        assert height == 8
    bar = min(rects, key=lambda r: r[1])
    assert bar[2] - bar[0] >= (max(r[2] for r in rects) - min(r[0] for r in rects)) - 1e-9      # under the whole number


def test_no_room_for_digits_of_3_mm():
    assert layout(7, 1.5) is None


@pytest.mark.parametrize("number", [1, 8, 188])
def test_the_digits_are_cut_into_the_foot_only(number):
    e = square(number, 40.0, 10.0)
    before = solid_of(e)
    after, reason = engrave(before, e)
    assert reason == "" and after.isValid() and len(after.Solids()) == 1
    assert volume_of(before) - volume_of(after) == pytest.approx(area_of(on_foot(e)) * DEPTH, rel=0.02)
    assert after.BoundingBox().zmin == pytest.approx(0) and after.BoundingBox().zmax == pytest.approx(10)


def test_the_number_is_mirrored():
    e = square(1, 30.0, 10.0)
    after, _ = engrave(solid_of(e), e)
    # a "1" is on the right when read; seen from above, before the element is turned over, it is on the left of its place
    upright = [r for r in on_foot(e) if r[3] - r[1] > r[2] - r[0]]
    assert upright and all((r[0] + r[2]) / 2 < 100 for r in upright)
    r = upright[0]
    x, y = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
    assert -50 - 8 < y < -50 + 8
    assert not after.isInside(cq.Vector(x, y, DEPTH / 2)) and after.isInside(cq.Vector(x, y, DEPTH + 0.2))
    assert after.isInside(cq.Vector(200 - x, y, DEPTH / 2))


@pytest.mark.parametrize("element, reason", [(square(12, 3.0, 10.0), NO_ROOM), (square(12, 30.0, 0.8), TOO_LOW)])
def test_an_element_that_cannot_take_its_number_stays_as_it_is(element, reason):
    before = solid_of(element)
    after, why = engrave(before, element)
    assert why == reason and after is before


def test_a_flat_face_is_not_engraved():
    e = square(3, 30.0, 0.0)
    face = cq.Face.makeFromWires(wire_of(local(e.pieces)))
    assert engrave(face, e) == (face, TOO_LOW)


def test_a_cut_that_breaks_through_is_refused():
    e = square(8, 30.0, 10.0)
    thin = solid_of(e).cut(cq.Solid.makeBox(28, 28, 20, cq.Vector(86, -64, 0.2)))      # a floor of 0.2 under a hollow
    assert engrave(thin.Solids()[0], e)[1] == CUT_FAILED


def test_a_solid_that_refuses_the_cut_is_cut_before_it_is_moved_again():
    from f11_bend import bend
    from f13_shaping import profile

    e = square(8, 30.0, 20.0)
    straight = solid_of(e)
    move = (None, (100.0, -50.0), profile(0.5, 0.2, 1.1), 20.0)
    moved = bend(straight, *move)
    refusing = cq.Solid.makeBox(1, 1, 1, cq.Vector(500, 500, 0))      # stands for a finished solid with no foot to cut
    after, why = engrave(refusing, e, (straight, *move))
    assert why == "" and after.isValid()
    assert volume_of(moved) - volume_of(after) == pytest.approx(area_of(on_foot(e)) * DEPTH, abs=1e-3 * volume_of(moved))
    r = on_foot(e)[0]
    assert not after.isInside(cq.Vector((r[0] + r[2]) / 2, (r[1] + r[3]) / 2, DEPTH / 2))
