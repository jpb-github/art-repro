# Print files for inside lighting (approved 2026-12-06, straight elements only since 2026-12-16)

Follows `2026-12-05-print-opaque-design.md`, whose "Fabrication" group, plates and arrangement it reuses. Based on the spike in
`output/translucent-spike/` (throwaway, untracked), whose test prints of flat tops (supports A, B, C) went well: tree with plain
tips (A) removes very easily, rails (C) badly. The test on faceted, rounded and dish tops is being printed; this spec is written
on the assumption that it goes as well, and is changed if it does not.

**Decided 2026-12-16 after the feasibility run (plan, task 1):** inside lighting printing is for **straight** elements only.
It is not offered (the print files are disabled, with the reason) while curving or shaping is on. Elements whose top is a funnel
or a tube cluster, or whose hollowing fails or leaves a skin under 85 % of the asked one, are left out and listed in `plates.csv`; the run goes on.
This replaces the "Open points" below about curved and shaped elements, and about funnel and tube-cluster tops: they are rules now.

## Intent

For "inside lighting" an element is printed hollow in a translucent filament, so that a light placed behind the backing shines
through it. The shell must be thin, the bottom is open in the middle (the light enters there), and the underside of the top
needs supports that come out through that opening.

## Goals

- The print method "inside lighting" of the Fabrication group becomes available; the Generate dialog's "Print files" output
  uses it. Everything else of the opaque print is kept: printers, one color per plate, 5 mm between objects, 80 % limit,
  true footprints, one STEP file per plate, `plates.csv`, the engraved number.
- Three new settings in the group, only shown for that method:

| Setting | Default | Range | Meaning |
|---|---|---|---|
| Skin thickness | 1.2 mm | 0.8 to 3 | wall and top thickness |
| Bottom thickness | 2 mm | 1 to 5 | the floor, a ring with the middle open |
| Border width | 5 mm | 3 to 15 | width of that ring, measured inwards from the outline |

- Every element becomes two solids on the plate: the **shell** (in the element's filament color) and its **support** (in the
  plate's color, named "Element 07 support"), which stands inside the opening and is lifted out downwards, in one piece.
- Elements that cannot be hollowed safely are left out and listed in `plates.csv` with the reason; the run does not fail.

## Non-goals

- Slicer settings, G-code, support generation by the slicer (the user switches the slicer's supports off).
- Light fittings, diffusers, LEDs; the backing's holes for the light.
- Frame and backing (wood).
- Splitting an element too big for the bed.

## Design

### The shell

From the finished element solid (top shape, curving, shaping applied):

1. **Cavity** = the element offset inwards by the skin, kept above the bottom thickness. Three methods tried in order, the
   first that gives a valid solid with a skin of at least 0.85 x the asked one:
   OpenCascade's offset of the solid; a height-field surface lowered by the skin along its normal (for rounded, dish and funnel
   tops, where the offset fails); the outline moved inwards intersected with the element moved down (thin on slopes).
2. **Opening** = the outline inset by the border, cut down through the floor. Where the outline is too narrow, the border is
   narrowed down to 3 mm; below that the element is not printed (reason: "too narrow to open").
3. Checks: one valid solid, volume as expected, minimum skin measured (the shell's thinnest wall is reported in
   `plates.csv`), STEP read back.

### The support

A tree made of one piece, all of it inside the opening so that it pulls out straight down:

- Tips of 0.8 mm diameter ending 0.2 mm under the ceiling, on a ring plus a hex grid at about 7 mm, plus one under every local
  low point of the ceiling (the lowest point of a dish bowl).
- The outer 4 to 5 mm of the ceiling rests on the wall and needs no tips, so the tips only cover the opening.
- Greedy merging from the top down, branches at most 40 degrees from vertical, thickness grows with the number of tips carried
  (twigs 1.4 mm, trunk up to 5 mm).
- A thin base plate (0.8 mm), 1 mm from the edge of the opening, with the number of the element cut right through it (changed 2026-12-16, asked by the user: the supports come out easily, so no grip holes). Digits 3 to 8 mm, mirrored to read from below, insides of loops cut too, clear of the trunks and of a 1 mm edge; when there is no room the number is left out and listed.
- Checks: valid solid, no overlap with the shell, a gap of 0.14 to 0.23 mm, farthest unsupported span (reported).
- No rails (hard to remove in the test).

### Names, plates, arrangement

- The footprint of an element is the shell's; the support lies inside it, so the arrangement is that of the opaque method.
- Shell and support always sit on the same plate, at the same place and rotation.
- The folder, file and part names carry "inside lighting" after the printer, so both methods can sit side by side.
- The shell has no number (changed 2026-12-16): the number is cut out of the plate of its support, so the pair stays recognisable.
- `plates.csv` gains: method, minimum skin, tips, support volume, and for a left-out element its reason.

### Parts and code

- The part `framed_art_print` gets the three parameters (`PRINT_KEYS`); with the opaque method the command line and names do
  not change. A new generator script `f17_hollow.py` (the spike's `translucent.py`, cleaned) and `f18_support.py`; `build_print.py`
  calls them instead of the plain solid when the method is "inside lighting".
- `core/` holds the setting names, ranges and defaults only; hollowing and supports stay in the generator (CadQuery).
- Generator edits update `bundle_manifest.json`.

## Open points (to check before the plan, with real elements)

These were not solved by the spike and are the first task of the plan, a feasibility run on the user's saved design:

1. **Curved and shaped elements:** the cavity and tree are built on the finished, bent solid; the height-field method may not
   hold on a strongly bent top. Fallback: the element is left out and listed.
2. **Funnel and tube-cluster tops:** the cups are narrow (a few mm) and may not fit a cavity of skin 1.2; they may need no
   cavity (printed solid in that part) or be left out.
3. **Number on the 5 mm border:** needs checking that the engraving does not cut the opening.
4. **Tall elements (100 mm):** stability of the trunk during printing, not testable without a print.
5. **Whole set:** run on all 102 elements of the user's design for time and failures.

## Approaches (support)

- **A, tree with plain tips (chosen by the user's test):** very easy to remove.
- B, tree with tips touching the ceiling: acceptable, harder to remove, more marks.
- C, tree plus rails under flat ceilings: hard to remove, dropped.
- Slicer-made supports: ruled out, they stay inside the closed shell.

## Builder's calls (to check)

1. Two solids per element in one STEP plate, same color mode (shell in the filament color, support in the plate's color).
2. Default values and ranges as in the table above.
3. Unhollowable elements are left out and listed, not printed solid.
4. The support is part of the plate, not a separate file.
5. The hollow is made from the finished solid, not before bending.

## Not verifiable by tests

That the slicer leaves the support alone and the shell prints cleanly over the tips. The user prints a plate after the build.
