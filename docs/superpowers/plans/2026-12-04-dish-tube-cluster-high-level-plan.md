# Dish and Tube Cluster Implementation Plan (high level)

> Way of working of this project: each task is detailed just before it is executed, tested with its own tests only, then marked done here.

**Goal:** two more element top shapes, "dish" and "tube cluster" (funnels sharing walls), built in the STEP model.

**Architecture:** as for the other shapes: names and random draws in `core/tops.py` (standard library, copied into the generator as `f07_tops.py`), including where the cups of an element are and their mouth outlines, which are plain geometry; the solids in `f08_shapes.py`, reusing its inset, funnel check and STEP read-back; the form follows from the catalogue.

**Tech Stack:** Python 3.14, CadQuery 2.8 (generator only), PySide6, pytest, `.venv`.

**Spec:** `docs/superpowers/specs/2026-12-04-dish-tube-cluster-design.md`

## Global Constraints

- Shape names "dish" and "tube cluster"; both random: New tops enabled, tops seed in the STEP name.
- Settings (default, range): dish depth 7 mm (0.5-100), rim 1.2 mm (0.4-10); cup size 10 mm (3-40), wall 1.2 mm (0.4-5), cup depth 12 mm (1-100). Only the chosen shape's settings are shown.
- Neither shape goes deeper than 70 % of the element's height; the rim and wall tops stay flat at the height; walls and rims nowhere thinner than 70 % of the asked width.
- Never an error: reduced or left flat, counted. A narrow cup that is shallower is not "reduced".
- One valid solid per element, checked after reading the STEP back; a cut is never trusted without checking what is gone.
- `core/` standard library only; generator copies exact; manifest updated.
- No subagent and no full test run without asking. No commit unless asked. Branch `framed-art`.

## Review Focus

- Concave outlines (randomness 100) and loose cells: cups and dish never break the side walls.
- Elements of height 0 or near 0: a flat face or a flat solid, no failure.
- Settings far larger than the element (cup size 40, wall 5, rim 10, depth 100): one cup, reduced or flat, counted.
- Settings giving very many cups (cup size 3 on a large frame): the build still ends, and its time is reported.
- An invalid value of a hidden shape's setting neither blocks nor changes the files.

## Tasks

- [x] **1. Parameters and cups** - shape names, settings and command line in `core/tops.py` and the catalogue, the draws (dish low point, cup places and mouth outlines), generator copy. Tests `tests/test_tops.py` (cups inside the outline, walls kept, same seed same cups), parts tests.
  - Detail: `low_point(seed, number, peak, room)`; `cups(seed, number, inner, size, wall)` returns (cell polygons, limited): places spread evenly over the area inside the outer wall (seeded, relaxed, then jittered), each cell the part nearer to its place, half a wall back from its neighbours, also on concave areas; `rounded(polygon, points)` gives the mouth. Ruling: at most 150 cups in an element (a size of 3 mm on a large frame would ask for thousands); such an element gets larger cups and counts as reduced. New keys `top_dish_depth`, `top_rim`, `top_cup_size`, `top_wall`, `top_cup_depth`.
- [x] **2. Dish** - the solid in `f08_shapes.py` with its fallbacks. Real STEP runs.
  - Detail: a smooth loft through copies of the rim's inner outline (one spline), shrunk towards the low point and lowered as a
    parabola; the lines from the rim to the low point must stay inside the element (else another low point); what is gone is
    compared with the volume of that bowl and the solid read back from STEP.
- [x] **3. Tube cluster** - the cups cut and checked one by one, with retries and counting. Real STEP runs.
  - Detail: every cup is a loft from its rounded mouth (a spline) to a small copy of it, checked to keep the walls (70 %) before
    it is built; the cups of an element are cut together and the volume gone compared with theirs, else one at a time, each
    checked; the element is read back from STEP. Found and fixed: CadQuery's Volume() is up to 10 % off on a cup's walls, so
    the checks integrate precisely; a mouth that would thin a wall is drawn in a little; the inner outline of a very large
    element (about 900 mm round) needs more points, which the funnel gains too.
- [x] **4. Screen** - settings shown per shape, New tops and the name, the note after saving. Screen tests with real fonts.
  - Detail: the form, the button and the note follow from the catalogue and `RANDOM_SHAPES`; tests added for the two shapes,
    and the form's width checked with their longest row. 175 tests pass with real fonts.
- [x] **5. Check and docs** - both shapes at about 180 elements (default and concave geometric): validity after read back, build time and file size, a picture of real output; README, CLAUDE.md. Ask before any full test run or reviewer.
  - Detail: at 183 and 184 elements every element is one valid solid after reading back. Dish 53 and 56 s, 29 and 31 MB (concave:
    2 left flat). Tube cluster 132 and 103 s, 63 and 64 MB (concave: 2 reduced), below the design's estimate. Found and fixed: a
    dish made shallower than asked by the 70 % rule was not counted as reduced, as the design says it is. No full test run and
    no independent review.
