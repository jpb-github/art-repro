"""The solids of the paving elements with their top shapes, made with CadQuery.

Everything is built standing on the plane z = 0, x as in the front view and y upwards (the y of the view negated), z the height
towards the front; place() turns the result into the model. A shape that cannot be made on an element is reduced, or the element
stays flat; that is never an error: build() says what happened to the element.
"""
import io
import math
import os
import tempfile
from concurrent.futures import ProcessPoolExecutor

from f03_paving import _spans, flatten
from f05_elements import _place
from f07_tops import BORDER_EDGES, CAP, SHAPES, cups, cuts, dome, lean, low_point, rounded

FLAT = 0.01                       # below this height an element stays a face
TOGETHER = 24                     # more shaped elements than this are built on several processes
SHARE_OF_CORES = 0.8
THINNEST = 0.7                    # the border of a funnel is nowhere thinner than this share of the asked one
SHORT = 1e-3                      # a piece of an outline shorter than this is left out
LATTICE = 2.0                     # mm between the control points of the surface of the map, more on a large frame

FLOATS = ("top_angle", "top_cut_depth", "top_bulge", "top_edge_radius", "top_border", "top_depth", "top_bevel", "top_dish_depth",
          "top_rim", "top_cup_size", "top_wall", "top_cup_depth")
INTS = ("top_facets", "top_follow", "top_seed")


def add_arguments(ap) -> None:
    ap.add_argument("--top-shape", required=True, choices=SHAPES, dest="top_shape")
    ap.add_argument("--top-border-edge", required=True, choices=BORDER_EDGES, dest="top_border_edge")
    for kind, names in ((float, FLOATS), (int, INTS)):
        for name in names:
            ap.add_argument("--" + name.replace("_", "-"), type=kind, required=True, dest=name)


# ---- outlines ----

def local(pieces) -> tuple:
    """The pieces of an element in the coordinates the solids are built in."""
    return tuple(tuple((x, -y) for x, y in piece) for piece in pieces)


def wire_of(pieces):
    import cadquery as cq
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
    from OCP.Geom import Geom_BezierCurve
    from OCP.gp import gp_Pnt
    from OCP.TColgp import TColgp_Array1OfPnt

    kept = [p for p in pieces if sum(math.dist(a, b) for a, b in zip(p, p[1:])) > SHORT]
    edges = []
    for i, piece in enumerate(kept):
        piece = (kept[i - 1][-1], *piece[1:])                          # starts where the one before ends
        points = [gp_Pnt(x, y, 0) for x, y in piece]
        if len(points) == 2:
            edges.append(cq.Edge(BRepBuilderAPI_MakeEdge(*points).Edge()))
        else:
            poles = TColgp_Array1OfPnt(1, len(points))
            for n, point in enumerate(points):
                poles.SetValue(n + 1, point)
            edges.append(cq.Edge(BRepBuilderAPI_MakeEdge(Geom_BezierCurve(poles)).Edge()))
    return cq.Wire.assembleEdges(edges)


def prism(wire, height: float):
    import cadquery as cq

    return cq.Solid.extrudeLinear(cq.Face.makeFromWires(wire), cq.Vector(0, 0, height))


def good(solids, limit: float):
    """The solid, when it is one, valid and of a volume in (0, limit]; else None."""
    if len(solids) != 1:
        return None
    s = solids[0]
    return s if s.isValid() and 0 < s.Volume() <= limit * 1.001 else None


def volume_of(shape) -> float:
    """The volume, precisely: Volume() of CadQuery can be 10 % off on the long curved walls of a cup."""
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps

    properties = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape.wrapped, properties, 1e-5, True)
    return properties.Mass()


def survives(solid) -> bool:
    """Whether the solid is still one valid solid after a STEP file: some fillets are valid only until they are written."""
    import cadquery as cq

    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "check.step")
        solid.exportStep(path)
        back = cq.importers.importStep(path).solids().vals()
    return len(back) == 1 and back[0].isValid()


def within(solid, other, slack: float = 0.05) -> bool:
    """Whether the solid stays in the box of the other: a fillet that went wrong can leave it."""
    a, b = solid.BoundingBox(), other.BoundingBox()
    return all(getattr(a, k + "min") >= getattr(b, k + "min") - slack and getattr(a, k + "max") <= getattr(b, k + "max") + slack
               for k in "xyz")


