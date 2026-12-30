"""The button "Generate": its dialog, what a choice of outputs runs, and how the files are saved."""
import json
import os
import time
import zipfile

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication, QCheckBox  # noqa: E402

from app import settings  # noqa: E402
from app.framed_art_tab import FramedArtTab  # noqa: E402
from app.generate_dialog import GenerateDialog  # noqa: E402
from app.main_window import MainWindow  # noqa: E402
from app.outputs import LIST, MATCH, MATCH_NAME, MODEL, PRINT, SVG, WIRING, folder_name, plan, saved_name  # noqa: E402
from core import filament_match as fm  # noqa: E402
from core.cache import Cache  # noqa: E402
from core.jobs import JobService, SaveConflict, SaveError, save_files  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def params(**fields):
    tab = FramedArtTab()
    for name, value in {"cells": "8", **fields}.items():
        tab.form.set_value(name, value)
    return tab.form.params()


# ---- the dialog ----

def test_the_dialog_lists_the_outputs(qapp):
    dialog = GenerateDialog(params(colors="On"))
    assert [c.text() for c in dialog.boxes.values()] == ["2D map (SVG)", "Element list with colors (CSV)",
                                                        "Color match file (Excel)", "Full 3D model (STEP)",
                                                        "Print files (STEP plates)",
                                                        "Wiring diagram (SVG) and WLED map (JSON)"]
    assert dialog.findChildren(QCheckBox) == list(dialog.boxes.values())      # nothing "to be designed later"
    assert dialog.chosen() == (SVG, MODEL) and dialog.generate_button.isEnabled() and not dialog.note.isVisibleTo(dialog)
    for box in dialog.boxes.values():
        box.setChecked(False)
    assert dialog.chosen() == () and not dialog.generate_button.isEnabled()


def test_the_choice_is_remembered_and_cancel_forgets_it(qapp):
    p = params(colors="On")
    dialog = GenerateDialog(p)
    dialog.boxes[LIST].setChecked(True)
    dialog.boxes[MODEL].setChecked(False)
    dialog.accept()
    other = GenerateDialog(p)
    assert other.chosen() == (SVG, LIST)
    other.boxes[SVG].setChecked(False)
    other.reject()
    assert GenerateDialog(p).chosen() == (SVG, LIST)


def test_without_colors_their_outputs_are_disabled_and_their_choice_kept(qapp):
    colored = GenerateDialog(params(colors="On"))
    colored.boxes[MATCH].setChecked(True)
    colored.accept()
    plain = GenerateDialog(params(colors="Off"))
    assert not plain.boxes[LIST].isEnabled() and not plain.boxes[MATCH].isEnabled() and plain.chosen() == (SVG, MODEL)
    assert "Switch colors on" in plain.note.text() and plain.note.isVisibleTo(plain)
    plain.accept()
    assert GenerateDialog(params(colors="On")).chosen() == (SVG, MATCH, MODEL)


# ---- what runs ----

@pytest.mark.parametrize("chosen, parts, files", [
    ((SVG,), ["front"], ["svg"]),
    ((MODEL,), ["model"], ["step"]),
    ((LIST,), ["front"], ["front csv"]),
    ((SVG, LIST, MODEL), ["front", "model"], ["svg", "front csv", "step"]),
    ((LIST, MODEL), ["model"], ["step", "model csv"]),
    ((MATCH,), [], []),
])
def test_a_choice_runs_the_parts_it_needs_and_keeps_one_list(qapp, chosen, parts, files):
    p = params(colors="On")
    run, keep, match = plan(p, chosen)
    assert [r.key.rsplit("_", 1)[1] for r in run] == parts
    names = [n for r in run for n in keep[r.key]]
    kinds = [("front " if " front " in n else "model ") + "csv" if n.endswith(".csv") else n.rsplit(".", 1)[1] for n in names]
    assert kinds == files
    assert match == (MATCH_NAME if MATCH in chosen else "")


def test_without_colors_nothing_that_needs_them_is_planned(qapp):
    run, keep, match = plan(params(colors="Off"), (LIST, MATCH))
    assert run == () and keep == {} and match == ""


def test_the_folder_is_named_as_the_print_folder_and_the_files_in_it_are_short(qapp):
    p = params(colors="On")
    run, keep, _ = plan(p, (SVG, LIST, MODEL, WIRING))
    assert folder_name(p) == plan(p, (PRINT,))[1]["framed_art_print"][0]
    assert folder_name(p).startswith("Framed Art print ")
    assert [saved_name(r.key, n) for r in run for n in keep[r.key]] == [
        "2D map.svg", "Element list.csv", "Wiring diagram.svg", "ledmap.json", "Full 3D model.step"]
    assert saved_name("framed_art_model", "any colors.csv") == "Element list.csv"


