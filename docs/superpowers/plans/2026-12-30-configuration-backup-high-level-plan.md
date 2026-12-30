# Configuration backup and loading: high-level plan

Spec: `docs/superpowers/specs/2026-12-30-configuration-backup-design.md`. Status: approved by the user.

**Goal:** every "Generate" keeps `configuration.json` beside its files, "File > Load configuration..." brings it back, and
"Embedded code" leaves the Generate dialog.

**Way of working** (project rules): each task is detailed here just before it is done, then done in this session, test first,
with only its targeted tests, and marked done. No commit unless asked.

## Global constraints

- File name `configuration.json`, UTF-8, in the subfolder of the run (`outputs.folder_name`).
- It is written before anything else of the run and stays after a failure or Cancel; the other files stay all or nothing.
- It holds the form as typed (`form.raw()`, also the settings that do not apply), not the normalised `params` of the
  generators, which replace those by their defaults.
- Reading and writing are in `app/configuration.py`, without Qt. Nothing changes under `core/` or `generators/`.

## Review focus

- A hand-edited or damaged file (not JSON, not UTF-8, a list, another application, wrong types): a message, never a crash, and
  nothing half loaded.
- Values that are each fine but not together (a groove deeper than the border): loaded as written, the form marks the error,
  no paving is drawn.
- Loading while a paving is computing beside the window: the old result is never shown.
- Loading, then "Generate" in the proposed folder: the same subfolder again, not one inside it.
- Parameters changed, the app closed and started again, then a load: it still asks.
- Colors on and another filament library than when saved: the message about the swatch, the app stays usable.

## Tasks

- [x] **1. Remove "Embedded code"** (`app/outputs.py`, `app/generate_dialog.py`): `LATER` and the disabled boxes go.
  Tests: `tests/test_generate.py` (the dialog lists the six outputs only).
  - Detail: drop `outputs.LATER`, its import, the loop and `GenerateDialog.later`; the test asserts no check box of the
    dialog is beyond the six of `boxes`.
- [x] **2. Write the configuration** (new `app/configuration.py`, `app/main_window.py`): written when "Generate" starts,
  asked about with the other files, written again by "Save again".
  - Interface: `NAME = "configuration.json"`; `write(path, values: dict, outputs: tuple) -> None` (through a temporary file,
    raises `OSError`). Content: `application`, `version` (of `VERSION`), `saved` (local date and time), `outputs` (keys of
    `outputs.CHOICES`), `settings` (name: value).
  - Tests: new `tests/test_configuration.py` (content); `tests/test_generate.py`: present after success, failure, Cancel and
    a failed save; "no" to replacing leaves the old one; a folder that cannot be written generates nothing; "Save again"
    copies it. Its file lists, and those of `tests/test_print_files.py`, `test_main_window.py` and `test_gui_smoke.py`, are
    brought up to date.
  - Detail: `generate` asks about an existing file with the others, writes it (folder made, temporary file, replace) before the
    match file; a copy in the staging folder is added only by "Save again". The module takes the name and version of the app
    from `app/about.py` (which imports Qt; the module itself uses none).
- [x] **3. Load a configuration** (`app/configuration.py`, `app/framed_art_tab.py`, `app/main_window.py`): the menu "File",
  the loading and its message.
  - Interface: `read(path) -> Configuration(values: dict, outputs: tuple, notes: tuple)`, raises `ConfigurationError`;
    `notes` name the unknown settings and the refused values (left out of `values`, so they take their default).
    `FramedArtTab.load_configuration(values) -> tuple` (notes about the swatch): reset, put the values, draw the paving.
  - Detail: `configuration.canonical(values)` gives every parameter but the swatch filaments in one spelling (missing: the
    default); `read` refuses a value the part itself refuses. `MainWindow` takes `choose_file`, `report_load_error` and
    `show_notes` (`app/save_flow.py`).
  - Tests in `tests/test_configuration.py`: round trip of every parameter with none left at its default where it can differ;
    the cases of the review focus; the menu (place, shortcut, disabled while busy); the outputs in the Generate dialog; the
    remembered folder.
- [x] **4. Confirm before replacing unsaved parameters** (`app/framed_art_tab.py`, `app/main_window.py`).
  - Interface: `FramedArtTab.mark_saved() -> None` (called when "Generate" has written the file, and after a load; kept with
    `settings.remember_form("framed_art_saved", ...)`); `FramedArtTab.unsaved_changes(values: dict) -> bool` (the current
    values are not the saved ones and `values` would change them). `MainWindow` takes `confirm_load` in its constructor, like
    the other dialogs.
  - Tests in `tests/test_configuration.py`: no question on a first launch, after "Generate" (also a failed one), after a load,
    after changing a value back, or for a file equal to the screen; a question after a change, after a restart, and with
    remembered values but nothing marked saved; "No" changes nothing.
  - Detail: both sides are compared through `configuration.canonical`; the tab marks a first launch (nothing remembered)
    as saved; `confirm_load` is asked after the file is read.
- [x] **5. Documentation** (`CLAUDE.md`): a paragraph on the configuration file, and "Embedded code" out of the one on
  "Generate".
