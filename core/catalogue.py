"""Part catalogue: every output with its parameters, validation, output names and generator command line.

No generator is run here and nothing outside the standard library is imported: a Part only turns validated parameters into
an Invocation (script path relative to generators/, argument list, output names). Running is the runner's job (core/runner.py).
New parts are added to PARTS below; the tab says where the GUI shows the part.
"""
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Literal, Mapping

from core import colors, curves, elements, frame_contour, frame_paving, frame_rules, height_map, printers, shaping, tops, wiring
from core.elements import Element
from core.frame_contour import Contour, ContourError
from core.frame_paving import Paving, PavingError
from core.frame_rules import Frame, FrameError
from core.height_map import HeightError, HeightMap
from core.params import Param, ParamError, fmt_mm, length_mm, normalise_values


@dataclass(frozen=True)
class Invocation:
    script: str                  # relative to generators/, forward slashes
    args: tuple[str, ...]        # everything after the script path; output paths absolute under out_dir
    outputs: tuple[str, ...]     # names relative to out_dir; the first is the main result (may be a folder)


@dataclass(frozen=True)
class Part:
    key: str
    label: str
    tab: Literal["framed_art"]
    group: str
    params: tuple[Param, ...]
    script: str | None
    seed: str | None = None      # a fixed part: the name of a bundled file (seed/) that is served as it is
    cached: bool = True          # False: every request runs the generator, nothing is looked up or stored
    sections: tuple = ()         # (title, names of its parameters): the collapsible groups of the form, in the order of params
    _seed: Callable[[Mapping], str | None] | None = field(default=None, repr=False, compare=False)   # same, chosen by the parameters
    _names: Callable[[Mapping], tuple[str, ...]] = field(default=lambda p: (), repr=False, compare=False)
    _args: Callable[[Mapping, Path], tuple[str, ...]] = field(default=lambda p, o: (), repr=False, compare=False)
    _check: Callable[[Mapping], None] | None = field(default=None, repr=False, compare=False)
    _canon: Callable[[dict], dict] | None = field(default=None, repr=False, compare=False)   # makes unused values canonical

    def normalise(self, raw: Mapping[str, object] | None = None) -> dict[str, object]:
        params = normalise_values(self.params, raw or {})
        if self._canon:
            params = self._canon(params)
        if self._check:
            self._check(params)
        return params

    def seed_for(self, params: Mapping) -> str | None:
        """The bundled file that is this part for these (normalised) parameters, None when the part is generated."""
        return self._seed(params) if self._seed else self.seed

    def output_names(self, params: Mapping) -> tuple[str, ...]:
        name = self.seed_for(params)
        return (name,) if name else self._names(params)

    def invocation(self, params: Mapping, out_dir: Path) -> Invocation:
        if self.script is None:
            raise ValueError("%s is a fixed part, nothing to run" % self.key)
        return Invocation(self.script, self._args(params, Path(out_dir)), self.output_names(params))


def _out(out_dir: Path, name: str) -> str:
    return str(out_dir / name)


# the parameters of the framed art, all lengths; the rules and the command line use the same names (_ become -)
FRAME_LENGTHS = ("width", "height", "border", "depth", "backing", "groove", "rear_space")


def frame_of(p: Mapping) -> Frame:
    """The frame of the (normalised) parameters of a framed art part; raises ParamError (the rules' FrameError, same parameter)."""
    try:
        return frame_rules.plan_frame(**{k: length_mm(p[k]) for k in FRAME_LENGTHS})
    except FrameError as e:
        raise ParamError(e.param, e.message)


# the parameters of the paving contour, whole numbers; the same names on the command line
CONTOUR_INTS = ("segments", "coverage", "randomness", "seed")
SEEDS = 1_000_000           # seeds are 0 to SEEDS - 1


def contour_of(p: Mapping) -> Contour:
    """The paving contour of the (normalised) parameters of a framed art part; raises ParamError like frame_of."""
    f = frame_of(p)
    size = dict(width=f.width, height=f.height, opening_w=f.opening_w, opening_h=f.opening_h)
    try:
        if p["full_coverage"] == "on":
            return frame_contour.full_contour(**size, clearance=p["fit"] if p["fit"] >= 0 else frame_contour.FULL_CLEARANCE)
        return frame_contour.plan_contour(**size, **{k: p[k] for k in CONTOUR_INTS})
    except ContourError as e:
        raise ParamError(e.param, e.message)


