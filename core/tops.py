"""The top shapes of the paving elements: their names and what every element draws at random from the tops seed. Standard library
only; generators/FramedArt/skills/framed-art-generator/scripts/f07_tops.py is an exact copy (a test keeps them equal). The solids
themselves are made by the generator (f08_shapes.py).

Coordinates are those of the outline the caller gives; heights are measured from the front of the backing towards the front.
"""
import math
import random
import re
from dataclasses import dataclass

SHAPES = ("flat", "oblique", "faceted", "rounded", "funnel", "beveled", "follow map", "dish", "tube cluster")
RANDOM_SHAPES = ("oblique", "faceted", "rounded", "funnel", "dish", "tube cluster")       # those that use the tops seed
BORDER_EDGES = ("flat", "rounded")
CAP = 0.7                       # cuts, funnels, dishes and cups never take more than this share of the height
MOST_CUPS = 150                 # in one element of a tube cluster; one that would need more gets larger cups
REPORT = "tops %s: %d elements, %d reduced, %d left flat, %d with a slightly changed outline"      # a line of a build
_REPORT = re.compile(r"^tops [a-z ]+: (\d+) elements, (\d+) reduced, (\d+) left flat", re.MULTILINE)


def note_of(log: str) -> str:
    """What the app says after saving a model: how many elements could not take the shape as asked; "" when all did."""
    found = _REPORT.search(log)
    if not found:
        return ""
    elements, reduced, flat = (int(v) for v in found.groups())
    if reduced:
        return "Tops: %d of %d elements reduced%s" % (reduced, elements, ", %d left flat" % flat if flat else "")
    return "Tops: %d of %d elements left flat" % (flat, elements) if flat else ""


@dataclass(frozen=True)
class Cut:
    """A plane through the top: beyond p . (nx, ny) = start the element is no higher than height - slope * (p . n - start)."""
    nx: float
    ny: float
    start: float
    slope: float


@dataclass(frozen=True)
class Dome:
    """Where the top of a rounded element is, and how the curve falls from it: turned by `angle`, `oval` times narrower across."""
    cx: float
    cy: float
    angle: float
    oval: float


def _draws(seed: int, number: int, what: str) -> random.Random:
    return random.Random("%d %d %s" % (seed, number, what))


def cuts(shape: str, polygon, peak, height: float, *, angle: float, facets: int, depth: float, seed: int, number: int) -> tuple:
    """The cuts of the element `number`. "oblique": one plane sloping down from one side, at a third of `angle` degrees or more;
    "faceted": `facets` planes, each starting somewhere across the element, no deeper than `depth`, and none cutting at `peak`
    (a point inside), which stays at the height."""
    rng = _draws(seed, number, shape)
    out = []
    for _ in range(1 if shape == "oblique" else facets):
        turn = rng.uniform(0, 2 * math.pi)
        nx, ny = math.cos(turn), math.sin(turn)
        along = [x * nx + y * ny for x, y in polygon]
        if shape == "oblique":
            near, far = min(along), max(along)
            slope = math.tan(math.radians(rng.uniform(angle / 3, angle)))
            out.append(Cut(nx, ny, near, min(slope, CAP * height / (far - near))))
            continue
        top = peak[0] * nx + peak[1] * ny
        if max(along) - top < 0.2 * (max(along) - min(along)):      # nothing worth cutting on this side of the peak: the other one
            nx, ny, top, along = -nx, -ny, -top, [-a for a in along]
        far = max(along)
        start = top + rng.uniform(0.05, 0.65) * (far - top)
        drop = min(depth * rng.uniform(0.4, 1.0), CAP * height)
        out.append(Cut(nx, ny, start, drop / (far - start)))
    return tuple(out)


def dome(seed: int, number: int, peak, room: float) -> Dome:
    """The curve of a rounded element: its top near `peak`, the point with `room` around it."""
    rng = _draws(seed, number, "rounded")
    away, turn = 0.6 * room * math.sqrt(rng.random()), rng.uniform(0, 2 * math.pi)
    return Dome(peak[0] + away * math.cos(turn), peak[1] + away * math.sin(turn), rng.uniform(0, math.pi), rng.uniform(0.6, 1.0))


def lean(seed: int, number: int) -> tuple:
    """Where the bottom of a funnel goes, each way from the middle: -1 to 1."""
    rng = _draws(seed, number, "funnel")
    return rng.uniform(-1, 1), rng.uniform(-1, 1)


def low_point(seed: int, number: int, peak, room: float) -> tuple:
    """The lowest point of a dish: near `peak`, the point with `room` around it."""
    rng = _draws(seed, number, "dish")
    away, turn = 0.4 * room * math.sqrt(rng.random()), rng.uniform(0, 2 * math.pi)
    return peak[0] + away * math.cos(turn), peak[1] + away * math.sin(turn)


# ---- the cups of a tube cluster ----

def _area(polygon) -> float:
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(polygon, polygon[1:] + polygon[:1]))) / 2


def _length(polygon) -> float:
    return sum(math.dist(a, b) for a, b in zip(polygon, polygon[1:] + polygon[:1]))


def _grid(polygon, step: float) -> list:
    """The points of a square grid that are inside the polygon."""
    ys = [p[1] for p in polygon]
    left = min(p[0] for p in polygon)
    found = []
    y = min(ys) + step / 2
    while y < max(ys):
        crossings = sorted(a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
                           for a, b in zip(polygon, polygon[1:] + polygon[:1]) if (a[1] > y) != (b[1] > y))
        for start, end in zip(crossings[::2], crossings[1::2]):
            x = left + (math.ceil((start - left) / step - 0.5) + 0.5) * step
            while x < end:
                found.append((x, y))
                x += step
        y += step
    return found


