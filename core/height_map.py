"""The height map of the paving of the framed art: the inside of the contour divided in regions, a height level for each, smooth
transitions. Standard library only, never imports app/; generators/FramedArt/skills/framed-art-generator/scripts/f04_heights.py is
an exact copy (a test keeps them equal).

Everything is done on a grid of about POINTS points over the bounding box of the contour, in the coordinates of the front view
(mm, y down): point (column, row) is at (x0 + (column + 0.5) step, y0 + (row + 0.5) step). A style says which region each point
inside the contour belongs to. Most of them give each point a number and cut the points, sorted by it, in groups of unequal size:
so every region has its points whatever the shape of the contour.

The levels are the min height, the max height and `steps` heights equally spaced between them. Order "random": any region any
level, min and max both used; "neighbours close": random, regions that touch at most one step apart; "ordered": by the rank of the
regions. The transitions are then blurred, over a width that at smoothness 100 is about the size of a region; points outside the
contour take no part.
"""
import math
import random
from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from itertools import accumulate

try:
    from core.frame_paving import _spans, flatten
except ImportError:                                  # the copy in the generator folder
    from f03_paving import _spans, flatten

STYLES = ("curved cuts", "radial", "spiral", "curved bands", "rings", "patches")
ORDERS = ("random", "neighbours close", "ordered")
BORDER = 0.15                   # regions touch when their common border is at least this share of the side of a region
POINTS = 40000                  # of the grid, about, whatever the size of the contour


class HeightError(ValueError):
    """A value the height map cannot use; .param names the parameter at fault, .message says why."""

    def __init__(self, param: str, message: str):
        super().__init__("%s: %s" % (param, message))
        self.param = param
        self.message = message


@dataclass(frozen=True)
class Regions:
    x0: float
    y0: float
    step: float
    cols: int
    rows: int
    region: tuple               # of every point, row by row: the number of its region, -1 outside the contour
    rank: tuple                 # of every region: where it comes when levels are ordered (higher rank, higher level)
    touching: frozenset         # the pairs (a, b), a < b, of regions that touch


@dataclass(frozen=True)
class _Inside:
    """The points of the grid inside the contour."""
    x: list
    y: list
    middle: tuple
    half: tuple                 # half the width and half the height of the bounding box


