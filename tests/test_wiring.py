import json
import math

import pytest

from core.elements import Element, number_elements, number_rows
from core.frame_contour import plan_contour
from core.frame_paving import Cell, flatten, plan_paving
from core.wiring import (LED_MA, Led, WiringError, amps, injections, led_map, led_place, ledmap_json, runs, strand)
from tests.test_elements import inside, paving, contour, square


def row_of_squares(rows, columns, side=10, gap=10):
    return [square(c * (side + gap), r * (side + gap), side) for r in range(rows) for c in range(columns)]


def test_number_rows_groups_the_numbering_rows_and_numbers_are_unchanged():
    cells = row_of_squares(3, 4)
    rows = number_rows(cells)
    assert [len(r) for r in rows] == [4, 4, 4]
    assert [e.number for r in rows for e in r] == list(range(1, 13))
    assert [e.number for e in number_elements(cells)] == list(range(1, 13))
    assert all(r[0].centre[0] < r[-1].centre[0] for r in rows)


def test_the_strand_snakes_over_the_rows_and_the_index_differs_from_the_number_on_a_reversed_row():
    leds = strand(number_rows(row_of_squares(3, 3)))
    assert [l.number for l in leds] == [1, 2, 3, 6, 5, 4, 7, 8, 9]
    assert [l.index for l in leds] == list(range(9))
    assert [l.row for l in leds] == [0, 0, 0, 1, 1, 1, 2, 2, 2]
    assert leds[3].place[0] > leds[4].place[0] > leds[5].place[0]


def test_the_led_is_at_the_centre_of_a_convex_element_and_at_the_label_point_of_a_concave_one():
    sq = number_elements([square(0, 0, 10)])[0]
    assert led_place(sq) == sq.centre
    # a thin U: the centroid is in the empty middle
    u = [(0, 0), (30, 0), (30, 30), (24, 30), (24, 6), (6, 6), (6, 30), (0, 30)]
    pieces = tuple(zip(u, u[1:] + u[:1]))
    e = number_elements([Cell(pieces, 30 * 30 - 18 * 24 - 0.0, 0)])[0]
    assert not inside(e.centre, flatten(e.pieces, 8))
    assert led_place(e) == e.label and inside(e.label, flatten(e.pieces, 8))


def test_injections_start_at_zero_and_no_run_is_over_the_limit_and_runs_start_at_rows_when_they_can():
    leds = strand(number_rows(row_of_squares(5, 8)))          # 40 LEDs in 5 rows of 8
    for limit in (2, 7, 8, 9, 16, 17, 25, 40, 50):
        points = injections(leds, limit)
        assert points[0] == 0 and list(points) == sorted(set(points))
        assert all(n <= limit for _, n in runs(points, len(leds)))
        assert sum(n for _, n in runs(points, len(leds))) == 40
    assert injections(leds, 17) == (0, 16, 32)              # row starts: 16 LEDs is the most that fits in 17
    assert injections(leds, 9) == (0, 8, 16, 24, 32)
    assert injections(leds, 7) == (0, 7, 8, 15, 16, 23, 24, 31, 32, 39)


def test_a_row_longer_than_the_limit_is_split_inside_the_row():
    leds = strand(number_rows(row_of_squares(1, 30)))
    points = injections(leds, 8)
    assert points == (0, 8, 16, 24)
    assert all(n <= 8 for _, n in runs(points, 30))


def test_the_limit_must_be_in_range_and_no_led_has_no_injection():
    with pytest.raises(WiringError):
        injections((), 1)
    with pytest.raises(WiringError):
        injections((), 501)
    assert injections((), 50) == ()


def test_the_current_is_60_milliamps_a_led():
    assert LED_MA == 60 and amps(50) == pytest.approx(3.0)


