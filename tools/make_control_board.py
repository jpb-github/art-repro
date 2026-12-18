"""Writes the control board (schematic and PCB) as EasyEDA Standard source files in docs/electronics/control-board/.

96 x 80 mm, two layers, all parts through-hole. Lengths in mm from the top left corner, seen from the front, y down.
GND is a copper pour on both layers (EasyEDA fills it); the 5 V power tracks are drawn by hand; the small signals are
found by the router below. The script checks the copper clearances and the connections before it writes anything.
"""
import heapq
import json
import math
from itertools import combinations
from pathlib import Path

import control_board_schematic
import make_led_board as lb
from make_led_board import BOTTOM, BOTTOM_SILK, MULTI, OUTLINE, TOP, TOP_SILK, gid, ln, px, py, text, track

OUT = lb.OUT.parent / "control-board"
W, H = 96.0, 80.0
CLEARANCE, ROUTE_CLEARANCE, STEP = 0.2, 0.25, 0.635
VIA, VIA_HOLE = 0.8, 0.4
CHANNELS = [17.78, 38.1, 58.42, 78.74]          # x of each output terminal's data pin
TERM_Y, FUSE_TOP, FUSE_BOTTOM, BUS_Y = 74.0, 42.0, 64.5, 39.5

lb.FONT.update({
    "0": [[(0, 0), (2, 0), (2, 4), (0, 4), (0, 0)]], "2": [[(0, 0), (2, 0), (2, 2), (0, 2), (0, 4), (2, 4)]],
    "3": [[(0, 0), (2, 0), (2, 4), (0, 4)], [(0, 2), (2, 2)]], "4": [[(0, 0), (0, 2), (2, 2)], [(2, 0), (2, 4)]],
    "6": [[(2, 0), (0, 0), (0, 4), (2, 4), (2, 2), (0, 2)]], "7": [[(0, 0), (2, 0), (1, 4)]],
    "8": [[(0, 0), (2, 0), (2, 4), (0, 4), (0, 0)], [(0, 2), (2, 2)]], "9": [[(2, 2), (0, 2), (0, 0), (2, 0), (2, 4), (0, 4)]],
    "A": [[(0, 4), (1, 0), (2, 4)], [(0.5, 2.5), (1.5, 2.5)]], "B": [[(0, 0), (2, 1), (0, 2), (2, 3), (0, 4), (0, 0)]],
    "E": [[(2, 0), (0, 0), (0, 4), (2, 4)], [(0, 2), (1.5, 2)]], "F": [[(2, 0), (0, 0), (0, 4)], [(0, 2), (1.5, 2)]],
    "H": [[(0, 0), (0, 4)], [(2, 0), (2, 4)], [(0, 2), (2, 2)]], "J": [[(2, 0), (2, 4), (0, 4), (0, 3)]],
    "M": [[(0, 4), (0, 0), (1, 2), (2, 0), (2, 4)]], "P": [[(0, 4), (0, 0), (2, 0), (2, 2), (0, 2)]],
    "R": [[(0, 4), (0, 0), (2, 0), (2, 2), (0, 2), (2, 4)]], "S": [[(2, 0), (0, 0), (0, 2), (2, 2), (2, 4), (0, 4)]],
    "W": [[(0, 0), (0.5, 4), (1, 2), (1.5, 4), (2, 0)]], "+": [[(0, 2), (2, 2)], [(1, 1), (1, 3)]], " ": [],
    "K": [[(0, 0), (0, 4)], [(2, 0), (0, 2), (2, 4)]], "L": [[(0, 0), (0, 4), (2, 4)]], "/": [[(0, 4), (2, 0)]],
})

# ---- parts: ref -> (package, value, [(number, name, x, y, pad, hole, net)]) ----------------------------------------------
PARTS = {}


def part(ref, package, value, pins):
    PARTS[ref] = (package, value, pins)


