"""Write the 3D model of a framed art frame as a STEP file: four mitred sides with the groove, the backing in it, and every paving
element extruded from the front face of the backing towards the front by its height, its top finished in the chosen shape. The
paving contour is not in the model.

Usage: python build_model.py --width 300 --height 200 --border 18 --depth 50 --backing 6 --groove 6 --rear-space 15
       --segments 8 --coverage 50 --randomness 40 --seed 482913 --cells 25 --cell-segments 6 --cell-randomness 40
       --cell-outline smooth --fit -1 --rotation 15 --paving-seed 77120 --map-style "curved cuts" --map-order "neighbours close"
       --height-min 5 --height-max 25 --height-steps 3 --map-regions 8 --map-smoothness 30 --map-seed 9
       --top-shape faceted --top-angle 25 --top-facets 5 --top-cut-depth 6 --top-bulge 4 --top-edge-radius 1 --top-border 1.2
       --top-depth 15 --top-border-edge flat --top-bevel 1 --top-follow 100 --top-dish-depth 7 --top-rim 1.2 --top-cup-size 10
       --top-wall 1.2 --top-cup-depth 12 --top-seed 4 --curving off --curve-amount 30 --curve-randomness 50 --curve-seed 0
       --out "frame.step" [--paint=<JSON: filaments, backing, backing_name, by, order, style, regions, seed, curve>]
       [--frame-color="dark wood"]
       [--shaping on --waist-level 50 --waist-amount 30 --shape-top 120 --shape-randomness 30 --shape-seed 0]

With --paint every element has the color of its filament (f12_colors.py, a copy of core/colors.py), the backing that of its paint,
and a list "<name> colors.csv" says which element is printed in which. --frame-color (white, black, light wood, dark wood) colors
the four sides.

With --curving on the elements are bent round arcs (f09 to f11), with --shaping on they get a waist and a top (f13_shaping.py,
a copy of core/shaping.py; f14_waisting.py decides who gets how much); both together: shaped square to the curved middle line.

All lengths and heights in mm, the coverage in % of the opening; x = width, y = depth with 0 at the front, z = up. An element is a
solid named after its number ("Element 07"), or a flat face when its height is 0; it may stick out in front of the frame.
The rules are f01_rules.py, the paving contour
f02_contour.py, its cells f03_paving.py, the height map f04_heights.py and the elements f05_elements.py (exact copies of
core/frame_rules.py, core/frame_contour.py, core/frame_paving.py, core/height_map.py and core/elements.py); the command line is
f06_request.py. The top shapes: their random draws f07_tops.py (a copy of core/tops.py), their solids f08_shapes.py. A shape
that cannot be made on an element is reduced or left flat, and a line says how many. With --curving on every element is then
bent round an arc (f09_curves.py, a copy of core/curves.py; f10_bending.py decides who curves how much, f11_bend.py bends the
solids), and a line says how many curved less than asked or stayed straight. Made with CadQuery. The last line printed is OK, or FAILED: <why> (exit code 1) when the request is
impossible; nothing is written then. Exit code 2: bad command line.
"""
import argparse
import os
import sys
from pathlib import Path

from f01_rules import FRAME_COLORS, FRAME_DEFAULT, PLAY
from f06_request import ERRORS, add_arguments, backing_paint, colored, plan, write_list
from f07_tops import REPORT
from f08_shapes import Tops, add_arguments as add_top_arguments, build_all, place
from f09_curves import CHOICES, REPORT as CURVES_REPORT
from f11_bend import transform_all
from f13_shaping import CHOICES as SHAPING, REPORT as SHAPES_REPORT

SIDE_COLOR, BACKING_COLOR = (0.72, 0.53, 0.35), (0.87, 0.77, 0.60)
ELEMENT_COLOR = (0.90, 0.50, 0.40)


def add_curve_arguments(ap) -> None:
    ap.add_argument("--curving", required=True, choices=CHOICES)
    for name in ("--curve-amount", "--curve-randomness", "--curve-seed"):
        ap.add_argument(name, type=int, required=True)


