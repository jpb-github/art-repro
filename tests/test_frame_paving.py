import math
import random

import pytest

from core.frame_contour import plan_contour
from core.frame_paving import PavingStopped, flatten, plan_paving, ring_places

OPENING = (18, 18, 282, 182)


def contour(**changes):
    return plan_contour(**{**dict(width=300, height=200, opening_w=264, opening_h=164, segments=8, coverage=50, randomness=40,
                                  seed=1), **changes})


def paving(c=None, opening=OPENING, **changes):
    c = c or contour()
    return plan_paving(contour_beziers=c.beziers, contour_area=c.area, opening=opening,
                       **{**dict(cells=25, segments=6, randomness=40, outline="smooth", fit=-1, rotation=15, seed=1), **changes})


def polygon(cell, steps=24):
    return flatten(cell.pieces, steps)


def area(poly):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(poly, poly[1:] + poly[:1]))) / 2


def inside(point, poly):
    x, y = point
    hit = False
    for (ax, ay), (bx, by) in zip(poly, poly[1:] + poly[:1]):
        if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
            hit = not hit
    return hit


def edges(poly):
    return list(zip(poly, poly[1:] + poly[:1]))


def cross(a, b, c, d):
    side = lambda p, q, r: (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return side(a, b, c) * side(a, b, d) < -1e-12 and side(c, d, a) * side(c, d, b) < -1e-12


def simple(poly):
    e = edges(poly)
    return not any(cross(*e[i], *e[j]) for i in range(len(e)) for j in range(i + 2, len(e)) if not (i == 0 and j == len(e) - 1))


def share_inside(cell, c, n=40):
    poly, outline = polygon(cell), flatten(c.beziers, 40)
    xs, ys = zip(*poly)
    hits = total = 0
    for i in range(n):
        for j in range(n):
            p = (min(xs) + (i + 0.5) * (max(xs) - min(xs)) / n, min(ys) + (j + 0.5) * (max(ys) - min(ys)) / n)
            if inside(p, poly):
                total += 1
                hits += inside(p, outline)
    return hits / total


def check_cells(result, c, opening=OPENING):
    for cell in result.cells:
        poly = polygon(cell)
        assert simple(poly)
        assert cell.area == pytest.approx(area(polygon(cell, 200)), rel=2e-3)
        xs, ys = zip(*poly)
        assert min(xs) >= opening[0] - 1e-6 and max(xs) <= opening[2] + 1e-6
        assert min(ys) >= opening[1] - 1e-6 and max(ys) <= opening[3] + 1e-6


# ---- layout ----

def angles(places, layer, centre):
    return sorted(math.degrees(math.atan2(y - centre[1], x - centre[0])) % 360 for k, x, y in places if k == layer)


def has_angle(values, wanted):
    return any(abs((v - wanted + 180) % 360 - 180) < 1e-6 for v in values)


def test_layers_hold_six_more_places_each_and_without_rotation_six_rays_are_straight():
    places = ring_places((0, 0), 10, 3, rotation=0, randomness=0, rng=random.Random(5))
    assert [sum(1 for k, _, _ in places if k == layer) for layer in (1, 2, 3)] == [6, 12, 18]
    assert places[0][0] == 1
    for ray in angles(places, 1, (0, 0)):
        assert has_angle(angles(places, 2, (0, 0)), ray) and has_angle(angles(places, 3, (0, 0)), ray)
    assert all(math.hypot(x, y) == pytest.approx(10 * k) for k, x, y in places)


def test_each_layer_is_turned_about_the_rotation_from_the_one_inside():
    places = ring_places((0, 0), 10, 4, rotation=20, randomness=0, rng=random.Random(5))
    flat = ring_places((0, 0), 10, 4, rotation=0, randomness=0, rng=random.Random(5))
    turned = [math.degrees(math.atan2(y, x)) for k, x, y in places]
    straight = [math.degrees(math.atan2(y, x)) for k, x, y in flat]
    first = {k: i for i, (k, _, _) in reversed(list(enumerate(places)))}
    offsets = [(turned[first[k]] - straight[first[k]] + 180) % 360 - 180 for k in (1, 2, 3, 4)]
    assert all(16 <= b - a <= 24 for a, b in zip([0] + offsets, offsets))


# ---- both modes ----

def test_a_seed_fixes_the_paving():
    assert paving(seed=9) == paving(seed=9)
    assert paving(seed=9).cells != paving(seed=10).cells


@pytest.mark.parametrize("cells", [10, 25, 60, 150])
def test_fitted_cells_are_about_the_asked_number_and_size(cells):
    c = contour()
    for seed in (1, 2, 3):
        r = paving(c, cells=cells, seed=seed)
        assert 0.65 * cells <= len(r.cells) <= 1.3 * cells
        assert r.asked == cells and r.target_area == pytest.approx(c.area / cells)
        assert r.average == pytest.approx(r.target_area, rel=0.2)
        assert [x.layer for x in r.cells] == sorted(x.layer for x in r.cells) and r.cells[0].layer == 0


def test_the_first_cell_is_near_the_middle_of_the_contour():
    r = paving()
    xs, ys = zip(*polygon(r.cells[0]))
    assert math.hypot(sum(xs) / len(xs) - 150, sum(ys) / len(ys) - 100) < 25


@pytest.mark.parametrize("outline", ["smooth", "geometric"])
def test_cells_are_kept_whole_when_mostly_inside_the_contour(outline):
    c = contour(seed=4, randomness=90)
    r = paving(c, outline=outline)
    check_cells(r, c)
    shares = [share_inside(x, c) for x in r.cells]
    assert min(shares) >= 0.48 and any(s < 0.8 for s in shares)           # never cut: some stick out, by up to half


def covering(result, point):
    return sum(inside(point, polygon(x)) for x in result.cells)


@pytest.mark.parametrize("outline, randomness", [("smooth", 40), ("smooth", 100), ("geometric", 100)])
def test_fitted_cells_neither_overlap_nor_leave_gaps(outline, randomness):
    rng = random.Random(0)
    for seed in (1, 2, 3):
        r = paving(outline=outline, randomness=randomness, segments=12, seed=seed)
        counts = [covering(r, (150 + rng.uniform(-45, 45), 100 + rng.uniform(-25, 25))) for _ in range(300)]
        assert counts.count(1) >= 298 and max(counts) == 1


def test_fitted_cells_share_their_edges():
    r = paving()
    pieces = {p for x in r.cells for p in x.pieces}
    shared = sum(1 for p in pieces if p[::-1] in pieces)
    assert shared > 0.6 * len(pieces)


def test_geometric_cells_are_straight_and_smooth_ones_curved_and_more_segments_make_more_pieces():
    assert all(len(p) == 2 for x in paving(outline="geometric").cells for p in x.pieces)
    assert all(len(p) == 4 for x in paving(outline="smooth").cells for p in x.pieces)
    count = lambda s: sum(len(x.pieces) for x in paving(outline="geometric", segments=s).cells)
    assert count(16) > 2 * count(6)


@pytest.mark.parametrize("cells", [4, 200])
@pytest.mark.parametrize("segments", [3, 16])
@pytest.mark.parametrize("outline", ["smooth", "geometric"])
def test_fitted_extremes(cells, segments, outline):
    c = contour(randomness=100, seed=8, coverage=75, segments=5)
    r = paving(c, cells=cells, segments=segments, randomness=100, outline=outline, rotation=30)
    assert r.cells
    check_cells(r, c)


@pytest.mark.parametrize("width, height", [(3000, 50), (50, 50), (3000, 2000)])
def test_unusual_frames_are_paved_or_left_empty_without_failing(width, height):
    c = contour(width=width, height=height, opening_w=width - 36, opening_h=height - 36)
    r = paving(c, opening=(18, 18, width - 18, height - 18))
    check_cells(r, c, (18, 18, width - 18, height - 18))


# ---- loose cells ----

def point_to_segment(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy or 1)))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def box(poly):
    xs, ys = zip(*poly)
    return min(xs), min(ys), max(xs), max(ys)


