"""The configuration file: what "Generate" keeps beside its files, and loading it back."""
import json
import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtGui import QKeySequence  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app import configuration, settings  # noqa: E402
from app.about import read_version  # noqa: E402
from app.framed_art_tab import FramedArtTab  # noqa: E402
from app.generate_dialog import GenerateDialog  # noqa: E402
from app.main_window import MainWindow  # noqa: E402
from app.outputs import LIST, SVG, WIRING  # noqa: E402
from core.cache import Cache  # noqa: E402
from core.jobs import JobService  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


# for every parameter a value that is not its default (the swatch and its filaments follow from the library)
CHANGED = {
    "width": "760", "height": "500", "border": "20", "depth": "60", "backing": "8", "groove": "7", "rear_space": "20",
    "full_coverage": "Off", "segments": "10", "coverage": "60", "randomness": "70", "seed": "11",
    "paving_method": "Rings", "seed_count": "3", "spiral_growth": "100", "band_stretch": "2.0", "band_wave": "50",
    "cells": "12", "cell_segments": "7", "cell_randomness": "20", "cell_outline": "Geometric", "fit": "2.0", "rotation": "5",
    "paving_seed": "12", "map_style": "Curved Bands", "map_order": "Neighbours Close", "height_min": "6", "height_max": "30",
    "height_steps": "4", "map_regions": "9", "map_smoothness": "40", "map_seed": "13", "top_shape": "Faceted",
    "top_facets": "6", "top_cut_depth": "7", "top_seed": "14", "curving": "On", "curve_amount": "20",
    "curve_randomness": "10", "curve_seed": "15", "shaping": "On", "waist_level": "40", "waist_amount": "20",
    "shape_top": "110", "shape_randomness": "10", "shape_seed": "16", "frame_color": "Black", "colors": "On",
    "color_count": "3", "color_vividness": "Any", "color_finish": "Matte", "color_by": "Color Map",
    "color_style": "Curved Bands", "color_regions": "6", "color_seed": "17", "backing_color": "black",
    "print_method": "Inside Lighting", "printer": "Custom", "bed_width": "250", "bed_depth": "260", "print_skin": "1.5",
    "print_bottom": "3", "print_border": "6", "wire_inject": "40", "wire_cell": "5"}
OTHERS = {"top_angle": "30", "top_bulge": "5", "top_dish_depth": "9", "color_order": "Dark To Light"}


class Window:
    """A window with its dialogs answered: the file to load, the outputs; keeps what was said."""

    def __init__(self, tmp_path, path=None, outputs=(SVG,), replace=True):
        self.path, self.outputs, self.replace = path, outputs, replace
        self.asked = 0
        self.errors, self.notes = [], []
        self.w = MainWindow(JobService(Cache(tmp_path / "cache")), ask_outputs=lambda parent, p: self.outputs,
                            choose_folder=lambda parent, start: tmp_path, confirm_overwrite=lambda *a: True,
                            report_save_error=lambda parent, m: None, report_failure=lambda *a: None,
                            choose_file=lambda parent, start: self.path,
                            report_load_error=lambda parent, m: self.errors.append(m),
                            show_notes=lambda parent, lines: self.notes.extend(lines), confirm_load=self.confirm)
        self.tab = self.w.framed_art_tab

    def confirm(self, _parent):
        self.asked += 1
        return self.replace

    def generate(self, qapp):
        self.tab.generate_button.click()
        end = time.monotonic() + 180
        while self.w._batch is not None and time.monotonic() < end:
            qapp.processEvents()
            time.sleep(0.02)
        assert self.w._batch is None

    def load(self):
        self.w.load_action.trigger()


def saved(tmp_path, values, outputs=(SVG,), folder="kept"):
    path = tmp_path / folder / configuration.NAME
    configuration.write(path, values, outputs)
    return path


def a_form(**values):
    tab = FramedArtTab()
    for name, value in values.items():
        tab.form.set_value(name, value)
    return tab.form.raw()


# ---- writing ----

def test_the_file_holds_the_version_the_date_the_outputs_and_every_value(tmp_path):
    path = tmp_path / "new folder" / configuration.NAME
    values = {"width": "760", "colors": "On", "swatch": "Forêt"}
    configuration.write(path, values, ("svg", "model"))
    data = json.loads(path.read_text(encoding="utf-8"))
    assert configuration.NAME == "configuration.json"
    assert data["application"] == "Art Frame Generator" and data["version"] == read_version()
    assert data["outputs"] == ["svg", "model"] and data["settings"] == values and data["saved"][:2] == "20"
    assert [p.name for p in path.parent.iterdir()] == [configuration.NAME]           # no temporary file left


