"""The transformation "Shaping" of the elements: what every element asks for, drawn from the shaping seed, and how wide it is at
every height. Standard library only; generators/FramedArt/skills/framed-art-generator/scripts/f13_shaping.py is an exact copy (a
test keeps them equal). Who gets which waist and top is decided by the generator (f14_waisting.py); f11_bend.py moves the solids.

Heights are shares of the height of the element, widths shares of the width of its foot: the cross-section is scaled about the
middle line. From the foot an S curve leads to the waist (the neck), a second one on to the top; above its height the element keeps
the width of its top. A waist at level 0 is the foot itself (the element only grows), at level 1 the top (it only narrows).
"""
import math
import random
import re
from dataclasses import dataclass

CHOICES = ("off", "on")
WAIST_MOST = 0.60               # the largest narrowing
TOP_LEAST, TOP_MOST = 0.50, 1.80
REPORT = "shapes: %d elements, %d with a smaller top, %d with a smaller waist"          # a line of a build
_REPORT = re.compile(r"^shapes: (\d+) elements, (\d+) with a smaller top, (\d+) with a smaller waist", re.MULTILINE)


def note_of(log: str) -> str:
    """What the app says after saving a shaped model: how many elements could not take the shape asked; "" when all did."""
    found = _REPORT.search(log)
    if not found:
        return ""
    elements, tops, waists = (int(v) for v in found.groups())
    parts = ["%d with a smaller %s" % (count, what) for count, what in ((tops, "top"), (waists, "waist")) if count]
    if not parts:
        return ""
    count, rest = parts[0].split(" ", 1)
    return ", ".join(["Shapes: %s of %d elements %s" % (count, elements, rest), *parts[1:]])


def asked(seed: int, number: int, level: float, waist: float, top: float, randomness: float) -> tuple:
    """(level, waist, top) of the element `number`, as shares, from the settings in %: each more or less up to the randomness
    share of it, within its limits. A level of 0 or 100 % stays what it is."""
    rng = random.Random("%d %d waist" % (seed, number))
    varied = [value / 100 * (1 + randomness / 100 * rng.uniform(-1, 1)) for value in (level, waist, top)]
    at = level / 100 if level in (0, 100) else min(max(varied[0], 0.0), 1.0)
    return at, min(max(varied[1], 0.0), WAIST_MOST), min(max(varied[2], TOP_LEAST), TOP_MOST)


@dataclass(frozen=True)
class Profile:
    level: float                # of the waist
    neck: float                 # the width there
    top: float                  # the width at the height of the element and above

    @property
    def plain(self) -> bool:
        """Whether the element keeps its width everywhere."""
        return abs(self.neck - 1) < 1e-9 and abs(self.top - 1) < 1e-9

    def phase(self, t: float) -> float:
        """How far along the two curves the height t is: 0 at the foot, 1 at the waist, 2 at the top."""
        t = min(max(t, 0.0), 1.0)
        if self.level > 0 and t <= self.level:
            return t / self.level
        return 1 + (t - self.level) / (1 - self.level) if self.level < 1 else 1.0

    def width(self, t: float) -> float:
        phase = self.phase(t)
        first, last, along = (1.0, self.neck, phase) if self.level > 0 and phase <= 1 else (self.neck, self.top, phase - 1)
        return first + (last - first) * (1 - math.cos(math.pi * along)) / 2


def profile(level: float, waist: float, top: float) -> Profile:
    """The profile of a waist at `level` that narrows by the share `waist`, and a top of width `top`; a top is never narrower
    than the waist, at level 0 the waist is the foot and at level 1 the top."""
    neck = 1.0 if level <= 0 else 1.0 - waist
    return Profile(level, neck, neck if level >= 1 else max(top, neck))
