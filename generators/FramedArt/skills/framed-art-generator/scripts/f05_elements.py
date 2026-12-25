"""The paving elements: the cells numbered, each with the place of its number and its height from the height map. Standard library
only; generators/FramedArt/skills/framed-art-generator/scripts/f05_elements.py is an exact copy (a test keeps them equal).

Numbers run from 1, from top left to bottom right: the elements are taken from the top, a new row starts when a centre is more than
half an element below the first centre of the row, and each row is numbered from the left. The place of a number is the point of the
element farthest from its outline (so it is inside also a concave one). The height of an element is the average of the height map
over its surface; the part outside the contour, where there is no map, takes no part.
"""
import math
from dataclasses import dataclass, replace

try:
    from core.frame_paving import _centroid, _spans, flatten
except ImportError:                                  # the copy in the generator folder
    from f03_paving import _centroid, _spans, flatten

CHORDS = 8                      # of a curved piece of an outline
TRIED = 12                      # points a side of the grid that looks for the place of a number; refined twice
NUMBER_MM = 8                   # the largest font of a number on the drawing at true size
SMALLEST_MM = 2                 # the smallest font of a number moved below its cross
CROSS_MM = 4                    # each way of the drill cross of the drawing
UNDER_CROSS = 0.5               # between a cross and a number moved below it


@dataclass(frozen=True)
class Element:
    number: int
    pieces: tuple               # the outline, as a paving cell: two points for a straight piece, four for a cubic Bezier
    area: float
    centre: tuple
    label: tuple                # where the number goes
    room: float                 # the distance from there to the outline
    height: float | None = None # mm, once a height map has been applied
    row: int = 0                # of the numbering, from 0 (the rows of number_rows)


def _distance(point, edges, enough: float = -1.0) -> float:
    """The distance to the nearest edge; gives up (returns 0) as soon as it is known not to be more than `enough`."""
    x, y = point
    best = math.inf
    floor = enough * enough if enough > 0 else -1.0
    for ax, ay, dx, dy, length2 in edges:
        t = ((x - ax) * dx + (y - ay) * dy) / length2
        t = 0.0 if t < 0 else 1.0 if t > 1 else t
        ex, ey = x - ax - t * dx, y - ay - t * dy
        d = ex * ex + ey * ey
        if d < best:
            if d <= floor:
                return 0.0
            best = d
    return math.sqrt(best)


