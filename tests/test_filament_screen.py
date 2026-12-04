"""The button "Match filaments" of the framed art and what the window does with it."""
import os
import zipfile

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from app import settings  # noqa: E402
from app.main_window import MainWindow, match_file_name  # noqa: E402
from core import filament_match as fm  # noqa: E402
from core.cache import Cache  # noqa: E402
from core.jobs import JobService  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


class Asked:
    """Stands for the dialogs: gives the file names in turn, keeps what was asked and reported."""

    def __init__(self, *answers):
        self.answers, self.starts, self.errors = list(answers), [], []

    def choose(self, _parent, start):
        self.starts.append(start)
        return self.answers.pop(0)

    def report(self, _parent, message):
        self.errors.append(message)


def window(tmp_path, asked):
    w = MainWindow(JobService(Cache(tmp_path / "cache")), choose_match=asked.choose, report_save_error=asked.report)
    w.last_save_dir = tmp_path
    return w


def colored(w, **fields):
    tab = w.framed_art_tab
    for name, value in {"colors": "On", "cells": "12", **fields}.items():
        tab.form.set_value(name, value)
    return tab


def summary_of(path):
    with zipfile.ZipFile(path) as z:
        return z.read("xl/worksheets/sheet1.xml").decode("utf-8")


def test_the_button_needs_a_swatch(qapp, tmp_path):
    w = window(tmp_path, Asked())
    tab = w.framed_art_tab
    button = tab.swatch_list.match_button
    assert button.text() == "Match filaments" and not button.isEnabled()
    colored(w)
    assert button.isEnabled()
    tab.set_busy(True)
    assert not button.isEnabled()
    tab.set_busy(False)
    tab.form.set_value("colors", "Off")
    assert not button.isEnabled()


def test_a_click_writes_the_list_of_the_chosen_swatch(qapp, tmp_path):
    target = tmp_path / "out.xlsx"
    asked = Asked(target)
    w = window(tmp_path, asked)
    tab = colored(w, color_finish="Silk")
    swatch = tab.form.raw()["swatch"]
    tab.swatch_list.match_button.click()
    assert asked.starts == [tmp_path / ("Match %s silk.xlsx" % swatch)] and not asked.errors
    sheet = summary_of(target)
    assert all(f.name in sheet for f in tab._chosen_filaments()) and "Polymaker" in sheet and "Prusament" in sheet
    message = w.statusBar().currentMessage()
    assert str(target) in message and "without a close filament anywhere: 0 of 4" in message


def test_cancel_writes_nothing(qapp, tmp_path):
    w = window(tmp_path, Asked(None))
    colored(w).swatch_list.match_button.click()
    assert not list(tmp_path.glob("*.xlsx")) and "nothing written" in w.statusBar().currentMessage()


def test_a_file_that_cannot_be_written_is_reported_and_another_name_asked(qapp, tmp_path):
    held, free = tmp_path / "held.xlsx", tmp_path / "free.xlsx"
    held.mkdir()                                            # cannot be replaced by a file, as one open in Excel cannot
    asked = Asked(held, free)
    w = window(tmp_path, asked)
    colored(w).swatch_list.match_button.click()
    assert len(asked.errors) == 1 and "held.xlsx" in asked.errors[0] and asked.starts[1] == held
    assert free.exists() and not list(tmp_path.glob("*.tmp"))


def test_the_workbook_of_the_settings_folder_is_used_and_a_broken_one_reported(qapp, tmp_path):
    own = settings.data_dir() / fm.DATABASE_NAME
    own.parent.mkdir(parents=True, exist_ok=True)
    own.write_text("not a workbook")
    asked = Asked()
    w = window(tmp_path, asked)
    colored(w).swatch_list.match_button.click()
    assert asked.starts == [] and len(asked.errors) == 1 and str(own) in asked.errors[0]


def test_file_names_hold_no_forbidden_characters():
    assert match_file_name('Blue / "teal": 2?', "normal") == "Match Blue teal 2 normal.xlsx"
