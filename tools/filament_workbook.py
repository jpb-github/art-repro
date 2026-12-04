"""Fills the filament workbook (examples/PLA_Filament_Colour_Database_v2.xlsx) from the open filament databases, one batch of
manufacturers at a time. Strategy: docs/superpowers/specs/2026-12-04-filament-database-strategy.md. Standard library only.

    python tools/filament_workbook.py <workbook> <data folder> <batch number>

The data folder holds the downloads: dl_ofd/all.json.gz (https://api.openfilamentdatabase.org/json/all.json.gz) and
dl_sdb/<brand>.json (the folder filaments of github.com/Donkie/SpoolmanDB). The colors copied from other sites are in
tools/filament_pages (see from_pages).
Running a batch again replaces what it wrote; rows published by a manufacturer are kept.
"""
import gzip
import json
import re
import sys
import zipfile
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core.colors import difference, oklch  # noqa: E402

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
FINISHES = ("standard", "matte", "silk", "metallic", "glitter")
HUES = ("red", "orange", "yellow", "green", "teal", "blue", "purple", "pink", "brown", "white", "grey", "black")
CHECKED = "2026-12-04"
OFD_URL = "https://openfilamentdatabase.org"
SDB_URL = "https://github.com/Donkie/SpoolmanDB/blob/main/filaments/%s.json"

# manufacturer of the sheet -> (brands of the Open Filament Database, file of SpoolmanDB)
BATCHES = {1: {"Polymaker": (("Polymaker", "Panchroma", "PolyLite", "PolySonic"), "polymaker"),
               "Eryone": (("Eryone",), "eryone"),
               "eSUN": (("eSUN 3D",), "esun"),
               "Overture": (("Overture",), "overture"),
               "HATCHBOX": (("Hatchbox",), "hatchbox")},
           2: {"Bambu Lab": (("Bambu Lab",), "bambulab"),
               "Elegoo": (("ELEGOO",), "elegoo"),
               "SUNLU": (("SUNLU",), "sunlu"),
               "AzureFilm": (("AzureFilm",), "AzureFilm"),
               "Protopasta": (("Protopasta",), "protopasta")},
           3: {"Anycubic": (("Anycubic",), "anycubic"),
               "Creality": (("Creality",), "creality"),
               "Geeetech": (("Geeetech",), "geeetech"),
               "Flashforge": (("FLASHFORGE",), "flashforge"),
               "FormFutura": (("FormFutura",), "formfutura")},
           4: {"Prusament": (("Prusament",), "prusament"),
               "Kingroon": (("Kingroon",), "kingroon"),
               "Snapmaker": (("Snapmaker",), "snapmaker"),
               "Devil Design": (("Devil Design",), "devildesign"),
               "QIDI Tech": (("QIDI Tech",), "qiditech")},
           5: {"Spectrum": (("Spectrum",), "spectrum"),
               "Inland": (("Inland",), "inland"),
               "ColorFabb": (("colorFabb",), "colorfabb"),
               "Atomic Filament": (("Atomic Filament",), "atomic"),
               "Amolen": (("Amolen",), "amolen")}}
# support material and filaments that change color have no color to match
LEFT_OUT = re.compile(r"support|thermochrom|temperature colou?r", re.I)
# manufacturers that take a place in the list: gone -> (new, count, website)
SWAPS = {"ZIRO": ("Protopasta", 253, "https://protopasta.com/"),
         "Kexcelled": ("FormFutura", 194, "https://formfutura.com/"),
         "Fillamentum": ("Spectrum", 370, "https://spectrumfilaments.com/"),
         "Duramic 3D": ("Inland", 133, "https://www.microcenter.com/site/content/inland.aspx")}

MANY_COLORS = re.compile(r"dual|tri[- ]?colou?r|triple|quadruple|rainbow|gradient|multi[- ]?colou?r|chameleon|colou?r[- ]chang"
                         r"|uv change|uv shift|temp shift|transparent|translucent|cmyk| & ", re.I)
MANY_TRAITS = ("coextruded", "gradual_color_change", "temperature_color_change", "illuminescent_color_change", "translucent",
               "transparent")
