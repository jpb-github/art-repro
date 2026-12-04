# Transformation "Shaping": design

Date: 2026-12-04. Status: approved by the user. Builds on `2026-12-04-curving-design.md`.

"(my call)" marks a choice the user has not made; everything else was asked for or agreed.

## Intent

The second transformation of the elements: each is pinched into a waist at a certain level, narrowing in a smooth curve from its
unchanged foot and widening again above. Used alone or with Curving; with both, shaping comes after curving.

## Non-goals

Showing the shapes on screen or in the 2D drawing. More than one waist. Growing a top side by side (offered, not chosen). A gap
between elements. Changing the foot.

## Approaches

How to build it:

- **Reshape the finished element** (chosen, my call): build it with its top, then move all surfaces of the solid, as curving does,
  so top faces and cutouts follow.
- Loft scaled outlines, then cut the top: the cutouts of funnels, dishes and tubes would no longer fit.
- Mesh (STL): robust, loses the exact solids.

How a wider top is limited:

- **Whole top** (chosen by the user): the top keeps its outline; the tightest side limits all of it.
- Side by side: more room used, lopsided tops. Not chosen.

## Settings (names, ranges and defaults are my call)

In the group "Transformation", under Curving.

| Setting | Default | Range | Meaning |
|---|---|---|---|
| Shaping | off | off, on | the other settings show when on |
| Waist level | 50 % | 0 to 100 | height of the narrowest point, in % of the element's average height; 0: only growing; 100: only narrowing, to the top |
| Waist | 30 % | 5 to 60 | how much narrower the element is there, in % of its average width |
| Top size | 120 % | 50 to 180 | width at the top, in % of the width at the foot |
| Shaping randomness | 30 | 0 to 100 | 0: all elements ask the same; more: level, waist and top size vary by up to that share |
| Shaping seed, "New waists" | drawn | | behaves like the other seeds |

"Average" is each element's own (my call): its height as given by the height map, whatever its top shape, and its width taken as a
whole: the cross-section is scaled about the element's middle line, equally in every direction.

## The shape

- Foot: unchanged, on the backing; the side leaves it gently.
- From the foot to the waist a smooth S curve, round at the waist, then widening in another S curve to the top size at the
  element's height.
  Parts of a top standing above that height keep the top size.
- Waist level 0 (asked by the user): no waist, the element only grows from its foot to the top size; a top size under 100 % then
  counts as 100 % (my call). Waist level 100: the element only narrows, to the waist width at the top; the top size plays no part.
  Randomness leaves a level of exactly 0 or 100 alone; other levels may reach 0 or 100 by it (my call).
- A level close to 0 makes a short, sharp narrowing just above the foot: that is what is asked.
- Top size under 100 % is allowed. A top never ends narrower than the waist: a smaller asked top gives a waist-wide top (my call).
- The waist narrows everything there, cutouts included: walls and borders of funnels, tubes and the like get thinner in the same
  proportion (30 % waist: walls 30 % thinner at that level) (my call: accepted, not corrected).

## With curving

The element is curved as today (curving does not know about the waists), then shaped around its curved middle line: cross-sections
stay square to it.

## Interference

- Waists only free room. Tops wider than the foot are limited: outside elements first, each takes the largest top, up to the asked
  one, with which it runs into no neighbor and no side of the frame and does not fold on itself where curved. Overlaps up to 0.1 mm
  are not counted, as for curving.
- A concave element whose waist itself would run into a neighbor gets a smaller waist, or none (my call).
- Never an error. After saving the app says how many elements got a smaller top than asked, and how many a smaller waist.

## What to expect (throwaway estimate, 30 % waist at half height, 120 % top, three seeds each)

| Paving | Tops reaching 120 % | Typical top |
|---|---|---|
| fitted, 25 cells | 3 % | 103 % |
| fitted, 60 cells | 0 % | 102 % |
| fitted, all elements the same height | 0 % | 102 % |
| loose, max fit 3 mm | 24 % | 112 % |

With whole tops and fitted cells, elements share their edges, so a top has almost no room to grow: the visible effect is the waist,
with tops back to about the foot size. Wider tops need loose cells with some space, or large height differences at the outside.

## Files, size and time

Only the STEP changes; with shaping on, its name gets the shaping seed after the others. Every shaped element must be one valid solid
after reading it back; one that is not gets less shaping or none. Build time and file size with about 180 elements are measured and
reported.

## Tests (targeted, no full run without asking)

Real STEP runs read back, with every top shape, on fitted, concave, loose and geometric pavings, with and without curving: one valid
solid per element, foot unchanged, the waist at the asked level and width, the top size, no overlaps beyond the tolerance, nothing in
the frame. Form: settings shown only when on, seed and button, remembered values, layout at 930 x 640.

## Left to the builder

The exact curve, the surface refinement, how interference is computed, module and function names, the place of the button, wording.
