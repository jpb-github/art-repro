"""The arrangement of the paving elements on printer plates, by their true shape seen from above. numpy and the standard library.

A footprint is the element seen from above, on a grid of 1 mm cells, marked from points sampled on its triangles. Per group (a
color), largest first, every element is turned eight ways and put on the first plate that has room, at the free place nearest the
front left; with no room anywhere a new plate starts. Footprints keep at least GAP from each other, from the edges of the bed and
from its kept-free corner, and cover at most MOST of the bed. A finished plate is moved to the middle of the bed when that keeps
these rules. The same request gives the same plates.
"""
import math
from dataclasses import dataclass

import numpy as np

CELL = 1.0                        # mm
SAMPLE = 0.4                      # mm between the points sampled on a triangle
GAP = 5.0                         # mm between footprints, and to the edges
KEPT = GAP + 0.5                  # what the grid keeps: the half is for the sampling
MOST = 0.8                        # of the bed
ANGLES = tuple(range(0, 360, 45))

TOO_BIG, TOO_FULL = "does not fit the bed", "alone covers more than 80 % of the plate"


@dataclass(frozen=True)
class Item:
    key: object
    group: object                 # elements of one plate have the same
    vertices: object              # of its mesh: (x, y, z)
    triangles: object             # triples of vertex numbers


@dataclass(frozen=True)
class Place:
    key: object
    angle: float                  # degrees, round the origin
    dx: float                     # then shifted by this, into the coordinates of the bed (origin at its front left corner)
    dy: float


def turned(xy, angle: float):
    a = math.radians(angle)
    return xy @ np.array([[math.cos(a), math.sin(a)], [-math.sin(a), math.cos(a)]])


