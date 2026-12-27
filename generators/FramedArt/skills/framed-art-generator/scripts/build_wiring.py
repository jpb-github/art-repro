"""Write the wiring of a framed art: an SVG at true size with a cross at the place of the 5 mm WS2812B LED of every element, the
strand (one line for the three wires) and the power injection points, seen from the back,, and the WLED ledmap of the LEDs on a hollow matrix.

Usage: python build_wiring.py <the options of build_front_view.py> --out "wiring.svg" --map-out "ledmap.json"
       [--inject 50] [--cell 0]

The strand follows the rows of the numbering, in snake: the first row from left to right, the next from right to left, and so on.
The LED index is its place along the strand. --inject is the most LEDs fed from one power injection point (2 to 500). --cell is the
size in mm of a cell of the map; 0 takes the coarsest size that puts no two LEDs in one cell. The map covers the opening of the frame.
The rules are f20_wiring.py (an exact copy of core/wiring.py) and the request is f06_request.py. The last line printed is OK, or
FAILED: <why> (exit code 1) when the request is impossible; nothing is written then. Exit code 2: bad command line.
"""
import argparse
import sys
from pathlib import Path

from f06_request import ERRORS, add_arguments, plan
from f20_wiring import INJECT_DEFAULT, WiringError, injections, led_map, ledmap_json, runs, strand, rows_of, svg_wiring


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    add_arguments(ap)
    ap.add_argument("--map-out", required=True, help="the WLED ledmap file")
    ap.add_argument("--inject", type=int, default=INJECT_DEFAULT, help="the most LEDs fed from one injection point")
    ap.add_argument("--cell", type=float, default=0.0, help="mm of a cell of the map; 0: automatic")
    args = ap.parse_args(argv)
    try:
        frame, _, paving, elements, _ = plan(args)
        leds = strand(rows_of(elements))
        points = injections(leds, args.inject)
        opening = (frame.border, frame.border, frame.width - frame.border, frame.height - frame.border)
        width, height, size, grid = led_map(leds, opening, args.cell)
    except ERRORS + (WiringError,) as e:
        print("FAILED: %s" % e)
        return 1
    if not leds:
        print("FAILED: there is no element to wire")
        return 1
    svg, out = Path(args.out), Path(args.map_out)
    svg.write_text(svg_wiring(opening, [c.pieces for c in paving.cells], leds, points), encoding="utf-8", newline="\n")
    out.write_text(ledmap_json(width, height, grid), encoding="utf-8", newline="\n")
    print("wrote %s: %d LEDs, %d power injection points" % (svg.name, len(leds), len(points)))
    print("wrote %s: %d x %d cells of %g mm" % (out.name, width, height, size))
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
