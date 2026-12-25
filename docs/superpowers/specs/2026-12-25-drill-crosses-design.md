# Drill crosses in the drawing

Status: approved by the user, 2026-12-25.

## Intent

The drawing (the SVG of `framed_art_front`, at true size) is used as a paper template on the painted backing: LED holes
are marked and drilled through it, and the element outlines and numbers are transferred from it. It does not show where
the LED holes go. A cross at each LED puts the holes where the wiring diagram and `ledmap.json` expect them.

## Goals

- Every element of the drawing has a cross at its LED, at the same place as in the wiring diagram.
- Numbers and color letters stay readable.

## Not in scope

- A hole circle, a setting to turn the crosses off, a second output file, splitting the drawing into pages.
- The view on screen: it does not change.
- LED holes in the 3D model or in the print files.

## Approaches

- **A. Always in the drawing (chosen by the user).** No setting; the drawing is the working document of the assembly,
  and a cross under a glued element is never seen. The drawing always shows the crosses.
- B. A checkbox "Drill crosses": crosses only when asked for, one more setting.
- C. A separate "drill template" output: the drawing stays as it was, two nearly identical files, the most work.

## Design

- **Place:** `core.wiring.led_place(element)`: the centroid, or the label point when the centroid is not inside.
- **Look:** two black lines, 4 mm each, 0.3 mm thick. The wiring settings change nothing in the drawing.
- **Number:** where the number (with its color letter) would touch the cross, it is written just below the cross instead,
  0.5 mm under it, as large as fits in the element (at most 8 mm as now, at least 2 mm, even if a very small element is
  then overrun). Elsewhere it stays at the label point, as now.
- **Code:** `svg_text` gets the cross places as an argument (`core/frame_rules.py` stays free of the wiring);
  `build_front_view.py` passes them. The placing of the numbers beside a cross is in `core/elements.py`. The copies in
  the generator and `bundle_manifest.json` are brought up to date.
- **Tests:** a cross at each LED place and at the same places as the wiring diagram; no number touches its cross; the
  command line writes the same SVG as the core functions. Targeted tests only.

## Left to the builder

Function names and the exact arithmetic of the number's size below a cross.