# the parameters of the paving cells; the same names on the command line (_ become -)
PAVING = ("cells", "cell_segments", "cell_randomness", "cell_outline", "fit", "rotation", "paving_seed")
# how the places of the cells are laid out; on the command line only what the chosen method takes (rings: nothing)
METHOD_KEYS = ("paving_method", "seed_count", "spiral_growth", "band_stretch", "band_wave")


# the parameters that decide the cells: the opening and its place, the contour and the cells themselves
CELL_KEYS = ("width", "height", "border", "full_coverage") + CONTOUR_INTS + METHOD_KEYS + PAVING


def paving_of(p: Mapping, stop: Callable[[], bool] | None = None) -> Paving:
    """The cells inside the contour of the (normalised) parameters of a framed art part; raises ParamError like frame_of.
    Takes many seconds for loose cells, so it is not part of the validation of the form; stop: see frame_paving.plan_paving."""
    f, c = frame_of(p), contour_of(p)
    try:
        return frame_paving.plan_paving(
            contour_beziers=c.beziers, contour_area=c.area, opening=(f.border, f.border, f.width - f.border, f.height - f.border),
            cells=p["cells"], segments=p["cell_segments"], randomness=p["cell_randomness"], outline=p["cell_outline"],
            fit=p["fit"], rotation=p["rotation"], seed=p["paving_seed"], full=p["full_coverage"] == "on", stop=stop, method=p["paving_method"],
            spiral_growth=p["spiral_growth"], seed_count=p["seed_count"], stretch=p["band_stretch"], wave=p["band_wave"])
    except PavingError as e:
        raise ParamError(e.param, e.message)


# the parameters of the height map; the same names on the command line (_ become -)
MAP_KEYS = ("map_style", "map_order", "height_min", "height_max", "height_steps", "map_regions", "map_smoothness", "map_seed")


def _map_values(p: Mapping) -> dict:
    return dict(style=p["map_style"], order=p["map_order"], height_min=p["height_min"], height_max=p["height_max"],
                steps=p["height_steps"], regions=p["map_regions"], smoothness=p["map_smoothness"])


def height_map_of(p: Mapping) -> HeightMap:
    """The height map inside the contour of the (normalised) parameters of a framed art part; raises ParamError like frame_of."""
    c = contour_of(p)
    try:
        return height_map.plan_height_map(contour_beziers=c.beziers, seed=p["map_seed"], **_map_values(p))
    except HeightError as e:
        raise ParamError(e.param, e.message)


# the parameters of the top shapes of the elements; the same names on the command line of the 3D model (_ become -)
TOP_KEYS = ("top_shape", "top_angle", "top_facets", "top_cut_depth", "top_bulge", "top_edge_radius", "top_border", "top_depth",
            "top_border_edge", "top_bevel", "top_follow", "top_dish_depth", "top_rim", "top_cup_size", "top_wall",
            "top_cup_depth", "top_seed")


# the parameters of the transformation "Curving"; the same names on the command line of the 3D model (_ become -)
CURVE_KEYS = ("curving", "curve_amount", "curve_randomness", "curve_seed")
# and of "Shaping"; on the command line only when it is on
SHAPING_KEYS = ("shaping", "waist_level", "waist_amount", "shape_top", "shape_randomness", "shape_seed")


# the parameters of the colors; "swatch" is the name of the chosen swatch and "swatch_filaments" what the app found under it
COLOR_KEYS = ("frame_color", "backing_color", "colors", "color_count", "color_vividness", "color_finish", "swatch", "swatch_filaments",
              "color_by", "color_order", "color_style", "color_regions", "color_seed")


# the parameters of printing the elements (core.printers); on the command line of the print files only
PRINT_KEYS = ("print_method", "printer", "bed_width", "bed_depth", "print_skin", "print_bottom", "print_border")
WIRING_KEYS = ("wire_inject", "wire_cell")                  # of the wiring diagram only (core.wiring)
LIGHT_KEYS = PRINT_KEYS[4:]                  # of the print method "inside lighting" only


