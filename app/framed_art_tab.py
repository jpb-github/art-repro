"""The Framed Art tab: the form of the wooden frame, its backing, the paving contour, its cells and their heights (generated from
the catalogue, in collapsible groups whose open state is remembered) on the left; on the right the front view, always following the form, and the backing size, the space in front of and
behind it, the seed of the contour, the area it covers, the number of cells and the heights. "Generate" asks the window for files
(app.generate_dialog): among them that view as an SVG with the elements numbered and a STEP file of the frame with every element
extruded to its height.

With colors on, the group "Colors" lists the swatches that the filaments make (the sample of app/assets, or the user's
filaments.csv of the settings folder), the chosen one colors the elements, and "Colors" is a third thing the view can show.

The contour, the cells, the height map, the element tops, curves and waists and the color map are random, each with its own seed.
The seeds are remembered with the rest of the form (drawn only when nothing is remembered) and change only when typed or with the
randomize button right of their field. The drawing follows at once, except for the paving: the cells are placed only when "Draw
paving" is pressed, with the seed of the form; a change that affects them hides them until the next press, or until the values are
back. Loose or many cells take a while: they are computed beside the window (app.paving_job). The height map inside the contour
and the heights it gives the elements always follow the form; "Height map | Element heights" chooses which of the two is shown in
grey (on screen only, not remembered). The tab only emits
generate_requested(params) with the normalised parameters (the seeds among them, so the files hold what is on screen); every
output is made from them.
"""
import random
from collections import Counter
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QRadioButton, QToolButton, QVBoxLayout, QWidget

from app import configuration, settings
from app.front_view import FrontView
from app.param_form import ParamForm, _scrolling
from app.paving_job import PavingJob
from app.backing_box import BackingBox
from app.swatch_list import SwatchList
from app.theme import RANDOMIZE_ICON
from core import colors
from core.catalogue import CELL_KEYS, MAP_KEYS, SEEDS, contour_of, frame_of, get_part, height_map_of, paint_of, paving_of
from core.elements import give_heights, number_elements

HINT = ("A wooden frame with room behind its backing for the electronics; the red contour bounds the paving. All dimensions "
        "in mm. Generate saves the files you choose.")
NO_VIEW = "Nothing to draw: the form has an error."
SAVED = "framed_art_saved"          # the values a configuration file holds (see mark_saved)
SEED_FIELDS = ("seed", "paving_seed", "map_seed", "top_seed", "curve_seed", "color_seed", "shape_seed")
RANDOMIZE_TIPS = {"seed": "Randomize: a new paving contour",
                  "paving_seed": "Randomize the paving seed; Draw paving places its cells",
                  "map_seed": "Randomize: a new height map",
                  "top_seed": "Randomize the top shapes (3D model only)",
                  "curve_seed": "Randomize the curving of the elements (3D model only)",
                  "shape_seed": "Randomize the shaping of the elements (3D model only)",
                  "color_seed": "Randomize: a new color map"}
STANDARD_FILAMENTS = Path(__file__).resolve().parent / "assets" / "filaments.csv"
MAP_SHAPE = ("width", "height", "border", "full_coverage", "fit", "segments", "coverage", "randomness",  # the contour the
             "seed")                                                                                  # map fills
SLOW_CELLS = {True: 0, False: 100}           # loose (True) or fitted cells: above this number they are computed beside the window
OUT_OF_DATE = "out of date, press Draw paving"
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
    """(paving, its cells as numbered elements): what "Draw paving" computes."""
    paving = paving_of(params, stop)
    return paving, number_elements(paving.cells)


def _randomize_button(name: str) -> QToolButton:
    button = QToolButton()
    button.setObjectName("randomize")
    button.setIcon(QIcon(str(RANDOMIZE_ICON)))
    button.setIconSize(QSize(18, 18))
    button.setFixedSize(32, 32)
    button.setToolTip(RANDOMIZE_TIPS[name])
    button.setAccessibleName(RANDOMIZE_TIPS[name])
    button.setCursor(Qt.PointingHandCursor)
    return button


def _cell_key(params: dict) -> tuple:
    return tuple(params[k] for k in CELL_KEYS)


