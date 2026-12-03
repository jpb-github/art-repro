# Height map of the paving, and paving on demand: design

Date: 2026-12-03. Status: approved by the user; built. Builds on `2026-12-03-paving-cells-design.md`.

"(my call)" marks a choice the user has not made; everything else was asked for or agreed.

## Intent

Two changes to the Framed Art tab.

1. Placing the cells is slow, so it happens only when asked.
2. The paving elements will later get different heights. As a first step, a height map over the inside of the contour: regions,
   a height level for each, smooth transitions, drawn on screen.

## Non-goals

Giving heights to elements; the height map in any file (SVG, STEP); region outlines as a deliverable; editing regions by hand.

## Part 1: paving only on "New paving"

- "New paving" is the only thing that places cells on screen. No pause timer, no computing after an edit.
- A press draws a new paving seed, unless the user changed the seed field since the last press (or since launch): that seed is
  then used as it is.
- At launch no cells are shown.
- After a change that affects the cells (width, height, border, a contour or cell parameter, either of those seeds, "New shape",
  Reset), the cells disappear and the summary says "Paving: out of date, press New paving". Depth, backing, groove, rear space and
  the height map parameters do not affect them.
- Changing the values back to those of the cells last placed shows them again (my call).
- Slow computations stay in the background; a change that affects the cells stops a running one.
- "2D view" still saves the cells that the current values give, computed by the generator, whether or not they are on screen.

## Part 2: the height map

### Parameters (new)

| Name | Form line / field | Default | Range | Meaning |
|---|---|---|---|---|
| region style | Regions / Style | curved cuts | list below | how the inside is divided |
| level order | Levels / Order | neighbours close | random, neighbours close, ordered | how levels are handed out |
| min height | Heights / Min mm | 5 | 0 to 100 | lowest level (my call: defaults and ranges of this table) |
| max height | Heights / Max mm | 25 | min to 100 | highest level |
| steps | Heights / Steps | 3 | 0 to 20 | levels between min and max, equally spaced |
| regions | Map / Regions | 8 | 2 to 40 | number of regions |
| smoothness | Map / Smooth | 30 | 0 to 100 | width of the transitions |
| height seed | Map / Seed | drawn | 0 to 999999 | the random draw of the map |

Min 5, max 25 and 3 steps give the levels 5, 10, 15, 20, 25 mm. Max equal to min gives a flat map.

### Region styles

- **Curved cuts:** the inside is cut in two by a gently curved line from edge to edge, then pieces are cut again until there are
  enough.
- **Radial:** sectors around the middle of the contour, of unequal angles.
- **Spiral:** sectors whose borders wind around the middle.
- **Curved bands:** wavy bands side by side, in a random direction.
- **Rings:** rings one inside the other, following the shape of the contour (my call, added to the user's list).
- **Patches:** irregular rounded areas (my call, added to the user's list).

### Levels

- **Random:** any region gets any level.
- **Neighbours close:** random, with regions that touch differing by at most one step.
- **Ordered:** highest in the middle, falling outwards (rings, patches). For curved bands and curved cuts it rises from one side
  to the other; for radial and spiral, whose regions all meet in the middle, it rises going round (my call).
- With fewer regions than levels some levels are not used. With random order, min and max are both used (my call).

### Smoothness

0: hard steps. 100: each transition is about as wide as a typical region, so small peaks and hollows are flattened. Outside the
contour is not mixed in: the edge of the map keeps its level (my call).

### Seed

Its own seed and a **New heights** button: it redraws the map only. Behaves like the other seeds: drawn at launch, shown, typed
to get a map back, not remembered, kept by Reset. "New heights" draws a new one.

### On screen

- The map fills the inside of the contour in greys, dark grey for the min height to light grey for the max; never black or white.
  The contour and the cells are drawn on top and stay readable.
- It is live: redrawn at each change of its parameters, of the contour or of the frame, without a button.
- One more summary line: regions, the levels in mm and the seed.
- Not in the 2D view SVG nor in the 3D model.

## Approaches considered

1. **A grid of heights (chosen by the user):** each style says which region a point belongs to; the inside is sampled on a grid
   (about 1 mm or finer), each point takes its region's level, smoothing blurs the grid. All styles work alike and an element's
   height can later be read from the grid. Region borders are only as sharp as the grid.
2. Exact region shapes: crisp curved outlines and smoothing from distances to them. Every style needs its own geometry, several
   times the work; only worth it if the outlines themselves were wanted.

## Constraints and calls

- `core/` standard library only: the map is a new module there; no generator needs it (my call: no copy in the generator folder).
- The map must feel live: well under half a second for a 300 x 200 frame; a large frame uses a coarser grid rather than waiting
  (my call).
- Not cached; no new dependency.

## Tests (targeted, no full run without asking)

Map: determinism, levels from min, max and steps, number of regions per style, each level order, smoothness 0 (only the levels)
and 100 (in between values, never outside min to max), nothing outside the contour. Tab: nothing computed on edits, New paving and
the typed seed, out of date and back, New heights, the map live; the SVG unchanged by the map parameters.

## Left to the builder

Module and field names, the exact shapes of the cuts, grid spacing, the two greys and line colours, layout of the form and
buttons, wording.
