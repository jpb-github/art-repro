"""Reading the filament workbook and matching a swatch against it."""
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

import pytest

from core import filament_match as fm
from core.colors import Filament, difference

ROOT = Path(__file__).resolve().parent.parent
SHIPPED = ROOT / "app" / "assets" / "filament_database.xlsx"
HEAD = ["Manufacturer", "Product family", "Colour name", "Finish", "HEX", "Availability status", "Product URL", "Source URL",
        "Colour value provenance"]
MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
RELS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def row(maker="Acme", line="PLA", name="Red", finish="standard", color="#C83030", status="Listed", url="https://a.example/p",
        source="https://s.example", provenance="Community database"):
    return [maker, line, name, finish, color, status, url, source, provenance]


def workbook(path: Path, rows, head=HEAD, sheet=fm.SHEET, shared=False, target="worksheets/sheet1.xml") -> Path:
    """A small workbook with one sheet, its texts inline or, as Excel saves them, shared."""
    strings: list = []

    def cell(ref, value):
        if value == "":
            return ""
        if not shared:
            return '<c r="%s" t="inlineStr"><is><t>%s</t></is></c>' % (ref, escape(value))
        strings.append(value)
        return '<c r="%s" t="s"><v>%d</v></c>' % (ref, len(strings) - 1)

    data = "".join('<row r="%d">%s</row>' % (n, "".join(cell("%s%d" % (chr(65 + i), n), v) for i, v in enumerate(values)))
                   for n, values in enumerate([head] + list(rows), 1))
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("xl/workbook.xml", '<workbook xmlns="%s" xmlns:r="%s"><sheets><sheet name="%s" sheetId="1" r:id="rId1"/>'
                   '</sheets></workbook>' % (MAIN, RELS, sheet))
        z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
                   'relationships"><Relationship Id="rId1" Type="x" Target="%s"/></Relationships>' % target)
        z.writestr("xl/worksheets/sheet1.xml", '<worksheet xmlns="%s"><sheetData>%s</sheetData></worksheet>' % (MAIN, data))
        if shared:      # the first text as runs with a phonetic guide, as some saves have it
            items = ["<si><t>%s</t></si>" % escape(s) for s in strings]
            items[0] = '<si><r><t>%s</t></r><r><t>%s</t></r><rPh sb="0" eb="1"><t>x</t></rPh></si>' % (strings[0][:3], strings[0][3:])
            z.writestr("xl/sharedStrings.xml", '<sst xmlns="%s">%s</sst>' % (MAIN, "".join(items)))
    return path


@pytest.mark.parametrize("shared,target", [(False, "/xl/worksheets/sheet1.xml"), (True, "worksheets/sheet1.xml")])
def test_both_ways_of_storing_text_are_read(tmp_path, shared, target):
    path = workbook(tmp_path / "w.xlsx", [row(name="Red & <rose> ™", color="c83030", finish="Silk"),
                                          row(maker="Bee", url="", status="Discontinued")], shared=shared, target=target)
    found = fm.read_database(path)
    assert found.skipped == 0
    first, second = found.entries
    assert (first.maker, first.name, first.color, first.finish, first.gone) == ("Acme", "Red & <rose> ™", "#C83030", "silk", False)
    assert (second.url, second.gone) == ("https://s.example", True)


def test_columns_are_found_by_their_headings(tmp_path):
    turned = [list(reversed(r)) for r in (row(),)]
    found = fm.read_database(workbook(tmp_path / "w.xlsx", turned, head=list(reversed(HEAD))))
    assert (found.entries[0].maker, found.entries[0].color) == ("Acme", "#C83030")


def test_rows_without_a_maker_or_a_color_are_counted(tmp_path):
    found = fm.read_database(workbook(tmp_path / "w.xlsx", [row(), row(maker=""), row(color="red"), [""] * 9]))
    assert (len(found.entries), found.skipped) == (1, 2)


