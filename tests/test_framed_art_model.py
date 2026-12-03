"""The 3D generator, run for real; the STEP file is read back with CadQuery."""
import math
import subprocess
import sys
from itertools import combinations
from pathlib import Path

import pytest

from core.catalogue import contour_of, elements_of, frame_of, get_part
from core.frame_paving import flatten

cq = pytest.importorskip("cadquery")

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "generators" / "FramedArt" / "skills" / "framed-art-generator" / "scripts" / "build_model.py"
PART = get_part("framed_art_model")
NAMES = ("Side top", "Side bottom", "Side left", "Side right", "Backing")


def build(tmp_path, raw):
    inv = PART.invocation(PART.normalise(raw), tmp_path)
    r = subprocess.run([sys.executable, str(SCRIPT), *inv.args], capture_output=True, text=True, cwd=tmp_path)
    assert r.returncode == 0 and r.stdout.strip().splitlines()[-1] == "OK", r.stdout + r.stderr
    return tmp_path / inv.outputs[0]


def exact_area(face):
    """Face.Area() integrates coarsely (0.1 % off on a long B-spline edge): ask OpenCascade for a precise integration."""
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps

    props = GProp_GProps()
    BRepGProp.SurfaceProperties_s(face.wrapped, props, 1e-9)
    return props.Mass()


def parts(path):
    """name -> shape of every part of the assembly in the STEP file."""
    assembly = cq.Assembly.importStep(str(path))
    found = {}
    for name, item in assembly.traverse():
        shapes = [s.moved(item.loc) for s in item.shapes]
        if shapes:
            assert len(shapes) == 1 and name not in found
            found[name] = shapes[0]
    return found


def solids_of(path):
    """The frame: the five solids that are not elements."""
    return [s for n, s in parts(path).items() if n in NAMES]


def box(solid):
    b = solid.BoundingBox()
    return tuple(round(v, 3) + 0.0 for v in (b.xmin, b.xmax, b.ymin, b.ymax, b.zmin, b.zmax))


@pytest.mark.parametrize("rear, backing_y", [("15", 29), ("0", 44)])
def test_the_step_has_the_four_sides_and_the_backing(tmp_path, rear, backing_y):
    path = build(tmp_path, {"rear_space": rear})
    text = path.read_text(encoding="utf-8", errors="replace")
    assert all("'%s'" % n in text for n in NAMES)
    solids = [s for shape in solids_of(path) for s in shape.Solids()]
    assert len(solids) == 5
    boxes = sorted(box(s) for s in solids)
    assert (min(b[0] for b in boxes), max(b[1] for b in boxes), min(b[2] for b in boxes), max(b[3] for b in boxes),
            min(b[4] for b in boxes), max(b[5] for b in boxes)) == (0, 300, 0, 50, 0, 200)
    assert (12.5, 287.5, backing_y, backing_y + 6, 12.5, 187.5) in boxes
    for a, b in combinations(solids, 2):
        assert a.intersect(b).Volume() < 1e-3
    # each side is a mitred prism (mean length x border x depth) less its groove (6 deep, 6 wide, mean length between the mitres)
    side = lambda length: (length - 18) * 18 * 50 - (length - 2 * 18 + 6) * 6 * 6
    assert sorted(round(s.Volume()) for s in solids) == sorted([275 * 175 * 6, side(300), side(300), side(200), side(200)])


def test_a_failed_request_is_reported_and_writes_nothing(tmp_path):
    inv = PART.invocation(PART.normalise({}), tmp_path)
    args = list(inv.args)
    args[args.index("--rear-space") + 1] = "49"
    r = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, cwd=tmp_path)
    assert r.returncode == 1 and r.stdout.strip().splitlines()[-1].startswith("FAILED: rear_space")
    assert not list(tmp_path.glob("*.step"))


@pytest.mark.parametrize("raw", [{"seed": "7"}, {"seed": "3", "segments": "5", "randomness": "100", "coverage": "75"},
                                 {"seed": "11", "segments": "24", "randomness": "100"},
                                 {"seed": "5", "width": "3000", "height": "50", "coverage": "75"}])
