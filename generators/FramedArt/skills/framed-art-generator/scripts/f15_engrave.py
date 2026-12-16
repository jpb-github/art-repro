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


def _rects(text: str, height: float) -> tuple:
    """(stroke, rectangles round the origin as read, width of all, height of all) of a number with digits of this height."""
    s, width, gap, total, tall = _sizes(text, height)
    x, y = -total / 2, -tall / 2
    rects = [(x, y, x + total, y + s)]
    for i, c in enumerate(text):
        rects += _digit(SEGMENTS[c], x + i * (width + gap), y + 2 * s, width, height, s)
    return s, rects, total, tall


def layout(number: int, room: float):
    """(digit height, stroke, rectangles round the origin, as read) of the largest number that fits in a circle of radius `room`;
    None when even the smallest does not."""
    text = str(number)
    for step in range(round((HIGHEST - LOWEST) * 10), -1, -1):
        height = LOWEST + step / 10
        s, rects, total, tall = _rects(text, height)
        if math.hypot(total / 2, tall / 2) <= room - MARGIN:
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


# ---- the number on the floor ring of a hollow element (f17_hollow.py) ----

RING_MARGIN = 0.3                 # mm, kept between the number and the edge of the ring on both sides
ALONG = 0.5                       # mm, between the places tried along the ring
NO_RING_ROOM = "no room for the number on the floor ring"


def _clear(poly, points):
    import numpy as np
    from f18_support import clearance

    return np.concatenate([clearance(poly, points[i:i + 2000]) for i in range(0, len(points), 2000)])


def _turned(rects, quarter: int):
    """The rectangles mirrored (to read when the element is turned over) and, for quarter = 1, turned a quarter."""
    mirrored = [(-x1, y0, -x0, y1) for x0, y0, x1, y1 in rects]
    return mirrored if not quarter else [(-y1, x0, -y0, x1) for x0, y0, x1, y1 in mirrored]


def _edges(rects):
    """Points on the edges of the rectangles, every 0.3 mm or less."""
    import numpy as np

    points = []
    for a, b, c, d in rects:
        for t in np.linspace(0, 1, max(2, math.ceil(max(c - a, d - b) / 0.3) + 1)):
            points += [(a + t * (c - a), b), (a + t * (c - a), d), (a, b + t * (d - b)), (c, b + t * (d - b))]
    return np.array(points)


def ring_places(number: int, outline, hole, near, border: float):
    """The rectangles of the number on the floor ring, in the coordinates the solids are built in: the tallest digits that fit
    (3 to 8 mm, an upright or a turned number), at the place nearest `near` of those tried along the middle of the ring; None when
    there is no room. A ring needs to be about 4.8 mm wide for digits of 3 mm and their bar."""
    import numpy as np
    from f17_hollow import inset
    from f18_support import sampled

    outer, inner = sampled(outline, 400), sampled(hole, 400)
    centres = []
    for share in (0.5, 0.5 - RING_MARGIN / border, 0.5 + RING_MARGIN / border):
        line = inset(outline, share * border)
        if line is not None:
            n = max(8, int(line.Length() / ALONG))
            centres += [(p.x, p.y) for p in (line.positionAt(i / n) for i in range(n))]
    if not centres:
        return None
    centres = np.array(centres)
    order = np.argsort(((centres - np.asarray(near)) ** 2).sum(1))

    def fits(height: float, quarter: int):
        rects = _turned(_rects(str(number), height)[1], quarter)
        edge = _edges(rects)
        for k in order[:200 if len(order) > 200 else len(order)]:
            pts = edge + centres[k]
            if _clear(outer, pts).min() > RING_MARGIN and _clear(inner, pts).max() < -RING_MARGIN:
                cx, cy = centres[k]
                return [(a + cx, b + cy, c + cx, d + cy) for a, b, c, d in rects]
        return None

    best, height = None, LOWEST
    while height <= HIGHEST + 1e-9:
        found = [r for r in (fits(height, 0), fits(height, 1)) if r is not None]
        if not found:
            break
        best = found[0]
        height += 0.5
    return best


def engrave_ring(shape, element, outline, hole, border: float) -> tuple:
    """(shape, why not): the hollow element with its number cut into the floor ring and "", or the shape as it was and the reason."""
    if element.height < max(LOW, FLAT):
        return shape, TOO_LOW
    rects = ring_places(element.number, outline, hole, (element.label[0], -element.label[1]), border)
    if rects is None:
        return shape, NO_RING_ROOM
    cut = _cut(shape.Solids()[0], _tool(rects))
    if cut is not None and survives(cut):
        return cut, ""
    return shape, CUT_FAILED