@pytest.mark.parametrize("make,reason", [
    (lambda p: workbook(p, [row()], sheet="Other"), 'no sheet "PLA Colour Entries"'),
    (lambda p: workbook(p, [row()[:4]], head=HEAD[:4]), 'no column "HEX"'),
    (lambda p: workbook(p, []), "holds no filament"),
    (lambda p: p.write_text("name,color") and p, "not an Excel workbook"),
    (lambda p: p, "cannot be read"),
])
def test_a_workbook_that_cannot_be_used_says_why(tmp_path, make, reason):
    path = tmp_path / "w.xlsx"
    make(path)
    with pytest.raises(fm.DatabaseError) as e:
        fm.read_database(path)
    assert reason in str(e.value) and str(path) in str(e.value)


def test_the_users_workbook_wins(tmp_path):
    shipped = workbook(tmp_path / "shipped.xlsx", [row()])
    user = tmp_path / "user.xlsx"
    assert fm.load_database(shipped, user).path == shipped
    workbook(user, [row(maker="Mine")])
    assert fm.load_database(shipped, user).entries[0].maker == "Mine"
    user.write_text("broken")
    with pytest.raises(fm.DatabaseError):
        fm.load_database(shipped, user)


def test_the_shipped_workbook_reads():
    found = fm.read_database(SHIPPED)
    assert found.skipped == 0 and len(found.entries) > 3000
    assert len({e.maker for e in found.entries}) == 25
    assert {e.finish for e in found.entries} == {"standard", "matte", "silk", "metallic", "glitter"}


def entry(maker, color, finish="standard", name=None, line="PLA", gone=False):
    return fm.Entry(maker, line, name or color, finish, color, "", "", gone)


RED = Filament("Normal vivid red", "#C83030", "normal")


def test_only_the_asked_shininess_and_no_discontinued():
    entries = [entry("A", "#C83030", "silk"), entry("A", "#C83030", gone=True), entry("B", "#C83030", "glitter"),
               entry("C", "#C83030")]
    result = fm.match(entries, [RED])
    by_name = {m.name: m for m in result.makers}
    assert [m.name for m in result.makers] == ["C", "A", "B"]
    assert by_name["A"].has_finish == (False,) and by_name["A"].choices == ((),)
    assert by_name["B"].has_finish == (False,)
    shine = fm.match(entries, [Filament("m", "#C83030", "metallic")])
    assert shine.makers[0].name == "B" and shine.makers[0].covered == 1


@pytest.mark.parametrize("distance,called", [(0.0, "very close"), (0.04, "very close"), (0.041, "close"), (0.08, "close"),
                                             (0.081, "approximate"), (0.15, "approximate"), (0.151, "")])
def test_the_names_of_the_distances(distance, called):
    assert fm.nearness(distance) == called


def test_three_per_maker_nearest_first_without_doubles():
    colors = ["#C83030", "#C63232", "#B83838", "#A84040", "#0000FF"]
    entries = [entry("A", c) for c in reversed(colors)] + [entry("A", "#C83030")]
    found = fm.match(entries, [RED]).makers[0].choices[0]
    assert [c.entry.color for c in found] == colors[:3]
    assert [c.distance for c in found] == [difference(RED.color, c) for c in colors[:3]]


def test_the_makers_are_ordered_by_colors_covered_then_nearness():
    blue = Filament("Normal vivid blue", "#2050C0", "normal")
    entries = [entry("Near one", "#C83030"), entry("Far both", "#B83838"), entry("Far both", "#2858B0"),
               entry("Near both", "#C83030"), entry("Near both", "#2050C0"), entry("Nothing", "#10E010")]
    result = fm.match(entries, [RED, blue])
    assert [m.name for m in result.makers] == ["Near both", "Far both", "Near one", "Nothing"]
    assert result.uncovered == ()
    assert fm.match(entries, [RED, Filament("n", "#FF00FF", "normal")]).uncovered == (1,)


# ---------------------------------------------------------------- the extract

