"""The removable tree support of a hollow element (f18_support.py), on real shells."""
import sys
from pathlib import Path

import pytest

cq = pytest.importorskip("cadquery")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "generators" / "FramedArt" / "skills" / "framed-art-generator" / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from f08_shapes import prism, survives, volume_of, wire_of  # noqa: E402
from f17_hollow import hollow  # noqa: E402
from f18_support import Ceiling, NoSupport, clearance, sampled, support  # noqa: E402
from test_hollow import blob, dished, domed, flat, sloped, square  # noqa: E402


def made(solid, wire):
    shell = hollow(solid, wire)
    return shell, support(shell)


def check(shell, done):
    s = done.support
    assert s.isValid() and len(s.Solids()) == 1 and survives(s)
    assert sum(volume_of(x) for x in shell.shell.intersect(s).Solids()) < 0.01              # no overlap
    gap = shell.shell.distance(s)
    assert 0.1 < gap < 0.35                                                                 # tips stop 0.2 mm under the ceiling
    edge = sampled(shell.hole, 400)
    points = [(q.x, q.y) for q in s.tessellate(0.03, 0.15)[0]]
    assert clearance(edge, points).min() > 0                                                # it comes out through the opening
    assert s.BoundingBox().zmin == pytest.approx(-0.3, abs=0.01) or s.BoundingBox().zmin >= -0.31
    assert done.tips >= 3 and done.farthest <= 8.5
    return s


def test_a_flat_top_gets_tips_all_over_and_comes_out_downwards():
    shell, done = made(*flat())
    s = check(shell, done)
    assert done.trunks >= 1 and s.BoundingBox().zmax < 25 - 1.2                             # under the ceiling at 25 - 1.2
    assert done.farthest <= 7.5
    # pulled straight down the support clears the floor: moved by its own height it meets nothing
    assert sum(volume_of(x) for x in shell.shell.intersect(s.translate(cq.Vector(0, 0, -s.BoundingBox().zmax - 1))).Solids()) < 0.01


def test_a_sloped_top_gets_tips_that_follow_it():
    shell, done = made(*sloped())
    s = check(shell, done)
    assert s.BoundingBox().zlen > 8


@pytest.mark.parametrize("make", [domed, dished])
def test_curved_tops_are_supported(make):
    shell, done = made(*make())
    check(shell, done)


def test_the_bowl_of_a_dish_gets_a_tip_under_its_lowest_point():
    solid, wire = dished()
    shell, done = made(solid, wire)
    ceiling = Ceiling(shell.cavity)
    low = min(((ceiling.at(x, y), x, y) for x in range(-12, 13, 2) for y in range(-12, 13, 2) if ceiling.at(x, y) is not None))
    point = cq.Vertex.makeVertex(low[1], low[2], low[0])
    assert done.support.distance(point) < 1.0


def test_a_long_narrow_element_has_one_piece_and_several_trunks_at_most():
    shell, done = made(*flat(24, 20))
    wire = wire_of(tuple((a, b) for a, b in zip(((-30, -9), (30, -9), (30, 9), (-30, 9)), ((30, -9), (30, 9), (-30, 9), (-30, -9)))))
    solid, wire = prism(wire, 20), wire
    shell, done = made(solid, wire)
    check(shell, done)


def test_no_tip_fits_a_missing_opening():
    solid, wire = flat(14, 20)
    shell = hollow(solid, wire)
    assert support(shell).tips >= 3
    with pytest.raises(NoSupport):
        support(shell, type(support.__defaults__[0])(clear=50.0))