def two(ref, package, value, a, b, pad, hole):
    """A two-lead part; a and b are (name, x, y, net)."""
    part(ref, package, value, [(i + 1, p[0], p[1], p[2], pad, hole, p[3]) for i, p in enumerate((a, b))])


part("J1", "TERMINAL_2P_5.08", "5V IN", [(1, "5V", 6.35, 13.97, 2.8, 1.3, "5V"), (2, "GND", 6.35, 19.05, 2.8, 1.3, "GND")])
for n, cx in enumerate(CHANNELS, 1):
    part("J%d" % (n + 1), "TERMINAL_3P_5.08", "OUT %d" % n,
         [(1, "5V", cx - 5.08, TERM_Y, 2.5, 1.3, "VF%d" % n), (2, "D", cx, TERM_Y, 2.5, 1.3, "D%d" % n),
          (3, "GND", cx + 5.08, TERM_Y, 2.5, 1.3, "GND")])
    two("F%d" % n, "FUSE_5x20_P22.5", "T3.15A", ("1", cx - 5.08, FUSE_TOP, "5V"), ("2", cx - 5.08, FUSE_BOTTOM, "VF%d" % n),
        3.0, 1.3)
    two("R%d" % n, "R_AXIAL_P10.16", "330R", ("1", cx, 25.4, "Y%d" % n), ("2", cx, 35.56, "D%d" % n), 1.6, 0.8)
for n, (x, y) in enumerate([(43.18, 27.94), (43.18, 33.02), (63.5, 27.94), (63.5, 33.02)], 1):
    two("R%d" % (n + 4), "R_AXIAL_P10.16", "10K", ("1", x, y, "LED%d" % n), ("2", x + 10.16, y, "GND"), 1.6, 0.8)

# the 74AHCT125: pins 1 to 7 down the left, 8 to 14 up the right
U1_PINS = [("1OE", "GND"), ("1A", "LED1"), ("1Y", "Y1"), ("2OE", "GND"), ("2A", "LED2"), ("2Y", "Y2"), ("GND", "GND"),
           ("3Y", "Y3"), ("3A", "LED3"), ("3OE", "GND"), ("4Y", "Y4"), ("4A", "LED4"), ("4OE", "GND"), ("VCC", "5V")]
part("U1", "DIP-14", "74AHCT125",
     [(i + 1, name, 38.1 if i < 7 else 45.72, 7.62 + 2.54 * (i if i < 7 else 13 - i), 1.6, 0.8, net)
      for i, (name, net) in enumerate(U1_PINS)])
# the S3 board, USB up: the left row from the top, then the right row from the top
LEFT = ["TX", "RX", "IO1", "IO2", "IO3", "IO4", "IO5", "IO6", "IO7"]
RIGHT = ["5V", "GND", "3V3", "IO13", "IO12", "IO11", "IO10", "IO9", "IO8"]
S3_NETS = {"IO1": "LED1", "IO2": "LED2", "IO4": "LED3", "IO5": "LED4", "IO7": "MIC_SD", "IO8": "MIC_WS",
           "IO9": "MIC_SCK", "IO6": "BTN", "5V": "S3_5V", "3V3": "3V3", "GND": "GND"}
part("U2", "ESP32-S3_SuperMini", "ESP32-S3",
     [(i + 1, name, 58.42 if i < 9 else 73.66, 2.54 + 2.54 * (i % 9), 1.8, 1.0, S3_NETS.get(name, ""))
      for i, name in enumerate(LEFT + RIGHT)])
two("D1", "DO-41_P10.16", "1N5817", ("K", 78.74, 7.62, "S3_5V"), ("A", 88.9, 7.62, "5V"), 2.2, 1.1)
two("C1", "CP_D10_P5.08", "1000uF 16V", ("+", 15.24, 12.7, "5V"), ("-", 20.32, 12.7, "GND"), 2.0, 1.0)
two("C2", "C_DISC_P5.08", "100nF", ("1", 45.72, 3.81, "5V"), ("2", 50.8, 3.81, "GND"), 1.6, 0.8)

