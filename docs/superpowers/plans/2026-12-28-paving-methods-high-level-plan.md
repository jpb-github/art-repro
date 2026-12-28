# Paving methods: high-level plan

Spec: `docs/superpowers/specs/2026-12-28-paving-methods-design.md`. Way of working as in `CLAUDE.md`: each task is detailed here
when it starts, done, checked with its targeted tests only, marked done. No commit unless asked. No subagents.

**Goal:** four new paving methods (several seeds, spiral, splitting, flowing bands) beside today's rings.

**Architecture:** `plan_paving` takes the method. Several seeds and spiral only make places, so today's fitted, full coverage and
loose code makes their cells; splitting and flowing bands add their own cell making. The rings path is not changed.

## Constraints

- Rings: same cells for the same seeds, same command lines, same file and folder names as today.
- `core/` standard library only; `core/frame_paving.py` and `f03_paving.py` stay exact copies; `tools/sync_generators.py
  --update-manifest` after each change of the generator.
- No two cells overlap; fitted cells have no self-crossing outline; all pieces of one cell have 2 points or all have 4.
- Every method works with smooth and geometric, fitted and loose, and full coverage.
- Tests: `.venv\Scripts\python -m pytest <the files of the task>`.

## Names

- `plan_paving(..., method="rings", seed_count=3, stretch=2.0, wave=50)`; `method` is one of `frame_paving.METHODS = ("rings",
  "several seeds", "spiral", "splitting", "flowing bands")`, anything else raises `PavingError("paving_method", ...)`.
- Form parameters, first of the "Shapes" group: `paving_method` (choice, "rings"), `seed_count` (int 3, 2 to 12, when several
  seeds), `band_stretch` (float 2, 1.5 to 3, when flowing bands), `band_wave` (int 50, 0 to 100, when flowing bands). `rotation`
  applies when the method is rings or several seeds.
- Command line: `--paving-method`, `--seed-count`, `--band-stretch`, `--band-wave`, each only when its method is chosen.
- File and folder names: ` <method>` after the seeds when the method is not rings.
- New tests in `tests/test_paving_methods.py`.

## Tasks

- [x] **1. The method setting, with the spiral.** `frame_paving.py` (+ copy): `METHODS`, `method=`, spiral places.
  `core/catalogue.py`: `paving_method` (only the methods built so far are offered), `CELL_KEYS`, command line, names of the four
  parts. `f06_request.py`. `app/framed_art_tab.py`: nothing more expected than the form making the field.
  Tests: first, a record of today's rings cells for a few settings (fitted, loose, full) taken before any change; spiral places
  have about one cell area each; fitted and loose spiral cells do not overlap; rings command lines and names unchanged; a change
  of method hides the drawn cells; screen and generator give the same cells.
- [x] **2. Several seeds.** Same files: `seed_count`, seeds apart inside the contour, rounds of rings, near places skipped; loose
  cells slide towards their own seed (`_loose` gets a target per place; rings pass the middle for all).
  Tests: determinism; count within 25 % of the asked one for fitted cells; no overlap, fitted and loose; a cell at
  every seed; full coverage still tiles the opening.
