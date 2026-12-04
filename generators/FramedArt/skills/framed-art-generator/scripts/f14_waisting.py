"""Who gets which waist and top: every element gets its profile (f13_shaping.py) after the curves are decided, so that no element
runs into another or into a side of the frame. Generator only (numpy); the checks are those of f10_bending.py.

First every element gets its waist, with a top no wider than its foot: that only frees room, except for a concave element, which
gets less waist when it would run into something. Then the wider tops are handed out, the outside elements first, each the largest
top up to the asked one that fits.
"""
import math
from dataclasses import dataclass

from f10_bending import SLACK, _in_frame, _Placed
from f13_shaping import Profile, profile

WAIST_SHARES = (1.0, 0.75, 0.5, 0.25, 0.0)      # of the asked waist, tried in this order
HALVINGS = 6                                    # to find the largest top that fits
CLEAR = 1.1                                     # the radius of a curved element stays this times its widened reach inwards
NONE = Profile(0.5, 1.0, 1.0)
# more rows of side points this far (mm) below every top: two tops at nearly the same height cross in a sliver that the rows of
# the curving checks, further apart, can miss
UNDER = (0.25, 0.55, 0.95)


@dataclass(frozen=True)
class Shape:
    profile: Profile
    small_top: bool             # a narrower top than asked
    small_waist: bool           # less waist than asked


def _folds(me, wanted) -> bool:
    arc = me.arc
    if arc is None:
        return False
    reach = max(x * arc.ux + y * arc.uy for x, y in me.body.outline)
    return reach * max(wanted.neck, wanted.top, 1.0) > arc.radius / CLEAR and max(wanted.neck, wanted.top) > 1.0


def decide(bodies, arcs, wishes, opening, side_depth: float) -> list:
    """The Shape of every body. arcs: the arc each is curved round, or None; wishes: (level, waist, top) of each."""
    if not bodies:
        return []
    mx = sum(b.axis[0] for b in bodies) / len(bodies)
    my = sum(b.axis[1] for b in bodies) / len(bodies)
    order = sorted(range(len(bodies)), key=lambda k: (-math.dist(bodies[k].axis, (mx, my)), bodies[k].number))
    placed = []
    for body, arc in zip(bodies, arcs):
        one = _Placed(body, UNDER)
        one.set(arc)
        placed.append(one)
    reaches = [math.hypot(max(math.hypot(*p) for p in b.outline) * 2, b.top) + b.top for b in bodies]
    near = [[j for j, o in enumerate(bodies) if j != i and o.top > SLACK
             and math.dist(o.axis, b.axis) < reaches[i] + reaches[j]] for i, b in enumerate(bodies)]
    wanted = [profile(*wish) if body.height >= 0.01 else NONE for body, wish in zip(bodies, wishes)]
    chosen = [NONE] * len(bodies)

    def take(i, candidate) -> bool:
        """Gives element i this profile when it fits among the others as they are now."""
        me = placed[i]
        if _folds(me, candidate):
            return False
        me.set(arcs[i], candidate)
        if _in_frame(me.cloud, opening, side_depth) or any(placed[j].holds(me.cloud) or me.holds(placed[j].cloud) for j in near[i]):
            me.set(arcs[i], chosen[i])
            return False
        chosen[i] = candidate
        return True

    for i in order:
        want = wanted[i]
        if want.plain:
            continue
        level, waist, top = wishes[i]
        for share in WAIST_SHARES:
            narrow = profile(level, waist * share, min(top, 1.0))
            if narrow.plain or take(i, narrow):
                break
    for i in order:
        want, have = wanted[i], chosen[i]
        if want.plain or want.top <= 1.0 or want.top <= have.top:
            continue
        level = wishes[i][0]
        waist = 1 - have.neck if level > 0 else wishes[i][1]
        if take(i, profile(level, waist, want.top)):
            continue
        low, high = max(have.top, 1.0), want.top
        for _ in range(HALVINGS):
            middle = (low + high) / 2
            if take(i, profile(level, waist, middle)):
                low = middle
            else:
                high = middle
    return [Shape(have, have.top < want.top - 0.005 and want.top > want.neck + 1e-9,
                  1 - have.neck < 1 - want.neck - 0.005) for have, want in zip(chosen, wanted)]
