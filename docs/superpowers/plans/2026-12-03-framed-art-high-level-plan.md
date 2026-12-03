# Framed Art Implementation Plan (high level)

> Way of working of this project: each task is detailed just before it is executed, tested with its own tests only, then marked done here.

**Goal:** the Framed Art tab: a form for the wooden frame and its backing, a live front view, "2D view" saving an SVG and "3D model" saving a STEP file made with CadQuery.

**Architecture:** rules and front view shapes in `core/frame_rules.py` (standard library only); a bundled generator folder with an exact copy of the rules and two scripts (SVG, STEP); two catalogue parts with the same parameters go through the normal runner, cache and save flow; the tab draws the view from the rules module directly.

**Tech Stack:** Python 3.14, PySide6, CadQuery 2.8 (generator script only), pytest. Libraries go in `.venv`.

**Spec:** `docs/superpowers/specs/2026-12-03-framed-art-design.md`

## Global Constraints

- All dimensions in mm. Defaults: frame 300 x 200, border 18 thick x 50 deep, backing 6, groove 6, space behind 15, backing play 0.5 per side.
- Default result: opening 264 x 164, backing 275 x 175, 29 in front of the backing, 15 behind it.
- Axes: x = width, y = depth with 0 at the front, z = up.
- Output names: `Framed Art front 300x200.svg`, `Framed Art 300x200x50.step`.
- `core/` imports nothing outside the standard library and never `app/`. Only `build_model.py` imports CadQuery.
- `app/theme.py` stays unchanged. No release, no commit unless asked.
- Requirements resolve (pip dry run, 2026-12-03) for Python 3.11, 3.12, 3.13 and 3.14 on win_amd64.

## Review Focus

- Border so thick that no opening is left, in width or height: error under Border, never a negative size or a crash.
- Rear space plus backing as large as the depth, or a groove as large as the border or not larger than the play: error under that field, nothing written.
- Rear space 0 (backing flush with the back): still a valid model.
- Equal requests written differently ("30cm", "300") share one cache key and one output name.
- A generator given an impossible request prints `FAILED: ...` (exit 1) and leaves no partial file.

## Execution notes

- Ruling: executed in this session on `master`, without commits, worktree or the commit-based ledger scripts — CLAUDE.md says commit only when asked; this file is the ledger — cost if wrong: changes are separated only by the working tree.

- Ruling: "Space behind" has its own form line (Behind / Space) instead of sharing the Backing line — three fields were clipped in the smallest window — cost if wrong: one more line in the form.

- Ruling: the smallest-window test is skipped on the offscreen platform (no fonts) and run with `QT_QPA_PLATFORM=windows`; the two columns of the card are equal (1:1, Drawer Blocks has 3:4) — cost if wrong: a clipped form goes unnoticed by the default test run.

## Task 1 detail

`core/frame_rules.py`: `PLAY = 0.5`; `FrameError(param, message)`; `Frame` (the seven inputs plus `opening_w`, `opening_h`, `backing_w`, `backing_h`, `front_space`, `backing_y`); `plan_frame(*, width, height, border, depth, backing, groove, rear_space) -> Frame`; `Shape(kind, points, closed, dashed)` in mm with x right and y down from the top left corner; `front_view(frame) -> list[Shape]` (kinds `frame`, `backing`, `mitre` x4, `groove`, `edge`; the last two dashed); `svg_text(frame) -> str`.

## Task 2 detail

Catalogue: `FRAME_LENGTHS` (the seven names), `frame_of(params) -> Frame` (maps `FrameError` to `ParamError`), parts `framed_art_front` (label "Framed Art front view") and `framed_art_model` (label "Framed Art 3D model"), tab `framed_art`, group "Wall art". Scripts take `--width ... --rear-space --out`.

## Task 3 detail

`build_model.py`: `build_solids(frame) -> dict[name, cq.Solid]` (each side a mitred trapezoid extruded along y, the groove box cut from it; the backing a box), exported as a `cq.Assembly` with those names and wood colours; written to a temporary name and renamed.

## Task 4 detail

`FrontView.set_frame(frame)`, `.set_message(text)`, `.has_view()`. `FramedArtTab`: `generate_requested(part, params)`, `form`, `view`, `summary_label`, `front_button` ("2D view"), `model_button` ("3D model", primary), `reset_button`, `set_busy(busy)`; form remembered as `framed_art`. `MainWindow.framed_art_tab`; `test_main_window.py` expects both tabs.

## Tasks

- [x] **1. Rules** - `core/frame_rules.py`: validation (`FrameError(param, message)`), derived sizes, the front view shapes, SVG text. Tests `tests/test_frame_rules.py`: default sizes, every refusal, rear space 0, shapes and SVG size.
- [x] **2. Parts and 2D generator** - parameters and parts `framed_art_front`, `framed_art_model` in `core/catalogue.py`; `generators/FramedArt/skills/framed-art-generator/scripts/{f01_rules.py,build_front_view.py}`; manifest. Tests: copy equal to core, names and canonical values, command line writes the SVG, `FAILED` on a bad request.
- [x] **3. 3D generator** - `build_model.py` (CadQuery: four mitred grooved sides and the backing, named, coloured, STEP); `cadquery>=2.8` in `requirements.txt`; manifest. Tests: run for real, read the STEP back: five solids, bounding box 300 x 50 x 200, no overlap, rear space 0.
- [x] **4. Tab** - `app/framed_art_tab.py`, `app/front_view.py`, wiring in `main_window.py` (`start_job`, `_set_busy`), SVG filter in `save_flow.py`, form remembered. Tests: view and summary line follow the form, an invalid field disables the buttons, each button emits its part and params.
- [x] **5. End to end and docs** - JobService + both real generators + save through the window; cache hit on the second run; a look at the real window (screenshot) and at the STEP; README, CLAUDE.md, spec state.