def test_print_files_follow_the_method_of_the_fabrication_group(qapp):
    p = params()
    first = GenerateDialog(p)
    assert first.boxes[PRINT].isEnabled() and not first.boxes[PRINT].isChecked()
    first.boxes[PRINT].setChecked(True)
    first.accept()
    lighting = params(print_method="inside lighting")
    straight = GenerateDialog(lighting)
    assert straight.boxes[PRINT].isEnabled()                                      # straight elements: inside lighting prints
    bent = params(print_method="inside lighting", curving="on")
    other = GenerateDialog(bent)
    assert not other.boxes[PRINT].isEnabled() and other.chosen() == (SVG, MODEL)
    assert "straight" in other.note.text() and other.note.isVisibleTo(other)
    other.accept()
    assert GenerateDialog(p).chosen() == (SVG, MODEL, PRINT)
    run, keep, _ = plan(p, (SVG, PRINT))
    assert [r.key for r in run] == ["framed_art_front", "framed_art_print"]
    assert keep["framed_art_print"] == run[1].output_names(p)
    assert plan(bent, (PRINT,)) == ((), {}, "")
    lit_run, lit_keep, _ = plan(lighting, (PRINT,))
    assert [r.key for r in lit_run] == ["framed_art_print"] and lit_keep["framed_art_print"][0].endswith("inside lighting")


# ---- saving a set ----

def test_a_folder_of_plates_replaces_the_old_plates_and_leaves_other_files(tmp_path):
    source = tmp_path / "source" / "Print"
    source.mkdir(parents=True)
    (source / "plate 1 of 1.step").write_text("new")
    (source / "plates.csv").write_text("list")
    files = ((source, None),)
    out = tmp_path / "out"
    assert save_files(files, out) == [out / "plate 1 of 1.step", out / "plates.csv"]
    (out / "plate 1 of 1.step").unlink()
    (out / "plates.csv").unlink()
    (out / "A teal plate 2 of 2.step").write_text("old")                     # an old plate alone is asked about too
    (out / "mine.step").write_text("mine")
    (out / "notes.txt").write_text("mine")
    with pytest.raises(SaveConflict):
        save_files(files, out)
    assert (out / "A teal plate 2 of 2.step").exists()
    save_files(files, out, overwrite=True)
    assert sorted(p.name for p in out.iterdir()) == ["mine.step", "notes.txt", "plate 1 of 1.step", "plates.csv"]
    assert (out / "plates.csv").read_text() == "list"
    with pytest.raises(SaveError):
        save_files(files + ((source.parent / "gone.txt", "gone.txt"),), tmp_path / "new")
    assert not (tmp_path / "new").exists()
    (tmp_path / "taken").write_text("a file")
    with pytest.raises(SaveError):
        save_files(files, tmp_path / "taken", overwrite=True)


