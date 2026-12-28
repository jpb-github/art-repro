# One subfolder per generation (design, approved 2026-12-28)

Everything one "Generate" makes goes into one subfolder of the chosen folder. The subfolder is named as the print folder was
(`Framed Art print 300x200 seed 3-4-5-0 P1S`, with "inside lighting" and the colors as before), also without print files. The files
inside have short names:

| Output | Name |
|--------|------|
| 2D map | `2D map.svg` |
| Full 3D model | `Full 3D model.step` |
| Element list with colors | `Element list.csv` |
| Color match file | `Color match.xlsx` |
| Wiring diagram, WLED map | `Wiring diagram.svg`, `ledmap.json` |
| Print files | `plates.csv` and the plates, directly in the subfolder |

- Existing files are replaced only after asking. With print files, the old plates and `plates.csv` of the subfolder are removed, and
  count as files to ask about. Every other file stays.
- "Save again" makes the same subfolder in the newly chosen folder.
- The generators keep their own file names; the app renames when it saves.

## Approaches

- Plates directly in the subfolder (chosen): one level. A `Print\` folder inside would keep them apart, but adds a level.
- Rename at saving time (chosen) rather than in the generators and the catalogue: nothing under `generators/` changes.

Known limit, accepted: the subfolder name leaves out some settings (frame color, depth, height map range, wiring options), so two
runs that differ only in those share a subfolder; a file the second run does not make stays from the first.
