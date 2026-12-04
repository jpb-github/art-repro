"""Curving in the 3D generator, run for real; the STEP file is read back with CadQuery."""
import math
import re
import subprocess
import sys
from pathlib import Path

import pytest

from core.catalogue import elements_of, frame_of, get_part
from core.frame_paving import flatten

cq = pytest.importorskip("cadquery")

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "generators" / "FramedArt" / "skills" / "framed-art-generator" / "scripts" / "build_model.py"
PART = get_part("framed_art_model")
REPORT = re.compile(r"curves: (\d+) elements, (\d+) curved less, (\d+) left straight")
BASE = {"seed": "3", "paving_seed": "4", "map_seed": "5", "top_seed": "9", "curve_seed": "6", "curving": "on"}
PAVINGS = {"default": {},
           "concave": {"cells": "4", "cell_randomness": "100", "seed": "4", "randomness": "90"},
           "geometric": {"cells": "30", "cell_outline": "geometric", "cell_randomness": "100", "cell_segments": "16", "paving_seed": "8"},
           "loose": {"cells": "16", "fit": "0", "cell_randomness": "100", "paving_seed": "2"}}


def volume_of(solid):
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps

    properties = GProp_GProps()
    BRepGProp.VolumeProperties_s(solid.wrapped, properties, 1e-5, True)
    return properties.Mass()


class Built:
    def __init__(self, tmp_path, raw):
        self.params = PART.normalise({**BASE, **raw})
        folder = tmp_path / str(len(list(tmp_path.iterdir())))
        folder.mkdir()
        inv = PART.invocation(self.params, folder)
        r = subprocess.run([sys.executable, str(SCRIPT), *inv.args], capture_output=True, text=True, cwd=folder)
        assert r.returncode == 0 and r.stdout.strip().splitlines()[-1] == "OK", r.stdout + r.stderr
        found = REPORT.search(r.stdout)
        self.report = tuple(int(v) for v in found.groups()) if found else None
        self.frame, self.elements = frame_of(self.params), elements_of(self.params)
        assembly = cq.Assembly.importStep(str(folder / inv.outputs[0]))
        self.parts = {name: item.shapes[0].moved(item.loc) for name, item in assembly.traverse() if item.shapes}

    def shape(self, e):
        return self.parts["Element %0*d" % (max(2, len(str(len(self.elements)))), e.number)]

    def solid(self, e):
        solids = self.shape(e).Solids()
        assert len(solids) == 1 and solids[0].isValid(), e.number
        return solids[0]

    def base_area(self, e):
        """The area of the element on the backing."""
        faces = [f for f in self.solid(e).Faces()
                 if abs(f.BoundingBox().ymin - self.frame.backing_y) < 1e-3 and abs(f.BoundingBox().ymax - self.frame.backing_y) < 1e-3]
        return sum(f.Area() for f in faces)

    def moved(self, e):
        """How far the highest part of the element is from where it was, across the frame: the larger side of its box."""
        b = self.solid(e).BoundingBox()
        poly = flatten(e.pieces, 100)
        xs = [p[0] for p in poly]
        zs = [self.frame.height - p[1] for p in poly]
        return max(min(xs) - b.xmin, b.xmax - max(xs), min(zs) - b.zmin, b.zmax - max(zs))


def area(pieces):
    poly = flatten(pieces, 300)
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(poly, poly[1:] + poly[:1]))) / 2


def overlaps(built):
    """The largest common volume of two elements, and of an element and a side of the frame."""
    solids = [(e, built.solid(e), built.solid(e).BoundingBox()) for e in built.elements]
    between = 0.0
    for i, (_, a, p) in enumerate(solids):
        for _, b, q in solids[i + 1:]:
            if all(getattr(p, k + "min") < getattr(q, k + "max") - 0.1 and getattr(q, k + "min") < getattr(p, k + "max") - 0.1
                   for k in "xyz"):
                between = max(between, a.intersect(b).Volume())
    sides = [s for name, part in built.parts.items() if name.startswith("Side") for s in part.Solids()]
    frame = max((solid.intersect(side).Volume() for _, solid, _ in solids for side in sides), default=0.0)
    return between, frame


def check(built, overlap=15.0):
    for e in built.elements:
        s = built.solid(e)
        b = s.BoundingBox()
        assert b.ymax == pytest.approx(built.frame.backing_y, abs=0.05), e.number           # stands on the backing, never behind
    between, frame = overlaps(built)
    print("overlap: between elements %.2f mm3, with the frame %.2f mm3; report %s" % (between, frame, built.report))
    assert between < overlap and frame < 3.0
    n, less, straight = built.report
    assert n == len(built.elements) and less + straight <= n


