"""The paving methods beside the rings."""
import hashlib
import math
import os
import random

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.framed_art_tab import FramedArtTab  # noqa: E402
from core.catalogue import get_part, paving_of  # noqa: E402
from core.frame_paving import PavingError, _Region, _centroid, _layout, flatten, several_places, spiral_places  # noqa: E402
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
