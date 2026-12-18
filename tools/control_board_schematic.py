"""The schematic of the control board: drawn with wires, the signals running from left to right.

Power along the top, the microphone left of the ESP32-S3, then the level shifter, then one row per output: series
resistor, fuse and terminal. Ground is shown by ground symbols. draw() checks that the wires join exactly the pins that
share a net on the board (make_control_board.PARTS). Units are EasyEDA's, x to the right, y down.
"""
import json
from collections import defaultdict

import make_led_board as lb
from make_led_board import gid

ROWS = [320, 430, 540, 650]                     # the four outputs
RAIL = 120                                      # the 5 V rail
BUS = 1040                                      # the 5 V bus that feeds the fuses
RED, WIRE, BLUE, BLACK = "#880000", "#008800", "#0000FF", "#000000"


class Sheet:
    def __init__(self, parts):
        self.parts, self.shapes, self.segments = parts, [], []
        self.pins, self.grounds, self.open = {}, [], []          # (ref, number) -> point

    # -- drawing primitives ----------------------------------------------------------------------------------------------
    def words(self, x, y, s, size=9, colour="#000080", anchor="start"):
        return "T~L~%d~%d~0~%s~Arial~%dpt~~~~comment~%s~1~%s~%s~0~" % (x, y, colour, size, s, anchor, gid())

    def stroke(self, *points):
        return "PL~%s~%s~1~0~none~%s~0" % (" ".join("%s %s" % p for p in points), RED, gid())

    def pin(self, ref, number, x, y, side, name=""):
        """A pin whose free end (where a wire joins) is (x, y); side: where it sticks out of the body."""
        self.pins[ref, number] = (x, y)
        path, rot = {"left": ("h 20", 180), "right": ("h -20", 0), "top": ("v 20", 270), "bottom": ("v -20", 90)}[side]
        dx, dy = {"left": (25, 4), "right": (-25, 4), "top": (3, 30), "bottom": (3, -24)}[side]
        anchor = "end" if side == "right" else "start"
        nx, ny = {"left": (17, -3), "right": (-17, -3), "top": (-4, 14), "bottom": (-4, -8)}[side]
        show = 1 if name else 0
        return ("P~show~0~%d~%d~%d~%d~%s~0^^%d~%d^^M %d %d %s~%s^^%d~%d~%d~0~%s~%s~~~%s^^1~%d~%d~0~%d~%s~~~%s^^"
                "0~%d~%d^^0~M %d %d L %d %d" % (
                    number, x, y, rot, gid(), x, y, x, y, path, RED, show, x + dx, y + dy, name, anchor, BLACK,
                    x + nx, y + ny, number, "end" if side in ("left", "top", "bottom") else "start", BLACK,
                    x, y, x, y, x, y))

    def part(self, ref, x, y, items, tx, ty):
        """One component: its drawing and pins; its name and value are written at (tx, ty)."""
        package, value, _ = self.parts[ref]
        head = "LIB~%d~%d~package`%s`pre`%s?`~0~0~%s~~0~yes~yes" % (x, y, package, ref.rstrip("0123456789"), gid())
        texts = ["T~P~%d~%d~0~#000080~Arial~9pt~~~~comment~%s~1~start~%s~0~" % (tx, ty, ref, gid()),
                 "T~N~%d~%d~0~#000080~Arial~8pt~~~~comment~%s~1~start~%s~0~" % (tx, ty + 12, value, gid())]
        self.shapes.append("#@$".join([head] + texts + items))

    def button(self, ref, x, y):
        """A push switch with four legs: 1 and 2 are one contact (right), 3 and 4 the other (left)."""
        items = [self.pin(ref, 1, x + 60, y, "right"), self.pin(ref, 2, x + 60, y + 25, "right"),
                 self.pin(ref, 3, x - 20, y, "left"), self.pin(ref, 4, x - 20, y + 25, "left"),
                 self.stroke((x, y), (x + 12, y)), self.stroke((x + 28, y), (x + 40, y)),
                 self.stroke((x + 40, y), (x + 40, y + 25)), self.stroke((x, y), (x, y + 25)),
                 self.stroke((x + 10, y - 9), (x + 30, y - 9)), self.stroke((x + 20, y - 9), (x + 20, y - 16))]
        self.part(ref, x, y, items, x, y + 40)

    def block(self, ref, x0, y0, x1, y1, pins, tx=None, ty=None):
        """A box; pins: (number, side, position along that side)."""
        names = {p[0]: p[1] for p in self.parts[ref][2]}
        items = ["R~%d~%d~~~%d~%d~#A00000~1~0~none~%s~0~" % (x0, y0, x1 - x0, y1 - y0, gid())]
        for number, side, at in pins:
            x, y = {"left": (x0 - 20, at), "right": (x1 + 20, at), "top": (at, y0 - 20), "bottom": (at, y1 + 20)}[side]
            items.append(self.pin(ref, number, x, y, side, names[number]))
        self.part(ref, x0, y0, items, x0 if tx is None else tx, y0 - 22 if ty is None else ty)

    def two(self, ref, kind, x, y, upright=False):
        """A two-pin part: pin 1 at (x, y), pin 2 60 to the right, or 60 below when upright."""
        def at(u, v):                                   # u along the part, v across it
            return (x + v, y + u) if upright else (x + u, y + v)

        a, b = ("top", "bottom") if upright else ("left", "right")
        first, second = (1, 2)
        if kind == "diode":                             # drawn anode first: pin 2 is the anode
            first, second = (2, 1)
        items = [self.pin(ref, first, *at(0, 0), a), self.pin(ref, second, *at(60, 0), b)]
        if kind == "resistor":
            items.append(self.stroke(at(20, 0), at(20, -7), at(40, -7), at(40, 7), at(20, 7), at(20, 0)))
        elif kind == "fuse":
            items.append(self.stroke(at(20, 0), at(20, -7), at(40, -7), at(40, 7), at(20, 7), at(20, 0), at(40, 0)))
        elif kind == "diode":
            items += [self.stroke(at(20, -9), at(20, 9), at(38, 0), at(20, -9)), self.stroke(at(38, -9), at(38, 9))]
        else:                                           # a capacitor; "polar" has a + beside pin 1
            items += [self.stroke(at(20, 0), at(26, 0)), self.stroke(at(26, -10), at(26, 10)),
                      self.stroke(at(34, -10), at(34, 10)), self.stroke(at(34, 0), at(40, 0))]
            if kind == "polar":
                items += [self.stroke(at(18, -12), at(18, -6)), self.stroke(at(15, -9), at(21, -9))]
        tx, ty = (x + 14, y + 26) if upright else (x + 18, y - 22)
        self.part(ref, x, y, items, tx, ty)

    def wire(self, *points):
        self.segments += list(zip(points, points[1:]))

    def ground(self, x, y):
        self.grounds.append((x, y))
        bars = "^^".join("PL~%d %d %d %d~#000000~1~0~none~%s~0" % (x - w, y + h, x + w, y + h, gid())
                         for w, h in ((9, 10), (6, 13), (3, 16)))
        self.shapes.append("F~part_netLabel_gnD~%d~%d~0~%s~~0^^%d~%d^^GND~#000000~%d~%d~0~middle~0~Arial~8pt~0^^"
                           "PL~%d %d %d %d~#000000~1~0~none~%s~0^^%s" % (x, y, gid(), x, y, x, y + 28, x, y, x, y + 10,
                                                                          gid(), bars))

    def label(self, x, y, name):
        """Names the wire at (x, y)."""
        self.shapes.append("N~%d~%d~0~%s~%s~%s~start~%d~%d~Arial~8pt~0" % (x, y, BLUE, name, gid(), x + 2, y - 3))

    def nothing(self, ref, number):
        x, y = self.pins[ref, number]
        self.open.append((ref, number))
        self.shapes.append("O~%d~%d~%s~M%d,%d L%d,%d M%d,%d L%d,%d~#33cc33~0" % (
            x, y, gid(), x - 4, y - 4, x + 4, y + 4, x + 4, y - 4, x - 4, y + 4))

    # -- wires -----------------------------------------------------------------------------------------------------------
    def finish(self):
        """Cuts the wires where another one ends on them, marks the junctions and checks the nets."""
        ends = {p for s in self.segments for p in s} | set(self.pins.values()) | set(self.grounds)
        pieces = []
        for (ax, ay), (bx, by) in self.segments:
            assert ax == bx or ay == by, "wire not straight: %s" % (((ax, ay), (bx, by)),)
            inside = [(x, y) for x, y in ends
                      if min(ax, bx) <= x <= max(ax, bx) and min(ay, by) <= y <= max(ay, by)]
            inside.sort(key=lambda p: abs(p[0] - ax) + abs(p[1] - ay))
            pieces += list(zip(inside, inside[1:]))
        degree = defaultdict(int)
        parent = {}

        def find(p):
            while parent.setdefault(p, p) != p:
                p = parent[p]
            return p

        for a, b in pieces:
            parent[find(a)] = find(b)
            degree[a] += 1
            degree[b] += 1
            self.shapes.append("W~%d %d %d %d~%s~1~0~none~%s~0" % (a + b + (WIRE, gid())))
        for p in list(self.pins.values()) + self.grounds:
            degree[p] += 1
        self.shapes += ["J~%d~%d~2.5~#CC0000~%s~0" % (p + (gid(),)) for p, n in degree.items() if n > 2]
        for p in self.grounds[1:]:
            parent[find(p)] = find(self.grounds[0])

        drawn, wanted = defaultdict(set), defaultdict(set)
        for ref, (_, _, pins) in self.parts.items():
            for number, *_, net in pins:
                assert (ref, number) in self.pins, "%s.%d is not drawn" % (ref, number)
                drawn[find(self.pins[ref, number])].add((ref, number))
                wanted[net or (ref, number)].add((ref, number))
        a, b = {frozenset(s) for s in drawn.values()}, {frozenset(s) for s in wanted.values()}
        assert a == b, "nets differ: drawn only %s; missing %s" % ([sorted(s) for s in a - b], [sorted(s) for s in b - a])
        for net, group in wanted.items():
            if isinstance(net, tuple):
                assert net in self.open, "%s has no no-connect flag" % (net,)
        return len(wanted)