def add_shaping_arguments(ap) -> None:
    ap.add_argument("--shaping", default="off", choices=SHAPING)
    for name, default in (("--waist-level", 50), ("--waist-amount", 30), ("--shape-top", 120), ("--shape-randomness", 30),
                          ("--shape-seed", 0)):
        ap.add_argument(name, type=int, default=default)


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


def color_of(hex_color: str):
    """The color of "#RRGGBB", written into the STEP file with these numbers."""
    import cadquery as cq
    from OCP.Quantity import Quantity_Color, Quantity_ColorRGBA, Quantity_TOC_sRGB

    out = cq.Color()
    out.wrapped = Quantity_ColorRGBA(Quantity_Color(*(int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)), Quantity_TOC_sRGB), 1.0)
    return out


def finished(f, elements, tops, settings, moved: dict | None = None) -> tuple:
    """(shapes, counts): the elements standing on z = 0 with their tops, curves and waists, in their order; counts: how many were
    reduced, left flat and given a slightly changed outline, and with curving those of transform_all. moved: filled with, for
    every bent or waisted element, (its shape before, arc, axis, profile, height)."""
    counts = {"reduced": 0, "flat": 0, "outline": 0}
    built = build_all(tops, elements)
    shapes = [shape for shape, _ in built]
    for _, notes in built:
        for note in set(notes):
            counts[note] += 1
    shaping = getattr(settings, "shaping", "off")
    if settings.curving == "on" or shaping == "on":
        settings.shaping = shaping
        before, moves = shapes, {}
        shapes, transformed = transform_all(shapes, elements, settings, f, moves)
        if moved is not None:
            moved.update((i, (before[i], *move)) for i, move in moves.items())
        counts.update(transformed)
    return shapes, counts


def write_step(f, elements, tops, settings, out: Path, filaments: tuple = (), frame: str = FRAME_DEFAULT,
               backing: str = "") -> dict:
    """Writes the model; returns how many elements were reduced, left flat and given a slightly changed outline, and with curving
    how many were curved less than asked and left straight."""
    import cadquery as cq

    assembly = cq.Assembly(name="Framed Art")
    for name, solid in build_solids(f).items():
        if name == "Backing":
            color = color_of(backing) if backing else cq.Color(*BACKING_COLOR)
        else:
            color = cq.Color(*SIDE_COLOR) if frame == FRAME_DEFAULT else color_of(FRAME_COLORS[frame])
        assembly.add(cq.Workplane().add(solid), name=name, color=color)
    digits = max(2, len(str(len(elements))))
    shapes, counts = finished(f, elements, tops, settings)
    painted = [color_of(x.color) for x in filaments] if filaments else [cq.Color(*ELEMENT_COLOR)] * len(elements)
    for e, shape, color in zip(elements, shapes, painted):
        assembly.add(cq.Workplane().add(place(f, shape)), name="Element %0*d" % (digits, e.number), color=color)
    temp = out.with_name("partial_" + out.name)
    assembly.export(str(temp), exportType="STEP")
    os.replace(temp, out)
    return counts


def report(args, elements: int, counts: dict) -> None:
    """The lines that say what could not be made as asked."""
    if args.top_shape != "flat":
        print(REPORT % (args.top_shape, elements, counts["reduced"], counts["flat"], counts["outline"]))
    if args.curving == "on":
        print(CURVES_REPORT % (elements, counts["less"], counts["straight"]))
    if args.shaping == "on":
        print(SHAPES_REPORT % (elements, counts["small top"], counts["small waist"]))


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    add_arguments(ap)
    add_top_arguments(ap)
    add_curve_arguments(ap)
    add_shaping_arguments(ap)
    return ap


def main(argv=None) -> int:
    args = parser().parse_args(argv)
    try:
        frame, contour, _, elements, height_map = plan(args)
    except ERRORS as e:
        print("FAILED: %s" % e)
        return 1
    out = Path(args.out)
    filaments = colored(args, contour, elements)
    counts = write_step(frame, elements, Tops(args, height_map), args, out, filaments, args.frame_color, backing_paint(args))
    if args.paint:
        print("wrote %s" % write_list(out, elements, filaments, args))
    print("wrote %s (4 sides, the backing, %d elements)" % (out.name, len(elements)))
    report(args, len(elements), counts)
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
