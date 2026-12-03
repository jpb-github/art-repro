"""The 3D generator, run for real; the STEP file is read back with CadQuery."""
import subprocess
import sys
from itertools import combinations
from pathlib import Path

import pytest

from core.catalogue import contour_of, get_part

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


def box(solid):
    b = solid.BoundingBox()
    return tuple(round(v, 3) + 0.0 for v in (b.xmin, b.xmax, b.ymin, b.ymax, b.zmin, b.zmax))


@pytest.mark.parametrize("rear, backing_y", [("15", 29), ("0", 44)])
def test_the_step_has_the_four_sides_and_the_backing(tmp_path, rear, backing_y):
    path = build(tmp_path, {"rear_space": rear})
    text = path.read_text(encoding="utf-8", errors="replace")
    assert all("'%s'" % n in text for n in NAMES)
    solids = cq.importers.importStep(str(path)).solids().vals()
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
    imported = cq.importers.importStep(str(path))
    shapes = cq.Compound.makeCompound(imported.vals())
    assert len(shapes.Solids()) == 5 and all(s.isValid() for s in shapes.Solids())
    height = float(params["height"].removesuffix("mm"))
    found = [f for f in shapes.Faces() if abs(exact_area(f) - c.area) < 1e-6 * c.area]
    assert len(found) == 1 and found[0].isValid() and len(found[0].Edges()) == 1
    b = found[0].BoundingBox()
    assert (b.ymin, b.ymax) == (pytest.approx(29, abs=1e-4), pytest.approx(29, abs=1e-4))
    # the face is the same curve as the front view: its points on the Bezier ends lie on the edge
    edge = found[0].Edges()[0]
    for bezier in c.beziers:
        x, y = bezier[0]
        assert edge.distance(cq.Vertex.makeVertex(x, 29, height - y)) < 1e-3
