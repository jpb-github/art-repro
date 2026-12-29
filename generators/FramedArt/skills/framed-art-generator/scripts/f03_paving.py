"""The paving inside the contour of the framed art: cells placed by one of the METHODS. Standard library only and
nothing of the app but the contour module; generators/FramedArt/skills/framed-art-generator/scripts/f03_paving.py is an exact copy.

Layout: a cell has the area contour area / asked number. Every method gives each cell a place; the cells are then made from
the places.

splitting: no places. The contour is cut in two, then each piece again, until there is one piece for every cell. A piece that
is to hold n cells is cut into n // 2 and the rest, its area shared in that proportion, across its long axis; the randomness makes
the shares uneven, tilts the cut and makes it wavy (smooth) or zigzag (geometric). The outer edges are the contour itself. With a
fit of 0 or more the two pieces of a cut are a gap apart, drawn for each cut from 0 to `fit`.

flowing bands: the cells are strung along parallel wavy lines, each `stretch` times as long as the band is high. The paving seed
draws the direction and the waves; `wave` is their height, 0 for straight bands. All of it is laid out in flat coordinates (u
along the flow, v across) and bent by moving every point across by the height of the wave at u, which keeps every area. Fitted
cells are the pieces of the bands between cross edges; loose ones are stretched shapes that slide along their band towards the
middle. With full coverage the flow runs along a side of the rectangle and the waves fade to nothing at the two sides it runs
along, so that the bands tile it.

spiral: place n is n golden angles round the first one, at a distance growing as the square root of n, so that every place has one
cell area (a sunflower head). With a growth of g percent the cells get wider outwards: at the farthest point of the contour they
are 1 + g / 100 times as wide as at the middle, and the middle ones are so much smaller that the number stays about the asked one.

several seeds: a few first places are drawn inside the contour, apart from each other. Each in turn gets its next ring as in
rings, round after round; a place too near one already taken is left out. Loose cells move towards their own first place instead of
the middle.

rings: the first one is near the centre of area of the contour; layer k has 6k
places on a ring of radius k times the spacing (chosen so that a place stands for one cell area), each layer turned from the one
inside it by about `rotation` degrees. A cell is kept whole when at least KEEP of it is inside the contour and all of it is inside
the opening; cells are never cut.

fit -1: fitted cells. Each is the part of the plane nearer to its place than to any other (a Voronoi cell); every edge shared by
two cells is cut in pieces whose joints are moved sideways, and both cells use the same line.

fit 0 or more: loose cells. Each is a shape of its own, made like the contour, and has a distance of its own drawn from 0 to
`fit`; layer by layer it slides from outside towards the middle until it is that far from a cell already there, or to the middle
when nothing stops it. From there it slides on, beside or past what stopped it, as long as that brings it nearer to the middle. This is tried with the shape turned ORIENTATIONS ways,
and it keeps the one that ends nearest to the middle: it is turned, never deformed.

Coordinates are those of the front view (mm, y down). The outline of a cell is a tuple of pieces: two points for a straight one,
four for a cubic Bezier.
"""
import math
import random
from bisect import bisect_left, bisect_right
from dataclasses import dataclass

try:
    from core.frame_contour import _area as _bezier_area, _beziers, _control_polygon, _dented
except ImportError:                                  # the copy in the generator folder
    from f02_contour import _area as _bezier_area, _beziers, _control_polygon, _dented

METHODS = ("rings", "several seeds", "spiral", "splitting", "flowing bands")
SEED_APART = 2.0                # spacings between two of several seeds, when they fit
SEED_INSIDE = 1.5               # spacings from a seed to the outline, when they fit
NEAR = 0.8                      # spacings: a ring place of one seed nearer than this to a taken one is left out
GOLDEN = math.pi * (3 - math.sqrt(5))        # the golden angle
KEEP = 0.5                      # of a cell must be inside the contour
ROWS = 32                       # scan lines that measure how much of a cell is inside the contour
SWAY = 0.22                     # largest sideways move of a joint of a shared edge at randomness 100, in edge lengths
JITTER = 0.25                   # largest move of a place at randomness 100, in spacings
SIZE_SPREAD = 0.2               # of the area of a loose cell at randomness 100
CHORD = 0.025                   # largest distance between a loose cell and the polygon used to place it
SIDEWAYS = (0, 60, -60, 82, -82)          # degrees from the way to the middle, tried in this order by a settling cell
SETTLE_STEPS = 24               # most slides of a settling cell
SETTLE_GAIN = 0.2               # mm: a slide that brings it less nearer to the middle is not worth making
TOUCHING = 1e-6                 # mm: a cell this little past a contact is at it (rounding)
ORIENTATIONS = 8                # turns of a loose cell that are tried, equally spaced from its random one
SHRINK = (1.0, 0.9, 0.8, 0.7)   # full coverage: shares of its area tried, in turn, for a loose cell that does not fit
# splitting
TILT = 35                       # degrees: the most a cut is turned from the short axis of its piece, at randomness 100
UNEVEN = 0.9                    # the most a share of the area is changed at randomness 100, both ways together
WAVE = 0.1                      # height of a wavy cut at randomness 100, in cell sizes
ROUND = 0.45                    # a piece is too thin below this 4 pi area / perimeter2
SHARP = 40                      # degrees: the sharpest corner a cut should make
SIDE = 0.25                     # the shortest side a cut should make, in cell sizes
SMALL, LARGE = 0.6, 1.6         # area of a single cell, in average cells; n cells vary sqrt(n) times less
DRAWS = 10                      # cuts drawn before the other directions are tried
# flowing bands
BEND = 0.055                    # height of the wave at wave 100, in wavelengths
RIPPLE = 0.35                   # of a second wave, 2.3 times as short, in heights of the first
FADE = 0.11                     # full coverage: most height of the wave, in widths of the rectangle across the flow
ALONG = 24                      # joints of a band line to a wavelength
UNEQUAL = 0.6                   # of the length of a cell at randomness 100, both ways together
SLANT = 0.25                    # most lean of a cross edge at randomness 100, in band heights
LOOSE_BAND = 1.15               # loose cells: height of a band, in heights of a fitted one (their shapes are not flat)
BENT_GAP = 0.25                 # mm: least gap of loose cells, more than what bending them can bring them nearer
ASIDE = (15, -15, 35, -35, 60, -60, 0)    # degrees from along the band, tried in this order by a stopped cell
STRAY = 0.3                     # most a loose cell leaves the middle of its band, in band heights
# full coverage, fitted cells
FULL_INSET = 0.35               # least distance of a place from a side, in spacings
FULL_APART = 0.6                # and from another place
NOTCH = 0.17                    # depth of the notch where two smooth cells meet on a side, in cell sizes
CORNER = 0.25                   # radius of a smooth cell at a corner of the frame, in cell sizes
FLANK = 0.35                    # how long a smooth side hugs the line: 0.55 would be an ellipse, flat against the frame


class PavingError(ValueError):
    """A value the paving cannot use; .param names the parameter at fault, .message says why."""

    def __init__(self, param: str, message: str):
        super().__init__("%s: %s" % (param, message))
        self.param = param
        self.message = message


class PavingStopped(Exception):
    """The computation was told to stop."""


def check_fit(fit: float) -> None:
    if not (fit == -1 or 0 <= fit <= 20):                  # also refuses nan
        raise PavingError("fit", "must be -1 (fitted cells) or from 0 to 20 mm")


@dataclass(frozen=True)
class Cell:
    pieces: tuple
    area: float
    layer: int


@dataclass(frozen=True)
class Paving:
    cells: tuple                # from the middle outwards
    asked: int
    target_area: float          # contour area / asked
    average: float              # of the cells kept (0 without any)


def flatten(pieces, steps: int) -> list:
    """The outline as a polygon: each curved piece cut in `steps` chords."""
    out = []
    for piece in pieces:
        if len(piece) == 2:
            out.append(piece[0])
            continue
        (ax, ay), (bx, by), (cx, cy), (dx, dy) = piece
        for s in range(steps):
            t = s / steps
            u = 1 - t
            a, b, c, d = u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t
            out.append((a * ax + b * bx + c * cx + d * dx, a * ay + b * by + c * cy + d * dy))
    return out


def _signed_area(poly) -> float:
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(poly, poly[1:] + poly[:1])) / 2


def _pieces_area(pieces) -> float:
    if len(pieces[0]) == 4:
        return _bezier_area(pieces)
    return abs(_signed_area([p[0] for p in pieces]))


def _centroid(poly) -> tuple:
    a = _signed_area(poly)
    x = sum((p[0] + q[0]) * (p[0] * q[1] - q[0] * p[1]) for p, q in zip(poly, poly[1:] + poly[:1]))
    y = sum((p[1] + q[1]) * (p[0] * q[1] - q[0] * p[1]) for p, q in zip(poly, poly[1:] + poly[:1]))
    return x / (6 * a), y / (6 * a)


def _spans(poly, y: float) -> list:
    """The stretches of the horizontal line y that are inside the polygon."""
    xs = sorted(ax + (y - ay) * (bx - ax) / (by - ay)
                for (ax, ay), (bx, by) in zip(poly, poly[1:] + poly[:1]) if (ay > y) != (by > y))
    return list(zip(xs[::2], xs[1::2]))