GLITTER = re.compile(r"glitter|sparkl|galaxy|starlight|stardust|twinkl|stars\b|celestial|shimmer", re.I)
METALLIC = re.compile(r"metallic|(?<!gun )\bmetal\b|metalfil", re.I)              # not "Gunmetal", a color
COMBINED = re.compile(r"[a-z]\s*[&+/]\s*[a-z]|\d[- ]?colou?r", re.I)     # a color name that names several
PLAIN_COLORS = re.compile(r"\b(?:red|orange|yellow|green|blue|purple|pink|black|white|gold|silver)\b")
NOTED = (("glow", "glows in the dark"), ("neon", "neon"), ("contains_wood", "wood fill"), ("imitates_wood", "wood look"),
         ("imitates_marble", "marble look"), ("imitates_stone", "stone look"), ("contains_carbon_fiber", "carbon fiber"),
         ("iridescent", "iridescent"))
NOTE_WORDS = (("glow|luminous", "glows in the dark"), ("neon", "neon"), ("wood", "wood fill"), ("marble", "marble look"),
              (r"\bcf\b|carbon", "carbon fiber"))


def several(name: str) -> bool:
    """Whether a color name names several colors: joined ("Black&Gold", "6-Color") or three of them in a row."""
    return bool(COMBINED.search(name)) or len(set(PLAIN_COLORS.findall(name.lower()))) >= 3


def finish_of(text: str, traits=()) -> str:
    traits = set(traits)
    if "glitter" in traits or GLITTER.search(text):
        return "glitter"
    if METALLIC.search(text) or traits & {"imitates_metal", "contains_metal", "contains_bronze", "contains_copper",
                                          "contains_steel", "contains_aluminium"}:
        return "metallic"
    if "silk" in traits or re.search("silk", text, re.I):
        return "silk"
    if "matte" in traits or re.search(r"\bmatt?e?\b", text, re.I):
        return "matte"
    return "standard"


def hue_of(color: str) -> str:
    light, chroma, hue = oklch(color)
    if chroma < 0.035:
        return "white" if light > 0.85 else "black" if light < 0.33 else "grey"
    if 25 <= hue < 100 and light < 0.62 and chroma < 0.13:
        return "brown"
    if hue >= 335 or hue < 12:
        return "pink" if light > 0.58 else "red"
    if hue < 38:
        return "pink" if light > 0.74 else "red"
    if hue < 72:
        return "orange"
    if hue < 112:
        return "yellow"
    if hue < 170:
        return "green"
    if hue < 220:
        return "teal"
    if hue < 285:
        return "blue"
    return "purple"


def notes_of(text: str, traits=()) -> str:
    found = [label for trait, label in NOTED if trait in traits]
    found += [label for words, label in NOTE_WORDS if re.search(words, text, re.I)]
    return ", ".join(dict.fromkeys(found))


def entry(maker, line, color, material, finish, hex_, url, source, provenance, note="", gone=False) -> dict:
    hex_ = "#" + hex_.lstrip("#")[:6].upper()
    status = "Discontinued" if gone else "Listed in the source (checked %s; stock not verified)" % CHECKED
    return {"A": maker, "B": line, "C": ("%s %s" % (maker, line)).strip(), "D": color, "E": material, "F": finish, "G": hex_,
            "H": ", ".join(str(int(hex_[i:i + 2], 16)) for i in (1, 3, 5)), "I": hue_of(hex_), "J": status, "K": url,
            "L": source, "M": provenance, "N": note}


def from_ofd(data: dict, makers: dict):
    brands = {b["id"]: b for b in data["brands"]}
    filaments = {f["id"]: f for f in data["filaments"]}
    sizes = {}
    for s in data["sizes"]:
        sizes.setdefault(s["variant_id"], []).append(s["id"])
    links = {}
    for link in data["purchase_links"]:
        links.setdefault(link["size_id"], link["url"])
    owner = {name: maker for maker, (names, _) in makers.items() for name in names}
    for v in data["variants"]:
        f = filaments[v["filament_id"]]
        brand = brands[f["brand_id"]]
        if brand["name"] not in owner or not f["material"].startswith("PLA"):
            continue
        traits = [k for k, on in (v.get("traits") or {}).items() if on]
        text = "%s %s" % (f["name"], v["name"])
        if len(v.get("color_hexes") or ()) > 1 or set(traits) & set(MANY_TRAITS) or MANY_COLORS.search(text):
            continue
        if several(v["name"]) or LEFT_OUT.search(text):
            continue
        if not re.fullmatch(r"#?[0-9a-fA-F]{6}([0-9a-fA-F]{2})?", v.get("color_hex") or ""):
            continue
        url = next((links[s] for s in sizes.get(v["id"], ()) if s in links), brand.get("website", ""))
        sub_brand = brand["name"].split()[0].lower() != owner[brand["name"]].split()[0].lower()
        line = "%s %s" % (brand["name"], f["name"]) if sub_brand else f["name"]
        yield entry(owner[brand["name"]], line, v["name"], "PLA", finish_of(text, traits), v["color_hex"], url, OFD_URL,
                    "Community database (Open Filament Database)", notes_of(text, traits),
                    bool(v.get("discontinued") or f.get("discontinued")))


