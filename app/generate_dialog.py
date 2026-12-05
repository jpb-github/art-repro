"""The small dialog of "Generate": a check box per output (app.outputs), the ones to be designed later disabled. The checked
boxes are remembered between launches; a box that is disabled (no colors, a print method to be designed) keeps what was remembered."""
from typing import Mapping

from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QLabel, QVBoxLayout, QWidget

from app import settings
from app.outputs import CHOICES, FIRST, LATER, NEED_COLORS, PRINT, colors_missing, print_missing

REMEMBERED = "generate"


class GenerateDialog(QDialog):
    def __init__(self, params: Mapping, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Generate")
        self.setMinimumWidth(360)
        missing, no_print = colors_missing(params), print_missing(params)
        remembered = settings.load_form(REMEMBERED)
        box = QVBoxLayout(self)
        box.setContentsMargins(22, 18, 22, 16)
        box.setSpacing(9)
        self.boxes: dict[str, QCheckBox] = {}
        for key, label in CHOICES:
            check = QCheckBox(label)
            usable = not (missing and key in NEED_COLORS or no_print and key == PRINT)
            check.setEnabled(usable)
            check.setChecked(usable and remembered.get(key, key in FIRST) is True)
            check.toggled.connect(self._update)
            self.boxes[key] = check
            box.addWidget(check)
        self.later: list[QCheckBox] = []
        for label in LATER:
            check = QCheckBox("%s (later)" % label)
            check.setEnabled(False)
            self.later.append(check)
            box.addWidget(check)
        notes = "\n".join(filter(None, (missing, no_print)))
        self.note = QLabel(notes)
        self.note.setObjectName("fieldLabel")
        self.note.setWordWrap(True)
        self.note.setVisible(bool(notes))
        box.addWidget(self.note)
        buttons = QDialogButtonBox()
        self.cancel_button = buttons.addButton("Cancel", QDialogButtonBox.RejectRole)
        self.generate_button = buttons.addButton("Generate", QDialogButtonBox.AcceptRole)
        self.generate_button.setObjectName("primary")
        self.generate_button.setDefault(True)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        box.addSpacing(8)
        box.addWidget(buttons)
        self._update()

    def chosen(self) -> tuple:
        return tuple(key for key, check in self.boxes.items() if check.isChecked())

    def _update(self, *_args) -> None:
        self.generate_button.setEnabled(bool(self.chosen()))

    def accept(self) -> None:
        values = settings.load_form(REMEMBERED)
        values.update((key, check.isChecked()) for key, check in self.boxes.items() if check.isEnabled())
        settings.remember_form(REMEMBERED, values)
        super().accept()


def ask_outputs(parent: QWidget | None, params: Mapping) -> tuple | None:
    """The outputs the user wants; None when the dialog is cancelled."""
    dialog = GenerateDialog(params, parent)
    return dialog.chosen() if dialog.exec() == QDialog.Accepted else None
