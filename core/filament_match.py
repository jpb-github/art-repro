"""Real filaments near the colors of a swatch: reads the filament workbook (app/assets/filament_database.xlsx, or the user's file
of that name in the settings folder), matches its entries and writes the extract. Standard library only: the xlsx files are zip
files of XML.
"""
import os
import posixpath
import re
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

from core.colors import difference, ink, letter

DATABASE_NAME = "filament_database.xlsx"
SHEET = "PLA Colour Entries"
# field of an entry -> heading of its column
COLUMNS = {"maker": "Manufacturer", "line": "Product family", "name": "Colour name", "finish": "Finish", "color": "HEX",
           "status": "Availability status", "url": "Product URL", "source": "Source URL", "provenance": "Colour value provenance"}
# shininess of the app -> finishes of the workbook
FINISH_OF = {"matte": ("matte",), "normal": ("standard",), "silk": ("silk",), "metallic": ("metallic", "glitter")}
LIMITS = (("very close", 0.04), ("close", 0.08), ("approximate", 0.15))       # distance in OKLab
PER_MAKER = 3

_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_NS = "{%s}" % _MAIN
_REL_ID = "{%s}id" % _OFFICE
_HEX = re.compile(r"#?([0-9A-Fa-f]{6})")


class DatabaseError(ValueError):
    """The workbook cannot be read; the message says why."""


@dataclass(frozen=True)
class Entry:
    maker: str
    line: str
    name: str
    finish: str                 # as in the workbook, in small letters
    color: str                  # "#RRGGBB", capitals
    url: str                    # of the product, else of the source; may be ""
    provenance: str
    gone: bool                  # discontinued


@dataclass(frozen=True)
class Database:
    entries: tuple
    path: Path
    skipped: int                # rows without a manufacturer or a color that can be read


# ---------------------------------------------------------------- reading

def _text(element) -> str:
    """The text of a shared or inline string, without the phonetic guides some languages add."""
    parts = []
    for child in element:
        if child.tag == _NS + "t":
            parts.append(child.text or "")
        elif child.tag == _NS + "r":
            parts.extend(t.text or "" for t in child.findall(_NS + "t"))
    return "".join(parts)


def _column(ref: str) -> int:
    n = 0
    for letter in ref:
        if not letter.isalpha():
            break
        n = n * 26 + ord(letter.upper()) - 64
    return n - 1


def _sheet_path(book: zipfile.ZipFile) -> str:
    wanted = [s for s in ET.fromstring(book.read("xl/workbook.xml")).iter(_NS + "sheet") if s.get("name") == SHEET]
    if not wanted:
        raise DatabaseError('it has no sheet "%s"' % SHEET)
    for rel in ET.fromstring(book.read("xl/_rels/workbook.xml.rels")):
        if rel.get("Id") == wanted[0].get(_REL_ID):
            target = rel.get("Target")
            return target.lstrip("/") if target.startswith("/") else posixpath.normpath("xl/" + target)
    raise DatabaseError('the sheet "%s" cannot be found in the file' % SHEET)


def _rows(book: zipfile.ZipFile):
    """The rows of the sheet of the entries, each {column number: text}."""
    shared = []
    if "xl/sharedStrings.xml" in book.namelist():
        shared = [_text(si) for si in ET.fromstring(book.read("xl/sharedStrings.xml")).findall(_NS + "si")]
    for row in ET.fromstring(book.read(_sheet_path(book))).iter(_NS + "row"):
        cells, at = {}, -1
        for c in row.findall(_NS + "c"):
            at = _column(c.get("r")) if c.get("r") else at + 1
            kind, value = c.get("t"), c.find(_NS + "v")
            if kind == "inlineStr":
                inline = c.find(_NS + "is")
                cells[at] = _text(inline) if inline is not None else ""
            elif value is None or value.text is None:
                cells[at] = ""
            else:
                cells[at] = shared[int(value.text)] if kind == "s" else value.text
        yield cells


def _entries(book: zipfile.ZipFile) -> tuple:
    """(entries, rows skipped)."""
    rows = _rows(book)
    headings = {text.strip().lower(): at for at, text in next(rows, {}).items()}
    missing = [h for h in COLUMNS.values() if h.lower() not in headings]
    if missing:
        raise DatabaseError('the sheet "%s" has no column "%s"' % (SHEET, '", "'.join(missing)))
    where = {field: headings[heading.lower()] for field, heading in COLUMNS.items()}
    entries, skipped = [], 0
    for row in rows:
        v = {field: row.get(at, "").strip() for field, at in where.items()}
        if not any(v.values()):
            continue
        color = _HEX.fullmatch(v["color"])
        if not v["maker"] or not color:
            skipped += 1
            continue
        entries.append(Entry(v["maker"], v["line"], v["name"], v["finish"].lower(), "#" + color.group(1).upper(),
                             v["url"] or v["source"], v["provenance"], v["status"].lower().startswith("discontinued")))
    if not entries:
        raise DatabaseError('the sheet "%s" holds no filament with a manufacturer and a color' % SHEET)
    return tuple(entries), skipped


