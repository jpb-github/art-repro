import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from core.catalogue import contour_of, elements_of, frame_of, get_part, height_map_of, paving_of
from core.elements import number_elements, number_rows, numbers_of
from core.frame_rules import svg_text
from core.params import ParamError
from core.wiring import led_place, strand

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "generators" / "FramedArt" / "skills" / "framed-art-generator" / "scripts"
FRONT = get_part("framed_art_front")
MODEL = get_part("framed_art_model")


def run(script, args, cwd):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *args], capture_output=True, text=True, cwd=cwd)


@pytest.mark.parametrize("copy, source", [("f01_rules.py", "frame_rules.py"), ("f02_contour.py", "frame_contour.py"),
                                          ("f03_paving.py", "frame_paving.py"), ("f04_heights.py", "height_map.py"),
                                          ("f05_elements.py", "elements.py"),
                                          ("f12_colors.py", "colors.py")])
def test_the_modules_of_the_generator_are_exact_copies_of_the_core(copy, source):
    assert (SCRIPTS / copy).read_bytes() == (ROOT / "core" / source).read_bytes()


def test_both_parts_share_the_parameters_and_their_defaults():
    assert FRONT.params == MODEL.params and FRONT.tab == MODEL.tab == "framed_art"
    p = FRONT.normalise({})
    assert p == {"width": "300mm", "height": "200mm", "border": "18mm", "depth": "50mm", "backing": "6mm", "groove": "6mm",
                 "rear_space": "15mm", "full_coverage": "off", "segments": 8, "coverage": 50, "randomness": 40, "seed": 0, "cells": 25, "cell_segments": 6,
                 "cell_randomness": 40, "cell_outline": "smooth", "fit": -1.0, "rotation": 15, "paving_seed": 0, "paving_method": "rings", "spiral_growth": 100, "seed_count": 3, "band_stretch": 2.0, "band_wave": 50,
                 "map_style": "curved cuts", "map_order": "neighbours close", "height_min": 5.0, "height_max": 25.0,
                 "height_steps": 3, "map_regions": 8, "map_smoothness": 30, "map_seed": 0, "top_shape": "flat", "top_angle": 25.0,
                 "top_facets": 5, "top_cut_depth": 6.0, "top_bulge": 4.0, "top_edge_radius": 1.0, "top_border": 1.2, "top_depth": 15.0,
                 "top_border_edge": "flat", "top_bevel": 1.0, "top_follow": 100, "top_dish_depth": 7.0, "top_rim": 1.2,
                 "top_cup_size": 10.0, "top_wall": 1.2, "top_cup_depth": 12.0, "top_seed": 0, "curving": "off", "curve_amount": 30,
                 "curve_randomness": 50, "curve_seed": 0, "shaping": "off", "waist_level": 50, "waist_amount": 30,
                 "shape_top": 120, "shape_randomness": 30, "shape_seed": 0, "frame_color": "light wood", "colors": "off", "color_count": "4", "color_vividness": "any",
                 "color_finish": "matte", "swatch": "", "swatch_filaments": "", "backing_color": "white", "color_by": "color map",
                 "color_order": "light to dark", "color_style": "curved bands", "color_regions": 8, "color_seed": 0,
                 "print_method": "opaque", "printer": "bambu lab p1s", "bed_width": "300mm", "bed_depth": "300mm",
                 "print_skin": "1.2mm", "print_bottom": "2mm", "print_border": "5mm", "wire_inject": 50, "wire_cell": 0.0}
    assert FRONT.output_names(p) == ("Framed Art front 300x200 seed 0-0-0.svg",)
    q = FRONT.normalise({"seed": "482913", "paving_seed": "77120", "map_seed": "9"})
    assert FRONT.output_names(q) == ("Framed Art front 300x200 seed 482913-77120-9.svg",)
    assert MODEL.output_names(q) == ("Framed Art 300x200x50 seed 482913-77120-9-0.step",)
    a, b = FRONT.invocation(q, Path("out")).args, MODEL.invocation(q, Path("out")).args
    assert b[:len(a) - 2] == a[:-2] and all(o in a for o in ("--cells", "--paving-seed", "--map-style", "--height-max", "--map-seed"))
    assert paving_of(p).asked == 25 and paving_of(p).cells
    assert len(contour_of(p).points) == 8
    assert (frame_of(p).backing_w, frame_of(p).backing_h) == (275, 175)


