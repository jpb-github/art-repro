"""The list of swatches in the group "Colors": a scrolling list with a heading per group, each row a name and its color chips (the
filament names show on hovering). It is the field of the parameter "swatch": text() is the name of the chosen one. Under the list
the button "Match filaments", which the tab wires up."""
from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QAbstractItemView, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout, QWidget

from app.theme import LINE

CHIP_W, CHIP_H, CHIPS = 16, 14, 6         # pixels of a chip, and the most a row has
HEIGHT = 230                              # of the list; it scrolls inside


def chips(filaments) -> QIcon:
    """The colors of a swatch side by side."""
    picture = QPixmap(CHIP_W * CHIPS, CHIP_H)
    picture.fill(Qt.transparent)
    p = QPainter(picture)
    for i, f in enumerate(filaments):
        box = QRect(i * CHIP_W, 0, CHIP_W, CHIP_H)
        p.fillRect(box, QColor(f.color))
        p.setPen(QColor(LINE))
        p.drawRect(box.adjusted(0, 0, -1, -1))
    p.end()
    icon = QIcon(picture)
    icon.addPixmap(picture, QIcon.Selected)                     # the chosen row keeps its true colors
    return icon


class SwatchList(QWidget):
    textChanged = Signal(str)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._text = ""
        self._found = None
        self.head = QLabel()
        self.head.setObjectName("fieldLabel")
        self.list = QListWidget()
        self.list.setObjectName("swatchList")
        self.list.setIconSize(QSize(CHIP_W * CHIPS, CHIP_H))
        self.list.setSelectionMode(QAbstractItemView.SingleSelection)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setFixedHeight(HEIGHT)
        self.note = QLabel()
        self.note.setObjectName("fieldLabel")
        self.note.setWordWrap(True)
        self.match_button = QPushButton("Match filaments")
        self.match_button.setToolTip("Save an Excel list of the filaments of every manufacturer that come near the colors of the swatch")
        self.match_button.setAutoDefault(False)
        self.match_button.setEnabled(False)
        under = QHBoxLayout()
        under.addWidget(self.match_button)
        under.addStretch(1)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(4)
        box.addWidget(self.head)
        box.addWidget(self.list)
        box.addLayout(under)
        box.addWidget(self.note)
        self.list.currentItemChanged.connect(self._picked)

    def text(self) -> str:
        return self._text

    def setText(self, name: str) -> None:
        if name != self._text:
            self._text = name
            self._select()
            self.textChanged.emit(name)

    def set_swatches(self, found) -> None:
        """found: a core.colors.SwatchList."""
        if found == self._found:
            return
        self._found = found
        self.list.blockSignals(True)
        self.list.clear()
        group = None
        for swatch in found.swatches:
            if swatch.group != group:
                group = swatch.group
                heading = QListWidgetItem(group)
                heading.setFlags(Qt.NoItemFlags)
                font = QFont(self.list.font())
                font.setBold(True)
                heading.setFont(font)
                self.list.addItem(heading)
            item = QListWidgetItem(chips(swatch.filaments), swatch.name)
            item.setToolTip("\n".join(f.name for f in swatch.filaments))
            self.list.addItem(item)
        self.list.blockSignals(False)
        count = len(found.swatches)
        if not count:
            self.head.setText("No swatch")
        elif found.count < found.asked:
            self.head.setText("%d swatches, of %d color%s only" % (count, found.count, "s" if found.count > 1 else ""))
        else:
            self.head.setText("%d swatches" % count)
        self._select()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        # the form does not ask a wrapped label how tall it gets: without this the note slides over the list
        self.note.setMinimumHeight(self.note.heightForWidth(event.size().width()))

    def _select(self) -> None:
        for i in range(self.list.count()):
            item = self.list.item(i)
            if item.flags() & Qt.ItemIsSelectable and item.text() == self._text:
                if item is not self.list.currentItem():
                    self.list.blockSignals(True)
                    self.list.setCurrentItem(item)
                    self.list.blockSignals(False)
                    self.list.scrollToItem(item)
                return

    def _picked(self, item, _before) -> None:
        if item is not None and item.flags() & Qt.ItemIsSelectable:
            self.setText(item.text())
