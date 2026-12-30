"""The questions of saving the generated files (in which folder, may existing files be replaced, what went wrong) and of loading
a configuration.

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
    text = "These files already exist and will be replaced or removed:\n" + "\n".join(str(p) for p in paths[:MAX_LISTED])
    if len(paths) > MAX_LISTED:
        text += "\nand %d more" % (len(paths) - MAX_LISTED)
    return text


def confirm_overwrite(parent: QWidget | None, paths: Sequence[Path]) -> bool:
    answer = QMessageBox.question(parent, "Overwrite?", overwrite_text(paths), QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
    return answer == QMessageBox.Yes


def choose_file(parent: QWidget | None, start: Path) -> Path | None:
    name, _ = QFileDialog.getOpenFileName(parent, "Load configuration", str(start), "Configuration (*.json)")
    return Path(name) if name else None


def confirm_load(parent: QWidget | None) -> bool:
    answer = QMessageBox.question(parent, "Replace the parameters?",
                                  "The current parameters were changed and are not saved by any generation. Replace them with "
                                  "those of the file?", QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
    return answer == QMessageBox.Yes


def report_load_error(parent: QWidget | None, message: str) -> None:
    QMessageBox.critical(parent, "Load failed", message)


def show_notes(parent: QWidget | None, lines: Sequence[str]) -> None:
    QMessageBox.warning(parent, "Configuration loaded", "\n\n".join(lines))


def report_save_error(parent: QWidget | None, message: str) -> None:
    QMessageBox.critical(parent, "Save failed", message)