def test_equal_requests_share_one_canonical_form():
    assert FRONT.normalise({"width": "30cm", "rear_space": "1.5cm"}) == FRONT.normalise({"width": "300"})


@pytest.mark.parametrize("raw, param", [({"border": "100"}, "border"), ({"groove": "20"}, "groove"),
                                        ({"rear_space": "44"}, "rear_space"), ({"width": "10"}, "width"),
                                        ({"segments": "4"}, "segments"), ({"coverage": "90"}, "coverage"),
                                        ({"randomness": "101"}, "randomness"), ({"seed": "abc"}, "seed"),
                                        ({"seed": "1000000"}, "seed"), ({"width": "50", "border": "23"}, "border"),
                                        ({"cells": "3"}, "cells"), ({"cells": "201"}, "cells"), ({"cell_segments": "2"}, "cell_segments"),
                                        ({"cell_randomness": "101"}, "cell_randomness"), ({"cell_outline": "round"}, "cell_outline"),
                                        ({"fit": "-0.5"}, "fit"), ({"fit": "-2"}, "fit"), ({"fit": "21"}, "fit"), ({"fit": "nan"}, "fit"),
                                        ({"rotation": "31"}, "rotation"), ({"paving_seed": "1000000"}, "paving_seed"),
                                        ({"map_style": "waves"}, "map_style"), ({"map_order": "down"}, "map_order"),
                                        ({"height_min": "-1"}, "height_min"), ({"height_max": "101"}, "height_max"),
                                        ({"height_max": "4"}, "height_max"), ({"height_steps": "21"}, "height_steps"),
                                        ({"map_regions": "1"}, "map_regions"), ({"map_smoothness": "101"}, "map_smoothness"),
                                        ({"map_seed": "1000000"}, "map_seed")])
def test_invalid_requests_are_param_errors(raw, param):
    for part in (FRONT, MODEL):
        with pytest.raises(ParamError) as e:
            part.normalise(raw)
        assert e.value.param == param


def test_the_command_line_writes_the_svg(tmp_path):
    p = FRONT.normalise({"seed": "77", "segments": "6", "randomness": "90", "paving_seed": "5", "cells": "12"})
    inv = FRONT.invocation(p, tmp_path)
    r = run("build_front_view.py", inv.args, tmp_path)
    assert r.returncode == 0 and r.stdout.strip().splitlines()[-1] == "OK", r.stdout + r.stderr
    text = (tmp_path / inv.outputs[0]).read_text(encoding="utf-8")
    cells = paving_of(p).cells
    elements = number_elements(cells)
    crosses = tuple(led_place(e) for e in elements)
    numbers = numbers_of(elements, crosses=crosses)
    assert text == svg_text(frame_of(p), contour_of(p).beziers, tuple(c.pieces for c in cells), numbers, crosses)
    root = ET.fromstring(text)
    written = root.findall("{http://www.w3.org/2000/svg}text")
    assert [t.text for t in written] == [str(i + 1) for i in range(len(cells))]
    for t, (_, (x, y), _) in zip(written, numbers):      # centred on the place of the number, small enough for its element
        size = float(t.get("font-size"))
        assert t.get("text-anchor") == "middle" and 0 < size <= 8
        assert float(t.get("x")) == pytest.approx(x, abs=1e-3)
        assert float(t.get("y")) - 0.36 * size == pytest.approx(y, abs=1e-3)
    across = [line for line in root.findall("{http://www.w3.org/2000/svg}line") if line.get("y1") == line.get("y2")]
    middles = sorted(((float(l.get("x1")) + float(l.get("x2"))) / 2, float(l.get("y1"))) for l in across)
    wired = sorted(led.place for led in strand(number_rows(cells)))             # the places of the wiring diagram
    assert len(middles) == len(wired)
    for middle, place in zip(middles, wired):
        assert middle == pytest.approx(place, abs=1e-3)
    paths = [e.get("d") for e in root.findall("{http://www.w3.org/2000/svg}path")]
    assert len(paths) == 1 + len(cells) and cells
    assert all(d.startswith("M ") and d.endswith(" Z") for d in paths)
    assert [d.count(" C ") for d in paths[:-1]] == [len(c.pieces) for c in cells]
    assert paths[-1].count(" C ") == 6 and "%.4f,%.4f" % contour_of(p).beziers[0][0] in paths[-1]


