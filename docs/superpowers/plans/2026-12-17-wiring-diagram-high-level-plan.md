# Wiring diagram and WLED map: high-level plan

> **For agentic workers:** executed inline, one task at a time, as `CLAUDE.md` says: detail the task in this file, execute it,
> run ONLY its targeted tests, mark it done, go to the next. No subagents without asking. Commit and push only when asked.

**Goal:** from the Generate dialog, write an SVG wiring diagram (LED crosses, snake strand, data and power lines, injection
points) and a WLED `ledmap.json` for the hollow matrix.

**Architecture:** rules in `core/wiring.py` (standard library only, copied as `f20_wiring.py`); a new quick 2D part
`framed_art_wiring` (script `build_wiring.py`, no CadQuery) with two outputs; a form group "Wiring"; `app/outputs.py` runs it.

**Spec:** `docs/superpowers/specs/2026-12-17-wiring-diagram-design.md`

## Global constraints

- `core/` is standard library only. The part has `cached=False`; names end in `seed C-P-H` plus ` wiring`.
- Strand = reading-order snake over the numbering rows; LED place = centroid, else the label point if the centroid is outside.
- Injection at LED 0 and at row starts, runs of at most `wire_inject` LEDs (default 50); rows longer than that are split.
- WLED map `{"width","height","map"}`, -1 = hole; auto cell size without collisions; refuse over 65536 cells.
- The names and command lines of the existing outputs do not change.
- After editing `generators/`: `python tools/sync_generators.py --update-manifest`.

## Review focus

1. Snake direction and LED index versus element number on reversed rows.
2. Injection runs never over the limit, including a long single row.
3. The map holds every LED once and the auto cell size really separates them.

## Tasks

- [x] 1. **Rows and wiring rules.** `core/elements.py`: a function giving the numbering rows (the existing `number_elements`
  must give the same numbers). `core/wiring.py`: LED places, snake order, injection points and runs, grid and map, errors.
  Tests `tests/test_wiring.py`. Done when the rules tests pass.
- [x] 2. **The SVG.** `svg_wiring` in `core/wiring.py` (crosses, labels, data/power/GND lines, injection markers, legend, true
  size); test that it parses and holds one cross per element.
- [x] 3. **The generator.** `build_wiring.py` and `f20_wiring.py` copy, command line (`--inject`, `--cell`), the two outputs;
  sync tool and manifest. Test running the real script.
- [x] 4. **Catalogue and form.** Parameters `wire_inject`, `wire_cell`, group "Wiring", part `framed_art_wiring`, names; test
  names, command line and validation.
- [x] 5. **Generate dialog.** `WIRING` in `app/outputs.py` (out of `LATER`), plan/keep files, disabled note with no element;
  `tests/test_generate.py`.
- [x] 6. **Docs.** `CLAUDE.md` state paragraph and the `README.md` user guide.