MIC_X, MIC_Y = 86.0, 22.0
MIC_PINS = [("SCK", "MIC_SCK"), ("WS", "MIC_WS"), ("L/R", "GND"), ("SD", "MIC_SD"), ("VDD", "3V3"), ("GND", "GND")]
part("MK1", "INMP441_ROUND_14", "INMP441",
     [(i + 1, name, MIC_X + 2.54 * (i % 3 - 1), MIC_Y + (-3.81 if i < 3 else 3.81), 1.7, 1.0, net)
      for i, (name, net) in enumerate(MIC_PINS)])

# the button, GPIO6 to ground (WLED "pushbutton"): a 6 mm switch on the board and, in parallel, a terminal for one on
# the frame; 10 k to 3.3 V and 100 nF against noise on a long wire
part("SW1", "SW_PUSH_6mm", "BUTTON",
     [(1, "1", 83.75, 37.75, 2.0, 1.1, "BTN"), (2, "1", 90.25, 37.75, 2.0, 1.1, "BTN"),
      (3, "2", 83.75, 42.25, 2.0, 1.1, "GND"), (4, "2", 90.25, 42.25, 2.0, 1.1, "GND")])
part("J6", "TERMINAL_2P_5.08", "BUTTON", [(1, "B", 84.46, 52.0, 2.5, 1.3, "BTN"), (2, "GND", 89.54, 52.0, 2.5, 1.3, "GND")])
two("R9", "R_AXIAL_P10.16", "10K", ("1", 81.92, 65.5, "3V3"), ("2", 92.08, 65.5, "BTN"), 1.6, 0.8)
two("C3", "C_DISC_P5.08", "100nF", ("1", 84.46, 60.5, "BTN"), ("2", 89.54, 60.5, "GND"), 1.6, 0.8)

HOLES = [(4.0, 4.0), (W - 4, 4.0), (4.0, H - 4), (W - 4, H - 4)]     # M3
FUSE_PEGS = [(cx - 5.08, (FUSE_TOP + FUSE_BOTTOM) / 2) for cx in CHANNELS]

# power and output tracks, drawn by hand: (layer, net, width, points)
TRACKS = [
    (TOP, "5V", 5.0, [(6.35, 13.97), (11.0, 13.97), (11.0, BUS_Y), (CHANNELS[-1] - 5.08, BUS_Y)]),
    (TOP, "5V", 2.0, [(11.0, 12.7), (15.24, 12.7)]),
]
for n, cx in enumerate(CHANNELS, 1):
    TRACKS.append((TOP, "5V", 3.0, [(cx - 5.08, BUS_Y), (cx - 5.08, FUSE_TOP)]))
    TRACKS.append((TOP, "VF%d" % n, 3.0, [(cx - 5.08, FUSE_BOTTOM), (cx - 5.08, TERM_Y)]))
    TRACKS.append((BOTTOM, "D%d" % n, 0.6, [(cx, 35.56), (cx, TERM_Y)]))
VIAS = []                                       # (x, y, net), filled by the router


# ---- geometry ----------------------------------------------------------------------------------------------------------

def shapes():
    """(layers, net, segment, radius, name) of all copper and holes."""
    both = {TOP, BOTTOM}
    out = []
    for ref, (_, _, pins) in PARTS.items():
        for num, name, x, y, d, _, net in pins:
            out.append((both, net or "%s.%d" % (ref, num), ((x, y), (x, y)), d / 2, "%s.%d" % (ref, num)))
    out += [(both, "hole", (p, p), 3.0, "mounting hole") for p in HOLES]     # room for the screw head
    out += [(both, "peg", (p, p), 1.35, "fuse peg") for p in FUSE_PEGS]
    out += [(both, net, ((x, y), (x, y)), VIA / 2, "via %s" % net) for x, y, net in VIAS]
    for layer, net, width, pts in TRACKS:
        out += [({layer}, net, (a, b), width / 2, "track %s %s-%s" % (net, a, b)) for a, b in zip(pts, pts[1:])]
    return out