def _length(piece) -> float:
    return sum(math.dist(a, b) for a, b in zip(piece, piece[1:]))


def merged(pieces, short: float) -> tuple:
    """The outline without its pieces shorter than `short`: the two neighbours of each meet in the middle of it."""
    pieces = [list(p) for p in pieces]
    while len(pieces) > 3:
        i = min(range(len(pieces)), key=lambda k: _length(pieces[k]))
        if _length(pieces[i]) >= short:
            break
        a, b = pieces[i][0], pieces[i][-1]
        middle = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        for piece, end, old in ((pieces[i - 1], True, a), (pieces[(i + 1) % len(pieces)], False, b)):
            dx, dy = middle[0] - old[0], middle[1] - old[1]
            moved = (-1,) if end else (0,)                              # the end point, and the handle beside it of a curve
            if len(piece) == 4:
                moved = (-1, -2) if end else (0, 1)
            for n in moved:
                piece[n] = (piece[n][0] + dx, piece[n][1] + dy)
        del pieces[i]
    return tuple(tuple(p) for p in pieces)


def spline_of(wire, points: int):
    """The wire again as one smooth spline through points of it."""
    import cadquery as cq

    return cq.Wire.assembleEdges([cq.Edge.makeSpline([wire.positionAt(i / points) for i in range(points)], periodic=True)])


def outlines(pieces, room: float):
    """(wire, changed): the outline as it is, then ever more simplified, for what OpenCascade cannot do on the exact one."""
    yield wire_of(pieces), False
    seen = {pieces}
    for short in (1.0, 2.0, 3.0):
        simpler = merged(pieces, min(short, 0.5 * room))
        if simpler not in seen:
            seen.add(simpler)
            yield wire_of(simpler), True
    yield spline_of(wire_of(pieces), 40), True


def treated(element, pieces, make, edges_of, treat, sizes):
    """(solid, size, changed): make(wire) with treat(solid, size, edges) done on its edges edges_of(solid), at the first size that
    works on the first outline that allows one; (None, 0, False) when none does."""
    for wire, changed in outlines(pieces, element.room):
        try:
            solid = make(wire)
        except Exception:
            continue
        if solid is None:
            continue
        for size in sizes:
            try:
                out = good(treat(solid, size, edges_of(solid)).Solids(), solid.Volume())
            except Exception:
                continue
            if out is not None and within(out, solid) and survives(out):
                return out, size, changed
    return None, 0, False


# ---- cuts ----

def share_left(poly, planes, height: float, n: int = 60) -> float:
    """The share of the prism of the outline that the cuts leave, from the heights on a grid: the check of what OpenCascade did."""
    ys = [p[1] for p in poly]
    low, step = min(ys), (max(ys) - min(ys)) / n
    xs = [p[0] for p in poly]
    left, dx = min(xs), (max(xs) - min(xs)) / n
    total, count = 0.0, 0
    for row in range(n):
        y = low + (row + 0.5) * step
        for a, b in _spans(poly, y):
            for column in range(max(math.ceil((a - left) / dx - 0.5), 0), min(math.floor((b - left) / dx - 0.5), n - 1) + 1):
                x = left + (column + 0.5) * dx
                z = height
                for c, start in planes:
                    z = min(z, height - c.slope * max(0.0, x * c.nx + y * c.ny - start))
                total += z
                count += 1
    return total / (count * height) if count else 1.0


def cut_top(element, pieces, settings):
    import cadquery as cq

    height = element.height
    wire = wire_of(pieces)
    flat = prism(wire, height)
    poly = flatten(pieces, 48)                                       # fine: an oblique cut starts at the very edge
    xs, ys = zip(*poly)
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    size = 2 * (max(xs) - min(xs) + max(ys) - min(ys)) + 2 * height + 10
    peak = (element.label[0], -element.label[1])
    full = flat.Volume()
    drawn = cuts(settings.top_shape, poly, peak, height, angle=settings.top_angle, facets=settings.top_facets,
                 depth=settings.top_cut_depth, seed=settings.top_seed, number=element.number)
    # a plane that touches the top just at the edge of the outline defeats OpenCascade: an oblique cut starts a hair outside it
    margin = -0.02 if settings.top_shape == "oblique" else 0.0
    for nudge in (0.0, -0.03, 0.03):
        planes = [(c, c.start + margin + nudge) for c in drawn]
        solid = flat
        for c, start in planes:
            normal = cq.Vector(c.slope * c.nx, c.slope * c.ny, 1).normalized()
            shift = start - (cx * c.nx + cy * c.ny)                   # a point of the plane near the element
            at = cq.Vector(cx + shift * c.nx, cy + shift * c.ny, height)
            above = cq.Solid.extrudeLinear(cq.Face.makePlane(size, size, at, normal), normal * size)
            solid = good(solid.cut(above).Solids(), full)
            if solid is None:
                break
        if solid is not None and abs(solid.Volume() / full - share_left(poly, planes, height)) < 0.03:
            return solid, ()
    return None, ()


