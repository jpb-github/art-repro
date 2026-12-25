# Drill crosses: high-level plan

Spec: `docs/superpowers/specs/2026-12-25-drill-crosses-design.md`. Status: approved by the user; both tasks done.

**Goal:** the drawing has a cross at the LED place of every element, with the numbers still readable.

**Way of working** (project rules): each task is detailed here just before it is done, then done in this session, with only
its targeted tests, and marked done. No commit unless asked.

## Global constraints

- Cross: two black lines, 4 mm each, 0.3 mm thick, at `core.wiring.led_place(element)`.
- Number touching its cross: just below it, 0.5 mm gap, at most 8 mm, at least 2 mm.
- `core/frame_rules.py` does not import the wiring; `core/` stays standard library only.
- The view on screen does not change; no new setting or output file.
- A change in `core/` goes into its copy in the generator (`f01_rules.py`, `f05_elements.py`), then
  `python tools/sync_generators.py --update-manifest`.

## Review focus

- A concave element whose centroid is outside: the cross is at the label point, the number below it.
- An element whose centroid is near, but not at, the label point: the number must not touch the cross.
- A very small element: the number is 2 mm, never zero or negative.
- A number with a color letter (wider): still clear of the cross.
- No elements (only the frame and contour): the drawing is as before.

## Tasks

- [x] **1. Numbers beside the crosses** (`core/elements.py`, `f05_elements.py`): `numbers_of` takes the cross places and
  moves the numbers that would touch theirs. Tests in `tests/test_elements.py`.
  - Interface: `numbers_of(elements, largest=NUMBER_MM, letters=(), crosses=())`, `crosses` one (x, y) per element in
    their order; `CROSS_MM = 4` and the same (text, (x, y), size) out. Without crosses: as before.
  - A number touches when its box (0.6 of the size wide per character, 0.72 high) meets the 4 mm square of the cross.
  - Moved: centred on the cross in x, top 0.5 mm below the cross, the largest size from 2 to 8 whose box lies in the
    outline (found by halving).
  - Tests: moved and clear in a square, also with a color letter; a cross far away changes nothing; 2 mm in a very small
    element; no number touches its cross in real pavings.
- [x] **2. Crosses in the drawing** (`core/frame_rules.py`, `f01_rules.py`, `build_front_view.py`): `svg_text` draws the
  crosses it is given and the generator passes the LED places. Manifest, README and `CLAUDE.md` updated. Tests in
  `tests/test_frame_rules.py` and `tests/test_framed_art_parts.py` (same places as the wiring diagram), plus
  `tests/test_bundle_manifest.py` and `tests/test_wiring.py`.
  - Interface: `svg_text(f, beziers=None, cells=(), numbers=(), crosses=())`; `CROSS_MM = 4` and `CROSS_LINE = 0.3` in
    `frame_rules` (a test keeps `CROSS_MM` equal to the one of `elements`). Each cross is two black `line` elements,
    before the numbers.
  - `build_front_view.py`: `crosses = led_place` of every element, given to both `numbers_of` and `svg_text`.
  - Tests: two 4 mm lines per place, none without places; the generated SVG has its crosses at the places of the strand
    of the wiring diagram, with the numbers moved.

This builds on the wiring diagram work, which is not committed yet (`core/wiring.py`).