def test_the_paving_contour_is_a_face_on_the_front_of_the_backing(tmp_path, raw):
    params = PART.normalise(raw)
    c = contour_of(params)
    path = build(tmp_path, raw)
    assert "'Paving contour'" in path.read_text(encoding="utf-8", errors="replace")
    assert all(s.isValid() for shape in solids_of(path) for s in shape.Solids())
    height = float(params["height"].removesuffix("mm"))
    found = [f for f in parts(path)["Paving contour"].Faces() if abs(exact_area(f) - c.area) < 1e-6 * c.area]
    assert len(found) == 1 and found[0].isValid() and len(found[0].Edges()) == 1
    b = found[0].BoundingBox()
    assert (b.ymin, b.ymax) == (pytest.approx(29, abs=1e-4), pytest.approx(29, abs=1e-4))
    # the face is the same curve as the front view: its points on the Bezier ends lie on the edge
    edge = found[0].Edges()[0]
    for bezier in c.beziers:
        x, y = bezier[0]
        assert edge.distance(cq.Vertex.makeVertex(x, 29, height - y)) < 1e-3


def footprint(pieces):
    poly = flatten(pieces, 300)
    xs, ys = zip(*poly)
    area = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(poly, poly[1:] + poly[:1]))) / 2
    return area, (min(xs), max(xs), min(ys), max(ys))


@pytest.mark.parametrize("raw", [{}, {"cells": "4", "cell_randomness": "100", "seed": "4", "randomness": "90"},
                                 {"cells": "60", "cell_randomness": "100", "cell_outline": "geometric", "paving_seed": "3"},
                                 {"cells": "12", "fit": "0", "cell_randomness": "100", "cell_segments": "5"},
                                 {"height_min": "0", "height_max": "100", "height_steps": "1", "map_smoothness": "0",
                                  "map_regions": "6"}])
def test_every_element_is_a_solid_of_its_height_on_the_backing(tmp_path, raw):
    params = PART.normalise(raw)
    f, elements = frame_of(params), elements_of(params)
    found = parts(build(tmp_path, raw))
    names = ["Element %02d" % e.number for e in elements]
    assert elements and sorted(found) == sorted([*NAMES, "Paving contour", *names])
    for name, e in zip(names, elements):
        shape = found[name]
        area, (x0, x1, y0, y1) = footprint(e.pieces)
        b = shape.BoundingBox()
        assert (b.xmin, b.xmax, b.zmin, b.zmax) == pytest.approx((x0, x1, f.height - y1, f.height - y0), abs=0.01)
        assert b.ymax == pytest.approx(f.backing_y, abs=1e-4) and b.ymin == pytest.approx(f.backing_y - e.height, abs=1e-4)
        if e.height < 0.01:
            assert not shape.Solids() and len(shape.Faces()) == 1
            assert exact_area(shape.Faces()[0]) == pytest.approx(area, rel=1e-3)
        else:
            assert len(shape.Solids()) == 1 and shape.Solids()[0].isValid()
            assert shape.Solids()[0].Volume() == pytest.approx(area * e.height, rel=2e-3)
    for backing in found["Backing"].Solids():                     # the elements stand on it and do not go in
        for name in names:
            assert all(s.intersect(backing).Volume() < 1e-3 for s in found[name].Solids())


def test_fitted_elements_that_share_edges_stay_apart(tmp_path):
    found = parts(build(tmp_path, {"cells": "16"}))
    solids = [s for n, shape in found.items() if n.startswith("Element") for s in shape.Solids()]
    boxes = [s.BoundingBox() for s in solids]
    near = [(a, b) for (a, p), (b, q) in combinations(zip(solids, boxes), 2)
            if p.xmin <= q.xmax and q.xmin <= p.xmax and p.zmin <= q.zmax and q.zmin <= p.zmax]
    assert near and all(a.intersect(b).Volume() < 0.05 for a, b in near)


def test_elements_may_stick_out_in_front_of_the_frame(tmp_path):
    raw = {"height_min": "90", "height_max": "100"}
    inv = PART.invocation(PART.normalise(raw), tmp_path)
    r = subprocess.run([sys.executable, str(SCRIPT), *inv.args], capture_output=True, text=True, cwd=tmp_path)
    assert r.returncode == 0 and r.stdout.strip().splitlines()[-1] == "OK" and "warn" not in (r.stdout + r.stderr).lower()
    solids = [s for n, shape in parts(tmp_path / inv.outputs[0]).items() if n.startswith("Element") for s in shape.Solids()]
    assert solids and all(s.BoundingBox().ymin < -60 for s in solids)


def test_a_paving_without_cells_still_gives_a_model(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPT.parent))
    import build_model

    p = PART.normalise({})
    build_model.write_step(frame_of(p), contour_of(p), (), tmp_path / "empty.step")
    assert sorted(parts(tmp_path / "empty.step")) == sorted([*NAMES, "Paving contour"])
