"""The top shapes in the 3D generator, run for real; the STEP file is read back with CadQuery."""
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

from core.catalogue import elements_of, frame_of, get_part, height_map_of
from core.frame_paving import flatten

cq = pytest.importorskip("cadquery")

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "generators" / "FramedArt" / "skills" / "framed-art-generator" / "scripts" / "build_model.py"
PART = get_part("framed_art_model")
REPORT = re.compile(r"tops [a-z ]+: (\d+) elements, (\d+) reduced, (\d+) left flat, (\d+) with a slightly changed outline")

PAVINGS = {"default": {},
           "concave": {"cells": "4", "cell_randomness": "100", "seed": "4", "randomness": "90"},
           "geometric": {"cells": "30", "cell_outline": "geometric", "cell_randomness": "100", "cell_segments": "16", "paving_seed": "8"},
           "loose": {"cells": "16", "fit": "0", "cell_randomness": "100", "paving_seed": "2"}}


class Built:
    def __init__(self, tmp_path, raw):
        self.params = PART.normalise(raw)
        inv = PART.invocation(self.params, tmp_path)
        r = subprocess.run([sys.executable, str(SCRIPT), *inv.args], capture_output=True, text=True, cwd=tmp_path)
        assert r.returncode == 0 and r.stdout.strip().splitlines()[-1] == "OK", r.stdout + r.stderr
        self.output = r.stdout
        found = REPORT.search(r.stdout)
        self.report = tuple(int(v) for v in found.groups()) if found else None
        self.frame, self.elements = frame_of(self.params), elements_of(self.params)
        assembly = cq.Assembly.importStep(str(tmp_path / inv.outputs[0]))
        self.parts = {name: item.shapes[0].moved(item.loc) for name, item in assembly.traverse() if item.shapes}

    def shape(self, e):
        return self.parts["Element %0*d" % (max(2, len(str(len(self.elements)))), e.number)]

    def solid(self, e):
        solids = self.shape(e).Solids()
        assert len(solids) == 1 and solids[0].isValid(), e.number
        return solids[0]

    def high(self, e):
        """How far the element stands in front of the backing."""
        return self.frame.backing_y - self.shape(e).BoundingBox().ymin


def footprint(pieces):
    poly = flatten(pieces, 300)
    xs, ys = zip(*poly)
    area = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(poly, poly[1:] + poly[:1]))) / 2
    return area, (min(xs), max(xs), min(ys), max(ys))


def check_elements(built, *, loose_outline=0.02, top=0.05):
    """Every element one valid solid standing on the backing, inside its outline, no higher than its height, less than the prism.
    Returns the share of the prism each one keeps."""
    f, shares = built.frame, []
    assert built.elements
    for e in built.elements:
        s = built.solid(e)
        area, (x0, x1, y0, y1) = footprint(e.pieces)
        b = s.BoundingBox()
        tol = loose_outline
        assert b.xmin >= x0 - tol and b.xmax <= x1 + tol and b.zmin >= f.height - y1 - tol and b.zmax <= f.height - y0 + tol, e.number
        assert b.ymax == pytest.approx(f.backing_y, abs=1e-4), e.number
        assert built.high(e) == pytest.approx(e.height, abs=top), (e.number, built.high(e), e.height)
        share = s.Volume() / (area * e.height)
        assert 0.2 < share <= 1.002, (e.number, share)
        shares.append(share)
    for backing in built.parts["Backing"].Solids():
        assert all(built.solid(e).intersect(backing).Volume() < 1e-3 for e in built.elements[:6])
    return shares


def test_flat_tops_are_as_before(tmp_path):
    built = Built(tmp_path, {"top_shape": "flat"})
    assert built.report is None
    assert check_elements(built) == pytest.approx([1] * len(built.elements), abs=2e-3)


# ---- oblique and faceted ----

@pytest.mark.parametrize("paving", PAVINGS)
@pytest.mark.parametrize("shape", ["oblique", "faceted"])
def test_cut_tops(tmp_path, shape, paving):
    built = Built(tmp_path, {**PAVINGS[paving], "top_shape": shape, "top_seed": "9"})
    shares = check_elements(built)
    assert built.report == (len(built.elements), 0, 0, 0)
    assert max(shares) < 0.995 and min(shares) > 0.3
    slopes = [sum(1 for f in built.solid(e).Faces() if 0.1 < abs(f.normalAt().y) < 0.99999) for e in built.elements]
    assert all(n == 1 for n in slopes) if shape == "oblique" else max(slopes) >= 3