# ---- router ------------------------------------------------------------------------------------------------------------
NX, NY = int(W / STEP), int(H / STEP)


def blocked(net, width):
    """The grid cells (i, j, layer) where a track of `net` and `width` cannot be."""
    cells = set()
    for layers, other, (a, b), r, _ in shapes():
        if other == net:
            continue
        reach = r + width / 2 + ROUTE_CLEARANCE
        for i in range(max(0, int((min(a[0], b[0]) - reach) / STEP)), min(NX, int((max(a[0], b[0]) + reach) / STEP) + 2)):
            for j in range(max(0, int((min(a[1], b[1]) - reach) / STEP)), min(NY, int((max(a[1], b[1]) + reach) / STEP) + 2)):
                if lb._point_segment((i * STEP, j * STEP), a, b) < reach - 1e-6:
                    cells.update((i, j, layer) for layer in layers)
    return cells


def route(net, width, pins):
    """Joins the pins (points) of a net, adding tracks and vias."""
    wall, via_wall = blocked(net, width), blocked(net, VIA)
    cell = lambda p: (round(p[0] / STEP), round(p[1] / STEP))
    reached = {cell(pins[0]) + (layer,) for layer in (TOP, BOTTOM)}
    for target in pins[1:]:
        goal = cell(target)
        queue = [(0.0, c) for c in reached]
        cost, back = {c: 0.0 for c in reached}, {}
        heapq.heapify(queue)
        while queue:
            d, here = heapq.heappop(queue)
            if here[:2] == goal:
                break
            if d > cost[here]:
                continue
            i, j, layer = here
            steps = [((i + a, j + b, layer), math.hypot(a, b) * (1.0 if layer == TOP else 1.3))
                     for a in (-1, 0, 1) for b in (-1, 0, 1) if a or b]
            other = BOTTOM if layer == TOP else TOP
            if (i, j, layer) not in via_wall and (i, j, other) not in via_wall:
                steps.append(((i, j, other), 8.0))
            for there, step in steps:
                if not (0 < there[0] < NX and 0 < there[1] < NY) or there in wall:
                    continue
                if d + step < cost.get(there, 1e18):
                    cost[there], back[there] = d + step, here
                    heapq.heappush(queue, (d + step, there))
        else:
            raise SystemExit("no route for %s to %s" % (net, target))
        path = [here]
        while path[-1] in back:
            path.append(back[path[-1]])
        path.reverse()
        reached.update(path)
        points, layer = [(path[0][0] * STEP, path[0][1] * STEP)], path[0][2]
        for k in range(1, len(path)):
            i, j, l = path[k]
            if l != layer:
                VIAS.append((points[-1][0], points[-1][1], net))
                if len(points) > 1:
                    TRACKS.append((layer, net, width, points))
                points, layer = [points[-1]], l
                continue
            p = (i * STEP, j * STEP)
            if len(points) > 1:                              # join straight runs
                a, b = points[-2], points[-1]
                if abs((b[0] - a[0]) * (p[1] - b[1]) - (b[1] - a[1]) * (p[0] - b[0])) < 1e-6:
                    points[-1] = p
                    continue
            points.append(p)
        if len(points) > 1:
            TRACKS.append((layer, net, width, points))


def pins_of(net):
    return [(x, y) for _, (_, _, pins) in PARTS.items() for *_, x, y, _, _, n in
            [(p[0], p[1], p[2], p[3], p[4], p[5], p[6]) for p in pins] if n == net]


def point(ref, number):
    p = PARTS[ref][2][number - 1]
    return p[2], p[3]


