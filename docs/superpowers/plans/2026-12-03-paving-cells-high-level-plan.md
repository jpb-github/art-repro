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

- [ ] **1. Layout and fitted cells** - places in layers, rotation, Voronoi cells, shared irregular edges, the keep rule; measure the speed. Tests `tests/test_frame_paving.py`.
- [ ] **2. Loose cells** - cell shapes (smooth, geometric), sliding towards the centre, minimum distance. Tests in the same file.
- [ ] **3. Parameters and 2D** - catalogue (the model's command line does not get the paving), view shapes, SVG, `build_front_view.py`, copy, manifest.
- [ ] **4. Tab** - paving seed, New paving, painting, summary line; a pause before recomputing if the speed needs it.
- [ ] **5. Check and docs** - targeted tests of the changed areas, screenshots, README, CLAUDE.md, spec state. Ask before any full test run or reviewer.
- Later: cell faces in the STEP.