def test_the_most_facets_of_the_deepest_cut_leave_something_of_every_element(tmp_path):
    built = Built(tmp_path, {"top_shape": "faceted", "top_facets": "12", "top_cut_depth": "50", "height_min": "1", "height_max": "4"})
    check_elements(built)
    assert all(built.solid(e).BoundingBox().ylen >= 0.3 * e.height - 0.05 for e in built.elements)


def test_another_tops_seed_gives_other_cuts(tmp_path):
    volumes = []
    for seed in ("1", "2", "1"):
        built = Built(tmp_path, {"top_shape": "faceted", "top_seed": seed})
        volumes.append([round(built.solid(e).Volume(), 3) for e in built.elements])
    assert volumes[0] == volumes[2] != volumes[1]


# ---- follow the map ----

def top_at(built, e, point):
    """The height of the top of an element over a point of the view."""
    x, z = point[0], built.frame.height - point[1]
    column = cq.Solid.makeBox(0.1, 300, 0.1, cq.Vector(x - 0.05, built.frame.backing_y - 200, z - 0.05))
    return built.frame.backing_y - built.solid(e).intersect(column).BoundingBox().ymin


@pytest.mark.parametrize("percent", [1, 50, 100])
def test_follow_the_map_takes_that_share_of_the_way_to_the_map(tmp_path, percent):
    built = Built(tmp_path, {"top_shape": "follow map", "top_follow": str(percent), "map_smoothness": "80", "height_min": "4",
                             "height_max": "30"})
    m = height_map_of(built.params)
    checked = apart = 0
    for e in built.elements:
        built.solid(e)
        for side in (-0.7, 0.7):                          # beside the middle, where the map is away from the average
            point = (e.label[0] + side * e.room, e.label[1])
            value = m.height_at(*point)
            if value is None:
                continue
            expected = e.height + percent / 100 * (value - e.height)
            assert top_at(built, e, point) == pytest.approx(expected, abs=0.5), (e.number, e.height, value)
            checked += 1
            apart += abs(value - e.height) > 1
    assert checked > 20 and apart > 5
    assert built.report == (len(built.elements), 0, 0, 0)


@pytest.mark.parametrize("paving", ["concave", "geometric", "loose"])
def test_follow_the_map_on_every_paving(tmp_path, paving):
    built = Built(tmp_path, {**PAVINGS[paving], "top_shape": "follow map"})
    m = height_map_of(built.params)
    for e in built.elements:
        assert built.solid(e).Volume() == pytest.approx(footprint(e.pieces)[0] * e.height, rel=0.15)
        assert m.levels[0] - 0.5 <= built.high(e) <= m.levels[-1] + 0.5
    assert built.report[2] == 0


@pytest.mark.parametrize("shape", ["oblique", "faceted", "follow map"])
def test_elements_of_no_height_stay_faces_whatever_the_top(tmp_path, shape):
    built = Built(tmp_path, {"top_shape": shape, "height_min": "0", "height_max": "0"})
    assert all(not built.shape(e).Solids() and len(built.shape(e).Faces()) == 1 for e in built.elements)
    assert built.report == (len(built.elements), 0, 0, 0)


# ---- rounded and beveled ----

ROUNDED = {"top_shape": "rounded", "top_seed": "9"}
KINDS = {"sharp": {**ROUNDED, "top_edge_radius": "0"}, "smoothed": ROUNDED, "beveled": {"top_shape": "beveled"}}


@pytest.mark.parametrize("paving", PAVINGS)
@pytest.mark.parametrize("kind", KINDS)
def test_rounded_and_beveled_tops(tmp_path, kind, paving):
    built = Built(tmp_path, {**PAVINGS[paving], **KINDS[kind]})
    shares = check_elements(built, loose_outline=1.6, top=0.15)
    n, reduced, flat, outline = built.report
    assert n == len(built.elements) and flat <= (2 if kind == "beveled" else 0)
    if kind == "beveled":                                               # a bevel takes little: look for its slanted faces
        slanted = [any(0.5 < abs(f.normalAt().y) < 0.9 for f in built.solid(e).Faces()) for e in built.elements]
        assert sum(slanted) >= n - flat
    else:
        assert sum(share < 0.998 for share in shares) >= n - flat
    if kind == "sharp":
        assert outline == 0 and max(shares) < 0.99
    if kind == "beveled":
        assert min(shares) > 0.85


