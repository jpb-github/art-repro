# Framed Art: colors

Design, approved by the user with the swatch list changed as written below. Fills the empty group "Colors" of the Framed Art form.

## Intent

Colorize the elements of the sculpture with filaments that exist: choose how many colors and what character they have, pick one of
many proposed swatches, see the sculpture in those colors, and know which element prints in which filament.

## Goals

- 1 to 6 colors, a vividness and a shininess.
- A long list of proposed swatches, inspired by nature and by color harmony, made only of filaments of a library.
- Every element wholly in one color of the chosen swatch, assigned by a color map, by its height or by its curving.
- The screen can show the colors instead of the heights; the saved files carry them.

## Non-goals

- A real filament list (a made-up sample for now; the user replaces it later).
- Free RGB colors, gradients, more than one color in an element.
- A rendering of shininess: matte, silk and metallic filter the library, they do not change how a color is drawn.
- Editing the color of a single element by hand.
- The LEDs: how a filament tints the light behind it is not modelled.

## Anti-goals

Colors that cannot be bought in the chosen finish; a swatch list that is drawn at random; a file that changes by itself; a wait on screen after a change.

## Constraints

- `core/` standard library only; modules the generator needs are exact copies in its folder; manifest updated.
- The look of the app is `app/theme.py`; the window stays usable at its smallest size, 930 x 640.
- With colors off, the screen and the files are as before.

## Approaches

How swatches are made:
1. **Color rules (chosen by the user):** filaments that match vividness and shininess are combined by color harmony. A new
   library works at once. Some swatches will be dull or odd.
2. Hand-written palettes of filaments: every one deliberate, but few, and all redone with the real filaments.
3. Both.

Changed by the user after reading the first version: no random draws; one long list of everything the library makes possible,
with swatches inspired by nature. The nature swatches are hand-written color wishes (not filaments), realised by the rules.

## Settings (group "Colors")

"(call)" marks a choice made while writing this, not discussed.

| Setting | Values | Default | Shown when |
|---|---|---|---|
| Colors | off, on (call) | off | always |
| Count | 1 to 6 | 4 | on |
| Vividness | any (call, for the longest list), muted, pastel, vivid, deep, earthy | any | on |
| Shininess | matte, normal, silk, metallic | matte | on |
| Swatch | chosen by clicking it in the list; kept by its name | the first | on |
| Color by | color map, height, curving | color map | on, count 2 or more |
| Order | light to dark, dark to light (call) | light to dark | on, color by height or curving |
| Style | the region styles of the height map | curved bands | color map |
| Regions | 2 to 40 (call) | 8 | color map |
| Color seed, button "New colors" | 0 to 999999 | drawn at launch | color map |

The color seed behaves like the other seeds: shown, typed to get a draw back, not remembered, kept by Reset (call). The other
settings are remembered. The same library, settings and seed always give the same colors.

## The filament library

- A CSV file, one filament per line: `name, color (#RRGGBB), finish (matte, normal, silk or metallic)`.
- The app ships a sample of about 150 filaments with made-up names, covering the four finishes (most matte and normal).
- A file `filaments.csv` in the settings folder of the app, when present, replaces the sample, so an update of the app never
  overwrites the user's list (call). The group says which list is in use. It is read at launch.
- Vividness is not typed: it is worked out from the color (lightness and saturation), so a new filament needs no extra column. A
  filament may count for more than one vividness. White, grey and black go with every vividness, at most one in a swatch (call).
- A line that cannot be read is skipped and the app says so, naming the line. With no usable line the sample is used.

## Swatches

- One list, dozens long, with no random draw: it holds what the library makes possible for the chosen count, vividness and
  shininess. The same library and choices always give the same list in the same order.
- **Nature swatches** (first): about 35 themes, among them forest, deep forest, moss, fern, meadow, autumn leaves, spring
  blossom, coral reef, coral, lagoon, ocean depths, sea foam, shoreline, desert dunes, red canyon, savanna, mountains, glacier,
  snow peak, volcano, slate and stone, sunset, dawn, night sky, aurora, lavender field, rose garden, poppy field, orchid,
  sunflower, cherry blossom, wildflowers, mushroom, lichen, tropical bird. A theme names up to six wished colors, the most
  telling first; for a count of n the first n are matched, each to a different filament near enough to the wish. A theme with a
  wish that no filament comes near enough is left out: better absent than wrong.
