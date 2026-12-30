"""Print files for inside lighting: the number raised on the support plate and the generator run for real, the plates read back."""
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

from f08_shapes import volume_of  # noqa: E402
from f15_engrave import NO_PLATE_ROOM, RAISED, plate_places, plate_text  # noqa: E402
from f17_hollow import hollow, inset  # noqa: E402
from f18_support import support  # noqa: E402
from test_hollow import flat  # noqa: E402

PART = get_part("framed_art_print")
BASE = {"seed": "3", "paving_seed": "4", "map_seed": "5", "cells": "14", "print_method": "inside lighting"}


def test_the_number_is_raised_on_the_support_plate_only():
    solid, wire = flat(38, 25)
    done = hollow(solid, wire)
    plain = support(done)
    for number in (8, 48, 100):                                                # closed digits: nothing comes loose
        numbered = support(done, number=number)
        held = numbered.support
        assert numbered.engraving == "" and held.isValid() and len(held.Solids()) == 1
        assert 1 < numbered.volume - plain.volume < 60
        box, ref = held.BoundingBox(), plain.support.BoundingBox()
        assert (box.xmin, box.xmax, box.ymin, box.ymax, box.zmax) == pytest.approx((ref.xmin, ref.xmax, ref.ymin, ref.ymax, ref.zmax))
        assert numbered.tips == plain.tips and held.distance(done.shell) > 0.1
    assert plate_places(48, inset(done.hole, 1.0), [])[0].BoundingBox().zmax == pytest.approx(RAISED)


def test_the_number_reads_from_above():
    solids, wide, tall = plate_text(7, 8.0, 0)
    digit = max(solids, key=lambda x: x.BoundingBox().ylen)
    box = digit.BoundingBox()
    half = lambda y: cq.Solid.makeBox(box.xlen, box.ylen / 2, 2, cq.Vector(box.xmin, y, -1))
    low, top = digit.intersect(half(box.ymin)), digit.intersect(half(box.ymin + box.ylen / 2))
    assert top.Volume() > low.Volume()                                         # the stroke of a 7 is at the top
    assert low.Center().x < top.Center().x                                     # its stem leans to the left below: not mirrored
    assert min(x.BoundingBox().ymin for x in solids) == pytest.approx(-tall / 2)          # the bar under it


def test_a_plate_without_room_keeps_the_number_out_and_still_builds():
    solid, wire = flat(14, 20)
    done = hollow(solid, wire, border=4.5)
    held = support(done, number=148)
    assert held.engraving == NO_PLATE_ROOM and held.support.isValid()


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
