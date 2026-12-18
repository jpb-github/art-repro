"""Writes the LED breakout board (schematic and PCB) as EasyEDA Standard source files in docs/electronics/led-board/.

15 x 15 mm, two copper layers: the LED on the front (top layer), the 100 nF capacitor and the wires (solder pads) on the back.
PCB lengths here are in mm from the board centre, seen from the front, y down. The script checks the copper clearances
before it writes anything.
"""
import json
import math
from itertools import combinations
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "docs" / "electronics" / "led-board"
TOP, BOTTOM, TOP_SILK, BOTTOM_SILK, OUTLINE, MULTI = 1, 2, 3, 4, 10, 11
HALF = 7.5                                  # of the board
CLEARANCE, EDGE = 0.2, 0.25                 # asked here; JLCPCB's limits are lower
OX, OY = 4000.0, 3000.0

# through-hole: part, pad number, x, y, pad diameter, hole diameter, net
PADS = [
    ("D1", 1, 1.905, 0.0, 1.3, 0.8, "DOUT"),
    ("D1", 2, 0.635, -1.0, 1.3, 0.8, "5V"),
    ("D1", 3, -0.635, 1.0, 1.3, 0.8, "GND"),
    ("D1", 4, -1.905, 0.0, 1.3, 0.8, "DIN"),
    ("C1", 1, 2.54, 4.2, 1.6, 0.8, "5V"),
    ("C1", 2, -2.54, 4.2, 1.6, 0.8, "GND"),
]
# solder pads for the wires, on the back: part, pad number, x, y, width, height, net
WIRE_PADS = [
    ("J1", 1, -5.7, -4.6, 2.8, 2.4, "5V"),
    ("J1", 2, -5.7, 0.0, 2.8, 2.0, "DIN"),
    ("J1", 3, -5.7, 4.6, 2.8, 2.4, "GND"),
    ("J2", 1, 5.7, -4.6, 2.8, 2.4, "5V"),
    ("J2", 2, 5.7, 0.0, 2.8, 2.0, "DOUT"),
    ("J2", 3, 5.7, 4.6, 2.8, 2.4, "GND"),
]
# a small via at the inner end of each wire pad (it anchors the pad; for DIN it reaches the top track), and two that take
# the current of this board's own LED and capacitor from the 5V rail to the top. No via is in the path to the next board.
VIAS = [(x + (0.8 if x < 0 else -0.8), y, net) for _, _, x, y, _, _, net in WIRE_PADS]
VIAS += [(0.635, -4.6, "5V"), (3.7, -4.6, "5V")]
VIA, VIA_HOLE = 0.65, 0.35
# layer, net, width, points. The two rails carry the whole strip's current to the boards after this one.
TRACKS = [
    (BOTTOM, "5V", 2.4, [(-5.7, -4.6), (5.7, -4.6)]),
    (BOTTOM, "GND", 2.0, [(-5.7, 4.6), (-4.4, 6.22), (4.4, 6.22), (5.7, 4.6)]),
    (BOTTOM, "GND", 1.2, [(-2.54, 4.2), (-2.54, 6.22)]),
    (BOTTOM, "DOUT", 0.5, [(1.905, 0.0), (5.7, 0.0)]),
    (TOP, "DIN", 0.5, [(-4.9, 0.0), (-1.905, 0.0)]),
    (TOP, "5V", 1.0, [(0.635, -1.0), (0.635, -4.6)]),
    (TOP, "5V", 1.0, [(3.7, -4.6), (3.7, 3.04), (2.54, 4.2)]),
    (TOP, "GND", 1.0, [(-0.635, 1.0), (-0.635, 2.3), (-2.54, 4.2)]),
]


# ---- checks -------------------------------------------------------------------------------------------------------------

def _point_segment(p, a, b):
    ax, ay, dx, dy = a[0], a[1], b[0] - a[0], b[1] - a[1]
    t = max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / (dx * dx + dy * dy or 1.0)))
    return math.dist(p, (ax + t * dx, ay + t * dy))


