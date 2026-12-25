"""The wiring of the framed art: one 5 mm WS2812B LED at the middle of each element, on a single strand in reading-order snake,
power injection points, and the WLED map of the LEDs on a hollow matrix. Standard library only;
generators/FramedArt/skills/framed-art-generator/scripts/f20_wiring.py is an exact copy (a test keeps them equal).

The strand follows the rows of the numbering (core.elements.number_rows): the first row from left to right, the next one from
right to left, and so on. The LED index (from 0) is the place along the strand; on a reversed row it is not the element number.
Lengths in mm on the front view (x to the right, y down from the top left corner of the frame).
"""
import json
import math
from dataclasses import dataclass

try:
    from core.elements import CHORDS
    from core.frame_paving import _spans, flatten
except ImportError:                                  # the copy in the generator folder
    from f05_elements import CHORDS
    from f03_paving import _spans, flatten

LED_MA = 60                     # a WS2812B at full white
INJECT_DEFAULT, INJECT_MIN, INJECT_MAX = 50, 2, 500
LARGEST_CELL = 50.0             # of the automatic cell size of the map
SMALLEST_CELL = 0.5
CELL_MAX = 65536                # cells of the map (WLED's limit)


class WiringError(ValueError):
    """What cannot be wired; `name` is the parameter at fault."""

    def __init__(self, name: str, message: str):
        super().__init__("%s: %s" % (name, message))
        self.name = name


@dataclass(frozen=True)
class Led:
    index: int                  # along the strand, from 0
    number: int                 # of its element
    place: tuple                # x, y
    row: int                    # of the numbering, from 0


def _inside(point, poly) -> bool:
    x, y = point
    return any(a < x < b for a, b in _spans(poly, y))


def led_place(element) -> tuple:
    """The centroid of the element; its label point (the one farthest from the outline) when the centroid is not inside."""
    if _inside(element.centre, flatten(element.pieces, CHORDS)):
        return element.centre
    return element.label


def rows_of(elements) -> tuple:
    """The numbered elements grouped in the rows of the numbering (Element.row), each from the left."""
    rows = {}
    for e in elements:
        rows.setdefault(e.row, []).append(e)
    return tuple(tuple(sorted(rows[r], key=lambda e: e.number)) for r in sorted(rows))


def strand(rows) -> tuple:
    """The LEDs in order along the strand, from the rows of core.elements.number_rows."""
    out = []
    for r, row in enumerate(rows):
        for e in (row if r % 2 == 0 else reversed(row)):
            out.append(Led(len(out), e.number, led_place(e), r))
    return tuple(out)


def injections(leds, limit: int = INJECT_DEFAULT) -> tuple:
    """The LED indexes where power comes in: 0, then as far on as a row start allows within `limit` LEDs of the last one (inside
    a row when none is near enough), so that no run has more than `limit` LEDs."""
    if not INJECT_MIN <= limit <= INJECT_MAX:
        raise WiringError("wire_inject", "must be between %d and %d" % (INJECT_MIN, INJECT_MAX))
    n = len(leds)
    starts = [i for i in range(n) if i == 0 or leds[i].row != leds[i - 1].row]
    out = [0] if n else []
    while out and n - out[-1] > limit:
        last = out[-1]
        near = [i for i in starts if last < i <= last + limit]
        out.append(near[-1] if near else last + limit)
    return tuple(out)


def runs(points, count: int) -> tuple:
    """(first LED, number of LEDs) of the run fed by each injection point."""
    ends = list(points[1:]) + [count]
    return tuple((a, b - a) for a, b in zip(points, ends))


def amps(leds_in_run: int) -> float:
    return leds_in_run * LED_MA / 1000.0


def _nearest(places) -> list:
    return [min(math.dist(p, q) for j, q in enumerate(places) if j != i) for i, p in enumerate(places)]


