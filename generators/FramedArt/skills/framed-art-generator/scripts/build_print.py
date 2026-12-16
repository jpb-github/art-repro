"""Write the print files of the paving elements of a framed art frame, for opaque printing or for inside lighting: a folder with one
STEP file per printer plate, a plate holding elements of one color, and the list "plates.csv". The slicer makes the meshes.

Usage: python build_print.py <the arguments of build_model.py, without --out> --bed-width 256 --bed-depth 256 --keep-width 18
       --keep-depth 28 [--inside-lighting --light-skin 1.2 --light-bottom 2 --light-border 5] --out "folder"

With --inside-lighting (straight elements only: curving and shaping off) every element is hollow, with a floor ring round an
opening, and comes with its support, a second solid "Element NN support" that stands in the opening and is pulled out
downwards, its number cut out of the plate of the support (f17_hollow.py, f18_support.py, f19_lighting.py). The funnel and the tube
cluster tops are left out and listed, as is any element that cannot be hollowed or supported.

The elements are the solids of the 3D model (top shapes, curving, shaping), standing on their foot, each with its number engraved
under it (f15_engrave.py), arranged by their shape seen from above (f16_plates.py) and written where they belong on the bed,
whose front left corner is the origin. --keep-*
is the front left corner of the bed that stays free. An element that cannot be printed is listed with the reason. Made with
CadQuery and numpy. The last line printed is OK, or FAILED: <why> (exit code 1); exit code 2: bad command line.
"""
import csv
import os
import re
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

from build_model import ELEMENT_COLOR, color_of, finished, parser as model_parser, report
from f06_request import ERRORS, color_letters, colored, plan
from f08_shapes import FLAT, Tops
from f15_engrave import engrave
from f16_plates import Item, pack
from f19_lighting import NOT_HOLLOWED_SHAPES, lit_all

REPORT = "print: %d elements on %d plates, %d left out, %d without their number"
NO_HEIGHT = "no height"
LIST = "plates.csv"
TOLERANCE = 0.05                  # mm, of the mesh the footprints are taken from


def file_name(letter: str, filament: str, number: int, of: int) -> str:
    name = "plate %d of %d.step" % (number, of)
    if not letter:
        return name
    filament = " ".join(re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", filament).split())[:60].strip(" .")
    return "%s %s %s" % (letter, filament, name)


def write_plate(path: Path, objects) -> None:
    """objects: (name, "#RRGGBB", solid standing on z = 0, its Place on the bed)."""
    import cadquery as cq

    assembly = cq.Assembly(name="Plate")
    for name, color, solid, place in objects:
        placed = solid.rotate(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), place.angle).translate(cq.Vector(place.dx, place.dy, 0))
        assembly.add(cq.Workplane().add(placed), name=name, color=color_of(color))
    assembly.export(str(path), exportType="STEP")


