# Print files for inside lighting: high-level plan

> **For agentic workers:** executed inline, one task at a time, as `CLAUDE.md` says: detail the task in this file, execute it,
> run ONLY its targeted tests, mark it done, go to the next. No subagents without asking. Commit and push only when asked.

**Goal:** with the print method "inside lighting", the print files hold every element as a hollow shell (open bottom ring)
with its removable tree support, on single-color plates, as in `output/translucent-spike/`.

**Architecture:** three new settings in the "Fabrication" group; the part `framed_art_print` (`build_print.py`) calls two new
generator scripts, `f17_hollow.py` (shell) and `f18_support.py` (tree), instead of the plain solid; arrangement, engraving and
files are those of the opaque print.

**Tech stack:** CadQuery (offset, booleans, lofts), numpy / scipy (height field, tree), PySide6.

**Spec:** `docs/superpowers/specs/2026-12-06-print-inside-lighting-design.md`
**Spike (to clean up, not to import):** `output/translucent-spike/scripts/translucent.py`, `probe.py`.

## Global constraints

- `core/` is standard library only: it holds the setting names, ranges and defaults; hollowing and supports are generator
  scripts. If `scipy` is used (griddata, Delaunay), add it to `requirements.txt` and the installer's launcher.
- Defaults: skin 1.2 mm (0.8 to 3), bottom 2 mm (1 to 5), border 5 mm (3 to 15). Tips 0.8 mm, gap 0.2 mm, branches at most
  40 degrees from vertical, base plate 0.8 mm, support one piece, inside the opening.
- With the method "opaque" the command lines, names and outputs do not change.
- A run never fails because of one element: it is left out and listed with its reason.
- After editing `generators/`: `python tools/sync_generators.py --update-manifest`.
- Real-solid tests take minutes: run them by `-k`.

## Decision after task 1 (2026-12-16, asked of the user: "Straight only")

Inside lighting is offered only with curving and shaping off; the print files are disabled otherwise, with the reason. Funnel
and tube cluster tops, and any element whose skin ends under 1 mm or whose hollow or support fails, are left out and listed.
The STEP read-back of outlines moved inwards needs a light fix (OFFSET curves; short straight edges make 6 MB per support).

## Review focus

1. Opaque outputs unchanged (names, command lines, plates) and the 2D map and STEP still generate when the method is
   "inside lighting". (tasks 2, 6)
2. Every shell: one valid solid, thinnest skin reported, never open to the outside through the walls; the support never touches
   it and lies inside the opening. (tasks 3, 4)
3. Elements that cannot be hollowed (too narrow, offset fails everywhere, cups too small): left out, listed, run still ends well,
   including when it is all of them. (tasks 1, 5)
4. Shell and support always on the same plate, same place and rotation; the footprint is the shell's. (task 5)
5. Engraved number does not cut into the opening; narrow border: not engraved, listed. (task 5)
6. Regenerating into an existing folder: old plates removed, "opaque" and "inside lighting" folders do not collide. (task 6)

## Tasks

- [x] **1. Feasibility run on the real design.** Before any app code: run the spike's build on all 102 elements of the saved
  design (flat, faceted, rounded, dish, funnel, tube cluster, curved, shaped). Count successes, failures by reason, minimum
  skins, times; look at a handful of the hardest in the preview.
  Done when: a short table in this plan says which kinds work, which fall back, and the spec's open points 1 to 5 are answered
  or turned into explicit "left out" rules. Stop and ask the user if a whole kind (for example every curved element) fails.
- [x] **2. Settings.** `core/printers.py` (or `core/catalogue.py`): `print_skin`, `print_bottom`, `print_border` (lengths,
  shown only for "inside lighting", rows in the Fabrication group, `PRINT_KEYS`), "inside lighting" no longer "(later)", the
  Generate dialog and `app/outputs.py` accept it, output names carry "inside lighting".
  Done when: tests show the fields appearing, remembered, validated, off the opaque command lines and names.
- [x] **3. Shell.** `generators/.../f17_hollow.py`: cavity (offset, then height field, then moved-down outline), opening,
  checks (valid, volume, minimum skin, STEP round trip), `hollow(solid, element, settings) -> (shell, info)` or a reason.
  Done when: real solids of each top kind give the skin asked within 0.85 x, one valid solid, or a reason; narrow outlines get
  a narrower border down to 3 mm, then are left out.
- [x] **4. Support.** `generators/.../f18_support.py`: tips, greedy tree, joint swelling retries, base plate with grip openings,
  `support(shell, solid, settings) -> (support, info)`.
  Done when: real shells give one valid support, no overlap, gap 0.14 to 0.23 mm, inside the opening, farthest unsupported span
  reported; a dish gets a tip under its low point.
- [x] **5. Build and plates.** `build_print.py` uses tasks 3 and 4 when asked: shell and support per element, number engraved in
  the bottom ring, footprint of the shell, both solids placed together, `plates.csv` columns (method, minimum skin, tips,
  support volume, reason). Colors: shell in the filament, support in the plate's color.
  Done when: a real run writes valid plates read back by name (shell and support), nothing outside the bed, left-out
  elements listed.
- [x] **6. Dialog, files and docs.** Generate dialog and `main_window.py` run it, folder name with "inside lighting", saving
  and replacing as for opaque; README user guide paragraph, `CLAUDE.md` state paragraph, `bundle_manifest.json`, sync.
  Done when: `tests/test_generate.py`-style tests pass for both methods, and the whole targeted set of tasks 2 to 5 is green.
