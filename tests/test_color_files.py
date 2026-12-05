"""The colors in the settings, the command lines and the files of the framed art; the generators run for real."""
import csv
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from core import colors
from core.catalogue import contour_of, elements_of, get_part, paint_of
from core.params import ParamError

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "generators" / "FramedArt" / "skills" / "framed-art-generator" / "scripts"
FRONT = get_part("framed_art_front")
MODEL = get_part("framed_art_model")
SWATCH = (colors.Filament("Sample, light", "#F8C3A4", "silk"), colors.Filament('Mid "teal"', "#168C8C", "silk"),
          colors.Filament("-dark", "#1B2547", "silk"))
BASE = {"seed": "3", "paving_seed": "4", "map_seed": "5", "color_seed": "8", "cells": "12"}
ON = {**BASE, "colors": "on", "color_count": "3", "color_finish": "silk", "swatch": "Lagoon",
      "swatch_filaments": colors.encode_filaments(SWATCH)}


def run(part, params, folder):
    inv = part.invocation(params, folder)
    script = SCRIPTS / Path(part.script).name
    r = subprocess.run([sys.executable, str(script), *inv.args], capture_output=True, text=True, cwd=folder)
    assert r.returncode == 0 and r.stdout.strip().splitlines()[-1] == "OK", r.stdout + r.stderr
    return [folder / name for name in inv.outputs]


def expected(params):
    """element number -> filament"""
    elements = elements_of(params)
    found = colors.painted(paint_of(params), contour_of(params).beziers, elements)
    return {e.number: f for e, f in zip(elements, found)}


def listed(path):
    rows = list(csv.reader(path.read_text(encoding="utf-8-sig").splitlines()))
    assert rows[0] == ["element", "letter", "filament", "color", "finish"]
    return {int(n): colors.Filament(name, color, finish) for n, _, name, color, finish in rows[1:] if n.isdigit()}


def test_the_filaments_are_written_and_read_back():
    assert colors.decode_filaments(colors.encode_filaments(SWATCH)) == SWATCH
    assert colors.decode_filaments("") == ()
    for bad in ("x", "[[1,2,3]]", '[["a","red","matte"]]', '[["a","#112233"]]', "{}"):
        with pytest.raises(ValueError):
            colors.decode_filaments(bad)


def test_the_generator_has_an_exact_copy_of_the_colors():
    assert (SCRIPTS / "f12_colors.py").read_bytes() == (ROOT / "core" / "colors.py").read_bytes()


def test_the_defaults_and_when_the_settings_apply():
    p = MODEL.normalise({})
    assert (p["colors"], p["color_count"], p["color_vividness"], p["color_finish"], p["color_by"], p["color_order"],
            p["color_style"], p["color_regions"], p["swatch"], p["swatch_filaments"]) == (
        "off", "4", "any", "matte", "color map", "light to dark", "curved bands", 8, "", "")
    off = MODEL.normalise({"color_count": "2", "color_by": "height", "color_seed": "77", "swatch": "Moss"})
    assert off == p
    one = MODEL.normalise({"colors": "on", "color_count": "1", "color_by": "height"})
    assert one["color_by"] == "color map" and one["color_regions"] == 8
    height = MODEL.normalise({"colors": "on", "color_by": "height", "color_order": "dark to light", "color_regions": "99"})
    assert height["color_order"] == "dark to light" and height["color_regions"] == 8
    with pytest.raises(ParamError) as e:
        MODEL.normalise({"colors": "on", "color_regions": "99"})
    assert e.value.param == "color_regions"
    with pytest.raises(ParamError) as e:
        MODEL.normalise({"colors": "on", "swatch_filaments": "nonsense"})
    assert e.value.param == "swatch_filaments"


@pytest.mark.parametrize("part", [FRONT, MODEL])
def test_without_colors_or_without_a_swatch_nothing_changes(part, tmp_path):
    plain = part.normalise(BASE)
    empty = part.normalise({**BASE, "colors": "on"})
    for p in (empty,):
        assert part.invocation(p, tmp_path) == part.invocation(plain, tmp_path)
    assert paint_of(plain) is None and paint_of(empty) is None
    assert not any(a.startswith("--paint") for a in part.invocation(plain, tmp_path).args)


