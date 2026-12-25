"""What "Generate" can make, and for a choice of them: the generator parts to run and the files that come out. No Qt.

The 2D map, the 3D model, the print files (a folder) and the wiring diagram (an SVG and the WLED map) are parts of the catalogue; the element list is a side file of the first
two, taken from the 2D map's run unless only the 3D model runs; the color match file is written by the app itself
(core.filament_match).
"""
import re
from typing import Mapping

from core.catalogue import get_part, paint_of
from core.printers import OPAQUE


SVG, LIST, MATCH, MODEL, PRINT, WIRING = "svg", "list", "match", "model", "print", "wiring"
CHOICES = ((SVG, "2D map (SVG)"), (LIST, "Element list with colors (CSV)"), (MATCH, "Color match file (Excel)"),
           (MODEL, "Full 3D model (STEP)"), (PRINT, "Print files (STEP plates)"),
           (WIRING, "Wiring diagram (SVG) and WLED map (JSON)"))
LATER = ("Embedded code",)                                   # shown, to be designed
NEED_COLORS = (LIST, MATCH)
FIRST = (SVG, MODEL)                                                          # checked when nothing is remembered


def colors_missing(params: Mapping) -> str:
    """Why the outputs that need colors cannot be made; "" when they can."""
    if params["colors"] != "on":
        return "Switch colors on for the element list and the color match file."
    if paint_of(params) is None:
        return "No filament has this shininess and vividness: the element list and the color match file need one."
    return ""


def print_missing(params: Mapping) -> str:
    """Why the print files cannot be made; "" when they can."""
    if params["print_method"] == OPAQUE:
        return ""
    if params["curving"] == "on" or params["shaping"] == "on":
        return "Printing for inside lighting needs straight elements: switch curving and shaping off."
    return ""


def match_file_name(swatch: str, finish: str) -> str:
    """The suggested name; what a file name cannot hold becomes a space."""
    return " ".join(re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", "Match %s %s" % (swatch, finish)).split()) + ".xlsx"


def plan(params: Mapping, chosen) -> tuple:
    """(the parts to run, the quick one first; {part key: the names to keep of its files}; the name of the match file or "")."""
    chosen = set(chosen) - (set(NEED_COLORS) if colors_missing(params) else set()) - ({PRINT} if print_missing(params) else set())
    front, model = get_part("framed_art_front"), get_part("framed_art_model")
    list_of_front = LIST in chosen and (SVG in chosen or MODEL not in chosen)
    keep = {}
    for part, main, with_list in ((front, SVG in chosen, list_of_front), (model, MODEL in chosen, LIST in chosen and not list_of_front)):
        if main or with_list:
            names = part.output_names(params)
            keep[part.key] = ((names[0],) if main else ()) + ((names[1],) if with_list else ())
    prints = get_part("framed_art_print")
    if PRINT in chosen:
        keep[prints.key] = prints.output_names(params)
    wiring = get_part("framed_art_wiring")
    if WIRING in chosen:
        keep[wiring.key] = wiring.output_names(params)
    match = match_file_name(str(params["swatch"]), str(params["color_finish"])) if MATCH in chosen else ""
    return tuple(p for p in (front, wiring, model, prints) if p.key in keep), keep, match