def paint_of(p: Mapping) -> dict | None:
    """What decides the color of every element (see colors.painted) and the paint of the backing, or None when nothing is colored
    from a swatch."""
    if p["colors"] != "on" or not p["swatch_filaments"]:
        return None
    backing = colors.backing_of(colors.decode_filaments(p["swatch_filaments"]), p["backing_color"])
    return dict(filaments=p["swatch_filaments"], backing=backing.color, backing_name=backing.name, by=p["color_by"], order=p["color_order"], style=p["color_style"],
                regions=p["color_regions"], seed=p["color_seed"],
                curve=[p["curving"] == "on", p["curve_seed"], p["curve_amount"], p["curve_randomness"]])


def _color_suffix(p: Mapping) -> str:
    """What the file names of colored elements end in."""
    filaments = colors.decode_filaments(p["swatch_filaments"])
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", p["swatch"])[:60].strip(" .") or "colors"
    seed = "-%d" % p["color_seed"] if len(filaments) > 1 and p["color_by"] == "color map" else ""
    return " in %s%s on %s" % (" ".join(name.split()), seed, colors.backing_of(filaments, p["backing_color"]).name)


def elements_of(p: Mapping) -> tuple[Element, ...]:
    """The numbered paving elements with their heights, as the files have them; raises ParamError like frame_of.
    Places the cells: see paving_of."""
    return elements.give_heights(elements.number_elements(paving_of(p).cells), height_map_of(p))


def _check_frame_art(p: Mapping) -> None:
    contour_of(p)
    try:
        colors.decode_filaments(p["swatch_filaments"])
    except ValueError:
        raise ParamError("swatch_filaments", "the swatch cannot be read, choose another")
    try:
        frame_paving.check_fit(p["fit"])
        height_map.check_values(**_map_values(p))
    except (PavingError, HeightError) as e:
        raise ParamError(e.param, e.message)


def _top_params() -> tuple[Param, ...]:
    """The settings of the top shapes; each applies to its shape only."""
    def number(name, label, kind, default, lo, hi, help, row, short, shape):
        return Param(name, label, kind, default, min=lo, max=hi, help=help, row=row, short=short, when="top_shape=" + shape)
    return (Param("top_shape", "Top shape", "choice", "flat", choices=tops.SHAPES, help="how the top of every element is finished"),
            number("top_angle", "Cut angle", "float", 25, 1, 60, "the largest angle of the oblique cut, degrees", "Oblique", "Angle",
                   "oblique"),
            number("top_facets", "Facets", "int", 5, 2, 12, "cuts through the top of an element", "Facets", "Count", "faceted"),
            number("top_cut_depth", "Cut depth", "float", 6, 0.5, 50, "how deep a facet may go, mm", "Facets", "Depth mm", "faceted"),
            number("top_bulge", "Bulge", "float", 4, 0.5, 30, "how far the curve falls from the top to the edge, mm", "Dome",
                   "Bulge mm", "rounded"),
            number("top_edge_radius", "Edge radius", "float", 1, 0, 5, "radius of the smoothed edge, mm; 0: sharp", "Dome", "Edge mm",
                   "rounded"),
            number("top_border", "Funnel border", "float", 1.2, 0.4, 10, "thickness left around the funnel, mm", "Funnel",
                   "Border mm", "funnel"),
            number("top_depth", "Funnel depth", "float", 15, 1, 100, "how deep the funnel goes, mm", "Funnel", "Depth mm", "funnel"),
            Param("top_border_edge", "Border edge", "choice", "flat", choices=tops.BORDER_EDGES, when="top_shape=funnel",
                  help="the edge of the border around the funnel"),
            number("top_bevel", "Bevel", "float", 1, 0.2, 5, "size of the bevel of the rim, mm", "Bevel", "Size mm", "beveled"),
            number("top_follow", "Follow", "int", 100, 1, 100, "100: the top is the surface of the height map; less: nearer flat",
                   "Follow", "Percent", "follow map"),
            number("top_dish_depth", "Dish depth", "float", 7, 0.5, 100, "how deep the hollow goes, mm", "Dish", "Depth mm", "dish"),
            number("top_rim", "Dish rim", "float", 1.2, 0.4, 10, "width of the flat rim around the hollow, mm", "Dish", "Rim mm",
                   "dish"),
            number("top_cup_size", "Cup size", "float", 10, 3, 40, "about how wide a cup is, mm", "Cups", "Size mm", "tube cluster"),
            number("top_wall", "Cup wall", "float", 1.2, 0.4, 5, "width of the walls around and between the cups, mm", "Cups",
                   "Wall mm", "tube cluster"),
            number("top_cup_depth", "Cup depth", "float", 12, 1, 100, "how deep a cup goes at most, mm; a narrow one is shallower",
                   "Cup depth", "Max mm", "tube cluster"),
            number("top_seed", "Tops seed", "int", 0, 0, SEEDS - 1,
                   "the number of the random draw of the tops: type an old one to get them back", "Variation", "Seed",
                   "|".join(tops.RANDOM_SHAPES)))