def test_a_file_that_cannot_be_written_raises(tmp_path):
    (tmp_path / "taken").write_text("a file")
    with pytest.raises(OSError):
        configuration.write(tmp_path / "taken" / configuration.NAME, {}, ())


# ---- loading ----

def test_every_parameter_comes_back_and_the_paving_is_drawn(qapp, tmp_path):
    source = FramedArtTab()
    names = set(source.form.raw())
    assert names - set(CHANGED) - set(OTHERS) - {"swatch", "swatch_filaments"} <= {n for n in names if n.startswith("top_")}
    for name, value in CHANGED.items():
        source.form.set_value(name, value)
    for name, value in OTHERS.items():
        source.form.set_value(name, value)
    source.form.set_value("swatch", source.swatch_list._found.swatches[1].name)
    wanted = source.form.raw()
    a = Window(tmp_path, saved(tmp_path, wanted))
    try:
        a.tab.form.set_value("top_rim", "3")                 # the file's value (the default) replaces it
        a.load()
        a.tab.paving_job.wait()
        assert a.tab.form.raw() == wanted and not a.errors and not a.notes
        assert "cell" in a.tab.summary_label.text() and "out of date" not in a.tab.summary_label.text()
        assert settings.load_form("framed_art")["cells"] == "12"
    finally:
        a.w.close()


def test_a_value_the_file_does_not_have_takes_its_default(qapp, tmp_path):
    a = Window(tmp_path, saved(tmp_path, {"cells": "6"}))
    try:
        a.tab.form.set_value("width", "900")
        a.load()
        assert a.tab.form.raw()["width"] == "300" and a.tab.form.raw()["cells"] == "6" and not a.errors
    finally:
        a.w.close()


@pytest.mark.parametrize("content", [
    b"not json", b"\xff\xfe\x00", b"[1, 2]", b'{"application": "Another", "settings": {}}',
    b'{"application": "Art Frame Generator", "settings": [1], "outputs": []}',
    b'{"application": "Art Frame Generator", "settings": {}, "outputs": "svg"}', b"[" * 100000],
    ids=["text", "bytes", "list", "other", "settings", "outputs", "deep"])
def test_a_file_that_is_not_a_configuration_changes_nothing(qapp, tmp_path, content):
    path = tmp_path / configuration.NAME
    path.write_bytes(content)
    a = Window(tmp_path, path)
    try:
        before = a.tab.form.raw()
        a.load()
        assert len(a.errors) == 1 and a.tab.form.raw() == before
    finally:
        a.w.close()


def test_refused_and_unknown_settings_are_named(qapp, tmp_path):
    values = {"width": "nonsense", "cells": 10 ** 30, "top_shape": "cube", "height": {"a": 1}, "from_the_future": "1",
              "segments": "9" * 5000, "depth": "60"}
    a = Window(tmp_path, saved(tmp_path, values))
    try:
        a.load()
        raw = a.tab.form.raw()
        assert raw["width"] == "300" and raw["cells"] == "25" and raw["depth"] == "60" and a.tab.form.is_valid()
        text = "\n".join(a.notes)
        assert "from_the_future" in text and "Frame width" in text and "Top shape" in text and "Frame height" in text
    finally:
        a.w.close()


def test_values_that_do_not_fit_together_are_loaded_and_marked(qapp, tmp_path):
    a = Window(tmp_path, saved(tmp_path, {"groove": "30", "border": "5"}))
    try:
        a.load()
        assert a.tab.form.raw()["groove"] == "30" and not a.tab.form.is_valid() and not a.tab.paving_job.is_running()
    finally:
        a.w.close()


def test_a_paving_being_computed_is_dropped(qapp, tmp_path):
    a = Window(tmp_path, saved(tmp_path, {"cells": "6"}))
    try:
        a.tab.form.set_value("fit", "0")
        a.tab.form.set_value("cells", "150")
        a.tab.paving_button.click()
        assert a.tab.paving_job.is_running()
        a.load()
        a.tab.paving_job.wait()
        assert "asked about 6" in a.tab.summary_label.text()
    finally:
        a.w.close()


def test_another_filament_library_is_said(qapp, tmp_path):
    values = a_form(colors="On")
    gone = dict(values, swatch="A swatch of another computer")
    other = dict(values, swatch_filaments='[["Other","#010203","matte"]]')
    for content in (gone, other):
        a = Window(tmp_path, saved(tmp_path, content))
        try:
            a.load()
            assert len(a.notes) == 1 and "swatch" in a.notes[0] and a.tab.form.is_valid()
        finally:
            a.w.close()