@pytest.mark.parametrize("fit", ["-1", "0", "1.5"])
def test_geometric_cells_are_straight_polygons_in_the_svg(tmp_path, fit):
    p = FRONT.normalise({"cell_outline": "Geometric", "fit": fit})
    inv = FRONT.invocation(p, tmp_path)
    r = run("build_front_view.py", inv.args, tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    text = (tmp_path / inv.outputs[0]).read_text(encoding="utf-8")
    cells = paving_of(p).cells
    paths = [e.get("d") for e in ET.fromstring(text).findall("{http://www.w3.org/2000/svg}path")]
    assert len(paths) == 1 + len(cells) and not any(" C " in d for d in paths[:-1])
    assert "%.4f,%.4f" % cells[0].pieces[0][0] in paths[0]


@pytest.mark.parametrize("option, value, param", [("--cells", "0", "cells"), ("--fit", "-0.5", "fit"), ("--fit", "nan", "fit"),
                                                  ("--cell-segments", "1", "cell_segments"), ("--rotation", "90", "rotation")])
def test_bad_paving_values_on_the_command_line_are_reported(tmp_path, option, value, param):
    args = list(FRONT.invocation(FRONT.normalise({}), tmp_path).args)
    args[args.index(option) + 1] = value
    r = run("build_front_view.py", args, tmp_path)
    assert r.returncode == 1 and r.stdout.strip().splitlines()[-1].startswith("FAILED: " + param), r.stdout + r.stderr
    assert not list(tmp_path.glob("*.svg*"))


def test_a_failed_request_is_reported_and_writes_nothing(tmp_path):
    inv = FRONT.invocation(FRONT.normalise({}), tmp_path)
    args = list(inv.args)
    args[args.index("--groove") + 1] = "30"
    r = run("build_front_view.py", args, tmp_path)
    assert r.returncode == 1 and r.stdout.strip().splitlines()[-1].startswith("FAILED: groove")
    assert not list(tmp_path.glob("*.svg*"))


def test_the_height_map_changes_the_heights_but_no_number_of_the_svg(tmp_path):
    plain = FRONT.normalise({})
    changed = FRONT.normalise({"map_style": "Radial", "map_order": "Ordered", "height_max": "40", "height_steps": "1",
                               "map_regions": "5", "map_smoothness": "0", "map_seed": "9"})
    m = height_map_of(changed)
    assert m.levels == (5, 22.5, 40) and m.regions == 5 and m == height_map_of(changed)
    a, b = elements_of(plain), elements_of(changed)
    assert [(e.number, e.label) for e in a] == [(e.number, e.label) for e in b]
    assert [e.height for e in a] != [e.height for e in b] and all(5 <= e.height <= 40 for e in b)
    texts = []
    for p in (plain, changed):
        inv = FRONT.invocation(p, tmp_path)
        assert run("build_front_view.py", inv.args, tmp_path).returncode == 0
        texts.append((tmp_path / inv.outputs[0]).read_text(encoding="utf-8"))
    assert texts[0] == texts[1] and "#626262" not in texts[0]          # no greys of the map in the drawing


@pytest.mark.parametrize("script, part", [("build_front_view.py", FRONT), ("build_model.py", MODEL)])
@pytest.mark.parametrize("option, value, param", [("--map-style", "waves", "map_style"), ("--height-max", "1", "height_max"),
                                                  ("--map-regions", "1", "map_regions")])
def test_bad_height_values_on_the_command_line_are_reported(tmp_path, script, part, option, value, param):
    args = list(part.invocation(part.normalise({}), tmp_path).args)
    args[args.index(option) + 1] = value
    r = run(script, args, tmp_path)
    assert r.returncode == 1 and r.stdout.strip().splitlines()[-1].startswith("FAILED: " + param), r.stdout + r.stderr
    assert not list(tmp_path.glob("Framed Art*"))
