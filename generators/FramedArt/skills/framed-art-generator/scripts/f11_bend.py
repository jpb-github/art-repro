"""The transformed elements of the 3D model: each finished solid, whatever its top, is widened and narrowed by its profile
(f13_shaping.py) and bent round its arc (f09_curves.py), by moving its surfaces, edges and corners; the cutouts follow. The
profile is applied to the standing element, then the bend, so a curved element is shaped square to its curved middle line.
Generator only (CadQuery and numpy).

The solid is first written as B-splines. Knots are added only along the directions in which the height changes (the move is a
plain stretch at one height, so a level top needs none), for a profile where its curves run, then every control point is moved. A
result counts only when it is one valid solid of the volume the move must give, also after a STEP file; else it is tried finer,
and then that arc or shape is given up and the others are decided again.
"""
import io
import math
import os
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

from f08_shapes import FLAT, SHARE_OF_CORES, TOGETHER, survives, volume_of
from f10_bending import Choice, body_of, decide, opening_of, wishes_of
from f13_shaping import asked as asked_shape, profile
from f14_waisting import NONE, Shape, decide as decide_shapes

CLOSE = 0.05                      # mm: how near the bent surfaces are meant to be to the exact bend
FINER = (1.0, 2.0)                # the knots of the first and of the second try, as a share of what CLOSE needs
TRIES = 3                         # arcs of one element that may fail to bend before it is left straight
SHAPING_SHARES = (1.0, 0.5, 0.0)  # of the asked shaping, after each shape of an element that could not be made
PIECES = (3, 24)                  # the least and the most pieces one curve of a profile is cut in


def _each(shape, kind):
    from OCP.TopExp import TopExp
    from OCP.TopTools import TopTools_IndexedMapOfShape

    found = TopTools_IndexedMapOfShape()
    TopExp.MapShapes_s(shape, kind, found)
    return [found.FindKey(i) for i in range(1, found.Size() + 1)]


def _spans(rise: float, run: float, radius: float, finer: float) -> int:
    """How many pieces a direction in which the height changes by `rise`, while going `run` across, is cut in."""
    if rise < 0.01:
        return 1
    return min(32, max(2, math.ceil(finer * math.sqrt(rise * (rise + 2 * run) / (6 * CLOSE * radius)))))


def _extent(points) -> tuple:
    """(rise, run) of a line of points: how far it goes up and across."""
    xs, ys, zs = zip(*((p.X(), p.Y(), p.Z()) for p in points))
    return max(zs) - min(zs), math.hypot(max(xs) - min(xs), max(ys) - min(ys))


def _widest(lines) -> tuple:
    """The largest rise and the largest run among lines of points."""
    return tuple(max(values) for values in zip(*(_extent(line) for line in lines)))


def _cut(first: float, last: float, spans: int, insert) -> None:
    for i in range(1, spans):
        insert(first + (last - first) * i / spans, 1, 1e-9, True)


def _shape_knots(lines, shape, finer: float) -> list:
    """Where a direction is cut for a profile. lines: along it, samples of (parameter, point); shape: (profile, height, axis).
    Each of the two curves of the profile gets the pieces that bring the moved surface within CLOSE of the exact one, spread
    where the lines run through it."""
    if shape is None:
        return []
    profile, height, (ax, ay) = shape
    away = max(math.hypot(p.X() - ax, p.Y() - ay) for line in lines for _, p in line)
    pieces = []
    for amount in (abs(1 - profile.neck), abs(profile.top - profile.neck)):
        n = math.ceil(finer * math.sqrt(away * amount * 0.82 / CLOSE))
        pieces.append(0 if amount < 1e-9 else min(max(n, PIECES[0]), int(PIECES[1] * finer)))
    runs = []
    for line in lines:
        phases = [profile.phase(p.Z() / height) for _, p in line]
        run = [0.0]
        for a, b in zip(phases, phases[1:]):
            run.append(run[-1] + abs(b - a) * pieces[0 if (a + b) / 2 <= 1 else 1])
        runs.append(run)
    line, run = max(zip(lines, runs), key=lambda pair: pair[1][-1])
    if run[-1] < 0.05:
        return []
    spans, found, i = max(2, math.ceil(run[-1])), [], 0
    for k in range(1, spans):
        goal = run[-1] * k / spans
        while run[i + 1] < goal:
            i += 1
        share = (goal - run[i]) / max(run[i + 1] - run[i], 1e-12)
        found.append(line[i][0] + share * (line[i + 1][0] - line[i][0]))
    return found


