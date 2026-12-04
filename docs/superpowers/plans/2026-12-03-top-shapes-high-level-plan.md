# Element Top Shapes Implementation Plan (high level)

> Way of working of this project: each task is detailed just before it is executed, tested with its own tests only, then marked done here.

**Goal:** a chosen top shape for all paving elements, with its settings in the group "Element top shapes", built in the STEP model.

**Architecture:** a standard library module, `core/tops.py`, holds the shapes' names and the random variation of every element (plain numbers from the tops seed), copied into the generator folder. A generator-only module turns an element and its variation into a CadQuery solid, with the fallbacks the throwaway test found; `build_model.py` calls it. The form shows only the settings of the chosen shape.

**Tech Stack:** Python 3.14, PySide6, CadQuery 2.8 (generator only), pytest, `.venv`.

**Spec:** `docs/superpowers/specs/2026-12-03-top-shapes-design.md`

## Global Constraints

- One shape for all elements; default flat. Each element draws its own variation from the tops seed.
- Settings (default, range): oblique angle 25 deg (1-60); facets 5 (2-12), cut depth 6 mm (0.5-50); bulge 4 mm (0.5-30), edge radius 1 mm (0-5); funnel border 1.2 mm (0.4-10), depth 15 mm (1-100), border flat or rounded; bevel 1 mm (0.2-5); follow 100 % (1-100).
- The element's height stays its highest point; facets, oblique cuts and funnels take at most 70 % of it. Follow the map: height + percentage x (map - height).
- An element that cannot take the shape is reduced or stays flat, never an error; the count is said after saving.
- Only the STEP changes; its name ends in `seed C-P-H-T`. SVG and screen view unchanged. Not cached.
- One valid solid per element named "Element NN", checked after reading the STEP back.
- `core/` standard library only; generator copies exact; manifest updated.
- No subagent and no full test run without asking. No commit unless asked. Branch `framed-art`.

## Review Focus

- 4 and 200 elements, fitted, loose and geometric, concave at randomness 100, every shape: one valid solid per element after reading back.
- Elements of height 0 or near 0 with any shape: a flat face or a flat solid, no failure.
- Settings far larger than the element (border 10 mm, bevel 5 mm, edge radius 5 mm, 12 facets of 50 mm): reduced or flat, counted.
- A funnel's border: its smallest measured thickness stays positive and near the asked one; the funnel never breaks the side walls.
- A value of a hidden shape's setting that is invalid: it neither blocks nor changes the files.

## Tasks

- [x] **1. Parameters and draws** - `core/tops.py`, catalogue (parameters, section, command line, STEP name), settings that apply only to their shape, generator copy. Tests `tests/test_tops.py`, parts tests.
  - Detail: `cuts()`, `dome()`, `lean()` in `core/tops.py` (copy `f07_tops.py`); `Param.when` also takes "name=value|value"; a hidden setting is its default, so the tops seed in the name is 0 for flat, beveled and follow. Only the model's command line has the `--top-*` options. 113 tests pass; the 3 that run `build_model.py` with these options wait for task 2.
- [x] **2. Planar tops and follow the map** - generator module for the shapes; flat, oblique, faceted, follow with its percentage; counting of reduced and flat elements. Real STEP runs.
  - Detail: `f08_shapes.py` (generator only) builds standing on z = 0 and `place()` turns into the model. Found and fixed: on some loose cells a cut plane touching the top at the outline's edge left the prism whole without any error; an oblique cut now starts 0.02 mm outside, and every cut result is checked against the volume computed from the cuts on a grid. The surface of the map is one cubic B-spline lattice (2 mm) shared by all elements, so it is smooth and neighbours meet. Ruling: the 70 % cap is part of the cut shapes and is not counted as "reduced". 20 STEP tests pass.
- [x] **3. Rounded and beveled** - dome, smoothed edges, bevel, with the merge and refit fallbacks. Real STEP runs.
  - Detail: the dome is an exact quadratic Bezier surface; edge radius and bevel are tried at full, half and quarter size on the exact outline, then on ever more simplified ones. Found and fixed: some fillets are valid in memory and invalid once written to STEP, and some leave the element (below the backing); every filleted or chamfered solid is now checked to stay in the box of the unfilleted one and to survive a STEP file. 17 STEP tests pass.
- [x] **4. Funnel** - spline inner outline, flat and rounded border, border thickness measured and its tolerance set. Real STEP runs.
  - Detail: the walls run straight (a loft) from the refitted rim to a smaller copy of it at the bottom, checked to stay inside the outline. Tolerance: the border is nowhere thinner than 70 % of the asked one (0.84 mm for 1.2); measured, the thinnest spot of an element is usually 0.85 to 1.2 mm. Found and fixed: a cut can leave most of the prism without any error, so what is gone is compared with the cone under the rim; too coarse a check of the spline let a border down to 0.81. 13 STEP tests pass. Slow: up to 7 s per element in the tests, to be looked at in task 6.
- [x] **5. Screen** - only the chosen shape's settings, "New tops" and its seed, the count after saving, smallest window.
  - Detail: "New tops" is enabled only for the shapes that draw something. After saving, the status bar and the log say "Tops: 3 of 26 elements reduced, 1 left flat" (`core.tops.note_of`, from the build's line). Ruling: the window's smallest width goes from 900 to 930 px so that the form keeps its width beside four draw buttons. 108 tests pass (real fonts).
- [x] **6. Check and docs** - targeted tests of the changed areas, build times with 200 elements (build in parallel if worth it), pictures of the shapes, README, CLAUDE.md. Ask before any full test run or reviewer.
  - Detail: the funnel took about 9 minutes at 184 elements (17 with a rounded border), almost all in sampling outlines; with a faster sampling (numpy, by curve parameter) and more than 24 shaped elements built in a process pool, builds take 15 to 47 s, 102 s for the rounded funnel (123 MB). Every shape at 183 and 184 elements, default and concave geometric: one valid solid per element after reading back (concave: rounded 31 reduced, beveled 25, funnel 2 left flat). 146 tests of the top shapes, model, parts and manifest pass; the screen tests passed in task 5. No full test run and no independent review.
