"""The paving inside the contour of the framed art: layers of cells around a first one near the middle. Standard library only and
nothing of the app but the contour module; generators/FramedArt/skills/framed-art-generator/scripts/f03_paving.py is an exact copy.

Layout: a cell has the area contour area / asked number. The first one is near the centre of area of the contour; layer k has 6k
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


def _layout(region: _Region, target: float, rotation: float, randomness: float, rng: random.Random) -> tuple:
    """(places with their layer, the first place first; the spacing). Places too far from the contour to matter are left out."""
    spacing = math.sqrt(3 * target / math.pi)               # layer k: 6k places on a ring of area 2 pi k spacing2
    middle = _centroid(region.outline)
    offset, way = 0.25 * math.sqrt(target / math.pi) * 2 * math.sqrt(rng.random()), rng.random() * 2 * math.pi
    centre = (middle[0] + offset * math.cos(way), middle[1] + offset * math.sin(way))
    reach = max(math.dist(centre, p) for p in region.outline)
    layers = int((reach + spacing) / spacing) + 2            # two more bound the fitted cells of the last ones
    x0, y0, x1, y1 = region.box
    margin = 4 * spacing
    places = [(0, *centre)] + [
        p for p in ring_places(centre, spacing, layers, rotation=rotation, randomness=randomness, rng=rng)
        if x0 - margin <= p[1] <= x1 + margin and y0 - margin <= p[2] <= y1 + margin]
    return places, spacing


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

def _full_places(places, spacing: float, box) -> list:
    """The places that make cells: inside the rectangle, moved in from its sides, none on top of another."""
    x0, y0, x1, y1 = box
    mx, my = min(FULL_INSET * spacing, (x1 - x0) / 4), min(FULL_INSET * spacing, (y1 - y0) / 4)
    taken = []
    for layer, x, y in places:
        if layer and not (x0 <= x <= x1 and y0 <= y <= y1):
            continue
        p = (layer, min(x1 - mx, max(x0 + mx, x)), min(y1 - my, max(y0 + my, y)))
        if all(math.dist(p[1:], q[1:]) >= FULL_APART * spacing for q in taken):
            taken.append(p)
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


def _full_fitted(places, spacing, box, target, segments, randomness, smooth, rng) -> list:
    """The cells that tile the rectangle `box`. Smooth: along the sides they bulge to the line and pull back where two meet."""
    places = _full_places(places, spacing, box)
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


def _arrive(pieces, middle, way, placed: list, gap: float) -> tuple:
    """(where it ends, its polygon): a shape that comes from outside along `way` and settles; at the middle when it is alone."""
    poly = _polyline(pieces)
    if _signed_area(poly) < 0:
        poly = poly[::-1]
    if not placed:
        return middle, poly
    radius = max(math.hypot(*p) for p in poly)
    return _settle(poly, radius, _travel(poly, radius, middle, way, placed, gap), middle, placed, gap), poly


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


def _to_the_sides(cells: list, placed: list, gaps: list, box, stop) -> None:
    """Slides every cell that can reach a side of the rectangle out to it, the outermost first; in two directions for corners."""
    middle = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
    for i in sorted(range(len(cells)), key=lambda i: -math.dist(placed[i].centre, middle)):
        if stop and stop():
            raise PavingStopped()
        done = set()                                           # the axes already moved along
        while True:
            poly = placed[i].poly
            xs, ys = zip(*poly)
            rooms = sorted((room, way) for room, way in (
                (min(xs) - box[0], (-1.0, 0.0)), (min(ys) - box[1], (0.0, -1.0)),
                (box[2] - max(xs), (1.0, 0.0)), (box[3] - max(ys), (0.0, 1.0))) if (way[0] == 0.0) not in done)
            others = placed[:i] + placed[i + 1:]
            for room, way in rooms:
                if room <= TOUCHING or _free(poly, placed[i].centre, placed[i].radius, way, room, others, gaps[i]) >= room - TOUCHING:
                    break
            else:
                break
            dx, dy = way[0] * max(0.0, room), way[1] * max(0.0, room)
            placed[i] = _Placed([(x + dx, y + dy) for x, y in poly])
            whole = tuple(tuple((x + dx, y + dy) for x, y in piece) for piece in cells[i].pieces)
            cells[i] = Cell(whole, cells[i].area, cells[i].layer)
            done.add(way[0] == 0.0)


def _loose(places, region, target, segments, randomness, smooth, fit, rng, stop, box=None) -> list:
    shapes = [_shape(segments, randomness, smooth, target, rng) for _ in places]
    # drawn after the shapes, so that a seed gives the same shapes whatever the fit
    gaps = [fit * rng.random() + 2 * CHORD for _ in places]
    middle = places[0][1:]
    placed, out, kept = [], [], []                             # kept: the distance of every placed cell
    for (layer, x, y), shape, gap in zip(places, shapes, gaps):
        away = math.dist(middle, (x, y))
        way = ((middle[0] - x) / away, (middle[1] - y) / away) if away else (1.0, 0.0)
        best = None
        for turn in range(ORIENTATIONS if placed else 1):
            if stop and stop():
                raise PavingStopped()
            pieces = _turned(shape, 2 * math.pi * turn / ORIENTATIONS) if turn else shape
            at, poly = _arrive(pieces, middle, way, placed, gap)
            if box:                                            # full coverage: wholly inside the rectangle
                at = _slid_in(poly, at, box, placed, gap)
                if at is None:
                    continue
            if best is None or math.dist(at, middle) < best[0]:
                best = math.dist(at, middle), at, poly, pieces
        if best is None:
            continue
        _, at, poly, pieces = best
        moved = [(px + at[0], py + at[1]) for px, py in poly]
        if not box and not region.keeps(moved):
            continue
        whole = tuple(tuple((px + at[0], py + at[1]) for px, py in piece) for piece in pieces)
        placed.append(_Placed(moved))
        kept.append(gap)
        out.append(Cell(whole, _pieces_area(whole), layer))
    if box:
        _to_the_sides(out, placed, kept, box, stop)
    return out


def plan_paving(*, contour_beziers, contour_area: float, opening: tuple, cells: int, segments: int, randomness: float,
                outline: str, fit: float, rotation: float, seed: int, full: bool = False, stop=None) -> Paving:
    """The paving of the contour for this seed. opening: (left, top, right, bottom) of the visible opening.
    full: the contour is the rectangle of full coverage; fitted cells tile it, loose ones stay inside and line its sides.
    Raises PavingError naming the parameter at fault. stop: asked all along the placing of loose cells (the slow ones); when
    it answers true, PavingStopped is raised."""
    for name, value, lo, hi in (("cells", cells, 4, 200), ("cell_segments", segments, 3, 16), ("cell_randomness", randomness, 0, 100),
                                ("rotation", rotation, 0, 30)):
        if not lo <= value <= hi:
            raise PavingError(name, "must be from %g to %g" % (lo, hi))
    if outline not in ("smooth", "geometric"):
        raise PavingError("cell_outline", "must be smooth or geometric")
    check_fit(fit)
    rng = random.Random(seed)
    region = _Region(contour_beziers, opening)
    target = contour_area / cells
    places, spacing = _layout(region, target, rotation, randomness, rng)
    smooth = outline == "smooth"
    if fit < 0 and full:
        found = _full_fitted(places, spacing, region.box, target, segments, randomness, smooth, rng)
    elif fit < 0:
        found = _fitted(places, spacing, region, segments, randomness, smooth, rng)
    else:
        found = _loose(places, region, target, segments, randomness, smooth, fit, rng, stop, region.box if full else None)
    found.sort(key=lambda c: c.layer)
    return Paving(tuple(found), cells, target, sum(c.area for c in found) / len(found) if found else 0.0)
