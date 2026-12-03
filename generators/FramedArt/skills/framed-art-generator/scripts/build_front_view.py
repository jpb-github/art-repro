"""Write the front view of a framed art frame as an SVG drawn at true size.

Usage: python build_front_view.py --width 300 --height 200 --border 18 --depth 50 --backing 6 --groove 6 --rear-space 15
       --out "front.svg"

All lengths in mm. The rules are f01_rules.py (an exact copy of core/frame_rules.py). The last line printed is OK, or FAILED: <why>
(exit code 1) when the request is impossible; nothing is written then. Exit code 2: bad command line.
"""
import argparse
import sys
from pathlib import Path

from f01_rules import FrameError, plan_frame, svg_text

LENGTHS = ("width", "height", "border", "depth", "backing", "groove", "rear_space")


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
    out.write_text(svg_text(frame), encoding="utf-8", newline="\n")
    print("wrote %s" % out.name)
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
