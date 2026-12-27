import math
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import cadquery as cq
import pytest
from PySide6.QtWidgets import QApplication

from app.framed_art_tab import FramedArtTab
from core.catalogue import contour_of, get_part, paving_of
from core.frame_contour import ContourError, full_contour
from core.frame_paving import plan_paving
from tests.test_frame_paving import area, inside, nearest_gaps, polygon, simple

OPENING = (18, 18, 282, 182)


def paving(c=None, **changes):
    c = c or rectangle()
    width, height = c.points[2][0] + c.points[0][0], c.points[2][1] + c.points[0][1]
    return plan_paving(contour_beziers=c.beziers, contour_area=c.area, opening=(18, 18, width - 18, height - 18), full=True,
                       **{**dict(cells=25, segments=6, randomness=40, outline="smooth", fit=-1, rotation=15, seed=1), **changes})


def check_inside(result, c, slack=1e-6):
    (x0, y0), (x1, y1) = c.points[0], c.points[2]
    for cell in result.cells:
        poly = polygon(cell)
        assert simple(poly)
        assert cell.area == pytest.approx(area(polygon(cell, 200)), rel=2e-3)
        xs, ys = zip(*poly)
        assert min(xs) >= x0 - slack and max(xs) <= x1 + slack and min(ys) >= y0 - slack and max(ys) <= y1 + slack


def sides_reached(cell, c, within):
    (x0, y0), (x1, y1) = c.points[0], c.points[2]
    xs, ys = zip(*polygon(cell))
    return [min(xs) - x0 <= within, min(ys) - y0 <= within, x1 - max(xs) <= within, y1 - max(ys) <= within]


def samples(c, n=40):
    (x0, y0), (x1, y1) = c.points[0], c.points[2]
    return [(x0 + (i + 0.37) * (x1 - x0) / n, y0 + (j + 0.41) * (y1 - y0) / n) for i in range(n) for j in range(n)]


def rectangle(clearance=1.0, width=300, height=200):
    return full_contour(width=width, height=height, opening_w=width - 36, opening_h=height - 36, clearance=clearance)


def test_the_contour_is_the_opening_less_the_clearance():
    c = rectangle()
    assert c.points == ((19, 19), (281, 19), (281, 181), (19, 181))
    assert c.area == 262 * 162 and c.coverage == pytest.approx(100 * 262 * 162 / (264 * 164)) and not c.reduced


@pytest.mark.parametrize("clearance, param", [(1.0, "border"), (20.0, "fit")])
def test_an_opening_without_room_is_refused(clearance, param):
    with pytest.raises(ContourError) as e:
        full_contour(width=38, height=200, opening_w=2, opening_h=164, clearance=clearance)
    assert e.value.param == param


# ---- fitted cells ----

@pytest.mark.parametrize("cells", [4, 25, 80, 200])
@pytest.mark.parametrize("randomness", [0, 100])
def test_geometric_cells_tile_the_whole_rectangle(cells, randomness):
    c = rectangle()
    for seed in (1, 2, 3):
        r = paving(c, outline="geometric", cells=cells, randomness=randomness, seed=seed)
        check_inside(r, c)
        assert sum(x.area for x in r.cells) == pytest.approx(c.area, rel=1e-6)      # no gap, no overlap
        assert 0.7 * cells <= len(r.cells) <= 1.3 * cells
        assert min(x.area for x in r.cells) > 0.15 * r.target_area                  # no slivers
        for corner in c.points:                                                     # followed exactly
            assert any(math.dist(corner, p[0]) < 1e-9 for x in r.cells for p in x.pieces)


@pytest.mark.parametrize("cells", [4, 25, 80, 200])
@pytest.mark.parametrize("randomness", [0, 40, 100])
def test_smooth_cells_touch_the_sides_without_passing_them(cells, randomness):
    c = rectangle()
    for seed in (1, 2, 3):
        r = paving(c, cells=cells, randomness=randomness, seed=seed)
        check_inside(r, c)
        polys = [polygon(x) for x in r.cells]
        counts = [sum(inside(p, q) for q in polys) for p in samples(c)]
        assert max(counts) == 1
        assert counts.count(1) >= 0.93 * len(counts)                                # only the notches are free
        for k in range(4):
            assert sum(sides_reached(x, c, 1e-6)[k] for x in r.cells) >= 1
        assert sum(x.area for x in r.cells) < c.area                                # not squished into the corners


