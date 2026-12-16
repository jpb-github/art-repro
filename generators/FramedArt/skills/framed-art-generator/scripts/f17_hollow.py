"""A paving element hollowed for inside lighting: a thin skin over the walls and the top, a floor with the middle open.

The element stands on z = 0 as f08_shapes builds it. The shell is the element minus a cavity (the element moved inwards by the
skin, from the floor up) minus the opening (the outline moved inwards by the border, through the floor). The light comes in
through the opening; the supports of the top (f18_support.py) stand in it and are pulled out downwards.

The cavity is made in three ways, the first that gives a good one: OpenCascade's offset of the solid, a smooth surface under the
top found from the heights of the top (a ball rolled under it), or the outline moved in under the element moved down. Every
shell is checked: one valid solid, the volume expected, a skin nowhere thinner than 85 % of the asked one, and still one valid
solid after a STEP file. A element that cannot be hollowed raises NotHollowed with the reason; it is left out and listed.
Only straight elements: bent ones (f11_bend.py) are not hollowed.
"""
import math
from dataclasses import dataclass

import numpy as np

from f08_shapes import prism, under, volume_of

MIN_BORDER = 3.0                  # mm, narrowest border tried
MIN_OPENING = 20.0                # mm2, smallest opening worth making
THIN = 0.85                       # a skin thinner than this share of the asked one is refused
STEP = 0.7                        # mm, grid of the heights of the top
OUTLINE = 0.4                     # mm, longest straight piece of an outline moved inwards (STEP cannot hold offset curves)

TOO_NARROW, NO_CAVITY, TOO_THIN, BAD_SHELL = "too narrow to open", "no cavity could be made", "skin too thin", "the shell is not valid"


class NotHollowed(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class Hollowed:
    shell: object                 # the solid to print
    cavity: object                # the empty space inside, its top is the ceiling
    hole: object                  # wire of the opening in the floor
    border: float                 # the border width used, mm (narrower than asked on a narrow outline)
    how: str                      # "offset", "field" or "moved down"
    skin: float                   # the thinnest wall measured, mm
    inner: object = None          # wire of the outline moved inwards by the skin: where the walls end


def reads_back(solid) -> bool:
    """Whether the solid is still one valid solid of the same volume (and not turned inside out: a negative volume) after a STEP
    file, which is what the slicer reads."""
    import os
    import tempfile
    import cadquery as cq

    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "check.step")
        solid.exportStep(path)
        back = cq.importers.importStep(path).solids().vals()
    before = volume_of(solid)
    return len(back) == 1 and back[0].isValid() and abs(volume_of(back[0]) - before) <= 0.01 * abs(before)


def mended(solid):
    """The solid, or the same cleaned or turned over, whichever reads back from a STEP file right; None when none does."""
    import cadquery as cq

    for option in (solid, solid.clean(), cq.Shape.cast(solid.wrapped.Reversed())):
        try:
            if option.isValid() and volume_of(option) > 0 and reads_back(option):
                return option
        except Exception:
            continue
    return None


def inset(wire, distance: float):
    """The wire of the largest piece of the outline moved inwards, as short straight edges when it comes out as offset curves;
    None when nothing is left."""
    import cadquery as cq

    found = wire.offset2D(-distance)
    if not found:
        return None
    best = max(found, key=lambda w: cq.Face.makeFromWires(w).Area())
    if any(e.geomType() == "OFFSET" for e in best.Edges()):
        points = []
        for e in best.Edges():
            n = max(2, int(e.Length() / OUTLINE) + 1)
            points += [e.positionAt(i / n) for i in range(n)]
        best = cq.Wire.makePolygon([cq.Vector(p.x, p.y, 0) for p in points], close=True)
    return best