def read_database(path: Path) -> Database:
    path = Path(path)
    try:
        with zipfile.ZipFile(path) as book:
            entries, skipped = _entries(book)
    except DatabaseError as e:
        raise DatabaseError("%s cannot be used: %s." % (path, e)) from None
    except OSError as e:
        raise DatabaseError("%s cannot be read: %s." % (path, e.strerror or e)) from None
    except (zipfile.BadZipFile, KeyError, IndexError, ValueError, ET.ParseError):
        raise DatabaseError("%s cannot be read: it is not an Excel workbook (.xlsx) or it is damaged." % path) from None
    return Database(entries, path, skipped)


def load_database(shipped: Path, user: Path | None = None) -> Database:
    """The user's workbook when there is one, also when it cannot be read (it is then reported, not passed over)."""
    return read_database(user if user is not None and Path(user).exists() else shipped)


# ---------------------------------------------------------------- matching

@dataclass(frozen=True)
class Choice:
    entry: Entry
    distance: float
    nearness: str


@dataclass(frozen=True)
class Maker:
    name: str
    has_finish: tuple           # of every wanted color: whether the manufacturer makes its shininess
    choices: tuple              # of every wanted color: up to PER_MAKER choices, nearest first

    @property
    def covered(self) -> int:
        return sum(1 for found in self.choices if found)


@dataclass(frozen=True)
class Match:
    wanted: tuple               # the filaments of the swatch (core.colors.Filament)
    makers: tuple               # the best to buy the swatch from first

    @property
    def uncovered(self) -> tuple:
        """The numbers of the wanted colors that no manufacturer comes near."""
        return tuple(i for i in range(len(self.wanted)) if not any(m.choices[i] for m in self.makers))


def nearness(distance: float) -> str:
    """What the distance is called; "" when too far to be listed."""
    return next((name for name, limit in LIMITS if distance <= limit), "")


def _choices(entries: list, color: str) -> tuple:
    found, seen = [], set()
    for distance, entry in sorted(((difference(color, e.color), e) for e in entries),
                                  key=lambda pair: (pair[0], pair[1].line.lower(), pair[1].name.lower())):
        called = nearness(distance)
        if not called or len(found) == PER_MAKER:
            break
        same = (entry.line.lower(), entry.name.lower(), entry.color)
        if same not in seen:
            seen.add(same)
            found.append(Choice(entry, distance, called))
    return tuple(found)


def match(entries, wanted) -> Match:
    """The filaments of every manufacturer near each wanted color, of its shininess only; discontinued ones are left out."""
    wanted = tuple(wanted)
    by_maker: dict = {}
    for entry in entries:
        by_maker.setdefault(entry.maker, [])
        if not entry.gone:
            by_maker[entry.maker].append(entry)
    makers = []
    for name, own in by_maker.items():
        pools = [[e for e in own if e.finish in FINISH_OF[color.finish]] for color in wanted]
        makers.append(Maker(name, tuple(bool(pool) for pool in pools),
                            tuple(_choices(pool, color.color) for pool, color in zip(pools, wanted))))
    makers.sort(key=lambda m: (-m.covered, sum(found[0].distance for found in m.choices if found), m.name.lower()))
    return Match(wanted, tuple(makers))


# ---------------------------------------------------------------- the extract

_LINK_SAFE = ":/?&=#%+,;@!$'()*[]-._~"
_LONGEST_LINK = 2000
_PLAIN, _HEAD, _LINK, _NUMBER = range(4)          # the cell styles that are always there
_UNFIT = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff￾￿]")          # what XML cannot hold


def _clean(text: str) -> str:
    return _UNFIT.sub("", text)


