"""The paving methods beside the rings."""
import hashlib
import json
import math
import os
import random

import cadquery as cq
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.framed_art_tab import FramedArtTab  # noqa: E402
from core.catalogue import get_part, paving_of  # noqa: E402
from core.elements import number_elements  # noqa: E402
from core.frame_paving import METHODS, PavingError, PavingStopped, _Region, _centroid, _layout, flatten, several_places, spiral_places  # noqa: E402
from core.params import ParamError  # noqa: E402
from tests.test_frame_paving import check_cells, contour, inside, nearest_gaps, paving, polygon  # noqa: E402
from tests.test_framed_art_parts import run  # noqa: E402
from tests.test_framed_art_tab import drawn, place  # noqa: E402
from tests.test_full_coverage import check_inside, paving as full_paving, rectangle  # noqa: E402

FRONT, MODEL = get_part("framed_art_front"), get_part("framed_art_model")
WIRING, PRINT = get_part("framed_art_wiring"), get_part("framed_art_print")


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def shown(tab, name):
    """Whether the field is on the form (its group must be open)."""
    return tab.form.widget(name).isVisibleTo(tab.form)


def digest(result):
    text = repr([[[(round(x, 6), round(y, 6)) for x, y in p] for p in c.pieces] for c in result.cells])
    return hashlib.sha256(text.encode()).hexdigest()[:16]


# recorded before the methods were added: rings must keep giving these cells
@pytest.mark.parametrize("make, changes, wanted", [
    (paving, {}, "8edab73d37cd54d5"),
    (paving, {"outline": "geometric", "cells": 60, "seed": 3}, "c3640cc71c7310f2"),
    (paving, {"fit": 2, "cells": 20, "seed": 2}, "384f138dbd57c363"),
    (full_paving, {}, "e9d76e8474b46d01"),
    (full_paving, {"fit": 1, "cells": 20, "seed": 4}, "0399bebc38554d2a")])
def test_rings_give_the_cells_they_always_gave(make, changes, wanted):
    assert digest(make(**changes)) == wanted == digest(make(**changes, method="rings"))


def test_an_unknown_method_is_refused():
    with pytest.raises(PavingError) as e:
        paving(method="hexagons")
    assert e.value.param == "paving_method"


# ---- spiral ----

def test_the_spiral_places_have_about_one_cell_area_each():
    target = 400.0
    places = spiral_places((10, 20), target, 150, 0, random.Random(3))
    assert places[0] == (0, 10, 20) and [n for n, _, _ in places] == list(range(len(places)))
    for radius in (40, 90, 150):
        within = sum(1 for _, x, y in places if math.dist((x, y), (10, 20)) <= radius)
        assert within == pytest.approx(math.pi * radius ** 2 / target, rel=0.05)
    assert max(math.dist((x, y), (10, 20)) for _, x, y in places) >= 150
    turns = {round(math.degrees(math.atan2(b[2] - 20, b[1] - 10) - math.atan2(a[2] - 20, a[1] - 10)) % 360, 3)
             for a, b in zip(places[1:], places[2:])}
    assert turns in ({137.508}, {222.492})                      # the golden angle, one way or the other


@pytest.mark.parametrize("changes", [{}, {"outline": "geometric", "randomness": 100, "cells": 80},
                                     {"fit": 0, "cells": 20}, {"fit": 3, "cells": 20}])
def test_spiral_cells_do_not_overlap(changes):
    c = contour()
    r = paving(c, method="spiral", **changes)
    check_cells(r, c)
    assert r.cells and digest(r) != digest(paving(c, **changes))
    if changes.get("fit", -1) >= 0:
        nearest_gaps(r, changes["fit"])                       # asserts that none overlap
    else:
        assert 0.7 * r.asked <= len(r.cells) <= 1.3 * r.asked
        assert sum(x.area for x in r.cells) <= 1.6 * c.area


def test_spiral_cells_tile_the_rectangle_of_full_coverage():
    c = rectangle()
    r = full_paving(c, method="spiral", outline="geometric", cells=40)
    check_inside(r, c)
    assert sum(x.area for x in r.cells) == pytest.approx(c.area, rel=1e-6)