@pytest.mark.parametrize("width, height", [(3000, 50), (50, 50), (50, 3000), (3000, 2000)])
@pytest.mark.parametrize("outline", ["smooth", "geometric"])
def test_unusual_frames_with_fitted_cells(width, height, outline):
    c = rectangle(width=width, height=height)
    for cells in (4, 25):
        r = paving(c, outline=outline, cells=cells)
        assert r.cells
        check_inside(r, c)
        if outline == "geometric":
            assert sum(x.area for x in r.cells) == pytest.approx(c.area, rel=1e-6)


# ---- loose cells ----

@pytest.mark.parametrize("fit", [0, 3])
@pytest.mark.parametrize("outline", ["smooth", "geometric"])
def test_loose_cells_stay_inside_and_shrink_by_at_most_30_percent_of_their_area(fit, outline):
    c = rectangle(clearance=fit)
    for seed in (1, 2):
        r = paving(c, fit=fit, outline=outline, cells=40, seed=seed, randomness=0)     # all of the target area
        check_inside(r, c, 0.03)                                # the curve against the polygon that placed it
        nearest_gaps(r, fit)                                    # asserts that none overlap
        shares = [x.area / r.target_area for x in r.cells]
        assert min(shares) >= 0.7 - 1e-6 and max(shares) <= 1 + 1e-6
        assert any(s < 0.95 for s in shares)                    # some were shrunk to fit
        assert sum(s > 0.95 for s in shares) > len(shares) / 2  # most keep their size
        assert len(r.cells) >= 20


@pytest.mark.parametrize("width, height, fit", [(3000, 50, 1), (50, 50, 5), (100, 100, 20), (300, 200, 20)])
def test_unusual_frames_with_loose_cells(width, height, fit):
    c = rectangle(clearance=fit, width=width, height=height) if min(width, height) - 36 > 2 * fit else None
    if c is None:
        return                                                   # no room: refused by the contour
    r = paving(c, fit=fit)
    check_inside(r, c, 0.03)


# ---- the option ----

PART = get_part("framed_art_front")
GENERATORS = Path(__file__).resolve().parents[1] / "generators"


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_off_by_default_and_then_nothing_changes(tmp_path):
    p = PART.normalise({"seed": "3"})
    assert p["full_coverage"] == "off"
    assert "--full-coverage" not in PART.invocation(p, tmp_path).args
    assert PART.output_names(p)[0] == "Framed Art front 300x200 seed 3-0-0.svg"


def test_on_the_contour_is_the_rectangle_and_the_names_say_so(tmp_path):
    p = PART.normalise({"full_coverage": "on", "seed": "3"})
    assert contour_of(p).points[0] == (19, 19)
    assert contour_of(PART.normalise({"full_coverage": "on", "fit": "3"})).points[0] == (21, 21)
    assert "--full-coverage" in PART.invocation(p, tmp_path).args
    assert PART.output_names(p)[0] == "Framed Art front 300x200 seed full-0-0.svg"
    assert sum(x.area for x in paving_of(PART.normalise({"full_coverage": "on", "cell_outline": "geometric"})).cells) == \
        pytest.approx(262 * 162)


def test_on_screen_the_contour_settings_hide_and_the_cells_are_placed_again(qapp):
    tab = FramedArtTab()
    tab.place_paving()
    tab.form.set_value("full_coverage", "on")
    assert "press Draw paving" in tab.summary_label.text()
    tab.place_paving()
    tab.paving_job.wait()
    assert "Contour: full coverage, covers" in tab.summary_label.text()
    tab.form.set_value("full_coverage", "off")
    assert "Contour: seed" in tab.summary_label.text()
    tab.shutdown()


@pytest.mark.parametrize("key", ["framed_art_front", "framed_art_model"])
@pytest.mark.parametrize("fit", ["-1", "1"])
def test_the_generator_makes_the_same_cells(key, fit, tmp_path):
    part = get_part(key)
    p = part.normalise({"full_coverage": "on", "cells": "12", "fit": fit, "paving_seed": "2"})
    call = part.invocation(p, tmp_path)
    done = subprocess.run([sys.executable, str(GENERATORS / call.script), *call.args], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
    out = tmp_path / call.outputs[0]
    if key == "framed_art_model":
        assert sum(1 for name in cq.Assembly.importStep(str(out)).objects if name.startswith("Element")) == len(paving_of(p).cells)
    else:
        numbers = [t.text for t in ET.parse(out).iter("{http://www.w3.org/2000/svg}text")]
        assert len(numbers) == len(paving_of(p).cells)