class _Region:
    """The contour and the opening: says whether a cell is kept."""

    def __init__(self, contour_beziers, opening):
        self.outline = flatten(contour_beziers, 24)
        xs, ys = zip(*self.outline)
        self.box = (min(xs), min(ys), max(xs), max(ys))
        self.opening = opening

    def keeps(self, poly) -> bool:
        xs, ys = zip(*poly)
        x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
        left, top, right, bottom = self.opening
        if x0 < left or y0 < top or x1 > right or y1 > bottom:
            return False
        if x1 <= self.box[0] or x0 >= self.box[2] or y1 <= self.box[1] or y0 >= self.box[3]:
            return False
        whole = common = 0.0
        for row in range(ROWS):
            y = y0 + (row + 0.5) * (y1 - y0) / ROWS
            mine = _spans(poly, y)
            theirs = _spans(self.outline, y)
            whole += sum(b - a for a, b in mine)
            common += sum(max(0.0, min(b, d) - max(a, c)) for a, b in mine for c, d in theirs)
        return whole > 0 and common >= KEEP * whole


def ring_places(centre, spacing: float, layers: int, *, rotation: float, randomness: float, rng: random.Random) -> list:
    """(layer, x, y) of the places of the layers 1 to `layers` around the centre."""
    phase = rng.random() * 2 * math.pi
    turned, out = 0.0, []
    for k in range(1, layers + 1):
        turned += math.radians(rotation * (0.8 + 0.4 * rng.random()))
        for j in range(6 * k):
            angle = phase + turned + 2 * math.pi * j / (6 * k)
            move, way = JITTER * spacing * randomness / 100 * math.sqrt(rng.random()), rng.random() * 2 * math.pi
            out.append((k, centre[0] + k * spacing * math.cos(angle) + move * math.cos(way),
                        centre[1] + k * spacing * math.sin(angle) + move * math.sin(way)))
    return out


def spiral_places(centre, target: float, reach: float, randomness: float, rng: random.Random, *, growth: float = 0.0,
                  extent: float = 1.0) -> list:
    """(n, x, y) of the places of a spiral from the centre to at least `reach` away from it. target: the area of the cell at the
    centre; the cells are 1 + growth * d / extent times as wide at the distance d."""
    phase, sense = rng.random() * 2 * math.pi, rng.choice((-1, 1))
    step = math.sqrt(target / math.pi)
    spacing = math.sqrt(3 * target / math.pi)
    def within(r):                                             # places nearer than r: the integral of one over the cell area
        u = 1 + growth * r / extent
        return 2 * math.pi * extent * extent / (target * growth * growth) * (math.log(u) + 1 / u - 1)

    out = [(0, *centre)]
    radius = 0.0
    for n in range(1, math.ceil(within(reach) if growth else (reach / step) ** 2) + 1):
        if growth:
            low, high = radius, max(2 * radius, step)
            while within(high) < n:
                high *= 2
            for _ in range(50):
                middle = (low + high) / 2
                low, high = (middle, high) if within(middle) < n else (low, middle)
            radius = high
        else:
            radius = step * math.sqrt(n)
        angle = phase + sense * n * GOLDEN
        move, way = JITTER * spacing * randomness / 100 * math.sqrt(rng.random()), rng.random() * 2 * math.pi
        move *= 1 + growth * radius / extent
        out.append((n, centre[0] + radius * math.cos(angle) + move * math.cos(way),
                    centre[1] + radius * math.sin(angle) + move * math.sin(way)))
    return out


def several_places(outline, box, count: int, spacing: float, rotation: float, randomness: float, rng: random.Random) -> tuple:
    """(places, homes) of the rings round `count` seeds inside the outline, round after round: the places (round, x, y), the
    seeds first, and for each the seed (x, y) it belongs to."""
    x0, y0, x1, y1 = box
    seeds, apart, inside, misses = [], SEED_APART * spacing, SEED_INSIDE * spacing, 0
    while len(seeds) < count:
        p = (rng.uniform(x0, x1), rng.uniform(y0, y1))
        if (any(a < p[0] < b for a, b in _spans(outline, p[1])) and all(math.dist(p, q) >= apart for q in seeds)
                and all(math.dist(p, q) >= inside for q in outline)):
            seeds.append(p)
        else:
            misses += 1
            if misses == 100:                                   # they do not fit so far apart
                apart, inside, misses = 0.8 * apart, 0.8 * inside, 0
    rounds = []                                                 # of each seed: the places of each of its rings
    for seed in seeds:
        layers = int((max(math.dist(seed, p) for p in outline) + spacing) / spacing) + 2
        rings = {}
        for p in ring_places(seed, spacing, layers, rotation=rotation, randomness=randomness, rng=rng):
            rings.setdefault(p[0], []).append(p)
        rounds.append(rings)
    near, margin = NEAR * spacing, 4 * spacing
    places, homes, taken = [(0, *s) for s in seeds], list(seeds), {}
    for s in seeds:
        taken.setdefault((math.floor(s[0] / near), math.floor(s[1] / near)), []).append(s)
    for k in range(1, max(len(r) for r in rounds) + 1):
        for seed, rings in zip(seeds, rounds):
            for _, x, y in rings.get(k, ()):
                if not (x0 - margin <= x <= x1 + margin and y0 - margin <= y <= y1 + margin):
                    continue
                u, v = math.floor(x / near), math.floor(y / near)
                if any(math.dist((x, y), q) < near for i in (u - 1, u, u + 1) for j in (v - 1, v, v + 1)
                       for q in taken.get((i, j), ())):
                    continue
                taken.setdefault((u, v), []).append((x, y))
                places.append((k, x, y))
                homes.append(seed)
    return places, homes


def _centre_area(region: _Region, centre, target: float, growth: float, extent: float) -> float:
    """The area of the cell at the centre of a growing spiral, so that the cells inside the contour are as many as asked."""
    x0, y0, x1, y1 = region.box
    total = weight = 0.0
    for row in range(2 * ROWS):
        y = y0 + (row + 0.5) * (y1 - y0) / (2 * ROWS)
        for a, b in _spans(region.outline, y):
            count = max(1, math.ceil(2 * ROWS * (b - a) / (x1 - x0)))
            for i in range(count):
                d = math.dist(centre, (a + (i + 0.5) * (b - a) / count, y))
                total += (b - a) / count / (1 + growth * d / extent) ** 2
                weight += (b - a) / count
    return target * total / weight


def _layout(region: _Region, target: float, method: str, rotation: float, randomness: float, rng: random.Random,
            growth: float, seeds: int) -> tuple:
    """(places with their layer, the first place first; the spacing; the width of the cell of each place, in widths of the
    average cell; for each place where its loose cell moves to). Places too far from the contour to matter are left out."""
    spacing = math.sqrt(3 * target / math.pi)               # layer k: 6k places on a ring of area 2 pi k spacing2
    if method == "several seeds":
        places, homes = several_places(region.outline, region.box, seeds, spacing, rotation, randomness, rng)
        return places, spacing, [1.0] * len(places), homes
    middle = _centroid(region.outline)
    offset, way = 0.25 * math.sqrt(target / math.pi) * 2 * math.sqrt(rng.random()), rng.random() * 2 * math.pi
    centre = (middle[0] + offset * math.cos(way), middle[1] + offset * math.sin(way))
    reach = max(math.dist(centre, p) for p in region.outline)
    layers = int((reach + spacing) / spacing) + 2            # two more bound the fitted cells of the last ones
    x0, y0, x1, y1 = region.box
    margin = 4 * spacing
    if method != "spiral":
        growth = 0.0
    start = _centre_area(region, centre, target, growth, reach) if growth else target
    if method == "spiral":
        rest = spiral_places(centre, start, reach + 3 * spacing * (1 + growth), randomness, rng, growth=growth, extent=reach)[1:]
    else:
        rest = ring_places(centre, spacing, layers, rotation=rotation, randomness=randomness, rng=rng)
    places = [(0, *centre)] + [p for p in rest if x0 - margin <= p[1] <= x1 + margin and y0 - margin <= p[2] <= y1 + margin]
    sizes = [math.sqrt(start / target) * (1 + growth * math.dist(centre, p[1:]) / reach) for p in places]
    return places, spacing, sizes, [centre] * len(places)


# ---- fitted cells ----

def _clip(poly, mx, my, nx, ny) -> list:
    """The part of a convex polygon on the side of the line through (mx, my) that the normal (nx, ny) points away from."""
    out = []
    for p, q in zip(poly, poly[1:] + poly[:1]):
        dp, dq = (p[0] - mx) * nx + (p[1] - my) * ny, (q[0] - mx) * nx + (q[1] - my) * ny
        if dp <= 0:
            out.append(p)
        if (dp < 0 < dq) or (dq < 0 < dp):
            t = dp / (dp - dq)
            out.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
    return out


def _voronoi(places, spacing: float) -> list:
    """The Voronoi polygon of every place, limited to a square of 3 spacings around it."""
    size = 2 * spacing
    buckets = {}
    for i, (_, x, y) in enumerate(places):
        buckets.setdefault((math.floor(x / size), math.floor(y / size)), []).append(i)
    cells = []
    for i, (_, x, y) in enumerate(places):
        half = 3 * spacing
        poly = [(x - half, y - half), (x + half, y - half), (x + half, y + half), (x - half, y + half)]
        bx, by = math.floor(x / size), math.floor(y / size)
        near = sorted(((places[j][1] - x) ** 2 + (places[j][2] - y) ** 2, j)
                      for u in range(bx - 5, bx + 6) for v in range(by - 5, by + 6) for j in buckets.get((u, v), ()) if j != i)
        for d2, j in near:
            if not poly or d2 > 4 * max((p[0] - x) ** 2 + (p[1] - y) ** 2 for p in poly):
                break
            nx, ny = places[j][1] - x, places[j][2] - y
            poly = _clip(poly, x + nx / 2, y + ny / 2, nx, ny)
        cells.append(poly)
    return cells


