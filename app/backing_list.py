"""The paint colors of the backing in the group "Colors": six rows, each a color chip, the name of the choice and its hex code. It
is the field of the parameter "backing_color": text() is the chosen place of the list (one of core.colors.BACKINGS), which stays
when another swatch gives other colors."""
from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QAbstractItemView, QListWidget, QListWidgetItem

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
    icon.addPixmap(picture, QIcon.Selected)                     # the chosen row keeps its true color
    return icon


class BackingList(QListWidget):
    textChanged = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._text = BACKINGS[0]
        self._found: tuple = ()
        self.setObjectName("swatchList")                        # the look of the list of the swatches
        self.setIconSize(QSize(CHIP_W, CHIP_H))
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFixedHeight(0)
        self.currentRowChanged.connect(self._picked)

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
        self.blockSignals(True)
        self.clear()
        for b in found:
            self.addItem(QListWidgetItem(chip(b.color), "%s  %s" % (b.name, b.color)))
        self.blockSignals(False)
        self._select()
        self._fit()

    def _select(self) -> None:
        if self.count():
            self.blockSignals(True)
            self.setCurrentRow(BACKINGS.index(self._text))
            self.blockSignals(False)

    def _fit(self) -> None:
        """As tall as its rows: it never scrolls."""
        rows = sum(self.sizeHintForRow(i) for i in range(self.count()))
        self.setFixedHeight(rows + 2 * self.frameWidth() + 2 if rows else 0)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._fit()                                             # the style sheet is applied by now

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit()

    def _picked(self, row: int) -> None:
        if 0 <= row < len(BACKINGS):
            self.setText(BACKINGS[row])