def _moved(solid, move, radius: float | None, finer: float, shape=None):
    """The solid with all its geometry moved by `move`: a bend of this radius, a profile (shape: see _shape_knots), or both."""
    import cadquery as cq
    from OCP.BRep import BRep_Builder, BRep_Tool
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Copy, BRepBuilderAPI_NurbsConvert
    from OCP.BRepLib import BRepLib
    from OCP.Geom import Geom_BezierCurve, Geom_BezierSurface
    from OCP.GeomConvert import GeomConvert
    from OCP.gp import gp_Pnt
    from OCP.ShapeFix import ShapeFix_Shape, ShapeFix_ShapeTolerance
    from OCP.ShapeUpgrade import ShapeUpgrade_RemoveLocations
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_VERTEX
    from OCP.TopLoc import TopLoc_Location
    from OCP.TopoDS import TopoDS

    # a solid that was only repositioned keeps its geometry where it was, and moving that would move nothing: written out first
    unplaced = ShapeUpgrade_RemoveLocations()
    unplaced.Remove(BRepBuilderAPI_Copy(solid.wrapped).Shape())
    nurbs = BRepBuilderAPI_NurbsConvert(unplaced.GetResult(), True).Shape()
    builder = BRep_Builder()

    def to(p):
        return gp_Pnt(*move(p.X(), p.Y(), p.Z()))

    for item in _each(nurbs, TopAbs_FACE):
        face = TopoDS.Face_s(item)
        surface = BRep_Tool.Surface_s(face)
        if isinstance(surface, Geom_BezierSurface):                 # the same surface as a B-spline, keeping its edges on it
            drawn = [(edge, BRep_Tool.CurveOnSurface_s(edge, face, 0, 1))
                     for edge in (TopoDS.Edge_s(e) for e in _each(face, TopAbs_EDGE))]
            surface = GeomConvert.SurfaceToBSplineSurface_s(surface)
            builder.UpdateFace(face, surface, TopLoc_Location(), BRep_Tool.Tolerance_s(face))
            for edge, on_it in drawn:
                builder.UpdateEdge(edge, on_it, face, BRep_Tool.Tolerance_s(edge))
        u0, u1, v0, v1 = surface.Bounds()
        grid = [[surface.Value(u0 + (u1 - u0) * i / 8, v0 + (v1 - v0) * j / 8) for j in range(9)] for i in range(9)]
        (rise_u, run_u), (rise_v, run_v) = _widest(zip(*grid)), _widest(grid)
        more_u = more_v = []
        if shape is not None:
            us = [u0 + (u1 - u0) * i / 64 for i in range(65)]
            vs = [v0 + (v1 - v0) * i / 64 for i in range(65)]
            more_u = _shape_knots([[(u, surface.Value(u, v)) for u in us] for v in vs[::8]], shape, finer)
            more_v = _shape_knots([[(v, surface.Value(u, v)) for v in vs] for u in us[::8]], shape, finer)
        for rise, degree, other in ((rise_u, surface.UDegree(), True), (rise_v, surface.VDegree(), False)):
            if rise >= 0.01 and degree < 3:
                surface.IncreaseDegree(max(surface.UDegree(), 3) if other else surface.UDegree(),
                                       surface.VDegree() if other else max(surface.VDegree(), 3))
        if radius is not None:
            _cut(u0, u1, _spans(rise_u, run_u, radius, finer), surface.InsertUKnot)
            _cut(v0, v1, _spans(rise_v, run_v, radius, finer), surface.InsertVKnot)
        for knot in more_u:
            surface.InsertUKnot(knot, 1, 1e-7, False)
        for knot in more_v:
            surface.InsertVKnot(knot, 1, 1e-7, False)
        for i in range(1, surface.NbUPoles() + 1):
            for j in range(1, surface.NbVPoles() + 1):
                surface.SetPole(i, j, to(surface.Pole(i, j)))
    for item in _each(nurbs, TopAbs_EDGE):
        edge = TopoDS.Edge_s(item)
        if BRep_Tool.Degenerated_s(edge):
            continue
        curve = BRep_Tool.Curve_s(edge, 0, 1)
        if isinstance(curve, Geom_BezierCurve):
            curve = GeomConvert.CurveToBSplineCurve_s(curve)
            builder.UpdateEdge(edge, curve, BRep_Tool.Tolerance_s(edge))
        first, last = curve.FirstParameter(), curve.LastParameter()
        rise, run = _extent([curve.Value(first + (last - first) * i / 16) for i in range(17)])
        if rise >= 0.01:
            ts = [first + (last - first) * i / 64 for i in range(65)]
            more = _shape_knots([[(t, curve.Value(t)) for t in ts]], shape, finer) if shape is not None else []
            curve.IncreaseDegree(max(curve.Degree(), 3))
            if radius is not None:
                _cut(first, last, _spans(rise, run, radius, finer), curve.InsertKnot)
            for knot in more:
                curve.InsertKnot(knot, 1, 1e-7, False)
        for i in range(1, curve.NbPoles() + 1):
            curve.SetPole(i, to(curve.Pole(i)))
    for item in _each(nurbs, TopAbs_VERTEX):
        vertex = TopoDS.Vertex_s(item)
        builder.UpdateVertex(vertex, to(BRep_Tool.Pnt_s(vertex)), BRep_Tool.Tolerance_s(vertex))
    ShapeFix_ShapeTolerance().LimitTolerance(nurbs, 0.02, 0.1)
    # the edges and the surfaces are moved apart from each other: bring them together again, else faces of shaped tops are refused
    BRepLib.SameParameter_s(nurbs, 1e-4, True)
    healer = ShapeFix_Shape(nurbs)
    healer.Perform()
    return cq.Shape.cast(healer.Shape())