def _shared_edges(polygons) -> tuple:
    """(vertices, loops): the polygons as lists of vertex numbers, equal corners of neighbours having one number."""
    vertices, grid, loops = [], {}, []
    tolerance = 1e-5

    def number(p):
        key = (math.floor(p[0] / 1e-3), math.floor(p[1] / 1e-3))
        for u in (-1, 0, 1):
            for v in (-1, 0, 1):
                for n in grid.get((key[0] + u, key[1] + v), ()):
                    if abs(vertices[n][0] - p[0]) < tolerance and abs(vertices[n][1] - p[1]) < tolerance:
                        return n
        vertices.append(p)
        grid.setdefault(key, []).append(len(vertices) - 1)
        return len(vertices) - 1

    for poly in polygons:
        loop = []
        for p in poly:
            n = number(p)
            if not loop or loop[-1] != n:
                loop.append(n)
        if len(loop) > 1 and loop[0] == loop[-1]:
            loop.pop()
        loops.append(loop)
    return vertices, loops


def _edge_line(a, b, moves, scale: float, smooth: bool) -> list:
    """The pieces of the edge from a to b: joints at equal parts, moved sideways; smooth: a curve through them."""
    n = len(moves) + 1
    nx, ny = -(b[1] - a[1]), b[0] - a[0]                      # as long as the edge
    points = [a] + [(a[0] + (b[0] - a[0]) * (i + 1) / n + nx * m * scale, a[1] + (b[1] - a[1]) * (i + 1) / n + ny * m * scale)
                    for i, m in enumerate(moves)] + [b]
    if not smooth:
        return [(p, q) for p, q in zip(points, points[1:])]
    slopes = [((points[min(i + 1, n)][0] - points[max(i - 1, 0)][0]) / (1 if i in (0, n) else 2),
               (points[min(i + 1, n)][1] - points[max(i - 1, 0)][1]) / (1 if i in (0, n) else 2)) for i in range(n + 1)]
    return [(p, (p[0] + s[0] / 3, p[1] + s[1] / 3), (q[0] - t[0] / 3, q[1] - t[1] / 3), q)
            for p, q, s, t in zip(points, points[1:], slopes, slopes[1:])]