def _places(rng: random.Random, grid: list, count: int, jitter: float) -> list:
    """`count` places spread evenly over the points of the grid (each moved to the middle of the points nearest to it, a few times),
    then moved a little at random so that the cups differ."""
    places = rng.sample(grid, count)
    for _ in range(10):
        sums = [[0.0, 0.0, 0] for _ in places]
        for x, y in grid:
            nearest, best = 0, math.inf
            for i, (u, v) in enumerate(places):
                d = (x - u) * (x - u) + (y - v) * (y - v)
                if d < best:
                    nearest, best = i, d
            s = sums[nearest]
            s[0] += x
            s[1] += y
            s[2] += 1
        places = [(s[0] / s[2], s[1] / s[2]) if s[2] else p for s, p in zip(sums, places)]
    return [(x + rng.uniform(-jitter, jitter), y + rng.uniform(-jitter, jitter)) for x, y in places]


def _half(polygon: list, nx: float, ny: float, limit: float) -> list:
    """The parts of a polygon, which may be concave, where p . (nx, ny) <= limit: a list of polygons."""
    d = [x * nx + y * ny - limit for x, y in polygon]
    while any(abs(v) < 1e-9 for v in d):                            # no corner exactly on the line
        limit -= 3e-9
        d = [x * nx + y * ny - limit for x, y in polygon]
    if all(v < 0 for v in d):
        return [polygon]
    if all(v > 0 for v in d):
        return []
    walk, crossings = [], []                                        # the kept corners and the crossings, in order round
    for i, a in enumerate(polygon):
        j = (i + 1) % len(polygon)
        b = polygon[j]
        if d[i] < 0:
            walk.append((a, None))
        if (d[i] < 0) != (d[j] < 0):
            t = d[i] / (d[i] - d[j])
            point = (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
            crossings.append(len(walk))
            walk.append((point, "leaves" if d[i] < 0 else "enters"))
    along = sorted(crossings, key=lambda k: walk[k][0][1] * nx - walk[k][0][0] * ny)
    partner = {}                                                    # along the line, the inside lies between crossings 0-1, 2-3 ...
    for a, b in zip(along[::2], along[1::2]):
        partner[a], partner[b] = b, a
    parts, used = [], set()
    for first in crossings:
        if walk[first][1] != "enters" or first in used:
            continue
        part, k = [], first
        while k not in used:
            used.add(k)
            part.append(walk[k][0])
            while True:
                k = (k + 1) % len(walk)
                part.append(walk[k][0])
                if walk[k][1] == "leaves":
                    break
            k = partner[k]
        parts.append(part)
    return parts


def cups(seed: int, number: int, inner, size: float, wall: float) -> tuple:
    """(cells, limited): the cups of the element `number` in the polygon `inner` (the area inside its outer wall), about `size`
    across with a `wall` between them. A cell is the polygon of the part of the area nearer to its place than to any other, half a
    wall back from each neighbour; slivers are left out (they stay solid). limited: so many cups were asked that they are larger."""
    inner = [tuple(p) for p in inner]
    area = _area(inner)
    if area <= 0 or 2 * area / _length(inner) < 0.4:
        return (), False
    asked = max(1, round(area / (0.87 * (size + wall) ** 2)))
    count = min(asked, MOST_CUPS)
    pitch = math.sqrt(area / (0.87 * count)) if asked > count else size + wall
    grid = _grid(inner, math.sqrt(area / (30 * count)))
    if len(grid) < count:
        return (), False
    rng = _draws(seed, number, "cups")
    places = _places(rng, grid, count, 0.12 * pitch) if count > 1 else [grid[0]]
    found = []
    for i, (x, y) in enumerate(places):
        cell = inner
        for d, u, v in sorted((math.dist((x, y), q), *q) for j, q in enumerate(places) if j != i):
            if d / 2 - wall / 2 > max(math.dist((x, y), p) for p in cell):
                break                                               # this one and the farther ones cannot reach the cell
            nx, ny = (u - x) / d, (v - y) / d
            parts = _half(cell, nx, ny, (x + u) / 2 * nx + (y + v) / 2 * ny - wall / 2)
            if not parts:
                cell = []
                break
            cell = max(parts, key=_area)
        if len(cell) >= 3 and _area(cell) >= max(2.0, 0.12 * min(size, pitch) ** 2) and 2 * _area(cell) / _length(cell) >= 0.8:
            found.append(tuple(cell))
    return tuple(found), asked > count


def _resampled(polygon, count: int) -> list:
    """`count` points evenly round the polygon."""
    step, at, out = _length(polygon) / count, 0.0, []
    for a, b in zip(polygon, polygon[1:] + polygon[:1]):
        side = math.dist(a, b)
        while len(out) < count and len(out) * step < at + side - 1e-12:
            t = (len(out) * step - at) / side
            out.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
        at += side
    return out


def rounded(cell, count: int) -> tuple:
    """The mouth of a cup: `count` points round its cell with the corners rounded off."""
    points = _resampled(list(cell), 24)
    for _ in range(2):                                              # cutting the corners
        points = [q for a, b in zip(points, points[1:] + points[:1])
                  for q in ((0.75 * a[0] + 0.25 * b[0], 0.75 * a[1] + 0.25 * b[1]),
                            (0.25 * a[0] + 0.75 * b[0], 0.25 * a[1] + 0.75 * b[1]))]
    return tuple(_resampled(points, count))