def _curve_params() -> tuple[Param, ...]:
    def number(name, label, default, lo, hi, help, row, short):
        return Param(name, label, "int", default, min=lo, max=hi, help=help, row=row, short=short, when="curving=on")
    return (Param("curving", "Curving", "choice", "off", choices=curves.CHOICES,
                  help="bend every element round a random arc, from the outside ones inwards, without running into each other"),
            number("curve_amount", "Curve %", 30, 1, curves.MOST,
                   "how far the end of an element goes sideways, in % of its height", "Bend", "Percent"),
            number("curve_randomness", "Curve randomness", 50, 0, 100,
                   "0: all the same amount, outwards; 100: any amount up to twice, any way", "Bend", "Random"),
            number("curve_seed", "Curve seed", 0, 0, SEEDS - 1,
                   "the number of the random draw of the curves: type an old one to get them back", "Bend variation", "Seed"))


def _shaping_params() -> tuple[Param, ...]:
    def number(name, label, default, lo, hi, help, row=None, short=None):
        return Param(name, label, "int", default, min=lo, max=hi, help=help, row=row, short=short, when="shaping=on")
    return (Param("shaping", "Shaping", "choice", "off", choices=shaping.CHOICES,
                  help="pinch every element into a waist and widen it again to its top; after curving"),
            number("waist_level", "Waist level %", 50, 0, 100,
                   "height of the waist, in % of the element's height; 0: only growing; 100: only narrowing to the top", "Waist",
                   "Level %"),
            number("waist_amount", "Waist narrowing %", 30, 5, 60, "how much narrower the element is at its waist, in %", "Waist",
                   "Narrow %"),
            number("shape_top", "Top size %", 120, 50, 180,
                   "width at the top, in % of the foot; limited so that it runs into nothing"),
            number("shape_randomness", "Waist randomness", 30, 0, 100,
                   "0: all the same; more: level, waist and top size vary by up to that share", "Waist variation", "Random"),
            number("shape_seed", "Shaping seed", 0, 0, SEEDS - 1,
                   "the number of the random draw of the waists: type an old one to get them back", "Waist variation", "Seed"))


