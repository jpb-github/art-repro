import math
import statistics

import pytest

from core.frame_contour import MARGIN, ContourError, plan_contour

DEFAULTS = dict(width=300, height=200, opening_w=264, opening_h=164, segments=8, coverage=50, randomness=40, seed=1)


def contour(**changes):
    return plan_contour(**{**DEFAULTS, **changes})


def walk(c, steps=40):
    """(point, first derivative, second derivative) along the curve."""
    for p0, p1, p2, p3 in c.beziers:
        for s in range(steps):
            t = s / steps
            u = 1 - t
            point = tuple(u ** 3 * p0[i] + 3 * u * u * t * p1[i] + 3 * u * t * t * p2[i] + t ** 3 * p3[i] for i in (0, 1))
            d = tuple(3 * u * u * (p1[i] - p0[i]) + 6 * u * t * (p2[i] - p1[i]) + 3 * t * t * (p3[i] - p2[i]) for i in (0, 1))
            e = tuple(6 * u * (p2[i] - 2 * p1[i] + p0[i]) + 6 * t * (p3[i] - 2 * p2[i] + p1[i]) for i in (0, 1))
            yield point, d, e


def curvatures(c):
    return [(d[0] * e[1] - d[1] * e[0]) / math.hypot(*d) ** 3 for _, d, e in walk(c)]


def turning(c):
    angles = [math.atan2(d[1], d[0]) for _, d, _ in walk(c)]
    return sum((b - a + math.pi) % (2 * math.pi) - math.pi for a, b in zip(angles, angles[1:] + angles[:1]))


def crosses_itself(c, steps=12):
    """Whether two non neighbouring pieces of the curve (as a fine polyline) cross."""
    pts = [p for p, _, _ in walk(c, steps)]
    edges = list(zip(pts, pts[1:] + pts[:1]))
    side = lambda a, b, p: (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])
    for i, (a, b) in enumerate(edges):
        for j in range(i + 2, len(edges)):
            if i == 0 and j == len(edges) - 1:
                continue
            p, q = edges[j]
            if side(a, b, p) * side(a, b, q) < 0 and side(p, q, a) * side(p, q, b) < 0:
                return True
    return False


def is_concave(c):
    k = curvatures(c)
    return min(k) < 0 < max(k)


def check_shape(c, segments, width=300, height=200, opening_w=264, opening_h=164):
    assert len(c.points) == len(c.beziers) == segments
    for a, b in zip(c.beziers, c.beziers[1:] + c.beziers[:1]):
        assert a[3] == pytest.approx(b[0], abs=1e-9)                        # closed and continuous
    assert not crosses_itself(c)                                            # no loop
    assert abs(turning(c)) == pytest.approx(2 * math.pi, abs=1e-6)          # one turn in all
    xs, ys = zip(*(p for p, _, _ in walk(c, 200)))
    assert min(xs) >= (width - opening_w) / 2 + MARGIN - 1e-3 and max(xs) <= (width + opening_w) / 2 - MARGIN + 1e-3
    assert min(ys) >= (height - opening_h) / 2 + MARGIN - 1e-3 and max(ys) <= (height + opening_h) / 2 - MARGIN + 1e-3
    assert (min(xs) + max(xs)) / 2 == pytest.approx(width / 2, abs=0.05)
    assert (min(ys) + max(ys)) / 2 == pytest.approx(height / 2, abs=0.05)
    assert (max(xs) - min(xs)) / (max(ys) - min(ys)) == pytest.approx(opening_w / opening_h, rel=1e-3)
    pts = [p for p, _, _ in walk(c, 200)]
    area = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))) / 2
    assert c.area == pytest.approx(area, rel=1e-4)
    assert c.coverage == pytest.approx(100 * c.area / (opening_w * opening_h))


def test_a_seed_fixes_the_contour():
    assert contour(seed=123) == contour(seed=123)
    assert contour(seed=123).points != contour(seed=124).points


@pytest.mark.parametrize("segments", [5, 8, 24])
@pytest.mark.parametrize("randomness", [0, 100])
@pytest.mark.parametrize("coverage", [10, 75])
def test_every_draw_is_closed_without_loops_and_inside_the_margin(segments, randomness, coverage):
    for seed in list(range(25)) + [999999]:
        c = contour(segments=segments, randomness=randomness, coverage=coverage, seed=seed)
        check_shape(c, segments)
        if c.reduced:
            assert c.coverage < coverage
        else:
            assert c.coverage == pytest.approx(coverage)


def test_a_coverage_that_does_not_fit_is_reduced_to_the_largest_that_does():
    c = contour(segments=5, randomness=100, coverage=75, seed=3)
    assert c.reduced and c.asked == 75 and c.coverage < 75
    xs, ys = zip(*(p for p, _, _ in walk(c, 200)))
    assert max(ys) - min(ys) == pytest.approx(164 - 2 * MARGIN, abs=0.01)


def test_the_default_coverage_fits():
    assert not contour().reduced and contour().coverage == pytest.approx(50)


def test_no_randomness_is_close_to_an_ellipse_and_full_randomness_is_much_more_uneven():
    c = contour(randomness=0)
    xs, ys = zip(*(p for p, _, _ in walk(c, 200)))
    a, b = (max(xs) - min(xs)) / 2, (max(ys) - min(ys)) / 2
    assert all(math.hypot((p[0] - 150) / a, (p[1] - 100) / b) == pytest.approx(1, abs=0.02) for p, _, _ in walk(c))

    def unevenness(randomness):
        out = []
        for seed in range(40):
            k = [abs(v) for v in curvatures(contour(randomness=randomness, seed=seed))]
            out.append(max(k) / min(k))
        return statistics.median(out)

    assert unevenness(100) > 3 * unevenness(0)


def test_a_very_elongated_opening_still_gets_a_contour():
    c = contour(width=3000, height=50, opening_w=2964, opening_h=14, coverage=75, randomness=100)
    check_shape(c, 8, 3000, 50, 2964, 14)
    assert c.reduced


@pytest.mark.parametrize("opening", [(4, 100), (100, 3)])
def test_an_opening_with_nothing_inside_the_margin_is_refused_under_border(opening):
    with pytest.raises(ContourError) as e:
        contour(opening_w=opening[0], opening_h=opening[1])
    assert e.value.param == "border"


@pytest.mark.parametrize("change, param", [({"segments": 2}, "segments"), ({"coverage": 0}, "coverage"),
                                           ({"coverage": float("nan")}, "coverage"), ({"randomness": 150}, "randomness")])
def test_values_that_make_no_sense_are_refused(change, param):
    with pytest.raises(ContourError) as e:
        contour(**change)
    assert e.value.param == param


@pytest.mark.parametrize("segments", [5, 8, 16, 24])
def test_low_randomness_stays_convex(segments):
    assert not any(is_concave(contour(segments=segments, randomness=r, seed=s)) for r in (0, 15, 30) for s in range(30))


@pytest.mark.parametrize("segments", [5, 8, 16, 24])
def test_full_randomness_makes_concave_segments(segments):
    shapes = [contour(segments=segments, randomness=100, seed=s) for s in range(60)]
    assert sum(is_concave(c) for c in shapes) >= 50                  # with 5 segments about 1 draw in 10 stays convex
    assert not any(crosses_itself(c) for c in shapes)


def test_concavity_grows_with_the_randomness():
    count = lambda r: sum(is_concave(contour(randomness=r, seed=s)) for s in range(60))
    assert count(30) == 0 < count(60) < count(100) + 1
