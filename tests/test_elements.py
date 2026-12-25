import math

import pytest

from core.elements import CROSS_MM, number_elements, numbers_of, give_heights, text_size
from core.frame_contour import plan_contour
from core.frame_paving import Cell, flatten, plan_paving
from core.height_map import HeightMap, plan_height_map
from core.wiring import led_place


def contour(**changes):
    return plan_contour(**{**dict(width=300, height=200, opening_w=264, opening_h=164, segments=8, coverage=50, randomness=40,
                                  seed=1), **changes})


def paving(c, **changes):
    return plan_paving(contour_beziers=c.beziers, contour_area=c.area, opening=(18, 18, 282, 182),
                       **{**dict(cells=25, segments=6, randomness=40, outline="smooth", fit=-1, rotation=15, seed=1), **changes})


def height_map(c, **changes):
    return plan_height_map(contour_beziers=c.beziers, **{**dict(style="curved cuts", order="random", height_min=5, height_max=25,
                                                                steps=3, regions=8, smoothness=30, seed=1), **changes})


def square(x, y, side):
    p = ((x, y), (x + side, y), (x + side, y + side), (x, y + side))
    return Cell(tuple(zip(p, p[1:] + p[:1])), side * side, 0)


def inside(point, poly):
    x, y = point
    hit = False
    for (ax, ay), (bx, by) in zip(poly, poly[1:] + poly[:1]):
        if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
            hit = not hit
    return hit