@pytest.mark.parametrize("part", [FRONT, MODEL])
def test_the_names_carry_the_swatch_and_a_list_comes_beside(part, tmp_path):
    main, beside = part.invocation(part.normalise(ON), tmp_path).outputs
    stem = main.rsplit(".", 1)[0]
    assert stem.endswith(" in Lagoon-8 on White") and beside == stem + " colors.csv"
    by_height = part.invocation(part.normalise({**ON, "color_by": "height", "swatch": 'a/b:c*"?. '}), tmp_path).outputs[0]
    assert by_height.rsplit(".", 1)[0].endswith(" in a b c on White")


@pytest.mark.parametrize("changes", [{}, {"color_by": "height", "color_order": "dark to light"},
                                     {"color_by": "curving", "curving": "on", "curve_seed": "6", "curve_randomness": "80"},
                                     {"color_count": "1", "swatch_filaments": colors.encode_filaments(SWATCH[1:2])}])
def test_the_svg_gives_every_number_the_letter_of_its_filament(tmp_path, changes):
    params = FRONT.normalise({**ON, **changes})
    svg, beside = run(FRONT, params, tmp_path)
    want = expected(params)
    assert listed(beside) == want
    swatch = colors.decode_filaments(params["swatch_filaments"])
    letters = {n: "ABCDEF"[swatch.index(f)] for n, f in want.items()}
    root = ET.fromstring(svg.read_text(encoding="utf-8"))
    texts = root.findall("{http://www.w3.org/2000/svg}text")
    assert sorted(t.text for t in texts) == sorted("%d %s" % item for item in letters.items())
    assert {e.get("fill") for e in root.iter()} <= {None, "none", "#FFFFFF", "#000000"}
    assert {e.get("stroke") for e in root.iter()} <= {None, "#000000"}
    rows = list(csv.reader(beside.read_text(encoding="utf-8-sig").splitlines()))[1:]
    assert all(row[1] == (letters[int(row[0])] if row[0].isdigit() else "") for row in rows)
    if "color_count" not in changes:
        assert len(set(letters.values())) >= (2 if changes.get("color_by") == "curving" else 3)


def test_the_numbers_are_readable_on_light_and_dark():
    assert colors.ink("#F4F4F0") == "#1F2A30" and colors.ink("#1B2547") == "#FFFFFF"


def test_the_step_elements_have_the_filament_colors(tmp_path):
    cq = pytest.importorskip("cadquery")
    params = MODEL.normalise({**ON, "color_by": "height", "curving": "on", "top_shape": "dish"})
    step, beside = run(MODEL, params, tmp_path)
    want = expected(params)
    assert listed(beside) == want and len({f.color for f in want.values()}) > 1
    text = "".join(step.read_text(errors="replace").splitlines())                # a STEP statement may be broken over lines
    written = {tuple(round(float(v) * 255) for v in found) for found in
               re.findall(r"COLOUR_RGB\('[^']*',\s*([\d.E+-]+),\s*([\d.E+-]+),\s*([\d.E+-]+)\s*\)", text)}
    for f in want.values():                                  # the file holds the color as a screen writes it
        rgb = tuple(int(f.color[i:i + 2], 16) for i in (1, 3, 5))
        assert any(max(abs(a - b) for a, b in zip(rgb, w)) <= 1 for w in written), (f, sorted(written))
    assembly = cq.Assembly.importStep(str(step))
    found = {name: item.color for name, item in assembly.traverse() if item.shapes and name.startswith("Element")}
    assert len(found) == len(want)
    by_color = {}
    for name, color in found.items():
        assert color is not None, name
        by_color.setdefault(want[int(name.split()[1])].color, set()).add(tuple(round(v, 3) for v in color.toTuple()))
    assert all(len(v) == 1 for v in by_color.values()) and len({next(iter(v)) for v in by_color.values()}) == len(by_color)
