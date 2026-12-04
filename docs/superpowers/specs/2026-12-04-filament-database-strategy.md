# Filament database: search strategy and batches

Work on `app/assets/filament_database.xlsx` (first kept as `examples/..._v2.xlsx`: v1 without its instructions: the "Methodology" sheet and the comment on
the manufacturers sheet). Each batch waits for the user's go.

## Goal

For each of 25 manufacturers, as many colors as can be found, so that every color of the app has real alternatives. Exactness is
not required (user): a color from a community database or an approximate screen color is acceptable. Its source is written down.

## Sources, in order

The user explicitly allowed access to these databases and to manufacturer ones; each was read on 2026-12-04.

| # | Source | What it gives | Seen |
|---|---|---|---|
| 1 | Open Filament Database (api.openfilamentdatabase.org), free under MIT | bulk JSON, CSV, SQLite; rebuilt daily | 187 brands, 16,071 color variants, all materials; variant fields not read yet |
| 2 | SpoolmanDB (github.com/Donkie/SpoolmanDB), MIT | one JSON file per brand: color name, hex, finish, sparkle, translucent, glow | 87 brands, 21 of the sheet's 25 |
| 3 | SpoolPrism (spoolprism.com/filaments, one page per line) | colors per product line, approximate hex from community data | 25 brands, 249 lines, about 2,590 colors; includes ColorFabb (189) and Atomic Filament (142) |
| 4 | Filament Select (filamentselect.com) | PLA colors with approximate hex | 10,561 color variants, 188 brands |
| 5 | Layerdeck (layerdeck.net/filaments/pla, 48 per page) | product cards with color names and many hex codes | 211 PLA products, 3,554 colors, 33 brands |
| 6 | filamentcolors.xyz | measured swatches | about 240 brands |
| 7 | Manufacturer pages and hex lists (Polymaker wiki, Overture PDF, ...) | official names, silk, matte, glitter lines | per brand |

Sources 1 and 2 are files and are taken whole; 3 to 7 are read page by page, only to fill gaps.

## Method, per manufacturer

1. Take the PLA family of source 1; add from source 2 what it lacks.
2. Gaps (see "Done") are filled from sources 3 to 7.
3. Columns as in the sheet "PLA Colour Entries". Finish becomes one of: matte, silk, metallic, glitter, standard; taken from the
   source's finish or pattern field, else from words in the product or color name (Matte, Silk, Metallic, Sparkle, Galaxy,
   Starlight ...), else standard. Pastel, muted and vivid are not stored: they follow from the hex.
4. One row per manufacturer, product line and color. Multi-color, gradient and transparent filaments are left out; wood, marble
   and other fills are kept and named in "Notes".
5. "Colour value provenance" says: community database, measured swatch, retailer or aggregator, manufacturer.
6. PLA family only, as in the present sheet.

## Done, for a batch

A coverage table per manufacturer: colors per finish and per hue (red, orange, yellow, green, teal, blue, purple, pink, brown,
white, grey, black). A hue or finish with nothing is listed as a gap, after sources 3 to 7 were tried. The 49 eSUN rows of v1 are
kept; the same color from another source is not added twice.

## The list of manufacturers

The counts of the sheet come from catalogue directories and are not comparable with each other. Neither are those below (other
materials or regions included), but they show who is missing:

- Spectrum: 331 PLA colors on Filament Select (Europe view), second only to Polymaker there. Not in the sheet.
- Inland: 66 PLA and 49 PLA+ colors on Filament Select. Not in the sheet.
- Fillamentum (sheet: 48) and Duramic 3D (sheet: 107; 4 products on Layerdeck, absent from SpoolPrism and SpoolmanDB) are the
  weakest of the sheet.
- Proposed: Spectrum and Inland replace Fillamentum and Duramic 3D. To be confirmed at the start of batch 1 by counting PLA
  colors per brand in source 1, which may also bring up FormFutura, PrimaCreator, Extrudr or 3D-Fuel.
- Polymaker and Panchroma stay counted as one.

## Batches

| Batch | Manufacturers | Expected difficulty |
|---|---|---|
| 1 | Polymaker (with Panchroma), Eryone, eSUN, Overture, HATCHBOX | low |
| 2 | Bambu Lab, Elegoo, SUNLU, Protopasta (replaces ZIRO, user), AzureFilm | low |
| 3 | Anycubic, Creality, Geeetech, Flashforge, FormFutura (replaces Kexcelled, user) | medium |
| 4 | Prusament, Kingroon, Snapmaker, Devil Design, QIDI Tech | medium |
| 5 | Spectrum, Inland, ColorFabb, Atomic Filament, Amolen | high: gaps in the file sources |

All five batches were collected on 2026-12-04 with `tools/filament_workbook.py`; the pages copied by hand are in
`tools/filament_pages/`, the downloads are not kept. To rebuild a batch, download the two sources (see the tool) into a folder and
run `.venv\Scripts\python tools/filament_workbook.py app/assets/filament_database.xlsx <folder> <batch>`.
The gaps per manufacturer are in the sheet "Coverage".

Batch 1 also downloads the data files into a scratch folder (sizes not stated by either site): the whole Open Filament Database
(https://api.openfilamentdatabase.org/json/all.json.gz) and the JSON brand files of github.com/Donkie/SpoolmanDB. It counts the
brands, confirms the list, and sets up the new columns and the coverage table.
