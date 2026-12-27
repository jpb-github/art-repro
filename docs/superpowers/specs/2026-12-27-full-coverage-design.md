# Framed Art: full coverage of the frame

## Intent

The frame should be able to be filled with elements right up to its sides, instead of only inside a rounded contour.

## Goals

- An option "Full coverage" (off / on, off by default) next to the contour settings.
- Geometric fitted cells: the whole opening is tiled, 1 mm from every side; the outer edges follow the inner sides exactly, corners
  included.
- Smooth fitted cells: the outer cells reach the sides (minus the 1 mm) without being flattened against them.
- Loose cells are allowed too; their clearance to the sides is the fit value.

Not wanted: any change with the option off (same cells, same command lines, same file names), and cells that look squeezed against
the frame.

## Behaviour

### Contour

With the option on the contour is the rectangle of the opening less the clearance: 1 mm for fitted cells (fit -1), `fit` mm for
loose cells (0: they touch the sides). Segments, coverage, randomness and the contour seed do not apply. The height map, color map,
3D model, print files, wiring diagram and drawing use this rectangle like any contour.

### Fitted cells

The places are those of today's layers. Only places well inside the rectangle make a cell (my call: at least about 0.3 spacing from
a side), so their neighbours take up the rest and there are no slivers. Cells are the Voronoi cells of these places, cut to the
rectangle. This is the one case where a cell is cut. The number of cells stays about the asked one.

- Geometric: a side of a cell on the frame is a straight line on the 1 mm line. The frame corners are sharp. A joint where two cells
  meet the side stays on the line.
- Smooth: chosen approach A. The edges between two cells are as today. The outer side of an outer cell is a soft curve that touches
  the 1 mm line about its middle and pulls back towards the points where it meets its neighbours, leaving small notches along the
  frame. A corner cell is rounded at the frame corner and touches both sides. My call for the depth of a notch: about 17 % of the
  cell size (10 % as first written read as flat sides), a little different for each cell with the cell randomness. No curve ever passes the 1 mm line.

### Loose cells

Shapes, fit between cells and the packing towards the middle are as today. Differences:

- a cell is kept only when wholly inside the rectangle; one that would stick out is first slid back in if it has room;
- if it has none, it is tried with 90 %, 80 % and 70 % of its area, coming from the middle again each time; the largest that fits is
  kept, else the cell is left out.

So the elements stay grouped towards the middle and the fit value is the nearest they come to a side. (Changed after use: a last
pass that slid the outer cells out to the sides spread the elements and opened gaps inside; it is removed.) Loose shapes still
leave gaps, the ends and corners may stay emptier than the middle, and their number can differ from the asked one.

## Approaches (smooth fitted cells)

- A, chosen: each outer cell bulges to the side. Keeps the pebble look; leaves small notches.
- B: flat along the side, only the corners rounded. Covers more, but looks squished.

## Constraints

- `core/` stays standard library only; the rules change in `core/frame_paving.py` and its copy `f03_paving.py` together.
- The option is on the generator command line only when on.

## Left to the builder

Exact curve of the smooth outer side, the order of the sliding pass, the names of the parameter and flag.