def autoroute():
    route("S3_5V", 1.0, [point("D1", 1), point("U2", 10)])
    for n in range(1, 5):
        route("LED%d" % n, 0.4, [point("U1", [2, 5, 9, 12][n - 1]), point("U2", [3, 4, 6, 7][n - 1]),
                                 point("R%d" % (n + 4), 1)])
    for n in range(1, 5):
        route("Y%d" % n, 0.4, [point("U1", [3, 6, 8, 11][n - 1]), point("R%d" % n, 1)])
    for net, s3, mic in (("MIC_SD", 9, 4), ("MIC_WS", 18, 2), ("MIC_SCK", 17, 1)):
        route(net, 0.4, [point("U2", s3), point("MK1", mic)])
    route("BTN", 0.4, [point("U2", 8), point("SW1", 1), point("SW1", 2), point("J6", 1), point("R9", 2),
                       point("C3", 1)])
    route("3V3", 0.6, [point("U2", 12), point("MK1", 5), point("R9", 1)])
    # the small 5 V loads: U1 with its capacitor, and the diode, from the input's capacitor
    route("5V", 0.8, [point("C1", 1), point("C2", 1), point("U1", 14), point("D1", 2)])


def check():
    all_ = shapes()
    parent = list(range(len(all_)))

    def find(i):
        while parent[i] != i:
            i = parent[i]
        return i

    worst = 99.0
    for (i, a), (j, b) in combinations(enumerate(all_), 2):
        if not a[0] & b[0]:
            continue
        gap = lb._segments(*a[2], *b[2]) - a[3] - b[3]
        if a[1] == b[1]:
            if gap <= 0:
                parent[find(i)] = find(j)
        elif not (a[1] in ("hole", "peg") and b[1] in ("hole", "peg")):
            worst = min(worst, gap)
            assert gap >= CLEARANCE, "%s and %s are %.3f mm apart" % (a[4], b[4], gap)
    for net in {s[1] for s in all_ if "." not in s[1]} - {"GND", "hole", "peg"}:
        roots = {find(i) for i, s in enumerate(all_) if s[1] == net}
        assert len(roots) == 1, "net %s is in %d pieces" % (net, len(roots))
    return worst


# ---- EasyEDA -----------------------------------------------------------------------------------------------------------

def line(layer, pts, width=0.15):
    return track(layer, "", width, pts)


def box(layer, x0, y0, x1, y1):
    return line(layer, [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)])


def outline_of(ref):
    pins = PARTS[ref][2]
    x, y = sum(p[2] for p in pins) / len(pins), sum(p[3] for p in pins) / len(pins)
    if ref == "J1":
        return [box(TOP_SILK, 1.35, 11.0, 11.0, 22.0)]
    if ref[0] == "J":
        return [box(TOP_SILK, x - 7.8, y - 5.0, x + 7.8, y + 5.0)]
    if ref[0] == "F":
        return [box(TOP_SILK, x - 4.8, y - 12.9, x + 4.8, y + 12.9)]
    if ref in ("R1", "R2", "R3", "R4"):
        return [box(TOP_SILK, x - 1.25, y - 3.2, x + 1.25, y + 3.2)]
    if ref[0] == "R":
        return [box(TOP_SILK, x - 3.2, y - 1.25, x + 3.2, y + 1.25)]
    if ref == "U1":
        return [box(TOP_SILK, 39.4, 6.4, 44.4, 24.1),
                line(TOP_SILK, [(41.1, 6.4), (41.1, 7.2), (42.7, 7.2), (42.7, 6.4)])]
    if ref == "U2":
        return [box(TOP_SILK, x - 9.0, 0.6, x + 9.0, 24.1), box(TOP_SILK, x - 4.5, 0.6, x + 4.5, 5.5)]
    if ref == "J6":
        return [box(TOP_SILK, x - 5.2, y - 5.0, x + 5.2, y + 5.0)]
    if ref == "SW1":
        ring = [(x + 1.75 * math.cos(a * math.pi / 12), y + 1.75 * math.sin(a * math.pi / 12)) for a in range(25)]
        return [box(TOP_SILK, x - 3.0, y - 3.0, x + 3.0, y + 3.0), line(TOP_SILK, ring)]
    if ref == "MK1":
        ring = [(x + 7.0 * math.cos(a * math.pi / 24), y + 7.0 * math.sin(a * math.pi / 24)) for a in range(49)]
        return [line(TOP_SILK, ring)]
    if ref == "D1":
        return [box(TOP_SILK, x - 2.6, y - 1.35, x + 2.6, y + 1.35), line(TOP_SILK, [(x - 1.8, y - 1.35), (x - 1.8, y + 1.35)], 0.4)]
    if ref == "C1":
        ring = [(x + 5.0 * math.cos(a * math.pi / 24), y + 5.0 * math.sin(a * math.pi / 24)) for a in range(49)]
        return [line(TOP_SILK, ring)]
    return [box(TOP_SILK, x - 1.4, y - 1.5, x + 1.4, y + 1.5)]


