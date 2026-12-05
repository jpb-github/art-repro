"""The paint colors of the backing in the group "Colors": a drop-down of six entries, each a color chip, the name of the choice and
its hex code. It is the field of the parameter "backing_color": text() is the chosen place of the list (one of
core.colors.BACKINGS), which stays when another swatch gives other colors. (A widget around the combo box, not a combo box
itself: the form would read the text of its entry.)"""
from PySide6.QtCore import QRect, QSize, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QSizePolicy, QWidget

from app.theme import LINE
from core.colors import BACKINGS

CHIP_W, CHIP_H = 32, 14                   # pixels


def chip(color: str) -> QIcon:
    picture = QPixmap(CHIP_W, CHIP_H)
    picture.fill(QColor(color))
    p = QPainter(picture)
    p.setPen(QColor(LINE))
    p.drawRect(QRect(0, 0, CHIP_W - 1, CHIP_H - 1))
    p.end()
    icon = QIcon(picture)
    icon.addPixmap(picture, QIcon.Selected)                     # the chosen entry keeps its true color
    return icon


class BackingBox(QWidget):
    textChanged = Signal(str)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._text = BACKINGS[0]
        self._found: tuple = ()
        self.combo = QComboBox()
        self.combo.setIconSize(QSize(CHIP_W, CHIP_H))
        self.combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.combo.setEnabled(False)
        box = QHBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(self.combo)
        self.combo.currentIndexChanged.connect(self._picked)

    def text(self) -> str:
        return self._text

    def setText(self, choice: str) -> None:
        choice = choice.lower()
        if choice in BACKINGS and choice != self._text:         # a choice there is not leaves the one made
            self._text = choice
            self._select()
            self.textChanged.emit(choice)

    def set_choices(self, found: tuple) -> None:
        """found: core.colors.backings of the swatch, or () without one."""
        if found == self._found:
            return
        self._found = found
        self.combo.blockSignals(True)
        self.combo.clear()
        for b in found:
            self.combo.addItem(chip(b.color), "%s  %s" % (b.name, b.color))
        self.combo.blockSignals(False)
        self.combo.setEnabled(bool(found))
        self._select()

    def _select(self) -> None:
        if self.combo.count():
            self.combo.blockSignals(True)
            self.combo.setCurrentIndex(BACKINGS.index(self._text))
            self.combo.blockSignals(False)

    def _picked(self, row: int) -> None:
        if 0 <= row < len(BACKINGS):
            self.setText(BACKINGS[row])