- **Color harmonies** (after): neighbouring hues, two opposite hues, three spread hues, one hue from light to dark, and
  neighbours with one accent, each worked out around every hue family of the library (reds, oranges, yellows, greens, teals,
  blues, purples, pinks, browns, greys).
- Only filaments of the chosen shininess and vividness; never twice the same filament in a swatch; the colors of a swatch visibly
  different from each other; two swatches never with the same filaments.
- Count 1: the list is every matching filament.
- Dozens need filaments: a narrow choice (pastel metallic, say) gives a short list. No swatch of the asked count: the longest
  count that gives any is used, and the app says so. No matching filament at all: the elements stay uncolored on screen and in
  the files (no list is written), and the app says which choice to change.
- On screen: a scrolling list in the group, "Nature" and "Harmonies", each row a name and its color chips, the number of
  swatches above; the filament names show on hovering; a click chooses. The chosen swatch is remembered by name; when a change
  leaves no swatch of that name, the first is chosen.
- Inside a swatch the colors are ordered from light to dark.

## Which element gets which color

- **Color map:** the contour is divided in regions with the styles of the height map, from the color seed, with hard edges. Every
  region gets one color; every color is used when there are regions enough (at least as many as colors are always made);
  regions that touch differ in color when that is possible. An element takes the color that covers most of it.
- **Height:** the range from the lowest to the highest element is cut in as many equal bands as there are colors; the band of an
  element gives its color. Equal heights therefore share a color, and a color may be little used.
- **Curving (the amount asked, chosen by the user because it is instant):** the same banding on the amount each element asks for
  with the settings of Curving. An element held back by its neighbours keeps the color of what it asked for. With curving off,
  or curve randomness 0, all ask the same and get one color; the app says so.
- Count 1: every element has that color.

## Screen

- A third choice beside "Height map | Element heights": **Colors**, there when colors are on. Switching colors on selects it,
  switching them off goes back to the previous choice (call).
- Colors view: every placed element filled with its color, its number in black or white, whichever reads better. Before "New
  paving", a color map shows its regions in color inside the contour; height and curving need the cells.
- The summary says the filaments of the swatch with the number of elements in each.
- Everything follows the form at once.

## Files (colors on)

- SVG: the elements filled with their colors, numbers as on screen.
- STEP: every element solid has its filament color. Frame and backing as before. STEP carries a color, not a finish.
- Beside each, a list `<same name> colors.csv`: element number, filament name, color, finish (call).
- Names also carry the swatch name and, for a color map, the color seed.

## How it is built

- `core/colors.py` (new): reading the library, vividness, swatches, the color of every element. Standard library only, so the tab
  can use it live.
- The sample library is a data file of the app.
- The app passes the chosen filaments to the generators on their command line (color, name, finish), so the generators need no
  library; they work out which element gets which with an exact copy of the module.
- Catalogue (settings, command line, names, outputs), framed art tab (swatch rows, button, third view), front view, SVG,
  `build_model.py`, manifest, README, CLAUDE.md.

Left to the builder: the vividness limits, how color differences are measured, the exact recipes, the sample colors, the wished colors of
the themes and how near is near enough, the layout of the swatch list within the form.

## Tests (targeted, no full run without asking)

Library: reading, bad lines, the user's file winning. Swatches: only matching filaments, count, no repeats, the same list every time, dozens on the sample, themes left out when a
wish cannot be met, too few filaments. Assignment: the three bases, order, count 1, every color used, neighbouring regions differing, equal inputs. Files: SVG
fills, STEP colors read back, the list, names, colors off unchanged. Screen: settings shown when they apply, swatch click, third
view, summary.

## Not checked yet, and risks

- How the STEP colors look in the user's CAD program or slicer: color values may come out lighter or darker than the CSV says.
  Checked by reading the file back; a look in the real program is the user's.
- A made-up sample cannot tell how long or how good the list will be with real filaments: with a small real list, many nature
  swatches will be left out.
- Pastel or deep metallic may have few filaments.
- The swatch list takes height in the form; it scrolls on its own.
- The work log lights each element from inside: a dark or metallic filament passes little light.
