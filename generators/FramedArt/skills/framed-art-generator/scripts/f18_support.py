"""The support of the top of a hollow element (f17_hollow.py): a tree of one piece that stands in the opening of the floor and is
pulled out downwards.

A thin plate lies on the bed inside the opening (the number of the element raised on it), trunks rise from it and branch, at most
`angle` degrees from vertical, towards thin tips that stop `gap` under the ceiling, so the print never fuses to them. The outer
4 to 5 mm of the ceiling rests on the wall; the tips only cover the opening. A ring of tips and a hexagonal grid inside it, one
under every low point of the ceiling (the bottom of a dish bowl), branches joined from the nearest pair upwards, balls at the
joints.

Every support is checked: one valid solid that holds the whole plate and is still one after a STEP file (also once meshed
and placed as on a plate), no overlap with the shell, inside the opening all
over (it must come out), and the widest flat stretch of ceiling with no tip or wall near is measured. OpenCascade now and then
makes a broken union (the plate can even be missing from it): the balls of the joints are then made a little larger or smaller, and then fewer, wider spaced tips are
tried. NoSupport is raised when nothing works; the element is left out and listed. A union can also take the whole process down
(an access violation): the caller is told each setting before it is tried, and bans those (f19_lighting.survive).
"""
import math
from dataclasses import dataclass

import numpy as np

from f08_shapes import prism, volume_of
from f17_hollow import heights_on, inset, mended, reads_back

GRID = 0.5                        # mm, of the ceiling's heights
SWELLS = (1.08, 1.12, 1.05, 1.1, 1.03)
SPACINGS = (1.0, 1.2, 1.45)       # of Settings.spacing, tried in turn
TURNED, MOVED = 90.0, (100.0, 100.0, 0.0)      # a support must also be written right once placed on a plate
NO_TREE, BROKEN, TOUCHES, OUTSIDE = "no support could be built", "the support is not valid", "the support touches the shell", \
                                    "the support does not fit the opening"