def from_spoolman(folder: Path, makers: dict):
    for maker, (_, name) in makers.items():
        path = folder / ("%s.json" % name)
        if not path.exists():
            continue
        for f in json.loads(path.read_text(encoding="utf-8"))["filaments"]:
            if not f["material"].upper().startswith("PLA"):
                continue
            # a spool with a chip is the same filament
            line = " ".join(re.sub(r"\((NFC|RFID)\)", " ", f["name"].replace("{color_name}", " ")).split()) or f["material"]
            for c in f["colors"]:
                text = "%s %s" % (line, c["name"])
                get = lambda key: c.get(key, f.get(key))  # noqa: E731
                if "hex" not in c or get("translucent") or any(p.search(text) for p in (MANY_COLORS, LEFT_OUT)) \
                        or several(c["name"]):
                    continue
                finish = finish_of(text + (" sparkle" if get("pattern") == "sparkle" else "") +
                                   (" matte" if get("finish") == "matte" else ""))
                note = notes_of(text + (" glow" if get("glow") else "") + (" marble" if get("pattern") == "marble" else ""))
                yield entry(maker, line, c["name"], f["material"], finish, c["hex"], "", SDB_URL % name,
                            "Community database (SpoolmanDB)", note)


def from_pages(folder: Path, makers: dict):
    """Colors copied from a web page: a first line manufacturer|line|finish|url|provenance|note, then name;#RRGGBB. An empty
    finish is read from the names."""
    for path in sorted(folder.glob("*.txt")):
        head, *lines = path.read_text(encoding="utf-8-sig").splitlines()
        maker, line, finish, url, provenance, note = head.split("|")
        if maker not in makers:
            continue
        for found in filter(None, (re.fullmatch(r"(.+?);(#[0-9a-fA-F]{6})", row.strip()) for row in lines)):
            name, color = found.groups()
            text = "%s %s" % (line, name)
            if MANY_COLORS.search(text) or LEFT_OUT.search(text) or re.search("shade-shifting", text, re.I):
                continue
            yield entry(maker, line, name, "PLA", finish or finish_of(text), color, url, url, provenance,
                        note or notes_of(text))


def _plain(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower().replace("grey", "gray"))


def merged(rows: list) -> list:
    """One row per manufacturer, finish and color name unless the colors differ visibly; the first source wins."""
    kept, seen = [], {}
    for r in rows:
        name = _plain(r["D"])
        for word in ("matte", "matt", "silk", "metallic", "metal"):
            name = name.replace(word, "") or name
        same = seen.setdefault((r["A"], r["F"], name), [])
        exact = (_plain(r["B"]), r["G"])
        if any(exact == (_plain(o["B"]), o["G"]) or difference(r["G"], o["G"]) < 0.06 for o in same):
            continue
        same.append(r)
        kept.append(r)
    return kept


# ---------------------------------------------------------------- the workbook

def read_rows(xml: bytes) -> list:
    rows = []
    for row in ET.fromstring(xml).iter(NS + "row"):
        cells = {}
        for c in row.findall(NS + "c"):
            col = re.match("[A-Z]+", c.get("r")).group()
            value = c.find(NS + "v")
            cells[col] = value.text if value is not None else "".join(t.text or "" for t in c.iter(NS + "t"))
        rows.append(cells)
    return rows


def cell(ref: str, value, style: int) -> str:
    if isinstance(value, (int, float)):
        return '<c r="%s" s="%d" t="n"><v>%s</v></c>' % (ref, style, value)
    text = escape(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(value)))
    return '<c r="%s" s="%d" t="inlineStr"><is><t>%s</t></is></c>' % (ref, style, text)