# ---- spiral growth ----

@pytest.mark.parametrize("make, changes, wanted", [(paving, {}, "232c104098d2f7d9"), (full_paving, {}, "95c6c45dac709fe7"),
                                                   (paving, {"fit": 2, "cells": 20}, "13913540f28a6473")])
def test_no_growth_gives_the_even_spiral(make, changes, wanted):
    assert digest(make(**changes, method="spiral", spiral_growth=0)) == wanted


def test_the_places_of_a_growing_spiral_thin_out():
    start, growth, extent = 100.0, 2.0, 150.0
    places = spiral_places((0, 0), start, 150, 0, random.Random(3), growth=growth, extent=extent)
    assert places[0] == (0, 0, 0)
    for radius in (50, 100, 150):
        u = 1 + growth * radius / extent
        wanted = 2 * math.pi * extent ** 2 / (start * growth ** 2) * (math.log(u) + 1 / u - 1)
        assert sum(1 for _, x, y in places if math.hypot(x, y) <= radius) == pytest.approx(wanted, rel=0.05, abs=2)


def widths(result, centre):
    """Mean width (root of the area) of the fifth of the cells nearest to the centre, and of the farthest fifth."""
    def away(cell):
        poly = polygon(cell)
        return math.dist(centre, (sum(x for x, _ in poly) / len(poly), sum(y for _, y in poly) / len(poly)))
    cells = sorted(result.cells, key=away)
    n = len(cells) // 5
    return (sum(math.sqrt(c.area) for c in cells[:n]) / n, sum(math.sqrt(c.area) for c in cells[-n:]) / n)


@pytest.mark.parametrize("changes", [{}, {"outline": "geometric", "randomness": 100}, {"fit": 0}, {"fit": 3}])
def test_growing_spiral_cells_are_larger_outwards_and_do_not_overlap(changes):
    c = contour()
    r = paving(c, method="spiral", spiral_growth=200, cells=80, **changes)
    check_cells(r, c)
    inner, outer = widths(r, (150, 100))
    assert outer > 1.5 * inner
    if changes.get("fit", -1) >= 0:
        nearest_gaps(r, changes["fit"])                       # asserts that none overlap
    else:
        assert 0.75 * r.asked <= len(r.cells) <= 1.25 * r.asked      # still about the asked number


@pytest.mark.parametrize("cells", [8, 40, 200])
def test_growing_spiral_cells_tile_the_rectangle_of_full_coverage(cells):
    c = rectangle()
    r = full_paving(c, method="spiral", spiral_growth=300, outline="geometric", cells=cells)
    check_inside(r, c)
    assert sum(x.area for x in r.cells) == pytest.approx(c.area, rel=1e-6)
    assert 0.7 * cells <= len(r.cells) <= 1.3 * cells


