"""The shell of an element hollowed for inside lighting (f17_hollow.py), on real solids."""
import math
import sys
from pathlib import Path

import pytest

cq = pytest.importorskip("cadquery")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "generators" / "FramedArt" / "skills" / "framed-art-generator" / "scripts"))

from f08_shapes import prism, survives, volume_of, wire_of  # noqa: E402
from f17_hollow import NO_CAVITY, TOO_NARROW, NotHollowed, hollow, inset  # noqa: E402


def square(side):
    h = side / 2
    points = ((-h, -h), (h, -h), (h, h), (-h, h))
    return tuple((a, b) for a, b in zip(points, points[1:] + points[:1]))


def blob(radius):
    """A rounded outline of four Bezier pieces, like the cells of the paving."""
    k = 0.5523 * radius
    r = radius
    return (((r, 0), (r, k), (k, r), (0, r)), ((0, r), (-k, r), (-r, k), (-r, 0)),
            ((-r, 0), (-r, -k), (-k, -r), (0, -r)), ((0, -r), (k, -r), (r, -k), (r, 0)))


def flat(side=38.0, height=25.0):
    wire = wire_of(square(side))
    return prism(wire, height), wire


def check(done, skin=1.2, bottom=2.0):
    shell = done.shell
    assert shell.isValid() and len(shell.Solids()) == 1 and survives(shell)
    assert done.skin >= 0.85 * skin
    assert done.cavity.BoundingBox().zmin == pytest.approx(bottom, abs=1e-6)
    return shell


def test_a_flat_element_is_a_box_with_a_hollow_and_an_open_floor():
    solid, wire = flat()
    done = hollow(solid, wire)
    shell = check(done)
    assert done.how == "offset" and done.border == 5.0
    assert not shell.isInside(cq.Vector(0, 0, 1))                       # the opening
    assert not shell.isInside(cq.Vector(0, 0, 12))                      # the hollow
    assert shell.isInside(cq.Vector(17, 0, 1))                          # the floor ring, 2 mm from the edge
    assert shell.isInside(cq.Vector(0, 0, 24.5))                        # the top skin
    assert shell.isInside(cq.Vector(18.6, 0, 12))                       # a wall
    assert shell.BoundingBox().zmax == pytest.approx(25) and shell.BoundingBox().xlen == pytest.approx(38)
    inner = (38 - 2 * 1.2) ** 2 * (25 - 2 - 1.2)
    assert volume_of(done.cavity) == pytest.approx(inner, rel=0.01)


def test_the_asked_thicknesses_are_used():
    solid, wire = flat(40, 30)
    done = hollow(solid, wire, skin=2.0, bottom=3.0, border=8.0)
    shell = check(done, 2.0, 3.0)
    assert done.border == 8.0
    assert shell.isInside(cq.Vector(0, 18, 2.5)) and not shell.isInside(cq.Vector(0, 10, 2.5))     # ring 8 mm wide
    assert shell.isInside(cq.Vector(0, 19, 20)) and not shell.isInside(cq.Vector(0, 17, 20))        # a 2 mm wall


def sloped(angle=25.0):
    base = prism(wire_of(square(40)), 60)
    cutter = cq.Solid.makeBox(200, 200, 200, cq.Vector(-100, -100, -200)).rotate(cq.Vector(0, 0, 0), cq.Vector(0, 1, 0), -angle)
    return base.intersect(cutter.translate(cq.Vector(0, 0, 25))), wire_of(square(40))


def test_a_sloped_top_keeps_its_skin():
    solid, wire = sloped()
    done = hollow(solid, wire)
    check(done)
    assert done.skin >= 1.0


def domed():
    wire = wire_of(blob(20))
    ball = cq.Solid.makeSphere(60, cq.Vector(0, 0, 30 - 60), angleDegrees1=-90, angleDegrees2=90, angleDegrees3=360)
    return prism(wire, 60).intersect(ball), wire


def dished():
    wire = wire_of(blob(22))
    bowl = cq.Solid.makeSphere(26, cq.Vector(0, 0, 30 + 26 - 9), angleDegrees1=-90, angleDegrees2=90, angleDegrees3=360)
    return prism(wire, 30).cut(bowl), wire


@pytest.mark.parametrize("make", [domed, dished])
def test_curved_tops_give_a_shell_by_one_of_the_ways(make):
    solid, wire = make()
    done = hollow(solid, wire)
    check(done)
    assert done.how in ("offset", "field")


def test_the_field_way_alone_makes_a_good_cavity_on_a_dome():
    from f17_hollow import field_cavity, thinnest
    solid, wire = domed()
    cavity = field_cavity(solid, wire, 1.2)
    assert cavity.isValid() and thinnest(cavity.intersect(cq.Solid.makeBox(100, 100, 100, cq.Vector(-50, -50, 2))).Solids()[0],
                                         solid, 2.0) > 1.0


def test_a_narrow_outline_gets_a_narrower_border_then_none():
    solid, wire = flat(14, 20)
    done = hollow(solid, wire)
    assert 3 <= done.border < 5 and check(done).isValid()
    solid, wire = flat(7, 20)
    with pytest.raises(NotHollowed) as e:
        hollow(solid, wire)
    assert e.value.reason == TOO_NARROW


def test_no_room_for_the_hollow():
    solid, wire = flat(30, 4)
    with pytest.raises(NotHollowed) as e:
        hollow(solid, wire, skin=3.0)
    assert e.value.reason in (NO_CAVITY, "skin too thin")


def test_an_outline_moved_in_has_no_offset_curves():
    wire = wire_of(blob(15))
    inner = inset(wire, 5.0)
    assert not any(e.geomType() == "OFFSET" for e in inner.Edges())
    plate = prism(inner, 0.8)
    assert survives(plate)
    assert cq.Face.makeFromWires(inner).Area() == pytest.approx(math.pi * 10 ** 2, rel=0.02)
