import xml.etree.ElementTree as ET

import pytest

from core import elements
from core.frame_rules import CROSS_MM, FrameError, front_view, plan_frame, svg_text

DEFAULTS = dict(width=300, height=200, border=18, depth=50, backing=6, groove=6, rear_space=15)


def frame(**changes):
    return plan_frame(**{**DEFAULTS, **changes})


def test_the_default_sizes():
    f = frame()
    assert (f.opening_w, f.opening_h) == (264, 164)
    assert (f.backing_w, f.backing_h) == (275, 175)
    assert (f.front_space, f.backing_y, f.rear_space) == (29, 29, 15)


def test_no_space_behind_is_allowed():
    f = frame(rear_space=0)
    assert f.backing_y == 44 and f.front_space == 44


@pytest.mark.parametrize("changes, param", [
    ({"border": 100}, "border"),                    # twice the border is the height
    ({"width": 50, "border": 30}, "border"),        # no opening in the width
    ({"groove": 18}, "groove"),                     # as deep as the side is thick
    ({"groove": 0.5}, "groove"),                    # not larger than the play
    ({"rear_space": 44}, "rear_space"),             # 44 + 6 leaves nothing in front
    ({"width": 0}, "width"),
    ({"backing": -1}, "backing"),
    ({"rear_space": -1}, "rear_space"),
])
def test_impossible_frames_name_the_field(changes, param):
    with pytest.raises(FrameError) as e:
        frame(**changes)
    assert e.value.param == param


def test_the_front_view_shapes():
    shapes = front_view(frame())
    assert [s.kind for s in shapes] == ["frame", "backing", "mitre", "mitre", "mitre", "mitre", "groove", "edge"]
    by = {s.kind: s for s in shapes}
    assert by["frame"].points == ((0, 0), (300, 0), (300, 200), (0, 200))
    assert by["backing"].points == ((18, 18), (282, 18), (282, 182), (18, 182))
    assert by["groove"].points == ((12, 12), (288, 12), (288, 188), (12, 188))
    assert by["edge"].points == ((12.5, 12.5), (287.5, 12.5), (287.5, 187.5), (12.5, 187.5))
    assert [s.points for s in shapes if s.kind == "mitre"] == [
        ((0, 0), (18, 18)), ((300, 0), (282, 18)), ((300, 200), (282, 182)), ((0, 200), (18, 182))]
    assert [s.kind for s in shapes if s.dashed] == ["groove", "edge"]


def test_the_svg_is_the_inside_of_the_frame_at_true_size_in_black_and_white():
    root = ET.fromstring(svg_text(frame()))
    assert (root.get("width"), root.get("height"), root.get("viewBox")) == ("266mm", "166mm", "17 17 266 166")
    ns = "{http://www.w3.org/2000/svg}"
    (outline,) = list(root)                              # no sides, mitres or hidden lines
    assert outline.tag == ns + "polygon" and outline.get("points") == "18,18 282,18 282,182 18,182"
    assert (outline.get("fill"), outline.get("stroke")) == ("#FFFFFF", "#000000")


def test_the_svg_has_a_drill_cross_of_4_mm_at_each_place():
    ns = "{http://www.w3.org/2000/svg}"
    root = ET.fromstring(svg_text(frame(), crosses=((100, 50), (200.5, 120))))
    lines = [tuple(float(e.get(k)) for k in ("x1", "y1", "x2", "y2")) for e in root.findall(ns + "line")]
    assert lines == [(98, 50, 102, 50), (100, 48, 100, 52), (198.5, 120, 202.5, 120), (200.5, 118, 200.5, 122)]
    assert {(e.get("stroke"), e.get("stroke-width")) for e in root.findall(ns + "line")} == {("#000000", "0.3")}
    assert not ET.fromstring(svg_text(frame())).findall(ns + "line")
    assert CROSS_MM == elements.CROSS_MM


def test_a_contour_is_drawn_over_the_backing_under_the_hidden_lines():
    beziers = (((100, 100), (110, 90), (120, 90), (130, 100)), ((130, 100), (120, 110), (110, 110), (100, 100)))
    shapes = front_view(frame(), beziers)
    assert [s.kind for s in shapes][-3:] == ["contour", "groove", "edge"]
    assert shapes[-3].points == ((100, 100), (110, 90), (120, 90), (130, 100), (120, 110), (110, 110), (100, 100))
    root = ET.fromstring(svg_text(frame(), beziers))
    assert root.find("{http://www.w3.org/2000/svg}path").get("stroke") == "#000000"


@pytest.mark.parametrize("name", sorted(DEFAULTS))
def test_a_size_that_is_not_finite_is_refused(name):
    with pytest.raises(FrameError) as e:
        frame(**{name: float("inf")})
    assert e.value.param == name
