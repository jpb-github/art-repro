# Paving contour: design

Date: 2026-12-03. Status: approved by the user; implemented. Builds on `2026-12-03-framed-art-design.md`.

## Change of 2026-12-03: concave segments

Asked by the user after the first build: segments may be concave, to add randomness. This replaces "no inflection points" and
"convex" everywhere below; the contour stays smooth, closed and without loops.

- After the convex control polygon is drawn, some control points (about half, never two neighbours, at least one) are pushed
  towards the line joining their neighbours, and past it at high randomness: depth = randomness / 100 x (1 to 3), 1 being that
  line. Up to about a third of the randomness the curve stays convex.
- The pushes are reduced until the curve, seen from the middle of the control points, always goes round the same way, so it
  cannot cross itself.
- Concave shapes fill less: at randomness 100 the default 50 % does not fit about 4 seeds in 10 with 5 segments, 1 in 10 with 8,
  none with 16 or more (200 seeds each).
- Same seed gives a different shape than in the first build.

## Intent

The Coral wall art (`WORKLOG.md`) will get a partial paving on the front face of the backing, whose elements are later extruded
into the 3D model. This step makes only the **contour** that bounds the paving: a smooth closed spline, roughly centred in the
frame, different at each run and reproducible from its seed.

## Goals

- A contour generator controlled by the number of segments, the approximate share of the canvas covered, a randomness level and
  a seed.
- The contour shown live in the front view, with the seed on screen; "2D view" and "3D model" save exactly the shape on screen.
- No cache for the framed art outputs.

## Non-goals

The paving itself, its elements and their extrusion; LED positions; several contours; editing the shape by hand; concave
shapes; changes to Drawer Blocks (it keeps the cache).

## Constraints from the request

Smooth, closed, no loops, no inflection points (so the contour is convex everywhere). Randomness 0 is almost circular; 100 gives
a lot of variation of curvature between the lobes.

## Parameters (new, both framed art parts)

| Name | Form line / field | Default | Range | Meaning |
|---|---|---|---|---|
| `segments` | Paving / Segments | 8 | 5 to 24 | number of spline segments (one control point each) |
| `coverage` | Paving / Cover % | 50 | 10 to 75 | area inside the contour, in % of the visible opening (264 x 164 by default) |
| `randomness` | Shape / Random | 40 | 0 to 100 | 0: near-ellipse; 100: strongly uneven curvature |
| `seed` | Shape / Seed | drawn | 0 to 999999 | whole number that fixes the random draw |

## The shape

- A closed **uniform cubic B-spline** with one control point per segment. The control polygon is convex: its turning angles and
  edge lengths are 1 plus or minus a random deviation (up to 0.85 at randomness 100), then adjusted so the polygon closes with
  every edge positive; when a draw cannot, all deviations are reduced until it can. A convex control polygon gives a convex
  curve: no loops, no inflection, curvature continuous.
- The shape is stretched to the proportions of the opening (its bounding box has the opening's aspect ratio), scaled to the
  requested area, and centred (bounding box centre on the frame centre). At randomness 0 it is therefore close to an ellipse,
  not a circle: a circle could cover at most about 49 % of the default opening.
- It keeps at least 2 mm from the inner faces of the sides. If the requested coverage does not fit for this seed, the shape is
  made as large as fits and the screen says so ("asked 70 %, this shape fits 64 %"). It is not an error.
- Same seed and same parameters give the same contour. Only `random.Random(seed).random()` is used.
- A draw is also rejected (deviations reduced) when a turning angle reaches 180 degrees, which could happen with few segments.
- An opening too small to leave anything inside the 2 mm margin is refused, with the message under Border.
- In the catalogue `seed` defaults to 0; the tab replaces it with a drawn value.

## Seed

- A new seed is drawn at each app launch and by a new **New shape** button. It is shown in the Seed field.
- Typing a seed brings that shape back. The seed is not remembered between launches; the other new values are.
- "Reset to defaults" resets the other fields and keeps the seed.
- Changing another parameter keeps the seed (the shape changes with the parameter).

## View, files, cache

- Front view and SVG: the contour as a continuous line in the accent colour over the backing, drawn as exact curves. No text in
  the SVG.
- The line under the view adds: seed, coverage obtained and its area in cm².
- STEP: besides the five solids, a flat face named **Paving contour** lying on the front face of the backing (zero thickness),
  bounded by the same B-spline, ready to be extruded later.
- File names carry the seed: `Framed Art front 300x200 seed 482913.svg`, `Framed Art 300x200x50 seed 482913.step`.
- The two framed art parts are never looked up in or stored in the cache: every click runs the generator. "Save again" still
  works for the last result; its temporary files are removed when replaced and when the app closes.

## How it is built

- `core/frame_contour.py` (standard library): the control points from (frame, segments, coverage, randomness, seed), the Bezier
  segments of the curve, the area obtained.
- The generator folder gets an exact copy of it (a test keeps them equal); both scripts take `--segments --coverage
  --randomness --seed`; manifest updated.
- `core/catalogue.py`: the four parameters and a per-part "not cached" flag; `core/jobs.py` honours it.
- `app/framed_art_tab.py`, `app/front_view.py`, `app/main_window.py`: seed, New shape button, drawing, cleanup on close.

## Approaches considered

1. **B-spline with a convex control polygon (chosen by the user)**: exactly the asked segments, convex by construction, the same
   curve in view, SVG and STEP; smoothing softens variation.
2. Random positive curvature integrated into a curve: most direct control of curvature; the CAD spline would only approximate it.
3. Spline through random points, redrawn until convex: simple; rejections tame high randomness.

## Checked before writing (throwaway script)

150 seeds each for 5 to 24 segments: the largest coverage that fits is about 75 % at randomness 0, typically 70 to 74 % at 100
with 8 or more segments, and as low as about 43 % for some seeds with 5. The ratio of largest to smallest curvature is about 4
at randomness 0 (that of the ellipse) and typically 30 or more at 100. OpenCascade holds the same periodic B-spline (areas agree
within 0.01 %), and a flat face with that name survives the STEP export.

## Tests

Contour: determinism, convexity (curvature of one sign, one turn) over many seeds and the extremes, area equal to the asked
coverage when it fits, clamping, margin, randomness 0 close to an ellipse and 100 clearly more uneven. Parts: new names and
arguments, no cache entry, two runs both generate. Generators run for real: the SVG holds the curve; the STEP has five solids
and the face, its area matching. Tab: new seed at launch and on New shape, typed seed reproduces, summary line.

## Left to the builder

Names inside the modules, line widths, wording, layout details.
