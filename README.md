# Cutsheet Generator

Desktop app (PySide6) that generates cutsheets for the fabrication of wood furniture: the pieces to cut and how to cut them. Modelled on the Multiboard Generator (same layout, style sheet, tests, installer and way of working).

    py -3.14 -m venv .venv
    .venv\Scripts\pip install -r requirements-dev.txt
    .venv\Scripts\python -m app
    .venv\Scripts\python -m pytest

## Tabs

- Drawer Blocks: the pieces of MDF to cut for a block of drawers (outside box, drawers on outside slides, facades), from the available space; the list, with the pocket screws and drawer pulls, is shown live in one list, a perspective view of the block is always drawn under it, Generate saves the list as a CSV. Cutsheet packs the pieces on MDF sheets (size and saw kerf in the form) with edge-to-edge cuts and writes a PDF: a summary, one page per sheet with the numbered cuts, the kerf, the pocket screw marks and the cut instructions, and the pieces drawn large with their dimensions. It searches for 15 s on up to 80 % of the cores; Refine searches further from the last result. All dimensions in mm.

- Framed Art: a wooden frame with mitred corners whose backing panel sits in a groove of the sides, leaving room behind it for electronics (the first step of the Coral wall art, `WORKLOG.md`). Size of the frame, border thickness and depth, backing, groove and rear space in the form; the front view is drawn live. The settings are in collapsible groups (Frame, Contour, Shapes, Height map, and Element top shapes, Vertical curves and Colors, which have no settings yet); the groups left open are remembered, and a group opens by itself when one of its values becomes invalid. 2D view saves it as an SVG at true size, 3D model saves a STEP file (CadQuery). On the backing, a random paving contour (a smooth closed spline without loops, with concave segments at high randomness: segments, coverage, randomness) with a new seed at each launch and on New shape; the seed is shown, typing it brings the shape back, and the file names carry it. Inside the contour, a paving of cells: a first cell near the middle and layers around it, each turned by the rotation; count, segments, randomness, smooth or geometric outline, and Fit: -1 for fitted cells with shared edges, 0 for loose cells pushed together without being deformed, more for that space in mm between them (each slides on into free room, in the best of 8 orientations; gaps remain, about three quarters of the asked number are placed, and placing them takes several seconds, in the background). Cells are whole, kept when at least 80 % inside the contour. The paving has its own seed and New paving. The cells are placed only on New paving (with a new seed, or the one just typed); a change that affects them hides them. Inside the contour, a height map: regions (curved cuts, radial, spiral, curved bands, rings, patches), levels from a min to a max height in steps (random, neighbours close, ordered), smoothed transitions, its own seed and New heights. Every cell is an element with a number (from top left to bottom right, written inside it on screen and in the SVG) and a height, the average of the map over it, not rounded to a level. "Height map | Element heights" chooses what the screen shows in grey (the SVG has no greys). In the STEP each element is a solid named after its number, extruded from the backing towards the front by its height (a flat face at height 0; it may stick out of the frame). Both files are built from the values in the form, whether or not the cells are on screen, and their names carry the three seeds. The framed art is not cached.

## Files

- `core/` parameters, catalogue, runner, cache, jobs (parts: `drawer_blocks`, `framed_art_front`, `framed_art_model`); `app/` the GUI; `generators/` the generator scripts (`DrawerBlocks`, `FramedArt`).
- `docs/superpowers/specs`, `plans`: design and task list.
- After editing anything under `generators/` or `seed/`: `python tools/sync_generators.py --update-manifest`.
- `Drawer calculations.xlsx`: the spreadsheet the Drawer Blocks rules started from (some of its formulas were wrong, see the spec).

## Installer and releases

Per-user MSI (needs Python 3.11 to 3.14 from python.org; the libraries are downloaded at the first launch): `python installer/build_msi.py` (needs WiX 5, see the script header) writes `installer/output/CutsheetGenerator-<VERSION>.msi`. The version is the `VERSION` file (three numbers); a release is a commit "version X.Y.Z" tagged `vX.Y.Z`.