def _volume_after(solid, arc, axis, profile, height: float) -> float:
    """The volume the move must give: the old one in the share that the stretch of every point adds up to, summed over the skin
    of the solid. A profile stretches by the square of its width; a bend by the distance from the middle line towards its inside,
    which without a profile the centre of mass gives at once."""
    import cadquery as cq
    import numpy as np
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Copy
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps

    if profile is None:
        properties = GProp_GProps()
        BRepGProp.VolumeProperties_s(solid.wrapped, properties, 1e-5, True)
        middle = properties.CentreOfMass()
        return properties.Mass() * (1 - ((middle.X() - axis[0]) * arc.ux + (middle.Y() - axis[1]) * arc.uy) / arc.radius)
    skin = cq.Shape.cast(BRepBuilderAPI_Copy(solid.wrapped).Shape())            # the mesh stays off the solid itself
    points, corners = skin.tessellate(0.001, 0.1)
    points = np.array([(p.x - axis[0], p.y - axis[1], p.z) for p in points])
    triangles = points[np.array(corners)]
    top = max(float(points[:, 2].max()), 1e-6)
    low = min(float(points[:, 2].min()), 0.0)
    done = []
    while len(triangles):                          # no triangle may reach over much of the height: the stretch changes with it
        a, b, c = (triangles[:, i] for i in range(3))
        seen = np.abs((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])) > 1e-5
        triangles = triangles[seen]                # one seen on its edge from above adds nothing
        tall = np.ptp(triangles[:, :, 2], axis=1) > (top - low) / 12
        done.append(triangles[~tall])
        a, b, c = (triangles[tall][:, i] for i in range(3))
        ab, bc, ca = (a + b) / 2, (b + c) / 2, (c + a) / 2
        triangles = np.concatenate([np.stack(t, axis=1) for t in ((a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca))])
    triangles = np.concatenate(done)
    levels = np.linspace(low, top, 4001)
    k = np.array([profile.width(z / height) if profile is not None else 1.0 for z in levels])

    def summed(values):
        total = np.concatenate(([0.0], np.cumsum((values[1:] + values[:-1]) / 2 * np.diff(levels))))
        return total - np.interp(0.0, levels, total)

    squares, cubes = summed(k ** 2), summed(k ** 3)
    a, b, c = (triangles[:, i] for i in range(3))
    flat = ((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])) / 2   # the area seen from above
    middles = np.stack(((a + b) / 2, (b + c) / 2, (c + a) / 2), axis=1)
    x, y, z = middles[:, :, 0], middles[:, :, 1], middles[:, :, 2]
    new = np.interp(z, levels, squares)
    if arc is not None:
        new = new - (x * arc.ux + y * arc.uy) / arc.radius * np.interp(z, levels, cubes)
    return volume_of(solid) * float((new.mean(axis=1) * flat).sum() / (z.mean(axis=1) * flat).sum())