def _color_params() -> tuple[Param, ...]:
    on = "colors=on"
    several = on + "&color_count=2|3|4|5|6"
    mapped = several + "&color_by=color map"

    return (Param("frame_color", "Frame color", "choice", frame_rules.FRAME_DEFAULT, choices=tuple(frame_rules.FRAME_COLORS),
                  help="the finish of the four sides of the frame"),
            Param("backing_color", "Backing color", "choice", "white", choices=colors.BACKINGS, when=on,
                  help="the paint of the backing: white, black, or a tint that harmonizes or contrasts with the swatch"),
            Param("colors", "Colors", "choice", "off", choices=("off", "on"), help="color the elements with filaments"),
            Param("color_count", "Color count", "choice", "4", choices=("1", "2", "3", "4", "5", "6"), when=on,
                  help="colors of the swatch"),
            Param("color_vividness", "Vividness", "choice", "any", choices=colors.VIVIDNESS, when=on,
                  help="the character of the colors"),
            Param("color_finish", "Shininess", "choice", "matte", choices=colors.FINISHES, when=on,
                  help="the finish of the filaments; metallic is also glitter"),
            Param("swatch", "Swatch", "text", "", when=on, help="the chosen swatch"),
            Param("swatch_filaments", "Filaments", "text", "", when=on, hidden=True),
            Param("color_by", "Color by", "choice", "color map", choices=colors.BASES, when=several,
                  help="what decides the color of an element; curving: the amount it asks for"),
            Param("color_order", "Color order", "choice", "light to dark", choices=colors.COLOR_ORDERS,
                  when=several + "&color_by=height|curving", help="the color of the lowest or least curved element first"),
            Param("color_style", "Color regions", "choice", "curved bands", choices=height_map.STYLES, when=mapped,
                  help="how the color map divides the inside of the contour"),
            Param("color_regions", "Region count", "int", 8, min=2, max=40, when=mapped, help="regions of the color map",
                  row="Color map", short="Regions"),
            Param("color_seed", "Color seed", "int", 0, min=0, max=SEEDS - 1, when=mapped,
                  help="the number of the random draw of the color map: type an old one to get it back", row="Color map",
                  short="Seed"))


def _print_params() -> tuple[Param, ...]:
    def side(name, label, short):
        return Param(name, label, "length", "300mm", min=50, max=1000, help="size of the bed of the custom printer", row="Bed",
                     short=short, when="printer=" + printers.CUSTOM)
    def light(name, label, default, lo, hi, help, short):
        return Param(name, label, "length", default, min=lo, max=hi, help=help, row="Lighting", short=short,
                     when="print_method=" + printers.LIGHTING)
    return (Param("print_method", "Print method", "choice", printers.OPAQUE, choices=printers.METHODS,
                  help="opaque: solid elements; inside lighting: hollow, translucent elements with supports, for a light behind them "
                       "(straight elements only)"),
            Param("printer", "Printer", "choice", printers.P1S, choices=(*printers.PRINTERS, printers.CUSTOM),
                  help="decides the size of the plates of the print files"),
            side("bed_width", "Bed width", "W"), side("bed_depth", "Bed depth", "D"),
            light("print_skin", "Skin thickness", "1.2mm", 0.8, 3, "thickness of the walls and of the top of a hollow element", "Skin"),
            light("print_bottom", "Bottom thickness", "2mm", 1, 5, "thickness of the floor of a hollow element, a ring with the middle open",
                  "Bottom"),
            light("print_border", "Border width", "5mm", 3, 15, "width of the floor ring, measured inwards from the outline", "Border"))


def _wiring_params() -> tuple[Param, ...]:
    return (Param("wire_inject", "LEDs per injection", "int", wiring.INJECT_DEFAULT, min=wiring.INJECT_MIN, max=wiring.INJECT_MAX,
                  help="the most LEDs fed from one power injection point (a LED takes up to 60 mA)", row="Power", short="LEDs"),
            Param("wire_cell", "Map cell", "float", 0, min=0, max=100,
                  help="mm of a cell of the WLED map; 0: about 10, finer if two LEDs would share a cell", row="Map",
                  short="Cell mm"))


