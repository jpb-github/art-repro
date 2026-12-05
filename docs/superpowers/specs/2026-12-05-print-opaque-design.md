# Print files for opaque printing (approved 2026-12-05, with the Fabrication group)

**Changed 2026-12-05, asked by the user:** the plates are STEP files, not 3MF; the slicing software makes the meshes. This
replaces what is said below about 3MF, meshes and mesh engraving: a plate is a STEP assembly with one solid per element, named
and colored, at its place with the origin at the front left corner of the bed; the number is cut into the solid, or, where that
fails on a bent one, into the element before bending, which is then bent again.

## Intent

The elements are printed in one of two ways. This design covers **opaque** printing: the shapes are exported grouped by color
and arranged on printer plates, one file per plate, ready to slice. Printing **for inside lighting** is designed later.

## Goals

- A "Fabrication" group in the form holds the print method and the printer; the Generate dialog offers the print files.
- Printer: Bambu Lab P1S, Anycubic Kobra 3 Max, or custom bed dimensions.
- Elements grouped by color; a plate holds one color only. With colors off (or no swatch) there is one group.
- One file per plate; at least 5 mm between objects; a plate is never filled more than 80 %.
- Every element has its number (as on the 2D map) engraved under its foot.

## Non-goals

- The frame and the backing (wood) are not printed.
- Printing for inside lighting (hollow, translucent elements).
- Supports, slicing settings, G-code, filament assignment in the slicer.
- Splitting an element that is too big for the bed.
- Printing several colors on one plate (AMS / ACE).

## Design

### The "Fabrication" group and the dialog

A new collapsible group **Fabrication**, the last one of the form on the left, remembered like the others:

- Print method: "opaque" or "inside lighting (later)".
- Printer: Bambu Lab P1S, Anycubic Kobra 3 Max or custom.
- For custom: bed width and bed depth (50 to 1000 mm).

In the Generate dialog, "Fabrication files (later)" becomes the output "Print files (3MF plates)", with no options of its own.
With the method "inside lighting (later)" it is disabled, with a note.

| Printer | Bed (mm) | Kept free |
|---|---|---|
| Bambu Lab P1S | 256 x 256 | the front left corner, 18 x 28 |
| Anycubic Kobra 3 Max | 420 x 420 | nothing |
| Custom | typed | nothing |

No bed height is asked: elements are at most 100 mm high.

### What is made

A folder `Framed Art print <size> seed <seeds> <printer>[ in <swatch>]` in the chosen folder, holding:

- `<letter> <filament> plate <n> of <m>.3mf` per plate (`plate <n> of <m>.3mf` without colors); numbering per color.
- `plates.csv`: every element with its plate file, color letter and filament, whether its number is engraved, and for an
  element that is on no plate the reason.

Replacing an existing folder of that name is asked once, as for files; the old `.3mf` files and `plates.csv` in it are
removed, anything else in it stays. Nothing is saved when any part of the set fails or is cancelled.

### Elements

The same solids as in the STEP model (top shapes, curving, shaping), standing on their foot.

- Height 0 (a flat face): not printed, listed.
- Does not fit the bed in any tried rotation, or alone covers more than 80 % of it: left out, listed, named in the log.
  The other plates are still written.

### Engraving

- The number only, on the bottom face, mirrored so that it reads normally when the element is turned over, 0.4 mm deep,
  with a bar under it so that 6 and 9 cannot be confused.
- Drawn from the app's own stroke digits (no system font); strokes at least 0.6 mm wide; digits 3 to 8 mm high, placed
  where the foot has the most room.
- Not engraved, and listed: a foot with no room for 3 mm digits, an element too low to be cut safely (under 1 mm), or a cut
  that would leave the foot, come within 0.2 mm of the element above it, or open the mesh. The element is printed all the same.
- The number is cut into the mesh of the element (changed while building: cutting the solid fails on some bent elements).
  Gaps up to 1 mm that OpenCascade leaves in the mesh of some bent solids are closed.

### Arrangement on the plates

- Footprint: the whole element seen from above (so a lean or a wider top counts), as a grid of 1 mm or finer.
- Per color, largest first; each element is tried in 8 rotations on the open plates, at the free place nearest the front
  left; when none has room, a new plate starts.
- At least 5 mm between footprints and 5 mm from the edges of the bed and the kept-free corner.
- The footprints on a plate add up to at most 80 % of the bed's width x depth. 80 % is a limit, not a promise.
- A finished plate is moved to the middle of the bed when that keeps the rules.
- The same request gives the same plates.

### The 3MF file

Written with the standard library: one object per element, named `Element 07`, with its filament color, at its place, origin
at the front left corner of the bed, mm. Mesh within 0.05 mm of the solid; every mesh must be closed.

## Approaches (arrangement)

- **A, true shape (chosen by the user):** real footprints, rotated and slid into the first free place, using numpy (installed
  with CadQuery). Fewest plates; more code and some seconds more.
- **B, bounding rectangles:** simple and fast, wide gaps around irregular shapes, more plates.
- A nesting library: ruled out (a compiled dependency that may not exist for this Python version).

## Builder's calls (to check)

1. 3MF as the file format.
2. A new part `framed_art_print` with its own script (`build_print.py`), run after the STEP model when both are asked. The
   solids are then built twice; with curving or shaping on, that adds minutes. Sharing one build would tie the two together.
3. P1S corner kept free; 5 mm from the bed edges; no bed height asked.
4. `plates.csv`.
5. Too-big and unprintable elements are left out and reported instead of failing the whole run.
6. The print settings change neither the screen's view nor the names and command lines of the existing outputs.

## Constraints

- `core/` stays standard library only; engraving, footprints and packing are generator scripts; numpy is added to
  `requirements.txt` since it is now used directly.
- The printer table is in `core/`; the script gets the bed and the kept-free area on its command line.
- Generator edits update `bundle_manifest.json`.

## Not verifiable by tests

That Bambu Studio and Anycubic Slicer Next open a plate with the elements where they were put. The user opens one plate in
each after the build.
