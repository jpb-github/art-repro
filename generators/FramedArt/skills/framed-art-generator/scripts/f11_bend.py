"""The curved elements of the 3D model: each finished solid, whatever its top, is bent round the arc f10_bending.py gave it, by
moving its surfaces, edges and corners; the cutouts bend with it. Generator only (CadQuery).

The solid is first written as B-splines. Knots are added only along the directions in which the height changes (the bend is
straight at one height, so a level top needs none), then every control point is moved. A result counts only when it is one valid
solid of the volume the bend must give, also after a STEP file; else it is tried finer, and then that arc is banned and the curves
are decided again.
"""
import io
import math
import os
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

from f08_shapes import FLAT, SHARE_OF_CORES, TOGETHER, survives, volume_of
from f10_bending import body_of, decide, opening_of, wishes_of

CLOSE = 0.05                      # mm: how near the bent surfaces are meant to be to the exact bend
FINER = (1.0, 2.0)                # the knots of the first and of the second try, as a share of what CLOSE needs
TRIES = 3                         # arcs of one element that may fail to bend before it is left straight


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


def _moved(solid, move, radius: float, finer: float):
    """The solid with all its geometry moved by `move`."""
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
        for rise, degree, other in ((rise_u, surface.UDegree(), True), (rise_v, surface.VDegree(), False)):
            if rise >= 0.01 and degree < 3:
                surface.IncreaseDegree(max(surface.UDegree(), 3) if other else surface.UDegree(),
                                       surface.VDegree() if other else max(surface.VDegree(), 3))
        _cut(u0, u1, _spans(rise_u, run_u, radius, finer), surface.InsertUKnot)
        _cut(v0, v1, _spans(rise_v, run_v, radius, finer), surface.InsertVKnot)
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
            curve.IncreaseDegree(max(curve.Degree(), 3))
            _cut(first, last, _spans(rise, run, radius, finer), curve.InsertKnot)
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


def bend(solid, arc, axis):
    """The solid, standing on z = 0, bent round the arc about its middle line at `axis`; None when that fails."""
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps

    ax, ay = axis

    def move(x, y, z):
        px, py, pz = arc.bend(x - ax, y - ay, z)
        return px + ax, py + ay, pz

    properties = GProp_GProps()
    BRepGProp.VolumeProperties_s(solid.wrapped, properties, 1e-5, True)
    middle = properties.CentreOfMass()
    # a bend stretches what is outside the middle line and shrinks what is inside: by the distance of the centre of mass
    volume = properties.Mass() * (1 - ((middle.X() - ax) * arc.ux + (middle.Y() - ay) * arc.uy) / arc.radius)
    for finer in FINER:
        try:
            solids = _moved(solid, move, arc.radius, finer).Solids()
            if (len(solids) == 1 and solids[0].isValid() and abs(volume_of(solids[0]) / volume - 1) < 0.01
                    and survives(solids[0])):
                return solids[0]
        except Exception:                                           # whatever OpenCascade cannot do with this solid
            pass
    return None


def _bend_bytes(job):
    """In a worker: bend() on a solid passed as BREP bytes."""
    import cadquery as cq

    data, arc, axis = job
    out = bend(cq.Shape.importBrep(io.BytesIO(data)), arc, axis)
    if out is None:
        return None
    back = io.BytesIO()
    out.exportBrep(back)
    return back.getvalue()


def _bend_all(jobs) -> list:
    """bend() of every (solid, arc, axis); many are done on most of the cores."""
    import cadquery as cq

    workers = min(61, int(SHARE_OF_CORES * (os.cpu_count() or 1)))
    if len(jobs) <= TOGETHER or workers < 2:
        return [bend(*job) for job in jobs]
    packed = []
    for solid, arc, axis in jobs:
        data = io.BytesIO()
        solid.exportBrep(data)
        packed.append((data.getvalue(), arc, axis))
    with ProcessPoolExecutor(workers) as pool:
        return [None if d is None else cq.Shape.importBrep(io.BytesIO(d)) for d in pool.map(_bend_bytes, packed)]


def curve_all(shapes, elements, settings, frame):
    """(shapes, curved less, left straight): the finished elements (standing on z = 0, in their order), curved."""
    bodies = [body_of(e, shape.BoundingBox().zmax if e.height >= FLAT else 0.0) for e, shape in zip(elements, shapes)]
    wishes = wishes_of(bodies, settings.curve_seed, settings.curve_amount, settings.curve_randomness)
    wishes = [wish if e.height >= FLAT else (0.0, 0.0) for e, wish in zip(elements, wishes)]
    made, banned, failures = {}, set(), Counter()
    while True:                       # ends: every round without a result bans an arc, and an element has few to lose
        choices = decide(bodies, wishes, opening_of(frame), frame.backing_y, banned=banned)
        todo = [i for i, c in enumerate(choices) if c.arc is not None and (bodies[i].number, c.arc) not in made]
        done = _bend_all([(shapes[i].Solids()[0], choices[i].arc, bodies[i].axis) for i in todo])
        failed = [i for i, solid in zip(todo, done) if solid is None]
        for i, solid in zip(todo, done):
            made[bodies[i].number, choices[i].arc] = solid
        if not failed:
            break
        for i in failed:
            banned.add((bodies[i].number, choices[i].arc))
            failures[i] += 1
            if failures[i] >= TRIES:                # it stays straight, and the others are decided knowing so
                wishes[i] = (0.0, 0.0)
    out, less, straight = [], 0, 0
    for i, (shape, body, choice) in enumerate(zip(shapes, bodies, choices)):
        out.append(shape if choice.arc is None else made[body.number, choice.arc])
        if choice.note == "straight" or failures[i] >= TRIES:
            straight += 1
        elif choice.note == "less":
            less += 1
    return out, less, straight
