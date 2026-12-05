"""Footprints of elements and their arrangement on the plates."""
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "generators" / "FramedArt" / "skills" / "framed-art-generator" / "scripts"))

from f16_plates import GAP, MOST, TOO_BIG, TOO_FULL, Item, footprint, pack  # noqa: E402
from core.printers import PRINTERS, Bed  # noqa: E402


def boxes(key, rects, group="a"):
    """A flat shape made of rectangles (x0, y0, x1, y1)."""
    vertices, triangles = [], []
    for x0, y0, x1, y1 in rects:
        n = len(vertices)
        vertices += [(x0, y0, 0), (x1, y0, 0), (x1, y1, 5), (x0, y1, 5)]
        triangles += [(n, n + 1, n + 2), (n, n + 2, n + 3)]
    return Item(key, group, vertices, triangles)


def square(key, side, group="a"):
    return boxes(key, [(10, -20, 10 + side, -20 + side)], group)


def outline_points(item, place, step=0.5):
    """Points along the edges of the triangles of a placed item."""
    v = np.array(item.vertices, float)[:, :2]
    a = np.radians(place.angle)
    v = v @ np.array([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]]) + (place.dx, place.dy)
    out = []
    for t in item.triangles:
        for i, j in ((0, 1), (1, 2), (2, 0)):
            p, q = v[t[i]], v[t[j]]
            n = max(int(np.linalg.norm(q - p) / step), 1)
            out.append(p + (q - p) * np.linspace(0, 1, n + 1)[:, None])
    return np.concatenate(out)


def check(items, bed, plates):
    """The rules every plate keeps."""
    by_key = {i.key: i for i in items}
    for group, places in plates:
        assert places and all(by_key[p.key].group == group for p in places)
        points = [outline_points(by_key[p.key], p) for p in places]
        for n, a in enumerate(points):
            assert a[:, 0].min() >= GAP - 1e-6 and a[:, 1].min() >= GAP - 1e-6
            assert a[:, 0].max() <= bed.width - GAP + 1e-6 and a[:, 1].max() <= bed.depth - GAP + 1e-6
            if bed.keep_width:
                away = np.hypot(np.maximum(a[:, 0] - bed.keep_width, 0), np.maximum(a[:, 1] - bed.keep_depth, 0))
                assert away.min() >= GAP - 1e-6
            for b in points[n + 1:]:
                assert np.linalg.norm(a[:, None, :] - b[None, :, :], axis=2).min() >= GAP - 1e-6


def test_the_footprint_is_the_shape_seen_from_above():
    mask, x0, y0 = footprint(np.array([(0, 0), (30, 0), (0, 20)], float), [(0, 1, 2)])
    assert (x0, y0) == (0, 0) and mask.shape == (20, 30) and 300 <= mask.sum() <= 345
    assert mask[0, 0] and not mask[19, 29]


def test_the_plates_of_a_p1s_keep_the_gaps_the_edges_and_the_corner():
    bed = PRINTERS["bambu lab p1s"]
    items = [square(n, 38) for n in range(30)]
    plates, unplaced = pack(items, bed)
    assert not unplaced and sorted(p.key for _, places in plates for p in places) == list(range(30))
    assert len(plates) == 2
    check(items, bed, plates)


def test_a_plate_is_never_filled_more_than_80_percent():
    bed = Bed(1000, 1000, 0, 0, "big")
    items = [square(n, 100) for n in range(81)]
    plates, unplaced = pack(items, bed)
    assert not unplaced and len(plates) == 2
    assert all(len(places) * 100 * 100 <= MOST * 1000 * 1000 for _, places in plates) and len(plates[0][1]) >= 76


def test_a_plate_holds_one_color():
    bed = PRINTERS["anycubic kobra 3 max"]
    items = [square(n, 30, "AB"[n % 2]) for n in range(8)]
    plates, _ = pack(items, bed)
    assert [(g, sorted(p.key for p in places)) for g, places in plates] == [("A", [0, 2, 4, 6]), ("B", [1, 3, 5, 7])]
    check(items, bed, plates)


def test_concave_shapes_nest_closer_than_their_rectangles():
    bed = Bed(170, 170, 0, 0, "small")
    items = [boxes(n, [(0, 0, 40, 100), (40, 0, 100, 40)]) for n in range(2)]
    plates, unplaced = pack(items, bed)
    assert not unplaced and len(plates) == 1
    check(items, bed, plates)


def test_what_fits_no_plate_is_named_and_makes_none():
    bed = Bed(110, 110, 0, 0, "tiny")
    plates, unplaced = pack([square("big", 120), square("full", 99)], bed)
    assert plates == [] and unplaced == {"big": TOO_BIG, "full": TOO_FULL}


def test_one_element_goes_to_the_middle_of_the_bed():
    bed = PRINTERS["anycubic kobra 3 max"]
    item = square(1, 20)
    plates, _ = pack([item], bed)
    points = outline_points(item, plates[0][1][0])
    assert np.allclose((points.max(0) + points.min(0)) / 2, (210, 210), atol=1.0)


def test_the_same_request_gives_the_same_plates():
    bed = PRINTERS["bambu lab p1s"]
    items = [boxes(n, [(0, 0, 20 + n, 30), (0, 30, 8, 45 + n)]) for n in range(14)]
    assert pack(items, bed) == pack(items, bed)
    check(items, bed, pack(items, bed)[0])