def footprint(ref):
    package, _, pins = PARTS[ref]
    x, y = sum(p[2] for p in pins) / len(pins), sum(p[3] for p in pins) / len(pins)
    head = "LIB~%s~%s~package`%s`~0~~%s~1~~~0~" % (px(x), py(y), package, gid())
    items = outline_of(ref) + [text(TOP_SILK, x, y, ref, 1.0, "P", False)]
    items += [lb.pad(n, px_, py_, d, h, net) for n, _, px_, py_, d, h, net in pins]
    if ref[0] == "F":
        peg = FUSE_PEGS[int(ref[1]) - 1]
        items.append("HOLE~%s~%s~%s~%s~0" % (px(peg[0]), py(peg[1]), ln(2.7 / 2), gid()))
    return "#@$".join([head] + items)


LABELS = [("J1", 13.6, 24.0, 1.0), ("5V", 3.5, 9.6, 1.2), ("GND", 4.0, 23.8, 1.2), ("+", 14.0, 6.0, 1.6),
          ("C1", 20.5, 19.5, 1.0), ("C2", 54.0, 1.8, 1.0), ("D1", 83.8, 10.5, 1.0), ("U1", 41.9, 25.5, 1.0),
          ("USB", 66.0, 7.0, 1.2), ("ESP S3", 66.0, 13.0, 1.2), ("AHCT", 41.9, 15.2, 0.8)]
LABELS += [("R%d" % n, cx + 3.2, 30.48, 1.0) for n, cx in enumerate(CHANNELS, 1)]
LABELS += [("R%d" % n, x, y - 2.3, 0.9) for n, (x, y) in enumerate([(48.26, 27.94), (48.26, 35.3), (68.58, 27.94),
                                                                    (68.58, 35.3)], 5)]
LABELS.append(("MIC", MIC_X, 31.0, 1.2))
LABELS += [("BUTTON", 87.0, 33.0, 1.0), ("B", 84.46, 48.2, 0.8), ("GND", 89.54, 48.2, 0.8), ("R9", 87.0, 63.2, 0.9),
           ("C3", 81.3, 60.5, 0.9)]
LABELS += [(name, MIC_X + 2.54 * (i % 3 - 1), MIC_Y + (-5.5 if i < 3 else 5.5), 0.8)
           for i, (name, _) in enumerate(MIC_PINS)]
for n, cx in enumerate(CHANNELS, 1):
    LABELS += [("F%d 3A" % n, cx + 2.6, 46.0, 1.0), ("OUT %d" % n, cx, 66.5, 1.4), ("5V", cx - 5.08, 68.0, 1.0),
               ("D", cx + 0.0, 68.0, 1.0), ("GND", cx + 5.2, 68.0, 1.0)]


