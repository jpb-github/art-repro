import subprocess
import sys
from pathlib import Path

import pytest

from core.catalogue import frame_of, get_part
from core.frame_rules import svg_text
from core.params import ParamError

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "generators" / "FramedArt" / "skills" / "framed-art-generator" / "scripts"
FRONT = get_part("framed_art_front")
MODEL = get_part("framed_art_model")


def run(script, args, cwd):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *args], capture_output=True, text=True, cwd=cwd)


def test_the_rules_of_the_generator_are_an_exact_copy_of_the_core():
    assert (SCRIPTS / "f01_rules.py").read_bytes() == (ROOT / "core" / "frame_rules.py").read_bytes()


def test_both_parts_share_the_parameters_and_their_defaults():
    assert FRONT.params == MODEL.params and FRONT.tab == MODEL.tab == "framed_art"
    p = FRONT.normalise({})
    assert p == {"width": "300mm", "height": "200mm", "border": "18mm", "depth": "50mm", "backing": "6mm", "groove": "6mm",
                 "rear_space": "15mm"}
    assert FRONT.output_names(p) == ("Framed Art front 300x200.svg",)
    assert MODEL.output_names(p) == ("Framed Art 300x200x50.step",)
    assert (frame_of(p).backing_w, frame_of(p).backing_h) == (275, 175)


def test_equal_requests_share_one_canonical_form():
    assert FRONT.normalise({"width": "30cm", "rear_space": "1.5cm"}) == FRONT.normalise({"width": "300"})


@pytest.mark.parametrize("raw, param", [({"border": "100"}, "border"), ({"groove": "20"}, "groove"),
                                        ({"rear_space": "44"}, "rear_space"), ({"width": "10"}, "width")])
def test_invalid_requests_are_param_errors(raw, param):
    for part in (FRONT, MODEL):
        with pytest.raises(ParamError) as e:
            part.normalise(raw)
        assert e.value.param == param


def test_the_command_line_writes_the_svg(tmp_path):
    p = FRONT.normalise({})
    inv = FRONT.invocation(p, tmp_path)
    r = run("build_front_view.py", inv.args, tmp_path)
    assert r.returncode == 0 and r.stdout.strip().splitlines()[-1] == "OK", r.stdout + r.stderr
    assert (tmp_path / inv.outputs[0]).read_text(encoding="utf-8") == svg_text(frame_of(p))


def test_a_failed_request_is_reported_and_writes_nothing(tmp_path):
    inv = FRONT.invocation(FRONT.normalise({}), tmp_path)
    args = list(inv.args)
    args[args.index("--groove") + 1] = "30"
    r = run("build_front_view.py", args, tmp_path)
    assert r.returncode == 1 and r.stdout.strip().splitlines()[-1].startswith("FAILED: groove")
    assert not list(tmp_path.glob("*.svg*"))
