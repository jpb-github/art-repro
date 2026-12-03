import math
import random

import pytest

from core.frame_contour import plan_contour
from core.height_map import ORDERS, STYLES, HeightError, plan_height_map, plan_regions


def contour(width=300, height=200, **changes):
    return plan_contour(**{**dict(width=width, height=height, opening_w=width - 36, opening_h=height - 36, segments=8, coverage=50,
                                  randomness=40, seed=1), **changes})


def regions(c=None, style="curved cuts", count=8, seed=1):
    return plan_regions((c or contour()).beziers, style, count, random.Random(seed))


def points(r, wanted=None):
    """(x, y, region) of the points inside (of one region)."""
    return [(r.x0 + (i % r.cols + 0.5) * r.step, r.y0 + (i // r.cols + 0.5) * r.step, n)
            for i, n in enumerate(r.region) if n >= 0 and (wanted is None or n == wanted)]


def centre(pts):
    return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)


def connected(r):
    seen, todo = {0}, [0]
    while todo:
        a = todo.pop()
        for pair in r.touching:
            if a in pair:
                for b in pair:
                    if b not in seen:
                        seen.add(b)
                        todo.append(b)
    return len(seen) == len(r.rank)


def test_the_styles():
    assert STYLES == ("curved cuts", "radial", "spiral", "curved bands", "rings", "patches")


@pytest.mark.parametrize("style", STYLES)
@pytest.mark.parametrize("count", [2, 8, 40])
def test_every_style_gives_the_asked_regions_over_the_inside_of_the_contour(style, count):
    c = contour()
    r = regions(c, style, count)
    sizes = [sum(1 for n in r.region if n == k) for k in range(count)]
    assert len(r.region) == r.cols * r.rows and set(r.region) == set(range(-1, count)) and len(r.rank) == count
    assert min(sizes) >= 3
    assert sum(sizes) * r.step ** 2 == pytest.approx(c.area, rel=0.02)
    assert connected(r) and all(a < b for a, b in r.touching)


@pytest.mark.parametrize("style", STYLES)
def test_a_seed_fixes_the_regions_and_regions_are_of_comparable_sizes(style):
    assert regions(style=style, seed=4) == regions(style=style, seed=4)
    assert regions(style=style, seed=4).region != regions(style=style, seed=5).region
    for seed in (1, 2, 3):
        r = regions(style=style, count=6, seed=seed)
        sizes = [sum(1 for n in r.region if n == k) for k in range(6)]
        if style != "rings":                              # the middle one of the rings is small by nature
            assert min(sizes) > sum(sizes) / 6 / 4


@pytest.mark.parametrize("style", STYLES)
@pytest.mark.parametrize("shape", [dict(randomness=100, seed=8, coverage=75, segments=5), dict(width=3000, height=50),
                                   dict(width=50, height=50), dict(width=3000, height=2000)])
def test_awkward_contours(style, shape):
    c = contour(**shape)
    r = regions(c, style, 40)
    assert set(r.region) == set(range(-1, 40)) and 1000 < sum(1 for n in r.region if n >= 0) < 60000


def test_rings_go_from_the_middle_outwards_and_follow_the_contour():
    c = contour()
    r = regions(c, "rings", 5)
    mid = centre(points(r))
    inner = centre(points(r, 0))
    assert math.dist(inner, mid) < 8
    reach = [max(math.dist(p[:2], mid) for p in points(r, k)) for k in range(5)]
    assert reach == sorted(reach)
    assert {(0, 1), (1, 2), (2, 3), (3, 4)} == r.touching
    assert r.rank == tuple(sorted(r.rank, reverse=True))  # the middle ranks highest


@pytest.mark.parametrize("style", ["radial", "spiral"])
def test_sectors_all_come_to_the_middle(style):
    r = regions(style=style, count=7)
    mid = centre(points(r))
    for k in range(7):
        assert min(math.dist(p[:2], mid) for p in points(r, k)) < 6


def test_spiral_borders_wind_and_radial_ones_do_not():
    def turn(style):
        """How far the direction of region 0 turns from near the middle to near the edge."""
        r = regions(style=style, count=4, seed=2)
        mid = centre(points(r))
        direction = []
        for low, high in ((3, 15), (35, 50)):
            pts = [p for p in points(r, 0) if low < math.dist(p[:2], mid) < high]
            x, y = centre(pts)
            direction.append(math.atan2(y - mid[1], x - mid[0]))
        return abs((direction[1] - direction[0] + math.pi) % (2 * math.pi) - math.pi)

    assert turn("radial") < 0.4 < turn("spiral")


def test_bands_lie_side_by_side():
    r = regions(style="curved bands", count=6)
    assert {(k, k + 1) for k in range(5)} <= r.touching and len(r.touching) <= 7
    assert r.rank == tuple(sorted(r.rank))


# ---- levels and smoothing ----

def height_map(c=None, **changes):
    c = c or contour()
    return plan_height_map(contour_beziers=c.beziers, **{**dict(style="curved cuts", order="neighbours close", height_min=5,
                                                                height_max=25, steps=3, regions=8, smoothness=0, seed=1), **changes})


def inside_values(m):
    return [v for v in m.values if v is not None]


def steps_between(m):
    """The level steps between the heights of the regions that touch."""
    return [abs(m.region_levels[a] - m.region_levels[b]) for a, b in m.touching]


def test_the_levels_go_from_min_to_max_in_equal_steps():
    assert height_map().levels == (5, 10, 15, 20, 25)
    assert height_map(steps=0).levels == (5, 25)
    assert height_map(height_min=25, height_max=25).levels == (25,)
    assert height_map(height_min=1, height_max=2, steps=2).levels == pytest.approx((1, 4 / 3, 5 / 3, 2))


@pytest.mark.parametrize("style", STYLES)
@pytest.mark.parametrize("order", ORDERS)
def test_without_smoothing_every_point_has_a_level_and_nothing_outside_the_contour(style, order):
    c = contour()
    m = height_map(c, style=style, order=order)
    assert set(inside_values(m)) <= set(m.levels) and len(set(inside_values(m))) >= 3
    assert len(m.values) == m.cols * m.rows and len(inside_values(m)) * m.step ** 2 == pytest.approx(c.area, rel=0.02)
    assert m.regions == 8 and len(m.region_levels) == 8


@pytest.mark.parametrize("seed", range(1, 9))
def test_random_levels_always_use_the_min_and_the_max(seed):
    m = height_map(order="random", regions=3, steps=10, seed=seed)
    assert {0, 11} <= set(m.region_levels)


@pytest.mark.parametrize("style", STYLES)
def test_neighbours_close_differ_by_one_step_at_most(style):
    for seed in range(1, 6):
        m = height_map(style=style, regions=20, steps=3, seed=seed)
        assert max(steps_between(m)) <= 1 and len(set(m.region_levels)) >= 3
    assert max(max(steps_between(height_map(order="random", regions=20, seed=s))) for s in range(1, 6)) >= 3


def test_ordered_levels_follow_the_rank_of_the_regions():
    rings = height_map(style="rings", order="ordered", regions=5)
    assert rings.region_levels == (4, 3, 2, 1, 0)
    bands = height_map(style="curved bands", order="ordered", regions=5)
    assert bands.region_levels == (0, 1, 2, 3, 4)
    many = height_map(style="radial", order="ordered", regions=9, steps=0)
    assert many.region_levels == tuple(sorted(many.region_levels)) and set(many.region_levels) == {0, 1}


def jumps(m):
    """The largest height difference between points side by side."""
    pairs = [(m.values[i], m.values[i + 1]) for i in range(len(m.values) - 1) if (i + 1) % m.cols]
    return max(abs(a - b) for a, b in pairs if a is not None and b is not None)


@pytest.mark.parametrize("style", STYLES)
def test_smoothing_softens_the_transitions_within_min_and_max(style):
    hard, soft, softest = (height_map(style=style, order="random", smoothness=s) for s in (0, 30, 100))
    assert jumps(hard) >= 5 and jumps(softest) < jumps(soft) < jumps(hard)
    assert jumps(softest) < 2
    for m in (soft, softest):
        assert 5 - 1e-9 <= min(inside_values(m)) and max(inside_values(m)) <= 25 + 1e-9
        assert [v is None for v in m.values] == [v is None for v in hard.values]
    assert len(set(inside_values(soft))) > 20


def test_the_outside_is_not_mixed_in():
    m = height_map(height_min=20, height_max=20, smoothness=100)
    assert set(round(v, 9) for v in inside_values(m)) == {20}


def test_the_height_at_a_point():
    m = height_map(style="rings", order="ordered", regions=5)
    assert m.height_at(150, 100) == 25
    assert m.height_at(2, 2) is None and m.height_at(-500, 100) is None


def test_a_seed_fixes_the_map():
    assert height_map(seed=3, smoothness=50) == height_map(seed=3, smoothness=50)
    assert height_map(seed=3).values != height_map(seed=4).values


@pytest.mark.parametrize("changes, param", [(dict(height_max=4), "height_max"), (dict(height_min=-1), "height_min"),
                                            (dict(height_max=101), "height_max"), (dict(height_min=float("nan")), "height_min"),
                                            (dict(steps=21), "height_steps"), (dict(regions=1), "map_regions"),
                                            (dict(regions=41), "map_regions"), (dict(smoothness=101), "map_smoothness"),
                                            (dict(style="waves"), "map_style"), (dict(order="down"), "map_order")])
def test_values_that_cannot_be_used_are_named(changes, param):
    with pytest.raises(HeightError) as e:
        height_map(**changes)
    assert e.value.param == param


@pytest.mark.parametrize("changes", [dict(regions=40, smoothness=100), dict(regions=2, steps=20), dict(regions=2, steps=0)])
def test_extremes(changes):
    for style in STYLES:
        m = height_map(style=style, **changes)
        assert 5 <= min(inside_values(m)) <= max(inside_values(m)) <= 25


# not asked of curved cuts and patches: of three regions that all touch, within one step, two must have the same level
@pytest.mark.parametrize("style", ["curved bands", "rings", "radial", "spiral"])
def test_neighbours_close_rarely_gives_touching_regions_the_same_level(style):
    same = total = 0
    for seed in range(1, 11):
        d = steps_between(height_map(style=style, regions=8, steps=3, seed=seed))
        same, total = same + d.count(0), total + len(d)
    assert same < 0.2 * total
