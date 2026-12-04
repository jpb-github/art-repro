# Paving of the contour: design

Date: 2026-12-03. Status: approved by the user; 2D built. Builds on `2026-12-03-paving-contour-design.md`.

## Scope of the first build

Said by the user when approving the plan: 2D only for now. The cells are in the front view and the SVG; the 3D model (STEP)
stays as it is (frame, backing, paving contour) and its file name keeps only the contour seed. The STEP lines below wait for
a later step.

## Intent

Fill the inside of the contour with cells that will later be extruded into the elements of the Coral piece (`WORKLOG.md`):
one cell near the centre, then layers around it until they reach the contour.

## Goals

- About a chosen number of cells; their average area is the contour area divided by that number.
- Cell shape generated like the contour: a base number of segments and a randomness, smooth or geometric.
- A "fit" value chooses between fitted cells and loose cells with a space up to that value.
- A layer rotation from straight rays to turned layers.
- Live in the front view; saved in the SVG and the STEP.

## Non-goals

Extrusion, hollowing, print files, LED positions, editing single cells, cutting cells at the contour.

## Parameters (new)

| Name | Form line / field | Default | Range | Meaning |
|---|---|---|---|---|
| `cells` | Cells / Count | 25 | 4 to 200 | approximate number of cells |
| `cell_segments` | Cells / Segments | 6 | 3 to 16 | base number of segments of a cell |
| `cell_randomness` | Cells / Random | 40 | 0 to 100 | irregularity of shapes, sizes and positions |
| `cell_outline` | Outline / Style | smooth | smooth, geometric | B-splines, or straight segments |
| `fit` | Spacing / Max fit mm | -1 | -1, or 0 to 20 | -1: fitted; 0: loose, touching; above 0: loose, each cell at a random distance up to this |
| `rotation` | Layers / Rotation | 15 | 0 to 30 | degrees each layer is turned from the one inside it |
| `paving_seed` | Layers / Seed | drawn | 0 to 999999 | the random draw of the paving |

Another negative `fit` than -1 is refused under Fit.

## Seeds

The paving has its own seed and a **New paving** button, so the cells can be redrawn while the contour stays. "New shape" keeps
changing the contour only (the paving follows it, with the same paving seed). The paving seed behaves like the contour seed:
drawn at each launch, shown, typed to get a paving back, not remembered, kept by Reset.

## Layout (both modes)

- Cell area A = contour area / `cells`.
- The first cell sits at the centre of area of the contour, moved by a random offset of at most a quarter of a cell diameter.
- Layer k holds 6k places on a ring of radius k times the cell spacing (the spacing of a hexagonal packing of cells of area A).
  Each layer is turned from the previous one by about `rotation` degrees (within 20 %). At 0, six straight rays run from the
  centre and the other cells line up as closely as the growing count of the layers allows. Randomness moves the places a little.
- Layers are added until their ring is farther from the first cell than the farthest point of the contour by more than a cell
  (so a concave contour does not stop the paving early).
- A cell that is not kept does not exist: in loose mode it blocks nobody; in fitted mode its place still bounds its neighbours,
  leaving a hole where it would have been.
- **A cell is kept whole** when at least 80 % of its area is inside the contour and all of it is inside the frame opening. Cells
  are never cut, so the paving can reach slightly past the contour line.
- The number obtained is shown; it is "about" the asked one and is not forced by changing the cell size.

## Fitted cells (fit = -1)

- Each cell is the area nearer to its place than to any other (Voronoi cells; places of further layers bound the outer ones),
  so neighbours share their edges with no gap and no overlap.
- The corners where cells meet stay. Each shared edge gets `max(1, round(cell_segments / 6))` pieces (at least 2 when smooth),
  its inner points moved sideways by the randomness; both neighbours use the same line. Smooth: a smooth curve through those
  points; geometric: straight pieces. The movement is reduced where edges would cross.
- Cells usually have 5 to 7 neighbours, so the segment number is only approximate, and values under 6 change nothing but
  randomness effects.

## Loose cells (fit >= 0)

- Each cell is generated on its own like the contour (a control polygon of `cell_segments` points, convex with some pushed in as
  randomness grows): smooth = the periodic B-spline, geometric = the polygon itself. Its area is A, varied by up to 20 % at
  randomness 100; its orientation is random.
- Layer by layer from the centre, it starts outside its place and slides in a straight line towards the centre until it is at its
  own distance from a cell already placed (0: touching). Changed on the user's request: that distance is drawn for every cell
  from 0 to `fit` with the paving seed (after the shapes, which therefore do not depend on `fit`). Then (added on the user's request after the first build) it slides on, beside or past
  what stopped it, while that brings it nearer to the centre. This is tried with the cell turned 8 ways from its
  random orientation and the one ending nearest to the centre is kept (also added on request). It is not deformed, so gaps remain. No two cells ever overlap; the later of two keeps its own distance from
  the earlier one. Distances are measured to 0.05 mm.

## View and files

- Front view and SVG: every kept cell as a thin outline inside the contour line, drawn as exact curves or segments; no text.
- A third summary line: cells obtained and asked, their average area, the paving seed.
- STEP: each cell a flat face on the front of the backing, named `Cell 001` ... from the centre outwards, bounded by the same
  curves or segments. The "Paving contour" face stays (the cells lie on it in the same plane).
- Both file names keep the contour seed and add the paving seed: `... seed 482913-77120.step`.
- Not cached, as the rest of the framed art.

## How it is built

- `core/frame_paving.py`, standard library only, so the tab can draw it live; exact copy in the generator folder. How the copied
  modules import each other is left to the builder.
- `core/catalogue.py`, `core/frame_rules.py` (view shapes, SVG), `build_front_view.py`, `build_model.py`,
  `app/framed_art_tab.py`, `app/front_view.py`; manifest updated.

## Approaches considered

For the fitted cells:
1. **Cells around layered points (chosen by the user)**: natural look, no gaps by construction; segment count approximate.
2. Rings cut into sectors: exact segments, clear layers, looks like a dartboard.
3. Loose shapes inflated until they meet: keeps character; closing all gaps is much harder.

For the geometry: plain Python (my call) rather than a geometry library (a new dependency in `core/`, against the project rule)
or computing in the generator only (no live preview).

## Not checked yet, and risks

- Speed in plain Python: the preview is recomputed at each edit. Aim: well under a second at 25 cells, a few seconds at most at
  200. Measured first; if too slow, the view is recomputed only after a short pause in typing.
- The 80 % share is estimated on a fine grid of points (about 1 % accurate).
- How close the number of cells comes to the asked one, especially under 10 cells and in concave bays.

## Tests (targeted, no full run without asking)

Paving: determinism, count near the asked number, average area, 80 % and frame rules, fitted cells without overlap and with shared
edges, loose cells at varied distances up to fit and touching at 0, geometric against smooth, rotation 0 against 30, extremes. Parts,
generators (real runs, STEP faces counted and measured) and tab, as for the contour.

## Left to the builder

Names inside modules, line widths, wording, the order of work.