def near(poly, other, reach):
    """The edges of poly that come within reach of the box of the other one."""
    x0, y0, x1, y1 = box(other)
    return [(a, b) for a, b in edges(poly) if max(a[0], b[0]) >= x0 - reach and min(a[0], b[0]) <= x1 + reach
            and max(a[1], b[1]) >= y0 - reach and min(a[1], b[1]) <= y1 + reach]


def overlap(a, b):
    return inside(a[0], b) or inside(b[0], a) or any(cross(*e, *f) for e in near(a, b, 0) for f in near(b, a, 0))


def gap(a, b, reach):
    """The distance between two polygons that do not overlap; anything above reach may come out as infinite."""
    ea, eb = near(a, b, reach), near(b, a, reach)
    return min((point_to_segment(p, *e) for x, y in ((ea, eb), (eb, ea)) for p, _ in x for e in y), default=math.inf)


def nearest_gaps(result, fit, steps=24):
    """For every cell the distance to the closest other one; checks that none overlap on the way."""
    polys = [polygon(c, steps) for c in result.cells]
    boxes = [box(p) for p in polys]
    out = [math.inf] * len(polys)
    for i in range(len(polys)):
        for j in range(i + 1, len(polys)):
            a, b = boxes[i], boxes[j]
            if a[0] > b[2] + fit + 1 or b[0] > a[2] + fit + 1 or a[1] > b[3] + fit + 1 or b[1] > a[3] + fit + 1:
                continue
            assert not overlap(polys[i], polys[j])
            d = gap(polys[i], polys[j], fit + 1)
            out[i], out[j] = min(out[i], d), min(out[j], d)
    return out


