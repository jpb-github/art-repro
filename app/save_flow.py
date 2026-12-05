"""The questions of saving the generated files: in which folder, may existing files be replaced, and what went wrong.

The dialogs are injectable (choose_folder, confirm_overwrite, report_save_error) so tests and the window can replace them. The
core never asks the user: overwrite=True is passed to core.jobs.save_files only after the user said yes.
"""
from pathlib import Path
from typing import Sequence

from PySide6.QtWidgets import QFileDialog, QMessageBox, QWidget

MAX_LISTED = 8


def choose_folder(parent: QWidget | None, start: Path) -> Path | None:
    name = QFileDialog.getExistingDirectory(parent, "Save the files in folder", str(start))
    return Path(name) if name else None


def overwrite_text(paths: Sequence[Path]) -> str:
    shown = ["%s (a folder: its old plates are removed)" % p if p.is_dir() else str(p) for p in paths[:MAX_LISTED]]
    text = "These files already exist and will be replaced:\n" + "\n".join(shown)
    if len(paths) > MAX_LISTED:
        text += "\nand %d more" % (len(paths) - MAX_LISTED)
    return text


def confirm_overwrite(parent: QWidget | None, paths: Sequence[Path]) -> bool:
    answer = QMessageBox.question(parent, "Overwrite?", overwrite_text(paths), QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
    return answer == QMessageBox.Yes


def report_save_error(parent: QWidget | None, message: str) -> None:
    QMessageBox.critical(parent, "Save failed", message)