def bend(solid, arc, axis, profile=None, height: float = 0.0):
    """The solid, standing on z = 0, shaped by the profile (of an element of this height) and then bent round the arc, both about
    its middle line at `axis`; each may be missing. The solid itself when there is nothing to do, None when it fails."""
    if profile is not None and profile.plain:
        profile = None
    if arc is None and profile is None:
        return solid
    ax, ay = axis

    def move(x, y, z):
        px, py, pz = x - ax, y - ay, z
        if profile is not None:
            wide = profile.width(z / height)
            px, py = px * wide, py * wide
        if arc is not None:
            px, py, pz = arc.bend(px, py, pz)
        return px + ax, py + ay, pz

    shape = None if profile is None else (profile, height, axis)
    for finer in FINER:
        try:
            solids = _moved(solid, move, arc.radius if arc is not None else None, finer, shape).Solids()
            if (len(solids) == 1 and solids[0].isValid()
                    and abs(volume_of(solids[0]) / _volume_after(solid, arc, axis, profile, height) - 1) < 0.01
                    and survives(solids[0])):
                return solids[0]
        except Exception:                                           # whatever OpenCascade cannot do with this solid
            pass
    return None


def _bend_bytes(job):
    """In a worker: bend() on a solid passed as BREP bytes."""
    import cadquery as cq

    data, *rest = job
    out = bend(cq.Shape.importBrep(io.BytesIO(data)), *rest)
    if out is None:
        return None
    back = io.BytesIO()
    out.exportBrep(back)
    return back.getvalue()


def _bend_all(jobs) -> list:
    """bend() of every (solid, arc, axis[, profile, height]); many are done on most of the cores."""
    import cadquery as cq

    workers = min(61, int(SHARE_OF_CORES * (os.cpu_count() or 1)))
    if len(jobs) <= TOGETHER or workers < 2:
        return [bend(*job) for job in jobs]
    packed = []
    for solid, *rest in jobs:
        data = io.BytesIO()
        solid.exportBrep(data)
        packed.append((data.getvalue(), *rest))
    with ProcessPoolExecutor(workers) as pool:
        return [None if d is None else cq.Shape.importBrep(io.BytesIO(d)) for d in pool.map(_bend_bytes, packed)]


def _softened(wish: tuple, share: float) -> tuple:
    level, waist, top = wish
    return level, waist * share, 1 + (top - 1) * share


