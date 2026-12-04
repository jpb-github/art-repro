"""Who curves how much: every element gets its arc, from the outside ones inwards, so that no element runs into another or into a
side of the frame. Generator only (numpy, which CadQuery brings); the arc itself and what each element asks for are f09_curves.py.

Everything is in the coordinates the solids are built in: x as in the front view, y upwards (the y of the view negated), z the
height from the front of the backing. While the curves are decided an element is the prism of its outline up to its highest point.
"""
import math
from dataclasses import dataclass

import numpy as np

from f03_paving import flatten
from f09_curves import Arc, arc_of, asked, share_of

SLACK = 0.1                       # mm: an overlap that is not counted
ALONG = 1.0                       # mm between the points of a side, along the outline
UP = 1.5                          # mm between the levels of a side
OVER = 2.0                        # mm between the points of the top
TURNS = tuple(((k + 1) // 2) * (1 if k % 2 else -1) * 15 for k in range(24))       # degrees from the asked way, nearest first
SHARES = (1.0, 0.75, 0.5, 0.25, 0.1)                                              # of the asked curve, tried in this order


@dataclass(frozen=True)
class Body:
    number: int
    axis: tuple                   # of its middle line, on the backing
    outline: tuple                # a polygon, from the axis
    height: float                 # the length of the arc its middle line becomes
    top: float                    # its highest point


@dataclass(frozen=True)
class Choice:
    arc: Arc | None
    note: str                     # "", "less" (a smaller curve than asked) or "straight" (none, though one was asked)


def body_of(element, top: float) -> Body:
    """The body of a paving element (f05_elements) whose finished shape reaches `top`."""
    x, y = element.centre[0], -element.centre[1]
    outline = tuple((px - x, -py - y) for px, py in flatten(element.pieces, 8))
    return Body(element.number, (x, y), outline, element.height, max(top, element.height))


def opening_of(frame) -> tuple:
    """(x0, x1, y0, y1): the inside of the sides of the frame."""
    return frame.border, frame.width - frame.border, -(frame.height - frame.border), -frame.border


def wishes_of(bodies, seed: int, amount: float, randomness: float) -> list:
    """(share, angle) that every body asks for; outwards is from the middle of the paving."""
    mx = sum(b.axis[0] for b in bodies) / max(len(bodies), 1)
    my = sum(b.axis[1] for b in bodies) / max(len(bodies), 1)
    return [asked(seed, b.number, amount, randomness, math.atan2(b.axis[1] - my, b.axis[0] - mx)) for b in bodies]


def _inside(outline: np.ndarray, points: np.ndarray) -> np.ndarray:
    """How deep each point (x, y) is inside the polygon; negative outside."""
    p = points[:, None, :]
    d = np.roll(outline, -1, axis=0) - outline
    length = np.maximum((d * d).sum(1), 1e-18)
    t = np.clip(((p - outline) * d).sum(2) / length, 0.0, 1.0)
    away = np.sqrt(((p - outline - t[:, :, None] * d) ** 2).sum(2)).min(1)
    x, y = p[:, :, 0], p[:, :, 1]
    crosses = (outline[:, 1] > y) != (outline[:, 1] + d[:, 1] > y)
    at = outline[:, 0] + (y - outline[:, 1]) * d[:, 0] / np.where(d[:, 1] == 0, 1.0, d[:, 1])
    return np.where((crosses & (x < at)).sum(1) % 2 == 1, away, -away)


def _skin(body: Body, under: tuple = ()) -> np.ndarray:
    """Points on the sides and the top of the straight body, from its axis. under: more rows of the sides, this far below the
    top."""
    outline = np.array(body.outline)
    ring = []
    for a, b in zip(outline, np.roll(outline, -1, axis=0)):
        n = max(1, math.ceil(math.dist(a, b) / ALONG))
        ring.append(a + (b - a) * (np.arange(n) / n)[:, None])
    ring = np.concatenate(ring)
    levels = np.linspace(0, body.top, max(4, math.ceil(body.top / UP)) + 1)[1:]
    levels = np.concatenate((levels, [body.top - u for u in under if u < body.top]))
    sides = np.concatenate([np.column_stack((ring, np.full(len(ring), z))) for z in levels])
    (x0, y0), (x1, y1) = outline.min(0), outline.max(0)
    gx, gy = np.meshgrid(np.arange(x0 + OVER / 2, x1, OVER), np.arange(y0 + OVER / 2, y1, OVER))
    grid = np.column_stack((gx.ravel(), gy.ravel()))
    if len(grid):
        grid = grid[_inside(outline, grid) > 0]
    return np.concatenate((sides, np.column_stack((grid, np.full(len(grid), body.top)))))


class _Placed:
    """A body with the arc, and the profile (f13_shaping.py), it has for now."""

    def __init__(self, body: Body, under: tuple = ()):
        self.body = body
        self.outline = np.array(body.outline)
        self.skin = _skin(body, under)
        self.set(None)

    def widths(self, z: np.ndarray) -> np.ndarray:
        """The width of the profile at these heights, as a share of the foot's."""
        top = max(self.body.top, self.body.height, 1e-9)
        levels = np.linspace(0, top, 801)
        if self._widths is None:
            self._widths = np.array([self.profile.width(h / max(self.body.height, 1e-9)) for h in levels])
        return np.interp(z, levels, self._widths)

    def set(self, arc, profile=None):
        self.arc = arc
        self.profile = None if profile is None or profile.plain else profile
        self._widths = None
        points = self.skin
        if self.profile is not None:
            points = points * np.column_stack((self.widths(points[:, 2]),) * 2 + (np.ones(len(points)),))
        if arc is not None:
            along = points[:, 0] * arc.ux + points[:, 1] * arc.uy
            across = points[:, 1] * arc.ux - points[:, 0] * arc.uy
            turn, out = points[:, 2] / arc.radius, arc.radius - along
            along, z = arc.radius - out * np.cos(turn), out * np.sin(turn)
            points = np.column_stack((along * arc.ux - across * arc.uy, along * arc.uy + across * arc.ux, z))
        self.cloud = points + (self.body.axis[0], self.body.axis[1], 0.0)
        self.low, self.high = self.cloud.min(0), self.cloud.max(0)

    def holds(self, points: np.ndarray) -> bool:
        """Whether any of the points (of the model) is more than SLACK inside this element."""
        near = np.all((points > self.low + SLACK) & (points < self.high - SLACK), axis=1)
        if not near.any():
            return False
        p = points[near] - (self.body.axis[0], self.body.axis[1], 0.0)
        if self.arc is not None:
            arc = self.arc
            along = p[:, 0] * arc.ux + p[:, 1] * arc.uy
            across = p[:, 1] * arc.ux - p[:, 0] * arc.uy
            out = arc.radius - along
            along, z = arc.radius - np.hypot(out, p[:, 2]), arc.radius * np.arctan2(p[:, 2], out)
            p = np.column_stack((along * arc.ux - across * arc.uy, along * arc.uy + across * arc.ux, z))
        deep = (p[:, 2] > SLACK) & (p[:, 2] < self.body.top - SLACK)
        if not deep.any():
            return False
        p = p[deep]
        wide = np.ones(len(p)) if self.profile is None else self.widths(p[:, 2])
        return bool((_inside(self.outline, p[:, :2] / wide[:, None]) * wide > SLACK).any())


def _in_frame(cloud: np.ndarray, opening, side_depth: float) -> bool:
    """Whether a point is inside a side of the frame (above the front of the sides an element may overhang them)."""
    x0, x1, y0, y1 = opening
    low = cloud[cloud[:, 2] < side_depth]
    return bool(((low[:, 0] < x0 - SLACK) | (low[:, 0] > x1 + SLACK) | (low[:, 1] < y0 - SLACK) | (low[:, 1] > y1 + SLACK)).any())


def decide(bodies, wishes, opening, side_depth: float, banned=frozenset()) -> list:
    """The Choice of every body. The outside ones are served first; those not yet served count as straight. A body takes the
    asked way at the asked curve, else other ways, nearest first, else less curve, else none. `banned`: (number, arc) that must
    not be taken (its solid could not be made)."""
    if not bodies:
        return []
    mx = sum(b.axis[0] for b in bodies) / len(bodies)
    my = sum(b.axis[1] for b in bodies) / len(bodies)
    placed = [_Placed(b) for b in bodies]
    found = [Choice(None, "")] * len(bodies)
    for i in sorted(range(len(bodies)), key=lambda k: (-math.dist(bodies[k].axis, (mx, my)), bodies[k].number)):
        body, (share, angle), me = bodies[i], wishes[i], placed[i]
        if share <= 0 or body.height < 0.01:
            continue
        found[i] = Choice(None, "straight")
        reach = max(math.hypot(*p) for p in body.outline) + body.top
        others = [o for o in placed if o is not me and o.body.top > SLACK
                  and math.dist(o.body.axis, body.axis) < reach + max(math.hypot(*p) for p in o.body.outline) + o.body.top]
        for part, turn in ((part, turn) for part in SHARES for turn in TURNS):
            arc, _ = arc_of(share * part, angle + math.radians(turn), body.height, body.outline)
            if arc is None or (body.number, arc) in banned:
                continue
            me.set(arc)
            if not (_in_frame(me.cloud, opening, side_depth) or any(o.holds(me.cloud) or me.holds(o.cloud) for o in others)):
                found[i] = Choice(arc, "less" if share_of(arc, body.height) < share - 1e-3 else "")
                break
            me.set(None)
    return found
