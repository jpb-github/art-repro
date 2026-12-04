# Match Filaments Implementation Plan (high level)

> Way of working of this project: each task is detailed just before it is executed, tested with its own tests only, then marked done here.

**Goal:** a button that writes, for the chosen swatch, an Excel extract of the real filaments of every manufacturer that come near its colors.

**Architecture:** `core/filament_match.py` reads the workbook, matches and writes the extract. The workbook ships in `app/assets/`. The framed art tab gets the button and the save dialog. The generators do not change.

**Tech Stack:** Python 3.14, PySide6, pytest, `.venv`.

**Spec:** `docs/superpowers/specs/2026-12-04-filament-match-design.md`

## Global Constraints

- Workbook: `app/assets/filament_database.xlsx` (moved from `examples/`); a file of that name in the settings folder replaces it.
- Sheet "PLA Colour Entries"; a missing sheet or column is reported with the reason and nothing is written.
- Shininess: matte to matte, normal to standard, silk to silk, metallic to metallic and glitter; no other put in its place.
- Nearness in OKLab: very close up to 0.04, close up to 0.08, approximate up to 0.15, farther not listed. Discontinued left out.
- Extract: sheet "Summary" (all 25 manufacturers, most colors covered first, then nearest; "none close"; a manufacturer without
  the shininess says so) and sheet "Matches" (up to 3 per color and manufacturer, nearest first).
- Backing and frame paints are not matched. Colors off or no swatch: as before.
- `core/` standard library only, no new dependency. The window stays usable at 930 x 640.
- No subagent and no full test run without asking. No commit unless asked. Branch `framed-art`.

## Review Focus

- A workbook saved again by Excel (shared strings instead of inline ones) still reads.
- A swatch of one color, and a color that nothing comes near.
- Names with `&`, `<` or `™` in the extract: Excel opens it without repair.
- A target file open in Excel: reported, another name asked, nothing half written.

## Tasks

- [x] **1. The workbook's new place** - move it, point the tool, `.gitignore` and the documents at it; check it ships in the installer's staging.
  - `git mv examples/PLA_Filament_Colour_Database_v2.xlsx app/assets/filament_database.xlsx` (`examples/` stays ignored, `app/assets/`
    is not, so `.gitignore` needs no change).
  - New path in `tools/filament_workbook.py` (docstring), `tools/make_filaments.py` (docstring), the strategy document, CLAUDE.md.
  - Check: `installer.build_msi.stage` into a scratch folder holds `app/assets/filament_database.xlsx`.
- [x] **2. Reading and matching** - read the entries (both ways Excel stores text), the settings-folder file winning, the matching rules and the order of the summary.
  - `core/filament_match.py`: `read_database(path)` finds the sheet by name and the columns by their headings; inline, shared and
    plain cell values; `DatabaseError` with the reason (no file, not an Excel file, sheet or column missing, no entry). A row
    without manufacturer or readable hex is skipped and counted. `load_database(shipped, user)`: the user's file when it exists,
    also when it cannot be read.
  - `match(entries, wanted)`: per manufacturer and wanted color up to 3 `Choice`s, nearest first; whether the manufacturer has the
    shininess; manufacturers by colors covered, then total distance of the nearest, then name; the colors nobody covers.
  - Check: `tests/test_filament_match.py` (small workbooks made by the test, and the shipped one).
- [x] **3. Writing the extract** - the two sheets with filled color cells and links, written through a temporary file; read back by tests and opened once in Excel.
  - `write_extract(path, swatch_name, result)`: own small xlsx writer. Color cells filled with their color, black or white text.
  - "Summary": Manufacturer, Colors covered, one column per wanted color (name and hex, heading filled); cell "line, name
    (nearness)", "none close" or "no <shininess> filament". "Matches": Wanted color, Manufacturer, Product line, Color name,
    Color, Nearness, Difference, Link, Value from; a color without any filament keeps a line saying so. Headings frozen, filter.
  - Links only for http(s), characters a link may not hold are percent-encoded; control characters are dropped.
  - Written to a temporary file beside the target, then renamed; `PermissionError` passes on and leaves nothing behind.
  - Check: tests read the file back with `zipfile`; a copy with `&`, `<`, `™` and the real workbook's links is opened in Excel.
- [x] **4. Screen and docs** - the button "Match filaments", the save dialog, the messages, a locked file; layout at 930 x 640 with real fonts; README, CLAUDE.md.
  - The button sits in the swatch field, under the list; usable with colors on, a swatch chosen and nothing being generated. The tab
    emits `match_requested(swatch, shininess, filaments)`.
  - The main window reads the workbook first (a broken one is reported, no dialog), asks the file name (`Match <swatch>
    <shininess>.xlsx`, characters a file name cannot hold replaced), writes, and says in the status bar and the log where, and how
    many colors have no close filament anywhere. A file that cannot be replaced is reported and the dialog comes again.
  - Check: `tests/test_filament_screen.py`; `test_colors_screen.py` with real fonts; a picture of the form at 930 x 640.
