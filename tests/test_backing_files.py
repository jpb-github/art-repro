"""The backing and frame colors in the settings, the command lines and the files of the framed art; the generators run for real."""
import csv
import sys
import xml.etree.ElementTree as ET

import pytest

from core import colors, frame_rules
from core.catalogue import elements_of, paint_of
from test_color_files import BASE, FRONT, MODEL, ON, SCRIPTS, SWATCH, run

DARK = {"backing_color": "contrast dark", "frame_color": "dark wood"}
SVG = "{http://www.w3.org/2000/svg}"


def backing(choice):
    return colors.backing_of(SWATCH, choice)


def rows(path):
    return list(csv.reader(path.read_text(encoding="utf-8-sig").splitlines()))[1:]


def shapes(path):
    """The polygons and polylines of the front view in drawing order (frame, backing, 4 mitres, ..., groove, edge) and the cells."""
    root = ET.fromstring(path.read_text(encoding="utf-8"))
    lines = [e for e in root if e.tag in (SVG + "polygon", SVG + "polyline")]
    paths = root.findall(SVG + "path")
    return lines, paths[:-1], paths[-1]


def test_the_defaults_and_when_they_apply():
    p = MODEL.normalise({})
    assert (p["frame_color"], p["backing_color"]) == ("light wood", "white")
    off = MODEL.normalise({"frame_color": "black", "backing_color": "black"})
    assert (off["frame_color"], off["backing_color"]) == ("black", "white")
    assert MODEL.normalise({**ON, "backing_color": "Harmony Dark"})["backing_color"] == "harmony dark"


@pytest.mark.parametrize("part", [FRONT, MODEL])
def test_light_wood_changes_nothing_and_another_frame_needs_no_swatch(part, tmp_path):
    plain = part.invocation(part.normalise(BASE), tmp_path)
    assert part.invocation(part.normalise({**BASE, "frame_color": "light wood"}), tmp_path) == plain
    assert not any(a.startswith("--frame-color") for a in plain.args)
    black = part.invocation(part.normalise({**BASE, "frame_color": "black"}), tmp_path)
    assert len(black.outputs) == 1 and black.outputs[0].rsplit(".", 1)[0] == plain.outputs[0].rsplit(".", 1)[0] + " Black frame"


@pytest.mark.parametrize("choice", colors.BACKINGS)
def test_the_paint_and_the_names_carry_the_backing(choice, tmp_path):
    p = FRONT.normalise({**ON, "backing_color": choice, "frame_color": "white"})
    paint = paint_of(p)
    assert (paint["backing"], paint["backing_name"]) == (backing(choice).color, backing(choice).name)
    stem = FRONT.invocation(p, tmp_path).outputs[0].rsplit(".", 1)[0]
    assert stem.endswith(" in Lagoon-8 on %s White frame" % backing(choice).name)


def test_dark_surfaces_get_pale_lines():
    plain = frame_rules.front_styles()
    assert plain == frame_rules.front_styles("light wood", "") and plain["frame"][0] == "#CFA877"
    white = frame_rules.front_styles("white", "#FFFFFF")
    assert white["mitre"] == plain["mitre"] and white["cell"] == plain["cell"] and white["contour"] == plain["contour"]
    for dark in ("black", "dark wood"):
        got = frame_rules.front_styles(dark)
        assert got["frame"][0] == frame_rules.FRAME_COLORS[dark] and got["backing"] == plain["backing"]
        assert {got[k][1] for k in ("mitre", "groove", "edge")} == {frame_rules.PALE_INK} and got["cell"] == plain["cell"]
    black = frame_rules.front_styles("light wood", "#000000")
    assert black["cell"][1] == black["curved_cell"][1] == frame_rules.PALE_INK and black["contour"] == plain["contour"]
    red = frame_rules.front_styles("light wood", "#A04038")
    assert red["contour"][1] == frame_rules.PALE_INK
    assert frame_rules.front_styles("light wood", "#E0897E")["contour"][1] == frame_rules.INK


def test_the_svg_has_both_colors_and_the_list_says_them(tmp_path):
    p = FRONT.normalise({**ON, **DARK})
    svg, beside = run(FRONT, p, tmp_path)
    lines, cells, _ = shapes(svg)
    assert lines[0].get("fill") == "#6B4A2F" and lines[1].get("fill") == backing("contrast dark").color
    assert {e.get("stroke") for e in lines[2:6] + lines[-2:]} == {frame_rules.PALE_INK}
    assert cells and {c.get("stroke") for c in cells} == {frame_rules.PALE_INK}
    listed = rows(beside)
    assert len(listed) == len(elements_of(p)) + 2
    assert listed[-2] == ["backing", "Contrast dark paint", backing("contrast dark").color, "paint"]
    assert listed[-1] == ["frame", "Dark wood", "#6B4A2F", "frame"]


def test_with_colors_off_only_the_frame_changes(tmp_path):
    (svg,) = run(FRONT, FRONT.normalise({**BASE, "frame_color": "white"}), tmp_path)
    lines, _, _ = shapes(svg)
    assert (lines[0].get("fill"), lines[1].get("fill")) == ("#FFFFFF", "#DDC598")
    assert not list(tmp_path.glob("*.csv"))


def test_light_wood_has_no_line_in_the_list(tmp_path):
    _, beside = run(FRONT, FRONT.normalise(ON), tmp_path)
    assert rows(beside)[-1] == ["backing", "White paint", "#FFFFFF", "paint"] and rows(beside)[-2][0].isdigit()


def test_a_paving_without_cells_still_gets_its_backing_and_list(tmp_path):
    p = FRONT.normalise({**ON, "seed": "1", "paving_seed": "1", "coverage": "10", "cells": "4", "fit": "20",
                         "width": "50", "height": "3000", "border": "20"})
    assert elements_of(p) == ()
    svg, beside = run(FRONT, p, tmp_path)
    assert shapes(svg)[0][1].get("fill") == "#FFFFFF" and rows(beside) == [["backing", "White paint", "#FFFFFF", "paint"]]


@pytest.mark.parametrize("fields", [{**ON, **DARK}, {**BASE, "frame_color": "black"}])
def test_the_step_sides_and_backing_have_their_colors(fields, tmp_path, monkeypatch):
    cq = pytest.importorskip("cadquery")
    monkeypatch.syspath_prepend(str(SCRIPTS))
    import build_model

    p = MODEL.normalise(fields)
    step = run(MODEL, p, tmp_path)[0]
    found = {name: item.color.toTuple() for name, item in cq.Assembly.importStep(str(step)).traverse() if item.shapes}
    frame = build_model.color_of(frame_rules.FRAME_COLORS[p["frame_color"]]).toTuple()
    for side in ("Side top", "Side bottom", "Side left", "Side right"):
        assert found[side] == pytest.approx(frame, abs=0.005), side
    want = (build_model.color_of(backing("contrast dark").color) if p["colors"] == "on"
            else cq.Color(*build_model.BACKING_COLOR)).toTuple()
    assert found["Backing"] == pytest.approx(want, abs=0.005)