class NoSupport(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class Settings:
    gap: float = 0.2              # between a tip and the ceiling
    tip: float = 0.8              # diameter of a tip
    twig: float = 1.4             # diameter of the thinnest branch
    thickest: float = 5.0         # diameter of the thickest trunk
    spacing: float = 7.0          # between tips
    angle: float = 40.0           # of a branch from vertical, degrees
    plate: float = 0.8            # thickness of the plate that joins the trunks
    clear: float = 1.0            # between that plate and the edge of the opening


@dataclass(frozen=True)
class Supported:
    support: object               # the solid
    tips: int
    trunks: int
    farthest: float               # the widest stretch of ceiling with no tip or wall within it, mm
    volume: float                 # mm3
    spacing: float                # the one used
    engraving: str = ""           # why the number is not on the plate, "" when it is


# ---- polygons ----

def sampled(wire, n: int = 160):
    return np.array([(p.x, p.y) for p in (wire.positionAt(i / n) for i in range(n))])


def clearance(poly, points):
    """Distance of each point to the outline, negative outside."""
    p = np.asarray(points, float).reshape(-1, 1, 2)
    a = poly
    d = np.roll(a, -1, axis=0) - a
    t = np.clip(((p - a) * d).sum(2) / np.maximum((d * d).sum(1), 1e-18), 0, 1)
    away = np.sqrt(((p - a - t[:, :, None] * d) ** 2).sum(2)).min(1)
    x, y = p[:, :, 0], p[:, :, 1]
    crosses = (a[:, 1] > y) != (a[:, 1] + d[:, 1] > y)
    at = a[:, 0] + (y - a[:, 1]) * d[:, 0] / np.where(d[:, 1] == 0, 1.0, d[:, 1])
    return np.where((crosses & (x < at)).sum(1) % 2 == 1, away, -away)


class Ceiling:
    """The height of the top of the cavity over a point, from a grid."""

    def __init__(self, cavity):
        box = cavity.BoundingBox()
        self.xs = np.arange(box.xmin - GRID, box.xmax + 1.01 * GRID, GRID)
        self.ys = np.arange(box.ymin - GRID, box.ymax + 1.01 * GRID, GRID)
        self.h = heights_on(cavity, self.xs, self.ys)

    def at(self, x, y):
        """Bilinear between the four nodes around the point; None outside the cavity."""
        u, v = (x - self.xs[0]) / GRID, (y - self.ys[0]) / GRID
        i, j = int(math.floor(u)), int(math.floor(v))
        if not (0 <= i < len(self.xs) - 1 and 0 <= j < len(self.ys) - 1):
            return None
        corners = self.h[i:i + 2, j:j + 2]
        if np.isnan(corners).all():
            return None
        if np.isnan(corners).any():                             # an edge cell: the highest of the nodes that have a height
            return float(np.nanmax(corners))
        fu, fv = u - i, v - j
        return float(corners[0, 0] * (1 - fu) * (1 - fv) + corners[1, 0] * fu * (1 - fv) + corners[0, 1] * (1 - fu) * fv
                     + corners[1, 1] * fu * fv)

    def under(self, x, y, r):
        """The lowest ceiling over a disc."""
        found = [self.at(x + r * math.cos(k * math.pi / 4), y + r * math.sin(k * math.pi / 4)) for k in range(8)] + [self.at(x, y)]
        found = [z for z in found if z is not None]
        return min(found) if found else None


# ---- where the tips go ----

def tip_places(area, ceiling, s: Settings, spacing: float):
    """Points inside `area` (a polygon): round its edge, a hexagonal grid inside, and the places where the ceiling hangs lowest."""
    step = np.linalg.norm(np.roll(area, -1, axis=0) - area, axis=1)
    run = np.concatenate([[0], np.cumsum(step)])
    closed = np.vstack([area, area[:1]])
    count = max(3, math.ceil(run[-1] / spacing))
    places = [(float(np.interp(k * run[-1] / count, run, closed[:, 0])), float(np.interp(k * run[-1] / count, run, closed[:, 1])))
              for k in range(count)]
    lo, hi = area.min(0), area.max(0)
    mid = (lo + hi) / 2
    dy = spacing * math.sqrt(3) / 2
    n = int(max(hi - lo) / dy) + 2
    for j in range(-n, n + 1):
        for i in range(-n, n + 1):
            p = (mid[0] + (i + 0.5 * (j % 2)) * spacing, mid[1] + j * dy)
            if clearance(area, [p])[0] > 0 and all(math.dist(p, q) > 0.7 * spacing for q in places):
                places.append((float(p[0]), float(p[1])))
    grid = {}
    for i, x in enumerate(np.arange(lo[0], hi[0], 1.5)):
        for j, y in enumerate(np.arange(lo[1], hi[1], 1.5)):
            if clearance(area, [(x, y)])[0] > 0:
                z = ceiling.at(x, y)
                if z is not None:
                    grid[i, j] = (z, float(x), float(y))
    for (i, j), (z, x, y) in grid.items():
        near = [grid[k][0] for k in ((i + a, j + b) for a in (-2, -1, 0, 1, 2) for b in (-2, -1, 0, 1, 2)) if k in grid and k != (i, j)]
        if len(near) > 20 and z < min(near) - 1e-3 and all(math.dist((x, y), q) > 3 for q in places):
            places.append((x, y))
    return places


# ---- the tree ----

def tree(area, ceiling, s: Settings, spacing: float):
    """(segments, tips, trunks): segments (upper point, upper radius, lower point, lower radius)."""
    slope = math.tan(math.radians(s.angle))
    floor = s.plate
    segments, nodes, tips = [], [], []
    for x, y in tip_places(area, ceiling, s, spacing):
        z = ceiling.under(x, y, s.tip / 2)
        if z is None:
            continue
        end = z - s.gap
        neck = min(1.5, max(end - floor, 0.1))
        tips.append((x, y, end))
        segments.append(((x, y, end), s.tip / 2, (x, y, end - neck), s.twig / 2))
        nodes.append((np.array((x, y, end - neck)), s.twig / 2))

    def free(a, b):
        """A branch from a down to b stays inside the area and under the ceiling."""
        for t in (0.25, 0.5, 0.75):
            p = a + t * (b - a)
            if clearance(area, [p[:2]])[0] < -0.05:
                return False
            z = ceiling.under(p[0], p[1], s.thickest / 2 * 0.6)
            if z is not None and p[2] > z - 1.0:
                return False
        return True

    margin = s.clear + max(s.tip / 2, 0.5)                          # from the area to the edge of the opening

    def room_at(xy):
        """The largest radius of a branch here that still goes out through the opening."""
        return (float(clearance(area, [xy])[0]) + margin) / 1.12 - 0.1

    banned = set()
    while len(nodes) > 1:
        best = None
        for i in range(len(nodes)):
            for j in range(i + 1, len(nodes)):
                if (id(nodes[i]), id(nodes[j])) in banned:
                    continue
                (a, _), (b, _) = nodes[i], nodes[j]
                d = float(np.linalg.norm(a[:2] - b[:2]))
                z = min((a[2] + b[2]) / 2 - d / (2 * slope), min(a[2], b[2]) - 0.6)
                if z >= floor + 1.0 and (best is None or z - 0.15 * d > best[0]):       # near pairs first
                    best = (z - 0.15 * d, z, i, j, d)
        if best is None:
            break
        _, z, i, j, d = best
        (a, ra), (b, rb) = nodes[i], nodes[j]
        # the meeting point: on the line between them, within reach of both, as near as may be to the thicker one
        reach_a, reach_b = (a[2] - z) * slope, (b[2] - z) * slope
        share = ra * ra / (ra * ra + rb * rb)                    # 1: under a
        from_a = min(max((1 - share) * d, d - reach_b, 0.0), reach_a, d)
        xy = a[:2] + (b[:2] - a[:2]) * (from_a / d if d > 1e-9 else 0.0)
        m = np.array((xy[0], xy[1], z))
        if not (free(a, m) and free(b, m)):
            banned.add((id(nodes[i]), id(nodes[j])))
            continue
        r = min(math.sqrt(ra * ra + rb * rb) * 0.9, s.thickest / 2)
        r = max(r, ra, rb)
        r = max(min(r, room_at(m[:2])), ra, rb)
        segments.append((tuple(a), ra, tuple(m), min(r, ra * 1.3)))
        segments.append((tuple(b), rb, tuple(m), min(r, rb * 1.3)))
        del nodes[j], nodes[i]
        nodes.append((m, r))
    for p, r in nodes:                                              # the trunks, a little wider at the foot
        foot = min(r * 1.35, s.thickest / 2 * 1.2)
        foot = max(min(foot, room_at(p[:2])), r)
        segments.append((tuple(p), r, (p[0], p[1], floor - 0.3), foot))
    return segments, tips, len(nodes)


def numbered(plate, base, segments, s: Settings, number) -> tuple:
    """(plate, why not): the plate with the number raised on it where no trunk stands and there is room, and "". The number tells
    which element the support belongs to; it is read from above, on the bed, once the element has been lifted off."""
    import cadquery as cq
    from f15_engrave import NO_PLATE_ROOM, NOT_RAISED, plate_places

    if number is None:
        return plate, ""
    feet = [(float(low[0]), float(low[1]), rl) for _, _, low, rl in segments if low[2] < s.plate + 0.5]
    found = plate_places(number, base, feet)
    if found is None:
        return plate, NO_PLATE_ROOM
    try:
        made = plate.fuse(*[x.translate(cq.Vector(0, 0, s.plate)) for x in found]).Solids()
    except Exception:
        return plate, NOT_RAISED
    if len(made) != 1 or not made[0].isValid() or not volume_of(made[0]) > volume_of(plate):
        return plate, NOT_RAISED
    return made[0], ""


def solid_of_tree(segments, plate, s: Settings, swell: float):
    import cadquery as cq

    def circle(p, r):
        return cq.Wire.assembleEdges([cq.Edge.makeCircle(r, cq.Vector(*p), cq.Vector(0, 0, 1))])

    parts = [plate]
    joints = {}
    for top, rt, low, rl in segments:
        top, low = tuple(map(float, top)), tuple(map(float, low))
        parts.append(cq.Solid.makeLoft([circle(low, rl), circle(top, rt)], True))
        joints[low] = max(joints.get(low, 0), rl)
        joints[top] = max(joints.get(top, 0), rt)
    tops = {tuple(map(float, g[0])) for g in segments}
    lows = {tuple(map(float, g[2])) for g in segments}
    for p in tops & lows:                                           # a ball where branches meet
        parts.append(cq.Solid.makeSphere(joints[p] * swell, cq.Vector(*p), angleDegrees1=-90, angleDegrees2=90, angleDegrees3=360))
    return parts[0].fuse(*parts[1:], tol=1e-4).Solids()


def underside(shape) -> float:
    """The area of the flat faces of a solid that lie on the bed."""
    return sum(f.Area() for f in shape.Faces()
               if f.geomType() == "PLANE" and f.BoundingBox().zlen < 0.01 and abs(f.BoundingBox().zmin) < 0.01)


def holds(made, plate) -> bool:
    """Whether the plate is still in the union: its whole underside on the bed (no boolean: it gives nothing on good ones)."""
    return underside(made) >= 0.99 * underside(plate) > 0


def written_on_a_plate(made) -> bool:
    """Whether the support, meshed as it is by then, is still right in a STEP file once turned and moved as a plate holds it:
    a solid can be written right until it has been meshed, and wrong afterwards."""
    import cadquery as cq

    return reads_back(made.rotate(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), TURNED).translate(cq.Vector(*MOVED)))


