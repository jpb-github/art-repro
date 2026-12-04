"""Solids reshaped by a profile (f11_bend.py), straight and curved; real solids of CadQuery."""
import sys
from pathlib import Path

import pytest

from core import curves, shaping
from core.catalogue import get_part

cq = pytest.importorskip("cadquery")
SCRIPTS = Path(__file__).resolve().parent.parent / "generators" / "FramedArt" / "skills" / "framed-art-generator" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import f11_bend  # noqa: E402
from f08_shapes import volume_of  # noqa: E402

AXIS = (50.0, 0.0)


def box(width=10, depth=20, height=30):
    return cq.Workplane("XY").box(width, depth, height, centered=(True, True, False)).val().moved(cq.Location(cq.Vector(*AXIS, 0)))


SLAB = 0.4                      # mm: thinner than the tolerances of a moved solid, a cut comes back empty


def across(solid, z):
    """(width in x, depth in y) of the solid within a slab about the height z."""
    slab = cq.Solid.makeBox(200, 200, SLAB, cq.Vector(AXIS[0] - 100, -100, min(max(z - SLAB / 2, 0), 30 - SLAB)))
    b = solid.intersect(slab).BoundingBox()
    return b.xlen, b.ylen


def expected(profile, area, height, steps=3000):
    return sum(area * profile.width((i + 0.5) / steps) ** 2 for i in range(steps)) * height / steps


@pytest.mark.parametrize("level, waist, top", [(0.5, 0.3, 1.4), (0.2, 0.6, 1.0), (0.85, 0.3, 1.8), (0.0, 0.3, 1.5),
                                               (1.0, 0.4, 1.2), (0.05, 0.3, 1.2)])
def test_a_box_gets_the_widths_of_its_profile(level, waist, top):
    profile = shaping.profile(level, waist, top)
    out = f11_bend.bend(box(), None, AXIS, profile, 30.0)
    assert out is not None and out.isValid()
    assert volume_of(out) == pytest.approx(expected(profile, 200, 30), rel=0.01)
    assert out.BoundingBox().zmin == pytest.approx(0, abs=0.01) and out.BoundingBox().zmax == pytest.approx(30, abs=0.01)
    for t in (0.001, level, 0.5, 0.999):
        z = min(max(30 * t, SLAB / 2), 30 - SLAB / 2)
        wide, deep = across(out, z)
        want = [profile.width((z + SLAB * (i / 20 - 0.5)) / 30) for i in range(21)]       # the widest in the slab shows
        assert wide == pytest.approx(10 * max(want), abs=0.15), (t, wide, want)
        assert deep == pytest.approx(20 * max(want), abs=0.3), (t, deep, want)


def test_above_the_height_of_the_element_the_top_width_stays():
    profile = shaping.profile(0.5, 0.3, 1.4)
    out = f11_bend.bend(box(), None, AXIS, profile, 20.0)                  # the element is 20 high, its solid 30
    assert out is not None and across(out, 25)[0] == pytest.approx(14, abs=0.1) and across(out, 10)[0] == pytest.approx(7, abs=0.15)


@pytest.mark.parametrize("solid", [
    lambda: cq.Workplane("XY").circle(6).extrude(30).val(),
    lambda: cq.Workplane("XY").polyline([(-8, -8), (8, -8), (8, 8), (2, 8), (0, -2), (-2, 8), (-8, 8)]).close().extrude(30).val(),
    lambda: cq.Workplane("XZ").polyline([(-8, 0), (8, 0), (8, 30), (-8, 18)]).close().extrude(12).val().moved(cq.Location(cq.Vector(0, 6, 0))),
], ids=["cylinder", "concave", "slanted"])
@pytest.mark.parametrize("arc", [None, curves.Arc(0.6, 0.8, 60.0)], ids=["straight", "curved"])
def test_other_solids_reshape_straight_and_curved(solid, arc):
    out = f11_bend.bend(solid(), arc, (0.0, 0.0), shaping.profile(0.4, 0.35, 1.3), 30.0)
    assert out is not None and out.isValid()


def test_a_plain_profile_without_an_arc_is_the_solid_itself():
    one = box()
    assert f11_bend.bend(one, None, AXIS, shaping.profile(0.5, 0.0, 1.0), 30.0) is one


def elements_with(shape, **raw):
    """The finished solids of the real model with this top shape, and their elements."""
    import build_model
    from f06_request import plan
    from f08_shapes import Tops, build_all

    part = get_part("framed_art_model")
    p = part.normalise({"seed": "3", "paving_seed": "4", "map_seed": "5", "top_seed": "9", "cells": "12", "top_shape": shape, **raw})
    args = build_model.parser().parse_args(part.invocation(p, Path("out")).args)
    _, _, _, elements, height_map = plan(args)
    return elements, [s for s, _ in build_all(Tops(args, height_map), elements)]


@pytest.mark.parametrize("shape", ["flat", "oblique", "faceted", "rounded", "beveled", "funnel", "dish", "tube cluster",
                                   "follow map"])
@pytest.mark.parametrize("curved", [False, True], ids=["straight", "curved"])
def test_every_top_shape_reshapes(shape, curved):
    elements, shapes = elements_with(shape)
    jobs = []
    for e, s in zip(elements, shapes):
        axis = (e.centre[0], -e.centre[1])
        arc = curves.Arc(1.0, 0.0, 6 * max(e.height, 15)) if curved else None
        jobs.append((s.Solids()[0], arc, axis, shaping.profile(0.5, 0.3, 1.2), e.height))
    done = f11_bend._bend_all(jobs)
    failed = [e.number for e, d in zip(elements, done) if d is None]
    assert len(failed) <= len(elements) // 6, failed
    for e, (s, *_), d in zip(elements, jobs, done):
        if d is not None:
            assert d.isValid(), e.number
            assert 0.55 < volume_of(d) / volume_of(s) < 1.5, e.number
    print(shape, "curved" if curved else "straight", "failed:", failed)
