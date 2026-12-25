"""The rules of the framed art: a wooden frame with mitred corners whose backing panel sits in a groove of the sides. Standard
library only; generators/FramedArt/skills/framed-art-generator/scripts/f01_rules.py is an exact copy (a test keeps them equal).

All lengths in mm. The frame is width x height seen from the front; every side is `border` thick and `depth` deep. The groove is
`groove` deep in the inner face of each side and as wide as the backing is thick; `rear_space` is left between the back edge of the
sides and the back face of the backing. The front view uses x to the right and y down from the top left corner of the frame.
"""
import math
from dataclasses import dataclass

PLAY = 0.5                 # between each edge of the backing and the bottom of the groove


class FrameError(ValueError):
    """An impossible frame; .param names the parameter at fault, .message says why."""

    def __init__(self, param: str, message: str):
        super().__init__("%s: %s" % (param, message))
        self.param = param
        self.message = message


@dataclass(frozen=True)
class Frame:
    width: float
    height: float
    border: float
    depth: float
    backing: float
    groove: float
    rear_space: float
    opening_w: float
    opening_h: float
    backing_w: float
    backing_h: float
    front_space: float          # in front of the backing, inside the frame
    backing_y: float            # depth of the front face of the backing (0 = front of the frame)


@dataclass(frozen=True)
class Shape:
    kind: str                   # "frame", "backing", "mitre", "cell", "curved_cell", "contour", "groove" or "edge"
    points: tuple               # (x, y) in mm; of the contour and a curved cell: the start, then three points per cubic Bezier
    closed: bool
    dashed: bool                # hidden behind the sides


def plan_frame(*, width: float, height: float, border: float, depth: float, backing: float, groove: float,
               rear_space: float) -> Frame:
    """The sizes of the frame and its backing; raises FrameError naming the parameter at fault."""
    for name, value in (("width", width), ("height", height), ("border", border), ("depth", depth), ("backing", backing),
                        ("groove", groove), ("rear_space", rear_space)):
        if not math.isfinite(value):
            raise FrameError(name, "must be a finite number")
    for name, value in (("width", width), ("height", height), ("border", border), ("depth", depth), ("backing", backing),
                        ("groove", groove)):
        if not value > 0:
            raise FrameError(name, "must be more than 0")
    if not rear_space >= 0:
        raise FrameError("rear_space", "must not be negative")
    opening_w, opening_h = round(width - 2 * border, 3), round(height - 2 * border, 3)
    if opening_w <= 0 or opening_h <= 0:
        raise FrameError("border", "no opening is left: twice the border (%g) must be less than the width and the height" % (2 * border))
    if groove >= border:
        raise FrameError("groove", "must be less than the border thickness (%g)" % border)
    if groove <= PLAY:
        raise FrameError("groove", "must be more than the play of the backing (%g)" % PLAY)
    front_space = round(depth - rear_space - backing, 3)
    if front_space <= 0:
        raise FrameError("rear_space", "with the backing (%g) it must be less than the depth (%g)" % (backing, depth))
    return Frame(width, height, border, depth, backing, groove, rear_space, opening_w, opening_h,
                 round(opening_w + 2 * (groove - PLAY), 3), round(opening_h + 2 * (groove - PLAY), 3), front_space, front_space)


def _rect(f: Frame, inset: float) -> tuple:
    x0, y0, x1, y1 = inset, inset, round(f.width - inset, 3), round(f.height - inset, 3)
    return ((x0, y0), (x1, y0), (x1, y1), (x0, y1))


def _curve(beziers) -> tuple:
    return (beziers[0][0], *(p for b in beziers for p in b[1:]))


def _cell(pieces) -> Shape:
    """The outline of a paving cell: its pieces are straight (two points) or all cubic Beziers (four)."""
    if len(pieces[0]) == 4:
        return Shape("curved_cell", _curve(pieces), True, False)
    return Shape("cell", tuple(p[0] for p in pieces), True, False)


def front_view(f: Frame, beziers: tuple | None = None, cells: tuple = ()) -> list[Shape]:
    """The frame seen from the front, in painting order: the outline, the backing seen in the opening, the mitres, the paving
    cells (each the tuple of its pieces) and the paving contour on the backing when they are given, then dashed the bottom of the
    groove and the edge of the backing, both hidden behind the sides."""
    outer, inner = _rect(f, 0), _rect(f, f.border)
    return [Shape("frame", outer, True, False),
            Shape("backing", inner, True, False),
            *(Shape("mitre", (a, b), False, False) for a, b in zip(outer, inner)),
            *(_cell(pieces) for pieces in cells),
            *([Shape("contour", _curve(beziers), True, False)] if beziers else []),
            Shape("groove", _rect(f, round(f.border - f.groove, 3)), True, True),
            Shape("edge", _rect(f, round(f.border - f.groove + PLAY, 3)), True, True)]


