# Element Heights Implementation Plan (high level)

> Way of working of this project: each task is detailed just before it is executed, tested with its own tests only, then marked done here.

**Goal:** a height for every paving element from the height map, a screen toggle to see it, numbers on the 2D drawing, extruded elements in the STEP model.

**Architecture:** a standard library module, `core/elements.py`, joins the paving and the height map: ordered, numbered elements with their height and a place for the number. The tab, the SVG and the model all use it; the generator folder gets exact copies of it and of `core/height_map.py`.

**Tech Stack:** Python 3.14, PySide6, CadQuery 2.8 (generator only), pytest, `.venv`.

**Spec:** `docs/superpowers/specs/2026-12-03-element-heights-design.md`

## Global Constraints

- Height = average of the smoothed map over the element's surface inside the contour; never rounded to a level.
- Numbers from 1, top left to bottom right, row by row, inside their element.
- Elements sticking out of the frame: no error, no warning.
- SVG: numbers, no greys. STEP: one solid per element named "Element NN", extruded from the front face of the backing towards the front; height 0 gives a flat face; "Paving contour" stays.
- Both parts take the paving and the map parameters; both file names `... seed C-P-H`.
- `core/` standard library only; generator copies exact; manifest updated. Not cached.
- No subagent and no full test run without asking. No commit unless asked. Branch `framed-art`.

## Review Focus

- 4 and 200 elements, fitted and loose, concave cells at randomness 100: every number is inside its element, every solid is valid.
- A tiny element with no point of the height grid in it: still gets a sensible height.
- Fitted cells share edges: the touching solids stay separate and valid in the STEP.
- No cell fits: SVG and STEP are still written, with the frame and the contour only.
- Min height 0, max 100 on a 50 mm deep frame: flat faces and tall solids, no message.

## Tasks

- [x] **1. Elements** - `core/elements.py`: reading order and numbers, height of each from the map, the place of the number. Tests `tests/test_elements.py`.
  - Detail: `number_elements(cells)` / `give_heights(elements, height_map)` / `text_size(number, room, largest)`; the height is the mean of the map's grid points inside the outline, an element between the points takes the nearest one. 15 tests pass.
- [x] **2. Files** - catalogue (both parts get paving and map, file names), numbers in the SVG, solids in `build_model.py`, copies, manifest; real runs with the STEP measured.
  - Detail: catalogue gives both parts `--cells ... --paving-seed` and `--map-style ... --map-seed`, names `... seed C-P-H`. Generator: copies `f04_heights.py` (height map) and `f05_elements.py`, and a generator-only `f06_request.py` holding the arguments both scripts share and the computation of contour, paving and elements. `svg_text(..., numbers)` writes one centred `<text>` per element. `build_model.py` adds one solid "Element NN" per element from the backing's front face towards -Y, a flat face below 0.01 mm.
- [x] **3. Screen** - numbers on the cells, the "Height map | Element heights" toggle, greys, summary, smallest window.
  - Detail: two radio buttons on the title row; "New paving" computes the paving and numbers its elements (in the job when slow), the heights follow the map live. Ruling: with cells on screen the heights line gives the lowest and highest element instead of the list of levels (the longer line pushed the summary into the view in the smallest window). Ruling: on screen a number that would need less than 6 px is left out (200 cells in a small window were a blot); the SVG always has them all. Radio buttons got a rule in `app/theme.py`. 67 tab tests pass with real fonts.
- [x] **4. Check and docs** - targeted tests of the changed areas, screenshots, a look at the STEP, README, CLAUDE.md. Ask before any full test run or reviewer.
  - Detail: 292 tests pass with real fonts (elements, height map, frame rules, framed art parts / model / uncached / tab, GUI smoke, bundle manifest, main window); the paving, contour, drawer and cutting tests were not run, no full run, no reviewer. Real STEP runs with 139 to 180 elements, fitted and loose, randomness 100: every solid valid, volume = footprint x height within 3e-6; 5 to 18 s, 5 to 17 MB.
