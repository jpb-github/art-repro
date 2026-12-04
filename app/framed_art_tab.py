"""The Framed Art tab: the form of the wooden frame, its backing, the paving contour, its cells and their heights (generated from
the catalogue, in collapsible groups whose open state is remembered) on the left; on the right the front view, always following the form, and the backing size, the space in front of and
behind it, the seed of the contour, the area it covers, the number of cells and the heights. "2D view" saves that view as an SVG with
the elements numbered, "3D model" saves a STEP file of the frame with every element extruded to its height.

With colors on, the group "Colors" lists the swatches that the filaments make (the sample of app/assets, or the user's
filaments.csv of the settings folder), the chosen one colors the elements, and "Colors" is a third thing the view can show.
"Match filaments" under the list asks the window for the Excel list of real filaments near the swatch
(match_requested(swatch, shininess, filaments)).

The contour, the cells, the height map and the element tops are random, each with its own seed: the tab draws them at each launch
and one of them on "New shape", "New paving", "New heights" or "New tops" (for the top shapes that draw something); a typed seed
brings its draw back. The seeds are not remembered between launches. The
cells are placed only when "New paving" is pressed, with a new seed unless one was typed; a change that affects them hides them
until the next press, or until the values are back. Loose or many cells take a while: they are computed beside the window
(app.paving_job). The height map inside the contour and the heights it gives the elements always follow the form; "Height map |
Element heights" chooses which of the two is shown in grey (on screen only, not remembered). The tab only emits
generate_requested(part, params) with the normalised parameters (the seeds among them, so the files hold what is on screen); both
parts have the same parameters.
"""
import random
from collections import Counter
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QRadioButton, QVBoxLayout, QWidget

from app import settings
from app.front_view import FrontView
from app.param_form import ParamForm, _scrolling
from app.paving_job import PavingJob
from app.backing_list import BackingList
from app.swatch_list import SwatchList
from core import colors
from core.catalogue import CELL_KEYS, MAP_KEYS, SEEDS, contour_of, frame_of, get_part, height_map_of, paint_of, paving_of
from core.elements import give_heights, number_elements
from core.tops import RANDOM_SHAPES

HINT = ("A wooden frame with room behind its backing for the electronics; the red contour bounds the paving. All dimensions "
        "in mm. 2D view saves an SVG at true size, 3D model a STEP file.")
NO_VIEW = "Nothing to draw: the form has an error."
SEED_FIELDS = ("seed", "paving_seed", "map_seed", "top_seed", "curve_seed", "color_seed", "shape_seed")
STANDARD_FILAMENTS = Path(__file__).resolve().parent / "assets" / "filaments.csv"
MAP_SHAPE = ("width", "height", "border", "segments", "coverage", "randomness", "seed")      # the contour the map fills
SLOW_CELLS = {True: 0, False: 100}           # loose (True) or fitted cells: above this number they are computed beside the window
OUT_OF_DATE = "out of date, press New paving"
COMPUTING = "computing ..."


def _heights_text(params: dict, m, elements: tuple) -> str:
    """The levels of the map; with cells on screen, the lowest and highest element instead, to keep the line short."""
    if elements:
        heights = [e.height for e in elements]
        return "Heights: elements %.1f to %.1f mm, %d regions, seed %d" % (min(heights), max(heights), m.regions, params["map_seed"])
    if len(m.levels) == 1:
        levels = "flat at %g mm" % m.levels[0]
    elif len(m.levels) > 7:
        levels = "%d levels from %g to %g mm" % (len(m.levels), m.levels[0], m.levels[-1])
    else:
        levels = "levels %s mm" % " / ".join("%.3g" % v for v in m.levels)
    return "Heights: %d regions, %s, seed %d" % (m.regions, levels, params["map_seed"])


def _library_note(library, folder: Path) -> tuple:
    """(the line under the swatches, its tooltip): which filaments are listed and what could not be read."""
    if library.user:
        text = "Your filaments: %d" % len(library.filaments)
    else:
        text = "Standard colors; yours: filaments.csv in the settings folder"
    if library.problems:
        more = " and %d more" % (len(library.problems) - 1) if len(library.problems) > 1 else ""
        text += ". %s%s" % (library.problems[0], more)
    return text, "\n".join((str(folder / "filaments.csv"), "one filament per line: name,#RRGGBB,finish", *library.problems))


def _placed(params: dict, stop=None) -> tuple:
    """(paving, its cells as numbered elements): what "New paving" computes."""
    paving = paving_of(params, stop)
    return paving, number_elements(paving.cells)


def _cell_key(params: dict) -> tuple:
    return tuple(params[k] for k in CELL_KEYS)