def to_edges(point, poly):
    out = math.inf
    for a, b in zip(poly, poly[1:] + poly[:1]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        t = max(0.0, min(1.0, ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / (dx * dx + dy * dy or 1)))
        out = min(out, math.hypot(point[0] - a[0] - t * dx, point[1] - a[1] - t * dy))
    return out


def test_numbers_run_from_top_left_to_bottom_right_row_by_row():
    # three rows of squares given in a jumble, the centres of a row a little uneven
    places = [(40, 1), (0, 0), (20, 2), (21, 20), (1, 22), (41, 19), (0, 40), (40, 41)]
    elements = number_elements([square(x, y, 10) for x, y in places])
    assert [e.number for e in elements] == list(range(1, 9))
    assert [e.pieces[0][0] for e in elements] == [(0, 0), (20, 2), (40, 1), (1, 22), (21, 20), (41, 19), (0, 40), (40, 41)]


def test_no_cell_gives_no_element():
    assert number_elements([]) == ()


@pytest.mark.parametrize("changes", [dict(), dict(cells=4, randomness=100), dict(cells=200, randomness=100),
                                     dict(fit=0, randomness=100, segments=5, cells=12),
                                     dict(fit=-1, outline="geometric", randomness=100, segments=16)])
def test_every_number_is_inside_its_element_with_room_around_it(changes):
    c = contour(randomness=90, seed=4)
    r = paving(c, **changes)
    elements = number_elements(r.cells)
    assert len(elements) == len(r.cells) and {e.pieces for e in elements} == {x.pieces for x in r.cells}
    for e in elements:
        poly = flatten(e.pieces, 24)
        assert inside(e.label, poly)
        assert 0 < e.room <= to_edges(e.label, poly) + 0.05
        side = math.sqrt(e.area)
        assert e.room > 0.12 * side                       # well inside, not against an edge


def test_the_height_is_the_average_of_the_map_over_the_element():
    c = contour()
    m = height_map(c)
    elements = give_heights(number_elements(paving(c).cells), m)
    for e in elements:
        poly = flatten(e.pieces, 24)
        xs, ys = zip(*poly)
        n, values = 120, []
        for i in range(n):
            for j in range(n):
                p = (min(xs) + (i + 0.5) * (max(xs) - min(xs)) / n, min(ys) + (j + 0.5) * (max(ys) - min(ys)) / n)
                if inside(p, poly) and m.height_at(*p) is not None:
                    values.append(m.height_at(*p))
        assert e.height == pytest.approx(sum(values) / len(values), abs=0.3)
    assert all(5 <= e.height <= 25 for e in elements)
    assert sum(1 for e in elements if min(abs(e.height - v) for v in m.levels) > 0.2) > 3      # not rounded to a level


def test_the_part_outside_the_contour_takes_no_part():
    c = contour()
    m = height_map(c, height_min=20, height_max=20)
    r = paving(c)                                       # some cells stick out of the contour
    elements = give_heights(number_elements(r.cells), m)
    assert [e.height for e in elements] == pytest.approx([20] * len(r.cells))


def test_an_element_with_no_point_of_the_grid_takes_the_nearest_height():
    m = HeightMap(0, 0, 10, 3, 1, (4.0, None, 8.0), (4, 8), 2, (0, 1), frozenset())
    tiny = number_elements([square(21, 1, 0.5), square(1, 1, 0.5), square(13, 1, 0.5)])
    assert sorted(e.height for e in give_heights(tiny, m)) == [4.0, 4.0, 8.0]


def test_a_new_map_changes_the_heights_only():
    c = contour()
    elements = number_elements(paving(c).cells)
    a, b = give_heights(elements, height_map(c, seed=1)), give_heights(elements, height_map(c, seed=2))
    assert [(e.number, e.label) for e in a] == [(e.number, e.label) for e in b]
    assert [e.height for e in a] != [e.height for e in b] and all(e.height is None for e in elements)


def box_of(text, place, size):
    """(x0, y0, x1, y1) of a number on the drawing: a character 0.6 of the font wide, 0.72 high."""
    w, h = 0.6 * len(str(text)) * size, 0.72 * size
    return place[0] - w / 2, place[1] - h / 2, place[0] + w / 2, place[1] + h / 2


def touches(box, cross):
    half = CROSS_MM / 2
    return (box[0] < cross[0] + half and box[2] > cross[0] - half
            and box[1] < cross[1] + half and box[3] > cross[1] - half)


@pytest.mark.parametrize("letters", [(), ("C",)])
def test_a_number_on_its_cross_goes_just_below_it(letters):
    (e,) = number_elements([square(0, 0, 20)])
    ((text, place, size),) = numbers_of((e,), letters=letters, crosses=((10, 10),))
    assert text == ("1 C" if letters else 1)
    box = box_of(text, place, size)
    assert place[0] == pytest.approx(10) and box[1] == pytest.approx(10 + 2 + 0.5)
    assert 2 <= size <= 8 and box[0] >= -1e-6 and box[2] <= 20 + 1e-6 and box[3] <= 20 + 1e-6


def test_a_number_clear_of_its_cross_stays_where_it_was():
    elements = number_elements([square(0, 0, 40)])
    assert numbers_of(elements, crosses=((36, 36),)) == numbers_of(elements)


def test_a_number_in_a_very_small_element_is_2_mm():
    (e,) = number_elements([square(0, 0, 4)])
    ((_, place, size),) = numbers_of((e,), crosses=((2, 2),))
    assert size == 2 and place == pytest.approx((2, 2 + 2 + 0.5 + 0.36 * 2))


@pytest.mark.parametrize("changes", [dict(), dict(cells=200, randomness=100), dict(fit=0, randomness=100, segments=5, cells=12)])
def test_no_number_touches_its_cross(changes):
    elements = number_elements(paving(contour(randomness=90, seed=4), **changes).cells)
    crosses = tuple(led_place(e) for e in elements)
    numbers = numbers_of(elements, letters=("C",) * len(elements), crosses=crosses)
    assert not [n for n, c in zip(numbers, crosses) if touches(box_of(*n), c)]


@pytest.mark.parametrize("number, room", [(1, 3.0), (25, 3.0), (200, 3.0), (7, 0.4)])
def test_the_text_of_a_number_fits_in_its_room(number, room):
    size = text_size(number, room, 8)
    digits = len(str(number))
    assert math.hypot(0.3 * size * digits, 0.36 * size) <= room * 1.001 and 0 < size <= 8
    assert text_size(number, 100, 8) == 8