def _crosses_itself(poly) -> bool:
    edges = list(zip(poly, poly[1:] + poly[:1]))
    boxes = [(min(a[0], b[0]), max(a[0], b[0]), min(a[1], b[1]), max(a[1], b[1])) for a, b in edges]
    side = lambda p, q, r: (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    for i, (a, b) in enumerate(edges):
        x0, x1, y0, y1 = boxes[i]
        for j in range(i + 2, len(edges)):
            u0, u1, v0, v1 = boxes[j]
            if u0 > x1 or u1 < x0 or v0 > y1 or v1 < y0 or (i == 0 and j == len(edges) - 1):
                continue
            c, d = edges[j]
            if side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0:
                return True
    return False


def _fitted(places, spacing, region, segments, randomness, smooth, rng) -> list:
    vertices, loops = _shared_edges(_voronoi(places, spacing))
    # only the cells that can reach the contour are drawn
    x0, y0, x1, y1 = region.box
    wanted = [i for i, (_, x, y) in enumerate(places) if loops[i] and
              x0 - 2 * spacing <= x <= x1 + 2 * spacing and y0 - 2 * spacing <= y <= y1 + 2 * spacing]
    sides = {i: [(min(a, b), max(a, b)) for a, b in zip(loops[i], loops[i][1:] + loops[i][:1])] for i in wanted}
    parts = max(2 if smooth else 1, round(segments / 6))
    amount = SWAY * randomness / 100
    moves = {key: [(2 * rng.random() - 1) * amount for _ in range(parts - 1)] for key in sorted({k for s in sides.values() for k in s})}
    scale = dict.fromkeys(moves, 1.0)

    def outline(i):
        pieces = []
        for a, b in zip(loops[i], loops[i][1:] + loops[i][:1]):
            key = (min(a, b), max(a, b))
            line = _edge_line(vertices[key[0]], vertices[key[1]], moves[key], scale[key], smooth)
            pieces += line if a == key[0] else [p[::-1] for p in reversed(line)]
        return tuple(pieces)

    shapes = {i: outline(i) for i in wanted}
    todo = set(wanted)
    for attempt in range(6):                                   # calm the edges of the cells that cross themselves
        bad = [i for i in todo if _crosses_itself(flatten(shapes[i], 8))]
        if not bad:
            break
        for key in {k for i in bad for k in sides[i]}:
            scale[key] = scale[key] / 2 if attempt < 4 else 0.0
        todo = {i for i in wanted if any(scale[k] < 1 for k in sides[i])}
        for i in todo:
            shapes[i] = outline(i)
    out = []
    for i in wanted:
        if region.keeps(flatten(shapes[i], 8)):
            out.append(Cell(shapes[i], _pieces_area(shapes[i]), places[i][0]))
    return out


# ---- fitted cells, full coverage ----

def _full_places(places, sizes, spacing: float, box) -> list:
    """The places that make cells: inside the rectangle, moved in from its sides, none on top of another."""
    x0, y0, x1, y1 = box
    taken, widths = [], []
    for (layer, x, y), size in zip(places, sizes):
        if layer and not (x0 <= x <= x1 and y0 <= y <= y1):
            continue
        mx, my = min(FULL_INSET * spacing * size, (x1 - x0) / 4), min(FULL_INSET * spacing * size, (y1 - y0) / 4)
        p = (layer, min(x1 - mx, max(x0 + mx, x)), min(y1 - my, max(y0 + my, y)))
        if all(math.dist(p[1:], q[1:]) >= FULL_APART * spacing * min(size, other) for q, other in zip(taken, widths)):
            taken.append(p)
            widths.append(size)
    return taken


def _full_voronoi(places, box) -> list:
    """The Voronoi polygon of every place inside the rectangle."""
    x0, y0, x1, y1 = box
    cells = []
    for i, (_, x, y) in enumerate(places):
        poly = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        for d2, j in sorted(((q[1] - x) ** 2 + (q[2] - y) ** 2, j) for j, q in enumerate(places) if j != i):
            if d2 > 4 * max((p[0] - x) ** 2 + (p[1] - y) ** 2 for p in poly):
                break
            nx, ny = places[j][1] - x, places[j][2] - y
            poly = _clip(poly, x + nx / 2, y + ny / 2, nx, ny)
        cells.append(poly)
    return cells


def _sides_of(p, box) -> set:
    """The sides of the rectangle the point is on: 0 left, 1 top, 2 right, 3 bottom."""
    return {k for k in range(4) if abs(p[k % 2] - box[k]) < 1e-7}


def _tidy(vertices, loops, near: float, box) -> tuple:
    """Vertices near a side are put on it and those then close together made one (no tiny edges along the frame)."""
    moved = []
    for p in vertices:
        q = list(p)
        for axis in (0, 1):
            for side in (box[axis], box[axis + 2]):
                if abs(q[axis] - side) < near:
                    q[axis] = side
        moved.append(tuple(q))
    same = list(range(len(moved)))
    on_side = sorted((i for i, p in enumerate(moved) if _sides_of(p, box)), key=lambda i: -len(_sides_of(moved[i], box)))
    kept = []
    for i in on_side:                                          # frame corners first: they stay where they are
        for j in kept:
            if math.dist(moved[i], moved[j]) < near:
                same[i] = j
                break
        else:
            kept.append(i)
    tidy = []
    for loop in loops:
        out = []
        for n in loop:
            if not out or out[-1] != same[n]:
                out.append(same[n])
        if len(out) > 1 and out[0] == out[-1]:
            out.pop()
        tidy.append(out)
    return moved, tidy


def _straight(p, q) -> tuple:
    """A straight stretch as a cubic Bezier."""
    return (p, tuple((2 * p[k] + q[k]) / 3 for k in (0, 1)), tuple((p[k] + 2 * q[k]) / 3 for k in (0, 1)), q)


def _split(bezier) -> tuple:
    """The two halves of a cubic Bezier."""
    mid = lambda p, q: ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
    a, b, c, d = bezier
    ab, bc, cd = mid(a, b), mid(b, c), mid(c, d)
    abc, bcd = mid(ab, bc), mid(bc, cd)
    m = mid(abc, bcd)
    return (a, ab, abc, m), (m, bcd, cd, d)


def _full_fitted(places, sizes, spacing, box, target, segments, randomness, smooth, rng) -> list:
    """The cells that tile the rectangle `box`. Smooth: along the sides they bulge to the line and pull back where two meet."""
    places = _full_places(places, sizes, spacing, box)
    size = math.sqrt(target)
    short = min(box[2] - box[0], box[3] - box[1])              # a narrow frame: everything along its sides stays small
    near = min((1.5 * NOTCH if smooth else 0.05) * size, FULL_INSET * spacing / 2, short / 8)
    vertices, loops = _tidy(*_shared_edges(_full_voronoi(places, box)), near, box)
    keys = [[(min(a, b), max(a, b)) for a, b in zip(l, l[1:] + l[:1])] for l in loops]
    used = {}
    for loop_keys in keys:
        for key in loop_keys:
            used[key] = used.get(key, 0) + 1
    on = [_sides_of(p, box) for p in vertices]
    along = {k: next(iter(on[k[0]] & on[k[1]])) for k in used if used[k] == 1 and on[k[0]] & on[k[1]]}
    parts = max(2 if smooth else 1, round(segments / 6))
    amount = SWAY * randomness / 100
    moves = {k: [(2 * rng.random() - 1) * amount for _ in range(parts - 1)] for k in sorted(used) if k not in along}
    scale = dict.fromkeys(moves, 1.0)

    # where every vertex of the outlines is: junctions on a side pulled in, lonely frame corners rounded
    at = list(vertices)
    corners = {}                                               # vertex -> (the frame corner, its radius)
    if smooth:
        count = {}
        for loop in loops:
            for n in loop:
                count[n] = count.get(n, 0) + 1
        depth = [NOTCH * size * (1 + 0.4 * randomness / 100 * (2 * rng.random() - 1)) for _ in vertices]
        for n, sides in enumerate(on):
            lengths = [math.dist(vertices[k[0]], vertices[k[1]]) for k in along if n in k]
            if not sides or not lengths:
                continue
            if len(sides) == 2 and count[n] == 1:
                radius = min(CORNER * size, 0.5 * min(lengths), short / 3)
                corners[n] = vertices[n], radius
                inset = radius * (1 - math.sqrt(0.5))          # the middle of a quarter circle
            else:
                inner = [abs(vertices[m][k % 2] - box[k]) for key in used if n in key and key not in along
                         for m in key if m != n for k in sides if not on[m]]
                inset = min([depth[n], 0.4 * min(lengths), NOTCH * short] + [0.8 * v for v in inner])
            p = list(vertices[n])
            for k in sides:
                p[k % 2] += inset if k < 2 else -inset
            at[n] = tuple(p)

    def keep_in(p):
        return (min(box[2], max(box[0], p[0])), min(box[3], max(box[1], p[1])))

    def side_line(key, first):
        """The pieces of a side of the frame, from vertex `first` to the other one."""
        a, b = first, key[0] if first == key[1] else key[1]
        if not smooth:
            return [(at[a], at[b])]
        side = along[key]
        axis = side % 2                                        # across the side
        mid = [(vertices[a][0] + vertices[b][0]) / 2, (vertices[a][1] + vertices[b][1]) / 2]
        mid[axis] = box[side]
        halves = []
        for n in (a, b):
            if n in corners:                                   # straight to where the rounding starts, then half of it
                corner, radius = corners[n]
                other = next(k for k in on[n] if k != side)
                start = list(corner)
                start[other % 2] += radius if other < 2 else -radius
                end = list(corner)
                end[axis] += radius if side < 2 else -radius
                c1 = tuple(start[k] + 0.5523 * (corner[k] - start[k]) for k in (0, 1))
                c2 = tuple(end[k] + 0.5523 * (corner[k] - end[k]) for k in (0, 1))
                first_half = _split((tuple(start), c1, c2, tuple(end)))[0]
                halves.append([_straight(tuple(mid), tuple(start)), first_half[:3] + (at[n],)])
            else:                                              # leaves the line early and turns down into the notch
                p = at[n]
                c1, c2 = list(mid), list(p)
                c1[1 - axis] += FLANK * (p[1 - axis] - mid[1 - axis])
                c2[axis] += 0.6 * (box[side] - p[axis])
                halves.append([(tuple(mid), tuple(c1), tuple(c2), p)])
        return [p[::-1] for p in reversed(halves[0])] + halves[1]

    def outline(i):
        pieces = []
        for n, key in zip(loops[i], keys[i]):
            if key in along:
                pieces += side_line(key, n)
            else:
                line = _edge_line(at[key[0]], at[key[1]], moves[key], scale[key], smooth)
                line = [tuple(keep_in(p) for p in piece) for piece in line]
                pieces += line if n == key[0] else [p[::-1] for p in reversed(line)]
        return tuple(pieces)

    wanted = [i for i, loop in enumerate(loops) if len(loop) > 2]
    shapes = {i: outline(i) for i in wanted}
    for attempt in range(6):                                   # calm the edges of the cells that cross themselves
        bad = [i for i in wanted if _crosses_itself(flatten(shapes[i], 8))]
        if not bad:
            break
        for key in {k for i in bad for k in keys[i] if k in scale}:
            scale[key] = scale[key] / 2 if attempt < 4 else 0.0
        shapes = {i: outline(i) for i in wanted}
    return [Cell(shapes[i], _pieces_area(shapes[i]), places[i][0]) for i in wanted]


# ---- loose cells ----

def _polyline(pieces) -> list:
    """The outline as a polygon no farther than CHORD from it."""
    out = []
    for piece in pieces:
        if len(piece) == 2:
            out.append(piece[0])
            continue
        a, b, c, d = piece
        bend = max(math.hypot(a[0] - 2 * b[0] + c[0], a[1] - 2 * b[1] + c[1]),
                   math.hypot(b[0] - 2 * c[0] + d[0], b[1] - 2 * c[1] + d[1]))
        out += flatten((piece,), max(1, math.ceil(math.sqrt(0.75 * bend / CHORD))))
    return out


def _shape(segments: int, randomness: float, smooth: bool, area: float, rng: random.Random) -> tuple:
    """The pieces of one loose cell, its centre of area at the origin."""
    convex = _control_polygon(segments, randomness, rng)
    points = _dented(convex, randomness, rng)
    turn = rng.random() * 2 * math.pi
    area *= 1 + SIZE_SPREAD * randomness / 100 * (2 * rng.random() - 1)

    def pieces_of(points):
        return _beziers(points) if smooth else tuple((p, q) for p, q in zip(points, points[1:] + points[:1]))

    if not smooth and _crosses_itself(points):               # the push that suits the curve may fold the polygon
        points = convex
    pieces = pieces_of(list(points))
    size = math.sqrt(area / _pieces_area(pieces))
    cx, cy = _centroid(flatten(pieces, 16))
    cos, sin = math.cos(turn) * size, math.sin(turn) * size
    return pieces_of([((x - cx) * cos - (y - cy) * sin, (x - cx) * sin + (y - cy) * cos) for x, y in points])


def _facing(poly, sign: int, low: float = -math.inf, high: float = math.inf) -> tuple:
    """(edges, corners) of a polygon of positive area that look towards sign * x and reach between low and high in y. An edge
    is ready for _first_touch: mirrored so that it looks towards -x, as seen from what comes, given by its ranges along y and x."""
    edges, corners = [], {}
    a = poly[-1]
    for b in poly:
        y0, y1 = a[1], b[1]
        if y0 <= y1 if sign > 0 else y0 >= y1:
            if (y0 >= low or y1 >= low) and (y0 <= high or y1 <= high):
                corners[a] = corners[b] = None
                x0, x1 = -sign * a[0], -sign * b[0]
                if sign < 0:
                    x0, y0, x1, y1 = x1, y1, x0, y0
                edges.append((y0, y1, x0, y1 - y0, x1 - x0, x0, x1) if x0 <= x1 else (y0, y1, x0, y1 - y0, x1 - x0, x1, x0))
        a = b
    return edges, list(corners)


def _by_height(edges) -> tuple:
    """The edges sorted by their lower end, those ends, and the height of the tallest: to find the edges beside a corner."""
    edges = sorted(edges)
    return edges, [e[0] for e in edges], max((e[3] for e in edges), default=0.0)


def _first_touch(corners, mirror: int, edges, gap: float, best: float) -> float:
    """The smallest move along x, below best, that brings one of the corners (x multiplied by mirror) within gap of an edge.
    edges: as _by_height returns them."""
    edges, lows, tallest = edges
    for cx, y in corners:
        x = cx * mirror
        for y0, y1, x0, dy, dx, low, high in edges[bisect_left(lows, y - gap - tallest):bisect_right(lows, y + gap)]:
            if y < y0 - gap or y > y1 + gap or low - gap - x >= best or high + gap < x:
                continue
            left = math.inf
            for ey, ex in ((y0, x0), (y1, x0 + dx)):                      # the round ends
                h = gap * gap - (y - ey) * (y - ey)
                if h >= 0:
                    left = min(left, ex - math.sqrt(h))
            if dy > 0:                                                    # the side of the edge, moved out by the gap
                length = math.hypot(dx, dy)
                at = y - gap * dx / length
                if y0 <= at <= y1:
                    left = min(left, x0 + (at - y0) * dx / dy - gap * dy / length)
            if -TOUCHING <= left - x < best:
                best = max(0.0, left - x)
    return best


class _Placed:
    """A loose cell in place, with its polygon."""

    def __init__(self, poly):
        xs, ys = zip(*poly)
        self.poly = poly
        self.centre = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)
        self.radius = max(math.dist(self.centre, p) for p in poly)


