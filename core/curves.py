"""The transformation "Curving" of the elements: what every element asks for, drawn from the curve seed, and the arc it is bent
round. Standard library only; generators/FramedArt/skills/framed-art-generator/scripts/f09_curves.py is an exact copy (a test
keeps them equal). Who gets which curve is decided by the generator (f10_bending.py), which also bends the solids (f11_bend.py).

The coordinates of an arc are those of a standing element, from its middle line: x and y across, z the height from the backing.
The base stays; the middle line becomes a circular arc as long as the element was high, curving towards (ux, uy).
"""
import math
import random
import re
from dataclasses import dataclass

CHOICES = ("off", "on")
MOST = 60                       # %: the largest curve, how far the end of the middle line goes sideways in its length
FOLD = 1.25                     # the radius of an arc is at least this times the reach of the element towards its inside
REPORT = "curves: %d elements, %d curved less, %d left straight"                       # a line of a build
_REPORT = re.compile(r"^curves: (\d+) elements, (\d+) curved less, (\d+) left straight", re.MULTILINE)


def note_of(log: str) -> str:
    """What the app says after saving a curved model: how many elements could not curve as asked; "" when all did."""
    found = _REPORT.search(log)
    if not found:
        return ""
    elements, less, straight = (int(v) for v in found.groups())
    if less:
        return "Curves: %d of %d elements curved less%s" % (less, elements, ", %d left straight" % straight if straight else "")
    return "Curves: %d of %d elements left straight" % (straight, elements) if straight else ""


def asked(seed: int, number: int, amount: float, randomness: float, outward: float) -> tuple:
    """(share, angle) of the element `number`: the share of its height that the end of its middle line goes sideways (amount %,
    more or less up to the randomness share of it, at most MOST %), and the direction: outward, turned either way by up to 1.8
    degrees for each point of randomness."""
    rng = random.Random("%d %d curve" % (seed, number))
    share = amount * (1 + randomness / 100 * rng.uniform(-1, 1))
    turn = math.radians(1.8 * randomness) * rng.uniform(-1, 1)
    return min(max(share, 0.0), MOST) / 100, outward + turn


def angle_of(share: float) -> float:
    """The angle of an arc whose end is `share` of its length to the side (share below 0.72, which the largest arc reaches)."""
    low, high = 0.0, 2.33
    for _ in range(60):
        middle = (low + high) / 2
        if middle and (1 - math.cos(middle)) / middle < share:
            low = middle
        else:
            high = middle
    return (low + high) / 2


@dataclass(frozen=True)
class Arc:
    ux: float
    uy: float
    radius: float

    def bend(self, x: float, y: float, z: float) -> tuple:
        """Where a point of the standing element goes."""
        along, across = x * self.ux + y * self.uy, y * self.ux - x * self.uy
        turn, out = z / self.radius, self.radius - along
        along, z = self.radius - out * math.cos(turn), out * math.sin(turn)
        return along * self.ux - across * self.uy, along * self.uy + across * self.ux, z

    def back(self, x: float, y: float, z: float) -> tuple:
        """The point of the standing element that goes there."""
        along, across = x * self.ux + y * self.uy, y * self.ux - x * self.uy
        out = self.radius - along
        along, z = self.radius - math.hypot(out, z), self.radius * math.atan2(z, out)
        return along * self.ux - across * self.uy, along * self.uy + across * self.ux, z


def arc_of(share: float, angle: float, height: float, outline) -> tuple:
    """(arc, held back): the arc of an element of this height and outline (points from its middle line) curving that share towards
    the angle; held back when its radius had to be larger so that the element does not fold. No arc when there is nothing to
    bend."""
    if share <= 0 or height <= 0:
        return None, False
    ux, uy = math.cos(angle), math.sin(angle)
    radius = height / angle_of(share)
    least = FOLD * max(x * ux + y * uy for x, y in outline)
    return Arc(ux, uy, max(radius, least)), least > radius + 1e-9


def share_of(arc: Arc, height: float) -> float:
    """The share of the height that the end of the middle line goes sideways."""
    return arc.radius * (1 - math.cos(height / arc.radius)) / height