def _frame_params() -> tuple[Param, ...]:
    def length(name, label, default, lo, hi, help, row, short):
        return Param(name, label, "length", default, min=lo, max=hi, help=help, row=row, short=short)
    return (length("width", "Frame width", "300mm", 50, 3000, "outer width of the frame, seen from the front", "Frame", "W"),
            length("height", "Frame height", "200mm", 50, 3000, "outer height of the frame, seen from the front", "Frame", "H"),
            length("border", "Border thickness", "18mm", 3, 100, "thickness of a side, as seen from the front", "Border", "Thick"),
            length("depth", "Border depth", "50mm", 10, 500, "depth of a side, front to back", "Border", "D"),
            length("backing", "Backing thickness", "6mm", 1, 30, "thickness of the backing panel", "Backing", "Thick"),
            length("groove", "Groove depth", "6mm", 1, 50, "depth of the groove in the sides that holds the backing", "Backing", "Groove"),
            length("rear_space", "Space behind", "15mm", 0, 400,
                   "from the back edge of the sides to the back of the backing, for the electronics", "Behind", "Space"),
            Param("full_coverage", "Full coverage", "choice", "off", choices=("off", "on"),
                  help="pave the whole opening up to the sides instead of the inside of a contour"),
            Param("segments", "Segments", "int", 8, min=5, max=24, help="segments of the spline of the paving contour",
                  row="Curve", short="Segments", when="full_coverage=off"),
            Param("coverage", "Coverage %", "int", 50, min=10, max=85,
                  help="area inside the contour, in % of the visible opening", row="Curve", short="Cover %", when="full_coverage=off"),
            Param("randomness", "Randomness", "int", 40, min=0, max=100,
                  help="0: near an ellipse; 100: strongly uneven, with concave segments", row="Shape", short="Random",
                  when="full_coverage=off"),
            Param("seed", "Seed", "int", 0, min=0, max=SEEDS - 1,
                  help="the number of the random draw: type an old one to get its shape back", row="Shape", short="Seed",
                  when="full_coverage=off"),
            Param("paving_method", "Method", "choice", "rings", choices=frame_paving.METHODS,
                  help="rings: layers round a cell near the middle; several seeds: rings growing from a few places; spiral: a sunflower head; "
                  "splitting: the contour cut again and again; flowing bands: long cells along wavy lines"),
            Param("seed_count", "Seed count", "int", 3, min=2, max=12, help="places the rings grow from", row="Seeds",
                  short="Count", when="paving_method=several seeds"),
            Param("spiral_growth", "Spiral growth %", "int", 100, min=0, max=300,
                  help="how much wider the outer cells of the spiral are than the middle ones; 0: all the same size",
                  row="Growth", short="Percent", when="paving_method=spiral"),
            Param("band_stretch", "Stretch", "float", 2.0, min=1.5, max=3, help="how much longer than wide a cell is",
                  row="Stretch", short="Times", when="paving_method=flowing bands"),
            Param("band_wave", "Wave", "int", 50, min=0, max=100, help="how strongly the bands bend; 0: straight",
                  row="Waves", short="Percent", when="paving_method=flowing bands"),
            Param("cells", "Cells", "int", 25, min=4, max=200, help="approximate number of cells of the paving",
                  row="Cells", short="Count"),
            Param("cell_segments", "Cell segments", "int", 6, min=3, max=16, help="base number of segments of a cell",
                  row="Cells", short="Segments"),
            Param("cell_randomness", "Cell randomness", "int", 40, min=0, max=100,
                  help="irregularity of the shapes, sizes and places of the cells", row="Irregular", short="Random"),
            Param("cell_outline", "Outline", "choice", "smooth", choices=("smooth", "geometric"),
                  help="cells bounded by splines or by straight segments"),
            Param("fit", "Fit mm", "float", -1, min=-1, max=20,
                  help="-1: fitted cells; 0: loose cells that touch; more: loose cells, each at its own random distance up to this, in mm",
                  row="Spacing", short="Max fit mm"),
            Param("rotation", "Rotation", "int", 15, min=0, max=30,
                  help="degrees each layer of cells is turned from the one inside it", row="Layers", short="Rotation",
                  when="paving_method=rings|several seeds"),
            Param("paving_seed", "Paving seed", "int", 0, min=0, max=SEEDS - 1,
                  help="the number of the random draw of the cells: type an old one to get them back", row="Variation", short="Seed"),
            Param("map_style", "Region style", "choice", "curved cuts", choices=height_map.STYLES,
                  help="how the inside of the contour is divided in regions of the height map"),
            Param("map_order", "Level order", "choice", "neighbours close", choices=height_map.ORDERS,
                  help="how the height levels are handed out to the regions"),
            Param("height_min", "Min height", "float", 5, min=0, max=100, help="lowest height level, mm",
                  row="Heights", short="Min mm"),
            Param("height_max", "Max height", "float", 25, min=0, max=100, help="highest height level, mm",
                  row="Heights", short="Max mm"),
            Param("height_steps", "Height steps", "int", 3, min=0, max=20, help="levels between the min and the max height",
                  row="Map", short="Steps"),
            Param("map_regions", "Height regions", "int", 8, min=2, max=40, help="number of regions of the height map",
                  row="Map", short="Regions"),
            Param("map_smoothness", "Smoothness", "int", 30, min=0, max=100,
                  help="0: hard steps between regions; 100: transitions about as wide as a region", row="Blend", short="Smooth"),
            Param("map_seed", "Height seed", "int", 0, min=0, max=SEEDS - 1,
                  help="the number of the random draw of the height map: type an old one to get it back", row="Blend", short="Seed"),
            *_top_params(), *_curve_params(), *_shaping_params(), *_color_params(), *_print_params(), *_wiring_params())