def _grid(beziers) -> tuple:
    outline = flatten(beziers, 24)
    xs, ys = zip(*outline)
    width, height = max(xs) - min(xs), max(ys) - min(ys)
    step = math.sqrt(width * height / POINTS)
    cols, rows = math.ceil(width / step), math.ceil(height / step)
    x0, y0 = min(xs), min(ys)
    at = []                                                    # the numbers of the points inside
    for row in range(rows):
        for a, b in _spans(outline, y0 + (row + 0.5) * step):
            first, last = math.ceil((a - x0) / step - 0.5), math.floor((b - x0) / step - 0.5)
            at += range(row * cols + max(first, 0), row * cols + min(last, cols - 1) + 1)
    x = [x0 + (i % cols + 0.5) * step for i in at]
    y = [y0 + (i // cols + 0.5) * step for i in at]
    inside = _Inside(x, y, (sum(x) / len(x), sum(y) / len(y)), (width / 2, height / 2))
    return outline, x0, y0, step, cols, rows, at, inside


def _split(items: list, keys, weights: list) -> list:
    """The items sorted by their key and cut in len(weights) groups, of sizes about proportional to the weights, none empty."""
    order = sorted(items, key=keys.__getitem__)
    n, k, total = len(order), len(weights), sum(weights)
    groups, start, so_far = [], 0, 0.0
    for i, w in enumerate(weights):
        so_far += w
        end = min(max(round(n * so_far / total), start + 1), n - (k - 1 - i))
        groups.append(order[start:end])
        start = end
    return groups


def _uneven(count: int, rng: random.Random) -> list:
    return [0.6 + 0.8 * rng.random() for _ in range(count)]


def _labels(groups: list, n: int) -> list:
    out = [0] * n
    for number, group in enumerate(groups):
        for i in group:
            out[i] = number
    return out


# every style: (inside, outline, count, rng) -> (region of each inside point, rank of each region)

def _sectors(p: _Inside, count: int, rng: random.Random, twist: float) -> tuple:
    (mx, my), (hx, hy) = p.middle, p.half
    start = rng.random() * 2 * math.pi
    keys = []
    for x, y in zip(p.x, p.y):
        u, v = (x - mx) / hx, (y - my) / hy                    # in a long shape the sectors still get comparable areas
        keys.append((math.atan2(v, u) - twist * math.hypot(u, v) - start) % (2 * math.pi))
    groups = _split(range(len(keys)), keys, _uneven(count, rng))
    return _labels(groups, len(keys)), tuple(range(count))     # ordered: rising going round


def _radial(p, outline, count, rng):
    return _sectors(p, count, rng, 0.0)


def _spiral(p, outline, count, rng):
    return _sectors(p, count, rng, (2.5 + 2.0 * rng.random()) * (1 if rng.random() < 0.5 else -1))


def _bands(p, outline, count, rng):
    angle = rng.random() * math.pi
    cos, sin = math.cos(angle), math.sin(angle)
    along = [x * cos + y * sin for x, y in zip(p.x, p.y)]
    across = [y * cos - x * sin for x, y in zip(p.x, p.y)]
    width = (max(along) - min(along)) / count
    length = max(max(across) - min(across), p.half[1] / 2) * (0.6 + 0.8 * rng.random())
    sway, phase = width * (0.4 + 0.6 * rng.random()), rng.random() * 2 * math.pi
    keys = [a + sway * math.sin(2 * math.pi * c / length + phase) for a, c in zip(along, across)]
    groups = _split(range(len(keys)), keys, _uneven(count, rng))
    return _labels(groups, len(keys)), tuple(range(count))     # ordered: rising from one side to the other


def _rings(p, outline, count, rng):
    mx, my = p.middle
    reach = []                                                  # distance to the contour, degree by degree
    for degree in range(360):
        ux, uy = math.cos(math.radians(degree)), math.sin(math.radians(degree))
        far = 0.0
        for (ax, ay), (bx, by) in zip(outline, outline[1:] + outline[:1]):
            da, db = (ay - my) * ux - (ax - mx) * uy, (by - my) * ux - (bx - mx) * uy
            if (da > 0) != (db > 0):
                t = da / (da - db)
                far = max(far, (ax + t * (bx - ax) - mx) * ux + (ay + t * (by - ay) - my) * uy)
        reach.append(far)
    keys = []
    for x, y in zip(p.x, p.y):
        angle = math.degrees(math.atan2(y - my, x - mx)) % 360
        i = int(angle) % 360
        far = reach[i] + (reach[(i + 1) % 360] - reach[i]) * (angle - int(angle))
        keys.append(math.hypot(x - mx, y - my) / far if far > 0 else 1.0)
    weights = [(2 * i + 1) * (0.8 + 0.4 * rng.random()) for i in range(count)]      # rings of about the same width
    return _labels(_split(range(len(keys)), keys, weights), len(keys)), tuple(-i for i in range(count))     # the middle highest


def _cuts(p, outline, count, rng):
    pieces = [list(range(len(p.x)))]
    keys = [0.0] * len(p.x)
    while len(pieces) < count:
        piece = pieces.pop(max(range(len(pieces)), key=lambda i: len(pieces[i])))
        mx, my = sum(p.x[i] for i in piece) / len(piece), sum(p.y[i] for i in piece) / len(piece)
        xx = sum((p.x[i] - mx) ** 2 for i in piece)
        yy = sum((p.y[i] - my) ** 2 for i in piece)
        xy = sum((p.x[i] - mx) * (p.y[i] - my) for i in piece)
        angle = 0.5 * math.atan2(2 * xy, xx - yy) + 0.9 * (rng.random() - 0.5)       # cut across the length of the piece
        cos, sin = math.cos(angle), math.sin(angle)
        across = {i: (p.y[i] - my) * cos - (p.x[i] - mx) * sin for i in piece}
        length = max(max(across.values()) - min(across.values()), 1e-9)
        bend, sway, phase = rng.random() - 0.5, 0.04 * rng.random() * length, rng.random() * 2 * math.pi
        for i in piece:
            c = across[i]
            keys[i] = (p.x[i] - mx) * cos + (p.y[i] - my) * sin + bend * c * c / length + sway * math.sin(7 * c / length + phase)
        share = 0.35 + 0.3 * rng.random()
        pieces += _split(piece, keys, [share, 1 - share])
    angle = rng.random() * 2 * math.pi
    cos, sin = math.cos(angle), math.sin(angle)
    rank = tuple(sum(p.x[i] * cos + p.y[i] * sin for i in piece) / len(piece) for piece in pieces)      # rising to one side
    return _labels(pieces, len(p.x)), rank


def _patches(p, outline, count, rng):
    n = len(p.x)
    seeds = [int(rng.random() * n)]
    nearest = [math.inf] * n
    while len(seeds) < count:
        last = seeds[-1]
        nearest = [min(d, (x - p.x[last]) ** 2 + (y - p.y[last]) ** 2) for d, x, y in zip(nearest, p.x, p.y)]
        tried = [int(rng.random() * n) for _ in range(40)]
        seeds.append(max(tried + [max(range(n), key=nearest.__getitem__)] * (max(nearest[i] for i in tried) == 0),
                         key=nearest.__getitem__))
    spacing = math.sqrt(4 * p.half[0] * p.half[1] * 0.75 / count)
    sway, wave = 0.18 * spacing, math.pi / spacing
    a, b = rng.random() * 2 * math.pi, rng.random() * 2 * math.pi
    at = [(p.x[i], p.y[i]) for i in seeds]
    wx = [x + sway * math.sin(wave * y + a) for x, y in zip(p.x, p.y)]                   # rounded, irregular borders
    wy = [y + sway * math.sin(wave * x + b) for x, y in zip(p.x, p.y)]
    order = sorted(range(n), key=wx.__getitem__)
    sx, sy = [wx[i] for i in order], [wy[i] for i in order]
    labels, best = [0] * n, [math.inf] * n

    def claim(k, first, last):
        cx, cy = at[k]
        distance = [(x - cx) * (x - cx) + (y - cy) * (y - cy) for x, y in zip(sx[first:last], sy[first:last])]
        for i, d in enumerate(distance, first):
            if d < best[i]:
                best[i], labels[i] = d, k

    reach = 1.5 * spacing                                       # each seed looks at the points this near along x
    for k in range(count):
        claim(k, bisect_left(sx, at[k][0] - reach), bisect_right(sx, at[k][0] + reach))
    far = [i for i in range(n) if best[i] > reach * reach]     # a seed outside their stretch may be nearer
    for i in far:
        best[i], labels[i] = min(((sx[i] - cx) ** 2 + (sy[i] - cy) ** 2, k) for k, (cx, cy) in enumerate(at))
    unsorted = [0] * n
    for i, label in zip(order, labels):
        unsorted[i] = label
    labels = unsorted
    for k, i in enumerate(seeds):
        labels[i] = k                                           # none is empty
    return labels, tuple(-math.dist(s, p.middle) for s in at)  # ordered: the middle highest


_STYLES = dict(zip(STYLES, (_cuts, _radial, _spiral, _bands, _rings, _patches)))


def _touching(border: dict, count: int, points: int) -> frozenset:
    """The pairs with a long enough common border; longer borders first are added until every region is linked to the others."""
    least = max(3.0, BORDER * math.sqrt(points / count))
    group = list(range(count))

    def root(a):
        while group[a] != a:
            group[a] = group[group[a]]
            a = group[a]
        return a

    out = set()
    for pair, length in sorted(border.items(), key=lambda item: (-item[1], item[0])):
        a, b = root(pair[0]), root(pair[1])
        if length >= least or a != b:
            out.add(pair)
            group[a] = b
    return frozenset(out)


def plan_regions(contour_beziers, style: str, count: int, rng: random.Random) -> Regions:
    """The inside of the contour divided in `count` regions in this style."""
    outline, x0, y0, step, cols, rows, at, inside = _grid(contour_beziers)
    labels, rank = _STYLES[style](inside, outline, count, rng)
    region = [-1] * (cols * rows)
    for i, label in zip(at, labels):
        region[i] = label
    border = {}
    for i in at:
        a = region[i]
        for j in ((i + 1) if (i + 1) % cols else None, i + cols):
            if j is not None and j < len(region) and region[j] >= 0 and region[j] != a:
                pair = (min(a, region[j]), max(a, region[j]))
                border[pair] = border.get(pair, 0) + 1
    return Regions(x0, y0, step, cols, rows, tuple(region), rank, _touching(border, count, len(at)))


@dataclass(frozen=True)
class HeightMap:
    x0: float
    y0: float
    step: float
    cols: int
    rows: int
    values: tuple               # the height in mm of every point, row by row; None outside the contour
    levels: tuple               # the heights that regions can have, from min to max
    regions: int
    region_levels: tuple        # of every region: the number of its level
    touching: frozenset

    def height_at(self, x: float, y: float) -> float | None:
        col, row = math.floor((x - self.x0) / self.step), math.floor((y - self.y0) / self.step)
        if not (0 <= col < self.cols and 0 <= row < self.rows):
            return None
        return self.values[row * self.cols + col]


def _random_levels(r: Regions, top: int, rng: random.Random) -> list:
    n = len(r.rank)
    out = [int(rng.random() * (top + 1)) for _ in range(n)]
    low = int(rng.random() * n)
    out[low], out[(low + 1 + int(rng.random() * (n - 1))) % n] = 0, top
    return out


def _close_levels(r: Regions, top: int, rng: random.Random) -> list:
    """Random levels that differ by one step at most between regions that touch: each region keeps the range that the levels
    already given leave it (a level for every region can then always be found)."""
    n = len(r.rank)
    near = [[] for _ in range(n)]
    for a, b in sorted(r.touching):
        near[a].append(b)
        near[b].append(a)

    def distances(start):
        out, todo = {start: 0}, [start]
        for a in todo:
            for b in near[a]:
                if b not in out:
                    out[b] = out[a] + 1
                    todo.append(b)
        return out

    low, high, out = [0] * n, [top] * n, [None] * n

    def give(region, level):
        out[region] = level
        for other, d in distances(region).items():
            low[other], high[other] = max(low[other], level - d), min(high[other], level + d)

    first = int(rng.random() * n)
    end = top if rng.random() < 0.5 else 0
    give(first, end)
    from_first = distances(first)
    far = max(from_first, key=from_first.__getitem__)
    give(far, low[far] if end == top else high[far])               # as far from the first as it can be
    for _, region in sorted((rng.random(), k) for k in range(n)):
        if out[region] is None:
            taken = {out[other] for other in near[region]}
            free = [v for v in range(low[region], high[region] + 1) if v not in taken]     # else neighbours merge into one
            free = free or list(range(low[region], high[region] + 1))
            give(region, free[int(rng.random() * len(free))])
    return out


def _ordered_levels(r: Regions, top: int, rng: random.Random) -> list:
    n = len(r.rank)
    out = [0] * n
    for place, region in enumerate(sorted(range(n), key=r.rank.__getitem__)):
        out[region] = round(place * top / (n - 1))
    return out


_ORDERS = dict(zip(ORDERS, (_random_levels, _close_levels, _ordered_levels)))


def _box(line: list, radius: int) -> list:
    total, n = [0.0, *accumulate(line)], len(line)
    return [total[min(i + radius + 1, n)] - total[max(i - radius, 0)] for i in range(n)]


def _blur(values: list, cols: int, radius: int) -> list:
    """Three box sums along the rows and the columns: close to a Gaussian."""
    lines = [values[i:i + cols] for i in range(0, len(values), cols)]
    for _ in range(3):
        lines = [_box(line, radius) for line in lines]
        lines = [list(line) for line in zip(*[_box(column, radius) for column in zip(*lines)])]
    return [v for line in lines for v in line]


def check_values(style, order, height_min, height_max, steps, regions, smoothness) -> None:
    for name, value, lo, hi in (("height_min", height_min, 0, 100), ("height_max", height_max, 0, 100),
                                ("height_steps", steps, 0, 20), ("map_regions", regions, 2, 40),
                                ("map_smoothness", smoothness, 0, 100)):
        if not lo <= value <= hi:                      # also refuses nan
            raise HeightError(name, "must be from %g to %g" % (lo, hi))
    if height_max < height_min:
        raise HeightError("height_max", "must not be less than the min height (%g)" % height_min)
    if style not in STYLES:
        raise HeightError("map_style", "must be one of %s" % ", ".join(STYLES))
    if order not in ORDERS:
        raise HeightError("map_order", "must be one of %s" % ", ".join(ORDERS))


def plan_height_map(*, contour_beziers, style: str, order: str, height_min: float, height_max: float, steps: int, regions: int,
                    smoothness: float, seed: int) -> HeightMap:
    """The height map of this seed inside the contour; raises HeightError naming the parameter at fault."""
    check_values(style, order, height_min, height_max, steps, regions, smoothness)
    rng = random.Random(seed)
    r = plan_regions(contour_beziers, style, regions, rng)
    if height_max == height_min:
        levels = (height_min,)
    else:
        levels = tuple(height_min + (height_max - height_min) * i / (steps + 1) for i in range(steps + 1)) + (height_max,)
    given = _ORDERS[order](r, len(levels) - 1, rng)
    values = [levels[given[n]] if n >= 0 else None for n in r.region]
    if smoothness > 0 and height_max > height_min:
        inside = sum(1 for n in r.region if n >= 0)
        radius = max(1, round(smoothness / 100 * math.sqrt(inside / regions) / 4))
        total = _blur([v if v is not None else 0.0 for v in values], r.cols, radius)
        weight = _blur([0.0 if v is None else 1.0 for v in values], r.cols, radius)
        values = [None if v is None else min(max(t / w, height_min), height_max) for v, t, w in zip(values, total, weight)]
    return HeightMap(r.x0, r.y0, r.step, r.cols, r.rows, tuple(values), levels, regions, tuple(given), r.touching)
