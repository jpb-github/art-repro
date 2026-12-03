import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from core.catalogue import contour_of, frame_of, get_part, height_map_of, paving_of
from core.frame_rules import svg_text
from core.params import ParamError

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "generators" / "FramedArt" / "skills" / "framed-art-generator" / "scripts"
FRONT = get_part("framed_art_front")
MODEL = get_part("framed_art_model")


def run(script, args, cwd):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *args], capture_output=True, text=True, cwd=cwd)


@pytest.mark.parametrize("copy, source", [("f01_rules.py", "frame_rules.py"), ("f02_contour.py", "frame_contour.py"),
                                          ("f03_paving.py", "frame_paving.py")])
def test_the_modules_of_the_generator_are_exact_copies_of_the_core(copy, source):
    assert (SCRIPTS / copy).read_bytes() == (ROOT / "core" / source).read_bytes()


def test_both_parts_share_the_parameters_and_their_defaults():
    assert FRONT.params == MODEL.params and FRONT.tab == MODEL.tab == "framed_art"
    p = FRONT.normalise({})
    assert p == {"width": "300mm", "height": "200mm", "border": "18mm", "depth": "50mm", "backing": "6mm", "groove": "6mm",
                 "rear_space": "15mm", "segments": 8, "coverage": 50, "randomness": 40, "seed": 0, "cells": 25, "cell_segments": 6,
                 "cell_randomness": 40, "cell_outline": "smooth", "fit": -1.0, "rotation": 15, "paving_seed": 0,
                 "map_style": "curved cuts", "map_order": "neighbours close", "height_min": 5.0, "height_max": 25.0,
                 "height_steps": 3, "map_regions": 8, "map_smoothness": 30, "map_seed": 0}
    assert FRONT.output_names(p) == ("Framed Art front 300x200 seed 0-0.svg",)
    q = FRONT.normalise({"seed": "482913", "paving_seed": "77120"})
    assert FRONT.output_names(q) == ("Framed Art front 300x200 seed 482913-77120.svg",)
    assert MODEL.output_names(q) == ("Framed Art 300x200x50 seed 482913.step",)          # the model has no paving yet
    assert "--cells" in FRONT.invocation(q, Path("out")).args and "--cells" not in MODEL.invocation(q, Path("out")).args
    assert paving_of(p).asked == 25 and paving_of(p).cells
    assert len(contour_of(p).points) == 8
    assert (frame_of(p).backing_w, frame_of(p).backing_h) == (275, 175)


def test_equal_requests_share_one_canonical_form():
    assert FRONT.normalise({"width": "30cm", "rear_space": "1.5cm"}) == FRONT.normalise({"width": "300"})


@pytest.mark.parametrize("raw, param", [({"border": "100"}, "border"), ({"groove": "20"}, "groove"),
                                        ({"rear_space": "44"}, "rear_space"), ({"width": "10"}, "width"),
                                        ({"segments": "4"}, "segments"), ({"coverage": "80"}, "coverage"),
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
    assert text == svg_text(frame_of(p), contour_of(p).beziers, tuple(c.pieces for c in cells))
    paths = [e.get("d") for e in ET.fromstring(text).findall("{http://www.w3.org/2000/svg}path")]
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


def test_the_height_map_is_on_screen_only():
    plain = FRONT.normalise({})
    changed = FRONT.normalise({"map_style": "Radial", "map_order": "Ordered", "height_max": "40", "height_steps": "1",
                               "map_regions": "5", "map_smoothness": "0", "map_seed": "9"})
    for part in (FRONT, MODEL):
        a, b = part.invocation(plain, Path("out")), part.invocation(changed, Path("out"))
        assert a.args == b.args and a.outputs == b.outputs
    m = height_map_of(changed)
    assert m.levels == (5, 22.5, 40) and m.regions == 5 and m == height_map_of(changed)
