"""Write the 3D model of a framed art frame as a STEP file: four mitred sides with the groove, the backing in it, on the front of
the backing the paving contour as a flat face, and every paving element extruded from there towards the front by its height.

Usage: python build_model.py --width 300 --height 200 --border 18 --depth 50 --backing 6 --groove 6 --rear-space 15
       --segments 8 --coverage 50 --randomness 40 --seed 482913 --cells 25 --cell-segments 6 --cell-randomness 40
       --cell-outline smooth --fit -1 --rotation 15 --paving-seed 77120 --map-style "curved cuts" --map-order "neighbours close"
       --height-min 5 --height-max 25 --height-steps 3 --map-regions 8 --map-smoothness 30 --map-seed 9 --out "frame.step"

All lengths and heights in mm, the coverage in % of the opening; x = width, y = depth with 0 at the front, z = up. An element is a
solid named after its number ("Element 07"), or a flat face when its height is 0; it may stick out in front of the frame.
The rules are f01_rules.py, the paving contour
f02_contour.py, its cells f03_paving.py, the height map f04_heights.py and the elements f05_elements.py (exact copies of
core/frame_rules.py, core/frame_contour.py, core/frame_paving.py, core/height_map.py and core/elements.py); the command line is
f06_request.py. Made with CadQuery. The last line printed is OK, or FAILED: <why> (exit code 1) when the request is
impossible; nothing is written then. Exit code 2: bad command line.
"""
import argparse
import math
import os
import sys
from pathlib import Path

from f01_rules import PLAY
from f06_request import ERRORS, add_arguments, plan

SIDE_COLOR, BACKING_COLOR, CONTOUR_COLOR = (0.72, 0.53, 0.35), (0.87, 0.77, 0.60), (0.65, 0.28, 0.24)
ELEMENT_COLOR = (0.90, 0.50, 0.40)
FLAT = 0.01                       # below this height an element stays a face
SHORT = 1e-3                      # a piece of an outline shorter than this is left out


def build_solids(f) -> dict:
    """name -> solid of the four sides and the backing."""
    import cadquery as cq

    w, h, t = f.width, f.height, f.border
    inset = f.border - f.groove
    # what the groove takes out of the four sides: the backing region widened to the bottom of the groove
    groove = cq.Solid.makeBox(w - 2 * inset, f.backing, h - 2 * inset, cq.Vector(inset, f.backing_y, inset))
    # every side seen from the front: a trapezoid (x, z) with 45 degree ends
    outlines = {"Side top": ((0, h), (w, h), (w - t, h - t), (t, h - t)),
                "Side bottom": ((0, 0), (w, 0), (w - t, t), (t, t)),
                "Side left": ((0, 0), (t, t), (t, h - t), (0, h)),
                "Side right": ((w, 0), (w - t, t), (w - t, h - t), (w, h))}
    solids = {}
    for name, points in outlines.items():
        wire = cq.Wire.makePolygon([cq.Vector(x, 0, z) for x, z in points], close=True)
        prism = cq.Solid.extrudeLinear(cq.Face.makeFromWires(wire), cq.Vector(0, f.depth, 0))
        solids[name] = prism.cut(groove).Solids()[0]
    edge = inset + PLAY
    solids["Backing"] = cq.Solid.makeBox(f.backing_w, f.backing, f.backing_h, cq.Vector(edge, f.backing_y, edge))
    return solids


def contour_face(f, contour):
    """The flat face inside the paving contour, on the front face of the backing: a periodic B-spline, the same curve as the view."""
    import cadquery as cq
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
    from OCP.Geom import Geom_BSplineCurve
    from OCP.gp import gp_Pnt
    from OCP.TColgp import TColgp_Array1OfPnt
    from OCP.TColStd import TColStd_Array1OfInteger, TColStd_Array1OfReal

    n = len(contour.points)
    poles = TColgp_Array1OfPnt(1, n)
    for i, (x, y) in enumerate(contour.points):                        # y of the view points down, z of the model up
        poles.SetValue(i + 1, gp_Pnt(x, f.backing_y, f.height - y))
    knots, mults = TColStd_Array1OfReal(1, n + 1), TColStd_Array1OfInteger(1, n + 1)
    for i in range(n + 1):
        knots.SetValue(i + 1, i)
        mults.SetValue(i + 1, 1)
    edge = cq.Edge(BRepBuilderAPI_MakeEdge(Geom_BSplineCurve(poles, knots, mults, 3, True)).Edge())
    return cq.Face.makeFromWires(cq.Wire.assembleEdges([edge]))


def element_shape(f, element):
    """The element on the front face of the backing: extruded towards the front by its height, a flat face when that is 0."""
    import cadquery as cq
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
    from OCP.Geom import Geom_BezierCurve
    from OCP.gp import gp_Pnt
    from OCP.TColgp import TColgp_Array1OfPnt

    kept = [p for p in element.pieces if sum(math.dist(a, b) for a, b in zip(p, p[1:])) > SHORT]
    edges = []
    for i, piece in enumerate(kept):
        piece = (kept[i - 1][-1], *piece[1:])                          # starts where the one before ends
        points = [gp_Pnt(x, f.backing_y, f.height - y) for x, y in piece]
        if len(points) == 2:
            edges.append(cq.Edge(BRepBuilderAPI_MakeEdge(*points).Edge()))
        else:
            poles = TColgp_Array1OfPnt(1, len(points))
            for n, point in enumerate(points):
                poles.SetValue(n + 1, point)
            edges.append(cq.Edge(BRepBuilderAPI_MakeEdge(Geom_BezierCurve(poles)).Edge()))
    face = cq.Face.makeFromWires(cq.Wire.assembleEdges(edges))
    if element.height < FLAT:
        return face
    return cq.Solid.extrudeLinear(face, cq.Vector(0, -element.height, 0))


def write_step(f, contour, elements, out: Path) -> None:
    import cadquery as cq

    assembly = cq.Assembly(name="Framed Art")
    for name, solid in build_solids(f).items():
        color = BACKING_COLOR if name == "Backing" else SIDE_COLOR
        assembly.add(cq.Workplane().add(solid), name=name, color=cq.Color(*color))
    assembly.add(cq.Workplane().add(contour_face(f, contour)), name="Paving contour", color=cq.Color(*CONTOUR_COLOR))
    digits = max(2, len(str(len(elements))))
    for e in elements:
        assembly.add(cq.Workplane().add(element_shape(f, e)), name="Element %0*d" % (digits, e.number), color=cq.Color(*ELEMENT_COLOR))
    temp = out.with_name("partial_" + out.name)
    assembly.export(str(temp), exportType="STEP")
    os.replace(temp, out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    add_arguments(ap)
    args = ap.parse_args(argv)
    try:
        frame, contour, _, elements = plan(args)
    except ERRORS as e:
        print("FAILED: %s" % e)
        return 1
    out = Path(args.out)
    write_step(frame, contour, elements, out)
    print("wrote %s (4 sides, the backing, the paving contour of seed %d, %d elements)" % (out.name, args.seed, len(elements)))
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
