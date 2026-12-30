# Configuration backup and loading (design, approved 2026-12-30)

## Intent
Every "Generate" keeps, beside its files, what was needed to make them, so that an earlier piece can be opened again in the app,
changed, or made again.

## Behaviour

### Backup
- Every "Generate" writes `configuration.json` into its subfolder, whatever outputs are checked.
- It is written first, on its own, as soon as the folder is chosen and any replacing agreed: it stays when the generation then
  fails or is cancelled, or when the other files cannot be saved. The other files are still saved all together or not at all.
- An existing one is replaced only after asking (with the other files); "no" writes and generates nothing. "Save again" writes it
  again with the other files. If it cannot be written, a message says so and nothing is generated.
- It holds: the application version, the date, every value of the form (seeds, the chosen swatch and its filaments, fabrication
  and wiring settings included, also those that do not apply at the moment) and the outputs checked in the Generate dialog.
- The values are those of the moment "Generate" was pressed.
- Not in it: window layout, open groups, the last folder, and the user's `filaments.csv` and filament workbook of the settings
  folder.

### Loading
- A new menu "File", first in the menu bar, with "Load configuration..." (Ctrl+O), disabled while generating. The dialog starts in
  the last folder used and lists JSON files.
- Loading replaces every value of the form; a value the file does not have takes its default, so the result does not depend on what
  was on screen. The checked outputs of the Generate dialog become those of the file. The paving is then drawn, as by "Draw paving".
- The loaded values are remembered like typed ones. Loading does not generate. The remembered folder becomes the one that holds the
  subfolder of the loaded file, so the next "Generate" does not put a subfolder inside a subfolder (a file that is not in a
  generation subfolder: its own folder).
- A file that cannot be read or is not a configuration of this application: a message, nothing changes.
- A message lists what could not be taken as written: unknown settings (a newer version), values the form refuses (they keep their
  default), and a swatch that the current filament library no longer makes, or makes with other filaments (the app then shows what
  the library gives, as it does now).

### Unsaved parameters
- Loading asks "replace the current parameters?" (No by default) when they are not saved anywhere and the file would change them.
  It asks after the file is read, so a bad file only gives its message. "No" changes nothing.
- Saved means equal to the values of the last `configuration.json` written by "Generate" (also when that generation then failed)
  or to those last loaded. Changing a value and changing it back is not a modification. "Save again" does not count: it writes
  the values of an earlier generation.
- This is remembered between launches, like the form. The values of a first launch count as saved. After updating from a version
  without this, remembered values count as not saved, so the first load asks.
- Compared: every setting of the form except the filaments of the swatch, which follow the library (the swatch itself is
  compared). The outputs checked in the Generate dialog are not compared.

### Generate dialog
- "Embedded code (later)" is removed, with the list of outputs to be designed (`outputs.LATER`).

## Approaches
- A JSON file (chosen): exact values and types, readable, little code.
- `name = value` lines: easier to edit by hand, but needs its own parser and type rules.
- The generators' command lines: they leave out values (defaults, unused methods, wiring or print settings of parts not run), so the
  form cannot be rebuilt from them.

## Limits
- Generations made before this have no `configuration.json` and cannot be loaded.
- Two runs that differ only in settings left out of the subfolder name share a subfolder; the file describes the last one, even when that run failed and the files beside it are older.

## Left to the builder
Module layout (reading and writing without Qt, like `app/outputs.py`), message texts, tests (round trip of every parameter, a
damaged file, the menu, the Generate dialog).