def _free(poly, centre, radius: float, way, limit: float, placed: list, gap: float) -> float:
    """How far, up to limit, the shape (polygon around centre, within radius of it) can slide along the unit vector way."""
    ux, uy = way
    cx, cy = centre

    def turned(points):                                      # to a frame centred on the shape in which it moves along +x
        return [((x - cx) * ux + (y - cy) * uy, (y - cy) * ux - (x - cx) * uy) for x, y in points]

    near = []
    for other, (ox, oy) in zip(placed, turned([c.centre for c in placed])):
        room = radius + other.radius + gap
        if -room <= oy <= room and -room <= ox <= limit + room:
            near.append((ox - other.radius, len(near), other))
    if not near:
        return limit
    moving = turned(poly)
    xs, ys = zip(*moving)
    low, right, high = min(ys) - gap, max(xs), max(ys) + gap
    edges, corners = _facing(moving, 1)
    edges = _by_height(edges)
    best = limit
    for reach, _, other in sorted(near):
        if reach - right - gap >= best:
            break
        theirs, their_corners = _facing(turned(other.poly), -1, low, high)
        best = _first_touch(corners, 1, _by_height(theirs), gap, best)
        best = _first_touch(their_corners, -1, edges, gap, best)          # their corners come towards the shape
    return best


def _travel(poly, radius: float, middle, way, placed: list, gap: float) -> tuple:
    """Where a shape coming from outside along `way` (towards the middle) first stops: the middle when nothing stops it."""
    start = max(math.dist(middle, c.centre) + c.radius for c in placed) + radius + gap + 1
    centre = (middle[0] - start * way[0], middle[1] - start * way[1])
    moved = [(x + centre[0], y + centre[1]) for x, y in poly]
    t = _free(moved, centre, radius, way, start, placed, gap)
    return centre[0] + t * way[0], centre[1] + t * way[1]


def _settle(poly, radius: float, at, middle, placed: list, gap: float) -> tuple:
    """Slide a stopped shape on, straight or sideways, while that brings it nearer to the middle; where it ends."""
    for _ in range(SETTLE_STEPS):
        away = math.dist(at, middle)
        if away <= SETTLE_GAIN:
            break
        towards = math.atan2(middle[1] - at[1], middle[0] - at[0])
        moved = [(x + at[0], y + at[1]) for x, y in poly]
        for angle in SIDEWAYS:
            a = math.radians(angle)
            way = (math.cos(towards + a), math.sin(towards + a))
            limit = min(2 * radius, away * math.cos(a))                 # farther along would lead away again
            t = _free(moved, at, radius, way, limit, placed, gap)
            if away - math.sqrt(max(0.0, away * away + t * t - 2 * away * t * math.cos(a))) > SETTLE_GAIN:
                at = (at[0] + t * way[0], at[1] + t * way[1])
                break
        else:
            break
    return at


def _turned(pieces, angle: float) -> tuple:
    cos, sin = math.cos(angle), math.sin(angle)
    return tuple(tuple((x * cos - y * sin, x * sin + y * cos) for x, y in piece) for piece in pieces)


def _from_near(poly, radius: float, home, way, start: float, placed: list, gap: float) -> tuple:
    """Where a shape on its way `way` to its home first stops, coming from near its place: it starts at the first distance from
    home, `start` or more, where its circle is clear of every placed cell (from far outside another cluster could stop it)."""
    ux, uy = way
    blocked = []                                              # distances from home at which the circle meets a cell
    for other in placed:
        ox, oy = other.centre[0] - home[0], other.centre[1] - home[1]
        room, across = radius + other.radius + gap, ox * uy - oy * ux
        if abs(across) < room:
            half = math.sqrt(room * room - across * across)
            along = -(ox * ux + oy * uy)
            blocked.append((along - half, along + half))
    for low, high in sorted(blocked):
        if low < start < high:
            start = high
    centre = (home[0] - start * ux, home[1] - start * uy)
    t = _free([(x + centre[0], y + centre[1]) for x, y in poly], centre, radius, way, start, placed, gap)
    return centre[0] + t * ux, centre[1] + t * uy


def _arrive(pieces, middle, way, placed: list, gap: float, start: float | None = None) -> tuple:
    """(where it ends, its polygon): a shape that comes along `way` and settles; at the middle when it is alone. It comes from
    outside everything, or from `start` or a little more away from the middle."""
    poly = _polyline(pieces)
    if _signed_area(poly) < 0:
        poly = poly[::-1]
    if not placed:
        return middle, poly
    radius = max(math.hypot(*p) for p in poly)
    first = (_travel(poly, radius, middle, way, placed, gap) if start is None else
             _from_near(poly, radius, middle, way, start, placed, gap))
    return _settle(poly, radius, first, middle, placed, gap), poly


def _overshoot(poly, at, box) -> tuple:
    """The move that brings the shape at `at` back into the rectangle; (0, 0) when it is inside."""
    out = []
    for axis in (0, 1):
        low = min(p[axis] for p in poly) + at[axis]
        high = max(p[axis] for p in poly) + at[axis]
        out.append(box[axis] - low if low < box[axis] - TOUCHING else
                   box[axis + 2] - high if high > box[axis + 2] + TOUCHING else 0.0)
    return tuple(out)


def _slid_in(poly, at, box, placed: list, gap: float):
    """Where a shape that sticks out of the rectangle can be slid to, inside it; None when there is no room."""
    dx, dy = _overshoot(poly, at, box)
    far = math.hypot(dx, dy)
    if not far:
        return at
    moved = [(x + at[0], y + at[1]) for x, y in poly]
    radius = max(math.hypot(*p) for p in poly)
    if placed and _free(moved, at, radius, (dx / far, dy / far), far, placed, gap) < far - TOUCHING:
        return None
    at = (at[0] + dx, at[1] + dy)
    return None if any(abs(v) > TOUCHING for v in _overshoot(poly, at, box)) else at


def _loose(places, sizes, homes, near_start: bool, region, target, segments, randomness, smooth, fit, rng, stop, box=None) -> list:
    shapes = [_shape(segments, randomness, smooth, target * size * size, rng) for size in sizes]
    # drawn after the shapes, so that a seed gives the same shapes whatever the fit
    gaps = [fit * rng.random() + 2 * CHORD for _ in places]
    placed, out = [], []
    for (layer, x, y), shape, gap, middle in zip(places, shapes, gaps, homes):
        away = math.dist(middle, (x, y))
        way = ((middle[0] - x) / away, (middle[1] - y) / away) if away else (1.0, 0.0)
        best = None
        for share in SHRINK if box else SHRINK[:1]:           # of the area: the largest that fits is kept
            scale = math.sqrt(share)
            sized = tuple(tuple((px * scale, py * scale) for px, py in piece) for piece in shape)
            for turn in range(ORIENTATIONS if placed else 1):
                if stop and stop():
                    raise PavingStopped()
                pieces = _turned(sized, 2 * math.pi * turn / ORIENTATIONS) if turn else sized
                at, poly = _arrive(pieces, middle, way, placed, gap, away if near_start else None)
                if box:                                        # full coverage: wholly inside the rectangle
                    at = _slid_in(poly, at, box, placed, gap)
                    if at is None:
                        continue
                if best is None or math.dist(at, middle) < best[0]:
                    best = math.dist(at, middle), at, poly, pieces
            if best:
                break
        if best is None:
            continue
        _, at, poly, pieces = best
        moved = [(px + at[0], py + at[1]) for px, py in poly]
        if not box and not region.keeps(moved):
            continue
        whole = tuple(tuple((px + at[0], py + at[1]) for px, py in piece) for piece in pieces)
        placed.append(_Placed(moved))
        out.append(Cell(whole, _pieces_area(whole), layer))
    return out


# ---- splitting ----
#
# A face is a list of pieces (lines of 2 points, cubic Beziers of 4) that go round it with a positive area.

def _point(piece, t: float) -> tuple:
    if len(piece) == 2:
        (ax, ay), (bx, by) = piece
        return ax + (bx - ax) * t, ay + (by - ay) * t
    (ax, ay), (bx, by), (cx, cy), (dx, dy) = piece
    u = 1 - t
    a, b, c, d = u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t
    return a * ax + b * bx + c * cx + d * dx, a * ay + b * by + c * cy + d * dy


def _cut_piece(piece, t: float) -> tuple:
    """The two parts of a piece, before and after t."""
    mix = lambda p, q: (p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t)
    if len(piece) == 2:
        m = mix(*piece)
        return (piece[0], m), (m, piece[1])
    a, b, c, d = piece
    ab, bc, cd = mix(a, b), mix(b, c), mix(c, d)
    abc, bcd = mix(ab, bc), mix(bc, cd)
    m = mix(abc, bcd)
    return (a, ab, abc, m), (m, bcd, cd, d)


def _reversed(pieces) -> list:
    return [p[::-1] for p in reversed(pieces)]


def _is_straight(piece) -> bool:
    if len(piece) == 2:
        return True
    a, b, c, d = piece
    return all(math.dist(p, q) < 1e-7 for p, q in zip((b, c), _straight(a, d)[1:3]))


def _face_area(face) -> float:
    total = 0.0
    for piece in face:
        if len(piece) == 2:
            total += (piece[0][0] * piece[1][1] - piece[1][0] * piece[0][1]) / 2
            continue
        for t, w in ((0.5 - math.sqrt(0.15), 5 / 18), (0.5, 4 / 9), (0.5 + math.sqrt(0.15), 5 / 18)):
            x, y = _point(piece, t)
            dx, dy = (3 * ((1 - t) ** 2 * (piece[1][k] - piece[0][k]) + 2 * (1 - t) * t * (piece[2][k] - piece[1][k])
                           + t * t * (piece[3][k] - piece[2][k])) for k in (0, 1))
            total += w * (x * dy - y * dx) / 2
    return total