def read_sheet(path, number):
    """{cell: (text, style)} of a sheet of a written extract, and the XML of the whole file by name."""
    with zipfile.ZipFile(path) as z:
        files = {name: z.read(name).decode("utf-8") for name in z.namelist()}
    for xml in files.values():
        ET.fromstring(xml.encode("utf-8"))                       # every part is well formed
    cells = {}
    for c in ET.fromstring(files["xl/worksheets/sheet%d.xml" % number].encode("utf-8")).iter("{%s}c" % MAIN):
        cells[c.get("r")] = ("".join(c.itertext()), int(c.get("s")))
    return cells, files


def fill_of(files, style):
    sheet = ET.fromstring(files["xl/styles.xml"].encode("utf-8"))
    xf = sheet.find("{%s}cellXfs" % MAIN)[style]
    color = sheet.find("{%s}fills" % MAIN)[int(xf.get("fillId"))].find(".//{%s}fgColor" % MAIN)
    return "" if color is None else "#" + color.get("rgb")[2:]


def sample_result():
    blue = Filament("Normal vivid blue", "#2050C0", "normal")
    odd = fm.Entry("A & <B>", "PLA™", "Red \x07<x>", "standard", "#C73131", "https://a.example/p?a=1&b=x|y z", "Made up", False)
    return fm.match([odd, entry("Silk only", "#C83030", "silk")], [RED, blue])


def test_the_extract_holds_the_summary_and_the_matches(tmp_path):
    path = tmp_path / "match.xlsx"
    fm.write_extract(path, sample_result())
    summary, files = read_sheet(path, 1)
    assert [summary[r][0] for r in ("A1", "B1", "C1", "D1")] == [
        "Manufacturer", "Colors covered (of 2)", "A: Normal vivid red\n#C83030", "B: Normal vivid blue\n#2050C0"]
    assert [summary[r][0] for r in ("A2", "B2", "C2", "D2")] == ["A & <B>", "1", "PLA™, Red <x> (very close)", "none close"]
    assert [summary[r][0] for r in ("A3", "B3", "C3")] == ["Silk only", "0", "no normal filament"]
    assert fill_of(files, summary["C1"][1]) == "#C83030" and fill_of(files, summary["C2"][1]) == "#C73131"
    assert fill_of(files, summary["D2"][1]) == ""
    matches, _ = read_sheet(path, 2)
    assert [matches[c + "2"][0] for c in "ABCDEFHI"] == [
        "A: Normal vivid red #C83030", "A & <B>", "PLA™", "Red <x>", "#C73131", "very close",
        "https://a.example/p?a=1&b=x%7Cy%20z", "Made up"]
    assert fill_of(files, matches["E2"][1]) == "#C73131"
    assert [matches[c + "3"][0] for c in "AB"] == ["B: Normal vivid blue #2050C0", "no manufacturer has a close filament"]
    assert 'Target="https://a.example/p?a=1&amp;b=x%7Cy%20z" TargetMode="External"' in files["xl/worksheets/_rels/sheet2.xml.rels"]
    assert list(tmp_path.glob("*.tmp")) == []


def test_only_web_addresses_become_links(tmp_path):
    entries = [fm.Entry("A", "PLA", "Red", "standard", "#C83030", "file:///c:/x.exe", "", False)]
    fm.write_extract(tmp_path / "m.xlsx", fm.match(entries, [RED]))
    cells, files = read_sheet(tmp_path / "m.xlsx", 2)
    assert cells["H2"][0] == "file:///c:/x.exe" and not any("_rels/sheet" in name for name in files)


def test_a_target_that_cannot_be_replaced_leaves_nothing_behind(tmp_path, monkeypatch):
    target = tmp_path / "m.xlsx"
    target.write_text("old")

    def locked(*_):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(fm.os, "replace", locked)
    with pytest.raises(PermissionError):
        fm.write_extract(target, sample_result())
    assert target.read_text() == "old" and [p.name for p in tmp_path.iterdir()] == ["m.xlsx"]
