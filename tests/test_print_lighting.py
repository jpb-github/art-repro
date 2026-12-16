"""Print files for inside lighting: the number on the floor ring and the generator run for real, the plates read back."""
import csv
import subprocess
import sys
from pathlib import Path

import pytest

from core.catalogue import get_part
from core.runner import check_outputs

cq = pytest.importorskip("cadquery")
np = pytest.importorskip("numpy")

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "generators" / "FramedArt" / "skills" / "framed-art-generator" / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from f08_shapes import prism, volume_of, wire_of  # noqa: E402
from f15_engrave import DEPTH, NO_RING_ROOM, engrave_ring, ring_places  # noqa: E402
from f17_hollow import hollow  # noqa: E402
from test_engraving import area_of, square  # noqa: E402
from test_hollow import blob, flat  # noqa: E402

PART = get_part("framed_art_print")
BASE = {"seed": "3", "paving_seed": "4", "map_seed": "5", "cells": "14", "print_method": "inside lighting"}


def element_on(side, height, number=7):
    e = square(number, side, height, at=(0.0, 0.0))
    return e


def test_the_number_is_cut_into_the_floor_ring_only():
    solid, wire = flat(38, 25)
    done = hollow(solid, wire)
    e = element_on(38, 25, number=48)
    rects = ring_places(48, wire, done.hole, (0, 0), done.border)
    assert rects is not None
    cut, why = engrave_ring(done.shell, e, wire, done.hole, done.border)
    assert why == "" and cut.isValid() and len(cut.Solids()) == 1
    assert volume_of(done.shell) - volume_of(cut) == pytest.approx(area_of(rects) * DEPTH, rel=0.03)
    for x0, y0, x1, y1 in rects:                                                     # on the ring: outside the opening, inside the outline
        assert max(abs(x0), abs(x1), abs(y0), abs(y1)) <= 19 - 0.4
        assert not (abs(x0) < 14 and abs(x1) < 14 and abs(y0) < 14 and abs(y1) < 14)
    bottom = cut.BoundingBox()
    assert bottom.zmin == pytest.approx(0) and bottom.zmax == pytest.approx(25)


def test_a_ring_too_narrow_for_digits_of_3_mm_leaves_the_number_out():
    wire = wire_of(blob(20))                                    # a ring of the same width all round (a square's corners are wider)
    solid = prism(wire, 25)
    done = hollow(solid, wire, border=3.0)
    cut, why = engrave_ring(done.shell, element_on(38, 25, number=148), wire, done.hole, done.border)
    assert why == NO_RING_ROOM and cut is done.shell


class Lit:
    def __init__(self, folder, raw):
        self.params = PART.normalise({**BASE, **raw})
        inv = PART.invocation(self.params, folder)
        self.run = subprocess.run([sys.executable, str(SCRIPTS / "build_print.py"), *inv.args], capture_output=True, text=True, cwd=folder)
        if self.run.returncode:
            return
        assert self.run.stdout.strip().splitlines()[-1] == "OK", self.run.stdout + self.run.stderr
        assert check_outputs(inv, folder, self.run.stdout) == ""
        self.folder = folder / inv.outputs[0]
        with open(self.folder / "plates.csv", encoding="utf-8-sig", newline="") as f:
            self.rows = {int(row["element"]): row for row in csv.DictReader(f)}
        self.plates = {}
        for path in sorted(self.folder.glob("*.step")):
            assembly = cq.Assembly.importStep(str(path))
            self.plates[path.name] = {name: item.shapes[0].moved(item.loc) for name, item in assembly.traverse() if item.shapes}


def test_flat_elements_come_as_a_shell_and_a_support_on_each_plate(tmp_path):
    lit = Lit(tmp_path, {})
    assert lit.folder.name == "Framed Art print 300x200 seed 3-4-5-0 P1S inside lighting"
    assert list(lit.rows[min(lit.rows)]).count("method") == 1 and lit.plates
    printed = 0
    for name, objects in lit.plates.items():
        shells = {n: s for n, s in objects.items() if not n.endswith("support")}
        for n, shell in shells.items():
            held = objects[n + " support"]
            assert shell.isValid() and held.isValid() and len(shell.Solids()) == 1 and len(held.Solids()) == 1
            assert volume_of(shell) > 0 and volume_of(held) > 0                      # not turned inside out by the STEP file
            assert shell.distance(held) > 0.1
            assert sum(volume_of(x) for x in shell.intersect(held).Solids()) < 0.01
            box, inner = shell.BoundingBox(), held.BoundingBox()
            assert box.zmin == pytest.approx(0, abs=0.01) and inner.zmax < box.zmax - 1.0
            assert inner.xmin > box.xmin and inner.xmax < box.xmax and inner.ymin > box.ymin and inner.ymax < box.ymax
            assert box.xmin >= 5 - 1e-3 and box.ymin >= 5 - 1e-3 and box.xmax <= 256 - 5 + 1e-3 and box.ymax <= 256 - 5 + 1e-3
            row = lit.rows[int(n.split()[1])]
            assert row["plate"] == name and row["method"] == "inside lighting" and float(row["thinnest wall mm"]) >= 1.0
            printed += 1
    assert printed >= 10 and printed == sum(1 for r in lit.rows.values() if r["plate"])
    assert sum(1 for r in lit.rows.values() if r["engraved"] == "yes") >= printed - 2
    assert "left out" in lit.run.stdout


def test_a_funnel_top_is_left_out_and_listed(tmp_path):
    lit = Lit(tmp_path, {"top_shape": "funnel"})
    assert not lit.plates
    assert all(r["plate"] == "" and "funnel" in r["note"] for r in lit.rows.values())


def test_curving_and_shaping_are_refused(tmp_path):
    for raw in ({"curving": "on"}, {"shaping": "on"}):
        lit = Lit(tmp_path, raw)
        assert lit.run.returncode == 1 and "FAILED" in lit.run.stdout and "straight" in lit.run.stdout