def write_prints(args, out: Path) -> tuple:
    """(printed, plates, left out, without number)."""
    frame, contour, _, elements, height_map = plan(args)
    filaments = colored(args, contour, elements)
    letters = color_letters(args, filaments) or ("",) * len(elements)
    moved = {}
    shapes, counts = finished(frame, elements, Tops(args, height_map), args, moved)
    report(args, len(elements), counts)
    plain = "#%02X%02X%02X" % tuple(round(255 * v) for v in ELEMENT_COLOR)
    digits = max(2, len(str(len(elements))))
    colors = [f.color for f in filaments] or [plain] * len(elements)
    names = [f.name for f in filaments] or [""] * len(elements)
    items, solids, why_not_cut, left_out, supports, made = [], {}, {}, {}, {}, {}
    if args.inside_lighting:
        skip = {i: NOT_HOLLOWED_SHAPES.get(args.top_shape, NO_HEIGHT) for i, e in enumerate(elements) if e.height < FLAT}
        skip.update({i: NOT_HOLLOWED_SHAPES[args.top_shape] for i in range(len(elements)) if args.top_shape in NOT_HOLLOWED_SHAPES})
        lit = lit_all(shapes, elements, args.light_skin, args.light_bottom, args.light_border, skip)
    for i, (e, shape) in enumerate(zip(elements, shapes)):
        if args.inside_lighting:
            state, shell, held, info = lit[i]
            if state == "out":
                left_out[i] = shell
                continue
            shape, supports[i], made[i] = shell, held, info
            if info["engraving"]:
                why_not_cut[i] = info["engraving"]
        else:
            if e.height < FLAT:
                left_out[i] = NO_HEIGHT
                continue
            shape, why = engrave(shape, e, moved.get(i))
            if why:
                why_not_cut[i] = why
        solids[i] = shape.Solids()[0]
        points, triangles = solids[i].tessellate(TOLERANCE, 0.2)
        items.append(Item(i, letters[i], [(p.x, p.y, p.z) for p in points], triangles))
    bed = SimpleNamespace(width=args.bed_width, depth=args.bed_depth, keep_width=args.keep_width, keep_depth=args.keep_depth)
    plates, unplaced = pack(items, bed)
    left_out.update(unplaced)
    partial = out.with_name("partial_" + out.name)
    shutil.rmtree(partial, ignore_errors=True)
    partial.mkdir(parents=True)
    on_plate, seen = {}, {}
    for letter, places in plates:
        seen[letter] = seen.get(letter, 0) + 1
        name = file_name(letter, names[places[0].key], seen[letter], sum(1 for g, _ in plates if g == letter))
        objects = []
        for place in sorted(places, key=lambda p: p.key):
            i = place.key
            objects.append(("Element %0*d" % (digits, elements[i].number), colors[i], solids[i], place))
            if i in supports:
                objects.append(("Element %0*d support" % (digits, elements[i].number), colors[i], supports[i], place))
            on_plate[i] = name
        write_plate(partial / name, objects)
        print("wrote %s (%d elements)" % (name, len(objects)), flush=True)
    with open(partial / LIST, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        more = ("method", "thinnest wall mm", "border mm", "tips", "trunks", "support mm3") if args.inside_lighting else ()
        writer.writerow(("element", "plate", "letter", "filament", "engraved", "note", *more))
        for i, e in enumerate(elements):
            engraved = "yes" if i in on_plate and i not in why_not_cut else "no"
            row = (e.number, on_plate.get(i, ""), letters[i], names[i], engraved, left_out.get(i) or why_not_cut.get(i, ""))
            if args.inside_lighting:
                info = made.get(i)
                row += ("inside lighting", *((info["skin"], info["border"], info["tips"], info["trunks"], info["support_mm3"])
                                             if info else ("",) * 5))
            writer.writerow(row)
    os.replace(partial, out)
    return len(on_plate), len(plates), len(left_out), sum(1 for i in why_not_cut if i in on_plate)


def parser():
    ap = model_parser()
    ap.description = __doc__.splitlines()[0]
    for name in ("--bed-width", "--bed-depth", "--keep-width", "--keep-depth"):
        ap.add_argument(name, type=float, required=True)
    ap.add_argument("--inside-lighting", action="store_true", help="hollow elements with a support, for a light behind them")
    for name, default in (("--light-skin", 1.2), ("--light-bottom", 2.0), ("--light-border", 5.0)):
        ap.add_argument(name, type=float, default=default)
    return ap


def main(argv=None) -> int:
    args = parser().parse_args(argv)
    if args.inside_lighting and (args.curving == "on" or getattr(args, "shaping", "off") == "on"):
        print("FAILED: printing for inside lighting needs straight elements: curving and shaping must be off")
        return 1
    try:
        counts = write_prints(args, Path(args.out))
    except ERRORS as e:
        print("FAILED: %s" % e)
        return 1
    print(REPORT % counts)
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
