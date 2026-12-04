# Shaping Implementation Plan (high level)

> Way of working of this project: each task is detailed just before it is executed, tested with its own tests only, then marked done here.

**Goal:** the transformation "Shaping": every element of the STEP model pinched into a waist and widened again to its top, without running into its neighbours or the frame, alone or after curving.

**Architecture:** `core/shaping.py` (standard library, copied into the generator folder) holds what each element asks for (waist level, waist and top size from the shaping seed) and the profile (the width at every height). A generator-only module decides, after the curves, the waist and top each element gets (numpy, on the checks of `f10_bending.py`); the surfaces of the finished solid are moved by one transform, the profile first and then the arc (`f11_bend.py` extended). The form follows from the catalogue.

**Tech Stack:** Python 3.14, CadQuery 2.8 and numpy (generator only), PySide6, pytest, `.venv`.

**Spec:** `docs/superpowers/specs/2026-12-04-shaping-design.md`

## Global Constraints

- Shaping off (default) or on; waist level 50 % (0-100; 0: only growing to the top size, 100: only narrowing to the waist width at the top); waist 30 % (5-60); top size 120 % (50-180); shaping randomness 30 (0-100); shaping seed with "New waists". Settings shown only when on.
- Level in % of the element's height from the height map; waist and top size in % of its width: the cross-section scaled equally about its middle line.
- The foot is unchanged. Smooth from foot to waist, round at the waist, widening to the top size at the element's height; above it the top size stays. A top is never narrower than the waist.
- Whole top: the outline is kept; outside elements first, the largest top up to the asked one. A concave element whose waist would run into something gets less waist.
- Curving first, then shaping around the curved middle line. Overlaps up to 0.1 mm are not counted. Nothing in the frame's sides or the backing.
- Never an error; smaller tops and smaller waists counted and said after saving.
- One valid solid per element, checked after reading the STEP back.
- Shaping off: files, names and command lines as before. On: only the STEP changes, its name gets the shaping seed after the others.
- `core/` standard library only; generator copies exact; manifest updated. The window stays usable at 930 x 640.
- No subagent and no full test run without asking. No commit unless asked. Branch `framed-art`.

## Review Focus

- Waist 60 % with a funnel, dish or tube cluster: thin walls still make a valid solid, or the element gets less waist and is counted.
- Elements of height 0 or near 0, and wide low ones: unchanged or shaped, never a failure.
- "Follow the map" tops, standing above the element's height: no overlap after widening.
- Curved elements with a wide top: no fold on the inside of the bend, no overlap, nothing in the frame.
- About 180 elements with curving and shaping: the build ends; its time and file size are reported.

## Tasks

- [x] **1. Draws and profile** - `core/shaping.py`: what each element asks, the width at every height, the report line and its note; generator copy. Tests of the profile and the draws.
  - Detail: `asked()`, `Profile(level, neck, top)` with `width(t)`, `phase(t)`, `profile(level, waist, top)`; copy
    `f13_shaping.py`; tests `tests/test_shaping.py`.
- [x] **2. Reshaping a solid** - the surfaces of a finished solid moved by the profile, with and without an arc; knots where the width changes; validity, volume and STEP read-back checks. This is the risk of the feature: real solids with every top shape.
  - Detail: `f11_bend.bend(solid, arc, axis, profile, height)`. The volume a move must give is now summed over a fine mesh of
    the original solid (a coarse one was 3 % off on domes), for bends too. All nine top shapes reshape, straight and curved;
    of 180 tries only one rounded element failed (a self-crossing edge). A cut thinner than the tolerances of a moved solid
    comes back empty: tests cut 0.4 mm slabs. Tests `tests/test_reshaping.py` (about 8 minutes).
  - Next for task 3: `f14_waisting.py` `decide(bodies, arcs, wishes, opening, side_depth)`; `f11_bend.transform_all` replaces
    `curve_all`: a failing solid first gets half the shaping, then none, then loses its arc. Tests `tests/test_waisting.py`.
- [x] **3. Who gets how much** - after the curves, each element's top and waist against its neighbours and the frame, outside first; less when a solid cannot be made. Tests on real pavings.
  - Detail: `f14_waisting.py` (waists first, then wider tops, outside first, by bisection), `f11_bend.transform_all`; tests
    `tests/test_waisting.py`.
- [x] **4. Settings and screen** - parameters in "Transformation", command line, STEP name, "New waists" and its seed, the counts after saving. Real runs of the generator; screen tests with real fonts.
  - Detail: `SHAPING_KEYS` in the catalogue, on the model command line only when on; button "New waists"; tests
    `tests/test_shaping_model.py` (about 4 minutes). A real run found two nearly level tops crossing between the rows of
    sample points (16 mm3): the shaping planner now has extra rows just under every top (`UNDER`).
- [x] **5. Check and docs** - about 180 elements: validity, overlaps between solids, build time and file size, how wide the tops get, a picture of real output; README, CLAUDE.md. Ask before any full test run or reviewer.
  - Detail, about 184 elements (flat, geometric, funnel, tube cluster) and 124 loose ones: every element one valid solid
    after read-back, nothing into a side or behind the backing; largest common volume of two elements 0.8 mm3 shaped,
    1.6 mm3 curved and shaped. Build 6-31 s off, 27-83 s shaped, 31-135 s curved and shaped; file 4-19, 10-45 and
    12-48 MB. Tops, fitted flat cells: median 100 % of the foot, at most 105 % but for one; loose (3 mm): median 106 %,
    66 of 123 over 105 %, up to 150 %. Waists: median 71-72 % (30 % asked); at most 3 smaller than asked. A cut thinner
    than about 0.5 mm through some shaped solids comes back empty in CadQuery (as do a few common volumes of two of
    them, then sampled); the solids looked at have closed meshes of the exact volume, and 2 mm cuts work.