def draw(parts):
    """The schematic document and the number of its nets."""
    s = Sheet(parts)
    numbers = {(ref, name): number for ref, (_, _, pins) in parts.items() for number, name, *_ in pins}
    for x, y, title in [(100, 60, "Power input"), (60, 225, "Microphone"), (318, 225, "Controller, WLED"),
                        (556, 225, "Level shifter, 3.3 V to 5 V"), (1100, 225, "Fused outputs")]:
        s.shapes.append(s.words(x, y, title, 12, BLACK))

    # power
    s.block("J1", 100, 100, 160, 180, [(1, "right", RAIL), (2, "right", 160)])
    s.wire((180, RAIL), (BUS, RAIL))
    s.label(190, RAIL, "5V")
    s.wire((180, 160), (220, 160))
    s.ground(220, 160)
    s.two("C1", "polar", 300, 130, upright=True)
    s.wire((300, RAIL), (300, 130))
    s.ground(300, 190)
    s.two("D1", "diode", 460, 140, upright=True)
    s.wire((460, RAIL), (460, 140))

    # the S3: LEDs on the right, the microphone on the left
    mic = {"VDD": 300, "SD": 340, "WS": 380, "SCK": 420, "GND": 460, "L/R": 490}
    s.block("MK1", 80, 270, 180, 520, [(numbers["MK1", n], "right", y) for n, y in mic.items()], ty=250)
    left = [("3V3", 300), ("IO7", 340), ("IO8", 380), ("IO9", 420)]
    unused = ["TX", "RX", "IO3", "IO10", "IO11", "IO12", "IO13"]
    pins = [(numbers["U2", n], "left", y) for n, y in left]
    pins += [(numbers["U2", n], "left", 460 + 20 * i) for i, n in enumerate(unused)]
    pins += [(numbers["U2", n], "right", y) for n, y in zip(("IO1", "IO2", "IO4", "IO5"), ROWS)]
    pins += [(numbers["U2", "5V"], "top", 460), (numbers["U2", "GND"], "bottom", 460)]
    pins.append((numbers["U2", "IO6"], "left", 640))
    s.block("U2", 400, 270, 520, 700, pins, tx=532, ty=250)
    for n in unused:
        s.nothing("U2", numbers["U2", n])
    s.wire((460, 200), (460, 250))
    s.label(460, 218, "S3_5V")
    s.ground(460, 720)
    for (io, y), (pin, name) in zip(left, [("VDD", "3V3"), ("SD", "MIC_SD"), ("WS", "MIC_WS"), ("SCK", "MIC_SCK")]):
        s.wire((200, y), (380, y))
        s.label(250, y, name)
    s.wire((200, mic["GND"]), (240, mic["GND"]), (240, mic["L/R"]), (200, mic["L/R"]))
    s.wire((240, mic["L/R"]), (240, 510))
    s.ground(240, 510)

    # the button: the switch on the board and the terminal for one on the frame, side by side on GPIO6
    s.shapes.append(s.words(60, 765, "Button (GPIO6, pressed = ground)", 12, BLACK))
    s.block("J6", 80, 565, 140, 620, [(1, "right", 580), (2, "right", 605)])
    s.button("SW1", 100, 640)
    s.wire((160, 640), (380, 640))
    s.label(335, 640, "BTN")
    s.wire((160, 580), (230, 580), (230, 640))
    s.wire((160, 605), (190, 605))
    s.ground(190, 605)
    s.wire((160, 665), (200, 665), (200, 640))
    s.wire((80, 640), (80, 690))
    s.ground(80, 690)
    s.two("C3", "cap", 260, 660, upright=True)
    s.wire((260, 640), (260, 660))
    s.ground(260, 720)
    s.two("R9", "resistor", 320, 560, upright=True)
    s.wire((320, 620), (320, 640))
    s.wire((320, 560), (320, 300))

    # the level shifter
    pins = [(n, "left", y) for n, y in zip((2, 5, 9, 12), ROWS)]
    pins += [(n, "right", y) for n, y in zip((3, 6, 8, 11), ROWS)]
    pins += [(14, "top", 760)] + [(n, "bottom", 720 + 30 * i) for i, n in enumerate((1, 4, 10, 13, 7))]
    s.block("U1", 700, 270, 860, 700, pins, tx=780, ty=250)
    s.wire((760, RAIL), (760, 250))
    for x in (720, 750, 780, 810, 840):
        s.wire((x, 720), (x, 740))
    s.wire((720, 740), (840, 740))
    s.ground(780, 740)
    s.two("C2", "cap", 880, 140, upright=True)
    s.wire((880, RAIL), (880, 140))
    s.ground(880, 200)

    # one row per output
    for n, y in enumerate(ROWS, 1):
        s.wire((540, y), (680, y))                       # S3 to shifter, with its pull-down
        s.label(545, y, "LED%d" % n)
        s.two("R%d" % (n + 4), "resistor", 620, y + 10, upright=True)
        s.wire((620, y), (620, y + 10))
        s.ground(620, y + 70)
        s.two("R%d" % n, "resistor", 940, y)
        s.wire((880, y), (940, y))
        s.label(890, y, "Y%d" % n)
        s.wire((1000, y), (1260, y))
        s.label(1190, y, "D%d" % n)
        s.two("F%d" % n, "fuse", 1090, y - 40)
        s.wire((BUS, y - 40), (1090, y - 40))
        s.wire((1150, y - 40), (1260, y - 40))
        s.label(1190, y - 40, "VF%d" % n)
        s.block("J%d" % (n + 1), 1280, y - 55, 1350, y + 45,
                [(1, "left", y - 40), (2, "left", y), (3, "left", y + 30)], tx=1360, ty=y - 20)
        s.wire((1260, y + 30), (1180, y + 30))
        s.ground(1180, y + 30)
    s.wire((BUS, RAIL), (BUS, ROWS[-1] - 40))

    nets = s.finish()
    doc = lb.schematic()
    doc["shape"] = s.shapes
    doc["canvas"] = "CA~1500~900~#FFFFFF~yes~#CCCCCC~5~1500~900~line~5~pixel~5~0~0"
    doc["BBox"] = {"x": 40, "y": 40, "width": 1400, "height": 760}
    return json.loads(json.dumps(doc)), nets