def column(i: int) -> str:
    return (column(i // 26 - 1) if i >= 26 else "") + chr(65 + i % 26)


def sheet_data(table: list, style) -> str:
    out = []
    for n, values in enumerate(table, 1):
        out.append('<row r="%d">%s</row>' % (n, "".join(cell("%s%d" % (column(i), n), v, style(n, i, v))
                                                        for i, v in enumerate(values))))
    return "<sheetData>%s</sheetData>" % "".join(out)


def with_data(xml: str, table: list, style) -> str:
    last = "%s%d" % (column(len(table[0]) - 1), len(table))
    xml = re.sub(r"<sheetData>.*</sheetData>", lambda _: sheet_data(table, style), xml, flags=re.S)
    xml = re.sub(r'<dimension ref="[^"]*"', '<dimension ref="A1:%s"' % last, xml)
    return re.sub(r'<autoFilter ref="[^"]*"', '<autoFilter ref="A1:%s"' % last, xml)


class Swatches:
    """The cell styles that fill a cell with its color; made as needed."""

    def __init__(self, xml: str):
        self.xml = xml
        self.fills = re.findall(r"<fill>.*?</fill>", re.search(r"<fills[^>]*>(.*)</fills>", xml, re.S).group(1), re.S)
        body = re.search(r"<cellXfs[^>]*>(.*)</cellXfs>", xml, re.S).group(1)
        self.xfs = re.findall(r"<xf [^>]*/>|<xf [^>]*>.*?</xf>", body, re.S)
        self.template = self.xfs[4]
        self.known = {}
        for i, xf in enumerate(self.xfs):
            fill = self.fills[int(re.search(r'fillId="(\d+)"', xf).group(1))]
            color = re.search(r'fgColor rgb="00([0-9A-F]{6})"', fill)
            font = re.search(r'fontId="(\d+)"', xf).group(1)
            if color and font in "23" and i >= 3:
                self.known.setdefault("#" + color.group(1), i)

    def style(self, color: str) -> int:
        if color not in self.known:
            self.fills.append('<fill><patternFill patternType="solid"><fgColor rgb="00%s"/></patternFill></fill>' % color[1:])
            xf = re.sub(r'fillId="\d+"', 'fillId="%d"' % (len(self.fills) - 1), self.template)
            xf = re.sub(r'fontId="\d+"', 'fontId="%d"' % (3 if oklch(color)[0] > 0.62 else 2), xf)
            self.xfs.append(xf)
            self.known[color] = len(self.xfs) - 1
        return self.known[color]

    def result(self) -> str:
        xml = re.sub(r"<fills[^>]*>.*</fills>", lambda _: '<fills count="%d">%s</fills>' % (len(self.fills), "".join(self.fills)),
                     self.xml, flags=re.S)
        return re.sub(r"<cellXfs[^>]*>.*</cellXfs>",
                      lambda _: '<cellXfs count="%d">%s</cellXfs>' % (len(self.xfs), "".join(self.xfs)), xml, flags=re.S)


def coverage(rows: list) -> list:
    head = ["Manufacturer", "Colors"] + ["Finish: " + f for f in FINISHES] + ["Hue: " + h for h in HUES] + ["Gaps"]
    table = [head]
    for maker in sorted({r["A"] for r in rows}, key=str.lower):
        own = [r for r in rows if r["A"] == maker]
        finishes, hues = Counter(r["F"] for r in own), Counter(r["I"] for r in own)
        gaps = [f for f in FINISHES if not finishes[f]] + [h for h in HUES if not hues[h]]
        table.append([maker, len(own)] + [finishes[f] for f in FINISHES] + [hues[h] for h in HUES] + [", ".join(gaps) or "none"])
    return table


def build(book: Path, data: Path, batch: int) -> list:
    makers = BATCHES[batch]
    with zipfile.ZipFile(book) as z:
        parts = {name: z.read(name) for name in z.namelist()}
    text = {name: parts[name].decode("utf-8") for name in parts}

    old = read_rows(parts["xl/worksheets/sheet2.xml"])
    head, old = old[0], old[1:]
    stay = []
    for r in old:
        official = r.get("M", "").startswith("Manufacturer")
        if r["A"] in makers and not official:
            continue
        if r.get("F") not in FINISHES:
            r["F"] = finish_of("%s %s" % (r["B"], r["D"]))
        r["I"] = hue_of(r["G"])
        stay.append(r)
    ofd = json.loads(gzip.decompress((data / "dl_ofd" / "all.json.gz").read_bytes()))
    new = list(from_ofd(ofd, makers)) + list(from_spoolman(data / "dl_sdb", makers)) + list(from_pages(Path(__file__).resolve().parent / "filament_pages", makers))
    rows = merged(stay + new)
    rows.sort(key=lambda r: (r["A"].lower(), r["F"], r["B"].lower(), HUES.index(r["I"]), r["D"].lower()))

    styles = Swatches(text["xl/styles.xml"])
    keys = [chr(65 + i) for i in range(14)]
    table = [[head.get(k, "") for k in keys]] + [[r.get(k, "") for k in keys] for r in rows]
    text["xl/worksheets/sheet2.xml"] = with_data(
        text["xl/worksheets/sheet2.xml"], table,
        lambda n, i, v: 2 if n == 1 else styles.style(table[n - 1][6]) if i in (3, 6) else 3)

    # the list of manufacturers
    listed = read_rows(parts["xl/worksheets/sheet1.xml"])
    columns = [chr(65 + i) for i in range(7)]
    makers_table = []
    for r in listed:
        values = [r.get(k, "") for k in columns]
        if values[0] in SWAPS:
            name, count, site = SWAPS[values[0]]
            values = [name, count, "Open Filament Database 2026.12.03", "PLA colour names counted (all colour kinds)", site,
                      values[5], "Brand selected; individual product/colour inventory still to verify"]
        if len(makers_table) and re.fullmatch(r"\d+", str(values[1])):
            values[1] = int(values[1])
        if values[0] in makers:
            values[6] = "Batch %d collected %s" % (batch, CHECKED)
        makers_table.append(values)
    text["xl/worksheets/sheet1.xml"] = with_data(text["xl/worksheets/sheet1.xml"], makers_table, lambda n, i, v: 2 if n == 1 else 3)

    # the sources
    sources = [[r.get(k, "") for k in "ABCD"] for r in read_rows(parts["xl/worksheets/sheet4.xml"])]
    for row in (["Open Filament Database", "Bulk JSON, version 2026.12.03", OFD_URL,
                 "MIT. Filament data from the Open Filament Database (https://openfilamentdatabase.org)."],
                ["SpoolmanDB", "Brand files", "https://github.com/Donkie/SpoolmanDB", "MIT. Adds colors the first lacks."]):
        if not any(s[0] == row[0] for s in sources):
            sources.append(row)
    text["xl/worksheets/sheet4.xml"] = with_data(text["xl/worksheets/sheet4.xml"], sources, lambda n, i, v: 2 if n == 1 else 3)

    # the coverage
    table5 = coverage(rows)
    widths = "".join('<col min="%d" max="%d" width="%d" customWidth="1"/>' % (i, i, 18 if i == 1 else 40 if i == len(table5[0]) else 14)
                     for i in range(1, len(table5[0]) + 1))
    text["xl/worksheets/sheet5.xml"] = (
        '<worksheet xmlns="%s"><dimension ref="A1:%s%d"/><sheetViews><sheetView workbookViewId="0"><pane xSplit="1" ySplit="1" '
        'topLeftCell="B2" activePane="bottomRight" state="frozen"/></sheetView></sheetViews><cols>%s</cols>%s</worksheet>'
        % (NS[1:-1], column(len(table5[0]) - 1), len(table5), widths, sheet_data(table5, lambda n, i, v: 2 if n == 1 else 3)))
    if 'name="Coverage"' not in text["xl/workbook.xml"]:
        text["xl/workbook.xml"] = text["xl/workbook.xml"].replace(
            "</sheets>", '<sheet xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
                         'name="Coverage" sheetId="5" state="visible" r:id="rId7"/></sheets>')
        text["xl/_rels/workbook.xml.rels"] = text["xl/_rels/workbook.xml.rels"].replace(
            "</Relationships>", '<Relationship Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
                                'worksheet" Target="/xl/worksheets/sheet5.xml" Id="rId7"/></Relationships>')
        text["[Content_Types].xml"] = text["[Content_Types].xml"].replace(
            "</Types>", '<Override PartName="/xl/worksheets/sheet5.xml" ContentType="application/'
                        'vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>')
    for index, last in ((0, "G%d" % len(makers_table)), (1, "N%d" % len(table)), (2, "D%d" % len(sources))):
        text["xl/workbook.xml"] = re.sub(r"(localSheetId=\"%d\"[^>]*>'[^<]*'!\$A\$1:)\$[A-Z]+\$\d+" % index,
                                         lambda m: m.group(1) + "$%s$%s" % re.match(r"([A-Z]+)(\d+)", last).groups(),
                                         text["xl/workbook.xml"])
    text["xl/styles.xml"] = styles.result()

    temp = book.with_suffix(".tmp")
    with zipfile.ZipFile(temp, "w", zipfile.ZIP_DEFLATED) as z:
        for name, content in text.items():
            ET.fromstring(content.encode("utf-8"))
            z.writestr(name, content.encode("utf-8"))
    temp.replace(book)
    return table5


if __name__ == "__main__":
    for line in build(Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3])):
        print(" | ".join(str(v) for v in line))