def test_the_growth_is_a_setting_of_the_spiral_only(qapp, tmp_path):
    rings, spiral = FRONT.normalise({"spiral_growth": "250"}), FRONT.normalise({"paving_method": "spiral", "spiral_growth": "250"})
    assert rings["spiral_growth"] == 100 and spiral["spiral_growth"] == 250
    assert "--spiral-growth" not in FRONT.invocation(rings, "out").args
    args = FRONT.invocation(spiral, "out").args
    assert args[args.index("--spiral-growth") + 1] == "250"
    with pytest.raises(ParamError):
        FRONT.normalise({"paving_method": "spiral", "spiral_growth": "301"})
    inv = FRONT.invocation(spiral, tmp_path)
    r = run("build_front_view.py", inv.args, tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    text = (tmp_path / inv.outputs[0]).read_text(encoding="utf-8")
    cells = paving_of(spiral).cells
    assert "%.4f,%.4f" % cells[-1].pieces[0][0] in text
    tab = FramedArtTab()
    tab.form.set_open("Shapes", True)
    assert not shown(tab, "spiral_growth")
    tab.form.set_value("paving_method", "Spiral")
    assert shown(tab, "spiral_growth")
    place(tab, cells="8")
    tab.form.set_value("spiral_growth", "20")
    assert tab.view.cells() == ()


# ---- several seeds ----

def seeded(count=3, randomness=0, seed=4, c=None):
    c = c or contour()
    region = _Region(c.beziers, (18, 18, 282, 182))
    spacing = math.sqrt(3 * c.area / 60 / math.pi)
    places, homes = several_places(region.outline, region.box, count, spacing, 15, randomness, random.Random(seed))
    return c, spacing, places, homes


def test_the_seeds_are_apart_inside_the_contour_and_near_places_are_skipped():
    c, spacing, places, homes = seeded(count=4)
    seeds = [(x, y) for k, x, y in places if k == 0]
    assert len(seeds) == 4 and places[:4] == [(0, *s) for s in seeds] and len(homes) == len(places)
    assert set(homes) == set(seeds) and homes[:4] == seeds
    outline = flatten(c.beziers, 40)
    assert all(inside(s, outline) for s in seeds)
    assert min(math.dist(s, p) for s in seeds for p in outline) >= spacing      # not at the edge: a cluster has room
    assert min(math.dist(a, b) for i, a in enumerate(seeds) for b in seeds[i + 1:]) >= spacing
    near = min(math.dist(a[1:], b[1:]) for i, a in enumerate(places) for b in places[i + 1:])
    assert near >= 0.8 * spacing - 1e-9
    assert [k for k, _, _ in places] == sorted(k for k, _, _ in places)          # in turns, round by round
    assert seeded(count=4) == seeded(count=4) != seeded(count=4, seed=5)


@pytest.mark.parametrize("cells", [25, 80, 200])
@pytest.mark.parametrize("seeds", [2, 3, 12])
def test_several_seeds_give_about_the_asked_number(cells, seeds):
    c = contour()
    r = paving(c, method="several seeds", seed_count=seeds, cells=cells, outline="geometric")
    check_cells(r, c)
    assert 0.75 * cells <= len(r.cells) <= 1.25 * cells
    assert sum(x.area for x in r.cells) <= 1.6 * c.area


@pytest.mark.parametrize("changes", [{"randomness": 100}, {"fit": 0, "cells": 40}, {"fit": 3, "cells": 40},
                                     {"fit": 0, "seed_count": 8, "cells": 60, "randomness": 100}])
def test_several_seeds_cells_do_not_overlap(changes):
    c = contour()
    r = paving(c, method="several seeds", **changes)
    check_cells(r, c)
    assert r.cells and digest(r) != digest(paving(c, **{k: v for k, v in changes.items() if k != "seed_count"}))
    if "fit" in changes:
        nearest_gaps(r, changes["fit"])                       # asserts that none overlap
        assert len(r.cells) >= 0.5 * r.asked


def test_loose_cells_start_a_cluster_at_every_seed():
    c = contour()
    region = _Region(c.beziers, (18, 18, 282, 182))
    homes = set(_layout(region, c.area / 40, "several seeds", 15, 0.4, random.Random(1), 0.0, 3)[3])
    r = paving(c, method="several seeds", cells=40, fit=0)
    centres = [_centroid(polygon(x)) for x in r.cells]
    assert len(homes) == 3
    for seed in homes:                                        # not one first cell near the middle: one at each seed
        assert min(math.dist(seed, p) for p in centres) < 0.5


def test_several_seeds_tile_the_rectangle_of_full_coverage():
    c = rectangle()
    r = full_paving(c, method="several seeds", outline="geometric", cells=60)
    check_inside(r, c)
    assert sum(x.area for x in r.cells) == pytest.approx(c.area, rel=1e-6)
    assert 0.75 * 60 <= len(r.cells) <= 1.25 * 60
    loose = full_paving(c, method="several seeds", fit=1, cells=30)
    check_inside(loose, c)
    nearest_gaps(loose, 1)


@pytest.mark.parametrize("fit", [-1, 0])
def test_more_seeds_than_cells_and_a_narrow_frame(fit):
    c = contour(width=600, height=80, opening_w=564, opening_h=44)
    for cells in (4, 12):                                     # 4 are too big for the opening, as with rings
        r = paving(c, opening=(18, 18, 582, 62), method="several seeds", seed_count=12, cells=cells, fit=fit)
        # a curved loose cell is kept by a polygon within 0.025 mm of it, as with rings
        check_cells(r, c, (18 - 0.025, 18 - 0.025, 582 + 0.025, 62 + 0.025))
    assert r.cells


def test_the_seed_count_is_a_setting_of_several_seeds_only(qapp, tmp_path):
    rings = FRONT.normalise({"seed_count": "7"})
    several = FRONT.normalise({"seed": "1", "paving_method": "Several Seeds", "seed_count": "7", "rotation": "3", "cells": "20"})
    assert rings["seed_count"] == 3 and several["seed_count"] == 7 and several["rotation"] == 3
    assert "--seed-count" not in FRONT.invocation(rings, "out").args
    args = FRONT.invocation(several, "out").args
    assert args[args.index("--seed-count") + 1] == "7" and "--spiral-growth" not in args
    assert FRONT.output_names(several) == ("Framed Art front 300x200 seed 1-0-0 several seeds.svg",)
    for bad in ("1", "13"):
        with pytest.raises(ParamError):
            FRONT.normalise({"paving_method": "several seeds", "seed_count": bad})
    inv = FRONT.invocation(several, tmp_path)
    r = run("build_front_view.py", inv.args, tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    text = (tmp_path / inv.outputs[0]).read_text(encoding="utf-8")
    assert "%.4f,%.4f" % paving_of(several).cells[-1].pieces[0][0] in text
    tab = FramedArtTab()
    tab.form.set_open("Shapes", True)
    assert not shown(tab, "seed_count")
    tab.form.set_value("paving_method", "Several Seeds")
    assert shown(tab, "seed_count") and shown(tab, "rotation") and not shown(tab, "spiral_growth")
    place(tab, cells="8")
    tab.form.set_value("seed_count", "4")
    assert tab.view.cells() == ()


# ---- the setting ----

def test_the_method_is_on_the_command_line_and_in_the_names_only_when_not_rings():
    plain, spiral = FRONT.normalise({"seed": "1"}), FRONT.normalise({"seed": "1", "paving_method": "Spiral", "rotation": "3"})
    assert plain["paving_method"] == "rings" and spiral["paving_method"] == "spiral"
    assert spiral["rotation"] == 15                             # it takes no part
    for part in (FRONT, MODEL, WIRING, PRINT):
        a, b = part.invocation(plain, "out").args, part.invocation(spiral, "out").args
        assert "--paving-method" not in a and b[b.index("--paving-method") + 1] == "spiral"
        assert all("spiral" not in n and "rings" not in n for n in part.output_names(plain))
        assert all("1-0-0" in n and " spiral" in n for n in part.output_names(spiral))
    assert FRONT.output_names(plain) == ("Framed Art front 300x200 seed 1-0-0.svg",)
    assert FRONT.output_names(spiral) == ("Framed Art front 300x200 seed 1-0-0 spiral.svg",)


def test_the_generator_makes_the_spiral_of_the_screen(tmp_path):
    p = FRONT.normalise({"seed": "77", "paving_seed": "5", "cells": "12", "cell_outline": "geometric", "paving_method": "spiral"})
    inv = FRONT.invocation(p, tmp_path)
    r = run("build_front_view.py", inv.args, tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    text = (tmp_path / inv.outputs[0]).read_text(encoding="utf-8")
    cells = paving_of(p).cells
    assert text.count("<path ") == 1 + len(cells) and "%.4f,%.4f" % cells[-1].pieces[0][0] in text


def test_a_change_of_method_hides_the_cells_and_rotation_goes_with_rings(qapp):
    tab = FramedArtTab()
    tab.form.set_value("seed", 1)
    place(tab, cells="8")
    cells = tab.view.cells()
    tab.form.set_open("Shapes", True)
    assert shown(tab, "rotation")
    tab.form.set_value("paving_method", "Spiral")
    assert tab.view.cells() == ()
    assert not shown(tab, "rotation") and shown(tab, "paving_seed")
    r = place(tab, cells="8")
    assert tab.view.cells() == drawn(r.cells) and tab.view.cells() != cells
    tab.form.set_value("paving_method", "Rings")
    assert tab.view.cells() == () or tab.view.cells() == cells
    assert shown(tab, "rotation")

# ---- splitting ----

def split(c=None, **changes):
    return paving(c, method="splitting", **changes)


def same_kind(result):
    return all(len({len(p) for p in cell.pieces}) == 1 for cell in result.cells)


def roundness(cell):
    """4 pi area / perimeter2: 1 for a circle, 0.785 a square, 0.43 a strip of 1 by 5."""
    poly = polygon(cell)
    return 4 * math.pi * cell.area / sum(math.dist(a, b) for a, b in zip(poly, poly[1:] + poly[:1])) ** 2


def check_tiling(result, c, seed=0):
    """Points of the contour are in exactly one cell, points outside in none."""
    rng = random.Random(seed)
    outline = flatten(c.beziers, 40)
    polys = [polygon(x, 40) for x in result.cells]
    wrong = 0
    for _ in range(1500):
        p = (rng.uniform(18, 282), rng.uniform(18, 182))
        wrong += sum(inside(p, q) for q in polys) != inside(p, outline)
    assert wrong <= 1                                          # a point on a flattened line


@pytest.mark.parametrize("cells", [4, 25, 80, 200])
@pytest.mark.parametrize("outline, randomness", [("smooth", 40), ("smooth", 100), ("geometric", 0), ("geometric", 100)])
def test_splitting_gives_exactly_the_asked_cells_and_fills_the_contour(cells, outline, randomness):
    c = contour()
    r = split(c, cells=cells, outline=outline, randomness=randomness)
    assert len(r.cells) == cells and same_kind(r)
    check_cells(r, c)
    assert sum(x.area for x in r.cells) == pytest.approx(c.area, rel=1e-3)
    check_tiling(r, c)


def test_splitting_without_randomness_gives_equal_areas():
    r = split(cells=25, randomness=0)
    areas = [x.area for x in r.cells]
    assert max(areas) <= 1.03 * min(areas)
    assert max(x.area for x in split(cells=25, randomness=100).cells) > 1.5 * min(x.area for x in split(cells=25, randomness=100).cells)


def test_splitting_follows_the_seed():
    assert split(seed=4) == split(seed=4)
    assert split(seed=4).cells != split(seed=5).cells


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_splitting_a_concave_contour_keeps_every_piece(seed):
    c = contour(randomness=100, segments=10, seed=seed, coverage=60)
    for cells in (9, 60):
        r = split(c, cells=cells, randomness=100)
        assert len(r.cells) == cells
        check_cells(r, c)
        assert min(x.area for x in r.cells) > 0.15 * c.area / cells
        assert sum(x.area for x in r.cells) == pytest.approx(c.area, rel=1e-3)
        check_tiling(r, c)


@pytest.mark.parametrize("cells", [25, 120])
def test_splitting_cells_are_not_too_thin_and_can_be_numbered(cells):
    for seed in (1, 2, 3):
        r = split(cells=cells, randomness=100, seed=seed)
        assert min(roundness(x) for x in r.cells) > 0.3
        elements = number_elements(r.cells)
        assert min(e.room for e in elements) > 0.18 * math.sqrt(r.target_area)


@pytest.mark.parametrize("outline", ["smooth", "geometric"])
@pytest.mark.parametrize("fit", [0, 3])
def test_splitting_with_a_gap(outline, fit):
    c = contour()
    r = split(c, cells=40, fit=fit, outline=outline, randomness=70)
    assert len(r.cells) == 40 and same_kind(r)
    check_cells(r, c)
    gaps = nearest_gaps(r, fit)                                # asserts that none overlap
    assert max(gaps) <= fit + 0.07
    assert sum(x.area for x in r.cells) <= c.area * (1 + 1e-6)
    if fit:
        assert max(gaps) > 1 and sum(x.area for x in r.cells) < 0.98 * c.area


def test_splitting_tiles_the_rectangle_of_full_coverage():
    c = rectangle()
    r = full_paving(c, method="splitting", outline="geometric", cells=40)
    check_inside(r, c)
    assert len(r.cells) == 40 and all(len(p) == 2 for x in r.cells for p in x.pieces)
    assert sum(x.area for x in r.cells) == pytest.approx(c.area, rel=1e-6)
    loose = full_paving(c, method="splitting", fit=2, cells=30)
    check_inside(loose, c)
    assert len(loose.cells) == 30
    nearest_gaps(loose, 2)


@pytest.mark.parametrize("fit", [-1, 20])
def test_splitting_a_narrow_frame(fit):
    c = contour(width=600, height=80, opening_w=564, opening_h=44)
    for cells in (4, 200):
        r = split(c, opening=(18, 18, 582, 62), cells=cells, fit=fit)
        assert len(r.cells) == cells
        check_cells(r, c, (18, 18, 582, 62))


def test_splitting_can_be_stopped():
    with pytest.raises(PavingStopped):
        split(cells=40, stop=lambda: True)


def test_splitting_is_offered_as_a_method(qapp, tmp_path):
    p = FRONT.normalise({"seed": "1", "paving_method": "Splitting", "cells": "20"})
    args = FRONT.invocation(p, "out").args
    assert args[args.index("--paving-method") + 1] == "splitting" and "--seed-count" not in args
    assert FRONT.output_names(p) == ("Framed Art front 300x200 seed 1-0-0 splitting.svg",)
    inv = FRONT.invocation(p, tmp_path)
    r = run("build_front_view.py", inv.args, tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    text = (tmp_path / inv.outputs[0]).read_text(encoding="utf-8")
    assert len(paving_of(p).cells) == 20 and "%.4f,%.4f" % paving_of(p).cells[-1].pieces[0][0] in text
    tab = FramedArtTab()
    tab.form.set_open("Shapes", True)
    tab.form.set_value("paving_method", "Splitting")
    assert not any(shown(tab, n) for n in ("rotation", "seed_count", "spiral_growth"))
    made = place(tab, cells="12")
    assert tab.view.cells() == drawn(made.cells)

# ---- flowing bands ----

def flow(c=None, **changes):
    return paving(c, method="flowing bands", **changes)


def shape_of(cell):
    """(how much longer than wide, the direction of the long side in radians) of a cell, from the spread of its area."""
    poly = polygon(cell)
    cx, cy = _centroid(poly)
    xx = yy = xy = 0.0
    for (ax, ay), (bx, by) in zip(poly, poly[1:] + poly[:1]):
        ax, ay, bx, by = ax - cx, ay - cy, bx - cx, by - cy
        cross = ax * by - bx * ay
        xx += cross * (ax * ax + ax * bx + bx * bx) / 12
        yy += cross * (ay * ay + ay * by + by * by) / 12
        xy += cross * (ax * by + 2 * ax * ay + 2 * bx * by + bx * ay) / 24
    half = math.hypot((xx - yy) / 2, xy)
    mean = (xx + yy) / 2
    return math.sqrt((abs(mean) + half) / (abs(mean) - half)), math.atan2(2 * xy, xx - yy) / 2


def apart(a, b):
    """The angle between two directions of lines, in degrees."""
    return abs((math.degrees(a - b) + 90) % 180 - 90)


def middle_of(values):
    return sorted(values)[len(values) // 2]


def covered(result, c, box=(18, 18, 282, 182), samples=1500):
    """The most cells a point of the box is in."""
    rng = random.Random(0)
    polys = [polygon(x, 40) for x in result.cells]
    points = [(rng.uniform(box[0], box[2]), rng.uniform(box[1], box[3])) for _ in range(samples)]
    return max(sum(inside(point, q) for q in polys) for point in points)


@pytest.mark.parametrize("cells", [25, 80, 200])
@pytest.mark.parametrize("outline, randomness, wave", [("smooth", 40, 50), ("geometric", 100, 100), ("smooth", 0, 0)])
def test_flowing_bands_give_about_the_asked_cells(cells, outline, randomness, wave):
    c = contour()
    r = flow(c, cells=cells, outline=outline, randomness=randomness, wave=wave)
    assert 0.7 * cells <= len(r.cells) <= 1.3 * cells and same_kind(r)
    assert r.average == pytest.approx(r.target_area, rel=0.15)
    check_cells(r, c)
    assert covered(r, c) == 1


@pytest.mark.parametrize("stretch", [1.5, 2, 3])
def test_straight_even_bands_have_cells_of_the_stretch_all_one_way(stretch):
    r = flow(cells=60, wave=0, randomness=0, stretch=stretch)
    shapes = [shape_of(x) for x in r.cells]
    assert all(s == pytest.approx(stretch, rel=0.02) for s, _ in shapes)
    assert all(apart(a, shapes[0][1]) < 0.5 for _, a in shapes)
    assert all(len(p) == 2 for x in r.cells for p in x.pieces)


@pytest.mark.parametrize("changes", [{}, {"randomness": 100, "wave": 100}, {"fit": 0}, {"fit": 3, "outline": "geometric"}])
def test_flowing_cells_are_longer_than_wide(changes):
    r = flow(cells=60, stretch=2.5, **changes)
    assert 1.8 <= middle_of([shape_of(x)[0] for x in r.cells]) <= 3.3


def test_the_paving_seed_draws_the_direction_and_the_waves():
    directions = [shape_of(flow(wave=0, randomness=0, seed=s).cells[0])[1] for s in range(1, 7)]
    assert max(apart(a, directions[0]) for a in directions) > 30
    assert flow(seed=4) == flow(seed=4) and flow(seed=4).cells != flow(seed=5).cells
    wavy, straight = flow(wave=100, randomness=0), flow(wave=0, randomness=0)
    assert wavy.cells != straight.cells and any(len(p) == 4 for x in wavy.cells for p in x.pieces)


@pytest.mark.parametrize("cells", [8, 40, 200])
@pytest.mark.parametrize("outline, randomness, wave", [("smooth", 40, 50), ("geometric", 100, 100), ("smooth", 0, 0)])
def test_flowing_bands_tile_the_rectangle_of_full_coverage(cells, outline, randomness, wave):
    c = rectangle()
    for seed in (1, 2):                                        # one along each side
        r = full_paving(c, method="flowing bands", cells=cells, outline=outline, randomness=randomness, wave=wave, seed=seed)
        check_inside(r, c)
        assert 0.7 * cells <= len(r.cells) <= 1.35 * cells
        assert sum(x.area for x in r.cells) == pytest.approx(c.area, rel=2e-3)
        assert covered(r, c, (19, 19, 281, 181), 600) == 1
        assert min(x.area for x in r.cells) > 0.3 * r.target_area


@pytest.mark.parametrize("changes", [{"fit": 0, "cells": 40}, {"fit": 3, "cells": 60, "wave": 100, "randomness": 100},
                                     {"fit": 0, "cells": 120, "outline": "geometric", "wave": 100}])
def test_loose_flowing_cells_do_not_overlap(changes):
    c = contour()
    r = flow(c, **changes)
    check_cells(r, c)
    assert len(r.cells) >= 0.5 * r.asked
    gaps = nearest_gaps(r, changes["fit"])                     # asserts that none overlap
    assert middle_of(gaps) <= changes["fit"] + 1


@pytest.mark.parametrize("seed", [1, 2])
def test_loose_flowing_cells_stay_inside_the_rectangle_of_full_coverage(seed):
    c = rectangle()
    r = full_paving(c, method="flowing bands", fit=1, cells=40, wave=100, seed=seed)
    check_inside(r, c)
    nearest_gaps(r, 1)
    assert len(r.cells) >= 0.6 * 40


@pytest.mark.parametrize("fit", [-1, 0])
def test_flowing_bands_in_a_narrow_frame(fit):
    c = contour(width=600, height=80, opening_w=564, opening_h=44)
    for cells in (12, 200):
        r = flow(c, opening=(18, 18, 582, 62), cells=cells, fit=fit, stretch=3, wave=100)
        check_cells(r, c, (18 - 0.025, 18 - 0.025, 582 + 0.025, 62 + 0.025))
    assert r.cells


@pytest.mark.parametrize("fit", [-1, 0])
def test_flowing_bands_can_be_stopped(fit):
    with pytest.raises(PavingStopped):
        flow(cells=40, fit=fit, stop=lambda: True)


@pytest.mark.parametrize("changes, param", [({"stretch": 1.4}, "band_stretch"), ({"stretch": 3.1}, "band_stretch"),
                                            ({"wave": 101}, "band_wave")])
def test_a_band_setting_out_of_range_is_refused(changes, param):
    with pytest.raises(PavingError) as e:
        flow(**changes)
    assert e.value.param == param


def test_the_band_settings_go_with_flowing_bands_only(qapp, tmp_path):
    rings = FRONT.normalise({"band_stretch": "3", "band_wave": "90"})
    p = FRONT.normalise({"seed": "1", "paving_method": "Flowing Bands", "band_stretch": "2.5", "band_wave": "90", "cells": "20"})
    assert rings["band_stretch"] == 2 and rings["band_wave"] == 50
    assert p["band_stretch"] == 2.5 and p["band_wave"] == 90
    assert not {"--band-stretch", "--band-wave"} & set(FRONT.invocation(rings, "out").args)
    args = FRONT.invocation(p, "out").args
    assert float(args[args.index("--band-stretch") + 1]) == 2.5 and args[args.index("--band-wave") + 1] == "90"
    assert FRONT.output_names(p) == ("Framed Art front 300x200 seed 1-0-0 flowing bands.svg",)
    for bad in ({"band_stretch": "4"}, {"band_wave": "101"}):
        with pytest.raises(ParamError):
            FRONT.normalise({"paving_method": "flowing bands", **bad})
    inv = FRONT.invocation(p, tmp_path)
    r = run("build_front_view.py", inv.args, tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    text = (tmp_path / inv.outputs[0]).read_text(encoding="utf-8")
    assert "%.4f,%.4f" % paving_of(p).cells[-1].pieces[0][0] in text
    tab = FramedArtTab()
    tab.form.set_open("Shapes", True)
    assert not shown(tab, "band_stretch") and not shown(tab, "band_wave")
    tab.form.set_value("paving_method", "Flowing Bands")
    assert shown(tab, "band_stretch") and shown(tab, "band_wave")
    assert not any(shown(tab, n) for n in ("rotation", "seed_count", "spiral_growth"))
    made = place(tab, cells="12")
    assert tab.view.cells() == drawn(made.cells)
    tab.form.set_value("band_wave", "10")
    assert tab.view.cells() == ()


# ---- whole run: the real generators, every method ----

@pytest.mark.parametrize("fit", [-1, 2])
@pytest.mark.parametrize("method", METHODS)
def test_every_method_builds_the_drawing_the_model_and_the_wiring(method, fit, tmp_path):
    p = FRONT.normalise({"seed": "3", "paving_seed": "5", "cells": "20", "fit": str(fit), "paving_method": method})
    elements = number_elements(paving_of(p).cells)
    made = {}
    for part, script in ((FRONT, "build_front_view.py"), (MODEL, "build_model.py"), (WIRING, "build_wiring.py")):
        out = tmp_path / script.split(".")[0]
        out.mkdir()
        inv = part.invocation(p, out)
        r = run(script, inv.args, out)
        assert r.returncode == 0, r.stdout + r.stderr
        made[part] = [out / name for name in inv.outputs]
    drawing = made[FRONT][0].read_text(encoding="utf-8")
    assert drawing.count("<path ") >= len(elements)
    assembly = cq.Assembly.importStep(str(made[MODEL][0]))
    solids = [o.obj for name, o in assembly.traverse() if name.startswith("Element") and o.obj is not None]
    assert len(solids) == len(elements) and all(x.isValid() and x.Volume() > 0 for x in solids)
    ledmap = json.loads(next(f for f in made[WIRING] if f.suffix == ".json").read_text(encoding="utf-8"))
    assert sorted(i for i in ledmap["map"] if i >= 0) == list(range(len(elements)))