def _long_axis(poly) -> float:
    """The direction in which the area of the polygon spreads most (radians)."""
    cx, cy = _centroid(poly)
    xx = yy = xy = 0.0
    for (ax, ay), (bx, by) in zip(poly, poly[1:] + poly[:1]):
        ax, ay, bx, by = ax - cx, ay - cy, bx - cx, by - cy
        cross = ax * by - bx * ay
        xx += cross * (ax * ax + ax * bx + bx * bx) / 12
        yy += cross * (ay * ay + ay * by + by * by) / 12
        xy += cross * (ax * by + 2 * ax * ay + 2 * bx * by + bx * ay) / 24
    return math.atan2(2 * xy, xx - yy) / 2


class _Wave:
    """The curve v = c + f(u) of a cut, u along it and v across: a sine when smooth, a zigzag when not."""

    def __init__(self, angle: float, height: float, length: float, phase: float, smooth: bool):
        self.cos, self.sin = math.cos(angle), math.sin(angle)
        self.height, self.length, self.phase, self.smooth = height, length, phase, smooth

    def __call__(self, u: float) -> float:
        if not self.height:
            return 0.0
        a = (u / self.length + self.phase) % 1
        return self.height * (math.sin(2 * math.pi * a) if self.smooth else 4 * abs((a + 0.25) % 1 - 0.5) * -1 + 1)

    def across(self, p) -> tuple:
        """(u, v - f(u)) of a point: in these coordinates the cut is a straight line, and areas are the same."""
        u = p[0] * self.cos + p[1] * self.sin
        return u, p[1] * self.cos - p[0] * self.sin - self(u)

    def at(self, u: float, v: float) -> tuple:
        return u * self.cos - v * self.sin, u * self.sin + v * self.cos

    def pieces(self, u0: float, u1: float, c: float, p0, p1) -> list:
        """The curve from u0 to u1 (p0 and p1: its two ends, as found on the face)."""
        if not self.height:
            return [(p0, p1)]
        step = self.length / (4 if self.smooth else 2)
        start = -self.phase * self.length + (0 if self.smooth else step / 2)
        cuts = [start + k * step for k in range(math.floor((u0 - start) / step) + 1, math.ceil((u1 - start) / step))]
        us = [u0] + [u for u in cuts if u0 + 0.05 < u < u1 - 0.05] + [u1]
        points = [p0] + [self.at(u, c + self(u)) for u in us[1:-1]] + [p1]
        if not self.smooth:
            return [(p, q) for p, q in zip(points, points[1:])]
        slope = lambda u: self.height * 2 * math.pi / self.length * math.cos(2 * math.pi * (u / self.length + self.phase))
        out = []
        for a, b, p, q in zip(us, us[1:], points, points[1:]):
            h = (b - a) / 3
            out.append((p, (p[0] + h * (self.cos - slope(a) * self.sin), p[1] + h * (self.sin + slope(a) * self.cos)),
                        (q[0] - h * (self.cos - slope(b) * self.sin), q[1] - h * (self.sin + slope(b) * self.cos)), q))
        return out


def _warped(face, wave: _Wave) -> list:
    """(piece, t, u, v) of points all round the face, in the coordinates of the cut."""
    out = []
    for i, piece in enumerate(face):
        length = sum(math.dist(a, b) for a, b in zip(piece, piece[1:]))
        steps = max(1 if len(piece) == 2 and not wave.height else 6,
                    math.ceil(8 * length / wave.length) if wave.height else 0)
        out += [(i, s / steps, *wave.across(_point(piece, s / steps))) for s in range(steps)]
    return out


def _chords(points, c: float) -> list:
    """The stretches of the line v = c inside the polygon of _warped: pairs of (u, edge, share of the edge)."""
    hits = []
    for k, (p, q) in enumerate(zip(points, points[1:] + points[:1])):
        if (p[3] > c) != (q[3] > c):
            s = (c - p[3]) / (q[3] - p[3])
            hits.append((p[2] + s * (q[2] - p[2]), k, s))
    hits.sort()
    return list(zip(hits[::2], hits[1::2]))


def _below(points, chord, c: float) -> float:
    """The area on the v < c side of the chord: the polygon from its first end round to its second one (the face goes round
    with a positive area, so that side is this one)."""
    (u0, i, _), (u1, j, _) = chord
    loop = [(u0, c)]
    k = i
    while k != j:
        k = (k + 1) % len(points)
        loop.append(points[k][2:])
    loop.append((u1, c))
    return _signed_area(loop)


def _find_cut(points, share: float):
    """(c, chord) of the line v = c that leaves `share` of the area below it, as near as a chord can; None when there is none."""
    total = _signed_area([p[2:] for p in points])
    low, high = min(p[3] for p in points), max(p[3] for p in points)
    best = None
    step = (high - low) / 24
    centre, half = (low + high) / 2, (high - low) / 2
    for _ in range(3):
        for k in range(25):
            c = centre - half + 2 * half * (k + 0.5) / 25
            for chord in _chords(points, c):
                miss = abs(_below(points, chord, c) - share * total)
                if best is None or miss < best[0]:
                    best = miss, c, chord
        if best is None:
            return None
        centre, half, step = best[1], step, step / 8
    return best[1], best[2]


def _meet(face, wave: _Wave, c: float, u: float) -> tuple:
    """The two faces that the stretch of the curve nearest to u cuts the face into, the one with v < c + f(u) first;
    None when the curve does not cross the face there."""
    points = _warped(face, wave)
    chords = _chords(points, c)
    if not chords:
        return None
    chord = min(chords, key=lambda ch: max(ch[0][0] - u, u - ch[1][0], 0.0))
    ends = []
    for _, k, _ in chord:                                      # the exact place on the piece
        i, t = points[k][0], points[k][1]
        following = points[(k + 1) % len(points)]
        t1 = following[1] if following[0] == i else 1.0
        low, high = t, t1
        under = points[k][3] > c
        for _ in range(40):
            middle = (low + high) / 2
            low, high = (middle, high) if (wave.across(_point(face[i], middle))[1] > c) == under else (low, middle)
        ends.append((i, low))
    (i, s), (j, t) = ends
    p, q = _point(face[i], s), _point(face[j], t)
    u0, u1 = wave.across(p)[0], wave.across(q)[0]
    if u1 - u0 < 0.1:
        return None

    def walk(i, s, j, t, first, last):
        """The pieces of the face from (i, s) on to (j, t); first and last: the two ends."""
        if i == j and s < t:
            part = _cut_piece(face[i], t)[0]
            out = [_cut_piece(part, s / t)[1]]
        else:
            out = [_cut_piece(face[i], s)[1]]
            k = (i + 1) % len(face)
            while k != j:
                out.append(face[k])
                k = (k + 1) % len(face)
            out.append(_cut_piece(face[j], t)[0])
        out[0] = (first,) + out[0][1:]
        out[-1] = out[-1][:-1] + (last,)
        return [x for x in out if math.dist(x[0], x[-1]) > 1e-7 or math.dist(x[0], x[1]) > 1e-7]

    curve = wave.pieces(u0, u1, c, p, q)
    one = walk(i, s, j, t, p, q) + _reversed(curve)
    other = walk(j, t, i, s, q, p) + curve
    return one, other


def _split_face(face, wave: _Wave, c: float, u: float, gap: float) -> tuple:
    """The two pieces of the cut; with a gap the face is cut along c + gap / 2 and what is left along c - gap / 2, and the strip
    between is dropped. Without room for the gap they touch."""
    if gap:
        first = _meet(face, wave, c + gap / 2, u)
        second = first and _meet(first[0], wave, c - gap / 2, u)
        if second:
            return second[0], first[1]
    return _meet(face, wave, c, u)


def _score(face, ends, size: float) -> float:
    """1 or more: the piece is neither too thin nor, where the cut meets the old outline (`ends`), too sharp or short."""
    poly = flatten(face, 8)
    around = sum(math.dist(a, b) for a, b in zip(poly, poly[1:] + poly[:1]))
    score = 4 * math.pi * _face_area(face) / around ** 2 / ROUND
    corners = []                                               # (the piece that starts there, the interior angle)
    for k, piece in enumerate(face):
        before = face[k - 1]
        ax, ay = next(((piece[0][0] - p[0], piece[0][1] - p[1]) for p in before[::-1] if math.dist(p, piece[0]) > 1e-6), (0, 0))
        bx, by = next(((p[0] - piece[0][0], p[1] - piece[0][1]) for p in piece if math.dist(p, piece[0]) > 1e-6), (0, 0))
        turn = math.degrees(math.atan2(ax * by - ay * bx, ax * bx + ay * by))
        if abs(turn) > 20 or any(math.dist(piece[0], e) < 1e-6 for e in ends):
            corners.append((k, 180 - turn))
    for n, (k, angle) in enumerate(corners):
        if any(math.dist(face[k][0], e) < 1e-6 for e in ends):
            score = min(score, angle / SHARP)
            for m in (n - 1, n):                               # the side before this corner and the one after
                first, last = corners[m][0], corners[(m + 1) % len(corners)][0]
                length, i = 0.0, first
                while True:
                    length += sum(math.dist(a, b) for a, b in zip(face[i], face[i][1:]))
                    i = (i + 1) % len(face)
                    if i == last:
                        break
                score = min(score, length / (SIDE * size))
    return score


def _bounds(n: int) -> tuple:
    """The least and most area of a piece for n cells, in average cells a cell: the more cells, the nearer the average."""
    return 1 - (1 - SMALL) / math.sqrt(n), 1 + (LARGE - 1) / math.sqrt(n)