def test_a_smoothed_edge_takes_a_little_more_than_a_sharp_one(tmp_path):
    kept = []
    for radius in ("0", "1"):
        built = Built(tmp_path, {**ROUNDED, "top_edge_radius": radius})
        kept.append(sum(built.solid(e).Volume() for e in built.elements))
    assert kept[0] * 0.95 < kept[1] < kept[0] - 10


@pytest.mark.parametrize("raw", [{"top_shape": "rounded", "top_bulge": "30", "top_edge_radius": "5"},
                                 {"top_shape": "beveled", "top_bevel": "5"}])
def test_settings_too_large_for_the_elements_are_reduced_and_counted(tmp_path, raw):
    built = Built(tmp_path, {**raw, "cells": "60", "cell_randomness": "100", "height_min": "2", "height_max": "8"})
    check_elements(built, loose_outline=1.6, top=0.15)
    n, reduced, flat, _ = built.report
    assert reduced > n / 2 and flat <= n / 10


@pytest.mark.parametrize("shape", ["rounded", "beveled", "funnel"])
def test_rounded_beveled_and_funnel_elements_of_no_height_stay_faces(tmp_path, shape):
    built = Built(tmp_path, {"top_shape": shape, "height_min": "0", "height_max": "0"})
    assert all(not built.shape(e).Solids() for e in built.elements) and built.report == (len(built.elements), 0, 0, 0)


# ---- funnel ----

def walls(built, e, below):
    """The width of the wall of a funnel, in a section `below` under the top: the least distance from the outside to the hole.
    None when the element has no hole there; 0 when the section is no longer one ring."""
    s = built.solid(e)
    c = s.BoundingBox().center
    plane = cq.Face.makePlane(4000, 4000, cq.Vector(c.x, built.frame.backing_y - e.height + below, c.z), cq.Vector(0, 1, 0))
    faces = s.intersect(plane).Faces()
    if len(faces) != 1:
        return 0.0
    holes = faces[0].innerWires()
    if not holes:
        return None
    return faces[0].outerWire().distance(holes[0]) if len(holes) == 1 else 0.0


