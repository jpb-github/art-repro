# Print files for opaque printing: high-level plan

> **For agentic workers:** executed inline, one task at a time, as `CLAUDE.md` says: detail the task in this file, execute it,
> run ONLY its targeted tests, mark it done, go to the next. No subagents without asking. Commit and push only when asked.

**Goal:** from the Generate dialog, write one 3MF file per single-color printer plate, with every element's number engraved
under its foot.

**Architecture:** the print settings are a "Fabrication" group of the form and parameters of a new part `framed_art_print`.
Its script `build_print.py` builds the same finished solids as `build_model.py`, engraves them, arranges their footprints and
writes a folder of 3MF files with `plates.csv`.

**Tech stack:** CadQuery (solids, mesh), numpy (footprints, packing), `zipfile` (3MF), PySide6.

**Spec:** `docs/superpowers/specs/2026-12-05-print-opaque-design.md`

## Global constraints

- `core/` is standard library only. Engraving, footprints, packing and 3MF are generator scripts; `numpy` goes into
  `requirements.txt`.
- At least 5 mm between footprints, from the bed edges and from the kept-free corner; footprints at most 80 % of the bed.
- Beds: P1S 256 x 256 with the front left 18 x 28 free; Kobra 3 Max 420 x 420; custom 50 to 1000 mm.
- Engraving 0.4 mm deep, strokes at least 0.6 mm, digits 3 to 8 mm, mirrored, with a bar under the number.
- One color per plate; one 3MF per plate; meshes closed and within 0.05 mm.
- The names and command lines of the existing outputs do not change.
- After editing `generators/`: `python tools/sync_generators.py --update-manifest`.

## Review focus

1. Settings that cannot be fabricated (method "inside lighting", invalid custom bed): the print output is disabled or the
   field marked, and the 2D map and STEP still generate. (tasks 1, 5)
2. Elements that fit no plate (too big, over 80 %, height 0), including all of them: listed with the reason, no empty plate
   file, the run still ends well. (tasks 3, 4)
3. Swatch or filament names with characters a file name or XML cannot hold: valid files. (task 4)
4. Regenerating into an existing print folder with fewer plates: no old plate remains, the user's other files do. (task 5)
5. Curved or waisted elements: the footprint holds the whole lean, and the engraved solid is still one valid solid. (tasks 2, 4)

## Changed while building

The real run showed that the boolean cut of the number fails on some bent solids. `engrave(vertices, triangles, element) ->
(vertices, triangles, reason)` now works on the mesh; `f17_threemf.filled` closes pinholes.

Then, asked by the user: the plates are STEP files and the slicer makes the meshes. `f17_threemf.py` is gone;
`engrave(shape, element, moved) -> (shape, reason)` cuts the solid, or the element as it was before bending and bends it again.

## Tasks

- [x] **1. Fabrication settings.** `core/printers.py` (new: the printer table, `bed_of(params)` -> width, depth, kept-free
  area). In `core/catalogue.py`: `print_method` ("opaque", "inside lighting (later)"), `printer`, `bed_width`, `bed_depth`
  (only for custom), the group "Fabrication" last in `FRAME_SECTIONS`. They stay off the command lines of the 2D map and the
  STEP and do not hide the cells.
  Done when: tests show the group, its memory, the custom fields appearing, and unchanged names and command lines.

  Detail: `core/printers.py`: `METHODS`, `PRINTERS`, `CUSTOM = "custom"`, `bed_of(p) -> Bed(width, depth, keep_width,
  keep_depth, short)`. `PRINT_KEYS = ("print_method", "printer", "bed_width", "bed_depth")`; the bed sizes are lengths
  (50mm to 1000mm, default 300mm, row "Bed", `when="printer=custom"`). Tests in the new `tests/test_print_settings.py`.
- [x] **2. Engraving.** `generators/.../f15_engrave.py`: stroke digits and bar, size and place from the element's room,
  `engrave(solid, element) -> (solid, done)`, every result checked.
  Done when: real solids show the number removed from the foot only, mirrored, within the limits; a tiny or too low element
  comes back untouched.

  Detail (replaces `(solid, done)`): `layout(number, room) -> (height, stroke, rects) | None` in reading coordinates round
  the origin; `on_foot(element) -> rects | None` mirrored in x at the element's label (y negated, as the solids are built);
  `engrave(shape, element) -> (shape, reason)`, reason "" or `NO_ROOM` / `TOO_LOW` / `CUT_FAILED`. Seven-segment digits,
  stroke max(0.6, 0.12 h), digit 0.55 h wide, 0.4 mm kept to the room; the cut is accepted when it is one valid solid and
  removed the strokes' area x 0.4. Tests in `tests/test_engraving.py`.
- [x] **3. Footprints and plates.** `generators/.../f16_plates.py`: footprint grid from a mesh, packing per color as the spec
  says, unplaced elements with their reason. numpy only, no CadQuery.
  Done when: tests with made-up shapes show the 5 mm, the edges and corner, the 80 %, one color per plate, nesting of two
  concave shapes closer than their rectangles, and the same result twice.

  Detail: `footprint(xy, triangles) -> (mask, x0, y0)`, 1 mm cells marked from points sampled every 0.4 mm on the triangles;
  `pack(items, bed) -> (plates, unplaced)` with `Item(key, group, vertices, triangles)`, `plates = [(group, [Place(key,
  angle, dx, dy)])]` (rotate by angle round the origin, then shift), `unplaced = {key: TOO_BIG | TOO_FULL}`. Free places by
  FFT correlation with the plate's forbidden cells; cells nearer than 5.5 mm are forbidden (the half is for the sampling);
  the 80 % counts footprint cells, so it errs on the safe side. Tests in `tests/test_plates.py`.
- [x] **4. The print generator.** `generators/.../f17_threemf.py` (mesh to 3MF) and `build_print.py`: the finished solids
  (shared with `build_model.py` by moving that step into a function), engraving, plates, the folder with 3MF files and
  `plates.csv`; part `framed_art_print` in the catalogue, whose one output is that folder; manifest updated.
  Done when: a real run writes closed meshes at the packed places with names and colors, with and without colors and with
  curving; `build_model.py` gives the same result as before.
- [x] **5. Dialog and saving.** `app/outputs.py`, `app/generate_dialog.py`: "Print files (3MF plates)" replaces "Fabrication
  files (later)", disabled with a note for "inside lighting". `core/jobs.save_files` saves a folder, all or nothing, removing
  the old `.3mf` and `plates.csv` of an existing one; the window asks about replacing it and logs what was left out.
  Done when: `tests/test_generate.py` covers these and passes.

  Detail: `outputs.PRINT = "print"`, `print_missing(params) -> str`; `save_files` takes folders among its files (the returned
  list names the top-level targets; an existing folder is a conflict; its old `.3mf` and `plates.csv` go after the copy).
  `build_print.py` also prints the tops, curves and shapes lines, so the window can say them when only the print files run.
- [x] **6. Docs and check.** `README.md`, `CLAUDE.md`; one real generation from the window for P1S with colors.
  Done when: the targeted tests of tasks 1 to 5 pass together and the files are there for the user to open in a slicer.