def _cut(face, share: float, counts: tuple, size: float, segments: int, randomness: float, smooth: bool, gap: float,
         rng: random.Random) -> tuple:
    """The two pieces of the face, the one that is to hold `share` of its area and counts[0] cells first."""
    across = _long_axis(flatten(face, 8)) + math.pi / 2
    amount = randomness / 100
    length = size * min(4.0, max(0.75, 12 / segments))
    best = None
    for attempt in range(DRAWS + 11):
        if attempt < DRAWS:
            angle = across + math.radians(TILT) * amount * (2 * rng.random() - 1)
            height = min(WAVE * size * amount * (0.5 + rng.random()), length / 12) * (1 if attempt < DRAWS // 2 else 0.4)
        else:                                                  # the other directions, straight
            angle, height = across + math.pi * (attempt - DRAWS + 1) / 12, 0.0
        flip = rng.random() < 0.5                              # which side gets the first share
        wave = _Wave(angle, height, length, rng.random(), smooth)
        found = _find_cut(_warped(face, wave), 1 - share if flip else share)
        if not found:
            continue
        c, ((u0, _, _), (u1, _, _)) = found
        met = _split_face(face, wave, c, (u0 + u1) / 2, gap)
        if not met:
            continue
        one, other = met
        if _face_area(one) <= 0 or _face_area(other) <= 0:
            continue
        ends = [p for f in (one, other) for p in _new_corners(face, f)]
        kept, rest = (other, one) if flip else (one, other)
        score = min(_score(one, ends, size), _score(other, ends, size),
                    *(_face_area(f) / n / (size * size) / _bounds(n)[0] for f, n in zip((kept, rest), counts)))
        if best is None or score > best[0]:
            best = score, (other, one) if flip else (one, other)
        if score >= 1:
            break
    if best is None:
        raise PavingError("cells", "the contour cannot be split into so many cells")
    return best[1]


def _new_corners(face, part) -> list:
    """The corners of a part of the face that the face did not have."""
    old = [p[0] for p in face]
    return [p[0] for k, p in enumerate(part)
            if all(math.dist(p[0], q) > 1e-6 for q in old)]


def _splitting(region: _Region, contour_beziers, target: float, cells: int, segments: int, randomness: float, smooth: bool,
               fit: float, rng: random.Random, stop) -> list:
    face = [(b[0], b[3]) if _is_straight(b) else tuple(b) for b in contour_beziers]
    if _face_area(face) < 0:
        face = _reversed(face)
    size = math.sqrt(target)
    faces = []
    todo = [(face, cells)]
    while todo:
        if stop and stop():
            raise PavingStopped()
        face, count = todo.pop()
        if count == 1:
            faces.append(face)
            continue
        first = count // 2
        share = first / count * (1 + UNEVEN * randomness / 100 * (rng.random() - 0.5))
        cell = target / _face_area(face)                       # share of the face that is one average cell
        (least, most), (least2, most2) = _bounds(first), _bounds(count - first)
        low = max(least * first * cell, 1 - most2 * (count - first) * cell)
        high = min(most * first * cell, 1 - least2 * (count - first) * cell)
        share = min(high, max(low, share)) if low <= high else first / count
        gap = min(fit * rng.random() + 2 * CHORD, size / 4) if fit >= 0 else 0.0
        one, other = _cut(face, share, (first, count - first), size, segments, randomness, smooth, gap, rng)
        todo += [(other, count - first), (one, first)]
    middle = _centroid(region.outline)
    return [_cell(face, middle, size) for face in faces]


def _cell(pieces, middle, size: float) -> Cell:
    """The cell of these pieces, all made curves when one is; its layer is its distance from the middle, in cell sizes."""
    if any(len(p) == 4 for p in pieces):
        pieces = [p if len(p) == 4 else _straight(*p) for p in pieces]
    return Cell(tuple(pieces), _pieces_area(pieces), round(math.dist(middle, _centroid(flatten(pieces, 8))) / size))


# ---- flowing bands ----

class _Flow:
    """The bending of the flat coordinates (u along the flow, v across) into those of the front view."""

    def __init__(self, box, full: bool, wave: float, smooth: bool, rng: random.Random):
        angle = rng.choice((0.0, math.pi / 2)) if full else rng.random() * math.pi
        self.cos, self.sin, self.smooth = math.cos(angle), math.sin(angle), smooth
        x0, y0, x1, y1 = box
        us, vs = zip(*(self.flat(p) for p in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))))
        self.u0, self.u1, self.v0, self.v1 = min(us), max(us), min(vs), max(vs)
        self.full = full
        self.length = (self.u1 - self.u0) * (0.6 + 0.6 * rng.random())
        self.phases = rng.random(), rng.random()
        self.height = wave / 100 * BEND * self.length
        if full:
            self.height = min(self.height, wave / 100 * FADE * (self.v1 - self.v0))
        self.step = self.length / ALONG

    def flat(self, p) -> tuple:
        return p[0] * self.cos + p[1] * self.sin, p[1] * self.cos - p[0] * self.sin

    def at(self, u: float, v: float) -> tuple:
        return u * self.cos - v * self.sin, u * self.sin + v * self.cos

    def _wave(self, u: float) -> tuple:
        """Height and slope of the wave itself."""
        value = slope = 0.0
        for height, length, phase in ((self.height, self.length, self.phases[0]),
                                      (RIPPLE * self.height, self.length / 2.3, self.phases[1])):
            a = 2 * math.pi * (u / length + phase)
            value += height * math.sin(a)
            slope += height * 2 * math.pi / length * math.cos(a)
        return value, slope

    def _joint(self, i: int) -> tuple:
        """The controls (in v) of the line of the flow from joint i to the next one."""
        (a, m), (b, n) = self._wave(i * self.step), self._wave((i + 1) * self.step)
        if not self.smooth:
            return a, a + (b - a) / 3, b - (b - a) / 3, b
        return a, a + m * self.step / 3, b - n * self.step / 3, b

    def fade(self, v: float) -> float:
        """The share of the wave that the line at v takes."""
        if not self.full:
            return 1.0
        return max(0.0, math.sin(math.pi * (v - self.v0) / (self.v1 - self.v0)))

    def shift(self, u: float) -> float:
        """The height of the wave at u, as the band lines have it (they are curves, or lines, from joint to joint)."""
        if not self.height:
            return 0.0
        i = math.floor(u / self.step)
        t = u / self.step - i
        a, b, c, d = self._joint(i)
        s = 1 - t
        return s * s * s * a + 3 * s * s * t * b + 3 * s * t * t * c + t * t * t * d

    def bent(self, p) -> tuple:
        u, v = p
        return self.at(u, v + self.fade(v) * self.shift(u))

    def line(self, v: float, ua: float, ub: float) -> list:
        """The pieces of the band line at v from ua to ub (ua < ub)."""
        share = self.fade(v) if self.height else 0.0
        if share < 1e-9:
            return [(self.at(ua, v), self.at(ub, v))]
        out = []
        for i in range(math.floor(ua / self.step), math.ceil(ub / self.step)):
            g = i * self.step
            t0, t1 = max(0.0, (ua - g) / self.step), min(1.0, (ub - g) / self.step)
            if t1 - t0 < 1e-7:
                continue
            piece = tuple(self.at(g + k * self.step / 3, v + share * h) for k, h in enumerate(self._joint(i)))
            if t1 < 1:
                piece = _cut_piece(piece, t1)[0]
            if t0 > 0:
                piece = _cut_piece(piece, t0 / t1)[1]
            out.append(piece if self.smooth else (piece[0], piece[3]))
        return out


def _band_heights(flow: _Flow, high: float, rng: random.Random) -> list:
    """The v of the lines between the bands, `high` apart; with full coverage from side to side."""
    if flow.full:
        n = max(1, round((flow.v1 - flow.v0) / high))
        return [flow.v0 + k * (flow.v1 - flow.v0) / n for k in range(n + 1)]
    start = flow.v0 - flow.height * (1 + RIPPLE) - high * rng.random()
    end = flow.v1 + flow.height * (1 + RIPPLE)
    return [start + k * high for k in range(math.ceil((end - start) / high) + 1)]


def _band_cuts(flow: _Flow, k: int, low: float, high: float, target: float, long: float, amount: float,
               rng: random.Random) -> list:
    """The cross edges of one band, from left to right: (u on its line at `low`, u on its line at `high`)."""
    lean = lambda room: amount * SLANT * room * (2 * rng.random() - 1)
    if flow.full:
        width = flow.u1 - flow.u0
        mean = sum(flow.shift(flow.u0 + (i + 0.5) * width / 200) for i in range(200)) / 200
        area = width * (high - low + (flow.fade(high) - flow.fade(low)) * mean)
        n = max(1, round(area / target))
        step = width / n
        out = [(flow.u0, flow.u0)]
        for j in range(1, n):
            u = flow.u0 + j * step + (0.2 if k % 2 else -0.2) * step + amount * 0.2 * step * (2 * rng.random() - 1)
            d = lean(min(high - low, step / 2))
            out.append((u - d, u + d))
        return out + [(flow.u1, flow.u1)]
    out, u = [], flow.u0 - long * (1 + rng.random())
    while True:
        d = lean(high - low)
        out.append((u - d, u + d))
        if u > flow.u1 + long:
            return out
        u += long * (1 + UNEQUAL * amount * (rng.random() - 0.5))


