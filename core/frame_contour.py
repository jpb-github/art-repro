"""The contour of the paving on the backing of the framed art: a random smooth closed curve without loops. Standard
library only and nothing of the app; generators/FramedArt/skills/framed-art-generator/scripts/f02_contour.py is an exact copy (a
test keeps them equal).

The curve is a uniform cubic B-spline with one control point per segment. It starts from a convex control polygon whose turning
angles and edge lengths are 1 plus a random deviation that grows with the randomness. Then some control points, never two
neighbours, are pushed in towards the line joining their neighbours; at high randomness they pass it, which makes concave segments
(up to about a third of the randomness the curve stays convex). The pushes are reduced until the curve, seen from the middle of the
control points, always goes round the same way: so it cannot cross itself or make a loop. The curve is then stretched so that its bounding box has the proportions of the opening,
scaled to the asked area (or as large as fits, MARGIN inside the sides) and centred on the frame. Coordinates are those of the
front view: mm, x to the right, y down from the top left corner of the frame.
"""
import math
import random
from dataclasses import dataclass

MARGIN = 2.0                     # between the contour and the inner faces of the sides
FULL_CLEARANCE = 1.0             # the same with full coverage and fitted cells
MAX_DEVIATION = 0.85             # of the turning angles and edge lengths at randomness 100
MIN_EDGE = 0.08                  # shortest edge of the control polygon, the average being about 1
MAX_TURN = 0.98 * math.pi        # a turn of 180 degrees or more would fold the polygon
DENT_CHANCE = 0.5                # of a control point to be pushed in
DENT_DEPTH = (1.0, 2.0)          # at randomness 100: least and extra depth, 1 being the line between the two neighbours
MIN_SWEEP = 0.15                 # smallest sine of the angle between the curve and the line from the middle (no near loop)
_GAUSS = ((0.5 - math.sqrt(0.15), 5 / 18), (0.5, 4 / 9), (0.5 + math.sqrt(0.15), 5 / 18))


class ContourError(ValueError):
    """No contour is possible; .param names the parameter at fault, .message says why."""

    def __init__(self, param: str, message: str):
        super().__init__("%s: %s" % (param, message))
        self.param = param
        self.message = message


@dataclass(frozen=True)
class Contour:
    points: tuple                # the control points of the periodic B-spline, one per segment
    beziers: tuple               # the same curve as cubic Bezier segments of four points each
    area: float                  # mm2 inside the curve
    coverage: float              # the area in % of the opening
    asked: float                 # the coverage asked for
    reduced: bool                # the asked coverage did not fit


def _control_polygon(segments: int, randomness: float, rng: random.Random) -> list:
    """The vertices of a random convex polygon with edges of average length about 1."""
    phase = rng.random() * 2 * math.pi
    turn_dev = [2 * rng.random() - 1 for _ in range(segments)]
    edge_dev = [2 * rng.random() - 1 for _ in range(segments)]
    amount = MAX_DEVIATION * randomness / 100
    for attempt in range(61):
        k = amount * 0.9 ** attempt if attempt < 60 else 0.0            # the last attempt is the regular polygon
        turns = [1 + k * d for d in turn_dev]
        total = sum(turns)
        turns = [t * 2 * math.pi / total for t in turns]
        angles, a = [], phase
        for t in turns:
            angles.append(a)
            a += t
        cos, sin = [math.cos(a) for a in angles], [math.sin(a) for a in angles]
        edges = [1 + k * d for d in edge_dev]
        # the smallest change of the lengths that closes the polygon (least squares on the two closing equations)
        a11, a12, a22 = sum(c * c for c in cos), sum(c * s for c, s in zip(cos, sin)), sum(s * s for s in sin)
        b1, b2 = sum(l * c for l, c in zip(edges, cos)), sum(l * s for l, s in zip(edges, sin))
        det = a11 * a22 - a12 * a12
        m1, m2 = (a22 * b1 - a12 * b2) / det, (a11 * b2 - a12 * b1) / det
        edges = [l - m1 * c - m2 * s for l, c, s in zip(edges, cos, sin)]
        if max(turns) < MAX_TURN and min(edges) > MIN_EDGE:
            break
    points, x, y = [], 0.0, 0.0
    for l, c, s in zip(edges, cos, sin):
        points.append((x, y))
        x, y = x + l * c, y + l * s
    return points


def _goes_round(points) -> bool:
    """Whether the curve of these control points always turns the same way around their middle (then it cannot cross itself)."""
    cx, cy = (sum(p[k] for p in points) / len(points) for k in (0, 1))
    for bezier in _beziers(points):
        for s in range(24):
            t = s / 24
            x, y = _at(bezier, t, 0) - cx, _at(bezier, t, 1) - cy
            dx, dy = _slope(bezier, t, 0), _slope(bezier, t, 1)
            if not x * dy - y * dx > MIN_SWEEP * math.hypot(x, y) * math.hypot(dx, dy):
                return False
    return True


def _dented(points: list, randomness: float, rng: random.Random) -> list:
    """The control polygon with some points pushed in towards (and past) the line joining their neighbours."""
    n = len(points)
    draws = [(rng.random(), i, rng.random()) for i in range(n)]
    chosen = {}
    for rank, (chance, i, extra) in enumerate(sorted(draws)):
        if (rank == 0 or chance < DENT_CHANCE) and (i - 1) % n not in chosen and (i + 1) % n not in chosen:
            chosen[i] = randomness / 100 * (DENT_DEPTH[0] + DENT_DEPTH[1] * extra)
    for attempt in range(41):
        k = 0.9 ** attempt if attempt < 40 else 0.0                      # the last attempt is the convex polygon
        out = list(points)
        for i, depth in chosen.items():
            before, after = points[i - 1], points[(i + 1) % n]
            out[i] = tuple(points[i][a] + k * depth * ((before[a] + after[a]) / 2 - points[i][a]) for a in (0, 1))
        if k == 0.0 or _goes_round(out):
            return out