_SVG_STYLE = {"frame": ("#CFA877", "#1F2A30", 0.5), "backing": ("#DDC598", "#1F2A30", 0.5), "mitre": ("none", "#1F2A30", 0.5),
              "cell": ("none", "#1F2A30", 0.3), "curved_cell": ("none", "#1F2A30", 0.3),
              "contour": ("none", "#A5473D", 0.7), "groove": ("none", "#1F2A30", 0.25), "edge": ("none", "#8A5A2B", 0.25)}


# the finishes of the frame; light wood is the default, and its color the one of the sides in _SVG_STYLE
FRAME_COLORS = {"white": "#FFFFFF", "black": "#000000", "light wood": "#CFA877", "dark wood": "#6B4A2F"}
FRAME_DEFAULT = "light wood"
INK, PALE_INK = "#1F2A30", "#D8DCDE"            # lines on light and on dark surfaces
DARK_BELOW = 0.18                               # relative luminance of a surface that needs pale lines
LEAST_CONTRAST = 2.5                            # of the contour against a painted backing


def _luminance(color: str) -> float:
    r, g, b = (int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    r, g, b = (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in (r, g, b))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def front_styles(frame: str = FRAME_DEFAULT, backing: str = "") -> dict:
    """kind of shape -> (fill, line color, line width) of the front view with this frame finish and backing paint ("": wood).
    Lines that would not be seen on a dark surface turn pale; a contour too near the paint takes the color of the other lines."""
    styles = dict(_SVG_STYLE)

    def restyle(kind, fill=None, line=None):
        old = styles[kind]
        styles[kind] = (fill or old[0], line or old[1], old[2])

    restyle("frame", fill=FRAME_COLORS[frame])
    if _luminance(FRAME_COLORS[frame]) < DARK_BELOW:
        for kind in ("mitre", "groove", "edge"):
            restyle(kind, line=PALE_INK)
    if backing:
        restyle("backing", fill=backing)
        paint = _luminance(backing)
        line = PALE_INK if paint < DARK_BELOW else INK
        for kind in ("cell", "curved_cell"):
            restyle(kind, line=line)
        low, high = sorted((paint, _luminance(styles["contour"][1])))
        if (high + 0.05) / (low + 0.05) < LEAST_CONTRAST:
            restyle("contour", line=line)
    return styles


PAPER_WHITE, BLACK = "#FFFFFF", "#000000"        # the drawing that is saved
SVG_WIDTHS = {"backing": 0.5, "cell": 0.3, "curved_cell": 0.3, "contour": 0.7}      # mm; the shapes of the front view it keeps
SVG_MARGIN = 1.0                                # mm around the inside of the frame, so its outline is not cut
CROSS_MM, CROSS_LINE = 4, 0.3                   # mm: a drill cross of the drawing, each way, and its line


def svg_text(f: Frame, beziers: tuple | None = None, cells: tuple = (), numbers: tuple = (),
             crosses: tuple = ()) -> str:
    """The drawing as a black and white SVG at true size, without the sides of the frame: the outline of its inside (the visible
    opening), the paving cells, the contour, a cross at each place of `crosses` (where a LED hole is drilled), and numbers:
    (text, (x, y) of its middle, font size) written over them. Coordinates are those of the frame."""
    x = y = round(f.border - SVG_MARGIN, 3)
    w, h = round(f.opening_w + 2 * SVG_MARGIN, 3), round(f.opening_h + 2 * SVG_MARGIN, 3)
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<svg xmlns="http://www.w3.org/2000/svg" width="%gmm" height="%gmm" viewBox="%g %g %g %g">' % (w, h, x, y, w, h)]
    for s in front_view(f, beziers, cells):
        if s.kind not in SVG_WIDTHS:
            continue
        fill = PAPER_WHITE if s.kind == "backing" else "none"
        if s.kind == "backing":
            lines.append('  <polygon points="%s" fill="%s" stroke="%s" stroke-width="%g"/>' % (
                " ".join("%g,%g" % p for p in s.points), fill, BLACK, SVG_WIDTHS[s.kind]))
            continue
        points = ["%.4f,%.4f" % p for p in s.points]
        if s.kind == "cell":
            rest = "".join(" L " + p for p in points[1:])
        else:
            rest = "".join(" C %s %s %s" % tuple(points[i:i + 3]) for i in range(1, len(points), 3))
        lines.append('  <path d="M %s%s Z" fill="%s" stroke="%s" stroke-width="%g"/>' % (
            points[0], rest, fill, BLACK, SVG_WIDTHS[s.kind]))
    half = CROSS_MM / 2
    for cx, cy in crosses:
        for ends in ((cx - half, cy, cx + half, cy), (cx, cy - half, cx, cy + half)):
            lines.append('  <line x1="%.4f" y1="%.4f" x2="%.4f" y2="%.4f" stroke="%s" stroke-width="%g"/>' % (
                *ends, BLACK, CROSS_LINE))
    for label, (x, y), size in numbers:         # the characters are 0.72 of the font high: half of it below the middle
        lines.append('  <text x="%.4f" y="%.4f" font-family="Arial, sans-serif" font-size="%.4f" text-anchor="middle" '
                     'fill="%s">%s</text>' % (x, y + 0.36 * size, size, BLACK, label))
    lines.append("</svg>")
    return "\n".join(lines) + "\n"
