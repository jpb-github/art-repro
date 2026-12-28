# Framed Art: paving methods

Date: 2026-12-28. Status: approved by the user. Builds on `2026-12-03-paving-cells-design.md` and
`2026-12-27-full-coverage-design.md`.

## Intent

Today every paving grows in rings from one cell near the middle. More methods give more variety from one generation to the next.

## Goals

- A choice of paving method: **rings** (today's, the default), **several seeds**, **spiral**, **splitting**, **flowing bands**.
- Each method works with the cell settings (count, randomness, outline), the paving seed and full coverage.
- Everything after the paving (numbering, heights, tops, curves, colors, print files, wiring) takes the new cells like any others.

Not wanted: any change with "rings" (same cells for the same seeds, same command lines, same file names); two methods that look
alike; cells that overlap.

## Settings (group "Shapes")

| Setting | Values | Applies to |
|---|---|---|
| Method | rings (default), several seeds, spiral, splitting, flowing bands | |
| Seeds | 2 to 12, default 3 | several seeds |
| Spiral growth % | 0 to 300, default 100 | spiral |
| Stretch | 1.5 to 3, default 2: how much longer than wide a cell is | flowing bands |
| Wave | 0 to 100, default 50: how strongly the bands bend | flowing bands |
| Rotation (existing) | as today | rings, several seeds (disabled otherwise) |
| Segments, Random, Style, Max fit mm, Seed (existing) | as today | all |

A change of method, seed count, stretch or wave hides the drawn cells, like any cell setting.

## Several seeds

- The seeds are placed at random inside the contour from the paving seed, apart from each other (about two cell spacings at
  least, less when they do not fit).
- Growth goes in turns: each seed adds its next ring (6, 12, 18 ... places, with its own starting angle and layer turn), then
  the next seed, and so on until the contour is covered. A place too near one already taken is skipped.
- Where two growths meet, the rows do not line up: seams, with some variation of cell size along them.
- Fitted cells: as today, from these places.
- Loose cells: each slides towards its own seed instead of the middle, so they form one cluster per seed, with space between.
- The number of cells stays about the asked one.

## Spiral

- Place number n is at the golden angle (137.5 degrees) times n around a centre near the middle, at a distance that grows as the
  square root of n, so every place has about the same area (a sunflower head). The paving seed draws the centre, the starting
  angle and the turning sense.
- Fitted cells: as today, from these places; they line up in interlocking spiral arms.
- Loose cells: they arrive in spiral order and slide towards the middle as today. The arms are mostly lost.

- Growth (added on the user's request after the first build, where the arms were faint): at the farthest point of the contour the
  cells are 1 + growth / 100 times as wide as at the middle, and the middle ones are smaller so that the number stays about the
  asked one. 0: all the same size. Loose cells are sized the same way, by their place.

## Splitting

- The inside of the contour is cut in two by a line across its long direction, then the largest piece again, until there are as
  many pieces as asked cells. So the count is exact.
- The randomness sets how uneven each cut is (the two shares of the area) and how much the line tilts: 0 gives a regular,
  brick-like division, 100 strongly mixed shards and sizes.
- A cut that would make a piece too thin or too pointed to print and number is redrawn (limits left to the builder).
- The outer edges follow the contour line itself (my call: unlike the other methods, whose cells can reach past it, the shards
  fill the contour exactly). With full coverage they tile the rectangle.
- Style and segments act on the inner edges as on today's fitted cells: straight, or gently wavy, shared by both neighbours.
- Max fit mm: -1, the shards touch; 0 or more, neighbouring shards are a gap apart, drawn for each from 0 to that value
  (my call).

## Flowing bands

- The cells are strung along parallel wavy lines, like wind or water, each longer along the flow than across it.
- The paving seed draws the direction of the flow and the waves (my call: no setting for the direction, "New paving" changes it).
  All bands bend together, so they stay parallel and never cross. Wave 0 gives straight bands.
- Cell area and count stay about the asked ones; the stretch changes the shape, not the size.
- The randomness sets the unevenness of the cell lengths and places along their band.
- Fitted cells: neighbours share their edges, as today. With full coverage they tile the rectangle: the flow then runs along a
  side only (horizontal or vertical) and the waves fade out at the two sides along it (changed while building: bands cut at
  the sides left slivers).
- Loose cells: each is stretched and lies along the flow (it is not turned to other directions), and slides along its band
  towards the middle, so the bands stay visible (my call). Their gaps follow Max fit mm as today.
- A large stretch makes narrow elements, harder to print and to number: hence the upper limit of 3.

## Files and command line

- The method, seed count, stretch and wave are on the generator command line only when their method is chosen (nothing is
  added with rings).
- File and folder names gain the method after the seeds when it is not rings (for example `seed 12-77120-5 spiral`), so two
  methods with the same seeds do not replace each other's files (my call).

## Approaches

For the code:

- **A, chosen: one maker per method in `core/frame_paving.py`.** Several seeds and spiral only produce places, so fitted and
  loose cells are made by today's code; splitting has its own cell maker, and flowing bands bends and stretches places and
  cells. The rings code is untouched.
- B: a new module per method. Cleaner files, but three more modules to copy into the generator and shared helpers to expose.
- C: one general growth algorithm with rings as a special case. Neater, but it risks changing what today's seeds give.

For the methods: chosen by the user, several seeds, sunflower spiral, recursive splitting, then flowing bands too.

## Constraints

- `core/` stays standard library only; `core/frame_paving.py` and its copy `f03_paving.py` change together, with a test that
  they agree; the generator manifest is updated.
- No two cells overlap, and fitted cells have no self-crossing outline.
- Slow cases run beside the window and can be stopped, as today.

## Left to the builder

The exact nearness at which a place is skipped, how the loose cells of a cluster start their slide, the choice of the piece
and line of a cut, the thinness limits, the parameter and flag names, the tests.
