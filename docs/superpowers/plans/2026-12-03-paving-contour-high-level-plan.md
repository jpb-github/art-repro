# Paving Contour Implementation Plan (high level)

> Way of working of this project: each task is detailed just before it is executed, tested with its own tests only, then marked done here.

**Goal:** a seeded random contour (convex closed cubic B-spline) on the backing of the framed art, shown live with its seed, saved in the SVG and the STEP, with no cache.

**Architecture:** the geometry in `core/frame_contour.py` (standard library), copied into the generator folder; four new parameters on both framed art parts; a "not cached" flag on `Part` honoured by `JobService`; the tab owns the seed.

**Tech Stack:** Python 3.14, PySide6, CadQuery 2.8 (generator only), pytest, `.venv`.

**Spec:** `docs/superpowers/specs/2026-12-03-paving-contour-design.md`

## Global Constraints

- `segments` 8 (5 to 24), `coverage` 50 % of the visible opening (10 to 75), `randomness` 40 (0 to 100), `seed` 0 to 999999.
- Convex always: one control point per segment, convex control polygon, uniform cubic B-spline.
- Bounding box with the opening's aspect ratio, centred on the frame centre, at least 2 mm from the inner faces of the sides; a coverage that does not fit is reduced and reported, never an error.
- Only `random.Random(seed).random()` is used.
- File names: `Framed Art front 300x200 seed 482913.svg`, `Framed Art 300x200x50 seed 482913.step`.
- `core/` stays standard library only; the generator copies are exact; update the manifest after editing `generators/`.
- Drawer Blocks keeps the cache. No release, no commit unless asked. Work on branch `framed-art`.

## Review Focus

- Every seed at the extremes (5 and 24 segments, randomness 100, coverage 10 and 75): a convex, single-turn curve inside the margin, never a crash or an endless loop.
- A frame whose opening leaves nothing inside the margin: error under Border.
- Very elongated openings (for example 3000 x 50): the contour still fits and the STEP is valid.
- A typed seed that is not a whole number or out of range: error under Seed, buttons disabled, no new seed drawn silently.
- Closing the app after an uncached run leaves no temporary folder behind.

## Task 1 detail

`core/frame_contour.py` (imports nothing of the app, so its copy is exact): `MARGIN = 2.0`; `ContourError(param, message)`; `Contour(points, beziers, area, coverage, asked, reduced)` in front view coordinates (x right, y down, mm); `plan_contour(*, width, height, opening_w, opening_h, segments, coverage, randomness, seed) -> Contour`.

## Task 2 detail

Catalogue: `contour_of(params) -> Contour` (maps `ContourError` to `ParamError`); `front_view(frame, beziers=None)` adds a `contour` shape (start point then three points per segment) after the mitres; `svg_text(frame, beziers=None)` draws it as a `path`. Copies `f01_rules.py`, `f02_contour.py`.

## Task 3 detail

`build_model.py`: `contour_face(frame, contour) -> cq.Face`, a periodic B-spline (knots 0..n, multiplicity 1) through the control points mapped to (x, backing_y, height - y); added to the assembly as "Paving contour" in the accent colour. `plan_contour` also refuses a segment count below 5 and a coverage or randomness out of range, so that a hand typed command line fails cleanly.

## Task 4 detail

`Part.cached: bool = True`, False for both framed art parts; `JobService.get` then neither looks up nor stores and returns a transient entry; `MainWindow.closeEvent` calls `last_result.cleanup()` after the job has ended.

## Task 5 detail

`FramedArtTab.shape_button` ("New shape"), `new_seed()`; the seed is drawn in `__init__` after the form is restored, left out of the remembered values and kept by Reset (a new one if the field is invalid); `FrontView.set_frame(frame, beziers)`; the summary has a second line with the seed, coverage and area.

## Tasks

- [x] **1. Contour** - `core/frame_contour.py`: control points from (frame, segments, coverage, randomness, seed), Bezier segments, area obtained, whether it was reduced. Tests `tests/test_frame_contour.py`: determinism, convexity and margin over many seeds and extremes, area, clamping, randomness effect, too small opening.
- [x] **2. Parts and 2D** - four parameters in `core/catalogue.py`, file names with the seed, contour in the front view shapes and SVG, `build_front_view.py` and the copied modules, manifest. Tests: names, arguments, canonical values, command line SVG holds the curve.
- [x] **3. 3D** - `build_model.py` adds the face "Paving contour" on the backing from the periodic B-spline. Tests: run for real, five solids and the face, area and position, extremes.
- [x] **4. No cache** - flag on `Part`, `core/jobs.py` honours it, `main_window.py` cleans the last result on close. Tests: two runs both generate, nothing in the cache, temporary files removed, Drawer Blocks still cached.
- [x] **5. Tab** - seed drawn at launch, New shape button, typed seed, seed not remembered and kept by Reset, summary line, contour painted. Tests for each.
- [ ] **6. End to end and docs** - full suite, screenshots of the real window and a look at the STEP, README, CLAUDE.md, spec state, final review by a fresh reviewer.
  Done except the final review: the user stopped the reviewer before it reported (full suite 267 passed, 2 skipped for lack of fonts offscreen). Fixed on the way: the summary overlapped the view in the smallest window (the view's minimum height is now 160).