def heights_on(solid, xs, ys):
    """The highest point of the solid over every point of a grid (nan where there is none), by drawing its triangles."""
    points, triangles = solid.tessellate(0.02, 0.15)
    v = np.array([(p.x, p.y, p.z) for p in points])
    h = np.full((len(xs), len(ys)), np.nan)
    dx, dy = xs[1] - xs[0], ys[1] - ys[0]
    for a, b, c in v[np.array(triangles)]:
        i0 = max(int(math.ceil((min(a[0], b[0], c[0]) - xs[0]) / dx)), 0)
        i1 = min(int(math.floor((max(a[0], b[0], c[0]) - xs[0]) / dx)), len(xs) - 1)
        j0 = max(int(math.ceil((min(a[1], b[1], c[1]) - ys[0]) / dy)), 0)
        j1 = min(int(math.floor((max(a[1], b[1], c[1]) - ys[0]) / dy)), len(ys) - 1)
        if i1 < i0 or j1 < j0:
            continue
        det = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(det) < 1e-12:
            continue
        gx, gy = np.meshgrid(xs[i0:i1 + 1], ys[j0:j1 + 1], indexing="ij")
        u = ((b[1] - c[1]) * (gx - c[0]) + (c[0] - b[0]) * (gy - c[1])) / det
        w = ((c[1] - a[1]) * (gx - c[0]) + (a[0] - c[0]) * (gy - c[1])) / det
        inside = (u >= -1e-9) & (w >= -1e-9) & (u + w <= 1 + 1e-9)
        z = np.where(inside, u * a[2] + w * b[2] + (1 - u - w) * c[2], np.nan)
        h[i0:i1 + 1, j0:j1 + 1] = np.fmax(h[i0:i1 + 1, j0:j1 + 1], z)
    return h


def _filled(h):
    """The grid with every nan given the value of the nearest number, found by spreading outwards."""
    h = h.copy()
    while np.isnan(h).any():
        gap = np.isnan(h)
        padded = np.pad(h, 1, constant_values=np.nan)
        for shifted in (padded[:-2, 1:-1], padded[2:, 1:-1], padded[1:-1, :-2], padded[1:-1, 2:]):
            take = np.isnan(h) & ~np.isnan(shifted)
            h[take] = shifted[take]
        if (np.isnan(h) == gap).all():
            raise ValueError("no heights")
    return h


def field_cavity(solid, wire, skin: float):
    """The cavity under a smooth surface: a ball of the skin's radius rolled under the top (the lower envelope of the heights of the
    top, each lowered by what is left of the radius), through a grid of points. For every top that is a height over the outline:
    dishes, domes, facets, funnels."""
    import cadquery as cq
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
    from OCP.Geom import Geom_BSplineSurface
    from OCP.TColgp import TColgp_Array2OfPnt
    from OCP.TColStd import TColStd_Array1OfInteger, TColStd_Array1OfReal
    from OCP.gp import gp_Pnt

    inner = inset(wire, skin)
    if inner is None:
        raise ValueError("no room for a cavity")
    bb = inner.BoundingBox()
    xs = np.arange(bb.xmin - 3 * STEP, bb.xmax + 3.01 * STEP, STEP)
    ys = np.arange(bb.ymin - 3 * STEP, bb.ymax + 3.01 * STEP, STEP)
    top = heights_on(solid, xs, ys)
    radius = 1.08 * skin                                    # a little more: the grid makes the surface come out slightly thin
    reach = int(radius / STEP)
    rolled = np.full(top.shape, np.inf)
    padded = np.pad(np.where(np.isnan(top), np.inf, top), reach, constant_values=np.inf)
    nu, nv = top.shape
    for di in range(-reach, reach + 1):
        for dj in range(-reach, reach + 1):
            d2 = (di * STEP) ** 2 + (dj * STEP) ** 2
            if d2 <= radius * radius:
                window = padded[reach + di:reach + di + nu, reach + dj:reach + dj + nv]
                rolled = np.minimum(rolled, window - math.sqrt(radius * radius - d2))
    rolled[np.isinf(rolled)] = np.nan
    z = _filled(rolled)

    poles = TColgp_Array2OfPnt(1, nu, 1, nv)
    for i, x in enumerate(xs):
        for j, y in enumerate(ys):
            poles.SetValue(i + 1, j + 1, gp_Pnt(float(x), float(y), float(z[i, j])))

    def uniform(n):
        knots, mults = TColStd_Array1OfReal(1, n + 4), TColStd_Array1OfInteger(1, n + 4)
        for i in range(n + 4):
            knots.SetValue(i + 1, i)
            mults.SetValue(i + 1, 1)
        return knots, mults

    (uk, um), (vk, vm) = uniform(nu), uniform(nv)
    face = BRepBuilderAPI_MakeFace(Geom_BSplineSurface(poles, uk, vk, um, vm, 3, 3), 1e-6).Face()
    parts = under(face, inner, float(z.max()) + 1)
    if not parts:
        raise ValueError("no cavity under the surface")
    return max(parts, key=volume_of)