def test_the_map_holds_every_led_once_and_holes_are_minus_one():
    leds = strand(number_rows(row_of_squares(3, 4)))
    w, h, size, grid = led_map(leds, (0, 0, 70, 50))
    assert len(grid) == w * h and sorted(i for i in grid if i >= 0) == list(range(12))
    assert grid.count(-1) == w * h - 12
    for led in leds:                                          # each at the cell under its place
        assert grid[int(led.place[1] // size) * w + int(led.place[0] // size)] == led.index


def test_the_automatic_cell_is_finer_than_10_mm_when_needed_to_separate_the_leds():
    places = [(5, 5), (7, 5.2), (40, 40), (60, 10)]
    leds = tuple(Led(i, i + 1, p, 0) for i, p in enumerate(places))
    w, h, size, grid = led_map(leds, (0, 0, 70, 50))
    assert size % 0.5 == 0 and size < 10
    assert sorted(i for i in grid if i >= 0) == [0, 1, 2, 3]
    with pytest.raises(WiringError):
        led_map(leds, (0, 0, 70, 50), size + 5)               # two LEDs in one cell


def test_the_automatic_cell_is_10_mm_however_far_apart_the_leds_are():
    leds = (Led(0, 1, (20, 20), 0), Led(1, 2, (150, 220), 0))
    w, h, size, grid = led_map(leds, (0, 0, 174, 261))
    assert (w, h, size) == (18, 27, 10)


def test_the_automatic_cell_grows_so_that_no_side_has_more_cells_than_wled_takes():
    leds = (Led(0, 1, (20, 20), 0), Led(1, 2, (2900, 1900), 0))
    w, h, size, grid = led_map(leds, (0, 0, 2964, 1964))
    assert size % 0.5 == 0 and size == 12 and w <= 255 and h <= 255


def test_leds_too_near_for_the_smallest_cell_or_a_huge_grid_fail_with_a_message():
    leds = (Led(0, 1, (5, 5), 0), Led(1, 2, (5.1, 5.1), 0))
    with pytest.raises(WiringError, match="wire_cell"):
        led_map(leds, (0, 0, 70, 50))
    far = (Led(0, 1, (5, 5), 0), Led(1, 2, (900, 700), 0))
    with pytest.raises(WiringError, match="wire_cell"):
        led_map(far, (0, 0, 1000, 800), 1.0)                  # 800000 cells
    with pytest.raises(WiringError):
        led_map(far, (0, 0, 1000, 800), -1)


def test_the_json_is_the_format_of_wled():
    text = ledmap_json(3, 2, [0, -1, 1, -1, 2, -1])
    assert json.loads(text) == {"width": 3, "height": 2, "map": [0, -1, 1, -1, 2, -1]}


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_a_real_paving_is_wired_with_every_led_once(seed):
    c = contour(seed=seed)
    r = paving(c, cells=40, seed=seed)
    rows = number_rows(r.cells)
    leds = strand(rows)
    assert len(leds) == len(r.cells) and sorted(l.number for l in leds) == list(range(1, len(leds) + 1))
    points = injections(leds, 10)
    assert all(n <= 10 for _, n in runs(points, len(leds)))
    w, h, size, grid = led_map(leds, (18, 18, 282, 182))
    assert sorted(i for i in grid if i >= 0) == list(range(len(leds)))


def test_the_svg_parses_with_one_cross_per_led_and_one_square_per_injection_and_is_at_true_size():
    import xml.etree.ElementTree as ET
    from core.wiring import svg_wiring
    cells = row_of_squares(3, 4)
    leds = strand(number_rows(cells))
    points = injections(leds, 5)
    text = svg_wiring((0, 0, 70, 50), [c.pieces for c in cells], leds, points)
    root = ET.fromstring(text)
    ns = "{http://www.w3.org/2000/svg}"
    assert root.get("width") == "80mm" and root.get("viewBox").split()[2:] == ["80", "77"]
    assert len(root.findall(ns + "polygon")) == 12
    assert sum(1 for l in root.findall(ns + "line") if l.get("stroke") == "#000000") == 24      # two strokes a cross
    assert len([r for r in root.findall(ns + "rect") if r.get("fill") == "#D62828"]) == len(points) + 1   # and the legend
    assert "6 · LED 6" in text and "LED 11" in text


def test_the_svg_is_seen_from_the_back_with_one_line_between_leds():
    import xml.etree.ElementTree as ET
    from core.wiring import svg_wiring
    cells = row_of_squares(2, 3)
    leds = strand(number_rows(cells))
    root = ET.fromstring(svg_wiring((0, 0, 50, 30), [c.pieces for c in cells], leds, (0,)))
    ns = "{http://www.w3.org/2000/svg}"
    wires = [l for l in root.findall(ns + "line") if l.get("stroke") != "#000000"]
    assert len(wires) == len(leds) - 1 + 1                    # one a step, and the legend
    assert float(wires[0].get("x1")) == pytest.approx(50 - leds[0].place[0])          # LED 0 is on the right
    assert float(wires[0].get("x2")) < float(wires[0].get("x1"))
    labels = [t for t in root.findall(ns + "text") if " · LED " in t.text]
    assert len(labels) == len(leds) and all(float(t.get("font-size")) >= 4 for t in labels)


def test_elements_know_their_row_and_rows_of_groups_them_like_number_rows():
    from core.wiring import rows_of
    cells = row_of_squares(3, 4)
    flat = number_elements(cells)
    assert [e.row for e in flat] == [0] * 4 + [1] * 4 + [2] * 4
    assert rows_of(flat) == number_rows(cells)


# the generator script
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from core.catalogue import get_part

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "generators" / "FramedArt" / "skills" / "framed-art-generator" / "scripts"


def run_wiring(tmp_path, *extra, **changes):
    front = get_part("framed_art_front")
    args = list(front.invocation(front.normalise(changes), tmp_path).args)
    i = args.index("--out")
    args[i + 1] = str(tmp_path / "wiring.svg")
    return subprocess.run([sys.executable, str(SCRIPTS / "build_wiring.py"), *args, "--map-out", str(tmp_path / "ledmap.json"),
                           *extra], capture_output=True, text=True, cwd=tmp_path)


@pytest.mark.parametrize("copy, source", [("f20_wiring.py", "wiring.py"), ("f05_elements.py", "elements.py")])
def test_the_generator_modules_are_exact_copies_of_the_core(copy, source):
    assert (SCRIPTS / copy).read_bytes() == (ROOT / "core" / source).read_bytes()


def test_the_script_writes_the_svg_and_a_map_with_every_led_once(tmp_path):
    r = run_wiring(tmp_path, "--inject", "10", cells=30)
    assert r.returncode == 0 and r.stdout.strip().splitlines()[-1] == "OK", r.stdout + r.stderr
    root = ET.parse(tmp_path / "wiring.svg").getroot()
    n = len(root.findall("{http://www.w3.org/2000/svg}polygon"))
    assert n >= 20
    data = json.loads((tmp_path / "ledmap.json").read_text(encoding="utf-8"))
    assert len(data["map"]) == data["width"] * data["height"]
    assert sorted(i for i in data["map"] if i >= 0) == list(range(n))
    assert "wrote wiring.svg: %d LEDs, " % n in r.stdout


def test_the_script_reports_what_cannot_be_wired_and_writes_nothing(tmp_path):
    for extra, name in ((("--inject", "1"), "wire_inject"), (("--cell", "100000"), "wire_cell")):
        r = run_wiring(tmp_path, *extra)
        assert r.returncode == 1 and r.stdout.strip().splitlines()[-1].startswith("FAILED: " + name), r.stdout + r.stderr
        assert not list(tmp_path.glob("wiring.svg")) and not list(tmp_path.glob("ledmap.json"))


# the part of the catalogue
WIRING = get_part("framed_art_wiring")


def test_the_wiring_part_has_two_outputs_named_by_the_seeds_and_the_non_default_options(tmp_path):
    p = WIRING.normalise({"seed": 4, "paving_seed": 5, "map_seed": 6})
    assert WIRING.output_names(p) == ("Framed Art 300x200 seed 4-5-6 wiring.svg", "Framed Art 300x200 seed 4-5-6 ledmap.json")
    q = WIRING.normalise({"seed": 4, "paving_seed": 5, "map_seed": 6, "wire_inject": 20, "wire_cell": 7.5})
    assert WIRING.output_names(q)[0] == "Framed Art 300x200 seed 4-5-6 inject 20 cell 7.5 wiring.svg"
    assert not WIRING.cached and WIRING.params == get_part("framed_art_front").params


def test_the_command_line_has_the_options_and_no_colors(tmp_path):
    p = WIRING.normalise({"wire_inject": 12, "wire_cell": 3, "frame_color": "dark wood"})
    args = WIRING.invocation(p, tmp_path).args
    assert args[args.index("--inject") + 1] == "12" and args[args.index("--cell") + 1] == "3"
    assert args[args.index("--out") + 1].endswith("wiring.svg") and args[args.index("--map-out") + 1].endswith("ledmap.json")
    assert not [a for a in args if a.startswith(("--paint", "--frame-color"))]


@pytest.mark.parametrize("name, value", [("wire_inject", 1), ("wire_inject", 501), ("wire_cell", -1), ("wire_cell", 101)])
def test_the_wiring_values_are_checked_by_the_form(name, value):
    from core.params import ParamError
    with pytest.raises(ParamError):
        WIRING.normalise({name: value})


def test_the_catalogue_command_line_runs_the_real_script(tmp_path):
    inv = WIRING.invocation(WIRING.normalise({"wire_inject": 8}), tmp_path)
    r = subprocess.run([sys.executable, str(ROOT / "generators" / inv.script), *inv.args], capture_output=True, text=True, cwd=tmp_path)
    assert r.returncode == 0 and r.stdout.strip().splitlines()[-1] == "OK", r.stdout + r.stderr
    assert all((tmp_path / n).is_file() for n in inv.outputs)