def _segments(a, b, c, d):
    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    if side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0:
        return 0.0
    return min(_point_segment(a, c, d), _point_segment(b, c, d), _point_segment(c, a, b), _point_segment(d, a, b))


def check():
    """Clearance between copper of different nets, copper to board edge, and every net in one piece."""
    shapes = []                                     # layers, net, segment, radius, name
    for part, n, x, y, d, _, net in PADS:
        shapes.append(({TOP, BOTTOM}, net, ((x, y), (x, y)), d / 2, "%s.%d" % (part, n)))
    for part, n, x, y, w, h, net in WIRE_PADS:       # a rectangle as a stack of thin bars
        for k in range(round((h - 0.2) / 0.1) + 1):
            bar = ((x - w / 2 + 0.1, y - h / 2 + 0.1 + 0.1 * k), (x + w / 2 - 0.1, y - h / 2 + 0.1 + 0.1 * k))
            shapes.append(({BOTTOM}, net, bar, 0.1, "%s.%d" % (part, n)))
    for x, y, net in VIAS:
        shapes.append(({TOP, BOTTOM}, net, ((x, y), (x, y)), VIA / 2, "via %s" % net))
    for layer, net, width, pts in TRACKS:
        for a, b in zip(pts, pts[1:]):
            shapes.append(({layer}, net, (a, b), width / 2, "track %s %s-%s" % (net, a, b)))
    parent = list(range(len(shapes)))

    def find(i):
        while parent[i] != i:
            i = parent[i]
        return i

    worst = 99.0
    for (i, a), (j, b) in combinations(enumerate(shapes), 2):
        if not a[0] & b[0]:
            continue
        gap = _segments(*a[2], *b[2]) - a[3] - b[3]
        if a[1] == b[1]:
            if gap <= 0:
                parent[find(i)] = find(j)
        else:
            worst = min(worst, gap)
            assert gap >= CLEARANCE, "%s and %s are %.3f mm apart" % (a[4], b[4], gap)
    for s in shapes:
        for x, y in s[2]:
            assert HALF - max(abs(x), abs(y)) - s[3] >= EDGE, "%s is too near the edge" % s[4]
    for net in {s[1] for s in shapes}:
        roots = {find(i) for i, s in enumerate(shapes) if s[1] == net}
        assert len(roots) == 1, "net %s is in %d pieces" % (net, len(roots))
    return worst


# ---- EasyEDA ------------------------------------------------------------------------------------------------------------

_ids = iter(range(1, 10000))


def gid():
    return "gge%d" % next(_ids)


def num(v):
    return ("%.4f" % v).rstrip("0").rstrip(".")


def px(x):
    return num(OX + x / 0.254)                      # one unit is 10 mil


def py(y):
    return num(OY + y / 0.254)


def ln(v):
    return num(v / 0.254)


def track(layer, net, width, pts):
    return "TRACK~%s~%d~%s~%s~%s~0" % (ln(width), layer, net, " ".join("%s %s" % (px(x), py(y)) for x, y in pts), gid())


def pad(n, x, y, d, hole, net):
    return "PAD~ELLIPSE~%s~%s~%s~%s~%d~%s~%d~%s~~0~%s~0~~Y~0" % (px(x), py(y), ln(d), ln(d), MULTI, net, n, ln(hole / 2), gid())


def wire_pad(n, x, y, w, h, net):
    corners = [(x - w / 2, y - h / 2), (x + w / 2, y - h / 2), (x + w / 2, y + h / 2), (x - w / 2, y + h / 2)]
    return "PAD~RECT~%s~%s~%s~%s~%d~%s~%d~0~%s~0~%s~0~~N~0" % (
        px(x), py(y), ln(w), ln(h), BOTTOM, net, n, " ".join("%s %s" % (px(a), py(b)) for a, b in corners), gid())


