# Art Frame Generator

**Design a piece of 3D-printable wall art in a few minutes.** Art Frame Generator is a Windows desktop app that creates a wooden frame filled with a unique, organic composition of coral-like elements. You choose the size, shapes, heights and colors; the app draws it and writes the files you need to build it.

![A sample framed art: 20 six-segment rounded elements with dished tops, curved and shaped, in a light wood frame](docs/images/sample.jpg)

*3D view of a sample model made with the app: 20 rounded elements with dished ends, curving and shaping, in the "Coral reef" colors.*

## What it does

- **Builds the frame:** four mitred wooden sides and a backing panel set in a groove, with room behind for lights or electronics.
- **Composes the artwork:** a random flowing contour, filled with a paving of cells that become the elements to print.
- **Sculpts the elements:** a height map sets how far each one stands out. Tops can be flat, cut, faceted, domed, funnels, bevelled, dished or clusters of tubes. Elements can also be curved, and pinched into a waist.
- **Colors them with real filaments:** themes inspired by nature, painters and periods, and a list of matching filaments from 25 manufacturers.
- **Writes the files:** a true-size 2D map, a 3D model, print files arranged on plates, an element list and a filament shopping list.

Every random choice has a **seed number**. Note it down, or keep the generated file names, and you can get exactly the same design again.

## Install