def footprint(xy, triangles) -> tuple:
    """(cells, x0, y0): the boolean grid (row = y) of the cells the triangles cover, and the place of its front left corner."""
    xy, triangles = np.asarray(xy, float), np.asarray(triangles, int)
    corners = xy[triangles]                                                     # (triangles, 3, 2)
    x0, y0 = corners.reshape(-1, 2).min(0)
    x1, y1 = corners.reshape(-1, 2).max(0)
    cells = np.zeros((max(math.ceil((y1 - y0) / CELL - 1e-6), 1), max(math.ceil((x1 - x0) / CELL - 1e-6), 1)), bool)
    longest = np.linalg.norm(corners - np.roll(corners, 1, axis=1), axis=2).max(1)
    steps = np.maximum(np.ceil(longest / SAMPLE).astype(int), 1)
    for n in np.unique(steps):
        i, j = np.meshgrid(np.arange(n + 1), np.arange(n + 1))
        inside = i + j <= n
        weights = np.stack((n - i[inside] - j[inside], i[inside], j[inside]), 1) / n        # (points, 3)
        same = corners[steps == n]
        batch = max(200000 // len(weights), 1)
        for start in range(0, len(same), batch):
            points = np.einsum("pk,tkd->tpd", weights, same[start:start + batch]).reshape(-1, 2)
            column = np.clip(((points[:, 0] - x0) / CELL - 1e-6).astype(int), 0, cells.shape[1] - 1)
            row = np.clip(((points[:, 1] - y0) / CELL - 1e-6).astype(int), 0, cells.shape[0] - 1)
            cells[row, column] = True
    return cells, float(x0), float(y0)


_REACH = int(KEPT / CELL) + 1
_NEAR = [(r, c) for r in range(-_REACH, _REACH + 1) for c in range(-_REACH, _REACH + 1)
         if math.hypot(max(abs(r) - 1, 0), max(abs(c) - 1, 0)) * CELL < KEPT]        # cells too near to a taken one


class _Plate:
    def __init__(self, bed):
        rows, cols = int((bed.depth - 2 * GAP) / CELL), int((bed.width - 2 * GAP) / CELL)
        corner = np.zeros((rows, cols), bool)
        if bed.keep_width and bed.keep_depth:
            x = GAP + np.arange(cols) * CELL                                     # the front left corner of every cell
            y = GAP + np.arange(rows) * CELL
            corner = np.hypot(np.maximum(x - bed.keep_width, 0)[None, :], np.maximum(y - bed.keep_depth, 0)[:, None]) < GAP
        self.corner, self.closed = corner, corner.copy()
        self.taken = np.zeros_like(corner)
        self.used = 0                                                            # cells covered
        self.placed = []                                                         # (key, angle, row, column, x0, y0)
        self._spectrum = None

    def find(self, cells):
        """(row, column) of the free place nearest the front left, or None."""
        (rows, cols), (h, w) = self.closed.shape, cells.shape
        if h > rows or w > cols:
            return None
        if self._spectrum is None:
            self._spectrum = np.fft.rfft2(self.closed.astype(float))
        hits = np.fft.irfft2(self._spectrum * np.conj(np.fft.rfft2(cells.astype(float), s=(rows, cols))), s=(rows, cols))
        free = np.flatnonzero(hits[:rows - h + 1, :cols - w + 1] < 0.5)
        return divmod(int(free[0]), cols - w + 1) if len(free) else None

    def put(self, key, angle, row, column, cells, x0, y0) -> None:
        h, w = cells.shape
        near = np.zeros((h + 2 * _REACH, w + 2 * _REACH), bool)
        for r, c in _NEAR:
            near[_REACH + r:_REACH + r + h, _REACH + c:_REACH + c + w] |= cells
        rows, cols = self.closed.shape
        top, left = row - _REACH, column - _REACH
        a, b = max(top, 0), max(left, 0)
        c, d = min(top + near.shape[0], rows), min(left + near.shape[1], cols)
        self.closed[a:c, b:d] |= near[a - top:c - top, b - left:d - left]
        self.taken[row:row + h, column:column + w] |= cells
        self.used += int(cells.sum())
        self.placed.append((key, angle, row, column, x0, y0))
        self._spectrum = None

    def places(self) -> list:
        """The places, with the whole moved to the middle of the bed when the kept-free corner allows it."""
        rows, cols = np.nonzero(self.taken)
        down = (self.taken.shape[0] - (rows.max() + 1 - rows.min())) // 2 - rows.min()
        right = (self.taken.shape[1] - (cols.max() + 1 - cols.min())) // 2 - cols.min()
        if self.corner[rows + down, cols + right].any():
            down = right = 0
        return [Place(key, angle, float(GAP + (column + right) * CELL - x0), float(GAP + (row + down) * CELL - y0))
                for key, angle, row, column, x0, y0 in self.placed]


def _turns(item, bed) -> list:
    """(angle, cells, x0, y0) of the ways to turn the item that are not larger than the bed."""
    xy = np.asarray(item.vertices, float)[:, :2]
    found = []
    for angle in ANGLES:
        points = turned(xy, angle)
        wide, deep = points.max(0) - points.min(0)
        if wide <= bed.width - 2 * GAP + 1e-6 and deep <= bed.depth - 2 * GAP + 1e-6:
            found.append((angle, *footprint(points, item.triangles)))
    return found


def _best(plate, turns):
    """The way and place that brings the middle of the footprint nearest the front, then the left; None when the plate has no
    room."""
    found = []
    for n, (angle, cells, x0, y0) in enumerate(turns):
        at = plate.find(cells)
        if at is not None:
            rows, cols = np.nonzero(cells)
            found.append((at[0] + rows.mean(), at[1] + cols.mean(), n, at))
    if not found:
        return None
    _, _, n, at = min(found)
    angle, cells, x0, y0 = turns[n]
    return angle, at[0], at[1], cells, x0, y0


def pack(items, bed) -> tuple:
    """(plates, unplaced): plates as (group, [Place]) in the order of the groups, unplaced as {key: why}."""
    most = MOST * bed.width * bed.depth / (CELL * CELL)
    empty = _Plate(bed)
    plates, unplaced = [], {}
    prepared = []
    for n, item in enumerate(items):
        turns = _turns(item, bed)
        fitting = [t for t in turns if empty.find(t[1]) is not None]
        if not fitting:
            unplaced[item.key] = TOO_BIG
            continue
        allowed = [t for t in fitting if t[1].sum() <= most]
        if not allowed:
            unplaced[item.key] = TOO_FULL
            continue
        prepared.append((item.group, -int(allowed[0][1].sum()), n, item.key, allowed))
    current, open_plates = None, []
    for group, _, _, key, turns in sorted(prepared, key=lambda p: p[:3]):
        if group != current:
            plates += [(current, p.places()) for p in open_plates]
            current, open_plates = group, []
        for plate in open_plates:
            fitting = [t for t in turns if plate.used + t[1].sum() <= most]
            found = _best(plate, fitting)
            if found:
                break
        else:
            plate = _Plate(bed)
            open_plates.append(plate)
            found = _best(plate, turns)
        plate.put(key, *found)
    plates += [(current, p.places()) for p in open_plates]
    return plates, unplaced