def test_curving_off_changes_nothing(tmp_path):
    off = Built(tmp_path, {"curving": "off"})
    assert off.report is None
    for e in off.elements:
        assert off.solid(e).Volume() == pytest.approx(area(e.pieces) * e.height, rel=2e-3) and off.moved(e) < 0.05


def test_a_slanted_top_bends_as_near_as_a_level_one():
    """Where a face rises and runs sideways at once, the bend needs finer pieces than the rise alone asks for."""
    sys.path.insert(0, str(SCRIPT.parent))
    import f11_bend

    from core import curves

    wide = cq.Workplane("XZ").polyline([(-15, 0), (15, 0), (15, 28), (-15, 18)]).close().extrude(20).val()
    wide = wide.moved(cq.Location(cq.Vector(0, 10, 0)))
    arc = curves.Arc(1.0, 0.0, 40.0)
    centre = wide.Center()
    expected = wide.Volume() * (1 - centre.x / arc.radius)
    bent = f11_bend._moved(wide, lambda x, y, z: arc.bend(x, y, z), arc.radius, 1.0).Solids()[0]
    assert bent.isValid() and volume_of(bent) == pytest.approx(expected, rel=0.004)


def test_a_solid_that_was_repositioned_bends_where_it_stands():
    sys.path.insert(0, str(SCRIPT.parent))
    import f11_bend

    from core import curves

    box = cq.Workplane("XY").box(10, 10, 20, centered=(True, True, False)).val().moved(cq.Location(cq.Vector(50, 0, 0)))
    arc = curves.Arc(1.0, 0.0, 40.0)
    bent = f11_bend.bend(box, arc, (50.0, 0.0))
    assert bent is not None and bent.BoundingBox().xmax > 59.0                # 5 more from its own place, and not left upright


@pytest.mark.parametrize("paving", PAVINGS)
def test_flat_tops_curve_on_every_paving(tmp_path, paving):
    built = Built(tmp_path, PAVINGS[paving])
    check(built)
    n, less, straight = built.report
    assert straight <= max(1, n // 4)
    # an arc tilts the top: its outer side rises above the height of the element
    tilted = [built.frame.backing_y - built.solid(e).BoundingBox().ymin - e.height for e in built.elements]
    assert sum(rise > 0.05 for rise in tilted) >= n - straight - max(1, n // 5), sorted(round(r, 2) for r in tilted)
    for e in built.elements:                                              # the base is where it was
        assert built.base_area(e) == pytest.approx(area(e.pieces), rel=0.02), e.number


@pytest.mark.parametrize("shape", ["oblique", "faceted", "rounded", "beveled", "funnel", "dish", "tube cluster", "follow map"])
def test_every_top_shape_bends_with_its_element(tmp_path, shape):
    straight_ones = Built(tmp_path, {"top_shape": shape, "curving": "off", "cells": "12"})
    built = Built(tmp_path, {"top_shape": shape, "cells": "12"})
    check(built)
    n, _, straight = built.report
    assert straight <= max(1, n // 4)
    kept = [volume_of(built.solid(e)) / volume_of(straight_ones.solid(e)) for e in built.elements]
    assert all(0.7 < k < 1.3 for k in kept), kept                          # bent, not rebuilt: about the same wood
    moved = [abs(built.solid(e).BoundingBox().ymin - straight_ones.solid(e).BoundingBox().ymin) > 0.05 or built.moved(e) > straight_ones.moved(e) + 0.05
             for e in built.elements]
    assert sum(moved) >= n - straight - max(1, n // 5), moved


def test_the_largest_curve_on_wide_low_elements_never_folds(tmp_path):
    built = Built(tmp_path, {"cells": "4", "height_min": "5", "height_max": "5", "curve_amount": "60", "curve_randomness": "100"})
    check(built)
    assert built.report[1] > 0


def test_elements_of_no_height_stay_faces(tmp_path):
    built = Built(tmp_path, {"height_min": "0", "height_max": "0"})
    assert all(not built.shape(e).Solids() for e in built.elements) and built.report == (len(built.elements), 0, 0)


def test_a_narrow_tall_element_curves_as_much_as_asked_and_another_seed_curves_otherwise(tmp_path):
    tall = {"cells": "60", "height_min": "30", "height_max": "30", "curve_amount": "15", "curve_randomness": "0"}
    built = Built(tmp_path, tall)
    check(built)
    reached = [built.moved(e) for e in built.elements]
    assert sorted(reached)[len(reached) // 2] > 2.0                    # 15 % of 30 mm is 4.5; the box shows most of it
    other = Built(tmp_path, {**tall, "curve_randomness": "80", "curve_seed": "7"})
    assert [round(volume_of(other.solid(e)), 2) for e in other.elements] != [round(volume_of(built.solid(e)), 2) for e in built.elements]
