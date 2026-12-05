"""The printers the paving elements are printed on: their beds. Standard library only; the print generator gets the numbers on its
command line."""
import re
from dataclasses import dataclass
from typing import Mapping

from core.params import length_mm

OPAQUE, LIGHTING = "opaque", "inside lighting (later)"
METHODS = (OPAQUE, LIGHTING)


_REPORT = re.compile(r"^print: (\d+) elements on (\d+) plates, (\d+) left out, (\d+) without their number", re.MULTILINE)


def note_of(log: str) -> str:
    """What the app says after saving print files: the plates, and what was left out or has no number; "" for another log."""
    found = _REPORT.search(log)
    if not found:
        return ""
    elements, plates, left, bare = (int(v) for v in found.groups())
    text = "Print files: %d elements on %d %s" % (elements, plates, "plate" if plates == 1 else "plates")
    if left:
        text += ", %d left out" % left
    if bare:
        text += ", %d without their number" % bare
    return text + (" (see plates.csv)" if left or bare else "")


@dataclass(frozen=True)
class Bed:
    width: float                 # mm
    depth: float
    keep_width: float            # of the front left corner, which stays free
    keep_depth: float
    short: str                   # in file names


P1S, CUSTOM = "bambu lab p1s", "custom"
PRINTERS = {P1S: Bed(256, 256, 18, 28, "P1S"), "anycubic kobra 3 max": Bed(420, 420, 0, 0, "Kobra 3 Max")}


def bed_of(p: Mapping) -> Bed:
    """The bed of the (normalised) parameters."""
    if p["printer"] != CUSTOM:
        return PRINTERS[p["printer"]]
    width, depth = length_mm(p["bed_width"]), length_mm(p["bed_depth"])
    return Bed(width, depth, 0, 0, "%gx%g bed" % (width, depth))
