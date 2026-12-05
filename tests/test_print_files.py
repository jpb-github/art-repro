"""The print generator, run for real; the STEP plates are read back."""
import csv
import subprocess
import sys
from pathlib import Path

import pytest

from core.catalogue import elements_of, get_part, paint_of
from core.printers import bed_of, note_of
from core.runner import check_outputs

cq = pytest.importorskip("cadquery")
np = pytest.importorskip("numpy")

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "generators" / "FramedArt" / "skills" / "framed-art-generator" / "scripts"
sys.path.insert(0, str(SCRIPTS))

from f15_engrave import DEPTH  # noqa: E402
from f16_plates import MOST, footprint  # noqa: E402

PART = get_part("framed_art_print")
BASE = {"seed": "3", "paving_seed": "4", "map_seed": "5", "cells": "14"}
SWATCH = '[["Sun <\\"/\\\\> & Co","#E0A020","matte"],["Deep Blue","#103080","matte"]]'


class Printed:
    def __init__(self, folder, raw):
        self.params = PART.normalise({**BASE, **raw})
        inv = PART.invocation(self.params, folder)
        r = subprocess.run([sys.executable, str(SCRIPTS / "build_print.py"), *inv.args], capture_output=True, text=True, cwd=folder)
        assert r.returncode == 0 and r.stdout.strip().splitlines()[-1] == "OK", r.stdout + r.stderr
        assert check_outputs(inv, folder, r.stdout) == ""
        self.log = r.stdout
        self.folder = folder / inv.outputs[0]
        with open(self.folder / "plates.csv", encoding="utf-8-sig", newline="") as f:
            self.rows = {int(row["element"]): row for row in csv.DictReader(f)}
        self.plates = {}
        for path in sorted(self.folder.glob("*.step")):
            assembly = cq.Assembly.importStep(str(path))
            objects = {}
            for name, item in assembly.traverse():
                if item.shapes:
                    solid = item.shapes[0].moved(item.loc)
                    points, triangles = solid.tessellate(0.05, 0.2)
                    color = item.color or item.parent.color
                    objects[int(name.split()[1])] = (np.array([(q.x, q.y, q.z) for q in points]), np.array(triangles),
                                                     tuple(round(c, 3) for c in color.toTuple()), solid)
            self.plates[path.name] = objects

    def check(self):
        bed, elements = bed_of(self.params), {e.number: e for e in elements_of(self.params)}
        assert sorted(self.rows) == sorted(elements)
        for name, objects in self.plates.items():
            area = 0
            assert sorted(objects) == sorted(n for n, row in self.rows.items() if row["plate"] == name)
            for number, (v, t, _, solid) in objects.items():
                assert solid.isValid() and len(solid.Solids()) == 1
                assert v[:, 2].min() == pytest.approx(0, abs=0.01)
                if self.params["curving"] == "off":                       # a bent element's top is tilted
                    assert v[:, 2].max() == pytest.approx(elements[number].height, abs=0.1)
                assert v[:, 0].min() >= 5 - 1e-3 and v[:, 0].max() <= bed.width - 5 + 1e-3
                assert v[:, 1].min() >= 5 - 1e-3 and v[:, 1].max() <= bed.depth - 5 + 1e-3
                area += footprint(v[:, :2], t)[0].sum()
            assert area <= MOST * bed.width * bed.depth * 1.02
            clouds = [o[0][:, :2] for o in objects.values()]
            for i, a in enumerate(clouds):
                for b in clouds[i + 1:]:
                    assert min(np.linalg.norm(b - p, axis=1).min() for p in a) >= 5 - 0.05


def test_plain_elements_on_p1s_plates(tmp_path):
    built = Printed(tmp_path, {})
    built.check()
    assert built.folder.name == "Framed Art print 300x200 seed 3-4-5-0 P1S"
    assert list(built.plates)[0] == "plate 1 of %d.step" % len(built.plates)
    engraved = [row for row in built.rows.values() if row["engraved"] == "yes"]
    assert len(engraved) >= 0.8 * len(built.rows)
    assert all(row["note"] for row in built.rows.values() if row["engraved"] == "no")
    assert note_of(built.log).startswith("Print files: %d elements on %d plate" % (len(built.rows), len(built.plates)))
    assert not list(tmp_path.glob("partial_*"))
    # the number is a pocket under the foot of the solid that was placed: its foot has faces at the floor of the pocket
    for objects in built.plates.values():
        for number, (_, _, _, solid) in objects.items():
            floors = [f for f in solid.Faces() if abs(f.BoundingBox().zmin - DEPTH) < 1e-3 and abs(f.BoundingBox().zmax - DEPTH) < 1e-3]
            assert bool(floors) == (built.rows[number]["engraved"] == "yes")


def test_colored_curved_and_waisted_elements_go_on_plates_of_one_color(tmp_path):
    raw = {"colors": "on", "color_count": "2", "swatch": 'a:b/"c"', "swatch_filaments": SWATCH, "color_by": "height",
           "curving": "on", "curve_seed": "6", "shaping": "on", "top_shape": "rounded", "printer": "anycubic kobra 3 max"}
    built = Printed(tmp_path, raw)
    built.check()
    assert paint_of(built.params) and "Kobra 3 Max" in built.folder.name
    for name, objects in built.plates.items():
        letter = name.split()[0]
        assert letter in "AB" and len({o[2] for o in objects.values()}) == 1
        assert all(built.rows[n]["letter"] == letter for n in objects)
    assert {name.split()[0] for name in built.plates} == {"A", "B"}
    assert sum(row["engraved"] == "yes" for row in built.rows.values()) >= 0.8 * len(built.rows)


def test_elements_that_fit_no_plate_are_listed_and_the_run_ends_well(tmp_path):
    built = Printed(tmp_path, {"printer": "custom", "bed_width": "50", "bed_depth": "50", "cells": "4", "width": "600",
                               "height": "400", "coverage": "75"})
    assert built.plates == {} and all(row["plate"] == "" and row["note"] for row in built.rows.values())
    assert "left out" in note_of(built.log)


def test_elements_without_height_are_listed(tmp_path):
    built = Printed(tmp_path, {"height_min": "0", "height_max": "0"})
    assert built.plates == {} and all(row["note"] == "no height" for row in built.rows.values())
