"""The Framed Art tab: the form of the wooden frame, its backing and the paving contour (generated from the catalogue) on the left;
on the right the front view, always following the form, and the backing size, the space in front of and behind it, the seed of the
contour and the area it covers. "2D view" saves that view as an SVG, "3D model" saves a STEP file of the frame.

The contour is random: the tab draws a new seed at each launch and on "New shape"; a typed seed brings its shape back. The seed is
not remembered between launches. The tab only emits generate_requested(part, params) with the normalised parameters (the seed
among them, so the files hold the shape on screen); both parts have the same parameters.
"""
import random

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from app import settings
from app.front_view import FrontView
from app.param_form import ParamForm, _scrolling
from core.catalogue import SEEDS, contour_of, frame_of, get_part

HINT = ("A wooden frame whose backing sits in a groove, with room behind it for the electronics. The red contour bounds the "
        "paving. All dimensions in mm. 2D view saves an SVG at true size, 3D model a STEP file.")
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
        self.form.set_value("seed", random.randrange(SEEDS))            # a new shape at each launch
        self.view = FrontView()
        self.summary_label = QLabel()
        self.summary_label.setObjectName("pieceTotal")
        self.summary_label.setWordWrap(True)
        hint = QLabel(HINT)
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        self.reset_button = QPushButton("Reset to defaults")
        self.shape_button = QPushButton("New shape")
        self.shape_button.setToolTip("Draw a new random seed for the paving contour")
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
        buttons.addWidget(self.shape_button, 0, Qt.AlignBottom)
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
        self.reset_button.clicked.connect(self._reset)
        self.shape_button.clicked.connect(self.new_seed)
        self._update_buttons()
        self._update_view()

    def _remember(self) -> None:
        """The last valid values of the form are kept for the next launch, except the seed."""
        if self.form.is_valid():
            settings.remember_form("framed_art", {k: v for k, v in self.form.raw().items() if k != "seed"})

    def new_seed(self) -> None:
        old = str(self.form.raw()["seed"]).strip()
        seed = random.randrange(SEEDS)
        while str(seed) == old:
            seed = random.randrange(SEEDS)
        self.form.set_value("seed", seed)

    def _reset(self) -> None:
        """The defaults, but the shape stays: the seed is kept (a new one when the field does not hold a seed)."""
        seed = str(self.form.raw()["seed"])
        keep = not self.form.field_error("seed")
        self.form.reset()
        if keep:
            self.form.set_value("seed", seed)
        else:
            self.new_seed()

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
        f, c = frame_of(params), contour_of(params)
        self.view.set_frame(f, c.beziers)
        covers = ("asked %g %%, this shape fits %.1f %%" % (c.asked, c.coverage) if c.reduced else "covers %.1f %%" % c.coverage)
        self.summary_label.setText("Backing %g x %g mm, %g mm in front of it, %g mm behind (electronics)\n"
                                   "Contour: seed %d, %s (%.0f cm\u00b2)" % (
                                       f.backing_w, f.backing_h, f.front_space, f.rear_space, params["seed"], covers, c.area / 100))

    def _emit(self, part) -> None:
        params = self.form.params()
        if params is not None:
            self.generate_requested.emit(part, params)