- [x] **3. Splitting.** (Its own tests passed; the wider run was stopped on the user's request.) Same files: cuts of the contour polygon (or of the rectangle), shared wavy inner edges, gaps for fit >= 0,
  thin and pointed pieces redrawn.
  Tests: exactly the asked count; the areas add up to the contour's (fit -1); no overlap; fit 3 leaves every two neighbours from
  0 to 3 mm apart; randomness 0 gives near equal areas; a concave contour.
- [ ] **4. Flowing bands.** (Built, tests written but not run yet, on the user's request.) Same files and `band_stretch`, `band_wave`: places on a grid along the flow, area-keeping stretch and
  wave; loose cells aligned with the flow, sliding along their band.
  Tests: cells longer along the flow by about the stretch; average area near the target; no overlap, fitted, loose and full
  coverage; wave 0 gives straight bands; nothing outside the opening.
- [ ] **5. Whole run and notes.** (Notes written; the runs and tests are left for later, on the user's request.) A front SVG, a STEP and a wiring diagram built for each method; `CLAUDE.md` gets the paragraph.
  Tests: real generator runs, one per method; `tests/test_frame_paving.py`, `test_full_coverage.py`, `test_framed_art_tab.py`,
  `test_framed_art_parts.py`.

## Review focus

1. Fewer cells than seeds (4 cells, 12 seeds): as many seeds as cells at most, no crash.
2. A long narrow or very small frame, any method: at least one cell, or the "no cell fits" line.
3. Splitting a strongly concave contour: a cut that leaves more than two pieces keeps them all, none empty or doubled.
4. Sharp or thin cells (splitting, stretch 3): the number is still placed, and tops, hollowing and print files cope or list the
   element as left out.
5. Going back to rings gives the earlier cells (seeds kept, the hidden settings take no part).

## Details

Added for each task when it starts.

**Task 1.**
- `frame_paving.METHODS = ("rings", "spiral")` (grows with each task); `spiral_places(centre, target, reach, randomness, rng)
  -> [(n, x, y)]`: place n at radius `sqrt(target / pi) * sqrt(n)`, golden angle, random start and turning sense, moved by the
  randomness as ring places are; place 0 is the centre and does not move. n is the cell's "layer" (order of arrival).
- `_layout` takes the method; the centre is drawn as today, so rings draws the same numbers in the same order.
- Catalogue: `METHOD_KEYS = ("paving_method",)`, part of `CELL_KEYS` and the "Shapes" group; `_method(p)` is the name suffix.
  `rotation`: `when="paving_method=rings"`.
- The form shows or hides a whole line by its first field: `rotation` keeps the line "Layers", `paving_seed` gets its own line
  "Variation" after it.
- Seen after the build: the spiral arms are faint, the more so with cell randomness. Added on the user's request: the growth
  (`spiral_growth`, percent, form default 100, `plan_paving` default 0; `--spiral-growth` with the spiral only). `_layout`
  also returns the width of each place's cell, used by the loose shapes and by the nearness of full coverage places.

**Task 2.**
- `several_places(outline, box, count, spacing, rotation, randomness, rng) -> (places, homes)`: places `[(round, x, y)]` with
  the seeds first (round 0), homes the seed `(x, y)` of each place. Seeds inside the contour, 2 spacings apart (less, step by
  step, when they do not fit), at most as many as cells. A place nearer than `NEAR` = 0.8 spacing to a taken one is skipped.
- `_loose` takes the home of each place. With several seeds a shape starts on its ray at the first distance, from its place
  outwards, where its circle is clear of every placed cell (not from far outside, where another cluster would stop it). Rings
  and spiral arrive as before.
- Seeds also stay 1.5 spacings inside the contour when they fit: near its edge a loose cluster sticks out and loses cells.
- `f06_request.py`: `--paving-method`, default rings.

**Task 3.**
- `_splitting(region, contour_beziers, target, cells, segments, randomness, smooth, fit, rng, stop) -> [Cell]`, called by
  `plan_paving` instead of `_layout`; nothing is dropped, so the count is exact, full coverage or not.
- A face is a loop of pieces (lines or cubic Beziers, the contour's own to start with), of positive area. A piece that is to hold
  n cells is cut into n // 2 and the rest, its area shared in that proportion (unevenness from the randomness). This replaces
  "the largest piece again": it gives equal areas for any count.
- A cut is the curve v = c + f(u), u along the cut (across the long axis of the piece, tilted up to 35 degrees by the
  randomness), f a sine (smooth) or a zigzag (geometric) whose height follows the randomness and wavelength the segments.
  c is found on the polygon of the piece sheared by -f (same areas, the cut a straight line). Only one stretch of the curve is
  cut, so a concave piece gives two pieces; which stretch is chosen with c.
- Gap: the piece is cut twice, along f + w / 2 and then f - w / 2, the strip between is dropped. w per cut, 0 to fit (plus
  2 `CHORD`), at most a quarter of a cell size.
- A cut is redrawn when a piece is too thin (4 pi area / perimeter2), a new corner too sharp or a new side too short; after
  the redraws other directions are tried, and the best one found is taken.
- A cell with a curved piece has all its pieces as Beziers (also in geometric style, where the contour is curved); else all are
  lines.
- Tests: exact count; areas; no overlap; fit 3 gaps; randomness 0 equal areas; concave contour; full coverage; not too thin,
  numbers placed; narrow frame; stop; the setting, command line, names, screen and generator the same.

**Task 4.**
- Everything is laid out in flat coordinates (u along the flow, v across) and bent by v + wave(u), which keeps every area.
  `_Flow` (direction, two sine waves, band lines as pieces from joint to joint), `_flow_fitted`, `_flow_loose`; `plan_paving`
  gets `stretch` and `wave`; `--band-stretch`, `--band-wave`.
- Fitted: bands `sqrt(target / stretch)` high, cross edges about `stretch` times that apart. Contour: cells never cut, kept as
  with rings. Full coverage: the flow runs along a side (not any direction, a change from the spec) and the waves fade to
  nothing at the two sides along it, so that the bands tile the rectangle without slivers.
- Loose: shapes made exactly `stretch` times as long as high, slid along their band towards the middle (`_from_near`) in flat
  coordinates, then bent; bands `LOOSE_BAND` higher; gaps at least `BENT_GAP`.
- Tests: count and area; stretch measured; one direction for straight bands; seed changes direction; full coverage tiles;
  loose no overlap; narrow frame; stop; settings, command line, names, screen and generator the same.
