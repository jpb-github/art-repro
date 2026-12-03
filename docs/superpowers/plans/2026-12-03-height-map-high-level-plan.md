# Height Map and Paving on Demand Implementation Plan (high level)

> Way of working of this project: each task is detailed just before it is executed, tested with its own tests only, then marked done here.

**Goal:** place the paving cells only on "New paving", and draw a grey height map inside the contour from regions with height levels.

**Architecture:** the tab loses its pause timer and keeps the cells of the last press. The map is a grid of heights computed by a new standard library module, `core/height_map.py`, and painted by the front view under the contour and the cells. No generator changes.

**Tech Stack:** Python 3.14, PySide6, pytest, `.venv`.

**Spec:** `docs/superpowers/specs/2026-12-03-height-map-design.md`

## Global Constraints

- Parameters: `map_style` curved cuts (also radial, spiral, curved bands, rings, patches); `map_order` neighbours close (also random, ordered); `height_min` 5 and `height_max` 25 mm (0 to 100, max >= min); `height_steps` 3 (0 to 20); `map_regions` 8 (2 to 40); `map_smoothness` 30 (0 to 100); `map_seed` 0 to 999999.
- Levels: min, max and `height_steps` equally spaced values between. Heights never outside min to max; nothing outside the contour.
- The map and its parameters are in no file and no generator command line.
- Greys: dark grey for min to light grey for max, never black or white; map live, cells only on "New paving".
- `core/` standard library only; only `random.Random(seed).random()` is used.
- No subagent and no full test run without asking. No commit unless asked. Branch `framed-art`.

## Review Focus

- 40 regions at smoothness 100, and 2 regions: every style gives the asked number of regions, none empty, no endless loop.
- A concave contour at randomness 100 and a 3000 x 50 frame: all styles still fill the contour; the map stays quick.
- max equal to min, 0 steps, 20 steps with 2 regions: a flat or two-level map, no division by zero.
- `height_max` below `height_min`: error under Max, nothing drawn wrong.
- Edit, then edit back, while loose cells are computing: no stale cells over a new contour, no result of a stopped run.

## Tasks

- [x] **1. Paving on demand** - remove the pause timer; "New paving" places the cells (typed seed used as it is); out of date and back; background kept. Tests `tests/test_framed_art_tab.py`.
  - Detail: `CELL_KEYS` in the catalogue; `place_paving()`; New paving disabled while the form has an error; slow pavings start in the thread at the click.
- [x] **2. Regions** - `core/height_map.py`: the grid over the contour and the six styles, each giving the region of every point and which regions touch. Tests `tests/test_height_map.py`.
  - Detail: `plan_regions(contour_beziers, style, count, rng) -> Regions(x0, y0, step, cols, rows, region, rank, touching)`; `region` row by row, -1 outside. Each style sorts the points by a key and cuts the sorted list in weighted groups, so none is empty (curved cuts: again and again on the largest piece; patches: nearest of spread seeds, warped). About 40000 points whatever the size.
- [x] **3. Levels and smoothing** - the three orders, the smoothing within the contour, `height_at(x, y)` for later use; measure the speed. Tests in the same file.
  - Detail: `plan_height_map(...) -> HeightMap`, `HeightError`; touching means a real common border; neighbours close keeps a range per region and avoids equal levels side by side when it can (bands and rings 9 to 13 % of the borders keep one level; curved cuts and patches about a third, as three regions that all touch cannot all differ within one step); blur: three box sums, radius smoothness/100 of a quarter of a region side.
  - Measured: 0.15 to 0.35 s; 40 patches about 0.7 s (above the half second aimed at).
- [x] **4. Parameters and screen** - catalogue (not in command lines), painting in greys, "New heights", seed rules, summary line, layout in the smallest window. Tests parts and tab.
  - Detail: `height_map_of`, `MAP_KEYS`; greys 98 to 218; the picture is cut by the contour curve.
- [x] **5. Check and docs** - targeted tests of the changed areas, screenshots of the styles, README, CLAUDE.md. Ask before any full test run or reviewer. Done without a full run or a reviewer.
