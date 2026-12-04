# Backing and frame colors (design)

Backing approved in chat; the frame color added afterwards. Extends `2026-12-04-colors-design.md`.

## Intent

With colors on, the backing panel gets a paint color chosen among six that go with the chosen swatch: white, black, and four that harmonize or contrast with it. The frame gets its own choice of four finishes.

## The frame

| Choice | Color |
|---|---|
| White | #FFFFFF |
| Black | #000000 |
| Light wood (default) | today's wood |
| Dark wood | a walnut brown, about #6B4A2F |

- "Frame color" in the group Colors, a plain list, always shown: it does not depend on a swatch, so it works with colors off too.
- The four sides take it, on screen in every view, in the SVG and in the STEP. The backing is not touched by it.
- Light wood leaves the screen, the files and their names exactly as before. Any other choice adds " <choice> frame" to the file names.
- `<name> colors.csv`, when there is one, gets a line `frame,<choice>,#RRGGBB,frame`.
- Remembered; Reset gives light wood.
- The mitre lines, outlines and groove dashes stay visible on a black or dark frame (light lines there).

## Approaches

- **Paint, computed from the swatch (chosen).** The backing is a wooden panel to paint: any color can be computed, so harmony and contrast are exact; the hex code is taken to the paint shop.
- Filaments from the library: only right if the backing were printed or wrapped; harmony and contrast limited to what is in stock. Not chosen.

## The six choices

In this order, and always six:

| Choice | Color |
|---|---|
| White | #FFFFFF |
| Black | #000000 |
| Harmony light | pale tint of the swatch's main hue |
| Harmony dark | deep shade of the main hue |
| Contrast light | pale tint of the opposite hue |
| Contrast dark | deep shade of the opposite hue |

- Main hue: where the swatch has most color. For every filament that is not white, grey or black, add up the color strength of the filaments whose hue is within 40 degrees of it; the largest sum wins, and the main hue is the strength-weighted mean of that group. A plain mean over the whole swatch would be meaningless for a swatch of opposite hues.
- A swatch of whites, greys and blacks only has no main hue: the four are then called Warm light, Warm dark, Cool light and Cool dark.
- Light and dark are fixed lightnesses and color strengths (builder's values: about 0.90 / 0.04 and 0.30 / 0.06 in OKLCH). A color a screen cannot show loses strength, not hue.
- Nothing is random.

## Setting and screen

- "Backing" in the group Colors, under the swatch list, shown with colors on: six rows, each a color chip, the choice's name and its hex code.
- White is the default and what Reset gives. The choice is remembered and kept by its place in the list: after another swatch is chosen, "Contrast dark" is that swatch's contrast dark.
- The view "Colors" paints the backing in it, also before the cells are placed. The views "Height map" and "Element heights" keep the wood, so their greys stay readable.
- The summary's colors part says the backing: name and hex code.
- Colors off, or no swatch because no filament fits: no backing choice is applied, the backing stays wood.
- The window stays usable at 930 x 640.

## Files

- SVG: the backing is filled with the color.
- STEP: the solid "Backing" has the color; the four sides have the frame color.
- `<name> colors.csv`: one more line, after the elements: `backing,<name> paint,#RRGGBB,paint`.
- File names: " on <choice name>" after the swatch part, so two backings do not propose the same name.

## Not in this change

Other frame finishes, filaments for the backing or the frame, a free color picker, paint brand references, wood grain.