def via(x, y, net):
    return "VIA~%s~%s~%s~%s~%s~%s~0" % (px(x), py(y), ln(VIA), net, ln(VIA_HOLE / 2), gid())


# stroke font on a 2 x 4 grid, y down
FONT = {
    "5": [[(2, 0), (0, 0), (0, 2), (2, 2), (2, 4), (0, 4)]],
    "V": [[(0, 0), (1, 4), (2, 0)]],
    "D": [[(0, 0), (1, 0), (2, 1), (2, 3), (1, 4), (0, 4), (0, 0)]],
    "I": [[(1, 0), (1, 4)], [(0, 0), (2, 0)], [(0, 4), (2, 4)]],
    "N": [[(0, 4), (0, 0), (2, 4), (2, 0)]],
    "O": [[(0, 0), (2, 0), (2, 4), (0, 4), (0, 0)]],
    "U": [[(0, 0), (0, 4), (2, 4), (2, 0)]],
    "T": [[(0, 0), (2, 0)], [(1, 0), (1, 4)]],
    "G": [[(2, 0), (0, 0), (0, 4), (2, 4), (2, 2), (1, 2)]],
    "C": [[(2, 0), (0, 0), (0, 4), (2, 4)]],
    "1": [[(0, 1), (1, 0), (1, 4)]],
}


def text(layer, x, y, s, height=1.0, kind="L", show=True):
    """Centred on (x, y); mirrored on the back so it reads from there."""
    unit = height / 4
    mirror = -1 if layer == BOTTOM_SILK else 1
    width = (3 * len(s) - 1) * unit
    path = []
    for i, ch in enumerate(s):
        for stroke in FONT[ch]:
            pts = [(x + mirror * (-width / 2 + (3 * i + gx) * unit), y - height / 2 + gy * unit) for gx, gy in stroke]
            path.append("M " + " L ".join("%s %s" % (px(a), py(b)) for a, b in pts))
    return "TEXT~%s~%s~%s~%s~0~%d~%d~~%s~%s~%s~%s~%s~~0" % (
        kind, px(x - mirror * width / 2), py(y + height / 2), ln(0.15), 1 if mirror < 0 else 0, layer, ln(height), s,
        " ".join(path), "" if show else "none", gid())


def footprint(part, package, shapes):
    pads = [pad(n, x, y, d, h, net) for p, n, x, y, d, h, net in PADS if p == part]
    pads += [wire_pad(n, x, y, w, h, net) for p, n, x, y, w, h, net in WIRE_PADS if p == part]
    xs = [x for p, n, x, *_ in PADS + WIRE_PADS if p == part]
    ys = [y for p, n, x, y, *_ in PADS + WIRE_PADS if p == part]
    head = "LIB~%s~%s~package`%s`~0~~%s~1~~~0~" % (px(sum(xs) / len(xs)), py(sum(ys) / len(ys)), package, gid())
    return "#@$".join([head] + shapes + pads)