def test_the_outputs_and_the_folder_follow_the_file(qapp, tmp_path):
    path = tmp_path / "out" / "Framed Art print 300x200 seed 1-2-3-0 P1S" / configuration.NAME
    configuration.write(path, a_form(colors="On"), (LIST, WIRING))
    a = Window(tmp_path, path)
    try:
        a.load()
        assert GenerateDialog(a.tab.form.params()).chosen() == (LIST, WIRING)
        assert settings.last_dir() == tmp_path / "out"                  # not inside the run's own subfolder
        a.path = saved(tmp_path, {}, folder="elsewhere")
        a.load()
        assert settings.last_dir() == tmp_path / "elsewhere"
    finally:
        a.w.close()


def test_the_file_menu_comes_first_and_waits_while_generating(qapp, tmp_path):
    a = Window(tmp_path, None)
    try:
        first = a.w.menuBar().actions()[0]
        assert first.text() == "&File" and a.w.load_action in first.menu().actions()
        assert a.w.load_action.text() == "&Load configuration..." and a.w.load_action.shortcut() == QKeySequence("Ctrl+O")
        a.load()                                                        # no file chosen
        assert not a.errors and a.w.load_action.isEnabled()
        a.w._set_busy(True)
        assert not a.w.load_action.isEnabled()
        a.w._set_busy(False)
    finally:
        a.w.close()


# ---- parameters that are saved nowhere ----

def other(tmp_path):
    return saved(tmp_path, {"cells": "6"})


def test_a_first_launch_loads_without_a_question(qapp, tmp_path):
    a = Window(tmp_path, other(tmp_path))
    try:
        a.load()
        assert a.asked == 0 and a.tab.form.raw()["cells"] == "6"
    finally:
        a.w.close()


@pytest.mark.parametrize("replace", [False, True])
def test_a_changed_parameter_is_replaced_only_after_a_yes(qapp, tmp_path, replace):
    a = Window(tmp_path, other(tmp_path), outputs=(LIST,), replace=replace)
    try:
        a.tab.form.set_value("width", "900")
        before = a.tab.form.raw()
        remembered = settings.load_form("generate")
        a.load()
        assert a.asked == 1
        assert (a.tab.form.raw() == before) != replace
        assert (settings.load_form("generate") == remembered) != replace
    finally:
        a.w.close()


def test_the_question_also_comes_after_a_restart(qapp, tmp_path):
    first = Window(tmp_path)
    first.tab.form.set_value("width", "900")
    first.w.close()
    a = Window(tmp_path, other(tmp_path), replace=False)
    try:
        a.load()
        assert a.asked == 1 and a.tab.form.raw()["width"] == "900"
    finally:
        a.w.close()


def test_remembered_values_that_were_never_marked_count_as_not_saved(qapp, tmp_path):
    settings.remember_form("framed_art", {"width": "900"})              # as a version without this leaves them
    a = Window(tmp_path, other(tmp_path))
    try:
        a.load()
        assert a.asked == 1
    finally:
        a.w.close()


def test_no_question_for_a_value_changed_back_or_for_the_values_on_screen(qapp, tmp_path):
    a = Window(tmp_path, other(tmp_path))
    try:
        a.tab.form.set_value("width", "900")
        a.tab.form.set_value("width", "300mm")                          # the same value, spelled differently
        a.load()
        assert a.asked == 0
        a.tab.form.set_value("width", "900")
        a.path = saved(tmp_path, a.tab.form.raw(), folder="same")
        a.load()
        assert a.asked == 0
    finally:
        a.w.close()


def test_a_load_counts_as_saved(qapp, tmp_path):
    a = Window(tmp_path, other(tmp_path))
    try:
        a.load()
        a.path = saved(tmp_path, {"cells": "9"}, folder="next")
        a.load()
        assert a.asked == 0 and a.tab.form.raw()["cells"] == "9"
    finally:
        a.w.close()


@pytest.mark.parametrize("fails", [False, True])
def test_generate_counts_as_saved_also_when_it_fails(qapp, tmp_path, fails):
    a = Window(tmp_path, other(tmp_path))
    try:
        a.tab.form.set_value("cells", "7")
        if fails:
            a.w.service.generators_dir = tmp_path / "no generators"
        a.generate(qapp)
        a.load()
        assert a.asked == 0 and a.tab.form.raw()["cells"] == "6"
    finally:
        a.w.close()


def test_a_bad_file_asks_nothing(qapp, tmp_path):
    path = tmp_path / configuration.NAME
    path.write_text("not json")
    a = Window(tmp_path, path)
    try:
        a.tab.form.set_value("width", "900")
        a.load()
        assert a.asked == 0 and len(a.errors) == 1
    finally:
        a.w.close()
