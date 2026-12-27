# Wiring diagram and WLED map (approved 2026-12-17)

## Intent

The "Wiring diagram" entry of the Generate dialog (disabled, "later") becomes real. Each element will get a 5 mm WS2812B RGB
LED inserted in the backing, at the centre of the element. The option makes the drawing a builder needs to wire them and the
file WLED needs to drive them as a matrix with holes.

## Goals

- An SVG at true size (as the 2D map): the frame outline and the elements in light grey, a cross at the LED place of each
  element, the data line, the power lines and the power injection points.
- A `ledmap.json` for WLED mapping the LEDs onto a hollow matrix.
- Quick, 2D only, no CadQuery: runs with the other quick parts.

## Non-goals

- No LED hole in the 3D model or the print files (a later feature; the tree support of inside lighting will have to clear it).
- No wire gauge, connectors, controller or power supply choice. No embedded code (its own "later" entry).
- No shortest-path routing.

## Design

**LED place.** The centroid of the element (`Element.centre`); when that is not inside the element (concave), the label point
(`Element.label`, the point farthest from the outline). The cross is 4 mm, a line of 0.3 mm, with the element number and the
LED index next to it, e.g. `12 · LED 15`.

**Strand.** Reading-order snake on the rows of `core.elements.number_elements` (the numbering rows): row 1 left to right, row 2
right to left, and so on. LED index (from 0) = place along the strand. On a reversed row it differs from the element number.
Rows are exposed by the element module (a new function returning the rows), not recomputed.

**Lines.** Data line (green) from the cross of each LED to the next one; at a row change it goes straight to the next row's
first LED. Power: a red line (5 V) and a dashed dark line (GND) run beside the data line, offset 1.5 mm each side; drawn as a
bus along the strand. Colors keep contrast on the light grey elements. A legend sits below the frame.

**Power injection.** Injection at LED 0 and at the first LED of a row, so that no run (LEDs fed from one injection point to
the next, or to the end) has more than `wire_inject` LEDs (form field, default 50, 2 to 500). A row longer than the limit
gets its own points inside it, at the LED where the run is full. Each point is a filled red square with a label "+5V n",
the run length and the current at 60 mA per LED ("up to 3.0 A"). A run never crosses a point; a single row with more LEDs than
the limit is split in the row.

**WLED map.** `{"width": W, "height": H, "map": [...]}`, `W*H` entries row by row from the top left, each the LED index or -1
(a hole). The grid covers the opening of the frame (the backing seen through the frame). The cell size is `wire_cell` mm
(form field, default 0 = auto): auto is 10 mm (changed 2026-12-27: a coarse grid spoils the effects), more when a side would need over 255
cells (WLED's limit), less, in steps of 0.5 mm, when two LEDs would share a cell; when they still do at the smallest size the
part fails with a message. A
grid over 65536 cells fails with a message saying to give a cell size (WLED's limit).

**Part.** `framed_art_wiring`, `cached=False`, `build_wiring.py` (standard library only), the same command line as the front
view (paving, map options, `f06_request`) plus `--inject` and `--cell`, and two outputs: the SVG and the JSON. Names end in
`seed C-P-H` as the 2D map, plus ` wiring` before the extension (`... wiring.svg`, `... ledmap.json`). Rules in `core/wiring.py`
(copied as `f20_wiring.py`, a test keeps them equal), standard library only.

**Window.** The fields `wire_inject` and `wire_cell` are in a new form group "Wiring"; `app/outputs.py` gets `WIRING`, removed
from `LATER`, which runs the part and keeps its two files. Disabled with a note when the paving has no element.

## Approaches

- Snake over the numbering rows (chosen, by the user): predictable, matches the numbers, simple map. More wire on irregular
  layouts.
- Shortest path (nearest neighbour and 2-opt): least wire, but the strand does not follow the numbers. Rejected.
- Injection at fixed LED counts mid-row vs at row starts: row starts chosen, since a feed can come in at the frame edge; a row
  longer than the limit is split inside anyway.

## Left to the builder

Exact colors and line widths (keep to the style of `svg_text`), the legend layout, the precise rows function, the test data.
Tests: LED order and index of a reversed row, centre outside a concave element, injection runs never over the limit, auto cell
has no collision, JSON holds each index once, copy equals core, SVG parses.

## Change of 2026-12-25 (asked by the user)

The drawing is seen from the back, where the wires are soldered (x mirrored, text not). The three wires are one line.
The LED numbering is 4.5 mm (was 2.2), centred below the cross; the injection labels 3.5 mm. The WLED map is unchanged:
it is the piece seen from the front.
