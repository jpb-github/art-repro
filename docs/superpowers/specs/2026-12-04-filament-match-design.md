# Framed Art: Match filaments

Design, approved by the user, with the workbook shipped with the app (approach 1). Everything below that the user's request does
not say was proposed and approved with it.

## Intent

The swatches are made of standard colors that nobody sells. Once a swatch is chosen, a button writes an extract of the filament
workbook: for each color of the swatch, the real filaments that come near it, for every manufacturer.

## Screen

In the group "Colors", under the swatch list: a button **Match filaments**, usable when a swatch is chosen. It opens the save
dialog (suggested name `Match <swatch> <shininess>.xlsx`), writes the file and says where, with the number of colors that have no
close filament anywhere. A file that is open elsewhere is reported and another name asked.

## The file (Excel)

Sheet **Summary**: one line per manufacturer (all 25), one column per color of the swatch, headed by the standard color. A cell
holds the nearest filament (product line, color name), filled with its color, or "none close". Lines are ordered by how many
colors the manufacturer covers, then by how near: the top line is the best place to buy the whole swatch.

Sheet **Matches**: for each color of the swatch and each manufacturer, up to 3 filaments, nearest first: wanted color,
manufacturer, product line, color name, color (filled cell, hex), nearness, link, where the value comes from.

## Matching

- Only the asked shininess: matte to matte, normal to standard, silk to silk, metallic to metallic and glitter. A manufacturer
  without it says so; no other shininess is put in its place.
- Nearness is the distance in OKLab: very close (up to 0.04), close (up to 0.08), approximate (up to 0.15); farther is not listed.
- Discontinued filaments are left out.
- The paint of the backing and the frame are not matched.

## Where the workbook is

Approaches:

1. **Shipped with the app (proposed):** the workbook moves from `examples/` to `app/assets/filament_database.xlsx` and goes into
   the installer; a file of that name in the settings folder replaces it. Works at once, also installed. It stays a separate
   Excel file: its filaments never enter the swatch list.
2. The app asks for the workbook the first time and remembers the path. Nothing shipped, but an installed app has no database
   until one is found, and a moved file breaks the button.

A workbook that cannot be read (sheet "PLA Colour Entries" or its columns missing) is reported with the reason; nothing is written.

## Constraints

- `core/filament_match.py`: standard library only; reads and writes the xlsx itself (no new dependency).
- Colors off, or no swatch: everything as before. The generators and their command lines do not change.
- The tool `tools/filament_workbook.py` writes to the new place.

## Tests (targeted)

Reading the workbook, matching rules (shininess, limits, discontinued, order, 3 per manufacturer), the written file read back, the
settings-folder file winning, a bad workbook, and the button on screen.

## Not checked

Whether the colors on screen look like the filaments: the values are community data, some wrong.
