# One subfolder per generation: plan

Spec: `docs/superpowers/specs/2026-12-28-output-subfolder-design.md`. One task, executed in the session.

- [x] `core/jobs.py`: `save_files(files, folder, *, overwrite=False)` takes (source, name) pairs, spreads a source folder into
  `folder`, returns the files written; `existing_targets` and `old_plates` for the files to ask about.
  `app/outputs.py`: `folder_name(params)`, `saved_name(part_key, name)`, `MATCH_NAME`. `app/main_window.py`: subfolder and short
  names, before generating, on saving and on "Save again". README and CLAUDE.md. Tests `tests/test_generate.py` and the tests
  that look for saved files.
