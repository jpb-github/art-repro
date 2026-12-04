# Backing and Frame Colors Implementation Plan (high level)

> Way of working of this project: each task is detailed just before it is executed, tested with its own tests only, then marked done here.

**Goal:** six paint colors for the backing that follow the chosen swatch, and four finishes for the frame, shown on screen and saved in the files.

**Architecture:** `core/colors.py` (copied into the generator folder) computes the six choices from a swatch's filaments. The catalogue puts the chosen paint color into the one `--paint` argument. The form gets a second custom field, a list of six chips.

**Tech Stack:** Python 3.14, PySide6, CadQuery 2.8 (generator only), pytest, `.venv`.

**Spec:** `docs/superpowers/specs/2026-12-04-backing-color-design.md`

## Global Constraints

- Always six choices: White (#FFFFFF), Black (#000000), Harmony light, Harmony dark, Contrast light, Contrast dark; a swatch without any hue: Warm light, Warm dark, Cool light, Cool dark instead of the four.
- Nothing random. Default and Reset: White. The choice is remembered and kept by its place when the swatch changes.
- Colors off or no swatch: screen, files, names and command lines as before.
- Only the view "Colors" paints the backing; the grey views keep the wood.
- Files: SVG fill, STEP solid "Backing", `colors.csv` line `backing,<name> paint,#RRGGBB,paint`, " on <choice name>" in the names.
- Frame: White (#FFFFFF), Black (#000000), Light wood (default, as today), Dark wood (about #6B4A2F); works with colors off, shows in every view; SVG, STEP sides, `colors.csv` line `frame,<choice>,#RRGGBB,frame`, " <choice> frame" in the names. Light wood changes nothing.
- The window stays usable at 930 x 640. `core/` standard library only; generator copies exact; manifest updated.
- No subagent and no full test run without asking. No commit unless asked. Branch `framed-art`.

## Review Focus

- A swatch of opposite hues, or of three hues: one of its hues is taken, never a hue in between.
- A swatch of one filament, white or black included: six choices, no error.
- White or black backing under elements of the same color: the element outlines and numbers stay visible.
- A dark or red backing: the red contour and the outlines on screen and in the SVG can still be seen.
- A remembered choice from before this change, or colors switched off and on: White, or the choice as it was.
- A black or dark frame: mitre lines, outlines and groove dashes are still seen.

## Tasks

- [x] **1. The six colors** - from the filaments of a swatch: main hue, light and dark, screen gamut, the swatch without hue. Tests on hand-made swatches and on every swatch of the sample library.
  - Detail: in `core/colors.py`: `BACKINGS` (the six choice keys), `Backing(choice, name, color)`, `screen_color(light, chroma,
    hue) -> "#RRGGBB"`, `main_hue(filaments) -> float | None`, `backings(filaments) -> 6 Backing`, `backing_of(filaments,
    choice)`. Tests `tests/test_backing_colors.py`.
- [x] **2. Files** - both settings, the command lines, names, SVG fills and lines, STEP colors of the backing and the sides, the `colors.csv` lines, generator copies and manifest. Real runs of both generators with colors on and off, the colors read back.
  - Detail: `core/frame_rules.py`: `FRAME_COLORS`, `FRAME_DEFAULT`, `front_styles(frame, backing)` (fills and line colors, for
    the SVG and the screen), `svg_text(..., frame=, backing=)`. Parameters `frame_color` and `backing_color`; `paint_of` gets
    "backing" and "backing_name"; `--frame-color` only when not light wood; `colors.list_text(..., extra=)`. Tests
    `tests/test_backing_files.py`.
- [x] **3. Screen, check and docs** - the frame list, the six backing chips under the swatch list, the frame in every view, the backing in the Colors view, the summary; layout at 930 x 640 with real fonts; pictures on a light and a dark backing and frame; README, CLAUDE.md.
  - Detail: `app/backing_list.py`; `FrontView.set_finish(frame, backing)`; tests `tests/test_backing_screen.py`. A form field of the caller may now stand for a choice too. A paving without any cell with colors on now writes its list (it failed before). At 930 x 640 the longer summary leaves the picture small.