# ---- the surface of the height map ----

class MapSurface:
    """The height map as one smooth surface: a uniform cubic B-spline whose control points are a lattice of samples of the map, the
    same lattice for every element, so that neighbours meet in the same surface."""

    def __init__(self, height_map):
        m = self.map = height_map
        values = list(m.values)
        todo = [i for i, v in enumerate(values) if v is None]
        while todo:                                                    # outside the contour: the nearest values, spread outwards
            found = []
            for i in todo:
                column = i % m.cols
                near = [values[j] for j in (i - m.cols, i + m.cols, i - 1 if column else -1, i + 1 if column < m.cols - 1 else -1)
                        if 0 <= j < len(values) and values[j] is not None]
                if near:
                    found.append((i, sum(near) / len(near)))
            if not found:
                break
            for i, v in found:
                values[i] = v
            todo = [i for i in todo if values[i] is None]
        self.values = values
        self.spacing = max(LATTICE, m.cols * m.step / 150)

    def at(self, x: float, y: float) -> float:
        """The map at a point of the view, between its points in proportion."""
        m = self.map
        u = min(max((x - m.x0) / m.step - 0.5, 0.0), m.cols - 1.0)
        v = min(max((y - m.y0) / m.step - 0.5, 0.0), m.rows - 1.0)
        i, j = min(int(u), m.cols - 2), min(int(v), m.rows - 2)
        a, b = u - i, v - j
        k = j * m.cols + i
        return ((1 - b) * ((1 - a) * self.values[k] + a * self.values[k + 1])
                + b * ((1 - a) * self.values[k + m.cols] + a * self.values[k + m.cols + 1]))

    def face(self, box, height_of):
        """(face, highest control point) of the surface over the box (x0, x1, y0, y1) of the view, the control heights being
        height_of(map value)."""
        from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
        from OCP.Geom import Geom_BSplineSurface
        from OCP.gp import gp_Pnt
        from OCP.TColgp import TColgp_Array2OfPnt
        from OCP.TColStd import TColStd_Array1OfInteger, TColStd_Array1OfReal

        s, m = self.spacing, self.map
        i0, i1 = math.floor((box[0] - m.x0) / s) - 2, math.ceil((box[1] - m.x0) / s) + 2
        j0, j1 = math.floor((box[2] - m.y0) / s) - 2, math.ceil((box[3] - m.y0) / s) + 2
        nu, nv = i1 - i0 + 1, j1 - j0 + 1
        poles, highest = TColgp_Array2OfPnt(1, nu, 1, nv), 0.0
        for a in range(nu):
            for b in range(nv):
                x, y = m.x0 + (i0 + a) * s, m.y0 + (j0 + b) * s
                z = max(height_of(self.at(x, y)), 0.1)
                highest = max(highest, z)
                poles.SetValue(a + 1, b + 1, gp_Pnt(x, -y, z))

        def uniform(n):
            knots, mults = TColStd_Array1OfReal(1, n + 4), TColStd_Array1OfInteger(1, n + 4)
            for i in range(n + 4):
                knots.SetValue(i + 1, i)
                mults.SetValue(i + 1, 1)
            return knots, mults

        (uk, um), (vk, vm) = uniform(nu), uniform(nv)
        surface = Geom_BSplineSurface(poles, uk, vk, um, vm, 3, 3)
        return BRepBuilderAPI_MakeFace(surface, 1e-6).Face(), highest


def under(face, wire, top: float):
    """The part of the prism of the outline that is under the face (whose heights are between 0 and top)."""
    import cadquery as cq
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
    from OCP.gp import gp_Vec

    below = BRepPrimAPI_MakePrism(face, gp_Vec(0, 0, -(top + 10))).Shape()
    column = prism(wire, top + 1)
    return cq.Shape.cast(BRepAlgoAPI_Common(column.wrapped, below).Shape()).Solids()