class FramedArtTab(QWidget):
    generate_requested = Signal(dict)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._part = get_part("framed_art_front")                    # both parts have the same parameters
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
        self.backing_box = BackingBox()
        self.randomize_buttons = {name: _randomize_button(name) for name in SEED_FIELDS}
        self.form = ParamForm(self._part, fields={"swatch": self.swatch_list, "backing_color": self.backing_box},
                              beside=self.randomize_buttons)
        remembered = settings.load_form("framed_art")
        self.form.restore(remembered)
        opened = settings.load_open("framed_art")
        if opened is not None:
            self.form.set_open_sections(opened)
        for name in SEED_FIELDS:                                        # nothing remembered: a first draw
            if name not in remembered:
                self.form.set_value(name, random.randrange(SEEDS))
        self.view = FrontView()
        self.summary_label = QLabel()
        self.summary_label.setObjectName("pieceTotal")
        self.summary_label.setWordWrap(True)
        hint = QLabel(HINT)
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        self.reset_button = QPushButton("Reset to defaults")
        self.paving_button = QPushButton("Draw paving")
        self.paving_button.setToolTip("Place the cells of the paving seed inside the contour")
        self.generate_button = QPushButton("Generate")
        self.generate_button.setToolTip("Choose the files to make, and the folder to save them in")
        self.generate_button.setObjectName("primary")
        self.generate_button.setDefault(True)
        self.generate_button.setCursor(Qt.PointingHandCursor)
        title = QLabel("Framed Art")
        title.setObjectName("partTitle")
        subtitle = QLabel(self._part.group)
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
        buttons.addWidget(self.generate_button, 0, Qt.AlignBottom)
        right = QVBoxLayout()
        right.setSpacing(4)
        right.addWidget(self.view, 1)
        right.addWidget(self.summary_label)
        draws = QHBoxLayout()                                   # under the view: the button that places the cells
        draws.addStretch(1)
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
        self.generate_button.clicked.connect(self._generate)
        self.reset_button.clicked.connect(self._reset)
        self.paving_button.clicked.connect(self.place_paving)
        for name, button in self.randomize_buttons.items():
            button.clicked.connect(lambda _on=False, name=name: self.new_seed(name))
        for toggle, shade in ((self.map_toggle, "map"), (self.elements_toggle, "elements"), (self.colors_toggle, "colors")):
            toggle.toggled.connect(lambda on, shade=shade: self.view.set_shade(shade) if on else None)
        self.paving_job.finished.connect(self._paving_done)
        self._update_buttons()
        self._update_view()
        self._remember()                                                # the first draw stays for the next launch
        if not remembered:                                              # a first launch: nothing of the user's to lose
            self.mark_saved()

    def _remember(self) -> None:
        """The last valid values of the form are kept for the next launch, the seeds among them."""
        if self.form.is_valid() and not self._holding:
            settings.remember_form("framed_art", {k: v for k, v in self.form.raw().items() if k != "swatch_filaments"})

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
        self._holding = False
        self._update_view()
        self._remember()

    def mark_saved(self) -> None:
        """The values on screen are in a configuration file: "Generate" wrote one, or they were just loaded."""
        settings.remember_form(SAVED, self.form.raw())

    def unsaved_changes(self, values: dict) -> bool:
        """Whether loading `values` would lose something: the values on screen are not the saved ones, and `values` differ."""
        now, saved = configuration.canonical(self.form.raw()), settings.load_form(SAVED)
        return (not saved or now != configuration.canonical(saved)) and now != configuration.canonical(values)

    def load_configuration(self, values: dict) -> tuple:
        """Every value of the form replaced by those of a configuration file (a missing one by its default), the paving drawn;
        what to say about the swatch."""
        self.paving_job.cancel()
        self._paving = None
        self._holding = True
        self.form.reset()
        self.form.restore(values)
        self._holding = False
        self._update_view()
        self._remember()
        self.place_paving()
        return self._swatch_notes(values)

    def _swatch_notes(self, values: dict) -> tuple:
        raw, wanted = self.form.raw(), values.get("swatch")
        if str(raw["colors"]).lower() != "on" or not wanted:
            return ()
        if raw["swatch"] != wanted:
            return ("The swatch %s is not made by the filaments of this computer: %s is shown."
                    % (wanted, raw["swatch"] or "no swatch"),)
        saved = values.get("swatch_filaments")
        if saved and saved != raw["swatch_filaments"]:
            return ("The filaments of the swatch %s differ from those saved: these of this computer are used." % wanted,)
        return ()

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        self._update_buttons()

    def _update_buttons(self, *_args) -> None:
        ready = self.form.is_valid() and not self._busy
        self.paving_button.setEnabled(self.form.is_valid())
        self.generate_button.setEnabled(ready)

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
            self.backing_box.set_choices(colors.backings(pick.filaments) if pick else ())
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
        """"Draw paving": the cells of the seed in the form."""
        if not self.form.is_valid():
            return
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
        drawn = "full coverage" if params["full_coverage"] == "on" else "seed %d" % params["seed"]
        self.summary_label.setText("Backing %g x %g mm, %g mm in front of it, %g mm behind (electronics)\n"
                                   "Contour: %s, %s (%.0f cm\u00b2)\nPaving: %s\n%s" % (
                                       f.backing_w, f.backing_h, f.front_space, f.rear_space, drawn, covers, c.area / 100,
                                       cells, _heights_text(params, self._map[1], elements))
                                   + ("\n" + colored if colored else ""))

    def _generate(self) -> None:
        params = self.form.params()
        if params is not None:
            self.generate_requested.emit(params)