def transform_all(shapes, elements, settings, frame, moves: dict | None = None) -> tuple:
    """(shapes, counts): the finished elements (standing on z = 0, in their order), curved when settings.curving is "on" and then
    shaped when settings.shaping is; counts: "less" and "straight" of the curves, "small top" and "small waist" of the shapes.
    An element whose solid cannot be made gets less shaping, then none, and then another curve or none."""
    bodies = [body_of(e, shape.BoundingBox().zmax if e.height >= FLAT else 0.0) for e, shape in zip(elements, shapes)]
    flat = [e.height < FLAT for e in elements]
    curved, shaped = settings.curving == "on", settings.shaping == "on"
    wishes = [(0.0, 0.0)] * len(elements)
    if curved:
        wishes = wishes_of(bodies, settings.curve_seed, settings.curve_amount, settings.curve_randomness)
        wishes = [(0.0, 0.0) if none else wish for wish, none in zip(wishes, flat)]
    forms = [(0.5, 0.0, 1.0)] * len(elements)
    if shaped:
        forms = [(0.5, 0.0, 1.0) if none else asked_shape(settings.shape_seed, e.number, settings.waist_level,
                 settings.waist_amount, settings.shape_top, settings.shape_randomness) for e, none in zip(elements, flat)]
    made, banned, failures, softer = {}, set(), Counter(), Counter()
    opening = opening_of(frame)
    while True:                # ends: every round without a result takes some shaping or an arc from an element, which has few
        choices = decide(bodies, wishes, opening, frame.backing_y, banned=banned) if curved else [Choice(None, "")] * len(bodies)
        asked_now = [_softened(form, SHAPING_SHARES[softer[i]]) for i, form in enumerate(forms)]
        outlines = (decide_shapes(bodies, [c.arc for c in choices], asked_now, opening, frame.backing_y) if shaped
                    else [Shape(NONE, False, False)] * len(bodies))
        keys = [None if c.arc is None and o.profile.plain else (b.number, c.arc, None if o.profile.plain else o.profile)
                for b, c, o in zip(bodies, choices, outlines)]
        todo = [i for i, key in enumerate(keys) if key is not None and key not in made]
        done = _bend_all([(shapes[i].Solids()[0], choices[i].arc, bodies[i].axis, keys[i][2], bodies[i].height) for i in todo])
        failed = [i for i, solid in zip(todo, done) if solid is None]
        for i, solid in zip(todo, done):
            made[keys[i]] = solid
        if not failed:
            failed = [i for i, key in enumerate(keys) if key is not None and made[key] is None]     # asked for again
            if not failed:
                break
        for i in failed:
            if keys[i][2] is not None and softer[i] < len(SHAPING_SHARES) - 1:
                softer[i] += 1
                continue
            banned.add((bodies[i].number, choices[i].arc))
            failures[i] += 1
            if failures[i] >= TRIES:                # it stays straight, and the others are decided knowing so
                wishes[i] = (0.0, 0.0)
    counts = {"less": 0, "straight": 0, "small top": 0, "small waist": 0}
    for i, choice in enumerate(choices):
        if curved and (choice.note == "straight" or failures[i] >= TRIES):
            counts["straight"] += 1
        elif choice.note == "less":
            counts["less"] += 1
        if shaped and not flat[i]:
            want, have = profile(*forms[i]), outlines[i].profile
            counts["small top"] += have.top < want.top - 0.005 and want.top > want.neck + 1e-9
            counts["small waist"] += 1 - have.neck < 1 - want.neck - 0.005
    if moves is not None:                  # of every moved element: what bend() took besides the solid
        moves.update((i, (choices[i].arc, bodies[i].axis, key[2], bodies[i].height)) for i, key in enumerate(keys) if key is not None)
    return [shape if key is None else made[key] for shape, key in zip(shapes, keys)], counts
