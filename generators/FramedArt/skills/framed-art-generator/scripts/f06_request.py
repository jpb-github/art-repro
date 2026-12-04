"""The command line the two scripts of the framed art share, and what they compute from it: the frame, the paving contour, its cells
and the numbered elements with their heights."""
import json

from f01_rules import FrameError, plan_frame
from f02_contour import ContourError, plan_contour
from f03_paving import PavingError, plan_paving
from f04_heights import HeightError, plan_height_map
from f05_elements import give_heights, number_elements
from f12_colors import list_text, painted

LENGTHS = ("width", "height", "border", "depth", "backing", "groove", "rear_space")
CONTOUR_INTS = ("segments", "coverage", "randomness", "seed")
PAVING_INTS = ("cells", "cell_segments", "cell_randomness", "rotation", "paving_seed")
MAP_INTS = ("height_steps", "map_regions", "map_smoothness", "map_seed")
FLOATS = ("fit", "height_min", "height_max")
TEXTS = ("cell_outline", "map_style", "map_order")
ERRORS = (FrameError, ContourError, PavingError, HeightError)


def colored(args, contour, elements) -> tuple:
    """The filament of every element, () when they are not colored."""
    return painted(json.loads(args.paint), contour.beziers, elements) if args.paint else ()


def write_list(out, elements, filaments) -> str:
    """The list of the filaments beside the file `out`; its name."""
    beside = out.with_name(out.stem + " colors.csv")
    beside.write_text(list_text(elements, filaments), encoding="utf-8-sig", newline="\n")
    return beside.name


def add_arguments(ap) -> None:
    for kind, names in ((float, LENGTHS + FLOATS), (int, CONTOUR_INTS + PAVING_INTS + MAP_INTS), (str, TEXTS)):
        for name in names:
            ap.add_argument("--" + name.replace("_", "-"), type=kind, required=True, dest=name)
    ap.add_argument("--paint", default="", help="how the elements are colored, as JSON; not given: not colored")
    ap.add_argument("--out", required=True)


def plan(args) -> tuple:
    """(frame, contour, paving, elements, height map); raises one of ERRORS."""
    frame = plan_frame(**{k: getattr(args, k) for k in LENGTHS})
    contour = plan_contour(width=frame.width, height=frame.height, opening_w=frame.opening_w, opening_h=frame.opening_h,
                           **{k: getattr(args, k) for k in CONTOUR_INTS})
    height_map = plan_height_map(contour_beziers=contour.beziers, style=args.map_style, order=args.map_order,
                                 height_min=args.height_min, height_max=args.height_max, steps=args.height_steps,
                                 regions=args.map_regions, smoothness=args.map_smoothness, seed=args.map_seed)
    paving = plan_paving(contour_beziers=contour.beziers, contour_area=contour.area,
                         opening=(frame.border, frame.border, frame.width - frame.border, frame.height - frame.border),
                         cells=args.cells, segments=args.cell_segments, randomness=args.cell_randomness,
                         outline=args.cell_outline, fit=args.fit, rotation=args.rotation, seed=args.paving_seed)
    return frame, contour, paving, give_heights(number_elements(paving.cells), height_map), height_map
