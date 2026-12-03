"""Write the 3D model of a framed art frame as a STEP file: four mitred sides with the groove, the backing in it, and on the front
of the backing the paving contour as a flat face.

Usage: python build_model.py --width 300 --height 200 --border 18 --depth 50 --backing 6 --groove 6 --rear-space 15
       --segments 8 --coverage 50 --randomness 40 --seed 482913 --out "frame.step"

All lengths in mm, the coverage in % of the opening; x = width, y = depth with 0 at the front, z = up. The rules are f01_rules.py
and the paving contour f02_contour.py (exact copies of core/frame_rules.py and core/frame_contour.py); made with CadQuery. The last line printed is OK, or FAILED: <why> (exit code 1) when the
request is impossible; nothing is written then. Exit code 2: bad command line.
"""
import argparse
import os
import sys
from pathlib import Path

from f01_rules import PLAY, FrameError, plan_frame
from f02_contour import ContourError, plan_contour

LENGTHS = ("width", "height", "border", "depth", "backing", "groove", "rear_space")
CONTOUR_INTS = ("segments", "coverage", "randomness", "seed")
SIDE_COLOR, BACKING_COLOR, CONTOUR_COLOR = (0.72, 0.53, 0.35), (0.87, 0.77, 0.60), (0.65, 0.28, 0.24)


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


def write_step(f, contour, out: Path) -> None:
    import cadquery as cq

    assembly = cq.Assembly(name="Framed Art")
    for name, solid in build_solids(f).items():
        color = BACKING_COLOR if name == "Backing" else SIDE_COLOR
        assembly.add(cq.Workplane().add(solid), name=name, color=cq.Color(*color))
    assembly.add(cq.Workplane().add(contour_face(f, contour)), name="Paving contour", color=cq.Color(*CONTOUR_COLOR))
    temp = out.with_name("partial_" + out.name)
    assembly.export(str(temp), exportType="STEP")
    os.replace(temp, out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for name in LENGTHS:
        ap.add_argument("--" + name.replace("_", "-"), type=float, required=True, dest=name)
    for name in CONTOUR_INTS:
        ap.add_argument("--" + name, type=int, required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    try:
        frame = plan_frame(**{k: getattr(args, k) for k in LENGTHS})
        contour = plan_contour(width=frame.width, height=frame.height, opening_w=frame.opening_w, opening_h=frame.opening_h,
                               **{k: getattr(args, k) for k in CONTOUR_INTS})
    except (FrameError, ContourError) as e:
        print("FAILED: %s" % e)
        return 1
    out = Path(args.out)
    write_step(frame, contour, out)
    print("wrote %s (4 sides, the backing, the paving contour of seed %d)" % (out.name, args.seed))
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
