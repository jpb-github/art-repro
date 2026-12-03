"""Write the front view of a framed art frame as an SVG drawn at true size.

Usage: python build_front_view.py --width 300 --height 200 --border 18 --depth 50 --backing 6 --groove 6 --rear-space 15
       --segments 8 --coverage 50 --randomness 40 --seed 482913 --cells 25 --cell-segments 6 --cell-randomness 40
       --cell-outline smooth --fit -1 --rotation 15 --paving-seed 77120 --out "front.svg"

All lengths in mm, the coverage in % of the opening, the rotation in degrees. The rules are f01_rules.py, the paving contour
f02_contour.py and its cells f03_paving.py (exact copies of core/frame_rules.py, core/frame_contour.py and core/frame_paving.py). The last line printed is OK, or FAILED: <why>
(exit code 1) when the request is impossible; nothing is written then. Exit code 2: bad command line.
"""
import argparse
import sys
from pathlib import Path

from f01_rules import FrameError, plan_frame, svg_text
from f02_contour import ContourError, plan_contour
from f03_paving import PavingError, plan_paving

LENGTHS = ("width", "height", "border", "depth", "backing", "groove", "rear_space")
CONTOUR_INTS = ("segments", "coverage", "randomness", "seed")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for name in LENGTHS:
        ap.add_argument("--" + name.replace("_", "-"), type=float, required=True, dest=name)
    for name in CONTOUR_INTS:
        ap.add_argument("--" + name, type=int, required=True)
    for name in ("cells", "cell_segments", "cell_randomness", "rotation", "paving_seed"):
        ap.add_argument("--" + name.replace("_", "-"), type=int, required=True, dest=name)
    ap.add_argument("--cell-outline", required=True, dest="cell_outline")
    ap.add_argument("--fit", type=float, required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    try:
        frame = plan_frame(**{k: getattr(args, k) for k in LENGTHS})
        contour = plan_contour(width=frame.width, height=frame.height, opening_w=frame.opening_w, opening_h=frame.opening_h,
                               **{k: getattr(args, k) for k in CONTOUR_INTS})
        paving = plan_paving(contour_beziers=contour.beziers, contour_area=contour.area,
                             opening=(frame.border, frame.border, frame.width - frame.border, frame.height - frame.border),
                             cells=args.cells, segments=args.cell_segments, randomness=args.cell_randomness,
                             outline=args.cell_outline, fit=args.fit, rotation=args.rotation, seed=args.paving_seed)
    except (FrameError, ContourError, PavingError) as e:
        print("FAILED: %s" % e)
        return 1
    out = Path(args.out)
    out.write_text(svg_text(frame, contour.beziers, tuple(c.pieces for c in paving.cells)), encoding="utf-8", newline="\n")
    print("wrote %s: %d cells" % (out.name, len(paving.cells)))
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