def _offset(solid, distance: float):
    from OCP.BRepOffsetAPI import BRepOffsetAPI_MakeOffsetShape
    import cadquery as cq

    maker = BRepOffsetAPI_MakeOffsetShape()
    maker.PerformByJoin(solid.wrapped, -distance, 1e-4)
    out = cq.Shape.cast(maker.Shape())
    solids = out.Solids() or [cq.Solid.makeSolid(out.Shells()[0]).fix()]
    if len(solids) != 1 or not solids[0].isValid() or not 0 < volume_of(solids[0]) < volume_of(solid):
        raise ValueError("offset failed")
    return solids[0]


def thinnest(cavity, solid, bottom: float) -> float:
    """The smallest distance from the cavity to the outside above the floor."""
    import cadquery as cq

    outer = cq.Compound.makeCompound([f for f in solid.Faces() if f.BoundingBox().zmax > bottom + 0.5])
    return cavity.distance(outer)


def cavity_of(solid, wire, skin: float, bottom: float) -> tuple:
    """(cavity, how, the thinnest wall) or raises NotHollowed."""
    import cadquery as cq

    b = solid.BoundingBox()
    above = cq.Solid.makeBox(b.xlen + 20, b.ylen + 20, b.zlen + 20, cq.Vector(b.xmin - 10, b.ymin - 10, bottom))
    thin = None
    for how in ("offset", "field", "moved down"):
        try:
            if how == "offset":
                inner = _offset(solid, skin)
            elif how == "field":
                inner = field_cavity(solid, wire, skin)
            else:
                column = prism(inset(wire, skin), b.zmax + 1)
                inner = column.intersect(solid.translate(cq.Vector(0, 0, -skin))).Solids()[0]
            parts = inner.intersect(above).Solids()
            if not parts:
                continue
            best = max(parts, key=volume_of)
            if not best.isValid() or volume_of(best) <= 0:
                continue
            wall = thinnest(best, solid, bottom)
            if wall >= THIN * skin:
                return best, how, wall
            thin = wall if thin is None else max(thin, wall)
        except Exception:
            continue
    raise NotHollowed(TOO_THIN if thin is not None else NO_CAVITY)


def hollow(solid, wire, skin: float = 1.2, bottom: float = 2.0, border: float = 5.0) -> Hollowed:
    """The shell of a straight element. wire: its outline at z = 0 (f08_shapes.wire_of(local(element.pieces)))."""
    import cadquery as cq

    cavity, how, wall = cavity_of(solid, wire, skin, bottom)
    for width in dict.fromkeys((border, max(MIN_BORDER, 0.8 * border), max(MIN_BORDER, 0.6 * border), MIN_BORDER)):
        hole = inset(wire, width)
        if hole is None or cq.Face.makeFromWires(hole).Area() < MIN_OPENING:
            continue
        opening = prism(hole, bottom + 1.0).translate(cq.Vector(0, 0, -0.5))
        left = solid.cut(cavity, opening).Solids()
        if len(left) != 1 or not left[0].isValid():
            continue
        shell = left[0]
        expected = volume_of(solid) - volume_of(cavity) - cq.Face.makeFromWires(hole).Area() * bottom
        shell = mended(shell) if abs(volume_of(shell) - expected) <= 0.03 * volume_of(solid) else None
        if shell is None:
            raise NotHollowed(BAD_SHELL)
        return Hollowed(shell, cavity, hole, width, how, wall, inset(wire, skin))
    raise NotHollowed(TOO_NARROW)
