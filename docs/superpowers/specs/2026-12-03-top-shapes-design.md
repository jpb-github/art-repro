# Element top shapes: design

Date: 2026-12-03. Status: approved by the user, with the follow percentage added. Builds on `2026-12-03-element-heights-design.md`.

"(my call)" marks a choice the user has not made; everything else was asked for or agreed.

## Intent

Finish the top of the paving elements in a chosen way, from the group "Element top shapes", so that the piece reads as coral or as a
sculpted surface rather than flat prisms.

## Non-goals

Textures (a second step with its own design). Dish, point or ridge, terraces, tube cluster. Mixing shapes in one piece. Showing the
tops on screen or in the 2D drawing. Hollow elements.

## Approaches

1. **Exact CAD solids** (chosen): extrude each outline, then trim or hollow the top with planes and smooth surfaces. Keeps the STEP
   file with one named solid per element; edge smoothing and funnels need care on thin or concave outlines.
2. Our own mesh (STL): robust and good for textures, but loses the exact solids and needs much new code.
3. Both: two code paths and two kinds of file.

## What the throwaway test showed

Run on real outlines (default, 200 asked fitted with concave cells, loose, geometric with 16 segments), each shape written to STEP
and read back: all elements built and valid, except the beveled rim on 2 of 22 loose elements. It needed these methods:

- Funnel: the inner outline refitted as one smooth spline. With the exact offset outline the flat funnel was valid in memory but
  came back broken from the STEP file.
- Rounded border of a funnel: made by the shape of the loft, not by an edge fillet (a fillet failed on up to 40 %).
- Smoothed edges and bevels: where they fail, first merge the short pieces of that outline (under 1 to 3 mm), then, for loose
  cells, refit the outline as one spline. Both move that element's outline slightly.
- Rounded: the extrusion intersected with a dome surface, which also works on concave outlines.

Not shown by the test: that the refitted funnel keeps its border thickness everywhere, and how smooth "follow the map" is (its
pictures looked uneven).

Time per element: oblique 0.04 s, faceted 0.13, bevel 0.15, rounded 0.3, follow 0.3, funnel 0.5, rounded funnel 0.9, rounded with
smoothed edge 0.4 to 1.1. For 180 elements that is from 10 s to about 3 minutes, and 20 to 110 MB.

## Choosing

One shape for all elements. Every element draws its own random variation from a tops seed ("New tops" button, same behaviour as
the other seeds) (my call: a new button). Only the settings of the chosen shape are shown. Default shape: flat.

## Shapes and settings (ranges and defaults are my call)

| Shape | Settings | Random per element |
|---|---|---|
| Flat | none | nothing |
| Oblique cut | largest angle 25 deg (1 to 60) | direction, angle from a third of the largest up |
| Faceted | facets 5 (2 to 12), cut depth 6 mm (0.5 to 50) | each cut: direction, slope, how far across |
| Rounded | bulge 4 mm (0.5 to 30), edge radius 1 mm (0 to 5, 0 sharp) | where the top of the curve is, how oval it is |
| Funnel | border 1.2 mm (0.4 to 10), depth 15 mm (1 to 100), border flat or rounded | where the bottom is |
| Beveled rim | bevel 1 mm (0.2 to 5) | nothing |
| Follow the map | follow 100 % (1 to 100; default is my call) | nothing |

## Height

- The height from the map stays the highest point of an element; a shape only takes material away below it. Facets, oblique cuts and
  funnels never take more than 70 % of the height (my call).
- Exception: with "follow the map" the top follows the surface of the map in proportion to the follow percentage: at each point it is
  the element's height plus that share of the difference between the map there and the element's height. At 100 % it is the surface
  of the map itself (the version tested), so neighbours flow into each other; near 0 % the top is almost flat at the element's
  height. Parts of a top may therefore stand above the element's height. Outside the contour the nearest value of the map is used
  (my call).

## Elements that cannot take the shape

Too small or thin: the shape is reduced where that makes sense (smaller radius, sharp edge instead of smoothed), else the element
stays flat. Never an error. The app says after saving how many elements were reduced or left flat (my call). An element of height 0
stays a flat face.

## Files

Only the STEP changes. Its name gets the tops seed: `... seed C-P-H-T` (my call); the SVG and its name stay. The funnel border is
"about" the asked thickness: the test of the build must measure its smallest value and set the tolerance. Not cached, as before.

## Tests (targeted, no full run without asking)

Real STEP runs read back, for each shape on default, concave, loose and geometric pavings: one valid solid per element, footprint
inside the flat one (within the merge tolerance), highest point as above (follow the map: the top checked against the map at 1, 50 and 100 %), volume less than flat (not for follow the map), smallest funnel border measured,
fallbacks counted. Form: the shape's settings shown, others hidden, seed and button, remembered values.

## Left to the builder

Module and function names, how a setting is hidden by the chosen shape, wording, how the build reports its count, whether elements
are built in parallel to save time.
