"""Shaping in the settings, on the screen and in the 3D generator, run for real; the STEP file is read back with CadQuery."""
import math
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from core import shaping
from core.catalogue import elements_of, frame_of, get_part
from core.frame_paving import flatten
from core.params import ParamError

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "generators" / "FramedArt" / "skills" / "framed-art-generator" / "scripts" / "build_model.py"
FRONT, MODEL = get_part("framed_art_front"), get_part("framed_art_model")
REPORT = re.compile(r"shapes: (\d+) elements, (\d+) with a smaller top, (\d+) with a smaller waist")
BASE = {"seed": "3", "paving_seed": "4", "map_seed": "5", "top_seed": "9", "curve_seed": "6", "shape_seed": "8", "shaping": "on"}
DEFAULTS = {"shaping": "off", "waist_level": 50, "waist_amount": 30, "shape_top": 120, "shape_randomness": 30, "shape_seed": 0}


def test_the_defaults_and_the_limits():
    p = MODEL.normalise({})
    assert {k: p[k] for k in DEFAULTS} == DEFAULTS
    for level in ("0", "100"):
        assert MODEL.normalise({"shaping": "on", "waist_level": level})["waist_level"] == int(level)
    for name, bad in (("waist_level", "101"), ("waist_amount", "61"), ("waist_amount", "4"), ("shape_top", "181"),
                      ("shape_top", "49"), ("shape_randomness", "101"), ("shape_seed", "1000000")):
        with pytest.raises(ParamError) as e:
            MODEL.normalise({"shaping": "on", name: bad})
        assert e.value.param == name
        assert MODEL.normalise({"shaping": "off", name: bad}) == p


def test_only_the_model_is_shaped_and_its_name_gets_the_seed_after_the_others():
    raw = {"seed": "1", "paving_seed": "2", "map_seed": "3", "curve_seed": "44", "shape_seed": "55"}
    off = MODEL.normalise(raw)
    assert MODEL.output_names(off) == ("Framed Art 300x200x50 seed 1-2-3-0.step",)
    assert not any(a.startswith(("--shap", "--waist")) for a in MODEL.invocation(off, Path("out")).args)
    on = MODEL.normalise({**raw, "shaping": "On", "waist_level": "0"})
    assert MODEL.output_names(on) == ("Framed Art 300x200x50 seed 1-2-3-0-55.step",)
    both = MODEL.normalise({**raw, "shaping": "on", "curving": "on"})
    assert MODEL.output_names(both) == ("Framed Art 300x200x50 seed 1-2-3-0-44-55.step",)
    args = MODEL.invocation(on, Path("out")).args
    assert args[args.index("--shaping") + 1] == "on" and args[args.index("--waist-level") + 1] == "0"
    assert FRONT.output_names(on) == ("Framed Art front 300x200 seed 1-2-3.svg",)
    assert not any(a.startswith(("--shap", "--waist")) for a in FRONT.invocation(on, Path("out")).args)


@pytest.fixture(scope="module")
def qapp():
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def test_the_settings_the_button_and_the_seed_on_screen(qapp):
    from app import settings
    from app.framed_art_tab import FramedArtTab

    tab = FramedArtTab()
    tab.form.set_open("Transformation", True)
    shown = lambda: [t for t in ("Waist", "Top size %", "Waist variation") if tab.form.line_visible(t)]
    assert shown() == [] and not tab.waists_button.isEnabled()
    tab.form.set_value("shaping", "On")
    assert shown() == ["Waist", "Top size %", "Waist variation"] and tab.waists_button.isEnabled() and tab.form.is_valid()
    tab.form.set_value("waist_level", "0")
    before = tab.form.raw()["shape_seed"]
    tab.waists_button.click()
    seed = tab.form.raw()["shape_seed"]
    assert seed != before and "shape_seed" not in settings.load_form("framed_art")
    assert settings.load_form("framed_art")["waist_level"] == "0"
    tab.reset_button.click()
    assert tab.form.raw()["shape_seed"] == seed and tab.form.params()["shaping"] == "off"


def test_the_window_keeps_its_smallest_size_with_the_new_button(qapp, tmp_path):
    from app.main_window import MainWindow
    from core.cache import Cache
    from core.jobs import JobService

    if qapp.platformName() == "offscreen":
        pytest.skip("needs real fonts")
    window = MainWindow(JobService(Cache(tmp_path / "cache")))
    tab = next(window.tabs.widget(i) for i in range(window.tabs.count()) if window.tabs.tabText(i) == "Framed Art")
    window.tabs.setCurrentWidget(tab)
    tab.form.set_value("shaping", "On")
    window.resize(930, 640)
    window.show()
    for _ in range(30):
        qapp.processEvents()
    try:
        assert (window.width(), window.height()) == (930, 640)
        buttons = (tab.tops_button, tab.curves_button, tab.waists_button, tab.colors_button)
        assert all(b.width() >= b.sizeHint().width() for b in buttons)
        assert all(a.geometry().right() < b.geometry().left() for a, b in zip(buttons, buttons[1:]))
    finally:
        window.close()


# ---------------------------------------------------------------- the generator, for real

cq = pytest.importorskip("cadquery")


