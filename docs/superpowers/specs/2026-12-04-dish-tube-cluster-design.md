# Element top shapes "dish" and "tube cluster": design

Date: 2026-12-04. Status: approved by the user. Extends `2026-12-03-top-shapes-design.md`; what is not said here is as there.

"(my call)" marks a choice the user has not made; everything else was asked for or agreed.

## Intent

Two more top shapes in "Element top shapes": a shallow hollow (dish), and a cluster of small funnels that share their walls, so
that an element reads as a piece of coral.

## Non-goals

Round separate holes (the other tube cluster, seen and not chosen). Point, ridge, terraces, a rounded edge on the beveled rim.
Rounded walls or rims on the cups (my call). Mixing shapes in one piece. Showing the tops on screen or in the 2D drawing.

## Approaches (tube cluster)

- A. Round holes of mixed sizes in a flat top: simple cones, small risk; looks like bowls set into a plate.
- **B. Funnels sharing walls** (chosen, after pictures of both): the top is nearly all hollow, with thin walls. One irregular funnel
  per cup, so more elements may need a fallback, builds are slower and files bigger.

## Shapes and settings (ranges and defaults are my call)

| Shape (list name) | Settings | Random per element |
|---|---|---|
| dish | depth 7 mm (0.5 to 100), rim 1.2 mm (0.4 to 10) | where the lowest point is |
| tube cluster | cup size 10 mm (3 to 40), wall 1.2 mm (0.4 to 5), depth 12 mm (1 to 100) | where the cups are |

Both draw from the tops seed: "New tops" is enabled for them and the STEP name carries the seed. Only the chosen shape's settings
are shown.

- **Dish:** a smooth curved hollow from the inside of the rim down to one lowest point near the middle. The rim stays at the
  element's height and is flat. Never deeper than 70 % of the height.
- **Tube cluster:** the top inside an outer wall is shared out into irregular cups of about the cup size across, so large and small
  elements look alike (my call: a size, not a number of cups). The wall setting is the width of the outer wall and of the walls
  between cups; the wall tops are flat at the element's height. Each cup is a funnel with rounded corners and a small flat bottom.
  The depth is a maximum: a narrow cup is shallower, and none takes more than 70 % of the height (my call).
- Walls and rims are nowhere thinner than 70 % of the asked width, as for the funnel border.

## Elements that cannot take the shape

Never an error; counted after saving as for the other shapes.

- An element with room for one cup only gets one; with room for none it stays flat.
- A cup that cannot be cut is tried again on a simpler outline; if it still fails it stays solid and the element counts as
  reduced. An element with no cup cut counts as left flat.
- A dish that must be shallower than asked, or have a narrower rim, counts as reduced; a cup shallower than the depth because it is
  narrow does not (my call).

## Files, size and time

Only the STEP changes: one valid solid per element, checked after reading it back, since cuts can fail without any error.
At about 180 elements the tube cluster is expected to give files of 100 MB or more and to take a few minutes. This is an estimate:
the build is measured and the figures reported before the feature is called done.

## Tests (targeted, no full run without asking)

Real STEP runs read back, both shapes on default, concave, loose and geometric pavings: one valid solid per element, footprint
inside the flat one, highest point at the element's height, volume less than flat, the thinnest wall or rim measured, every cup
that is claimed really cut, fallbacks counted. Form: the settings of the new shapes shown only for them, New tops and the name.

## Left to the builder

How the cups are placed and their outlines and the dish surface are made, module and function names, wording.
