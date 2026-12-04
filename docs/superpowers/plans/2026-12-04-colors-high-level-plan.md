# Colors Implementation Plan (high level)

> Way of working of this project: each task is detailed just before it is executed, tested with its own tests only, then marked done here.

**Goal:** the group "Colors": a long list of swatches made from a filament library, every element in one of the chosen swatch's colors, shown on screen and saved in the files.

**Architecture:** `core/colors.py` (standard library, copied into the generator folder) reads the library, works out vividness, builds the swatch list and gives every element its color. The app builds the list and passes the chosen filaments to the generators on their command line. The swatch list is a new widget of the framed art form.

**Tech Stack:** Python 3.14, PySide6, CadQuery 2.8 (generator only), pytest, `.venv`.

**Spec:** `docs/superpowers/specs/2026-12-04-colors-design.md`

## Global Constraints

- Colors off (default) or on; count 1-6 (default 4); vividness any (default), muted, pastel, vivid, deep, earthy; shininess matte (default), normal, silk, metallic.
- No random draw in the swatches: same library and choices, same list in the same order. Only the color map has a seed.
- Only filaments of the chosen shininess and vividness; white, grey and black go with every vividness, at most one in a swatch.
- Every element wholly one color; color by color map (default; style curved bands, 8 regions), height or curving (the amount asked).
- Library: CSV `name, #RRGGBB, finish`; sample of about 150; `filaments.csv` in the settings folder replaces it.
- With colors off the screen and the files are as before. The window stays usable at 930 x 640.
- `core/` standard library only; generator copies exact; manifest updated.
- No subagent and no full test run without asking. No commit unless asked. Branch `framed-art`.

## Review Focus

- A user list with bad lines, repeated names, commas or quotes in names, an Excel byte order mark, or nothing usable: skipped or the sample, said, never a crash.
- A tiny user list (3 filaments): the longest possible count is used and said; no theme invented from far colors.
- A remembered swatch or choice that the library no longer offers: the first swatch, no error.
- Color by curving with curving off or randomness 0, and by height with equal heights: one color, said where the spec asks.
- About 180 elements with 6 colors: nothing to wait for on screen; every STEP element carries its color.

## Tasks

- [x] **1. The filament library** - `core/colors.py`: reading the CSV, bad lines, vividness; the sample data file; the user's file winning. Tests `tests/test_filaments.py`.
  - Detail: `Filament(name, color, finish)`, `parse_library(text) -> (filaments, problems)`, `load_library(sample, user) -> Library(filaments, user, problems)`,
    `oklch(color)`, `is_neutral(color)`, `vividness(color) -> frozenset`, `suits(filament, vividness)`. Sample in `app/assets/filaments.csv`. 154 sample filaments; 18 tests pass.
- [x] **2. The swatch list** - nature themes with their wished colors, the harmonies per hue family, the filters, order light to dark. Tests: dozens on the sample for the usual choices, determinism, themes left out, small libraries.
  - Detail: `Swatch(name, group, filaments)`, `SwatchList(swatches, count, asked)`, `swatches(filaments, count, vividness, finish)`,
    `chosen(list, name)`; tests `tests/test_swatches.py`. Rulings: a theme's wishes are shifted towards the chosen vividness
    (a pastel forest is a forest in pastels); no harmony family of greys, as a swatch takes one grey at most. 38 themes; on the
    sample, 4 matte of any vividness give 80 swatches; narrow choices few (metallic pastel or vivid: not even 4 colors).
- [x] **3. Which element gets which color** - color map (regions of the height map styles), height bands, bands of the asked curving. Tests on real pavings.
  - Detail: `plan_color_map`, `by_map`, `bands`, `element_colors`, `one_color_note` in `core/colors.py`. 143 color tests pass.
- [x] **4. Files** - catalogue settings (a new text kind for the swatch name), command line, names, the `colors.csv` beside each file, SVG fills, STEP colors, generator copies and manifest. Real runs of both generators, colors read back from the STEP.
  - Detail: parameters get conjunctions in `when` (`a=x&b=y`), kind "text" and `hidden`; `swatch` (name) and the hidden
    `swatch_filaments` carry the choice; `catalogue.paint_of(p)` is the one `--paint` argument; `colors.painted`, `list_text`,
    `ink`; names end in " in <swatch>[-color seed]". Tests `tests/test_color_files.py`; 13 pass.
- [x] **5. Screen** - the Colors group, the swatch list widget, "New colors", the third view, the summary. Screen tests with real fonts.
  - Detail: `app/swatch_list.py` is the field of "swatch" (`ParamForm(..., fields=)`); `FrontView.set_colors`; the third radio
    button "Colors". Rulings: the picture's smallest height went from 130 to 80 px so that the summary fits at 930 x 640; the
    list's note is given its wrapped height (it slid over the list in a wide window). The targeted screen tests pass.
- [x] **6. Check and docs** - about 180 elements, a picture of real output and of the screen, the number of swatches per choice on the sample; README, CLAUDE.md. Ask before any full test run or reviewer.
  - Detail: 185 elements, 6 colors: a change shows within 0.35 s, the SVG takes 2 s and the STEP 6 s (flat tops), all 185
    elements colored. Swatches at 4 colors (any, muted, pastel, vivid, deep, earthy): matte 80, 56, 17, 39, 47, 29; normal 79,
    16, 38, 52, 48, 5; silk 69, 12, 9, 25, 3, 5; metallic 45, 35, 2 (of 2 colors), 2 (of 3 colors), 21, 12. The installer
    ships `app/` whole, the sample library included. An outdated test of the model builder (since curving) was corrected.
