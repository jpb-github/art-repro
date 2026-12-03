# Framed Art tab: design

Date: 2026-12-03. Status: approved by the user; implemented.

## Intent

`WORKLOG.md` describes "Coral", a wall art piece: a wooden frame whose backing panel carries LEDs, covered by hollow 3D-printed
elements. This is the first step: a new tab that defines the **wooden frame and its backing**, shows the frame from the front,
and writes a 3D model of it. Later steps (elements, LED layout) build on these parameters.

## Goals

- A new tab "Framed Art" in the app, next to Drawer Blocks, with the same look and way of working.
- The parameters below, validated live, remembered between launches.
- A 2D front view, drawn live in the tab, and a button that saves it as an SVG file.
- A button that builds the 3D model of the frame with CadQuery and saves it as a STEP file.

## Non-goals

Dimensions on the 2D view; a 3D preview inside the app; a cut list or cutsheet of the frame; the 3D-printed elements, LEDs,
wiring or controller; corner joints other than mitres; hardware to hang the frame; a release or MSI build.

## Parameters

| Name | Form line / field | Default | Limits (mm) | Meaning |
|---|---|---|---|---|
| `width` | Frame / W | 300mm | 50 to 3000 | outer width of the frame |
| `height` | Frame / H | 200mm | 50 to 3000 | outer height of the frame |
| `border` | Border / Thick | 18mm | 3 to 100 | thickness of a side, as seen from the front |
| `depth` | Border / D | 50mm | 10 to 500 | depth of a side, front to back |
| `backing` | Backing / Thick | 6mm | 1 to 30 | thickness of the backing panel |
| `groove` | Backing / Groove | 6mm | 1 to 50 | depth of the groove cut in the sides |
| `rear_space` | Behind / Space | 15mm | 0 to 400 | from the back edge of the sides to the back face of the backing, for the electronics |

Lengths are typed as elsewhere in the app (mm by default; `30cm` is understood).

Refused, with the message under the named field:
- `border`: twice the border leaves no opening in the width or the height.
- `groove`: not smaller than the border, or not larger than the backing play (0.5).
- `rear_space`: rear space plus backing thickness not smaller than the depth (nothing would be left in front).

## Geometry

Axes as in `core/drawer_view.py`: x = width, y = depth with 0 at the front, z = up. Units mm.

- Four sides with 45 degree mitres, each `border` thick and `depth` deep; top and bottom are `width` long on the outside,
  left and right are `height` long.
- Opening: `(width - 2 border) x (height - 2 border)`: 264 x 164 by default.
- Groove: in the inner face of every side, `groove` deep, as wide as the backing is thick (no play in this direction),
  running the full length of the side, mitre to mitre. It lies from `y = depth - rear_space - backing` to `y = depth - rear_space`.
- Backing: one panel, opening plus twice the groove, less 0.5 play on each side: 275 x 175 by default, centred.
- By default 29 is left in front of the backing (LEDs and elements) and 15 behind it.

## The tab

- Left: the form. Right: the front view, always following the form; a message instead when the form is invalid.
- Front view: the outer rectangle, the opening, the four mitre lines, the visible backing in the opening, and, dashed, the
  hidden bottom of the groove and the hidden edge of the backing. No dimensions, no text.
- Under the view's side, a short read-only line: backing size, space in front, space behind.
- Buttons, bottom right: Reset to defaults, 2D view (saves SVG), 3D model (saves STEP, primary).

## Files and outputs

- `Framed Art front 300x200.svg`: drawn at true size (the SVG's width and height in mm), same shapes as the view in the tab.
- `Framed Art 300x200x50.step`: five named solids (Side top, Side bottom, Side left, Side right, Backing) with a wood colour,
  no two overlapping.
- Both go through the existing runner, cache and save flow (save dialog opens when the generation ends, "Save again" works).

## How it is built

- `core/frame_rules.py` (standard library only): validation, derived sizes and the shapes of the front view.
- `generators/FramedArt/skills/framed-art-generator/scripts/`: `f01_rules.py` (exact copy of the rules, a test keeps them
  equal), `build_front_view.py` (writes the SVG, standard library only), `build_model.py` (CadQuery, writes the STEP). Command
  line, last line `OK` or `FAILED: ...`. Then `python tools/sync_generators.py --update-manifest`.
- `core/catalogue.py`: two parts with the same parameters, `framed_art_front` and `framed_art_model`.
- `app/framed_art_tab.py` and `app/front_view.py` (paints the shapes); `main_window.py` connects the tab and its busy state;
  `save_flow.py` gets an SVG filter. `app/theme.py` stays unchanged.
- `requirements.txt` gets `cadquery>=2.8`. `README.md` and `CLAUDE.md` are updated (CLAUDE.md says CadQuery is not a dependency).

## Approaches considered

1. A small STEP writer of our own: no new dependency, but only flat-faced parts; the later coral elements would need a CAD
   library anyway.
2. **CadQuery (chosen by the user)**: a real CAD kernel that can also make the later elements. Cost: a much larger install; the
   installed app downloads it at its first launch. Checked: CadQuery 2.8.0 installs in `.venv` on Python 3.14.10 and builds
   solids. Python 3.11 to 3.13, which the installer also accepts, were not checked.

CadQuery is imported only by the generator script, which runs in its own process, so the app does not start slower.

## Tests

Rules (defaults, derived sizes, each refusal), the copy of the rules, the catalogue parts (names, command lines), both
generators run for real (the STEP is read back: five solids, bounding box 300 x 50 x 200, no overlap), the tab (form, view,
buttons) and the window wiring.

## Left to the builder

Internal names, the exact colours and line widths of the view, the hint text, the layout details of the card.
