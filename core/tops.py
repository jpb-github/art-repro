"""The top shapes of the paving elements: their names and what every element draws at random from the tops seed. Standard library
only; generators/FramedArt/skills/framed-art-generator/scripts/f07_tops.py is an exact copy (a test keeps them equal). The solids
themselves are made by the generator (f08_shapes.py).

Coordinates are those of the outline the caller gives; heights are measured from the front of the backing towards the front.
"""
import math
import random
import re
from dataclasses import dataclass

SHAPES = ("flat", "oblique", "faceted", "rounded", "funnel", "beveled", "follow map")
RANDOM_SHAPES = ("oblique", "faceted", "rounded", "funnel")       # those that use the tops seed
BORDER_EDGES = ("flat", "rounded")
CAP = 0.7                       # cuts and funnels never take more than this share of the height
REPORT = "tops %s: %d elements, %d reduced, %d left flat, %d with a slightly changed outline"      # a line of a build
_REPORT = re.compile(r"^tops [a-z ]+: (\d+) elements, (\d+) reduced, (\d+) left flat", re.MULTILINE)


def note_of(log: str) -> str:
    """What the app says after saving a model: how many elements could not take the shape as asked; "" when all did."""
    found = _REPORT.search(log)
    if not found:
        return ""
    elements, reduced, flat = (int(v) for v in found.groups())
    if reduced:
        return "Tops: %d of %d elements reduced%s" % (reduced, elements, ", %d left flat" % flat if flat else "")
    return "Tops: %d of %d elements left flat" % (flat, elements) if flat else ""


@dataclass(frozen=True)
class Cut:
    """A plane through the top: beyond p . (nx, ny) = start the element is no higher than height - slope * (p . n - start)."""
    nx: float
    ny: float
    start: float
    slope: float


@dataclass(frozen=True)
class Dome:
    """Where the top of a rounded element is, and how the curve falls from it: turned by `angle`, `oval` times narrower across."""
    cx: float
    cy: float
    angle: float
    oval: float


def _draws(seed: int, number: int, what: str) -> random.Random:
    return random.Random("%d %d %s" % (seed, number, what))


def cuts(shape: str, polygon, peak, height: float, *, angle: float, facets: int, depth: float, seed: int, number: int) -> tuple:
    """The cuts of the element `number`. "oblique": one plane sloping down from one side, at a third of `angle` degrees or more;
    "faceted": `facets` planes, each starting somewhere across the element, no deeper than `depth`, and none cutting at `peak`
    (a point inside), which stays at the height."""
    rng = _draws(seed, number, shape)
    out = []
    for _ in range(1 if shape == "oblique" else facets):
        turn = rng.uniform(0, 2 * math.pi)
        nx, ny = math.cos(turn), math.sin(turn)
        along = [x * nx + y * ny for x, y in polygon]
        if shape == "oblique":
            near, far = min(along), max(along)
            slope = math.tan(math.radians(rng.uniform(angle / 3, angle)))
            out.append(Cut(nx, ny, near, min(slope, CAP * height / (far - near))))
            continue
        top = peak[0] * nx + peak[1] * ny
        if max(along) - top < 0.2 * (max(along) - min(along)):      # nothing worth cutting on this side of the peak: the other one
            nx, ny, top, along = -nx, -ny, -top, [-a for a in along]
        far = max(along)
        start = top + rng.uniform(0.05, 0.65) * (far - top)
        drop = min(depth * rng.uniform(0.4, 1.0), CAP * height)
        out.append(Cut(nx, ny, start, drop / (far - start)))
    return tuple(out)


def dome(seed: int, number: int, peak, room: float) -> Dome:
    """The curve of a rounded element: its top near `peak`, the point with `room` around it."""
    rng = _draws(seed, number, "rounded")
    away, turn = 0.6 * room * math.sqrt(rng.random()), rng.uniform(0, 2 * math.pi)
    return Dome(peak[0] + away * math.cos(turn), peak[1] + away * math.sin(turn), rng.uniform(0, math.pi), rng.uniform(0.6, 1.0))


def lean(seed: int, number: int) -> tuple:
    """Where the bottom of a funnel goes, each way from the middle: -1 to 1."""
    rng = _draws(seed, number, "funnel")
    return rng.uniform(-1, 1), rng.uniform(-1, 1)