def _cells(leds, x0, y0, cell) -> dict:
    taken = {}
    for led in leds:
        key = (int((led.place[0] - x0) // cell), int((led.place[1] - y0) // cell))
        if key in taken:
            return {}
        taken[key] = led.index
    return taken


def led_map(leds, opening, cell: float = 0.0) -> tuple:
    """(width, height, cell size, map) of the LEDs on a grid over the opening (x0, y0, x1, y1): each cell the index of its LED or
    -1, row by row from the top left. cell 0: the coarsest size (a multiple of 0.5, at most 50 mm) that puts no two LEDs in
    one cell."""
    x0, y0, x1, y1 = opening
    if cell < 0:
        raise WiringError("wire_cell", "must be 0 (automatic) or more")
    if cell > 0:
        size = float(cell)
        taken = _cells(leds, x0, y0, size)
        if not taken and leds:
            raise WiringError("wire_cell", "two LEDs fall in one cell of %g mm: give a smaller size" % size)
    else:
        size = LARGEST_CELL
        if len(leds) > 1:
            size = min(size, math.floor(sorted(_nearest([l.place for l in leds]))[len(leds) // 2] / 0.5) * 0.5)
        size = max(size, SMALLEST_CELL)
        taken = _cells(leds, x0, y0, size)
        while not taken and leds:
            if size <= SMALLEST_CELL:
                raise WiringError("wire_cell", "LEDs are too near to tell apart on a grid of %g mm" % SMALLEST_CELL)
            size = max(size - 0.5, SMALLEST_CELL)
            taken = _cells(leds, x0, y0, size)
    width, height = max(1, math.ceil((x1 - x0) / size)), max(1, math.ceil((y1 - y0) / size))
    if width * height > CELL_MAX:
        raise WiringError("wire_cell", "the map would have %d cells (at most %d): give a larger size" % (width * height, CELL_MAX))
    grid = [-1] * (width * height)
    for (c, r), index in taken.items():
        grid[min(r, height - 1) * width + min(c, width - 1)] = index
    return width, height, size, grid


def ledmap_json(width: int, height: int, grid) -> str:
    """The file WLED reads as a ledmap."""
    return json.dumps({"width": width, "height": height, "map": list(grid)}, separators=(",", ":"))


# the drawing
CROSS = 4.0                     # mm, each way of the cross
BUS_OFFSET = 1.5                # of the power lines from the data line
LEGEND_ROOM = 22.0              # below the opening
MARGIN = 5.0
DATA, POWER, GROUND, CELL_FILL, CELL_LINE = "#1B9E3A", "#D62828", "#222222", "#EDEDED", "#8A8A8A"


def _line(a, b, color, width, dash="") -> str:
    return '  <line x1="%.3f" y1="%.3f" x2="%.3f" y2="%.3f" stroke="%s" stroke-width="%g"%s/>' % (
        a[0], a[1], b[0], b[1], color, width, ' stroke-dasharray="%s"' % dash if dash else "")


def _text(x, y, size, text, color="#000000", anchor="start", weight="") -> str:
    return '  <text x="%.3f" y="%.3f" font-family="Arial, sans-serif" font-size="%g" text-anchor="%s" fill="%s"%s>%s</text>' % (
        x, y, size, anchor, color, ' font-weight="bold"' if weight else "", text)


def svg_wiring(opening, cells, leds, points) -> str:
    """The wiring as an SVG at true size: the opening (x0, y0, x1, y1), the elements (each the pieces of its outline) in grey, a
    cross at each LED with "element number . LED index", the data line (green), the power line (red) and the ground line
    (dashed) beside it, a square at each injection point with its run, and a legend below."""
    x0, y0, x1, y1 = opening
    x, y = x0 - MARGIN, y0 - MARGIN
    w, h = round(x1 - x0 + 2 * MARGIN, 3), round(y1 - y0 + 2 * MARGIN + LEGEND_ROOM, 3)
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<svg xmlns="http://www.w3.org/2000/svg" width="%gmm" height="%gmm" viewBox="%g %g %g %g">' % (w, h, x, y, w, h),
           '  <rect x="%g" y="%g" width="%g" height="%g" fill="#FFFFFF" stroke="%s" stroke-width="0.5"/>' % (
               x0, y0, x1 - x0, y1 - y0, "#000000")]
    for pieces in cells:
        poly = flatten(pieces, CHORDS)
        out.append('  <polygon points="%s" fill="%s" stroke="%s" stroke-width="0.3"/>' % (
            " ".join("%.3f,%.3f" % p for p in poly), CELL_FILL, CELL_LINE))
    for a, b in zip(leds, leds[1:]):
        (ax, ay), (bx, by) = a.place, b.place
        length = math.dist(a.place, b.place) or 1.0
        nx, ny = -(by - ay) / length * BUS_OFFSET, (bx - ax) / length * BUS_OFFSET
        out.append(_line((ax + nx, ay + ny), (bx + nx, by + ny), POWER, 0.4))
        out.append(_line((ax - nx, ay - ny), (bx - nx, by - ny), GROUND, 0.4, "1.2 0.8"))
        out.append(_line(a.place, b.place, DATA, 0.5))
    half = CROSS / 2
    for led in leds:
        px, py = led.place
        out.append(_line((px - half, py), (px + half, py), "#000000", 0.3))
        out.append(_line((px, py - half), (px, py + half), "#000000", 0.3))
        out.append(_text(px + half + 0.5, py + 3 * half / 2, 2.2, "%d · LED %d" % (led.number, led.index)))
    for k, (first, count) in enumerate(runs(points, len(leds)), 1):
        px, py = leds[first].place
        out.append('  <rect x="%.3f" y="%.3f" width="3.4" height="3.4" fill="%s" stroke="#000000" stroke-width="0.3"/>' % (
            px - 1.7, py - 1.7, POWER))
        out.append(_text(px - half, py - half - 0.8, 2.4, "+5V %d: %d LEDs, up to %.1f A" % (k, count, amps(count)), POWER, "start", "b"))
    ly = y1 + MARGIN + 3
    out.append(_line((x0, ly), (x0 + 10, ly), DATA, 0.5))
    out.append(_text(x0 + 12, ly + 1, 3, "data (first LED 0, snake in reading order)"))
    out.append(_line((x0, ly + 5), (x0 + 10, ly + 5), POWER, 0.4))
    out.append(_text(x0 + 12, ly + 6, 3, "power 5 V"))
    out.append(_line((x0, ly + 10), (x0 + 10, ly + 10), GROUND, 0.4, "1.2 0.8"))
    out.append(_text(x0 + 12, ly + 11, 3, "ground"))
    out.append('  <rect x="%.3f" y="%.3f" width="3.4" height="3.4" fill="%s" stroke="#000000" stroke-width="0.3"/>' % (
        x0 + 3.3, ly + 13.3, POWER))
    out.append(_text(x0 + 12, ly + 16, 3, "power injection (%d LEDs at most per feed, %d mA a LED); cross: place of the 5 mm LED"
                     % (max((n for _, n in runs(points, len(leds))), default=0), LED_MA)))
    out.append("</svg>")
    return "\n".join(out) + "\n"