def _flow_fitted(region: _Region, flow: _Flow, target: float, segments: int, randomness: float, smooth: bool, stretch: float,
                 rng: random.Random, stop) -> list:
    high = math.sqrt(target / stretch)
    heights = _band_heights(flow, high, rng)
    parts = max(2 if smooth else 1, round(segments / 6))
    amount = randomness / 100
    middle = _centroid(region.outline)
    lines = {}
    out = []
    for k, (low, top) in enumerate(zip(heights, heights[1:])):
        cuts = _band_cuts(flow, k, low, top, target, stretch * high, amount, rng)
        edges = []
        for j, (a, b) in enumerate(cuts):
            side = flow.full and j in (0, len(cuts) - 1)
            moves = [0.0 if side else (2 * rng.random() - 1) * SWAY * amount for _ in range(parts - 1)]
            ends = flow.bent((a, low)), flow.bent((b, top))
            edges.append(_edge_line(*ends, moves, 1.0, smooth) if any(moves) else [ends])
        for (a0, b0), (a1, b1), left, right in zip(cuts, cuts[1:], edges, edges[1:]):
            if stop and stop():
                raise PavingStopped()
            pieces = flow.line(low, a0, a1) + right + _reversed(flow.line(top, b0, b1)) + _reversed(left)
            if not flow.full:
                poly = flatten(pieces, 8)
                if not region.keeps(poly):
                    continue
            if _crosses_itself(flatten(pieces, 8)):            # the sways of its cross edges: rare, then drawn straight
                pieces = (flow.line(low, a0, a1) + [(right[0][0], right[-1][-1])] + _reversed(flow.line(top, b0, b1))
                          + [(left[-1][-1], left[0][0])])
            out.append(_cell(pieces, middle, math.sqrt(target)))
    return out


def _stretched(pieces, stretch: float) -> tuple:
    """The shape made `stretch` times as long as high, its area unchanged."""
    poly = flatten(pieces, 16)
    xs, ys = zip(*poly)
    sx = math.sqrt(stretch * (max(ys) - min(ys)) / (max(xs) - min(xs)))
    return tuple(tuple((x * sx, y / sx) for x, y in piece) for piece in pieces)


def _along(poly, radius: float, at, home, low: float, high: float, placed: list, gap: float) -> tuple:
    """Slide a stopped shape on towards home, a little aside too to get past a bulge of the next band; its v stays from `low`
    to `high`. Where it ends."""
    for _ in range(SETTLE_STEPS):
        left = abs(home[0] - at[0])
        if left <= SETTLE_GAIN:
            break
        moved = [(x + at[0], y + at[1]) for x, y in poly]
        for angle in ASIDE:
            a = math.radians(angle)
            way = (math.copysign(math.cos(a), home[0] - at[0]), math.sin(a))
            limit = min(radius, left / math.cos(a))
            if way[1]:
                limit = min(limit, max(0.0, ((high if way[1] > 0 else low) - at[1]) / way[1]))
            t = _free(moved, at, radius, way, limit, placed, gap) if limit > 0 else 0.0
            if t * math.cos(a) > SETTLE_GAIN:
                at = (at[0] + t * way[0], at[1] + t * way[1])
                break
        else:
            break
    return at


def _flow_loose(region: _Region, flow: _Flow, target: float, segments: int, randomness: float, smooth: bool, stretch: float,
                fit: float, rng: random.Random, stop) -> list:
    high = math.sqrt(target / stretch)
    heights = _band_heights(flow, LOOSE_BAND * high, rng)
    amount = randomness / 100
    middle = _centroid(region.outline)
    um, vm = flow.flat(middle)
    places = []
    for k, (low, top) in enumerate(zip(heights, heights[1:])):
        cuts = _band_cuts(flow, k, low, top, target, stretch * high, amount, rng)
        places += [((a0 + a1 + b0 + b1) / 4, (low + top) / 2) for (a0, b0), (a1, b1) in zip(cuts, cuts[1:])]
    places.sort(key=lambda p: (abs(p[0] - um) + abs(p[1] - vm), p))
    shapes = [_stretched(_shape(segments, randomness, smooth, target, rng), stretch) for _ in places]
    gaps = [fit * rng.random() + BENT_GAP for _ in places]
    edge = BENT_GAP / 2 if flow.height else 0.0               # bending the curves can carry them that little farther
    box = (flow.u0 + edge, flow.v0 + edge, flow.u1 - edge, flow.v1 - edge) if flow.full else None
    placed, out = [], []
    for (u, v), shape, gap in zip(places, shapes, gaps):
        if stop and stop():
            raise PavingStopped()
        home, way = (um, v), (1.0, 0.0) if um > u else (-1.0, 0.0)
        for share in SHRINK if box else SHRINK[:1]:
            scale = math.sqrt(share)
            pieces = tuple(tuple((x * scale, y * scale) for x, y in piece) for piece in shape)
            poly = _polyline(pieces)
            if _signed_area(poly) < 0:
                poly = poly[::-1]
            if box:                                            # in an edge band: its way starts inside the side, not across it
                ys = [y for _, y in poly]
                home = (um, min(max(v, box[1] - min(ys)), box[3] - max(ys)))
            if placed:
                radius = max(math.hypot(*p) for p in poly)
                at = _from_near(poly, radius, home, way, abs(um - u), placed, gap)
                room = STRAY * LOOSE_BAND * high
                lowest, highest = home[1] - room, home[1] + room
                if box:                                        # and it does not leave the sides
                    ys = [y for _, y in poly]
                    lowest, highest = max(lowest, box[1] - min(ys)), min(highest, box[3] - max(ys))
                at = _along(poly, radius, at, home, lowest, highest, placed, gap)
            else:
                at = home
            if box:
                at = _slid_in(poly, at, box, placed, gap)
            if at:
                break
        if not at:
            continue
        whole = [tuple((x + at[0], y + at[1]) for x, y in piece) for piece in pieces]
        if flow.height:                                        # bent: in thirds, so that the curves follow the waves
            thirds = []
            for piece in whole:
                first, rest = _cut_piece(piece, 1 / 3)
                thirds += [first, *_cut_piece(rest, 1 / 2)]
            whole = thirds
        cell = _cell([tuple(flow.bent(p) for p in piece) for piece in whole], middle, math.sqrt(target))
        if not box and not region.keeps(flatten(cell.pieces, 8)):
            continue
        placed.append(_Placed([(x + at[0], y + at[1]) for x, y in poly]))
        out.append(cell)
    return out


def plan_paving(*, contour_beziers, contour_area: float, opening: tuple, cells: int, segments: int, randomness: float,
                outline: str, fit: float, rotation: float, seed: int, full: bool = False, stop=None, method: str = "rings",
                spiral_growth: int = 0, seed_count: int = 3, stretch: float = 2.0, wave: int = 50) -> Paving:
    """The paving of the contour for this seed. opening: (left, top, right, bottom) of the visible opening.
    full: the contour is the rectangle of full coverage; fitted cells tile it, loose ones stay inside, grouped towards the middle, shrunk where needed.
    Raises PavingError naming the parameter at fault. stop: asked all along the placing of loose cells (the slow ones); when
    it answers true, PavingStopped is raised."""
    for name, value, lo, hi in (("cells", cells, 4, 200), ("cell_segments", segments, 3, 16), ("cell_randomness", randomness, 0, 100),
                                ("rotation", rotation, 0, 30), ("spiral_growth", spiral_growth, 0, 300),
                                ("seed_count", seed_count, 2, 12), ("band_stretch", stretch, 1.5, 3),
                                ("band_wave", wave, 0, 100)):
        if not lo <= value <= hi:
            raise PavingError(name, "must be from %g to %g" % (lo, hi))
    if outline not in ("smooth", "geometric"):
        raise PavingError("cell_outline", "must be smooth or geometric")
    if method not in METHODS:
        raise PavingError("paving_method", "must be one of " + ", ".join(METHODS))
    check_fit(fit)
    rng = random.Random(seed)
    region = _Region(contour_beziers, opening)
    target = contour_area / cells
    smooth = outline == "smooth"
    if method in ("splitting", "flowing bands"):              # no places: they make their cells themselves
        if method == "splitting":
            found = _splitting(region, contour_beziers, target, cells, segments, randomness, smooth, fit, rng, stop)
        else:
            flow = _Flow(region.box, full, wave, smooth, rng)
            if fit < 0:
                found = _flow_fitted(region, flow, target, segments, randomness, smooth, stretch, rng, stop)
            else:
                found = _flow_loose(region, flow, target, segments, randomness, smooth, stretch, fit, rng, stop)
        found.sort(key=lambda c: c.layer)
        return Paving(tuple(found), cells, target, sum(c.area for c in found) / len(found) if found else 0.0)
    places, spacing, sizes, homes = _layout(region, target, method, rotation, randomness, rng, spiral_growth / 100,
                                            min(seed_count, cells))
    if fit < 0 and full:
        found = _full_fitted(places, sizes, spacing, region.box, target, segments, randomness, smooth, rng)
    elif fit < 0:
        found = _fitted(places, spacing, region, segments, randomness, smooth, rng)
    else:
        found = _loose(places, sizes, homes, method == "several seeds", region, target, segments, randomness, smooth, fit, rng,
                       stop, region.box if full else None)
    found.sort(key=lambda c: c.layer)
    return Paving(tuple(found), cells, target, sum(c.area for c in found) / len(found) if found else 0.0)
