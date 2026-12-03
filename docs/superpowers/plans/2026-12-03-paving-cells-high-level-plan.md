# Paving Cells Implementation Plan (high level)

> Way of working of this project: each task is detailed just before it is executed, tested with its own tests only, then marked done here.

**Goal:** fill the contour of the framed art with layers of cells, fitted or loose, shown live and saved in the SVG. The 3D model is left as it is for now (user, 2026-12-03).

**Architecture:** the geometry in `core/frame_paving.py` (standard library), copied into the generator folder; seven new parameters on both framed art parts; the tab owns a second seed.

**Tech Stack:** Python 3.14, PySide6, pytest, `.venv`.

**Spec:** `docs/superpowers/specs/2026-12-03-paving-cells-design.md`

## Global Constraints

- `cells` 25 (4 to 200), `cell_segments` 6 (3 to 16), `cell_randomness` 40 (0 to 100), `cell_outline` smooth | geometric, `fit` -1 or 0 to 20 mm, `rotation` 15 (0 to 30), `paving_seed` 0 to 999999.
- Cell area = contour area / cells. Cells are whole: kept at 80 % or more inside the contour and 100 % inside the opening.
- fit -1: shared edges, no gap, no overlap. fit >= 0: no two cells closer than fit, no overlap, shapes not deformed.
- Only `random.Random(seed).random()` is used; same input, same paving.
- `core/` standard library only; generator copies exact; manifest updated after editing `generators/`.
- No subagent and no full test run without asking the user. No commit unless asked. Branch `framed-art`.

## Review Focus

- 4 cells and 200 cells, randomness 100, 3 and 16 segments, both outlines: valid simple cells, no crash, no endless loop.
- Loose mode never gives overlapping cells or cells closer than fit, also between cells of one layer and in concave bays.
- Fitted mode never gives crossing or self-intersecting edges.
- A very elongated frame (3000 x 50) or a tiny one: finishes in reasonable time, possibly with few or no cells, said on screen.
- `fit` between -1 and 0, or below -1: error under Fit.

## Tasks

- [x] **1. Layout and fitted cells** - places in layers, rotation, Voronoi cells, shared irregular edges, the keep rule; measure the speed. Tests `tests/test_frame_paving.py`.
  - Detail: `plan_paving(contour_beziers, contour_area, opening, cells, segments, randomness, outline, fit, rotation, seed) -> Paving(cells, asked, target_area, average)`; `Cell(pieces, area, layer)`; `ring_places`, `flatten`.
  - Ruling: ring spacing is sqrt(3A/pi), not the hexagonal spacing of the spec: 6k places on circular rings then stand for exactly A each (the hexagonal one gives cells of 1.2 A). If wrong, one constant.
  - Measured (300x200 frame): 25 cells 0.05 to 0.13 s, 200 cells 0.3 to 0.7 s: no pause before recomputing for fitted cells. 4 asked gives about 2 kept.
- [x] **2. Loose cells** - cell shapes (smooth, geometric), sliding towards the centre, minimum distance. Tests in the same file.
  - Detail: a shape per place; exact first contact of polygons (0.025 mm chords, gap fit + 0.05, so the real distance is fit to fit + 0.1 at most) while sliding towards the first place; nothing in the way: it goes to the middle.
  - Ruling: distances are held within +0.1 mm rather than measured to 0.05 mm.
  - Measured: 25 cells 0.1 to 0.4 s, 200 cells 0.6 to 1.5 s. Loose cells leave gaps, so only about half to two thirds of the asked number are kept (25 gives 12 to 16).
- [x] **3. Parameters and 2D** - catalogue (the model's command line does not get the paving), view shapes, SVG, `build_front_view.py`, copy, manifest.
  - Detail: `paving_of(params)`, not part of the validation of the form (too slow); `PavingError` from the module for bad command line values; copy `f03_paving.py`; front file `... seed C-P.svg`.
- [x] **4. Tab** - paving seed, New paving, painting, summary line; a pause before recomputing if the speed needs it.
  - Detail: pause of 400 ms above 100 fitted or 50 loose cells; reset computes once; the last paving is reused when nothing changed.
  - Ruling: New shape and New paving moved under the view and the view's smallest height 130, so that the smallest window keeps room.
- [x] **5. Check and docs** - targeted tests of the changed areas, screenshots, README, CLAUDE.md, spec state. Ask before any full test run or reviewer. Done without a full run or a reviewer.
- [x] **6. Pack loose cells tighter** (user, after the first build) - after the first contact a cell slides on, straight or up to 82 degrees sideways, while it gets nearer to the centre (`_settle`).
  - Measured (300x200 frame, fit 0): contour filled 0.60 to 0.72; 25 asked gives 17 to 19, 200 about 145; 25 cells up to 1 s, 200 up to 3 s, so loose cells now always wait for the pause.
  - Not built: other approach directions or finer angles (no real gain); turning each cell to the best of 8 orientations (0.76 to 0.79, 3 to 6 times slower).
- [x] **7. Turn loose cells** (user) - each cell arrives and settles in 8 orientations, the one ending nearest to the centre is kept.
  - Measured (300x200, fit 0): contour filled 0.72 to 0.77; 25 asked gives 18 to 20, 200 about 154; 25 cells up to 3 s, 100 about 5 s, 200 about 8 to 10 s; 3000x2000 frame: 25 cells 11 s, 200 cells 21 s.
  - Settling only the 2 or 3 most promising orientations was faster but lost most of the gain at 100 cells and more: not used.
- [x] **8. Compute beside the window** (user) - slow pavings run in a thread (`app/paving_job.py`), stopped by an edit or by closing.
  - A thread rather than a process: simple and stoppable at once; Python shares the interpreter with it, so the window answers in about 20 ms (worst about 0.1 to 0.2 s) while it computes.
- Later: cell faces in the STEP.