@pytest.mark.parametrize("fit", [0, 0.5, 3])
@pytest.mark.parametrize("outline", ["smooth", "geometric"])
def test_loose_cells_are_pushed_to_at_most_the_asked_distance(fit, outline):
    r = paving(fit=fit, outline=outline, randomness=70, seed=2)
    check_cells(r, contour())
    assert len(r.cells) >= 8
    gaps = nearest_gaps(r, fit)                            # asserts that none overlap
    assert sum(g > fit + 0.07 for g in gaps) <= 1          # every cell but a first one is that near a neighbour


@pytest.mark.parametrize("seed", [1, 2])
def test_every_loose_cell_gets_its_own_distance_up_to_the_asked_one(seed):
    gaps = sorted(nearest_gaps(paving(fit=3, cells=60, seed=seed), 3))[:-1]
    assert gaps[0] < 0.4 and gaps[-1] > 1.5                # near ones and far ones
    assert sum(0.4 < g < 2.6 for g in gaps) >= len(gaps) / 3      # and in between


def test_loose_cells_are_not_deformed():
    r = paving(fit=0, randomness=0)
    assert [x.area for x in r.cells] == pytest.approx([r.target_area] * len(r.cells), rel=1e-6)
    sizes = [x.area / r.target_area for x in paving(fit=0, randomness=100).cells]
    assert min(sizes) >= 0.8 - 1e-6 and max(sizes) <= 1.2 + 1e-6 and max(sizes) - min(sizes) > 0.15


def test_loose_cells_have_the_asked_outline_and_segments():
    assert all(len(x.pieces) == 9 and len(x.pieces[0]) == 4 for x in paving(fit=1, segments=9).cells)
    assert all(len(x.pieces) == 9 and len(x.pieces[0]) == 2 for x in paving(fit=1, segments=9, outline="geometric").cells)


def test_a_wider_fit_leaves_room_for_fewer_cells():
    assert len(paving(fit=8).cells) < len(paving(fit=0).cells)


@pytest.mark.parametrize("cells, outline, share", [(25, "smooth", 0.74), (25, "geometric", 0.73), (100, "smooth", 0.78)])
def test_loose_cells_slide_and_turn_into_the_free_room(cells, outline, share):
    c = contour()
    results = [paving(c, cells=cells, fit=0, outline=outline, seed=seed) for seed in (1, 2, 3)]
    assert all(len(r.cells) <= 1.2 * cells for r in results)
    # filled before: a straight slide 0.57 (geometric) to 0.64, sliding on without turning 0.66 to 0.72
    assert sum(x.area for r in results for x in r.cells) / (3 * c.area) >= share
    for r in results:
        nearest_gaps(r, 0)                                     # asserts that none overlap


@pytest.mark.parametrize("cells", [4, 200])
@pytest.mark.parametrize("segments", [3, 16])
@pytest.mark.parametrize("outline", ["smooth", "geometric"])
def test_loose_extremes(cells, segments, outline):
    c = contour(randomness=100, seed=8, coverage=75, segments=5)
    r = paving(c, cells=cells, segments=segments, randomness=100, outline=outline, rotation=30, fit=0)
    check_cells(r, c)
    nearest_gaps(r, 0, 8)                       # asserts that none overlap


def test_a_fit_larger_than_the_cells_still_works():
    r = paving(fit=20, cells=200)
    assert r.cells and max(sorted(nearest_gaps(r, 20))[:-1]) <= 20.07


@pytest.mark.parametrize("width, height", [(3000, 50), (50, 50), (3000, 2000)])
def test_unusual_frames_with_loose_cells(width, height):
    c = contour(width=width, height=height, opening_w=width - 36, opening_h=height - 36)
    r = paving(c, opening=(18, 18, width - 18, height - 18), fit=1)
    check_cells(r, c, (18, 18, width - 18, height - 18))


def test_loose_cells_can_be_stopped_while_they_are_placed():
    asked = []
    with pytest.raises(PavingStopped):
        paving(fit=0, stop=lambda: asked.append(1) or len(asked) > 20)
    assert len(asked) == 21                                  # asked all along, and obeyed at once
    assert paving(fit=0, cells=6, stop=lambda: False) == paving(fit=0, cells=6)
