# Element heights: design

Date: 2026-12-03. Status: approved by the user, built. Builds on `2026-12-03-paving-cells-design.md` and `2026-12-03-height-map-design.md`.

"(my call)" marks a choice the user has not made; everything else was asked for or agreed.

## Intent

Give every paving element its height from the height map, show it on screen, number the elements on the 2D drawing, and extrude
them in the 3D model.

## Non-goals

Hollow elements, wall thickness, one print file per element, LED positions, a list of numbers and heights.

## Height of an element

- The average of the smoothed height map over the surface of the element. It is not rounded to a level.
- The map stops at the contour: the part of an element outside it takes no part (my call).
- Elements may stick out in front of the frame: that is neither an error nor a warning.

## Numbers

- 1, 2, 3 ... from top left to bottom right, row by row; rows are judged by the centres of the elements (my call).
- Written inside each element, also when its shape is concave.
- On the 2D drawing (SVG), and on screen when the cells are placed (my call).

## Screen

- A toggle "Height map | Element heights", on screen only, using the same dark to light greys.
  - Height map: as now.
  - Element heights: no map; each element filled with the grey of its height. Without cells on screen nothing is filled.
- Changing the height map changes the element heights at once; it does not place the cells again.
- The toggle starts on "Height map" and is not remembered (my call).
- The summary says the lowest and highest element height (my call).

## 2D drawing

The SVG gets the numbers. Still no greys.

## 3D model

- The model now holds the elements: for each one a solid, extruded from the front face of the backing towards the front by its
  height, bounded by the same curves or segments as in 2D, named after its number ("Element 07").
- Solid, not hollow. A STEP file as before, not STL: exact curves and names (my call).
- The "Paving contour" face stays (my call). Changed after the build, at the user's request: the model holds the frame and the
  elements only, no contour.
- Both files are built from the values in the form, whether or not the paving is on screen; loose cells take several seconds.
- Both file names add the height map seed: `... seed C-P-H` (my call). Not cached, as before.
- An element of height 0 (min height 0) is left as a flat face, not a solid (my call).

## Approach

The generator folder gets an exact copy of the height map module, so screen, SVG and model always agree. One sensible way; computing
the heights in the app and passing them to the generator would make the command line depend on the screen.

## Tests (targeted, no full run without asking)

Heights: average of the map over an element (checked independently), within min and max, not rounded. Numbers: reading order,
unique, inside their element. Screen: the toggle, greys of the elements, nothing without cells, live with the map. SVG: numbers, no
greys. STEP: real runs, one solid per element, its height and footprint area measured, names, elements taller than the frame.

## Left to the builder

Module and function names, size of the numbers, outline and text colours, layout of the toggle, wording.
