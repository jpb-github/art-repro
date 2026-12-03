"""The Framed Art tab: the form of the wooden frame and its backing (generated from the catalogue) on the left; on the right the
front view, always following the form, and a line with the backing size and the space in front of and behind it. "2D view" saves
that view as an SVG, "3D model" saves a STEP file of the frame.

It only emits generate_requested(part, params) with the normalised parameters; both parts have the same parameters.
"""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from app import settings
from app.front_view import FrontView
from app.param_form import ParamForm, _scrolling
from core.catalogue import frame_of, get_part

HINT = ("A wooden frame with mitred corners; the backing sits in a groove of the sides and leaves room behind it for the "
        "electronics. All dimensions in mm. 2D view saves the front view as an SVG at true size; 3D model saves a STEP file.")
NO_VIEW = "Nothing to draw: the form has an error."


class FramedArtTab(QWidget):
    generate_requested = Signal(object, dict)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._front = get_part("framed_art_front")
        self._model = get_part("framed_art_model")
        self._busy = False
        self.form = ParamForm(self._front)
        self.form.restore(settings.load_form("framed_art"))
        self.view = FrontView()
        self.summary_label = QLabel()
        self.summary_label.setObjectName("pieceTotal")
        self.summary_label.setWordWrap(True)
        hint = QLabel(HINT)
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        self.reset_button = QPushButton("Reset to defaults")
        self.front_button = QPushButton("2D view")
        self.front_button.setToolTip("Save the front view as an SVG file")
        self.model_button = QPushButton("3D model")
        self.model_button.setToolTip("Build the 3D model of the frame and save it as a STEP file")
        self.model_button.setObjectName("primary")
        self.model_button.setDefault(True)
        self.model_button.setCursor(Qt.PointingHandCursor)
        title = QLabel("Framed Art")
        title.setObjectName("partTitle")
        subtitle = QLabel(self._front.group)
        subtitle.setObjectName("partGroup")
        rule = QFrame()
        rule.setObjectName("rule")
        buttons = QHBoxLayout()                                 # the bottom row: the help on the left, the buttons on the right
        buttons.setSpacing(10)
        buttons.addWidget(hint, 1)
        buttons.addWidget(self.reset_button, 0, Qt.AlignBottom)
        buttons.addWidget(self.front_button, 0, Qt.AlignBottom)
        buttons.addWidget(self.model_button, 0, Qt.AlignBottom)
        right = QVBoxLayout()
        right.setSpacing(4)
        right.addWidget(self.view, 1)
        right.addWidget(self.summary_label)
        body = QHBoxLayout()
        body.setSpacing(20)
        self.form_area = _scrolling(self.form)
        body.addWidget(self.form_area, 1)
        body.addLayout(right, 1)
        card = QFrame()
        card.setObjectName("card")
        inside = QVBoxLayout(card)
        inside.setContentsMargins(28, 22, 28, 20)
        inside.setSpacing(6)
        inside.addWidget(title)
        inside.addWidget(subtitle)
        inside.addSpacing(8)
        inside.addWidget(rule)
        inside.addSpacing(10)
        inside.addLayout(body, 1)
        inside.addSpacing(6)
        inside.addLayout(buttons)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 12)
        layout.addWidget(card, 1)
        self.form.validity_changed.connect(self._update_buttons)
        self.form.changed.connect(self._update_view)
        self.form.changed.connect(self._remember)
        self.front_button.clicked.connect(lambda: self._emit(self._front))
        self.model_button.clicked.connect(lambda: self._emit(self._model))
        self.reset_button.clicked.connect(self.form.reset)
        self._update_buttons()
        self._update_view()

    def _remember(self) -> None:
        """The last valid values of the form are kept for the next launch."""
        if self.form.is_valid():
            settings.remember_form("framed_art", self.form.raw())

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        self._update_buttons()

    def _update_buttons(self, *_args) -> None:
        ready = self.form.is_valid() and not self._busy
        self.front_button.setEnabled(ready)
        self.model_button.setEnabled(ready)

    def _update_view(self) -> None:
        params = self.form.params()
        if params is None:
            self.view.set_message(NO_VIEW)
            self.summary_label.setText("")
            return
        f = frame_of(params)
        self.view.set_frame(f)
        self.summary_label.setText("Backing %g x %g mm, %g mm in front of it, %g mm behind (electronics)" % (
            f.backing_w, f.backing_h, f.front_space, f.rear_space))

    def _emit(self, part) -> None:
        params = self.form.params()
        if params is not None:
            self.generate_requested.emit(part, params)
