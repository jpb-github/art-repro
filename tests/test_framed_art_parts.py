import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from core.catalogue import contour_of, frame_of, get_part
from core.frame_rules import svg_text
from core.params import ParamError

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "generators" / "FramedArt" / "skills" / "framed-art-generator" / "scripts"
FRONT = get_part("framed_art_front")
MODEL = get_part("framed_art_model")


def run(script, args, cwd):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *args], capture_output=True, text=True, cwd=cwd)


@pytest.mark.parametrize("copy, source", [("f01_rules.py", "frame_rules.py"), ("f02_contour.py", "frame_contour.py")])
def test_the_modules_of_the_generator_are_exact_copies_of_the_core(copy, source):
    assert (SCRIPTS / copy).read_bytes() == (ROOT / "core" / source).read_bytes()


def test_both_parts_share_the_parameters_and_their_defaults():
    assert FRONT.params == MODEL.params and FRONT.tab == MODEL.tab == "framed_art"
    p = FRONT.normalise({})
    assert p == {"width": "300mm", "height": "200mm", "border": "18mm", "depth": "50mm", "backing": "6mm", "groove": "6mm",
                 "rear_space": "15mm", "segments": 8, "coverage": 50, "randomness": 40, "seed": 0}
    assert FRONT.output_names(p) == ("Framed Art front 300x200 seed 0.svg",)
    assert MODEL.output_names(FRONT.normalise({"seed": "482913"})) == ("Framed Art 300x200x50 seed 482913.step",)
    assert len(contour_of(p).points) == 8
    assert (frame_of(p).backing_w, frame_of(p).backing_h) == (275, 175)


def test_equal_requests_share_one_canonical_form():
    assert FRONT.normalise({"width": "30cm", "rear_space": "1.5cm"}) == FRONT.normalise({"width": "300"})


@pytest.mark.parametrize("raw, param", [({"border": "100"}, "border"), ({"groove": "20"}, "groove"),
                                        ({"rear_space": "44"}, "rear_space"), ({"width": "10"}, "width"),
                                        ({"segments": "4"}, "segments"), ({"coverage": "80"}, "coverage"),
                                        ({"randomness": "101"}, "randomness"), ({"seed": "abc"}, "seed"),
                                        ({"seed": "1000000"}, "seed"), ({"width": "50", "border": "23"}, "border")])
def test_invalid_requests_are_param_errors(raw, param):
    for part in (FRONT, MODEL):
        with pytest.raises(ParamError) as e:
            part.normalise(raw)
        assert e.value.param == param


def test_the_command_line_writes_the_svg(tmp_path):
    p = FRONT.normalise({"seed": "77", "segments": "6", "randomness": "90"})
    inv = FRONT.invocation(p, tmp_path)
    r = run("build_front_view.py", inv.args, tmp_path)
    assert r.returncode == 0 and r.stdout.strip().splitlines()[-1] == "OK", r.stdout + r.stderr
    text = (tmp_path / inv.outputs[0]).read_text(encoding="utf-8")
    assert text == svg_text(frame_of(p), contour_of(p).beziers)
    path = ET.fromstring(text).find("{http://www.w3.org/2000/svg}path").get("d")
    assert path.startswith("M ") and path.count(" C ") == 6 and path.endswith(" Z")
    assert "%.4f,%.4f" % contour_of(p).beziers[0][0] in path


def test_a_failed_request_is_reported_and_writes_nothing(tmp_path):
    inv = FRONT.invocation(FRONT.normalise({}), tmp_path)
    args = list(inv.args)
    args[args.index("--groove") + 1] = "30"
    r = run("build_front_view.py", args, tmp_path)
    assert r.returncode == 1 and r.stdout.strip().splitlines()[-1].startswith("FAILED: groove")
    assert not list(tmp_path.glob("*.svg*"))