class Built:
    def __init__(self, tmp_path, raw):
        self.params = MODEL.normalise({**BASE, **raw})
        folder = tmp_path / str(len(list(tmp_path.iterdir())))
        folder.mkdir()
        inv = MODEL.invocation(self.params, folder)
        r = subprocess.run([sys.executable, str(SCRIPT), *inv.args], capture_output=True, text=True, cwd=folder)
        assert r.returncode == 0 and r.stdout.strip().splitlines()[-1] == "OK", r.stdout + r.stderr
        self.log = r.stdout
        found = REPORT.search(r.stdout)
        self.report = tuple(int(v) for v in found.groups()) if found else None
        self.frame, self.elements = frame_of(self.params), elements_of(self.params)
        assembly = cq.Assembly.importStep(str(folder / inv.outputs[0]))
        self.parts = {name: item.shapes[0].moved(item.loc) for name, item in assembly.traverse() if item.shapes}

    def solid(self, e):
        solids = self.parts["Element %0*d" % (max(2, len(str(len(self.elements)))), e.number)].Solids()
        assert len(solids) == 1 and solids[0].isValid(), e.number
        return solids[0]

    def width(self, e, level):
        """The width (x) of the element in a slab at the share `level` of its height."""
        z = min(max(level * e.height, 0.2), e.height - 0.2)
        y = self.frame.backing_y - z
        slab = cq.Solid.makeBox(self.frame.width + 200, 0.4, self.frame.height + 200, cq.Vector(-100, y - 0.2, -100))
        return self.solid(e).intersect(slab).BoundingBox().xlen


def check(built, overlap=15.0):
    """Every element one valid solid on the backing; no two run into each other, none into a side of the frame."""
    solids = [(e, built.solid(e), built.solid(e).BoundingBox()) for e in built.elements]
    between = 0.0
    for i, (_, a, p) in enumerate(solids):
        assert p.ymax == pytest.approx(built.frame.backing_y, abs=0.05)
        for _, b, q in solids[i + 1:]:
            if all(getattr(p, k + "min") < getattr(q, k + "max") - 0.1 and getattr(q, k + "min") < getattr(p, k + "max") - 0.1
                   for k in "xyz"):
                between = max(between, a.intersect(b).Volume())
    sides = [s for name, part in built.parts.items() if name.startswith("Side") for s in part.Solids()]
    frame = max((solid.intersect(side).Volume() for _, solid, _ in solids for side in sides), default=0.0)
    print("overlap: between elements %.2f mm3, with the frame %.2f mm3; report %s" % (between, frame, built.report))
    assert between < overlap and frame < 3.0


def foot_area(built, e):
    faces = [f for f in built.solid(e).Faces()
             if abs(f.BoundingBox().ymin - built.frame.backing_y) < 1e-3 and abs(f.BoundingBox().ymax - built.frame.backing_y) < 1e-3]
    return sum(f.Area() for f in faces)


def area(pieces):
    poly = flatten(pieces, 300)
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(poly, poly[1:] + poly[:1]))) / 2


def test_the_waist_is_where_and_as_narrow_as_asked_and_the_foot_unchanged(tmp_path):
    built = Built(tmp_path, {"shape_randomness": "0", "cells": "12"})
    check(built)
    n, tops, waists = built.report
    assert n == len(built.elements) and waists <= 1 and "Shapes" not in built.log
    waisted = 0
    for e in built.elements:
        assert foot_area(built, e) == pytest.approx(area(e.pieces), rel=0.02), e.number
        poly = flatten(e.pieces, 100)
        full = max(x for x, _ in poly) - min(x for x, _ in poly)
        waisted += abs(built.width(e, 0.5) / full - 0.7) < 0.04
    assert waisted >= n - waists - 1


@pytest.mark.parametrize("level", ["0", "100"])
def test_the_extreme_levels_only_grow_or_only_narrow(tmp_path, level):
    built = Built(tmp_path, {"waist_level": level, "shape_randomness": "0", "cells": "16", "fit": "3", "shape_top": "140"})
    check(built)
    for e in built.elements:
        low, middle, top = (built.width(e, t) for t in (0.02, 0.5, 0.98))
        assert (low <= middle + 0.1 <= top + 0.2) if level == "0" else (low >= middle - 0.1 >= top - 0.2), (e.number, low, middle, top)


@pytest.mark.parametrize("raw", [{"curving": "on", "top_shape": "funnel", "cells": "12"},
                                 {"curving": "on", "waist_amount": "60", "top_shape": "tube cluster", "cells": "12"},
                                 {"top_shape": "follow map", "shape_top": "160", "cells": "16", "fit": "3"},
                                 {"cells": "4", "cell_randomness": "100", "seed": "4", "randomness": "90", "waist_amount": "50"},
                                 {"coverage": "75", "cells": "30", "shape_top": "180", "curving": "on"}],
                         ids=["curved funnel", "curved thin tubes", "follow map loose", "concave", "near the frame curved"])
def test_hard_cases_build_without_overlap(tmp_path, raw):
    built = Built(tmp_path, raw)
    check(built)
    n, tops, waists = built.report
    assert n == len(built.elements) and waists <= max(2, n // 4)


def test_elements_of_no_height_and_shaping_off(tmp_path):
    flat = Built(tmp_path, {"height_min": "0", "height_max": "0"})
    assert flat.report == (len(flat.elements), 0, 0)
    off = Built(tmp_path, {"shaping": "off", "cells": "8"})
    assert off.report is None
    for e in off.elements:
        assert off.solid(e).Volume() == pytest.approx(area(e.pieces) * e.height, rel=2e-3)