# the groups of the form of the framed art
FRAME_SECTIONS = (("Frame", FRAME_LENGTHS), ("Contour", ("full_coverage",) + CONTOUR_INTS), ("Shapes", METHOD_KEYS + PAVING), ("Height map", MAP_KEYS),
                  ("Element top shapes", TOP_KEYS), ("Transformation", CURVE_KEYS + SHAPING_KEYS), ("Colors", COLOR_KEYS),
                  ("Fabrication", PRINT_KEYS), ("Wiring", WIRING_KEYS))


_SCRIPTS = "FramedArt/skills/framed-art-generator/scripts/"


def _options(p: Mapping, keys: tuple) -> tuple:
    """The command line of a framed art script without its outputs; keys: what it takes besides the 2D view."""
    opts = []
    paint = paint_of(p)
    if paint is not None:
        opts.append("--paint=" + json.dumps(paint, separators=(",", ":")))
    if p["frame_color"] != frame_rules.FRAME_DEFAULT:
        opts.append("--frame-color=" + p["frame_color"])
    for k in FRAME_LENGTHS:
        opts += ["--" + k.replace("_", "-"), fmt_mm(length_mm(p[k]))]
    shaped = keys and p["shaping"] == "on"
    if p["full_coverage"] == "on":
        opts.append("--full-coverage")
    if p["paving_method"] != "rings":
        opts += ["--paving-method", p["paving_method"]]
    if p["paving_method"] == "several seeds":
        opts += ["--seed-count", str(p["seed_count"])]
    if p["paving_method"] == "spiral":
        opts += ["--spiral-growth", str(p["spiral_growth"])]
    if p["paving_method"] == "flowing bands":
        opts += ["--band-stretch", "%g" % p["band_stretch"], "--band-wave", str(p["band_wave"])]
    for k in CONTOUR_INTS + PAVING + MAP_KEYS + keys + (SHAPING_KEYS if shaped else ()):
        opts += ["--" + k.replace("_", "-"), "%g" % p[k] if isinstance(p[k], float) else str(p[k])]
    return tuple(opts)


def _framed_art(key: str, label: str, script: str, name: Callable[[Mapping], str], keys: tuple = ()) -> Part:
    def names(p):
        stem, kind = name(p).rsplit(".", 1)
        painted = paint_of(p) is not None
        if painted:
            stem += _color_suffix(p)
        if p["frame_color"] != frame_rules.FRAME_DEFAULT:
            stem += " %s frame" % p["frame_color"].capitalize()
        main = "%s.%s" % (stem, kind)
        return (main, stem + " colors.csv") if painted else (main,)

    def args(p, o):
        return (*_options(p, keys), "--out", _out(o, names(p)[0]))

    return Part(key, label, "framed_art", "Wall art", _frame_params(),
                _SCRIPTS + script, cached=False, sections=FRAME_SECTIONS,
                _names=names, _args=args, _check=_check_frame_art)


