# Transformation "Curving": design

Date: 2026-12-04. Status: approved by the user. Builds on `2026-12-03-top-shapes-design.md`.

"(my call)" marks a choice the user has not made; everything else was asked for or agreed.

## Intent

The group "Transformation" (renamed from "Vertical curves") holds transformations of the elements, to be used one, the other or
both. The first, **Curving**, bends each element from bottom to top by a random curve. The second, "Shaping", gets its own design.

## Non-goals

Shaping. A gap between elements (offered, not wanted). Showing the curves on screen or in the 2D drawing. Curves that twist or
change direction along the height (my call).

## Approaches

How to build it:

- **Bend the finished element** (chosen): build it with its top as today, then move all surfaces of the solid by one transform, so
  the top face and the cutouts bend with it. Tested on five top shapes.
- Curve the walls only, then cut the top: cups and funnels would break through leaning walls.
- Mesh (STL): robust, but loses the exact solids.

Kind of bend:

- Lean (sideways more and more towards a level top): keeps the heights; was recommended.
- **Arc** (chosen, after a picture of both): the element is wrapped round an arc, so the top tilts. Heights are not kept.

## Settings (names, ranges and defaults are my call)

| Setting | Default | Range | Meaning |
|---|---|---|---|
| Curving | off | off, on | the other settings show when on |
| Curve | 30 % | 1 to 60 | how far the end of the element's middle line goes sideways, in % of the element's height |
| Randomness | 50 | 0 to 100 | see below |
| Curve seed, "New curves" | drawn | | behaves like the other seeds |

Each element asks for its own curve: the amount is the Curve value plus or minus up to the randomness share of it; the direction is
outwards from the middle of the paving, turned either way by up to randomness x 1.8 degrees. At 0 all ask for the same amount,
straight outwards; at 100 the amount is 0 to twice the value (at most 60 %) and the direction anything (my call).

## The bend

- The base stays on the backing, unchanged. The middle line of the element becomes a circular arc as long as the element was high.
- An arc has a smallest radius: where the element reaches further towards the inside of the bend than the radius, it would fold
  through itself. The radius is kept at least 1.25 times that reach (my call), which limits the curve of wide, low elements.

## Order and interference

- Elements are curved from the outside inwards; those not yet reached count as straight.
- An element tries the direction it asks for; if it would run into another element or into a side of the frame, other directions,
  nearest first, then less curve; if nothing works it stays straight. Elements keep touching as in the paving; overlaps up to
  0.1 mm are not counted (my call). Elements may still stick out in front of the frame.
- Never an error. After saving the app says how many elements were curved less than they asked and how many stayed straight.

## What to expect (throwaway estimate, default paving, 30 %)

About 15 of 21 elements are held back by the smallest radius; on average an element gets about half the curve it asks for, and
asking for 60 % adds almost nothing. Taller or narrower elements (more cells) curve more. Because the top tilts, the highest point
of an element is on average about 1.5 times its height, at most about 1.9 times.

## Files, size and time

Only the STEP changes; with curving on, its name gets the curve seed after the others (my call). Every curved element must be one
valid solid after reading it back; one that is not gets less curve or stays straight. Files are expected to grow 2 to 3.5 times
(estimate, from single elements); build time and size are measured and reported before the feature is called done.

## Tests (targeted, no full run without asking)

Real STEP runs read back, with every top shape, on default, concave, loose and geometric pavings: one valid solid per element, base
unchanged, no two elements overlapping beyond the tolerance (checked on the solids), nothing inside the frame's sides or backing,
the curve measured against what was asked and the counts. Randomness 0: all outwards. Form: settings shown only when on, seed and
button, remembered values.

## Left to the builder

How the surfaces are refined and the interference computed, module and function names, wording.
