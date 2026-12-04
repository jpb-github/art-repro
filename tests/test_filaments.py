"""The filament library of the framed art colors: reading it, and what vividness a color has."""
from collections import Counter
from pathlib import Path

import pytest

from core import colors

SAMPLE = Path(__file__).resolve().parent.parent / "app" / "assets" / "filaments.csv"


def test_a_library_is_read_with_or_without_a_heading_a_byte_order_mark_comments_and_quotes():
    text = '﻿name,color,finish\n# my filaments\n\nCoral,#ff7f50,Matte\n"Grey, light", #C0C0C0 ,silk\n'
    filaments, problems = colors.parse_library(text)
    assert problems == []
    assert filaments == (colors.Filament("Coral", "#FF7F50", "matte"), colors.Filament("Grey, light", "#C0C0C0", "silk"))


def test_a_line_that_cannot_be_read_is_skipped_and_named():
    text = "A,#112233,matte\nB,red,matte\nC,#112233,glossy\nD,#112233\n,#112233,matte\nA,#445566,silk\nE,#778899,normal,\n"
    filaments, problems = colors.parse_library(text)
    assert [f.name for f in filaments] == ["A", "E"]
    assert [p.split(":")[0] for p in problems] == ["line 2", "line 3", "line 4", "line 5", "line 6"]


def test_the_users_file_replaces_the_sample(tmp_path):
    mine = tmp_path / "filaments.csv"
    mine.write_text("Mine,#102030,matte\nbroken\n", encoding="utf-8")
    library = colors.load_library(SAMPLE, mine)
    assert library.user and [f.name for f in library.filaments] == ["Mine"] and len(library.problems) == 1


@pytest.mark.parametrize("content", [None, b"", b"name,color,finish\n", b"\xff\xfe\x00garbage"])
def test_without_a_usable_file_of_the_user_the_sample_is_used(tmp_path, content):
    mine = tmp_path / "filaments.csv"
    if content is not None:
        mine.write_bytes(content)
    library = colors.load_library(SAMPLE, mine)
    assert not library.user and len(library.filaments) >= 140
    assert bool(library.problems) == (content is not None)


def test_a_file_saved_by_a_spreadsheet_in_the_windows_code_page_is_read(tmp_path):
    mine = tmp_path / "filaments.csv"
    mine.write_bytes("Café,#6F4E37,matte\n".encode("cp1252"))
    library = colors.load_library(SAMPLE, mine)
    assert library.user and library.filaments[0].name == "Café" and not library.problems


def test_the_sample_is_a_clean_large_list_of_all_finishes():
    filaments, problems = colors.parse_library(SAMPLE.read_text(encoding="utf-8"))
    count = Counter(f.finish for f in filaments)
    assert problems == [] and len(filaments) >= 140
    assert count["matte"] >= 50 and count["normal"] >= 40 and count["silk"] >= 22 and count["metallic"] >= 18
    assert len({f.color for f in filaments}) == len(filaments)


@pytest.mark.parametrize("color, kind", [("#F4C2C2", "pastel"), ("#E4572E", "vivid"), ("#8A9A86", "muted"), ("#1F3A5F", "deep"),
                                         ("#A0663A", "earthy"), ("#A8D8EA", "pastel"), ("#006D5B", "deep"), ("#FFD200", "vivid")])
def test_vividness_is_worked_out_from_the_color(color, kind):
    assert kind in colors.vividness(color)


def test_every_color_has_a_vividness_and_white_grey_and_black_go_with_all():
    filaments, _ = colors.parse_library(SAMPLE.read_text(encoding="utf-8"))
    for f in filaments:
        assert colors.is_neutral(f.color) or colors.vividness(f.color), f
    for neutral in ("#FFFFFF", "#000000", "#808080", "#F2F0EB"):
        assert colors.is_neutral(neutral)
        assert all(colors.suits(colors.Filament("n", neutral, "matte"), v) for v in colors.VIVIDNESS)
    red = colors.Filament("r", "#E0201B", "matte")
    assert colors.suits(red, "any") and colors.suits(red, "vivid") and not colors.suits(red, "pastel")