def pcb():
    shapes = [track(OUTLINE, "", 0.1, [(-HALF, -HALF), (HALF, -HALF), (HALF, HALF), (-HALF, HALF), (-HALF, -HALF)])]
    shapes += [track(layer, net, w, pts) for layer, net, w, pts in TRACKS]
    shapes += [via(x, y, net) for x, y, net in VIAS]
    # LED outline: the 5.8 mm flange with its flat towards DOUT (the right)
    flat = math.degrees(math.acos(2.55 / 2.9))
    ring = [(2.9 * math.cos(math.radians(a)), 2.9 * math.sin(math.radians(a)))
            for a in [flat + i * (360 - 2 * flat) / 48 for i in range(49)]]
    shapes.append(footprint("D1", "LED_WS2812D-F5", [track(TOP_SILK, "", 0.15, ring + ring[:1]),
                                                    text(TOP_SILK, 0, -6.4, "D1", 0.8, "P", False)]))
    box = [(-1.55, 2.8), (1.55, 2.8), (1.55, 5.6), (-1.55, 5.6), (-1.55, 2.8)]   # between the pads, on the back
    shapes.append(footprint("C1", "C_DISC_P5.08", [track(BOTTOM_SILK, "", 0.15, box),
                                                  text(BOTTOM_SILK, 0, 4.2, "C1", 1.0, "P")]))
    shapes.append(footprint("J1", "WIRE_PADS_3", [text(TOP_SILK, -5.8, -6.4, "D1", 0.8, "P", False)]))
    shapes.append(footprint("J2", "WIRE_PADS_3", [text(TOP_SILK, 5.8, -6.4, "D1", 0.8, "P", False)]))
    for side in (TOP_SILK, BOTTOM_SILK):
        for sign, data in ((-1, "DIN"), (1, "DOUT")):
            shapes.append(text(side, sign * 5.7, -2.7, "5V", 0.9))
            shapes.append(text(side, sign * 5.6, -1.6 if len(data) == 3 else -1.6, data, 0.8))
            shapes.append(text(side, sign * 5.7, 2.5, "GND", 0.8))
    return {
        "head": {"docType": "3", "editorVersion": "6.5.0", "newgId": True, "c_para": {}, "hasIdFlag": True,
                 "x": str(int(OX)), "y": str(int(OY))},
        "canvas": "CA~1000~1000~#000000~yes~#FFFFFF~3.937~1000~1000~line~0.3937~mm~1~45~visible~0.3937~%d~%d~0~yes" % (OX, OY),
        "shape": shapes,
        "layers": ["1~TopLayer~#FF0000~true~true~true~", "2~BottomLayer~#0000FF~true~false~true~",
                   "3~TopSilkLayer~#FFCC00~true~false~true~", "4~BottomSilkLayer~#66CC33~true~false~true~",
                   "5~TopPasteMaskLayer~#808080~true~false~true~", "6~BottomPasteMaskLayer~#800000~true~false~true~",
                   "7~TopSolderMaskLayer~#800080~true~false~true~0.3", "8~BottomSolderMaskLayer~#AA00FF~true~false~true~0.3",
                   "9~Ratlines~#6464FF~true~false~true~", "10~BoardOutLine~#FF00FF~true~false~true~",
                   "11~Multi-Layer~#C0C0C0~true~false~true~", "12~Document~#FFFFFF~true~false~true~"],
        "objects": ["All~true~false", "Component~true~true", "Track~true~true", "Pad~true~true", "Text~true~true"],
        "BBox": {"x": float(px(-HALF)), "y": float(py(-HALF)), "width": float(ln(2 * HALF)), "height": float(ln(2 * HALF))},
        "preference": {"hideFootprints": "", "hideNets": ""},
        "DRCRULE": {"Default": {"trackWidth": float(ln(0.25)), "clearance": float(ln(CLEARANCE)),
                                "viaHoleDiameter": 2.4, "viaHoleD": 1.2}},
        "netColors": {},
    }


