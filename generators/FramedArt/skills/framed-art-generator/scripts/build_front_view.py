"""Write the drawing of a framed art as a black and white SVG at true size: the inside outline of the frame, the paving contour
and the elements, numbered, with a drill cross at the place of the LED of each (f20_wiring.py).

Usage: python build_front_view.py --width 300 --height 200 --border 18 --depth 50 --backing 6 --groove 6 --rear-space 15
       --segments 8 --coverage 50 --randomness 40 --seed 482913 --cells 25 --cell-segments 6 --cell-randomness 40
       --cell-outline smooth --fit -1 --rotation 15 --paving-seed 77120 --map-style "curved cuts" --map-order "neighbours close"
       --height-min 5 --height-max 25 --height-steps 3 --map-regions 8 --map-smoothness 30 --map-seed 9 --out "front.svg"
       [--paint=<JSON: filaments, backing, backing_name, by, order, style, regions, seed, curve>]
       [--frame-color="dark wood"]

With --paint every number is followed by the letter of the color of its element (f12_colors.py, a copy of core/colors.py), the
letter of the color match file, and a list "<name> colors.csv" says which element is printed in which filament. --frame-color
(white, black, light wood, dark wood) shows in that list only.

All lengths and heights in mm, the coverage in % of the opening, the rotation in degrees. The rules are f01_rules.py, the paving contour
f02_contour.py, its cells f03_paving.py, the height map f04_heights.py and the elements f05_elements.py (exact copies of
core/frame_rules.py, core/frame_contour.py, core/frame_paving.py, core/height_map.py and core/elements.py); the command line is
f06_request.py. The last line
printed is OK, or FAILED: <why> (exit code 1) when the request is impossible; nothing is written then. Exit code 2: bad command line.
"""
import argparse
import sys
from pathlib import Path

from f01_rules import svg_text
from f05_elements import numbers_of
from f06_request import ERRORS, add_arguments, color_letters, colored, plan, write_list
from f20_wiring import led_place


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    add_arguments(ap)
    args = ap.parse_args(argv)
    try:
        frame, contour, paving, elements, _ = plan(args)
    except ERRORS as e:
        print("FAILED: %s" % e)
        return 1
    out = Path(args.out)
    filaments = colored(args, contour, elements)
    letters = color_letters(args, filaments)
    cells = tuple(c.pieces for c in paving.cells)
    crosses = tuple(led_place(e) for e in elements)
    numbers = numbers_of(elements, letters=letters, crosses=crosses)
    out.write_text(svg_text(frame, contour.beziers, cells, numbers, crosses), encoding="utf-8", newline="\n")
    print("wrote %s: %d cells" % (out.name, len(paving.cells)))
    if args.paint:
        print("wrote %s" % write_list(out, elements, filaments, args))
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
