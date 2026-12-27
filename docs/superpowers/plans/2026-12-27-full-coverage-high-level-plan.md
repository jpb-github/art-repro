# Full coverage: high-level plan

Spec: `docs/superpowers/specs/2026-12-27-full-coverage-design.md`. Way of working as in `CLAUDE.md`: each task is detailed here
when it starts, done, checked with its targeted tests only, marked done. No commit unless asked.

## Constraints

- Option off by default; off: same cells, command lines and file names as before.
- Clearance to the sides: 1 mm for fitted cells (fit -1), `fit` mm for loose cells.
- `core/` standard library only; each rules module and its generator copy change together.

## Tasks

- [x] **1. Rectangle contour.** `core/frame_contour.py` (+ `f02_contour.py`): `FULL_CLEARANCE = 1.0` and
  `full_contour(*, width, height, opening_w, opening_h, clearance) -> Contour`, four straight segments, never `reduced`.
  Tests: its corners, area and coverage; an opening with no room is refused.
- [x] **2. Geometric fitted cells.** `core/frame_paving.py` (+ `f03_paving.py`): `plan_paving(..., full=False)`; only the places
  well inside the rectangle, their Voronoi cells cut to it, joints on the sides stay on the line.
  Tests: the cells' areas add up to the rectangle's, no overlap, all four corners covered, no slivers; `full=False` unchanged.
- [x] **3. Smooth fitted cells.** Same files: the outer side of an edge cell becomes a soft curve touching the line about its
  middle, pulled back about 10 % of the cell size at its ends; corner cells rounded.
  Tests: nothing passes the line, every edge cell reaches it, no cell crosses itself or another.
- [x] **4. Loose cells.** Same files: kept only wholly inside the rectangle (slid back in when there is room), then the outer
  ones slid out to their side.
  Tests: nothing passes the line, outer cells end `fit` from a side (0 and 3 mm), distances between cells as before.
- [x] **5. The option on screen.** `core/catalogue.py`: parameter `full_coverage` (off / on) in the Contour group, `contour_of`
  and `paving_of` use it, `segments`, `coverage`, `randomness`, `seed` hidden when on; `app/framed_art_tab.py`: it counts as a
  change of the contour and the cells.
  Tests: defaults give the same command lines and names; on the screen the fields hide and the cells are placed again.
- [x] **6. Generator.** `f06_request.py`: `--full-coverage`, on the command line only when on; manifest; `CLAUDE.md`.
  Tests: screen and generator give the same cells with the option on; a front SVG and a STEP are built with it.
- [x] **7. Loose cells grouped in the middle** (changes task 4). Same files as task 4: no last pass to the sides; a cell that does
  not fit is tried with 90, 80 and 70 % of its area (`SHRINK`).
  Tests: all inside, none overlap, areas from 70 to 100 % of the target with randomness 0.

## Details

**Tasks 2 and 3** (`_full_fitted`): places of the layers that are inside the rectangle, those nearer than 0.35 spacing to a side
moved in to that, one nearer than 0.6 spacing to one already taken dropped. Voronoi cells of them, started from the rectangle.
Corners near a side are put on it and near ones merged. Joints are swayed as today but never along a side, and every point is
kept in the rectangle. Smooth: a junction on a side is pulled in by the notch depth (17 % of the cell size, +-40 % with the
randomness); the side of a cell is a curve from each pulled junction to the middle, on the line, leaving it early (not flat along the frame); a frame corner of one
cell is rounded (a quarter of the cell size).

**Tasks 4 and 7**: in `_loose`, a cell that sticks out is slid in along the overshoot if free (`_free`); when no orientation
fits, the next smaller share of its area is tried.

## Review focus

1. A curved edge between two cells near a side swings past the 1 mm line: it is calmed, not left outside.
2. A long narrow frame, or very few cells: still at least one cell, and the whole rectangle covered (geometric).
3. A Voronoi corner very close to a side leaves a tiny edge: the tops, engraving and hollowing still get a usable outline.
4. Loose cells with fit 20 on a small frame: fewer cells or a clear message, never a crash.
5. Switching the option off again gives back the earlier contour and cells (seeds kept).