@pytest.mark.parametrize("paving", PAVINGS)
@pytest.mark.parametrize("edge", ["flat", "rounded"])
def test_funnel_tops(tmp_path, edge, paving):
    built = Built(tmp_path, {**PAVINGS[paving], "top_shape": "funnel", "top_border_edge": edge, "top_seed": "9"})
    shares = check_elements(built, loose_outline=1.6)
    n, reduced, flat, _ = built.report
    assert n == len(built.elements) and flat <= max(1, n // 8)
    hollow = [e for e, share in zip(built.elements, shares) if share < 0.999]
    assert len(hollow) >= n - flat
    widths = []
    for e in hollow:
        depth = 0.7 * e.height
        near = [walls(built, e, below) for below in (0.6, 0.3 * depth + 0.3)]
        assert all(w is None or w > 0.2 for w in near), (e.number, near)         # the funnel never breaks the side walls
        assert near[0] is not None, e.number
        widths.append(walls(built, e, 0.02) if edge == "flat" else near[0])
    ordinary = sorted(w for w in widths if w is not None)
    print("border widths", edge, paving, [round(w, 2) for w in ordinary[:5]], round(ordinary[len(ordinary) // 2], 2))
    if edge == "flat":                                  # about the asked 1.2 mm, nowhere under 70 % of it
        assert ordinary[0] > 0.7 * 1.2 - 0.02 and ordinary[len(ordinary) // 2] < 1.35


def test_a_rounded_funnel_border_takes_more_than_a_flat_one(tmp_path):
    kept = []
    for edge in ("flat", "rounded"):
        built = Built(tmp_path, {"top_shape": "funnel", "top_border_edge": edge})
        kept.append(sum(built.solid(e).Volume() for e in built.elements))
    assert kept[1] < kept[0] - 10


def test_a_deeper_funnel_takes_more_and_never_more_than_the_share_of_the_height(tmp_path):
    kept = []
    for depth in ("2", "100"):
        built = Built(tmp_path, {"top_shape": "funnel", "top_depth": depth})
        check_elements(built, loose_outline=1.6)
        kept.append(sum(built.solid(e).Volume() for e in built.elements))
    assert kept[1] < kept[0] - 10
    for e in built.elements:                                         # something is left under the bottom of every funnel
        assert walls(built, e, 0.7 * e.height + 0.05) is None, e.number


def test_a_border_too_wide_for_the_elements_is_reduced_and_counted(tmp_path):
    built = Built(tmp_path, {"top_shape": "funnel", "top_border": "10", "cells": "60", "cell_randomness": "100"})
    check_elements(built, loose_outline=1.6)
    n, reduced, flat, _ = built.report
    assert reduced + flat > n / 2


# ---- dish ----

@pytest.mark.parametrize("paving", PAVINGS)
def test_dish_tops(tmp_path, paving):
    built = Built(tmp_path, {**PAVINGS[paving], "top_shape": "dish", "top_seed": "9"})
    shares = check_elements(built, loose_outline=1.6)
    n, reduced, flat, _ = built.report
    assert n == len(built.elements) and flat <= max(1, n // 8)
    hollow = [e for e, share in zip(built.elements, shares) if share < 0.999]
    assert len(hollow) >= n - flat
    widths = []
    for e in hollow:
        near = [walls(built, e, below) for below in (0.02, 0.6, 2.0)]
        assert near[0] is not None and all(w is None or w > 0.2 for w in near), (e.number, near)     # never through the side walls
        assert walls(built, e, min(7, 0.7 * e.height) + 0.05) is None, e.number                     # no deeper than asked
        widths.append(near[0])
    widths.sort()
    print("rim widths", paving, [round(w, 2) for w in widths[:5]], round(widths[len(widths) // 2], 2))
    assert widths[0] > 0.7 * 1.2 - 0.02 and widths[len(widths) // 2] < 1.35


def test_a_dish_is_a_smooth_hollow_as_deep_as_asked(tmp_path):
    built = Built(tmp_path, {"top_shape": "dish", "cells": "12", "height_min": "20", "height_max": "20", "top_dish_depth": "6"})
    check_elements(built, loose_outline=1.6)
    assert built.report[1:3] == (0, 0)
    for e in built.elements:                                         # there at nearly 6 mm under the rim, gone just below
        assert walls(built, e, 5.5) is not None and walls(built, e, 6.05) is None, e.number
        assert any(f.geomType() == "BSPLINE" and f.BoundingBox().ylen > 5 for f in built.solid(e).Faces()), e.number


def test_a_deeper_dish_takes_more_and_another_seed_gives_another_hollow(tmp_path):
    kept = []
    for depth, seed in (("2", "1"), ("100", "1"), ("100", "2")):
        built = Built(tmp_path, {"top_shape": "dish", "top_dish_depth": depth, "top_seed": seed})
        check_elements(built, loose_outline=1.6)
        kept.append([round(built.solid(e).Volume(), 3) for e in built.elements])
    assert sum(kept[1]) < sum(kept[0]) - 10 and kept[1] != kept[2]


def test_a_rim_too_wide_for_the_elements_is_reduced_and_counted(tmp_path):
    built = Built(tmp_path, {"top_shape": "dish", "top_rim": "10", "cells": "60", "cell_randomness": "100"})
    check_elements(built, loose_outline=1.6)
    n, reduced, flat, _ = built.report
    assert reduced + flat > n / 2


@pytest.mark.parametrize("shape", ["dish", "tube cluster"])
def test_dish_and_cluster_elements_of_no_height_stay_faces(tmp_path, shape):
    built = Built(tmp_path, {"top_shape": shape, "height_min": "0", "height_max": "0"})
    assert all(not built.shape(e).Solids() for e in built.elements) and built.report == (len(built.elements), 0, 0, 0)


# ---- tube cluster ----

def section(built, e, below):
    """(outer wire, the wires of the holes) of the section of an element `below` under its top."""
    s = built.solid(e)
    c = s.BoundingBox().center
    plane = cq.Face.makePlane(4000, 4000, cq.Vector(c.x, built.frame.backing_y - e.height + below, c.z), cq.Vector(0, 1, 0))
    (face,) = s.intersect(plane).Faces()                          # one piece: no wall is cut through
    return face.outerWire(), face.innerWires()


def thinnest(outer, holes):
    """The narrowest wall of a section: around the cups or between two of them."""
    boxes = [h.BoundingBox() for h in holes]
    found = [outer.distance(h) for h in holes]
    for i, a in enumerate(boxes):
        for j in range(i + 1, len(holes)):
            b = boxes[j]
            if a.xmin < b.xmax + 3 and b.xmin < a.xmax + 3 and a.zmin < b.zmax + 3 and b.zmin < a.zmax + 3:
                found.append(holes[i].distance(holes[j]))
    return min(found)


@pytest.mark.parametrize("paving", PAVINGS)
def test_tube_cluster_tops(tmp_path, paving):
    built = Built(tmp_path, {**PAVINGS[paving], "top_shape": "tube cluster", "top_seed": "9"})
    shares = check_elements(built, loose_outline=1.6)
    n, reduced, flat, _ = built.report
    assert n == len(built.elements) and flat <= max(1, n // 8) and reduced <= n // 3
    hollow = [e for e, share in zip(built.elements, shares) if share < 0.999]
    assert len(hollow) >= n - flat
    widths, cups = [], 0
    for e in hollow:
        outer, holes = section(built, e, 0.02)
        assert holes, e.number
        cups += len(holes)
        widths.append(thinnest(outer, holes))
        assert walls(built, e, min(12, 0.7 * e.height) + 0.05) is None, e.number                  # no deeper than asked
    widths.sort()
    print("walls", paving, cups, "cups in", len(hollow), [round(w, 2) for w in widths[:5]], round(widths[len(widths) // 2], 2))
    assert widths[0] > 0.7 * 1.2 - 0.02


def cells_of(shapes, e, settings):
    """The cells the cups of an element should come from, on its exact outline and with the first width of wall."""
    pieces = shapes.local(e.pieces)
    wall = shapes._walls_of(e, settings)[0]
    inner = shapes._inset(shapes.wire_of(pieces), shapes.flatten(pieces, 48), wall, shapes.THINNEST * wall)
    return shapes.cups(settings.top_seed, e.number, shapes._inside(inner), settings.top_cup_size, wall)[0]


def test_every_cup_asked_for_is_cut_and_smaller_cups_are_more(tmp_path):
    sys.path.insert(0, str(SCRIPT.parent))
    import f08_shapes
    counts = []
    for size in ("14", "7"):
        built = Built(tmp_path, {"top_shape": "tube cluster", "top_cup_size": size, "cells": "8", "height_min": "15",
                                 "height_max": "25"})
        check_elements(built, loose_outline=1.6)
        assert built.report[1:3] == (0, 0)
        settings = type("Settings", (), built.params)
        found = [len(section(built, e, 0.3)[1]) for e in built.elements]
        asked = [len(cells_of(f08_shapes, e, settings)) for e in built.elements]
        assert found == asked and min(found) >= 1
        counts.append(sum(found))
    assert counts[1] > 1.8 * counts[0]


@pytest.mark.parametrize("raw", [{"top_cup_size": "40", "top_wall": "5", "top_cup_depth": "100"},
                                 {"top_wall": "5", "cells": "60", "cell_randomness": "100", "height_min": "2", "height_max": "8"}])
def test_cluster_settings_too_large_for_the_elements_leave_something_valid(tmp_path, raw):
    built = Built(tmp_path, {"top_shape": "tube cluster", **raw})
    check_elements(built, loose_outline=1.6)
    n, reduced, flat, _ = built.report
    print("large", n, reduced, flat)
    if "top_cup_size" in raw:
        assert all(len(section(built, e, 0.3)[1]) <= 1 for e in built.elements if built.solid(e).Volume() > 0 and
                   built.solid(e).Volume() < 0.999 * footprint(e.pieces)[0] * e.height)
    else:
        assert reduced + flat > 0


def test_very_many_cups_are_built_larger_and_counted(tmp_path):
    started = time.monotonic()
    built = Built(tmp_path, {"top_shape": "tube cluster", "top_cup_size": "3", "width": "900mm", "height": "600mm", "cells": "4"})
    print("very many cups: %.0f s" % (time.monotonic() - started))
    check_elements(built, loose_outline=1.6)
    n, reduced, flat, _ = built.report
    assert reduced == n and flat == 0
    assert all(80 < len(section(built, e, 0.3)[1]) <= 150 for e in built.elements)


def test_a_dish_that_must_be_shallower_than_asked_is_counted(tmp_path):
    built = Built(tmp_path, {"top_shape": "dish", "top_dish_depth": "7", "cells": "8", "height_min": "6", "height_max": "6"})
    check_elements(built, loose_outline=1.6)
    n, reduced, flat, _ = built.report
    assert reduced == n and flat == 0