def symbol(ref, value, package, x, y, box, pins):
    """box: (x, y, width, height); pins: (number, name, dot x, dot y, "left" or "right", net). Pins are 20 long."""
    out = ["LIB~%d~%d~package`%s`pre`%s?`~0~0~%s~~0~yes~yes" % (x, y, package, ref[0], gid()),
           "T~P~%d~%d~0~#000080~Arial~9pt~~~~comment~%s~1~start~%s~0~" % (box[0], box[1] - 18, ref, gid()),
           "T~N~%d~%d~0~#000080~Arial~8pt~~~~comment~%s~1~start~%s~0~" % (box[0], box[1] - 6, value, gid()),
           "R~%d~%d~~~%d~%d~#A00000~1~0~none~%s~0~" % (box + (gid(),))]
    wires = []
    for n, name, px_, py_, side, net in pins:
        d = 1 if side == "left" else -1                 # towards the body
        out.append("P~show~0~%d~%d~%d~%d~%s~0^^%d~%d^^M %d %d h %d~#880000^^1~%d~%d~0~%s~%s~~~#000000^^"
                   "1~%d~%d~0~%d~%s~~~#000000^^0~%d~%d^^0~M %d %d L %d %d" % (
                       n, px_, py_, 180 if side == "left" else 0, gid(), px_, py_, px_, py_, 20 * d,
                       px_ + 25 * d, py_ + 4, name, "start" if d > 0 else "end",
                       px_ + 15 * d, py_ - 3, n, "end" if d > 0 else "start", px_ + 17 * d, py_,
                       px_, py_, px_, py_))
        if not net:                                  # a no-connect flag
            wires.append("O~%d~%d~%s~M%d,%d L%d,%d M%d,%d L%d,%d~#33cc33~0" % (
                px_, py_, gid(), px_ - 4, py_ - 4, px_ + 4, py_ + 4, px_ + 4, py_ - 4, px_ - 4, py_ + 4))
            continue
        end = px_ - 30 * d
        wires.append("W~%d %d %d %d~#008800~1~0~none~%s~0" % (px_, py_, end, py_, gid()))
        wires.append("N~%d~%d~0~#0000FF~%s~%s~%s~%d~%d~Arial~8pt~0" % (
            end, py_, net, gid(), "end" if d > 0 else "start", end - 3 * d, py_ - 3))
    return ["#@$".join(out)] + wires


def schematic():
    nets = {(p, n): net for p, n, *_, net in PADS + WIRE_PADS}
    shapes = []
    shapes += symbol("J1", "IN wires", "WIRE_PADS_3", 100, 200, (100, 180, 60, 80),
                     [(1, "5V", 180, 200, "right", nets["J1", 1]), (2, "DIN", 180, 220, "right", nets["J1", 2]),
                      (3, "GND", 180, 240, "right", nets["J1", 3])])
    shapes += symbol("D1", "WS2812D-F5", "LED_WS2812D-F5", 380, 200, (380, 180, 100, 80),
                     [(4, "DIN", 360, 220, "left", nets["D1", 4]), (2, "VDD", 360, 200, "left", nets["D1", 2]),
                      (3, "GND", 360, 240, "left", nets["D1", 3]), (1, "DOUT", 500, 220, "right", nets["D1", 1])])
    shapes += symbol("C1", "100nF", "C_DISC_P5.08", 700, 200, (720, 180, 60, 60),
                     [(1, "1", 700, 200, "left", nets["C1", 1]), (2, "2", 700, 220, "left", nets["C1", 2])])
    shapes += symbol("J2", "OUT wires", "WIRE_PADS_3", 940, 200, (940, 180, 60, 80),
                     [(1, "5V", 920, 200, "left", nets["J2", 1]), (2, "DOUT", 920, 220, "left", nets["J2", 2]),
                      (3, "GND", 920, 240, "left", nets["J2", 3])])
    return {
        "head": {"docType": "1", "editorVersion": "6.5.0", "newgId": True, "c_para": {}, "hasIdFlag": True},
        "canvas": "CA~1000~1000~#FFFFFF~yes~#CCCCCC~5~1000~1000~line~5~pixel~5~0~0",
        "shape": shapes,
        "BBox": {"x": 50, "y": 140, "width": 1000, "height": 130},
        "colors": {},
    }


if __name__ == "__main__":
    print("copper clearance: %.3f mm" % check())
    OUT.mkdir(parents=True, exist_ok=True)
    for name, doc in (("led-board-schematic.json", schematic()), ("led-board-pcb.json", pcb())):
        (OUT / name).write_text(json.dumps(doc, indent=1), encoding="utf-8")
        print(OUT / name)
