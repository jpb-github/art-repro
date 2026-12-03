"""The Framed Art tab: the form of the wooden frame, its backing, the paving contour and its cells (generated from the catalogue)
on the left; on the right the front view, always following the form, and the backing size, the space in front of and behind it, the
seed of the contour, the area it covers and the number of cells. "2D view" saves that view as an SVG, "3D model" saves a STEP file
of the frame and the contour (not yet the cells).

The contour and the cells are random, each with its own seed: the tab draws both at each launch and one of them on "New shape" or
"New paving"; a typed seed brings its draw back. The seeds are not remembered between launches. Loose or many cells take a while to
place: they are computed after a pause in the editing, beside the window (app.paving_job), and an edit stops that. The tab only emits generate_requested(part, params) with the normalised
parameters (the seeds among them, so the files hold what is on screen); both parts have the same parameters.
"""
import random

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from app import settings
from app.front_view import FrontView
from app.param_form import ParamForm, _scrolling
from app.paving_job import PavingJob
from core.catalogue import SEEDS, contour_of, frame_of, get_part, paving_of

HINT = ("A wooden frame with room behind its backing for the electronics; the red contour bounds the paving. All dimensions "
        "in mm. 2D view saves an SVG at true size, 3D model a STEP file (cells not yet in it).")
NO_VIEW = "Nothing to draw: the form has an error."
SEED_FIELDS = ("seed", "paving_seed")
SLOW_CELLS = {True: 0, False: 100}           # loose (True) or fitted cells: above this number they wait for a pause
PAUSE_MS = 400


class FramedArtTab(QWidget):
    generate_requested = Signal(object, dict)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._front = get_part("framed_art_front")
        self._model = get_part("framed_art_model")
        self._busy = False
        self._holding = False                    # True while several fields are set at once
        self._params: dict | None = None
        self._paving = None                      # (parameters, result) of the last paving computed
        self.paving_timer = QTimer(self)
        self.paving_timer.setSingleShot(True)
        self.paving_timer.setInterval(PAUSE_MS)
        self.paving_job = PavingJob(lambda params, stop: paving_of(params, stop), self)
        self.form = ParamForm(self._front)
        self.form.restore(settings.load_form("framed_art"))
        for name in SEED_FIELDS:                                        # a new shape and paving at each launch
            self.form.set_value(name, random.randrange(SEEDS))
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
        self.paving_button = QPushButton("New paving")
        self.paving_button.setToolTip("Draw a new random seed for the cells; the contour stays")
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
        draws = QHBoxLayout()                                   # under the view: the buttons that draw it again
        draws.setSpacing(10)
        draws.addStretch(1)
        draws.addWidget(self.shape_button)
        draws.addWidget(self.paving_button)
        right.addLayout(draws)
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
        self.shape_button.clicked.connect(lambda: self.new_seed("seed"))
        self.paving_button.clicked.connect(lambda: self.new_seed("paving_seed"))
        self.paving_timer.timeout.connect(self._start_paving)
        self.paving_job.finished.connect(self._paving_done)
        self._update_buttons()
        self._update_view()

    def _remember(self) -> None:
        """The last valid values of the form are kept for the next launch, except the seeds."""
        if self.form.is_valid() and not self._holding:
            settings.remember_form("framed_art", {k: v for k, v in self.form.raw().items() if k not in SEED_FIELDS})

    def new_seed(self, name: str) -> None:
        old = str(self.form.raw()[name]).strip()
        seed = random.randrange(SEEDS)
        while str(seed) == old:
            seed = random.randrange(SEEDS)
        self.form.set_value(name, seed)

    def _reset(self) -> None:
        """The defaults, but the draws stay: the seeds are kept (a new one when a field does not hold a seed)."""
        kept = {name: str(self.form.raw()[name]) for name in SEED_FIELDS if not self.form.field_error(name)}
        self._holding = True
        self.form.reset()
        for name in SEED_FIELDS:
            if name in kept:
                self.form.set_value(name, kept[name])
            else:
                self.new_seed(name)
        self._holding = False
        self._update_view()
        self._remember()

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        self._update_buttons()

    def _update_buttons(self, *_args) -> None:
        ready = self.form.is_valid() and not self._busy
        self.front_button.setEnabled(ready)
        self.model_button.setEnabled(ready)

    def _update_view(self) -> None:
        if self._holding:
            return
        self._params = params = self.form.params()
        if params is not None and self.paving_job.params() == params:
            return                                          # already being computed
        self.paving_timer.stop()
        self.paving_job.cancel()
        if params is None:
            self.view.set_message(NO_VIEW)
            self.summary_label.setText("")
        elif self._paving and self._paving[0] == params:
            self._show(params, self._paving[1])
        elif params["cells"] > SLOW_CELLS[params["fit"] >= 0]:
            self._show(params, None)
            self.paving_timer.start()
        else:
            self._paving = (params, paving_of(params))
            self._show(*self._paving)

    def _start_paving(self) -> None:
        """The pause after the last edit is over."""
        self.paving_timer.stop()
        if self._params is not None:
            self.paving_job.start(self._params)

    def _paving_done(self, params: dict, paving, error: str) -> None:
        if paving is None:
            self._show(params, None, "failed: %s" % error)
        else:
            self._paving = (params, paving)
            self._show(params, paving)

    def shutdown(self) -> None:
        """Stop what is still computing; the window calls it when it closes."""
        self.paving_timer.stop()
        self.paving_job.shutdown()

    def _show(self, params: dict, paving, missing: str = "computing ...") -> None:
        """The view and the summary; paving None: there are no cells to draw, and `missing` says why."""
        f, c = frame_of(params), contour_of(params)
        self.view.set_frame(f, c.beziers, tuple(cell.pieces for cell in paving.cells) if paving else ())
        covers = ("asked %g %%, this shape fits %.1f %%" % (c.asked, c.coverage) if c.reduced else "covers %.1f %%" % c.coverage)
        if paving is None:
            cells = missing
        elif not paving.cells:
            cells = "no cell fits (asked about %d), seed %d" % (paving.asked, params["paving_seed"])
        else:
            cells = "%d cell%s (asked about %d), average %.1f cm\u00b2, seed %d" % (
                len(paving.cells), "s" if len(paving.cells) > 1 else "", paving.asked, paving.average / 100, params["paving_seed"])
        self.summary_label.setText("Backing %g x %g mm, %g mm in front of it, %g mm behind (electronics)\n"
                                   "Contour: seed %d, %s (%.0f cm\u00b2)\nPaving: %s" % (
                                       f.backing_w, f.backing_h, f.front_space, f.rear_space, params["seed"], covers, c.area / 100,
                                       cells))

    def _emit(self, part) -> None:
        params = self.form.params()
        if params is not None:
            self.generate_requested.emit(part, params)