def pcb():
    out = [line(OUTLINE, [(0, 0), (W, 0), (W, H), (0, H), (0, 0)], 0.1)]
    out += [track(layer, net, w, pts) for layer, net, w, pts in TRACKS]
    out += ["VIA~%s~%s~%s~%s~%s~%s~0" % (px(x), py(y), ln(VIA), net, ln(VIA_HOLE / 2), gid()) for x, y, net in VIAS]
    out += [footprint(ref) for ref in PARTS]
    out += ["HOLE~%s~%s~%s~%s~0" % (px(x), py(y), ln(3.2 / 2), gid()) for x, y in HOLES]
    out += [text(TOP_SILK, x, y, s, h) for s, x, y, h in LABELS]
    corners = " ".join("%s %s" % (px(x), py(y)) for x, y in [(0.5, 0.5), (W - 0.5, 0.5), (W - 0.5, H - 0.5), (0.5, H - 0.5)])
    for layer in (TOP, BOTTOM):
        out.append("COPPERAREA~1~%d~GND~%s~%s~solid~%s~spoke~none~~0~~2~1~1~0~yes" % (layer, corners, ln(0.3), gid()))
    doc = lb.pcb()                                       # the same layers and settings as the LED board
    doc["shape"] = out
    doc["BBox"] = {"x": float(px(0)), "y": float(py(0)), "width": float(ln(W)), "height": float(ln(H))}
    return doc


def ground_reach(step=0.127, neck=0.6):
    """Flood fill of the GND pour of both layers: True when every GND pin is joined through copper at least `neck` wide."""
    nx, ny = int(W / step) + 1, int(H / step) + 1
    walls = {TOP: bytearray(nx * ny), BOTTOM: bytearray(nx * ny)}
    for layers, net, (a, b), r, _ in shapes():
        if net == "GND":
            continue
        reach = (1.6 if net == "hole" else r) + 0.3 + neck / 2
        for i in range(max(0, int((min(a[0], b[0]) - reach) / step)), min(nx, int((max(a[0], b[0]) + reach) / step) + 2)):
            for j in range(max(0, int((min(a[1], b[1]) - reach) / step)), min(ny, int((max(a[1], b[1]) + reach) / step) + 2)):
                if lb._point_segment((i * step, j * step), a, b) < reach:
                    for layer in layers:
                        walls[layer][j * nx + i] = 1
    edge = int((0.5 + neck / 2) / step) + 1
    pins = {(round(x / step), round(y / step)) for x, y in pins_of("GND")}
    start = min(pins)
    seen = {start + (TOP,), start + (BOTTOM,)}
    todo = list(seen)
    while todo:
        i, j, layer = todo.pop()
        near = [(i + 1, j, layer), (i - 1, j, layer), (i, j + 1, layer), (i, j - 1, layer)]
        if (i, j) in pins:                              # a through-hole pin joins the two layers
            near.append((i, j, BOTTOM if layer == TOP else TOP))
        for i2, j2, l2 in near:
            if edge <= i2 < nx - edge and edge <= j2 < ny - edge and not walls[l2][j2 * nx + i2] and (i2, j2, l2) not in seen:
                seen.add((i2, j2, l2))
                todo.append((i2, j2, l2))
    return [(i * step, j * step) for i, j in pins if (i, j, TOP) not in seen and (i, j, BOTTOM) not in seen]


if __name__ == "__main__":
    autoroute()
    print("copper clearance: %.3f mm, %d tracks, %d vias" % (check(), len(TRACKS), len(VIAS)))
    cut_off = ground_reach()
    assert not cut_off, "GND pins the pour does not reach: %s" % cut_off
    print("GND reaches all %d of its pins" % len(pins_of("GND")))
    schematic, nets = control_board_schematic.draw(PARTS)
    print("schematic: its wires give the board's %d nets" % nets)
    OUT.mkdir(parents=True, exist_ok=True)
    for name, doc in (("control-board-schematic.json", schematic), ("control-board-pcb.json", pcb())):
        (OUT / name).write_text(json.dumps(doc, indent=1), encoding="utf-8")
        print(OUT / name)