def test_the_window_makes_the_folder_of_plates_and_says_how_many(qapp, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    asked = Asked(out, PRINT)
    w = asked.window(tmp_path)
    try:
        w.framed_art_tab.form.set_value("cells", "6")
        w.framed_art_tab.generate_button.click()
        finish(qapp, w)
        assert not asked.errors and not asked.failures
        folder = next(out.iterdir())
        assert folder.is_dir() and folder.name.startswith("Framed Art print ") and list(folder.glob("*.step"))
        assert (folder / "plates.csv").is_file()
        assert "Print files: " in w.statusBar().currentMessage()
        w.framed_art_tab.generate_button.click()
        finish(qapp, w)
        assert asked.replaced == [sorted(p.name for p in folder.iterdir())]
    finally:
        w.close()



def test_a_set_of_files_is_saved_whole_or_not_at_all(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    a, b = source / "a.txt", source / "b.txt"
    a.write_text("A")
    b.write_text("B")
    files = ((a, "a.txt"), (b, "b.txt"))
    assert [p.read_text() for p in save_files(files, tmp_path / "out")] == ["A", "B"]
    (tmp_path / "out" / "b.txt").write_text("old")
    with pytest.raises(SaveConflict):
        save_files(files, tmp_path / "out")
    assert (tmp_path / "out" / "b.txt").read_text() == "old"
    save_files(files, tmp_path / "out", overwrite=True)
    assert (tmp_path / "out" / "b.txt").read_text() == "B"
    with pytest.raises(SaveError):
        save_files(((a, "a.txt"), (source / "gone.txt", "gone.txt")), tmp_path / "new")
    assert not (tmp_path / "new").exists()


# ---- the window ----

class Asked:
    """Stands for the dialogs: the outputs wanted, the folder, the answer to "replace?"; keeps what was asked."""

    def __init__(self, folder, *outputs, replace=True):
        self.folder, self.outputs, self.replace = folder, outputs, replace
        self.folders, self.replaced, self.errors, self.failures = 0, [], [], []

    def window(self, tmp_path):
        return MainWindow(JobService(Cache(tmp_path / "cache")), ask_outputs=lambda parent, p: self.outputs or None,
                          choose_folder=self.choose, confirm_overwrite=self.confirm,
                          report_save_error=lambda parent, m: self.errors.append(m),
                          report_failure=lambda *a: self.failures.append(a))

    def choose(self, _parent, _start):
        self.folders += 1
        return self.folder

    def confirm(self, _parent, paths):
        self.replaced.append(sorted(p.name for p in paths))
        return self.replace


def finish(qapp, window):
    end = time.monotonic() + 180
    while window._batch is not None and time.monotonic() < end:
        qapp.processEvents()
        time.sleep(0.02)
    assert window._batch is None and not window._busy


def names(folder):
    """The files of the one subfolder that "Generate" made in folder."""
    (made,) = folder.iterdir()
    assert made.is_dir() and made.name.startswith("Framed Art print ")
    return sorted(p.name for p in made.iterdir())


def test_one_folder_gets_every_chosen_file_and_save_again_repeats_them(qapp, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    asked = Asked(out, SVG, LIST, MATCH, MODEL)
    w = asked.window(tmp_path)
    try:
        tab = w.framed_art_tab
        tab.form.set_value("colors", "On")
        tab.form.set_value("cells", "6")
        tab.generate_button.click()
        assert w._busy and not tab.generate_button.isEnabled()
        finish(qapp, w)
        assert not asked.errors and not asked.failures and asked.folders == 1 and asked.replaced == []
        assert names(out) == ["2D map.svg", "Color match.xlsx", "Element list.csv", "Full 3D model.step", "configuration.json"]
        kept = json.loads(next(out.glob("*/configuration.json")).read_text(encoding="utf-8"))
        assert kept["settings"] == tab.form.raw() and kept["outputs"] == [SVG, LIST, MATCH, MODEL]
        assert w.statusBar().currentMessage().startswith("Saved 4 files in ") and w.save_button.isEnabled()
        with zipfile.ZipFile(next(out.glob("*/Color match.xlsx"))) as z:
            assert "Polymaker" in z.read("xl/worksheets/sheet1.xml").decode("utf-8")
        again = tmp_path / "again"
        asked.folder = again
        w.save_button.click()
        assert names(again) == names(out) and asked.folders == 2
        tab.form.set_value("cells", "9")                                 # "Save again" keeps what that run was made with
        asked.folder = tmp_path / "third"
        w.save_button.click()
        assert json.loads(next(asked.folder.glob("*/configuration.json")).read_text(encoding="utf-8")) == kept
    finally:
        w.close()
    assert w.last_batch is None


def test_cancelling_the_dialog_or_the_folder_generates_nothing(qapp, tmp_path):
    for asked in (Asked(tmp_path), Asked(None, SVG)):
        w = asked.window(tmp_path)
        try:
            w.framed_art_tab.generate_button.click()
            assert w._batch is None and not w.controller.is_running() and not w.save_button.isEnabled()
        finally:
            w.close()
    assert not list(tmp_path.glob("Framed Art*"))


@pytest.mark.parametrize("replace", [False, True])
def test_replacing_files_is_asked_once_before_generating(qapp, tmp_path, replace):
    out = tmp_path / "out"
    out.mkdir()
    asked = Asked(out, SVG, replace=replace)
    w = asked.window(tmp_path)
    try:
        folder = out / folder_name(w.framed_art_tab.form.params())
        folder.mkdir()
        (folder / "2D map.svg").write_text("old")
        w.framed_art_tab.generate_button.click()
        finish(qapp, w)
        assert asked.replaced == [["2D map.svg"]]
        assert (folder / "2D map.svg").read_text(encoding="utf-8").startswith("<?xml" if replace else "old")
    finally:
        w.close()


@pytest.mark.parametrize("how", ["cancel", "failure"])
def test_a_cancel_or_a_failure_keeps_the_configuration_only(qapp, tmp_path, how):
    out = tmp_path / "out"
    out.mkdir()
    asked = Asked(out, SVG, MODEL)
    w = asked.window(tmp_path)
    try:
        if how == "failure":
            w.service.generators_dir = tmp_path / "no generators"
        w.framed_art_tab.generate_button.click()
        if how == "cancel":
            w.cancel_button.click()
        finish(qapp, w)
        assert names(out) == ["configuration.json"] and w.last_batch is None and not w.save_button.isEnabled()
        assert len(asked.failures) == (how == "failure")
    finally:
        w.close()


def test_the_configuration_stays_when_the_other_files_cannot_be_saved(qapp, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    asked = Asked(out, SVG)
    w = asked.window(tmp_path)
    try:
        folder = out / folder_name(w.framed_art_tab.form.params())
        (folder / "2D map.svg").mkdir(parents=True)                       # a folder where the file should go
        w.framed_art_tab.generate_button.click()
        finish(qapp, w)
        assert len(asked.errors) == 1 and (folder / "configuration.json").is_file()
    finally:
        w.close()


@pytest.mark.parametrize("replace", [False, True])
def test_an_existing_configuration_is_replaced_only_after_asking(qapp, tmp_path, replace):
    out = tmp_path / "out"
    out.mkdir()
    asked = Asked(out, SVG, replace=replace)
    w = asked.window(tmp_path)
    try:
        folder = out / folder_name(w.framed_art_tab.form.params())
        folder.mkdir()
        (folder / "configuration.json").write_text("old")
        w.framed_art_tab.generate_button.click()
        finish(qapp, w)
        assert asked.replaced == [["configuration.json"]]
        assert ((folder / "configuration.json").read_text(encoding="utf-8") == "old") != replace
        assert (folder / "2D map.svg").exists() == replace
    finally:
        w.close()


def test_a_configuration_that_cannot_be_written_generates_nothing(qapp, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    asked = Asked(out, SVG)
    w = asked.window(tmp_path)
    try:
        (out / folder_name(w.framed_art_tab.form.params())).write_text("a file")
        w.framed_art_tab.generate_button.click()
        assert w._batch is None and not w.controller.is_running() and len(asked.errors) == 1
    finally:
        w.close()


def test_a_broken_workbook_of_the_settings_folder_is_reported_before_anything_runs(qapp, tmp_path):
    own = settings.data_dir() / fm.DATABASE_NAME
    own.parent.mkdir(parents=True, exist_ok=True)
    own.write_text("not a workbook")
    asked = Asked(tmp_path, SVG, MATCH)
    w = asked.window(tmp_path)
    try:
        w.framed_art_tab.form.set_value("colors", "On")
        w.framed_art_tab.generate_button.click()
        assert w._batch is None and len(asked.errors) == 1 and str(own) in asked.errors[0]
        assert [p.name for p in tmp_path.glob("Framed Art*/*")] == ["configuration.json"]      # it stays
    finally:
        w.close()
        own.unlink()


def test_the_wiring_diagram_runs_its_own_part_after_the_quick_map_and_keeps_both_files(qapp):
    p = params()
    run, keep, _ = plan(p, (WIRING, SVG, MODEL))
    assert [r.key for r in run] == ["framed_art_front", "framed_art_wiring", "framed_art_model"]
    assert [n.rsplit(".", 1)[1] for n in keep["framed_art_wiring"]] == ["svg", "json"]
    assert keep["framed_art_wiring"] == run[1].output_names(p)
    only, keep, _ = plan(p, (WIRING,))
    assert [r.key for r in only] == ["framed_art_wiring"] and list(keep) == ["framed_art_wiring"]
    dialog = GenerateDialog(p)
    assert dialog.boxes[WIRING].isEnabled() and not dialog.boxes[WIRING].isChecked()


def test_the_wiring_files_are_saved_in_the_folder_from_the_window(qapp, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    asked = Asked(out, WIRING)
    w = asked.window(tmp_path)
    try:
        folder = out / folder_name(w.framed_art_tab.form.params())
        w.framed_art_tab.generate_button.click()
        finish(qapp, w)
        assert names(out) == ["Wiring diagram.svg", "configuration.json", "ledmap.json"]
        data = json.loads((folder / "ledmap.json").read_text(encoding="utf-8"))
        svg = (folder / "Wiring diagram.svg").read_text(encoding="utf-8")
        assert svg.startswith("<?xml")
        assert sorted(i for i in data["map"] if i >= 0) == list(range(svg.count("<polygon")))
    finally:
        w.close()