def _place(poly, centre) -> tuple:
    """(point, room): the point of the polygon farthest from its edges, near the centre when several are as good."""
    edges = [(a[0], a[1], b[0] - a[0], b[1] - a[1], (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2)
             for a, b in zip(poly, poly[1:] + poly[:1]) if a != b]
    xs, ys = zip(*poly)
    x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
    best = (-math.inf, centre, 0.0)
    for _ in range(3):
        dx, dy = (x1 - x0) / TRIED, (y1 - y0) / TRIED
        for row in range(TRIED):
            y = y0 + (row + 0.5) * dy
            spans = _spans(poly, y)
            for column in range(TRIED):
                x = x0 + (column + 0.5) * dx
                if any(a < x < b for a, b in spans):
                    away = 0.05 * math.dist((x, y), centre)
                    room = _distance((x, y), edges, best[0] + away)        # no need to measure one that cannot win
                    score = room - away
                    if score > best[0]:
                        best = (score, (x, y), room)
        x, y = best[1]
        x0, y0, x1, y1 = x - 1.5 * dx, y - 1.5 * dy, x + 1.5 * dx, y + 1.5 * dy
    return best[1], best[2]


def number_rows(cells) -> tuple:
    """The cells as numbered elements grouped in the rows of the numbering: a tuple of rows, each a tuple of elements from the
    left; the numbers run from 1 along the rows, from the top one."""
    found = []
    for cell in cells:
        poly = flatten(cell.pieces, CHORDS)
        found.append((cell, poly, _centroid(poly)))
    if not found:
        return ()
    areas = sorted(cell.area for cell, _, _ in found)
    half = 0.5 * math.sqrt(areas[len(areas) // 2])
    rows = []
    for item in sorted(found, key=lambda f: (f[2][1], f[2][0])):
        if not rows or item[2][1] - rows[-1][0][2][1] > half:
            rows.append([])
        rows[-1].append(item)
    out, count = [], 0
    for row in rows:
        made = []
        for cell, poly, centre in sorted(row, key=lambda f: f[2][0]):
            label, room = _place(poly, centre)
            count += 1
            made.append(Element(count, cell.pieces, cell.area, centre, label, room, None, len(out)))
        out.append(tuple(made))
    return tuple(out)


def number_elements(cells) -> tuple:
    """The cells as elements, numbered in reading order, without heights yet."""
    return tuple(e for row in number_rows(cells) for e in row)


def _average(element, m) -> float:
    poly = flatten(element.pieces, CHORDS)
    ys = [p[1] for p in poly]
    total, n = 0.0, 0
    first = max(math.ceil((min(ys) - m.y0) / m.step - 0.5), 0)
    last = min(math.floor((max(ys) - m.y0) / m.step - 0.5), m.rows - 1)
    for row in range(first, last + 1):
        for a, b in _spans(poly, m.y0 + (row + 0.5) * m.step):
            start = max(math.ceil((a - m.x0) / m.step - 0.5), 0)
            end = min(math.floor((b - m.x0) / m.step - 0.5), m.cols - 1)
            values = [v for v in m.values[row * m.cols + start:row * m.cols + end + 1] if v is not None] if end >= start else []
            total += sum(values)
            n += len(values)
    if n:
        return total / n
    cx, cy = element.centre                                    # smaller than the grid: the nearest point that has a height
    nearest = min((i for i, v in enumerate(m.values) if v is not None),
                  key=lambda i: (m.x0 + (i % m.cols + 0.5) * m.step - cx) ** 2 + (m.y0 + (i // m.cols + 0.5) * m.step - cy) ** 2)
    return m.values[nearest]


def give_heights(elements, height_map) -> tuple:
    """The elements with their heights from this map."""
    low, high = height_map.levels[0], height_map.levels[-1]
    return tuple(replace(e, height=min(max(_average(e, height_map), low), high)) for e in elements)


def text_size(label, room: float, largest: float) -> float:
    """The font size at which a number, or a number and its color letter, fits in a circle of radius `room` (a character about
    0.6 wide, 0.72 high)."""
    return min(largest, room / math.hypot(0.3 * len(str(label)), 0.36))


def _holds(poly, x0, y0, x1, y1) -> bool:
    """Whether the box lies in the polygon (looked at on points of its sides)."""
    for y in (y0, (y0 + y1) / 2, y1):
        spans = _spans(poly, y)
        if not all(any(a <= x <= b for a, b in spans) for x in (x0 + (x1 - x0) * i / 4 for i in range(5))):
            return False
    return True


def _beside(element, label, size: float, cross, largest: float) -> tuple:
    """(place, size) of a number: at its label point, or just below the cross when it would touch it, then as large as fits in
    the element (SMALLEST_MM at least, even when that overruns it)."""
    wide = 0.3 * len(str(label))                                 # half the width, for a font of 1
    half = CROSS_MM / 2
    x, y = element.label
    if abs(x - cross[0]) >= wide * size + half or abs(y - cross[1]) >= 0.36 * size + half:
        return element.label, size
    poly = flatten(element.pieces, CHORDS)
    top = cross[1] + half + UNDER_CROSS
    low, high = SMALLEST_MM, largest
    for _ in range(20):
        mid = (low + high) / 2
        if _holds(poly, cross[0] - wide * mid, top, cross[0] + wide * mid, top + 0.72 * mid):
            low = mid
        else:
            high = mid
    return (cross[0], top + 0.36 * low), low


def numbers_of(elements, largest: float = NUMBER_MM, letters: tuple = (), crosses: tuple = ()) -> tuple:
    """(text, place, font size) of every element, for the drawing: its number, followed by its color letter when `letters`
    (one per element, in their order) are given. `crosses` (one place per element) are kept clear of the numbers."""
    labels = ["%d %s" % (e.number, letters[i]) if letters else e.number for i, e in enumerate(elements)]
    out = tuple((label, e.label, text_size(label, e.room, largest)) for label, e in zip(labels, elements))
    if not crosses:
        return out
    return tuple((label, *_beside(e, label, size, cross, largest))
                 for (label, _, size), e, cross in zip(out, elements, crosses))
