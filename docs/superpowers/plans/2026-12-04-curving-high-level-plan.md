# Curving Implementation Plan (high level)

> Way of working of this project: each task is detailed just before it is executed, tested with its own tests only, then marked done here.

**Goal:** the transformation "Curving": every element of the STEP model bent round a random arc, without running into its neighbours or the frame.

**Architecture:** `core/curves.py` (standard library, copied into the generator folder) holds what each element asks for (amount and direction from the curve seed) and the arc itself (point, inverse, smallest radius). Two generator-only modules: one decides, from the outside inwards, the curve each element gets (numpy), one moves the surfaces of a finished solid and checks it. The form follows from the catalogue.

**Tech Stack:** Python 3.14, CadQuery 2.8 and numpy (generator only), PySide6, pytest, `.venv`.

**Spec:** `docs/superpowers/specs/2026-12-04-curving-design.md`

## Global Constraints

- Curving off (default) or on; curve 30 % (1-60); randomness 50 (0-100); curve seed with "New curves". Settings shown only when on.
- Asked amount: curve x (1 +- randomness share), at most 60 %; direction: outwards from the middle of the paving +- randomness x 1.8 degrees.
- The base is unchanged; the middle line is an arc as long as the height; the radius is at least 1.25 x the reach towards the inside of the bend.
- Outside elements first; other directions nearest first, then less curve, then straight. Overlaps up to 0.1 mm are not counted. Nothing inside the frame's sides or the backing.
- Never an error; curved-less and left-straight counts said after saving.
- One valid solid per curved element, checked after reading the STEP back.
- Curving off: the files and their names are as before. On: only the STEP changes, its name gets the curve seed after the others.
- `core/` standard library only; generator copies exact; manifest updated.
- No subagent and no full test run without asking. No commit unless asked. Branch `framed-art`.

## Review Focus

- Wide, low elements (4 cells, heights 5, curve 60): limited by the radius, never folded, valid.
- Elements of height 0 or near 0: stay as they are, no failure.
- "Follow the map" tops, which stand above an element's height: still no overlap after bending.
- A paving close to the frame (coverage 75): nothing bent into a side.
- About 180 elements: the build ends and its time and file size are reported.

## Tasks

- [x] **1. Parameters, draws and the arc** - `core/curves.py`, catalogue (parameters in the "Transformation" group, command line, STEP name), generator copy. Tests `tests/test_curves.py`, parts and groups tests.
  - Detail: `asked()`, `angle_of()`, `Arc.bend/back`, `arc_of()`, `share_of()`, report line and `note_of()` in `core/curves.py`
    (copy `f09_curves.py`); keys `curving`, `curve_amount`, `curve_randomness`, `curve_seed`. 137 tests pass.
- [x] **2. Who curves how much** - generator module that gives every element its arc, outside first, with the interference and frame checks. Tests on real pavings, without solids.
  - Detail: `f10_bending.py`: `body_of`, `wishes_of`, `decide(bodies, wishes, opening, side_depth, banned)`; overlaps found by
    points of each element's sides and top taken back through the other's arc. Found: with arcs a follower's inner side bends
    tighter than its leader's outer side, so it turns aside or curves less than its neighbour. On default pavings about 4 in 5
    elements are curved less than asked, 0 or 1 straight. 13 tests pass.
- [x] **3. Bending the solids** - generator module moving the surfaces of each finished element, validity and STEP read-back, less curve when a solid fails, the report line. Real STEP runs with every top shape.
  - Detail: `f11_bend.py`: the solid rewritten as B-splines, knots added only along the directions in which the height changes
    (a level top needs none), poles, edges and corners moved. Checked: one valid solid, the volume the bend must give
    (V x (1 - centroid / radius)), valid after STEP. A failure is retried finer, then that arc is banned and the plan redone.
    Found: a face that rises and runs sideways at once needs knots for both; a solid that was only repositioned keeps its
    geometry elsewhere, so its location is written into it first; bent shaped tops need SameParameter and healing.
    18 real runs (4 pavings, 8 top shapes) pass with every element valid; common volume of two elements at most 5 mm3.
- [x] **4. Screen** - settings shown when on, "New curves" and its seed (the window's width kept in check), the counts after saving. Screen tests with real fonts.
  - Detail: the draw buttons stand in two rows (the window's smallest height is 640), "curve_seed" is a seed field, the
    main window says the curve counts after saving. 85 tests pass.
- [x] **5. Check and docs** - about 180 elements: validity after read back, overlaps between solids, build time and file size, a picture of real output; README, CLAUDE.md. Ask before any full test run or reviewer.
  - Detail, about 184 elements (flat, funnel, tube cluster, geometric): every element one valid solid after read-back,
    largest common volume of two elements 3.7 mm3, nothing into a side or behind the backing. Build 6-43 s off, 38-92 s on;
    file 12-19 MB off, 17-27 MB on. Left straight: 48 of 184 (default outline), 119 of 183 (geometric); mean share of the
    asked curve 30 % and 16 %. The planner decides this, not failed solids: with overlaps up to 0.3 mm ignored instead of
    0.1, it would be 0 and 20 (not changed: the spec says 0.1).