def follow_top(element, pieces, settings, surface: MapSurface):
    wire = wire_of(pieces)
    xs, ys = zip(*flatten(element.pieces, 12))
    share = settings.top_follow / 100
    face, highest = surface.face((min(xs), max(xs), min(ys), max(ys)),
                                 lambda v: element.height + share * (v - element.height))
    return good(under(face, wire, highest), prism(wire, highest + 1).Volume()), ()


# ---- rounded and beveled ----

def dome_face(poly, curve, height: float, bulge: float):
    """The curved top over an outline: height at the top of the curve, height - bulge at the farthest point of the outline. A
    quadratic surface, written exactly as a Bezier surface of degree 2."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
    from OCP.Geom import Geom_BezierSurface
    from OCP.gp import gp_Pnt
    from OCP.TColgp import TColgp_Array2OfPnt

    c, s = math.cos(curve.angle), math.sin(curve.angle)

    def away(x, y):
        u, v = (x - curve.cx) * c + (y - curve.cy) * s, -(x - curve.cx) * s + (y - curve.cy) * c
        return u * u + (v / curve.oval) ** 2

    far = max(away(*p) for p in poly)
    xs, ys = zip(*poly)
    x0, x1, y0, y1 = min(xs) - 1, max(xs) + 1, min(ys) - 1, max(ys) + 1

    def controls(a, m, b):                          # of a quadratic, from its values at the start, the middle and the end
        return a, 2 * m - (a + b) / 2, b

    rows = [controls(*(height - bulge * away(x, y) / far for y in (y0, (y0 + y1) / 2, y1))) for x in (x0, (x0 + x1) / 2, x1)]
    columns = [controls(*(row[j] for row in rows)) for j in range(3)]
    poles = TColgp_Array2OfPnt(1, 3, 1, 3)
    for i, x in enumerate((x0, (x0 + x1) / 2, x1)):
        for j, y in enumerate((y0, (y0 + y1) / 2, y1)):
            poles.SetValue(i + 1, j + 1, gp_Pnt(x, y, columns[j][i]))
    return BRepBuilderAPI_MakeFace(Geom_BezierSurface(poles), 1e-6).Face()


def rounded_top(element, pieces, settings):
    height = element.height
    poly = flatten(pieces, 24)
    curve = dome(settings.top_seed, element.number, (element.label[0], -element.label[1]), element.room)
    bulge = min(settings.top_bulge, CAP * height, 1.5 * element.room)
    face = dome_face(poly, curve, height, bulge)
    notes = ["reduced"] if bulge < settings.top_bulge - 1e-9 else []

    def make(wire):
        return good(under(face, wire, height), prism(wire, height + 1).Volume())

    radius = min(settings.top_edge_radius, 0.2 * element.room, 0.6 * (height - bulge))
    if settings.top_edge_radius > 0:
        solid, used, changed = treated(
            element, pieces, make, lambda s: [e for e in s.Edges() if e.BoundingBox().zmin > 0.25 * height],   # around the top
            lambda s, r, edges: s.fillet(r, edges), (radius, radius / 2, radius / 4))
        if solid is not None:
            if used < settings.top_edge_radius - 1e-9:
                notes.append("reduced")
            return solid, tuple(notes) + (("outline",) if changed else ())
        notes.append("reduced")                                         # the edge stays sharp
    return make(wire_of(pieces)), tuple(notes)


def beveled_top(element, pieces, settings):
    height = element.height
    size = min(settings.top_bevel, 0.4 * height, 0.35 * element.room)
    solid, used, changed = treated(
        element, pieces, lambda wire: prism(wire, height),
        lambda s: [e for e in s.Edges() if e.BoundingBox().zmin > height - 1e-3],
        lambda s, c, edges: s.chamfer(c, None, edges), (size, size / 2, size / 4))
    if solid is None:
        return None, ()
    notes = ("reduced",) if used < settings.top_bevel - 1e-9 else ()
    return solid, notes + (("outline",) if changed else ())


# ---- funnel ----

def _clearances(poly, points):
    """The distance of each point to the outline, negative outside it (numpy, which CadQuery brings: there are many points)."""
    import numpy as np

    p = np.asarray(points, float).reshape(-1, 1, 2)
    a = np.asarray(poly, float)
    d = np.roll(a, -1, axis=0) - a
    length = np.maximum((d * d).sum(1), 1e-18)
    t = np.clip(((p - a) * d).sum(2) / length, 0.0, 1.0)
    away = np.sqrt(((p - a - t[:, :, None] * d) ** 2).sum(2)).min(1)
    x, y = p[:, :, 0], p[:, :, 1]
    crosses = (a[:, 1] > y) != (a[:, 1] + d[:, 1] > y)
    at = a[:, 0] + (y - a[:, 1]) * d[:, 0] / np.where(d[:, 1] == 0, 1.0, d[:, 1])
    inside = (crosses & (x < at)).sum(1) % 2 == 1
    return np.where(inside, away, -away)


def _points(wire, n: int) -> list:
    """n points round a wire of one closed spline, by its parameter (far quicker than by length)."""
    from OCP.BRepAdaptor import BRepAdaptor_Curve

    (edge,) = wire.Edges()
    curve = BRepAdaptor_Curve(edge.wrapped)
    first, last = curve.FirstParameter(), curve.LastParameter()
    found = (curve.Value(first + (last - first) * i / n) for i in range(n))
    return [(p.X(), p.Y()) for p in found]


def _inset(wire, poly, distance: float, gap: float):
    """The outline `distance` inside the wire, as one smooth spline that stays at least `gap` from the outline; None when there is
    none. The exact offset is not kept: a funnel made on it comes back broken from a STEP file."""
    import cadquery as cq

    found = wire.offset2D(-distance)
    if not found:
        return None
    largest = max(found, key=lambda w: cq.Face.makeFromWires(w).Area())
    length = largest.Length()
    longer = (int(length / 2.5), int(length / 1.2))                    # a long outline needs more points to be followed closely
    for points in (48, 96, 160, *(n for n in longer if n > 160)):
        smooth = spline_of(largest, points)
        if _clearances(poly, _points(smooth, max(500, int(length)))).min() >= gap:
            return smooth
    return None


def _funnel(wire, poly, height: float, border: float, settings, number: int):
    """(solid, deep): the prism of the wire with a funnel of this border, deep false when the width of the element limited its
    depth; None when it cannot be made."""
    import cadquery as cq

    gap = THINNEST * border
    rounded = settings.top_border_edge == "rounded"
    lip = min(0.5, 0.45 * border) if rounded else 0.0
    inner = _inset(wire, poly, border, gap)
    mouth = _inset(wire, poly, border - lip, 0.6 * (border - lip)) if rounded else inner
    if inner is None or mouth is None:
        return None
    rim = _points(inner, 150)
    area = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(rim, rim[1:] + rim[:1]))) / 2
    middle = (sum(x for x, _ in rim) / len(rim), sum(y for _, y in rim) / len(rim))
    (px, py), room = _place(rim, middle)
    aside = lean(settings.top_seed, number)
    depth = min(settings.top_depth, CAP * height, 2.5 * room)
    deep = depth >= min(settings.top_depth, CAP * height) - 1e-9
    top = inner.translate(cq.Vector(0, 0, height - lip))
    c = inner.BoundingBox().center
    for scale, sideways in ((0.2, 0.2), (0.15, 0.0), (0.05, 0.0)):
        tx, ty = px + aside[0] * sideways * room, py + aside[1] * sideways * room
        # the straight walls from the rim to the bottom must stay inside the element, also where the outline is concave
        between = [(x + t * (tx + scale * (x - c.x) - x), y + t * (ty + scale * (y - c.y) - y))
                   for x, y in rim for t in (0.25, 0.5, 0.75, 1.0)]
        if _clearances(poly, between).min() < gap:
            continue
        low = inner.scale(scale)
        at = low.BoundingBox().center
        low = low.translate(cq.Vector(tx - at.x, ty - at.y, height - depth - at.z))
        above = mouth.translate(cq.Vector(0, 0, height))
        higher = mouth.translate(cq.Vector(0, 0, height + 0.5))
        hole = cq.Solid.makeLoft([low, top], True)
        hole = hole.fuse(cq.Solid.makeLoft([top, above, higher] if rounded else [top, higher], True))
        flat = prism(wire, height)
        solid = good(flat.cut(hole).Solids(), flat.Volume())
        # a cut can leave most of the prism without any error: what is gone is checked against the cone from the rim
        cone = area * depth * (1 + scale + scale * scale) / 3
        if solid is None or flat.Volume() - solid.Volume() < 0.7 * cone or not survives(solid):
            continue
        if rounded:                                                    # the two edges of the border, where that works
            radius = min(0.3, 0.4 * (border - lip))
            try:
                edges = [e for e in solid.Edges() if e.BoundingBox().zmin > height - 1e-3]
                out = good(solid.fillet(radius, edges).Solids(), solid.Volume())
                if out is not None and within(out, solid) and survives(out):
                    solid = out
            except Exception:
                pass
        return solid, deep
    return None


def funnel_top(element, pieces, settings):
    asked = settings.top_border
    first = asked if element.room >= asked + 0.6 else min(asked, 0.5 * element.room)
    poly = flatten(pieces, 48)
    for wire, changed in outlines(pieces, element.room):
        for border in (first, 0.6 * first):
            if border < min(asked, 0.4):
                continue
            try:
                made = _funnel(wire, poly, element.height, border, settings, element.number)
            except Exception:
                continue
            if made is not None:
                solid, deep = made
                notes = () if deep and border >= asked - 1e-9 else ("reduced",)
                return solid, notes + (("outline",) if changed else ())
    return None, ()


# ---- dish ----

RINGS = (0.06, 0.3, 0.55, 0.75, 0.9, 1.0)       # the outlines the surface of a dish goes through, as shares of its rim


def _dish(wire, poly, height: float, rim: float, depth: float, lows):
    """The prism of the wire hollowed inside a rim of this width, down to the first of the low points that allows it; None when
    it cannot be made. The hollow is a smooth surface through copies of the rim's inner outline, shrunk towards the low point and
    lowered as a parabola."""
    import cadquery as cq

    gap = THINNEST * rim
    inner = _inset(wire, poly, rim, gap)
    if inner is None:
        return None
    edge = _points(inner, 150)
    area = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(edge, edge[1:] + edge[:1]))) / 2
    middle = (sum(x for x, _ in edge) / len(edge), sum(y for _, y in edge) / len(edge))
    deepest, _ = _place(edge, middle)
    flat = prism(wire, height)
    for low in (*lows, deepest):
        # the surface runs along the lines from the rim to the low point: they must stay inside, also where the outline is concave
        between = [(low[0] + s * (x - low[0]), low[1] + s * (y - low[1])) for x, y in edge for s in RINGS[:-1]]
        if _clearances(poly, between).min() < gap:
            continue
        rings = [inner.scale(s).translate(cq.Vector((1 - s) * low[0], (1 - s) * low[1], height - depth * (1 - s * s)))
                 for s in RINGS]
        hole = cq.Solid.makeLoft(rings, False)
        hole = hole.fuse(cq.Solid.makeLoft([rings[-1], rings[-1].translate(cq.Vector(0, 0, 0.5))], True))
        solid = good(flat.cut(hole).Solids(), flat.Volume())
        # the bowl holds half of the prism over the rim; a cut can leave most of that without any error
        if solid is not None and volume_of(flat) - volume_of(solid) >= 0.4 * area * depth and survives(solid):
            return solid
    return None


def dish_top(element, pieces, settings):
    asked = settings.top_rim
    first = asked if element.room >= asked + 0.6 else min(asked, 0.5 * element.room)
    depth = min(settings.top_dish_depth, CAP * element.height)
    label = (element.label[0], -element.label[1])
    low = low_point(settings.top_seed, element.number, label, max(element.room - first, 0.0))
    poly = flatten(pieces, 48)
    for wire, changed in outlines(pieces, element.room):
        for rim in (first, 0.6 * first):
            if rim < min(asked, 0.4):
                continue
            try:
                solid = _dish(wire, poly, element.height, rim, depth, (low, label))
            except Exception:
                continue
            if solid is not None:
                notes = () if rim >= asked - 1e-9 and depth >= settings.top_dish_depth - 1e-9 else ("reduced",)
                return solid, notes + (("outline",) if changed else ())
    return None, ()


# ---- tube cluster ----

# (points of the spline of a mouth, size of the bottom as a share of the mouth, how far the mouth is drawn in, in walls): a cup
# that fails is tried again with the next
MOUTHS = ((36, 0.2, 0.0), (36, 0.2, 0.25), (30, 0.15, 0.45), (48, 0.25, 0.3), (20, 0.2, 0.6))


def _drawn_in(points, by: float) -> list:
    """The points of a closed line each moved `by` towards its inner side."""
    if not by:
        return list(points)
    turn = 1 if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1])) > 0 else -1
    out = []
    for i, (x, y) in enumerate(points):
        (ax, ay), (bx, by_) = points[i - 1], points[(i + 1) % len(points)]
        length = math.hypot(bx - ax, by_ - ay) or 1.0
        out.append((x - turn * by * (by_ - ay) / length, y + turn * by * (bx - ax) / length))
    return out


def _cup(cell, poly, wall: float, height: float, depth: float, points: int, scale: float, pull: float):
    """(hole, volume of it under the top): the funnel of one cup, from its rounded mouth down to a small copy of it; None when it
    would not keep the walls or comes out wrong."""
    import cadquery as cq

    through = _drawn_in(list(rounded(cell, points)), pull * wall)
    mouth = cq.Wire.assembleEdges([cq.Edge.makeSpline([cq.Vector(x, y, 0) for x, y in through], periodic=True)])
    rim = _points(mouth, 96)
    # half of the wall between two cups is each one's: neither takes more than 30 % of its half
    if _clearances(cell, rim).min() < -0.15 * wall or _clearances(poly, rim).min() < THINNEST * wall:
        return None
    area = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(rim, rim[1:] + rim[:1]))) / 2
    depth = min(depth, CAP * height, 1.8 * math.sqrt(area / math.pi))           # a narrow cup is shallower
    (px, py), _ = _place(rim, (sum(x for x, _ in rim) / len(rim), sum(y for _, y in rim) / len(rim)))
    between = [(x + t * (1 - scale) * (px - x), y + t * (1 - scale) * (py - y)) for x, y in rim for t in (0.25, 0.5, 0.75, 1.0)]
    if _clearances(cell, between).min() < -0.15 * wall:
        return None
    top = mouth.translate(cq.Vector(0, 0, height))
    low = mouth.scale(scale).translate(cq.Vector((1 - scale) * px, (1 - scale) * py, height - depth))
    bowl = cq.Solid.makeLoft([low, top], True)
    volume = volume_of(bowl)
    if not bowl.isValid() or abs(volume / (area * depth * (1 + scale + scale * scale) / 3) - 1) > 0.05:
        return None
    return bowl.fuse(cq.Solid.makeLoft([top, mouth.translate(cq.Vector(0, 0, height + 0.5))], True)), volume


def _cut_by(solid, holes, volume: float, slack: float):
    """The solid with the holes cut out, when it is one valid solid that has lost their volume (a cut can fail without any
    error); else None."""
    left = solid.cut(*holes).Solids()
    if len(left) != 1 or not left[0].isValid() or abs(volume_of(solid) - volume_of(left[0]) - volume) > slack:
        return None
    return left[0]


def _cut_cups(flat, bowls, one_by_one: bool):
    """(solid, cups cut): the prism with the cups; each of `bowls` is the list of the ways to make one cup. All at once when that
    takes away what it should, else one at a time, each checked."""
    if not one_by_one:
        first = [ways[0] if ways[0] is not None else next((w for w in ways if w is not None), None) for ways in bowls]
        first = [way for way in first if way is not None]
        if first:
            solid = _cut_by(flat, [hole for hole, _ in first], sum(v for _, v in first), 0.3 * min(v for _, v in first))
            if solid is not None and len(first) == len(bowls):
                return solid, len(first)
    solid, done = flat, 0
    for ways in bowls:
        for way in ways:
            if way is None:
                continue
            hole, volume = way
            try:
                after = _cut_by(solid, [hole], volume, 0.05 * volume)
            except Exception:
                continue
            if after is None or (one_by_one and not survives(after)):
                continue
            solid, done = after, done + 1
            break
    return solid, done


class _Ways:
    """The ways to make one cup, each built when it is first asked for."""

    def __init__(self, *args):
        self.args, self.made = args, []

    def __getitem__(self, i):
        if i >= len(MOUTHS):
            raise IndexError(i)
        while len(self.made) <= i:
            try:
                self.made.append(_cup(*self.args, *MOUTHS[len(self.made)]))
            except Exception:
                self.made.append(None)
        return self.made[i]


def _inside(inner) -> list:
    """The polygon of the inner outline of a tube cluster, in which its cups are shared out."""
    return _points(inner, max(150, int(inner.Length() / 3)))


def _cluster(wire, poly, element, wall: float, settings):
    """(solid, cells, cups cut, limited) of the prism of the wire; None when there is no room for a cup or none can be cut."""
    inner = _inset(wire, poly, wall, THINNEST * wall)
    if inner is None:
        return None
    cells, limited = cups(settings.top_seed, element.number, _inside(inner), settings.top_cup_size, wall)
    if not cells:
        return None
    flat = prism(wire, element.height)
    bowls = [_Ways(cell, poly, wall, element.height, settings.top_cup_depth) for cell in cells]
    for one_by_one in (False, True):                        # when the whole does not come back from STEP: each cup checked so
        solid, done = _cut_cups(flat, bowls, one_by_one)
        if done and (one_by_one or survives(solid)):
            return solid, cells, done, limited
    return None


def _walls_of(element, settings):
    """The widths to try for the walls of an element."""
    asked = settings.top_wall
    first = asked if element.room >= asked + 0.6 else min(asked, 0.5 * element.room)
    return [wall for wall in (first, 0.6 * first) if wall >= min(asked, 0.4)]


def cluster_top(element, pieces, settings):
    poly = flatten(pieces, 48)
    for wire, changed in outlines(pieces, element.room):
        for wall in _walls_of(element, settings):
            try:
                made = _cluster(wire, poly, element, wall, settings)
            except Exception:
                continue
            if made is not None:
                solid, cells, done, limited = made
                notes = () if done == len(cells) and not limited and wall >= settings.top_wall - 1e-9 else ("reduced",)
                return solid, notes + (("outline",) if changed else ())
    return None, ()


# ---- one element ----

class Tops:
    """Builds the elements of one model."""

    def __init__(self, settings, height_map):
        self.settings = settings
        self.surface_map = height_map                                  # for the workers, which make their own surface
        self.surface = MapSurface(height_map) if settings.top_shape == "follow map" else None

    def build(self, element) -> tuple:
        """(shape, notes): the element standing on z = 0, a face when it has no height. notes: any of "reduced" (the shape is
        smaller than asked), "flat" (it could not be made) and "outline" (the outline was changed slightly to make it)."""
        import cadquery as cq

        pieces = local(element.pieces)
        if element.height < FLAT:
            return cq.Face.makeFromWires(wire_of(pieces)), ()
        shape = self.settings.top_shape
        if shape != "flat":
            try:
                if shape == "follow map":
                    solid, notes = follow_top(element, pieces, self.settings, self.surface)
                else:
                    make = {"oblique": cut_top, "faceted": cut_top, "rounded": rounded_top, "beveled": beveled_top,
                            "funnel": funnel_top, "dish": dish_top,
                            "tube cluster": cluster_top}[shape]
                    solid, notes = make(element, pieces, self.settings)
            except Exception:                                          # whatever OpenCascade cannot do on this outline
                solid, notes = None, ()
            if solid is not None:
                return solid, notes
            return prism(wire_of(pieces), element.height), ("flat",)
        return prism(wire_of(pieces), element.height), ()


_worker = None                                                          # the Tops of a worker process


def _start(settings, height_map) -> None:
    global _worker
    _worker = Tops(settings, height_map)


def _build_one(element) -> tuple:
    """In a worker: the element as BREP bytes (a shape itself cannot cross to another process) and its notes."""
    shape, notes = _worker.build(element)
    data = io.BytesIO()
    shape.exportBrep(data)
    return data.getvalue(), notes


def build_all(tops: Tops, elements) -> list:
    """(shape, notes) of every element, in their order; many shaped ones are built on most of the cores."""
    import cadquery as cq

    workers = min(61, int(SHARE_OF_CORES * (os.cpu_count() or 1)))
    if tops is None or tops.settings.top_shape == "flat" or len(elements) <= TOGETHER or workers < 2:
        return [tops.build(e) for e in elements]
    with ProcessPoolExecutor(workers, initializer=_start, initargs=(tops.settings, tops.surface_map)) as pool:
        return [(cq.Shape.importBrep(io.BytesIO(data)), notes) for data, notes in pool.map(_build_one, elements)]


def place(frame, shape):
    """A shape built on z = 0 put on the front face of the backing, its height towards the front of the frame."""
    import cadquery as cq

    return shape.rotate(cq.Vector(0, 0, 0), cq.Vector(1, 0, 0), 90).translate(cq.Vector(0, frame.backing_y, frame.height))