def _print_part() -> Part:
    """The print files for opaque printing: one folder."""
    keys = TOP_KEYS + CURVE_KEYS

    def names(p):
        curved = "-%d" % p["curve_seed"] if p["curving"] == "on" else ""
        shaped = "-%d" % p["shape_seed"] if p["shaping"] == "on" else ""
        stem = "Framed Art print %s seed %s-%d%s%s%s %s" % (_size(p, "width", "height"), _draws(p), p["top_seed"], curved, shaped,
                                                          _method(p), printers.bed_of(p).short)
        if p["print_method"] == printers.LIGHTING:
            stem += " inside lighting"
        return (stem + (_color_suffix(p) if paint_of(p) is not None else ""),)

    def args(p, o):
        bed = printers.bed_of(p)
        sizes = zip(("--bed-width", "--bed-depth", "--keep-width", "--keep-depth"),
                    (bed.width, bed.depth, bed.keep_width, bed.keep_depth))
        light = ()
        if p["print_method"] == printers.LIGHTING:
            light = ("--inside-lighting", *(text for flag, key in (("--light-skin", "print_skin"), ("--light-bottom", "print_bottom"),
                                                                    ("--light-border", "print_border"))
                                            for text in (flag, "%g" % length_mm(p[key]))))
        return (*_options(p, keys), *(text for flag, v in sizes for text in (flag, "%g" % v)), *light, "--out", _out(o, names(p)[0]))

    return Part("framed_art_print", "Framed Art print files", "framed_art", "Wall art", _frame_params(), _SCRIPTS + "build_print.py",
                cached=False, sections=FRAME_SECTIONS, _names=names, _args=args, _check=_check_frame_art)


def _size(p: Mapping, *keys: str) -> str:
    return "x".join(fmt_mm(length_mm(p[k])) for k in keys)


def _draws(p: Mapping) -> str:
    """The seeds of the contour, the paving and the height map; "full" for the contour of full coverage."""
    contour = "full" if p["full_coverage"] == "on" else p["seed"]
    return "%s-%d-%d" % (contour, p["paving_seed"], p["map_seed"])


def _method(p: Mapping) -> str:
    """What the file names end their seeds with when the paving is not made of rings."""
    return "" if p["paving_method"] == "rings" else " " + p["paving_method"]


def _wiring_part() -> Part:
    """The wiring diagram (SVG) and the WLED map (JSON) of the LEDs, one at the middle of each element."""
    def names(p):
        stem = "Framed Art %s seed %s%s" % (_size(p, "width", "height"), _draws(p), _method(p))
        if p["wire_inject"] != wiring.INJECT_DEFAULT:
            stem += " inject %d" % p["wire_inject"]
        if p["wire_cell"]:
            stem += " cell %g" % p["wire_cell"]
        return (stem + " wiring.svg", stem + " ledmap.json")

    def args(p, o):
        plain = tuple(a for a in _options(p, ()) if not a.startswith(("--paint=", "--frame-color=")))      # the colors take no part
        return (*plain, "--inject", str(p["wire_inject"]), "--cell", "%g" % p["wire_cell"],
                "--out", _out(o, names(p)[0]), "--map-out", _out(o, names(p)[1]))

    return Part("framed_art_wiring", "Framed Art wiring diagram", "framed_art", "Wall art", _frame_params(), _SCRIPTS + "build_wiring.py",
                cached=False, sections=FRAME_SECTIONS, _names=names, _args=args, _check=_check_frame_art)


PARTS: dict[str, Part] = {p.key: p for p in (
    _framed_art("framed_art_front", "Framed Art front view", "build_front_view.py",
                lambda p: "Framed Art front %s seed %s%s.svg" % (_size(p, "width", "height"), _draws(p), _method(p))),
    _framed_art("framed_art_model", "Framed Art 3D model", "build_model.py",
                lambda p: "Framed Art %s seed %s-%d%s%s%s.step" % (_size(p, "width", "height", "depth"), _draws(p), p["top_seed"],
                                                                 "-%d" % p["curve_seed"] if p["curving"] == "on" else "",
                                                                 "-%d" % p["shape_seed"] if p["shaping"] == "on" else "",
                                                                 _method(p)),
                keys=TOP_KEYS + CURVE_KEYS),
    _print_part(), _wiring_part())}


def get_part(key: str) -> Part:
    try:
        return PARTS[key]
    except KeyError:
        raise KeyError("unknown part %r (known: %s)" % (key, ", ".join(PARTS) or "none yet"))
