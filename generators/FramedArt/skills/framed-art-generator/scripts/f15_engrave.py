"""The number of a paving element engraved under its foot, for printing: digits of seven strokes (no font of the system), with a bar
under them so that 6 and 9 cannot be confused, mirrored so that they read normally when the element is turned over, the top of the
digits towards the top of the frame.

The element stands on z = 0 as f08_shapes builds it (x as in the front view, y upwards); the number goes where the element has the
most room (Element.label). It is cut into the solid. Where that fails on a bent or waisted solid, it is cut into the element as
it was before, and the same move is made again. A cut is only kept when the foot was solid all over the strokes, one valid solid
comes out and it is still one after a STEP file.
"""
import math

from f08_shapes import FLAT, survives, volume_of, within
from f11_bend import bend

DEPTH = 0.4                       # mm, two layers
STROKE = 0.6                      # mm, the narrowest
LOWEST, HIGHEST = 3.0, 8.0        # the height of a digit, mm
LOW = 1.0                         # an element lower than this is not cut
MARGIN = 0.4                      # mm kept between the number and the edge of its room
SKIN = 1e-3                       # of a volume

NO_ROOM, TOO_LOW, CUT_FAILED = "no room for the number", "too low to engrave", "the engraving could not be cut"

# the strokes of a digit: a top, b upper right, c lower right, d bottom, e lower left, f upper left, g middle
SEGMENTS = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd", "6": "afgedc", "7": "abc",
            "8": "abcdefg", "9": "abcdfg"}


def _stroke(height: float) -> float:
    return max(STROKE, 0.12 * height)


def _digit(segments: str, x: float, y: float, width: float, height: float, s: float) -> list:
    """The strokes of one digit with its lower left corner at (x, y), as rectangles (x0, y0, x1, y1)."""
    middle = y + height / 2
    boxes = {"a": (x, y + height - s, x + width, y + height), "g": (x, middle - s / 2, x + width, middle + s / 2),
             "d": (x, y, x + width, y + s), "b": (x + width - s, middle - s / 2, x + width, y + height),
             "c": (x + width - s, y, x + width, middle + s / 2), "e": (x, y, x + s, middle + s / 2),
             "f": (x, middle - s / 2, x + s, y + height)}
    return [boxes[k] for k in segments]


def _sizes(text: str, height: float) -> tuple:
    """(stroke, width of a digit, gap, width of all, height of all)."""
    s = _stroke(height)
    width, gap = 0.55 * height, max(s, 0.22 * height)
    return s, width, gap, len(text) * width + (len(text) - 1) * gap, height + 2 * s      # the bar and the space above it


def layout(number: int, room: float):
    """(digit height, stroke, rectangles round the origin, as read) of the largest number that fits in a circle of radius `room`;
    None when even the smallest does not."""
    text = str(number)
    for step in range(round((HIGHEST - LOWEST) * 10), -1, -1):
        height = LOWEST + step / 10
        s, width, gap, total, tall = _sizes(text, height)
        if math.hypot(total / 2, tall / 2) <= room - MARGIN:
            x, y = -total / 2, -tall / 2
            rects = [(x, y, x + total, y + s)]
            for i, c in enumerate(text):
                rects += _digit(SEGMENTS[c], x + i * (width + gap), y + 2 * s, width, height, s)
            return height, s, rects
    return None


def on_foot(element):
    """The rectangles of the number on the foot, in the coordinates the solids are built in; None when there is no room."""
    found = layout(element.number, element.room)
    if found is None:
        return None
    x, y = element.label[0], -element.label[1]
    return [(x - x1, y + y0, x - x0, y + y1) for x0, y0, x1, y1 in found[2]]


def _tool(rects):
    import cadquery as cq

    boxes = [cq.Solid.makeBox(x1 - x0, y1 - y0, 2 * DEPTH, cq.Vector(x0, y0, -DEPTH)) for x0, y0, x1, y1 in rects]
    return boxes[0].fuse(*boxes[1:]).clean()


def _cut(solid, tool):
    """The solid with the tool's upper half taken out of its foot, or None."""
    try:
        cut = solid.cut(tool).Solids()
        if len(cut) != 1 or not cut[0].isValid():
            return None
        wanted = volume_of(tool) / 2                      # the half of the tool above the foot
        inside = sum(volume_of(c) for c in solid.intersect(tool).Solids())
        if abs(inside - wanted) > 0.02 * wanted:          # the foot is not solid all over the number
            return None
        # a coarser look at the result: on bent and waisted skins the volume of a solid is only known to about a thousandth
        before = volume_of(solid)
        if not -SKIN * before <= before - volume_of(cut[0]) - wanted <= SKIN * before or not within(cut[0], solid):
            return None
        return cut[0]
    except Exception:                                     # whatever OpenCascade cannot do on this foot
        return None


def engrave(shape, element, moved=None) -> tuple:
    """(shape, why not): the element with its number cut into the foot and "", or the shape as it was and the reason.
    moved: for a bent or waisted element, (the shape as it was before, arc, axis, profile, height) as f11_bend.bend takes them."""
    if element.height < max(LOW, FLAT):
        return shape, TOO_LOW
    rects = on_foot(element)
    if rects is None:
        return shape, NO_ROOM
    tool = _tool(rects)
    cut = _cut(shape.Solids()[0], tool)
    if cut is not None and survives(cut):
        return cut, ""
    if moved is not None:
        straight, *move = moved
        cut = _cut(straight.Solids()[0], tool)
        cut = None if cut is None else bend(cut, *move)    # bend checks its result, STEP file included
        if cut is not None:
            return cut, ""
    return shape, CUT_FAILED
