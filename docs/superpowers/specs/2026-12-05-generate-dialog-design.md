# One Generate button (approved 2026-12-05)

## Intent

Clean up the screen: the buttons "2D view", "Match filaments" and "3D model" become one "Generate" button, where "3D model"
was. It opens a small dialog with a check box per output.

## Design

- Outputs: 2D map (SVG), element list with colors (CSV), color match file (Excel), full 3D model (STEP); fabrication files,
  wiring diagram and embedded code are listed but disabled (designed later).
- Element list and color match need colors: without them they are disabled, with a note.
- The checked boxes are remembered; at first the 2D map and the 3D model. "Generate" in the dialog needs a checked box.
- After the dialog, one folder is chosen; files keep their automatic names; replacing existing files is asked once.
- The element list is written only when checked (one file: the one of the 2D view, or of the model when only the model runs).
- Quick files first, the 3D model last. Everything is saved when all of it is ready; a failure or Cancel saves nothing.
- "Save again" saves the whole last set into a folder chosen again.
- The generators do not change.

## Approaches

- One folder for the set (chosen): one question for up to four files.
- A save window per file: allows renaming each, but up to four windows.

## Tasks

1. `core.jobs.save_files`: copy a set of files into a folder, all or nothing. Done when tested.
2. `app/outputs.py` (what runs and which files), `app/generate_dialog.py`, the window's flow, the tab's button; the old
   buttons and the single-file save flow go.
3. Tests and docs (`README.md`, `CLAUDE.md`).