def _beziers(points) -> tuple:
    n = len(points)
    out = []
    for i in range(n):
        a, b, c, d = (points[(i + j - 1) % n] for j in range(4))
        mix = lambda u, v, w: tuple((u * b[k] + v * c[k] + w * d[k]) / 6 for k in (0, 1))
        out.append((tuple((a[k] + 4 * b[k] + c[k]) / 6 for k in (0, 1)), mix(4, 2, 0), mix(2, 4, 0), mix(1, 4, 1)))
    return tuple(out)


def _at(bezier, t: float, axis: int) -> float:
    p0, p1, p2, p3 = (p[axis] for p in bezier)
    u = 1 - t
    return u ** 3 * p0 + 3 * u * u * t * p1 + 3 * u * t * t * p2 + t ** 3 * p3


def _slope(bezier, t: float, axis: int) -> float:
    p0, p1, p2, p3 = (p[axis] for p in bezier)
    u = 1 - t
    return 3 * u * u * (p1 - p0) + 6 * u * t * (p2 - p1) + 3 * t * t * (p3 - p2)


def _extent(beziers, axis: int) -> tuple:
    """The exact smallest and largest coordinate of the curve along an axis."""
    values = []
    for bezier in beziers:
        p0, p1, p2, p3 = (p[axis] for p in bezier)
        a, b, c = -p0 + 3 * p1 - 3 * p2 + p3, 2 * (p0 - 2 * p1 + p2), p1 - p0          # the derivative / 3 is a t2 + b t + c
        roots = []
        if abs(a) > 1e-12:
            disc = b * b - 4 * a * c
            if disc > 0:
                roots = [(-b + sign * math.sqrt(disc)) / (2 * a) for sign in (1, -1)]
        elif abs(b) > 1e-12:
            roots = [-c / b]
        values += [_at(bezier, t, axis) for t in [0.0] + [r for r in roots if 0 < r < 1]]
    return min(values), max(values)


def _area(beziers) -> float:
    """Green's theorem; three point Gauss is exact for the polynomial of degree 5."""
    total = 0.0
    for b in beziers:
        for t, w in _GAUSS:
            total += w * (_at(b, t, 0) * _slope(b, t, 1) - _at(b, t, 1) * _slope(b, t, 0))
    return abs(total) / 2


def full_contour(*, width: float, height: float, opening_w: float, opening_h: float, clearance: float) -> Contour:
    """The contour of full coverage: the rectangle `clearance` inside the sides, as four straight segments."""
    w, h = opening_w - 2 * clearance, opening_h - 2 * clearance
    if min(w, h) <= 0:
        raise ContourError("fit" if clearance > FULL_CLEARANCE else "border",
                           "the opening (%g x %g) leaves no room for the paving, %g inside the sides" % (opening_w, opening_h, clearance))
    x0, y0, x1, y1 = (width - w) / 2, (height - h) / 2, (width + w) / 2, (height + h) / 2
    points = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
    beziers = tuple((a, tuple((2 * a[k] + b[k]) / 3 for k in (0, 1)), tuple((a[k] + 2 * b[k]) / 3 for k in (0, 1)), b)
                    for a, b in zip(points, points[1:] + points[:1]))
    return Contour(points, beziers, w * h, 100 * w * h / (opening_w * opening_h), 100.0, False)


def plan_contour(*, width: float, height: float, opening_w: float, opening_h: float, segments: int, coverage: float,
                 randomness: float, seed: int) -> Contour:
    """The contour of this seed; raises ContourError when the opening is too small for any."""
    for name, value, lo, hi in (("segments", segments, 5, 1000), ("coverage", coverage, 1, 100), ("randomness", randomness, 0, 100)):
        if not lo <= value <= hi:                      # also refuses nan
            raise ContourError(name, "must be from %g to %g" % (lo, hi))
    if min(opening_w, opening_h) <= 2 * MARGIN:
        raise ContourError("border", "the opening (%g x %g) leaves no room for the paving, %g inside the sides" % (
            opening_w, opening_h, MARGIN))
    rng = random.Random(seed)
    points = _dented(_control_polygon(segments, randomness, rng), randomness, rng)
    curve = _beziers(points)
    (x0, x1), (y0, y1) = _extent(curve, 0), _extent(curve, 1)
    # as large as the opening, centred on the origin
    unit = [((x - (x0 + x1) / 2) * opening_w / (x1 - x0), (y - (y0 + y1) / 2) * opening_h / (y1 - y0)) for x, y in points]
    full = _area(_beziers(unit))
    wanted = math.sqrt(coverage / 100 * opening_w * opening_h / full)
    largest = min((opening_w - 2 * MARGIN) / opening_w, (opening_h - 2 * MARGIN) / opening_h)
    scale = min(wanted, largest)
    placed = tuple((width / 2 + scale * x, height / 2 + scale * y) for x, y in unit)
    area = full * scale * scale
    return Contour(placed, _beziers(placed), area, 100 * area / (opening_w * opening_h), coverage, wanted > largest)