def widest_unsupported(inner, ceiling, tips) -> float:
    """The widest flat stretch of ceiling with no tip or wall near: over a 1 mm grid, the largest of the smaller of the distance to
    the wall and to the nearest tip."""
    if inner is None:
        return 0.0
    wall = sampled(inner, 300)
    lo, hi = wall.min(0), wall.max(0)
    xs, ys = np.meshgrid(np.arange(lo[0], hi[0], 1.0), np.arange(lo[1], hi[1], 1.0), indexing="ij")
    points = np.column_stack([xs.ravel(), ys.ravel()])
    d = clearance(wall, points)
    near = d > 0
    if not near.any():
        return 0.0
    points, d = points[near], d[near]
    tip = np.array([(t[0], t[1]) for t in tips]) if tips else np.empty((0, 2))
    to_tip = np.sqrt(((points[:, None, :] - tip[None, :, :]) ** 2).sum(2)).min(1) if len(tip) else np.full(len(points), np.inf)
    return float(np.minimum(d, to_tip).max())


def support(hollowed, s: Settings = Settings(), number=None, banned=(), trying=None) -> Supported:
    """The support of a Hollowed (f17_hollow), or NoSupport. number: of the element, raised on the plate when given.
    banned: the settings (share of the spacing, swell of the balls) not to try; trying: called with each before it is."""
    import cadquery as cq

    base = inset(hollowed.hole, s.clear)
    inside = inset(hollowed.hole, s.clear + max(s.tip / 2, 0.5))
    if base is None or inside is None:
        raise NoSupport(OUTSIDE)
    area = sampled(inside)
    edge = sampled(hollowed.hole, 400)
    ceiling = Ceiling(hollowed.cavity)
    last = NO_TREE
    for share in SPACINGS:
        spacing = s.spacing * share
        segments, tips, trunks = tree(area, ceiling, s, spacing)
        if not tips:
            raise NoSupport(NO_TREE)
        plate, why = numbered(prism(base, s.plate), base, segments, s, number)
        for swell in SWELLS:
            if (share, swell) in banned:
                last = BROKEN
                continue
            if trying:
                trying((share, swell))
            try:
                found = solid_of_tree(segments, plate, s, swell)
            except Exception:
                continue
            try:
                made = mended(found[0]) if len(found) == 1 and found[0].isValid() else None
                whole = made is not None and holds(made, plate)
            except Exception:                                       # OpenCascade can also give up on repairing a union
                whole = False
            if not whole:
                last = BROKEN
                continue
            if sum(volume_of(x) for x in hollowed.shell.intersect(made).Solids()) > 0.01:
                last = TOUCHES
                continue
            points = [(q.x, q.y) for q in made.tessellate(0.03, 0.15)[0]]
            if clearance(edge, points).min() <= 0:
                last = OUTSIDE
                continue
            made.tessellate(0.05, 0.2)                              # as build_print does for the footprint
            if not written_on_a_plate(made):
                last = BROKEN
                continue
            return Supported(made, len(tips), trunks, round(widest_unsupported(hollowed.inner, ceiling, tips), 1),
                             volume_of(made), spacing, why)
    raise NoSupport(last)