def _letters(i: int) -> str:
    return (_letters(i // 26 - 1) if i >= 26 else "") + chr(65 + i % 26)


def _link(url: str) -> str:
    """The address as a link may hold it; "" for anything but a web address."""
    if not url.lower().startswith(("http://", "https://")):
        return ""
    url = quote(_clean(url), safe=_LINK_SAFE)
    return url if len(url) <= _LONGEST_LINK else ""


@dataclass(frozen=True)
class _Cell:
    value: object = ""          # text or number
    color: str = ""             # filled with it
    head: bool = False
    link: str = ""


class _Styles:
    """styles.xml: the fixed styles and one for every color a cell is filled with, made as needed."""

    def __init__(self):
        self.fills = ['<fill><patternFill patternType="none"/></fill>', '<fill><patternFill patternType="gray125"/></fill>',
                      self._fill("#D9D9D9")]
        self.fonts = [self._font(), self._font("<b/>"), self._font("<u/>", "#0563C1")]
        self.xfs = [self._xf(0, 0), self._xf(1, 2), self._xf(2, 0), self._xf(0, 0, number=2)]
        self.known: dict = {}

    @staticmethod
    def _fill(color: str) -> str:
        return '<fill><patternFill patternType="solid"><fgColor rgb="FF%s"/></patternFill></fill>' % color[1:]

    @staticmethod
    def _font(marks: str = "", color: str = "") -> str:
        paint = '<color rgb="FF%s"/>' % color[1:] if color else ""
        return '<font>%s<sz val="11"/>%s<name val="Calibri"/><family val="2"/></font>' % (marks, paint)

    @staticmethod
    def _xf(font: int, fill: int, number: int = 0) -> str:
        return ('<xf numFmtId="%d" fontId="%d" fillId="%d" borderId="0" xfId="0" applyNumberFormat="1" applyFont="1" '
                'applyFill="1" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>' % (number, font, fill))

    def of(self, cell: _Cell) -> int:
        if cell.color:
            key = (cell.color, cell.head)
            if key not in self.known:
                self.fills.append(self._fill(cell.color))
                self.fonts.append(self._font("<b/>" if cell.head else "", ink(cell.color)))
                self.xfs.append(self._xf(len(self.fonts) - 1, len(self.fills) - 1))
                self.known[key] = len(self.xfs) - 1
            return self.known[key]
        if cell.head:
            return _HEAD
        if cell.link:
            return _LINK
        return _NUMBER if isinstance(cell.value, float) else _PLAIN

    def xml(self) -> str:
        def group(name, items):
            return '<%s count="%d">%s</%s>' % (name, len(items), "".join(items), name)

        return ('<styleSheet xmlns="%s">%s%s<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border>'
                '</borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>%s'
                '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>'
                % (_MAIN, group("fonts", self.fonts), group("fills", self.fills), group("cellXfs", self.xfs)))


def _sheet_xml(table: list, widths: tuple, frozen: int, styles: _Styles) -> tuple:
    """(the sheet, the addresses of its links); the first row is the headings, `frozen` columns stay when scrolling sideways."""
    rows, links = [], []
    for n, cells in enumerate(table, 1):
        out = []
        for i, c in enumerate(cells):
            ref, style = "%s%d" % (_letters(i), n), styles.of(c)
            if isinstance(c.value, (int, float)):
                out.append('<c r="%s" s="%d"><v>%r</v></c>' % (ref, style, c.value))
            else:
                out.append('<c r="%s" s="%d" t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>'
                           % (ref, style, escape(_clean(c.value))))
            if c.link:
                links.append((ref, c.link))
        rows.append('<row r="%d">%s</row>' % (n, "".join(out)))
    area = "A1:%s%d" % (_letters(len(widths) - 1), len(table))
    pane = '<pane %sySplit="1" topLeftCell="%s2" activePane="%s" state="frozen"/>' % (
        'xSplit="%d" ' % frozen if frozen else "", _letters(frozen), "bottomRight" if frozen else "bottomLeft")
    columns = "".join('<col min="%d" max="%d" width="%g" customWidth="1"/>' % (i, i, w) for i, w in enumerate(widths, 1))
    anchors = "".join('<hyperlink ref="%s" r:id="rId%d"/>' % (ref, i) for i, (ref, _) in enumerate(links, 1))
    xml = ('<worksheet xmlns="%s" xmlns:r="%s"><dimension ref="%s"/><sheetViews><sheetView workbookViewId="0">%s</sheetView>'
           '</sheetViews><sheetFormatPr defaultRowHeight="15"/><cols>%s</cols><sheetData>%s</sheetData><autoFilter ref="%s"/>%s'
           "</worksheet>" % (_MAIN, _OFFICE, area, pane, columns, "".join(rows), area,
                             "<hyperlinks>%s</hyperlinks>" % anchors if anchors else ""))
    return xml, tuple(address for _, address in links)


def _filament(entry: Entry) -> str:
    return ", ".join(part for part in (entry.line, entry.name) if part) or entry.color


def _summary(result: Match) -> tuple:
    """(rows, column widths, columns that stay)."""
    head = [_Cell("Manufacturer", head=True), _Cell("Colors covered (of %d)" % len(result.wanted), head=True)]
    head += [_Cell("%s: %s\n%s" % (letter(i), f.name, f.color), f.color, head=True) for i, f in enumerate(result.wanted)]
    table = [head]
    for maker in result.makers:
        line = [_Cell(maker.name), _Cell(maker.covered)]
        for color, made, found in zip(result.wanted, maker.has_finish, maker.choices):
            if found:
                best = found[0]
                line.append(_Cell("%s (%s)" % (_filament(best.entry), best.nearness), best.entry.color, link=_link(best.entry.url)))
            else:
                line.append(_Cell("none close" if made else "no %s filament" % color.finish))
        table.append(line)
    return table, (18, 14) + (34,) * len(result.wanted), 1


def _matches(result: Match) -> tuple:
    headings = ("Wanted color", "Manufacturer", "Product line", "Color name", "Color", "Nearness", "Difference", "Link",
                "Value from")
    table = [[_Cell(h, head=True) for h in headings]]
    for i, color in enumerate(result.wanted):
        wanted = _Cell("%s: %s %s" % (letter(i), color.name, color.color), color.color)
        for maker in result.makers:
            for choice in maker.choices[i]:
                e, link = choice.entry, _link(choice.entry.url)
                table.append([wanted, _Cell(maker.name), _Cell(e.line), _Cell(e.name), _Cell(e.color, e.color),
                              _Cell(choice.nearness), _Cell(round(float(choice.distance), 3)), _Cell(link or e.url, link=link),
                              _Cell(e.provenance)])
        if i in result.uncovered:
            table.append([wanted, _Cell("no manufacturer has a close filament")] + [_Cell()] * 7)
    return table, (30, 18, 28, 24, 12, 13, 11, 50, 34), 0


def _package(result: Match) -> dict:
    """The files of the workbook, by their names inside it."""
    styles, sheets = _Styles(), (("Summary", _summary(result)), ("Matches", _matches(result)))
    relations = "http://schemas.openxmlformats.org/package/2006/relationships"
    kind = "application/vnd.openxmlformats-officedocument.spreadsheetml."
    files, listed, named, targets, types = {}, [], [], [], []
    for n, (name, (table, widths, frozen)) in enumerate(sheets, 1):
        xml, addresses = _sheet_xml(table, widths, frozen, styles)
        files["xl/worksheets/sheet%d.xml" % n] = xml
        if addresses:
            files["xl/worksheets/_rels/sheet%d.xml.rels" % n] = '<Relationships xmlns="%s">%s</Relationships>' % (
                relations, "".join('<Relationship Id="rId%d" Type="%s/hyperlink" Target="%s" TargetMode="External"/>'
                                   % (i, _OFFICE, escape(a, {'"': "&quot;"})) for i, a in enumerate(addresses, 1)))
        listed.append('<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (name, n, n))
        named.append('<definedName name="_xlnm._FilterDatabase" localSheetId="%d" hidden="1">\'%s\'!$A$1:$%s$%d</definedName>'
                     % (n - 1, name, _letters(len(widths) - 1), len(table)))
        targets.append('<Relationship Id="rId%d" Type="%s/worksheet" Target="worksheets/sheet%d.xml"/>' % (n, _OFFICE, n))
        types.append('<Override PartName="/xl/worksheets/sheet%d.xml" ContentType="%sworksheet+xml"/>' % (n, kind))
    targets.append('<Relationship Id="rId%d" Type="%s/styles" Target="styles.xml"/>' % (len(sheets) + 1, _OFFICE))
    files["xl/styles.xml"] = styles.xml()
    files["xl/workbook.xml"] = '<workbook xmlns="%s" xmlns:r="%s"><sheets>%s</sheets><definedNames>%s</definedNames></workbook>' % (
        _MAIN, _OFFICE, "".join(listed), "".join(named))
    files["xl/_rels/workbook.xml.rels"] = '<Relationships xmlns="%s">%s</Relationships>' % (relations, "".join(targets))
    files["_rels/.rels"] = ('<Relationships xmlns="%s"><Relationship Id="rId1" Type="%s/officeDocument" Target="xl/workbook.xml"/>'
                            "</Relationships>" % (relations, _OFFICE))
    files["[Content_Types].xml"] = (
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="%ssheet.main+xml"/>'
        '<Override PartName="/xl/styles.xml" ContentType="%sstyles+xml"/>%s</Types>' % (kind, kind, "".join(types)))
    return files


def write_extract(path: Path, result: Match) -> None:
    """The matches as an Excel workbook: "Summary", the nearest filament of every manufacturer and color, and "Matches", all
    that were found. Written beside the target and renamed over it; an OSError (PermissionError: the file is open) leaves
    nothing behind."""
    path = Path(path)
    handle, temporary = tempfile.mkstemp(prefix=".match-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(handle, "wb") as raw, zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED) as book:
            for name, xml in _package(result).items():
                book.writestr(name, '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n' + xml)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.remove(temporary)
