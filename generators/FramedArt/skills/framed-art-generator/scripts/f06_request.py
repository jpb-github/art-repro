"""The command line the two scripts of the framed art share, and what they compute from it: the frame, the paving contour, its cells
and the numbered elements with their heights."""
import json

from f01_rules import FRAME_COLORS, FRAME_DEFAULT, FrameError, plan_frame
from f02_contour import FULL_CLEARANCE, ContourError, full_contour, plan_contour
from f03_paving import METHODS, PavingError, plan_paving
from f04_heights import HeightError, plan_height_map
from f05_elements import give_heights, number_elements
from f12_colors import decode_filaments, letters_of, list_text, painted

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


def color_letters(args, filaments) -> tuple:
    """The color letter of every element, () when they are not colored."""
    return letters_of(decode_filaments(json.loads(args.paint)["filaments"]), filaments) if args.paint else ()


def backing_paint(args) -> str:
    """The paint of the backing, "#RRGGBB"; "" when it stays wood."""
    return json.loads(args.paint).get("backing", "") if args.paint else ""


def write_list(out, elements, filaments, args) -> str:
    """The list of the filaments and paints beside the file `out`; its name."""
    paint = json.loads(args.paint)
    extra = [("backing", paint["backing_name"] + " paint", paint["backing"], "paint")] if "backing" in paint else []
    if args.frame_color != FRAME_DEFAULT:
        extra.append(("frame", args.frame_color.capitalize(), FRAME_COLORS[args.frame_color], "frame"))
    beside = out.with_name(out.stem + " colors.csv")
    beside.write_text(list_text(elements, filaments, decode_filaments(paint["filaments"]), extra), encoding="utf-8-sig", newline="\n")
    return beside.name


def add_arguments(ap) -> None:
    for kind, names in ((float, LENGTHS + FLOATS), (int, CONTOUR_INTS + PAVING_INTS + MAP_INTS), (str, TEXTS)):
        for name in names:
            ap.add_argument("--" + name.replace("_", "-"), type=kind, required=True, dest=name)
    ap.add_argument("--full-coverage", action="store_true", help="pave the whole opening; the contour options take no part")
    ap.add_argument("--paving-method", default="rings", choices=METHODS, help="how the places of the cells are laid out")
    ap.add_argument("--seed-count", type=int, default=3, help="places the rings of several seeds grow from")
    ap.add_argument("--spiral-growth", type=int, default=0, help="percent the outer cells of a spiral are wider than the middle ones")
    ap.add_argument("--band-stretch", type=float, default=2.0, help="how much longer than wide the cells of flowing bands are")
    ap.add_argument("--band-wave", type=int, default=50, help="percent: how strongly the bands bend")
    ap.add_argument("--paint", default="", help="how the elements are colored, as JSON; not given: not colored")
    ap.add_argument("--frame-color", default=FRAME_DEFAULT, choices=tuple(FRAME_COLORS), help="the finish of the four sides")
    ap.add_argument("--out", required=True)


def plan(args) -> tuple:
    """(frame, contour, paving, elements, height map); raises one of ERRORS."""
    frame = plan_frame(**{k: getattr(args, k) for k in LENGTHS})
    size = dict(width=frame.width, height=frame.height, opening_w=frame.opening_w, opening_h=frame.opening_h)
    if args.full_coverage:
        contour = full_contour(**size, clearance=args.fit if args.fit >= 0 else FULL_CLEARANCE)
    else:
        contour = plan_contour(**size, **{k: getattr(args, k) for k in CONTOUR_INTS})
    height_map = plan_height_map(contour_beziers=contour.beziers, style=args.map_style, order=args.map_order,
                                 height_min=args.height_min, height_max=args.height_max, steps=args.height_steps,
                                 regions=args.map_regions, smoothness=args.map_smoothness, seed=args.map_seed)
    paving = plan_paving(contour_beziers=contour.beziers, contour_area=contour.area,
                         opening=(frame.border, frame.border, frame.width - frame.border, frame.height - frame.border),
                         cells=args.cells, segments=args.cell_segments, randomness=args.cell_randomness,
                         outline=args.cell_outline, fit=args.fit, rotation=args.rotation, seed=args.paving_seed,
                         full=args.full_coverage, method=args.paving_method, spiral_growth=args.spiral_growth,
                         seed_count=args.seed_count, stretch=args.band_stretch, wave=args.band_wave)
    return frame, contour, paving, give_heights(number_elements(paving.cells), height_map), height_map