You need Windows and [Python](https://www.python.org/downloads/) 3.11 to 3.14 from python.org.

1. Download the `.msi` installer from the [latest release](https://github.com/jpb-github/art-repro/releases/latest).
2. Run it. It installs for your user account only.
3. Start **Art Frame Generator** from the Start menu. The first launch downloads the libraries it needs, so be online and give it a few minutes.

## Usage guide

The window has the settings on the left, grouped in collapsible sections, and a live front view on the right. Lengths are in millimetres. A field in error is highlighted, and its section opens by itself.

### 1. Set the frame

In **Frame**, enter the outer width and height, the thickness and depth of the border, the backing and groove, and the space to leave behind the backing. Choose the frame color in **Colors**.

### 2. Draw the contour

In **Contour**, set how much of the opening the artwork covers and how irregular its outline is. Click the **die** next to the seed to try another shape. You can always type an old seed to get its shape back.

### 3. Pave it with cells

In **Shapes**, choose the approximate number of cells, their number of segments, their irregularity and a **smooth** or **geometric** outline. **Fit** decides how they sit together:

| Fit | Result |
|-----|--------|
| `-1` | Cells share their edges, like a mosaic |
| `0` | Separate cells pushed together until they touch |
| more than `0` | Separate cells, with gaps of up to that many mm |

Press **Draw paving** to place the cells. With separate cells this takes a few seconds, and about three quarters of the requested number fit.

### 4. Give them height

In **Height map**, choose the style of the regions, the lowest and highest height, the number of steps and how smooth the transitions are. Use **Height map** and **Element heights** above the view to compare the map with the result.

### 5. Shape the elements

- **Element top shapes:** pick the finish of the tops: flat, oblique, faceted, rounded, funnel, beveled, follow map, dish or tube cluster.
- **Transformation, Curving:** bends each element along an arc.
- **Transformation, Shaping:** adds a waist and widens or narrows the top.

These show in the 3D model, not in the front view. The app avoids collisions: where there is not enough room, an element is curved or widened less than asked, and a message tells you how many. Separate cells (Fit `0` or more) leave more room than a mosaic.

### 6. Choose the colors

Switch **Colors** on, then choose the number of colors (1 to 6), a vividness, a shininess and a **swatch** from the list. Colors can follow regions, element height or amount of curving. Pick a **backing color** that harmonizes or contrasts with the swatch. The **Colors** view shows the result and counts the elements per color.

### 7. Choose how to print

In **Fabrication**, choose the print method and the printer: Bambu Lab P1S, Anycubic Kobra 3 Max, or a custom bed size. With **inside lighting**, the elements are printed hollow in a translucent filament, so a light behind the backing shines through them. Three more settings appear: the **skin thickness** of the walls and top (1.2 mm), the **bottom thickness** of the floor (2 mm) and the **border width** of the floor ring round the open middle (5 mm). Each element comes with a removable tree-like support that stands in the opening and is pulled out downwards, with the element's number cut out of its base plate: switch your slicer's own supports off, and keep each element and its support together. This works for straight elements only: switch curving and shaping off. Funnel and tube cluster tops, and any element that cannot be hollowed, are left out and listed in `plates.csv`.

### 8. Generate the files

Press **Generate**, tick what you want and choose a folder. Everything goes into one subfolder of it, named after the size, the seeds, the printer and the colors, such as `Framed Art print 300x200 seed 3-4-5-0 P1S` (also when you make no print files). Existing files are replaced only after asking.

| Output | Format | Use |
|--------|--------|-----|
| 2D map | SVG, true size | Black and white drawing with numbered elements and a cross where each LED hole is drilled, to print and lay out on the backing |
| Full 3D model | STEP | Frame, backing and every element, for CAD or your slicer |
| Print files | STEP plates | The elements for opaque printing or, for inside lighting, hollow with their supports; one color per plate, with `plates.csv` saying where each one is |
| Wiring diagram | SVG, true size | Seen from the back: a cross at the middle of each element for a 5 mm WS2812B LED, the single strand (one line for +5 V, data and ground), and the power injection points with the LEDs and current each feeds |
| WLED map | JSON (`ledmap.json`) | The LEDs on a matrix with holes (-1), to load in WLED as a ledmap; made with the wiring diagram |
| Element list with colors | CSV | Which filament each element is printed in (needs colors on) |
| Color match file | Excel | Real filaments close to your colors, by manufacturer (needs colors on) |

The strand runs through the elements in the order of their numbers, in snake: the first row from left to right, the next from right to left, and so on, so on a reversed row the LED number is not the element number (the diagram shows both). In **Wiring**, set the most LEDs fed from one injection point (50; a LED takes up to 60 mA) and the cell size of the WLED map (0: about 10 mm, finer if two LEDs would share a cell).

On the plates, the elements stand on their foot, at least 5 mm apart, and cover at most 80 % of the bed. Each has its number from the 2D map engraved underneath (for inside lighting the shell has no number: it is raised on the plate of its support, in a sans-serif font, read from above). An element that cannot be printed or engraved is listed in `plates.csv` with the reason. Slicing settings are up to your slicer.

The color letters on the map match those in the lists and plate names. Large designs with complex tops can take a few minutes to build and produce files of 100 MB or more. **Cancel** stops the work and saves none of these files, and **Save again** saves the last result to another folder.

Every **Generate** also writes `configuration.json` into the subfolder, with all the settings and the outputs you ticked. It is written first, so it is there even when the generation fails or is cancelled. To get those settings back, use **File > Load configuration...** (Ctrl+O). The app asks before replacing settings that no generation has saved. Your own filament files are not in it.

### Recipe for the sample picture

| Section | Settings |
|---------|----------|
| Frame | 300 x 240 mm, border 16, depth 45; light wood |
| Contour | 8 segments, coverage 66, randomness 35, seed 482913 |
| Shapes | 28 cells, 6 segments, randomness 30, smooth, fit 1.5, rotation 15, seed 11 |
| Height map | radial, neighbours close, 18 to 48 mm, 6 steps, 7 regions, smoothness 70, seed 9 |
| Tops | dish, depth 8, rim 1.4, seed 0 |
| Curving | on, 28 %, randomness 45, seed 31 |
| Shaping | on, waist level 45, narrowing 30, top size 135, randomness 30, seed 12 |
| Colors | 4 colors, any vividness, matte, "Coral reef", color map with 7 curved bands, seed 5, backing "harmony light" |

### Tips

- Your settings and seeds are remembered between launches. **Reset to defaults** keeps the seeds.
- To use your own filaments, put a `filaments.csv` file (lines of `name,#RRGGBB,finish`) in `%APPDATA%\ArtFrameGenerator`.
- Filament colors come mostly from community data. Check a filament before buying it.
- **View > Log** shows what the generator is doing.

## For developers

```powershell
py -3.14 -m venv .venv
```

```powershell
.venv\Scripts\pip install -r requirements-dev.txt
```

```powershell
.venv\Scripts\python -m app
```

```powershell
.venv\Scripts\python -m pytest
```

| Folder | Contents |
|--------|----------|
| `app/` | The interface (PySide6) |
| `core/` | Rules, parameters, catalogue and runner (standard library only) |
| `generators/` | The scripts that write the SVG and STEP files (CadQuery) |
| `tools/` | Icon, filament data and the sample picture |
| `docs/superpowers/` | Design specs and plans, with the detailed behaviour of each feature |

- After editing anything under `generators/` or `seed/`, run `python tools/sync_generators.py --update-manifest`.
- To redraw the sample picture: `.venv\Scripts\python tools/render_sample.py`.
- To build the installer (needs WiX 5, see the script header): `python installer/build_msi.py`. The version comes from the `VERSION` file.

## License

Released under the [MIT License](LICENSE): use, change and share it freely, including commercially, as long as the copyright and license notice stay with it.

The license covers this project's own code. The libraries it uses (such as PySide6, CadQuery and Open CASCADE) keep their own licenses. The filament data in `app/assets/filament_database.xlsx` comes from the [Open Filament Database](https://openfilamentdatabase.org), [SpoolmanDB](https://github.com/Donkie/SpoolmanDB) and other published sources named in the workbook; product and brand names belong to their owners.