class FramedArtTab(QWidget):
    generate_requested = Signal(object, dict)
    match_requested = Signal(str, str, object)      # the swatch, its shininess, its filaments

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._front = get_part("framed_art_front")
        self._model = get_part("framed_art_model")
        self._busy = False
        self._holding = False                    # True while several fields are set at once
        self._params: dict | None = None
        self._paving = None                      # (cell key, (paving, elements)) of the last paving placed
        self._map = None                         # (map key, height map) as drawn
        self.paving_job = PavingJob(_placed, self)
        folder = settings.data_dir()
        self.library = colors.load_library(STANDARD_FILAMENTS, folder / "filaments.csv")
        self.swatch_list = SwatchList()
        text, tip = _library_note(self.library, folder)
        self.swatch_list.note.setText(text)
        self.swatch_list.note.setToolTip(tip)
        self._swatches: dict = {}                # (count, vividness, finish) -> the swatches
        self._color_map = None                   # (key, color map) as last drawn
        self._colored = False                    # colors were on at the last look
        self.backing_list = BackingList()
        self.form = ParamForm(self._front, fields={"swatch": self.swatch_list, "backing_color": self.backing_list})
        self.form.restore(settings.load_form("framed_art"))
        opened = settings.load_open("framed_art")
        if opened is not None:
            self.form.set_open_sections(opened)
        for name in SEED_FIELDS:                                        # a new shape and paving at each launch
            self.form.set_value(name, random.randrange(SEEDS))
        self._own_seed = self._seed_text("paving_seed")                 # the paving seed as the tab left it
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
        self.paving_button.setToolTip("Place the cells, with a new random seed unless you have typed one; the contour stays")
        self.heights_button = QPushButton("New heights")
        self.heights_button.setToolTip("Draw a new random seed for the height map")
        self.tops_button = QPushButton("New tops")
        self.tops_button.setToolTip("Draw a new random seed for the top shapes (3D model only)")
        self.curves_button = QPushButton("New curves")
        self.curves_button.setToolTip("Draw a new random seed for the curving of the elements (3D model only)")
        self.waists_button = QPushButton("New waists")
        self.waists_button.setToolTip("Draw a new random seed for the shaping of the elements (3D model only)")
        self.colors_button = QPushButton("New colors")
        self.colors_button.setToolTip("Draw a new random seed for the color map")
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
        self.map_toggle = QRadioButton("Height map")
        self.map_toggle.setToolTip("Show the height map in grey inside the contour")
        self.map_toggle.setChecked(True)
        self.elements_toggle = QRadioButton("Element heights")
        self.elements_toggle.setToolTip("Show every element in the grey of its height")
        self.colors_toggle = QRadioButton("Colors")
        self.colors_toggle.setToolTip("Show every element in the color of its filament")
        self.colors_toggle.hide()
        self._greys = self.map_toggle                # the choice to go back to when the colors are switched off
        titles = QVBoxLayout()
        titles.setSpacing(6)
        titles.addWidget(title)
        titles.addWidget(subtitle)
        head = QHBoxLayout()                                    # the title on the left, what the view shows on the right
        head.setSpacing(18)
        head.addLayout(titles, 1)
        head.addWidget(self.map_toggle, 0, Qt.AlignBottom)
        head.addWidget(self.elements_toggle, 0, Qt.AlignBottom)
        head.addWidget(self.colors_toggle, 0, Qt.AlignBottom)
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
        # under the view: the buttons that draw it again, and below them those for the 3D model only
        for row in ((self.shape_button, self.paving_button, self.heights_button), (self.tops_button, self.curves_button, self.waists_button, self.colors_button)):
            draws = QHBoxLayout()
            draws.setSpacing(10)
            draws.addStretch(1)
            for button in row:
                draws.addWidget(button)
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
        inside.addLayout(head)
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
        self.form.changed.connect(self._update_buttons)
        self.form.changed.connect(self._update_view)
        self.form.changed.connect(self._remember)
        self.form.sections_toggled.connect(lambda: settings.remember_open("framed_art", self.form.open_sections()))
        self.front_button.clicked.connect(lambda: self._emit(self._front))
        self.model_button.clicked.connect(lambda: self._emit(self._model))
        self.reset_button.clicked.connect(self._reset)
        self.shape_button.clicked.connect(lambda: self.new_seed("seed"))
        self.paving_button.clicked.connect(self.place_paving)
        self.heights_button.clicked.connect(lambda: self.new_seed("map_seed"))
        self.tops_button.clicked.connect(lambda: self.new_seed("top_seed"))
        self.curves_button.clicked.connect(lambda: self.new_seed("curve_seed"))
        self.waists_button.clicked.connect(lambda: self.new_seed("shape_seed"))
        self.colors_button.clicked.connect(lambda: self.new_seed("color_seed"))
        self.swatch_list.match_button.clicked.connect(self._match)
        for toggle, shade in ((self.map_toggle, "map"), (self.elements_toggle, "elements"), (self.colors_toggle, "colors")):
            toggle.toggled.connect(lambda on, shade=shade: self.view.set_shade(shade) if on else None)
        self.paving_job.finished.connect(self._paving_done)
        self._update_buttons()
        self._update_view()

    def _remember(self) -> None:
        """The last valid values of the form are kept for the next launch, except the seeds."""
        if self.form.is_valid() and not self._holding:
            settings.remember_form("framed_art", {k: v for k, v in self.form.raw().items()
                                                  if k not in SEED_FIELDS + ("swatch_filaments",)})

    def _seed_text(self, name: str) -> str:
        return str(self.form.raw()[name]).strip()

    def new_seed(self, name: str) -> None:
        old = self._seed_text(name)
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
                if name == "paving_seed":
                    self._own_seed = self._seed_text(name)
        self._holding = False
        self._update_view()
        self._remember()

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        self._update_buttons()

    def _update_buttons(self, *_args) -> None:
        ready = self.form.is_valid() and not self._busy
        self.paving_button.setEnabled(self.form.is_valid())
        self.front_button.setEnabled(ready)
        self.model_button.setEnabled(ready)
        self.swatch_list.match_button.setEnabled(not self._busy and bool(self._chosen_filaments()))
        shape = str(self.form.raw()["top_shape"]).lower()
        self.tops_button.setEnabled(self.form.is_valid() and shape in RANDOM_SHAPES)
        self.curves_button.setEnabled(self.form.is_valid() and str(self.form.raw()["curving"]).lower() == "on")
        self.waists_button.setEnabled(self.form.is_valid() and str(self.form.raw()["shaping"]).lower() == "on")
        params = self.form.params()
        paint = paint_of(params) if params else None
        self.colors_button.setEnabled(bool(paint) and paint["by"] == "color map" and len(colors.decode_filaments(paint["filaments"])) > 1)

    def _chosen_filaments(self) -> tuple:
        """The filaments of the chosen swatch; none with colors off."""
        raw = self.form.raw()
        return colors.decode_filaments(str(raw["swatch_filaments"])) if str(raw["colors"]).lower() == "on" else ()

    def _match(self) -> None:
        wanted = self._chosen_filaments()
        if wanted:
            raw = self.form.raw()
            self.match_requested.emit(str(raw["swatch"]), str(raw["color_finish"]).lower(), wanted)

    def _swatches_of(self, count: int, vividness: str, finish: str):
        key = (count, vividness, finish)
        if key not in self._swatches:
            self._swatches[key] = colors.swatches(self.library.filaments, *key)
        return self._swatches[key]

    def _sync_swatches(self) -> None:
        """The list holds the swatches of the choices, one of them is chosen, and the form carries its filaments."""
        raw = self.form.raw()
        on = str(raw["colors"]).lower() == "on"
        if on:
            found = self._swatches_of(int(raw["color_count"]), str(raw["color_vividness"]).lower(), str(raw["color_finish"]).lower())
            self.swatch_list.set_swatches(found)
            pick = colors.chosen(found, str(raw["swatch"]))
            self.backing_list.set_choices(colors.backings(pick.filaments) if pick else ())
            held, self._holding = self._holding, True
            if pick:
                self.form.set_value("swatch", pick.name)
            self.form.set_value("swatch_filaments", colors.encode_filaments(pick.filaments) if pick else "")
            self._holding = held
        if on != self._colored:                          # switching on shows the colors, off goes back
            self._colored = on
            if on:
                self._greys = self.elements_toggle if self.elements_toggle.isChecked() else self.map_toggle
            self.colors_toggle.setVisible(on)
            (self.colors_toggle if on else self._greys if self.colors_toggle.isChecked() else
             self.elements_toggle if self.elements_toggle.isChecked() else self.map_toggle).setChecked(True)

    def _colors_of(self, params: dict, contour, elements: tuple) -> str:
        """Gives the view its colors; the line of the summary about them ("" with colors off)."""
        self.view.set_finish(params["frame_color"])
        if params["colors"] != "on":
            self.view.set_colors()
            return ""
        paint = paint_of(params)
        if paint is None:
            self.view.set_colors()
            return "Colors: no filament has this shininess and vividness, change one of them"
        swatch = colors.decode_filaments(paint["filaments"])
        color_map = None
        if paint["by"] == "color map":
            key = tuple(params[k] for k in MAP_SHAPE) + (paint["style"], paint["regions"], paint["seed"], len(swatch))
            if self._color_map is None or self._color_map[0] != key:
                self._color_map = (key, colors.plan_color_map(contour.beziers, paint["style"], paint["regions"], len(swatch),
                                                              paint["seed"]))
            color_map = self._color_map[1]
        found = colors.element_colors(elements, len(swatch), paint["by"], color_map=color_map, order=paint["order"],
                                      curve=tuple(paint["curve"]))
        self.view.set_colors(tuple(swatch[i].color for i in found), color_map, tuple(f.color for f in swatch))
        self.view.set_finish(params["frame_color"], paint["backing"])
        used = Counter(found)
        line = "Colors: %s: %s" % (params["swatch"], ", ".join(
            "%s \u00d7%d" % (f.name, used[i]) if elements else f.name for i, f in enumerate(swatch)))
        if len(swatch) < int(params["color_count"]):
            line += " (only %d color%s possible)" % (len(swatch), "s" if len(swatch) > 1 else "")
        note = colors.one_color_note(paint["by"], found, paint["curve"][0])
        line += " (%s)" % note if note else ""
        return line + "; backing %s %s" % (paint["backing_name"], paint["backing"])

    def _update_view(self) -> None:
        if self._holding:
            return
        self._sync_swatches()
        self._update_buttons()
        self._params = params = self.form.params()
        if params is None:
            self.paving_job.cancel()
            self.view.set_message(NO_VIEW)
            self.summary_label.setText("")
            return
        key = _cell_key(params)
        if self.paving_job.is_running() and _cell_key(self.paving_job.params()) == key:
            self._show(params, None, COMPUTING)
            return
        self.paving_job.cancel()
        if self._paving and self._paving[0] == key:
            self._show(params, self._paving[1])
        else:
            self._show(params, None, OUT_OF_DATE)

    def place_paving(self) -> None:
        """"New paving": the cells of a new seed, or of the one typed since the last press."""
        if not self.form.is_valid():
            return
        if self._seed_text("paving_seed") == self._own_seed:
            self._holding = True
            self.new_seed("paving_seed")
            self._holding = False
        self._own_seed = self._seed_text("paving_seed")
        self._params = params = self.form.params()
        self._paving = None
        self.paving_job.cancel()
        if params["cells"] > SLOW_CELLS[params["fit"] >= 0]:
            self._show(params, None, COMPUTING)
            self.paving_job.start(params)
        else:
            self._paving_done(params, _placed(params), "")

    def _paving_done(self, params: dict, placed, error: str) -> None:
        """The cells of `params` are there (or failed); the rest of the form may have moved on since."""
        if placed is None:
            self._show(self._params, None, "failed: %s" % error)
        else:
            self._paving = (_cell_key(params), placed)
            self._show(self._params, placed)

    def shutdown(self) -> None:
        """Stop what is still computing; the window calls it when it closes."""
        self.paving_job.shutdown()

    def _show(self, params: dict, placed, missing: str = "") -> None:
        """The view and the summary; placed None: there are no cells to draw, and `missing` says why."""
        f, c = frame_of(params), contour_of(params)
        key = tuple(params[k] for k in MAP_SHAPE + MAP_KEYS)
        if self._map is None or self._map[0] != key:
            self._map = (key, height_map_of(params))
        paving, numbered = placed or (None, ())
        elements = give_heights(numbered, self._map[1])
        self.view.set_frame(f, c.beziers, tuple(cell.pieces for cell in paving.cells) if paving else (), self._map[1], elements)
        covers = ("asked %g %%, this shape fits %.1f %%" % (c.asked, c.coverage) if c.reduced else "covers %.1f %%" % c.coverage)
        if paving is None:
            cells = missing
        elif not paving.cells:
            cells = "no cell fits (asked about %d), seed %d" % (paving.asked, params["paving_seed"])
        else:
            cells = "%d cell%s (asked about %d), average %.1f cm\u00b2, seed %d" % (
                len(paving.cells), "s" if len(paving.cells) > 1 else "", paving.asked, paving.average / 100, params["paving_seed"])
        colored = self._colors_of(params, c, elements)
        self.summary_label.setText("Backing %g x %g mm, %g mm in front of it, %g mm behind (electronics)\n"
                                   "Contour: seed %d, %s (%.0f cm\u00b2)\nPaving: %s\n%s" % (
                                       f.backing_w, f.backing_h, f.front_space, f.rear_space, params["seed"], covers, c.area / 100,
                                       cells, _heights_text(params, self._map[1], elements))
                                   + ("\n" + colored if colored else ""))

    def _emit(self, part) -> None:
        params = self.form.params()
        if params is not None:
            self.generate_requested.emit(part, params)