- [ ] **7. User's print.** The user prints a plate and judges: supports out cleanly, tops clean, light shines through.
  Adjust defaults or support rules from what they report.

## Task 1 result (2026-12-06)

Spike scripts on the saved design (104 elements, 600 x 400), `output/translucent-spike/scripts/feasibility.py`, results in
`feas2-saved.jsonl` and `feas2-shapes.jsonl`. "Good" = one valid shell and support, no overlap, support inside the opening,
thinnest skin at least 1.0 mm.

| Kind (curving and shaping off, every 7th element) | Good | Notes |
|---|---|---|
| flat, oblique, faceted, beveled | 15 of 15 each | skin 1.2, farthest unsupported span at most 6.6 mm, about 100 s per element |
| follow map | 14 of 15 | |
| rounded | 13 of 15 | 2 supports failed to fuse; skin 1.2 |
| dish | 14 of 15 | one skin of 0.66; about 225 s |
| funnel | 7 of 15 | the others have a skin down to 0.37 mm (the offset gives way); about 330 s |
| tube cluster | 0 | every run over 600 s (many cups) |
| saved design as it is (dish, curved, shaped) | 0 of 104 | the offset fails on every bent solid; the fallbacks give an empty or 0 mm shell |

Found on the way: the outline moved inwards (`offset2D`) gives OFFSET-type curves that STEP cannot read back, so every
support failed its read-back check with the new design. The spike now turns them into short straight edges (0.15 mm), which
works but makes 6 MB per support: the real code must use fewer points or splines.

Consequences for the open points of the spec:

1. Curved and shaped elements: not feasible with these methods. Options: hollow before bending and bend shell and cavity
   with the same transformation (the support cannot be bent, it must come out straight); or print those opaque; or the
   inside lighting print needs curving and shaping off.
2. Funnel and tube cluster: funnel only half works, tube cluster not at all in a useful time.
3. Number on the border, tall elements, set time (about 2 min per element, 3 hours for 104 on 10 cores' worth of
   workers): not tested.

## Changed while building

Task 2: `printers.LIGHTING = "inside lighting"` (the "(later)" is gone; an old remembered value falls back to the default).
`PRINT_KEYS` gained `print_skin`, `print_bottom`, `print_border` (row "Lighting", shown only for that method; `LIGHT_KEYS`). The
print part's name gets " inside lighting" and its command line `--inside-lighting --skin --bottom --border`; opaque is
unchanged. `outputs.print_missing`: not ready (`LIGHTING_READY = False` until task 5), then "needs straight elements" when
curving or shaping is on. Tests in `tests/test_print_settings.py`.

Task 4: `f18_support.py` (`support(hollowed, settings) -> Supported`, or `NoSupport(reason)`), from the spike without rails and
without scipy. The ceiling comes from a 0.5 mm grid with bilinear reading (nearest-node reading put a tip 0.02 mm from a dish's
steep wall). The checks are in the function (one valid solid that survives a STEP file, no overlap, inside the opening, farthest
unsupported span measured); when a union breaks, joint balls are swelled differently, then tips spaced 1.2 and 1.45 times wider
are tried. `Hollowed.inner` (the outline moved in by the skin) was added to f17 for the span. On the saved design: 5 to 30 s
per element for shell and support together (the spike: about 100 s), farthest span 5.3 to 7.9 mm, 11 to 14 tips; tall or narrow
ones have several trunks on the plate (up to 11). Tests in `tests/test_support.py` (about 3 minutes).

Task 5: `build_print.py` takes `--inside-lighting --light-skin --light-bottom --light-border` (the names `--skin`, `--bottom`
and `--border` clash with the frame's `--border`; the catalogue uses the long ones) and refuses curving or shaping. New
`f19_lighting.py` runs `hollow`, `support` and the number on the ring for every element, on most of the cores. The number goes
in `f15_engrave.ring_places` / `engrave_ring`: digits of 3 to 8 mm, upright or turned a quarter, tried along the middle of the ring;
a ring needs about 4.8 mm for 3 mm digits and their bar (default 5 mm just fits; a narrower one leaves the number out, listed).
Plates hold "Element NN" and "Element NN support"; `plates.csv` gains method, thinnest wall, border, tips, trunks, support mm3
(only for inside lighting). `LIGHTING_READY` is gone: the outputs only refuse curving and shaping. Found by the real run: a
support came out of the STEP file inside out (negative volume, a boolean on it then reports an overlap); `f17_hollow.mended`
(cleaned or reversed, read back and checked for the sign) is now applied to every shell and support. Tests
`tests/test_print_lighting.py` (about 5 minutes, real runs), `tests/test_hollow.py`.

Change 2026-12-16 (asked by the user): the number is no longer engraved in the floor ring; it is cut right through the base plate of the support (`f18_support.numbered`, `f15_engrave.plate_places`), and the two grip holes of the plate are gone. `engrave_ring`/`ring_places` were removed; the shell is not engraved. `plates.csv` "engraved" now says whether the number is cut out of the support plate. Tests in `tests/test_print_lighting.py`.

Task 6: the dialog and the window needed no change (they already follow `print_missing` and the catalogue); README (settings, supports, ring number) and the state paragraph of `CLAUDE.md` updated.

Change 2026-12-30 (asked by the user): the number is no longer cut through the plate of the support; it is raised 0.6 mm on it in a sans-serif font (Arial Bold, `f15_engrave.plate_text`), with the bar under it, and reads from above (the support stays on the bed when the element is lifted off). `plate_rects` and the cutting of the loops were removed.
