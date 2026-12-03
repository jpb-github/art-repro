"""Write the 3D model of a framed art frame as a STEP file: four mitred sides with the groove, and the backing in it.

Usage: python build_model.py --width 300 --height 200 --border 18 --depth 50 --backing 6 --groove 6 --rear-space 15
       --out "frame.step"

All lengths in mm; x = width, y = depth with 0 at the front, z = up. The rules are f01_rules.py (an exact copy of
core/frame_rules.py); the solids are made with CadQuery. The last line printed is OK, or FAILED: <why> (exit code 1) when the
request is impossible; nothing is written then. Exit code 2: bad command line.
"""
import argparse
import os
import sys
from pathlib import Path

from f01_rules import PLAY, FrameError, plan_frame

LENGTHS = ("width", "height", "border", "depth", "backing", "groove", "rear_space")
SIDE_COLOR, BACKING_COLOR = (0.72, 0.53, 0.35), (0.87, 0.77, 0.60)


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


def write_step(f, out: Path) -> None:
    import cadquery as cq

    assembly = cq.Assembly(name="Framed Art")
    for name, solid in build_solids(f).items():
        color = BACKING_COLOR if name == "Backing" else SIDE_COLOR
        assembly.add(cq.Workplane().add(solid), name=name, color=cq.Color(*color))
    temp = out.with_name("partial_" + out.name)
    assembly.export(str(temp), exportType="STEP")
    os.replace(temp, out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for name in LENGTHS:
        ap.add_argument("--" + name.replace("_", "-"), type=float, required=True, dest=name)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    try:
        frame = plan_frame(**{k: getattr(args, k) for k in LENGTHS})
    except FrameError as e:
        print("FAILED: %s" % e)
        return 1
    out = Path(args.out)
    write_step(frame, out)
    print("wrote %s (4 sides and the backing)" % out.name)
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
