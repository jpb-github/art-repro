"""The colors of the framed art: the library of filaments, the swatches made from it and the color of every element. Standard
library only; generators/FramedArt/skills/framed-art-generator/scripts/f12_colors.py is an exact copy.

The library is a CSV file, one filament per line: name, color (#RRGGBB), finish. What vividness a color has is worked out from the
color itself (its lightness, saturation and hue in the OKLab color space), so a new filament needs nothing more.
"""
import csv
import io
import json
import math
import random
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

try:
    from core.curves import asked
    from core.frame_paving import _spans, flatten
    from core.height_map import plan_regions
except ImportError:                                  # the copies in the generator folder
    from f09_curves import asked
    from f03_paving import _spans, flatten
    from f04_heights import plan_regions

FINISHES = ("matte", "normal", "silk", "metallic")
SAME_FINISH = {"glitter": "metallic"}          # a library may say glitter: it shines as the metallic ones do
BASES = ("color map", "height", "curving")
COLOR_ORDERS = ("light to dark", "dark to light")
VIVIDNESS = ("any", "muted", "pastel", "vivid", "deep", "earthy")

NEUTRAL_CHROMA = 0.028          # below it a color is a white, a grey or a black: it goes with every vividness
VIVID_CHROMA = 0.12
PASTEL_LIGHT = 0.78
MUTED_LIGHT = 0.45
DEEP_LIGHT = 0.52
EARTH_HUES = (25.0, 125.0)      # from red brown to olive
EARTH_LIGHT = (0.30, 0.75)
EARTH_CHROMA = 0.14

_COLOR = re.compile(r"#[0-9a-fA-F]{6}")


@dataclass(frozen=True)
class Filament:
    name: str
    color: str                  # "#RRGGBB", capitals
    finish: str


@dataclass(frozen=True)
class Library:
    filaments: tuple
    user: bool                  # the user's own file is in use, not the sample
    problems: tuple             # what could not be read


def parse_library(text: str) -> tuple:
    """(filaments, problems) of the text of a library file. Empty lines, lines starting with # and a heading line are passed
    over; semicolons may separate the fields (spreadsheets of some countries write them)."""
    lines = text.lstrip("﻿").splitlines()
    used = [line for line in lines if line.strip() and not line.lstrip().startswith("#")]
    delimiter = ";" if used and used[0].count(";") > used[0].count(",") else ","
    filaments, problems, names, first = [], [], set(), True
    for number, line in enumerate(lines, 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        row = [field.strip() for field in next(csv.reader([line], delimiter=delimiter, skipinitialspace=True))]
        finish = SAME_FINISH.get(row[2].lower(), row[2].lower()) if len(row) > 2 else ""
        heading, first = first and len(row) > 1 and row[1].lower() == "color", False
        if heading:
            continue
        while len(row) > 3 and not row[-1]:
            row.pop()
        if len(row) != 3 or not row[0]:
            problems.append("line %d: a name, a color and a finish are needed" % number)
        elif not _COLOR.fullmatch(row[1]):
            problems.append("line %d: the color must be written #RRGGBB" % number)
        elif finish not in FINISHES:
            problems.append("line %d: the finish must be %s" % (number, ", ".join(FINISHES)))
        elif row[0].lower() in names:
            problems.append("line %d: the name %s is used twice" % (number, row[0]))
        else:
            names.add(row[0].lower())
            filaments.append(Filament(row[0], row[1].upper(), finish))
    return tuple(filaments), problems


def _text_of(path: Path) -> str:
    data = Path(path).read_bytes()
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:                           # a spreadsheet of Windows
        return data.decode("cp1252", errors="replace")


def load_library(sample: Path, user: Path | None = None) -> Library:
    """The user's file when it is there and holds a filament, else the sample."""
    problems = []
    if user is not None and Path(user).exists():
        try:
            filaments, problems = parse_library(_text_of(user))
        except (OSError, csv.Error) as e:
            filaments, problems = (), [str(e)]
        if filaments:
            return Library(filaments, True, tuple(problems))
        problems.append("no usable line in %s, the sample is used" % Path(user).name)
    filaments, more = parse_library(_text_of(sample))
    return Library(filaments, False, tuple(problems + more))


def oklab(color: str) -> tuple:
    """(L, a, b) in OKLab of "#RRGGBB": distances in it are near to how different colors look."""
    r, g, b = (int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    r, g, b = (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in (r, g, b))
    long = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    medium = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    short = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    return (0.2104542553 * long + 0.7936177850 * medium - 0.0040720468 * short,
            1.9779984951 * long - 2.4285922050 * medium + 0.4505937099 * short,
            0.0259040371 * long + 0.7827717662 * medium - 0.8086757660 * short)


def oklch(color: str) -> tuple:
    """(lightness 0-1, chroma, hue in degrees)."""
    light, a, b = oklab(color)
    return light, math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360


def difference(first: str, second: str) -> float:
    return math.dist(oklab(first), oklab(second))


def is_neutral(color: str) -> bool:
    return oklch(color)[1] < NEUTRAL_CHROMA


def vividness(color: str) -> frozenset:
    """The kinds of vividness of a color; none for a white, a grey or a black."""
    light, chroma, hue = oklch(color)
    if chroma < NEUTRAL_CHROMA:
        return frozenset()
    out = set()
    if chroma >= VIVID_CHROMA:
        out.add("vivid")
    elif light >= PASTEL_LIGHT:
        out.add("pastel")
    elif light >= MUTED_LIGHT:
        out.add("muted")
    if light < DEEP_LIGHT:
        out.add("deep")
    if EARTH_HUES[0] <= hue <= EARTH_HUES[1] and EARTH_LIGHT[0] <= light <= EARTH_LIGHT[1] and chroma < EARTH_CHROMA:
        out.add("earthy")
    return frozenset(out)


def suits(filament: Filament, kind: str) -> bool:
    """Whether the filament may be in a swatch of this vividness."""
    return kind == "any" or is_neutral(filament.color) or kind in vividness(filament.color)


# ---------------------------------------------------------------- the paint colors of the backing

BACKINGS = ("white", "black", "harmony light", "harmony dark", "contrast light", "contrast dark")
BACKING_LIGHT = (0.90, 0.04)    # lightness and chroma of a pale tint
BACKING_DARK = (0.30, 0.06)     # and of a deep shade
HUE_NEAR = 40.0                 # degrees: filaments this near in hue count together towards the main hue
WARM_HUE, COOL_HUE = 70.0, 250.0        # for a swatch without any hue


@dataclass(frozen=True)
class Backing:
    choice: str                 # one of BACKINGS: its place in the list, whatever the swatch
    name: str
    color: str


def screen_color(light: float, chroma: float, hue: float) -> str:
    """"#RRGGBB" of a color given in OKLCH; one that a screen cannot show loses chroma, not hue."""
    while True:
        a, b = chroma * math.cos(math.radians(hue)), chroma * math.sin(math.radians(hue))
        long = (light + 0.3963377774 * a + 0.2158037573 * b) ** 3
        medium = (light - 0.1055613458 * a - 0.0638541728 * b) ** 3
        short = (light - 0.0894841775 * a - 1.2914855480 * b) ** 3
        rgb = (4.0767416621 * long - 3.3077115913 * medium + 0.2309699292 * short,
               -1.2684380046 * long + 2.6097574011 * medium - 0.3413193965 * short,
               -0.0041960863 * long - 0.7034186147 * medium + 1.7076127310 * short)
        if chroma < 0.001 or all(-0.0001 <= v <= 1.0001 for v in rgb):
            break
        chroma *= 0.95
    rgb = (min(max(v, 0.0), 1.0) for v in rgb)
    return "#" + "".join("%02X" % round(255 * (12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055)) for v in rgb)


def main_hue(filaments) -> float | None:
    """The hue where the swatch has most color: the chroma of the filaments near in hue adds up. None without any hue."""
    hued = [(chroma, hue) for _, chroma, hue in sorted(oklch(f.color) for f in filaments) if chroma >= NEUTRAL_CHROMA]
    if not hued:
        return None
    groups = [[(c, h) for c, h in hued if _hue_gap(h, middle) <= HUE_NEAR] for _, middle in hued]
    best = max(groups, key=lambda g: sum(c for c, _ in g))
    x = sum(c * math.cos(math.radians(h)) for c, h in best)
    y = sum(c * math.sin(math.radians(h)) for c, h in best)
    return math.degrees(math.atan2(y, x)) % 360


def backings(filaments) -> tuple:
    """The six paint colors that go with a swatch, always in the order of BACKINGS."""
    main = main_hue(filaments)
    if main is None:
        hues, names = (WARM_HUE, COOL_HUE), ("Warm light", "Warm dark", "Cool light", "Cool dark")
    else:
        hues, names = (main, (main + 180) % 360), ("Harmony light", "Harmony dark", "Contrast light", "Contrast dark")
    shades = [screen_color(light, chroma, hue) for hue in hues for light, chroma in (BACKING_LIGHT, BACKING_DARK)]
    return tuple(Backing(*entry) for entry in zip(BACKINGS, ("White", "Black") + names, ("#FFFFFF", "#000000", *shades)))


def backing_of(filaments, choice: str) -> Backing:
    """The paint color at this place of the list; white for a choice there is not."""
    found = backings(filaments)
    return next((b for b in found if b.choice == choice), found[0])


# ---------------------------------------------------------------- swatches

APART = 0.07                    # the least difference between two colors of a swatch
NEAR = 0.12                     # the largest difference between a color a theme wishes and the filament that stands for it
WINDOW = 40.0                   # degrees of hue either side of a family
NARROW = 22.0                   # the same for the shades of one hue

# nature: name and the colors it wishes, the most telling first
THEMES = (
    ("Forest", "#24503A #6C7B3A #4E3B2C #93A98C #A86B34 #EFE6D2"),
    ("Deep forest", "#16382E #24503A #4E3B2C #6C7B3A #1B2547 #93A98C"),
    ("Moss", "#6C7B3A #93A98C #7E7A34 #4E3B2C #C3DA3D #C9CDD0"),
    ("Fern", "#4F9A45 #24503A #8CC43C #BCE4C6 #6C7B3A #EFE6D2"),
    ("Meadow", "#8CC43C #F5DF4D #4F9A45 #F4F4F0 #6FB1E4 #D9808F"),
    ("Autumn leaves", "#A8481F #E48A1D #8E3B2E #C9972B #6B4A38 #7E7A34"),
    ("Spring blossom", "#F1CBCB #BCE4C6 #D9808F #F7E7A1 #93A98C #F4F4F0"),
    ("Coral reef", "#F26B5B #2FBFB3 #F39A87 #14606E #F5BB1E #B06AB3"),
    ("Coral", "#F26B5B #F39A87 #F8C3A4 #B5563C #D9808F #EFE6D2"),
    ("Lagoon", "#2FBFB3 #9ADBD3 #14606E #EFE6D2 #168C8C #6FB1E4"),
    ("Ocean depths", "#223A66 #14606E #2456B0 #1B2547 #168C8C #9ADBD3"),
    ("Sea foam", "#9ADBD3 #F4F4F0 #BCE4C6 #168C8C #BBD7EC #93A98C"),
    ("Shoreline", "#D9C3A0 #6FB1E4 #EFE6D2 #4F6F93 #9ADBD3 #7C7A73"),
    ("Desert dunes", "#D9C3A0 #C8A276 #A86B34 #EFE6D2 #B5563C #6B4A38"),
    ("Red canyon", "#B5563C #8E3B2E #C8A276 #A8481F #6B4A38 #F8C3A4"),
    ("Savanna", "#C9972B #C8A276 #7E7A34 #6B4A38 #E48A1D #EFE6D2"),
    ("Mountains", "#56646E #9A9C9E #F4F4F0 #24503A #4F6F93 #4E3B2C"),
    ("Glacier", "#BBD7EC #F4F4F0 #6FB1E4 #4F6F93 #9ADBD3 #C9CDD0"),
    ("Snow peak", "#F4F4F0 #56646E #BBD7EC #223A66 #9A9C9E #C9CDD0"),
    ("Volcano", "#141516 #D7342A #EE6B1F #6E1F33 #33363A #F5BB1E"),
    ("Slate and stone", "#56646E #7C7A73 #C9CDD0 #33363A #9A9C9E #B08A6A"),
    ("Sunset", "#EE6B1F #B72C62 #F5BB1E #5B2C5E #F26B5B #223A66"),
    ("Dawn", "#F8C3A4 #B9A8DC #F7E7A1 #D9808F #BBD7EC #6D4A9E"),
    ("Night sky", "#1B2547 #223A66 #5B2C5E #F5DF4D #6D4A9E #C9CDD0"),
    ("Aurora", "#2FBFB3 #6D4A9E #8CC43C #1B2547 #C93C8E #9ADBD3"),
    ("Lavender field", "#B9A8DC #6D4A9E #93A98C #D6C6E4 #5B2C5E #C9972B"),
    ("Rose garden", "#D9808F #B3202E #F1CBCB #24503A #B72C62 #93A98C"),
    ("Poppy field", "#D7342A #4F9A45 #F5BB1E #141516 #EE6B1F #C3DA3D"),
    ("Orchid", "#B06AB3 #C93C8E #D6C6E4 #5B2C5E #4F9A45 #F4F4F0"),
    ("Sunflower", "#F5BB1E #6B4A38 #F5DF4D #4F9A45 #E48A1D #24503A"),
    ("Cherry blossom", "#F1CBCB #D9808F #F4F4F0 #6B4A38 #F39A87 #93A98C"),
    ("Wildflowers", "#C93C8E #F5BB1E #2456B0 #4F9A45 #D7342A #B9A8DC"),
    ("Mushroom", "#B08A6A #EFE6D2 #6B4A38 #C8A276 #B5563C #7C7A73"),
    ("Lichen", "#93A98C #C3DA3D #9A9C9E #C9972B #6C7B3A #C9CDD0"),
    ("Tropical bird", "#168C8C #F5BB1E #D7342A #2456B0 #4F9A45 #EE6B1F"),
    ("Beach", "#EFE6D2 #2FBFB3 #D9C3A0 #F26B5B #6FB1E4 #C8A276"),
    ("Bamboo", "#C3DA3D #7E7A34 #D9C3A0 #4F9A45 #6B4A38 #F7E7A1"),
    ("Winter forest", "#16382E #F4F4F0 #56646E #4E3B2C #BBD7EC #93A98C"),
)

# after the palettes of painters, as one remembers their pictures, not measured from them
ARTISTS = (
    ("Monet water lilies", "#6F8FB8 #7FA58A #B9A8DC #2F5D62 #E7B7C8 #EFE6D2"),
    ("Van Gogh sunflowers", "#F2BE22 #D9901E #8A6A1F #6C7B3A #F7E7A1 #6B4A38"),
    ("Van Gogh starry night", "#1B2F66 #3F6CB4 #F5D547 #141F33 #7FA9C9 #E9E3B0"),
    ("Vermeer", "#2B4C9B #E3C463 #EFE6D2 #6B4A38 #9A3B30 #7C8B7A"),
    ("Rembrandt", "#3B2A20 #8A5A2B #C9972B #7E2F25 #D9C3A0 #141516"),
    ("Klimt gold", "#C9A23C #6B4A38 #E8D39A #2F6B5A #9A3B30 #141516"),
    ("Mondrian", "#D7342A #2456B0 #F5D21E #F4F4F0 #A9C4E8 #7C7A73"),
    ("Matisse cut-outs", "#2456B0 #EE6B1F #3C9A47 #D6408A #F5D21E #141516"),
    ("Picasso blue period", "#1F3A5F #4F6F93 #7FA9C9 #2F5D62 #BBD7EC #141F33"),
    ("Picasso rose period", "#D9808F #C8846B #EBC3B0 #A86B5A #D9C3A0 #7C8B9A"),
    ("Hokusai great wave", "#1F3A6E #4F7FB0 #EFE6D2 #9BC3D9 #C8A276 #33363A"),
    ("Cezanne Provence", "#C8793F #7E9A6A #5B7FA6 #D9C3A0 #4E6B45 #A8481F"),
    ("Gauguin Tahiti", "#D9542B #E5A21E #2F7F6B #8E3B6E #4F9A45 #6B4A38"),
    ("Turner skies", "#F0B860 #E8D9B0 #C8793F #8FA6BC #A86B34 #5E6B7A"),
    ("Kandinsky", "#2456B0 #D7342A #F5BB1E #6D4A9E #2FBFB3 #141516"),
    ("Klee magic squares", "#C8643C #E0A83C #7E9A6A #8A5A7A #4F6F93 #D9C3A0"),
    ("O'Keeffe desert", "#C66A4A #EBC3B0 #8FB3D0 #A8481F #EFE6D2 #7C8B7A"),
    ("Rothko", "#8E2F2A #D9601E #5B1F33 #E89A3C #3B2A20 #B5563C"),
    ("Frida Kahlo", "#1F5FAE #D6408A #2F7F4F #E5A21E #C0392B #6D4A9E"),
    ("Botticelli", "#E8C9B0 #7FA58A #C9A23C #8FB3D0 #B5563C #EFE6D2"),
    ("Degas dancers", "#E7B7C8 #9ADBD3 #D9808F #F0D9A8 #6F8FB8 #8A6A5A"),
    ("Toulouse-Lautrec posters", "#C0392B #E5A21E #141516 #D9C3A0 #3F6B5A #8E3B2E"),
    ("Munch The Scream", "#D9542B #2F4A6E #E89A3C #4E6B5A #8A5A2B #141516"),
    ("Hopper", "#2F6B5A #B5563C #E3C463 #1F3A5F #D9C3A0 #7C7A73"),
)

# after the colors a time is remembered by
PERIODS = (
    ("Ancient Egypt", "#1F5FAE #C9A23C #2FA39A #A8481F #D9C3A0 #141516"),
    ("Pompeii", "#9E2B22 #D9901E #3B2A20 #6C7B5A #EFE6D2 #4F6F93"),
    ("Byzantine mosaic", "#C9A23C #1F3A6E #7E2F5A #2F6B5A #9A3B30 #EFE6D2"),
    ("Medieval manuscript", "#2B3F9B #B3202E #C9A23C #2F7F4F #E8DDC0 #5B2C5E"),
    ("Renaissance", "#8E3B2E #2F5D45 #C9972B #2F4A7E #D9C3A0 #6B4A38"),
    ("Baroque", "#5B1F2A #C9A23C #1F3A3F #8A5A2B #E8D9B0 #141516"),
    ("Rococo", "#F1CBCB #BBD7EC #BCE4C6 #F7E7A1 #D6C6E4 #C9A23C"),
    ("Victorian", "#5B2C3F #2F4A3A #8A6A2B #4A3B6E #B08A6A #1F2A44"),
    ("Arts and Crafts", "#6C7B3A #A8603C #C9972B #3F5F6B #D9C3A0 #5B3A2E"),
    ("Art Nouveau", "#7E9A6A #C8A24B #8A5A7A #2F6B6B #E8D9C0 #B5563C"),
    ("Bauhaus", "#D7342A #F5BB1E #1F4FA0 #141516 #EFE6D2 #9A9C9E"),
    ("Art Deco", "#C9A23C #141516 #14606E #7E1F33 #EFE6D2 #2F6B5A"),
    ("Fifties diner", "#7FD1C4 #E0525A #F4F4F0 #F5C6CB #F7E08A #33363A"),
    ("Mid-century modern", "#C9972B #2F7F7F #C8643C #6C7B3A #EFE6D2 #6B4A38"),
    ("Sixties pop", "#E8328C #F5D21E #1FA6D9 #EE6B1F #6DBF3C #6D4A9E"),
    ("Seventies earth", "#C85A1E #D9A21E #6B4A28 #7E7A34 #E8D39A #9A3B22"),
    ("Eighties neon", "#FF2E9A #1FD9D9 #7B3FE4 #F5F01E #2B6BFF #141516"),
    ("Nineties grunge", "#5E6B4A #7E3B3F #4F5F73 #8A7A5A #33363A #B0A58A"),
    ("Scandinavian", "#E8E4DA #8FA6B5 #C8A276 #5E6368 #D9A79A #93A98C"),
)

# the groups of themes, in the order of the list
THEME_GROUPS = (("Nature", THEMES), ("Artists", ARTISTS), ("Periods", PERIODS))

# the hue families of the harmonies: name, plural, hue in OKLCH, the lightness range of its members
FAMILIES = (("red", "reds", 27.0, (0.0, 1.0)), ("orange", "oranges", 55.0, (0.55, 1.0)), ("yellow", "yellows", 95.0, (0.0, 1.0)),
            ("green", "greens", 140.0, (0.0, 1.0)), ("teal", "teals", 195.0, (0.0, 1.0)), ("blue", "blues", 258.0, (0.0, 1.0)),
            ("purple", "purples", 308.0, (0.0, 1.0)), ("pink", "pinks", 355.0, (0.0, 1.0)), ("brown", "browns", 55.0, (0.0, 0.58)))


@dataclass(frozen=True)
class Swatch:
    name: str
    group: str                  # "Nature", "Artists", "Periods", "Harmonies" or "Filaments"
    filaments: tuple            # from light to dark


@dataclass(frozen=True)
class SwatchList:
    swatches: tuple
    count: int                  # colors in every swatch; less than asked when the filaments do not allow it
    asked: int


def _ordered(filaments) -> tuple:
    return tuple(sorted(filaments, key=lambda f: (-oklab(f.color)[0], f.name)))


def _may_join(filament: Filament, taken: list) -> bool:
    """Visibly different from the colors taken, and not a second white, grey or black."""
    if is_neutral(filament.color) and any(is_neutral(t.color) for t in taken):
        return False
    return all(difference(filament.color, t.color) >= APART for t in taken)


def _shifted(color: str, kind: str) -> tuple:
    """The OKLab of a wished color, moved towards the chosen vividness: its hue stays."""
    light, chroma, hue = oklch(color)
    if chroma >= NEUTRAL_CHROMA:
        if kind == "pastel":
            light, chroma = 0.80 + 0.12 * light, min(chroma * 0.6, 0.10)
        elif kind == "vivid":
            chroma = max(chroma * 1.4, 0.15)
        elif kind == "deep":
            light, chroma = 0.22 + 0.35 * light, max(chroma, 0.06)
        elif kind == "muted":
            light, chroma = 0.45 + 0.35 * light, min(chroma * 0.6, 0.09)
        elif kind == "earthy":
            light, chroma = 0.30 + 0.45 * light, min(chroma * 0.7, 0.11)
    return light, chroma * math.cos(math.radians(hue)), chroma * math.sin(math.radians(hue))


def _theme(wishes: str, pool: list, count: int, kind: str) -> list | None:
    """A filament for each of the first `count` wishes, or None when one cannot be met."""
    taken = []
    for wish in wishes.split()[:count]:
        goal = _shifted(wish, kind)
        near = [(math.dist(goal, oklab(f.color)), f.name, f) for f in pool if _may_join(f, taken)]
        if not near or min(near)[0] > NEAR:
            return None
        taken.append(min(near)[2])
    return taken


def _hue_gap(first: float, second: float) -> float:
    return abs((first - second + 180) % 360 - 180)


def _members(pool: list, hue: float, window: float, lights: tuple) -> list:
    out = []
    for f in pool:
        light, chroma, own = oklch(f.color)
        if chroma >= NEUTRAL_CHROMA and _hue_gap(own, hue) <= window and lights[0] <= light <= lights[1]:
            out.append(f)
    return out


def _spread(members: list, hue: float, count: int, taken: list) -> list:
    """Up to `count` more of the members, each as different as can be from those taken; the first is the most typical."""
    out = []
    while len(out) < count:
        free = [f for f in members if _may_join(f, taken + out)]
        if not free:
            break
        if taken or out:
            best = max(free, key=lambda f: (min(difference(f.color, t.color) for t in taken + out), f.name))
        else:
            best = min(free, key=lambda f: (_hue_gap(oklch(f.color)[2], hue) / 90 - oklch(f.color)[1], f.name))
        out.append(best)
    return out


def _completed(taken: list, pool: list, count: int) -> list | None:
    """The swatch, with one white, grey or black added when it is one color short; None when it stays short."""
    if len(taken) == count - 1 and taken:
        greys = [f for f in pool if is_neutral(f.color) and _may_join(f, taken)]
        if greys:
            middle = sum(oklab(t.color)[0] for t in taken) / len(taken)           # the grey that sits best with them
            taken = taken + [min(greys, key=lambda f: (abs(oklab(f.color)[0] - middle), f.name))]
    return taken if len(taken) == count else None


def _harmonies(pool: list, count: int):
    """(name, filaments) of every recipe around every hue family that the pool can make."""
    def shares(parts):
        return [count // parts + (i < count % parts) for i in range(parts)]

    recipes = (("Neighbouring {many}", ((0, count),), WINDOW),
               ("{Many} and opposite", tuple(zip((0, 180), shares(2))), WINDOW),
               ("{Many}, three hues", tuple(zip((0, 120, 240), shares(3))) if count >= 3 else (), WINDOW),
               ("Shades of {one}", ((0, count),), NARROW),
               ("{Many} with an accent", ((0, count - 1), (180, 1)), WINDOW))
    for pattern, parts, window in recipes:
        for one, many, hue, lights in FAMILIES:
            taken = []
            for turn, wanted in parts:
                limits = lights if turn == 0 else (0.0, 1.0)
                got = _spread(_members(pool, (hue + turn) % 360, window, limits), (hue + turn) % 360, wanted, taken)
                if not got:                                       # a hue of the recipe is not there at all
                    taken = []
                    break
                taken += got
            full = _completed(taken, pool, count)
            if full:
                yield pattern.format(one=one, many=many, Many=many.capitalize()), full


def _of_count(pool: list, count: int, kind: str) -> list:
    if count == 1:
        by_hue = sorted(pool, key=lambda f: (is_neutral(f.color), 0 if is_neutral(f.color) else (oklch(f.color)[2] - 10) % 360,
                                             -oklab(f.color)[0], f.name))
        return [Swatch(f.name, "Filaments", (f,)) for f in by_hue]
    made = [(name, group, _theme(wishes, pool, count, kind)) for group, themes in THEME_GROUPS for name, wishes in themes]
    made += [(name, "Harmonies", taken) for name, taken in _harmonies(pool, count)]
    out, seen = [], set()
    for name, group, taken in made:
        if taken is None:
            continue
        key = frozenset(f.name for f in taken)
        if key not in seen:
            seen.add(key)
            out.append(Swatch(name, group, _ordered(taken)))
    return out


def swatches(filaments, count: int, kind: str, finish: str) -> SwatchList:
    """Every swatch of `count` colors that the filaments of this finish and vividness make, nature, artists and periods first; nothing is drawn at
    random. When there is none of that count, those of the largest count that gives any."""
    pool = sorted((f for f in filaments if f.finish == finish and suits(f, kind)), key=lambda f: f.name)
    for n in range(count, 0, -1):
        found = _of_count(pool, n, kind)
        if found:
            return SwatchList(tuple(found), n, count)
    return SwatchList((), 0, count)


def chosen(found: SwatchList, name: str) -> Swatch | None:
    """The swatch of this name, else the first one; None when there is none."""
    return next((s for s in found.swatches if s.name == name), found.swatches[0] if found.swatches else None)


# ---------------------------------------------------------------- the color of every element

CHORDS = 8                      # of a curved piece of the outline of an element


@dataclass(frozen=True)
class ColorMap:
    x0: float
    y0: float
    step: float
    cols: int
    rows: int
    index: tuple                # of every point, row by row: the number of its color in the swatch, -1 outside the contour
    colors: tuple               # of every region: the number of its color
    count: int

    def color_at(self, x: float, y: float) -> int:
        col, row = math.floor((x - self.x0) / self.step), math.floor((y - self.y0) / self.step)
        if not (0 <= col < self.cols and 0 <= row < self.rows):
            return -1
        return self.index[row * self.cols + col]


def _region_colors(regions: int, touching, count: int, rng: random.Random) -> list:
    """A color for every region: one its neighbours do not have when there is one, and of those the least used, so that every
    color is used."""
    near = [set() for _ in range(regions)]
    for a, b in touching:
        near[a].add(b)
        near[b].add(a)
    out, used = [None] * regions, [0] * count
    order = sorted(range(regions), key=lambda _: rng.random())
    for region in order:
        beside = Counter(out[other] for other in near[region] if out[other] is not None)
        # an unused color first (no neighbour can have it), then the fewest neighbours of it, then the least used
        best = min(range(count), key=lambda c: (used[c] > 0, beside[c], used[c], rng.random()))
        out[region] = best
        used[best] += 1
    return out


def plan_color_map(contour_beziers, style: str, regions: int, count: int, seed: int) -> ColorMap:
    """The inside of the contour in regions of this style (those of the height map, with hard edges), each in one of `count`
    colors; at least as many regions as colors."""
    regions = max(regions, count)
    rng = random.Random(seed)
    r = plan_regions(contour_beziers, style, regions, rng)
    given = _region_colors(regions, sorted(r.touching), count, rng)
    return ColorMap(r.x0, r.y0, r.step, r.cols, r.rows, tuple(given[n] if n >= 0 else -1 for n in r.region), tuple(given), count)


def _most_of(element, m: ColorMap) -> int:
    poly = flatten(element.pieces, CHORDS)
    ys = [p[1] for p in poly]
    found = Counter()
    first = max(math.ceil((min(ys) - m.y0) / m.step - 0.5), 0)
    last = min(math.floor((max(ys) - m.y0) / m.step - 0.5), m.rows - 1)
    for row in range(first, last + 1):
        for a, b in _spans(poly, m.y0 + (row + 0.5) * m.step):
            start = max(math.ceil((a - m.x0) / m.step - 0.5), 0)
            end = min(math.floor((b - m.x0) / m.step - 0.5), m.cols - 1)
            if end >= start:
                found.update(m.index[row * m.cols + start:row * m.cols + end + 1])
    del found[-1]
    if found:
        return max(sorted(found), key=found.__getitem__)
    cx, cy = element.centre                                    # smaller than the grid: the nearest point that has a color
    nearest = min((i for i, v in enumerate(m.index) if v >= 0),
                  key=lambda i: (m.x0 + (i % m.cols + 0.5) * m.step - cx) ** 2 + (m.y0 + (i // m.cols + 0.5) * m.step - cy) ** 2)
    return m.index[nearest]


def by_map(elements, color_map: ColorMap) -> tuple:
    """Of every element the color that covers most of it."""
    return tuple(_most_of(e, color_map) for e in elements)


def bands(values, count: int) -> tuple:
    """Of every value its band, when the range from the lowest to the highest is cut in `count` equal ones; all in the first
    when they are equal."""
    if not values:
        return ()
    low, high = min(values), max(values)
    if high - low < 1e-6:
        return (0,) * len(values)
    return tuple(min(count - 1, int((v - low) / (high - low) * count + 1e-9)) for v in values)


def element_colors(elements, count: int, basis: str, *, color_map: ColorMap | None = None, order: str = COLOR_ORDERS[0],
                   curve: tuple = (False, 0, 0, 0)) -> tuple:
    """Of every element (with its height) the number of its color in a swatch of `count` colors, 0 the lightest.
    color_map: for the basis "color map". curve: (curving on, curve seed, amount, randomness), for the basis "curving"."""
    if count <= 1 or not elements:
        return (0,) * len(elements)
    if basis == "color map":
        return by_map(elements, color_map)
    if basis == "height":
        values = [e.height for e in elements]
    else:
        on, seed, amount, randomness = curve
        values = [asked(seed, e.number, amount, randomness, 0.0)[0] if on else 0.0 for e in elements]
    found = bands(values, count)
    return tuple(count - 1 - i for i in found) if order == COLOR_ORDERS[1] else found


def one_color_note(basis: str, found: tuple, curving: bool) -> str:
    """Why every element has the same color although the basis should tell them apart; "" when they differ or need not."""
    if len(set(found)) != 1 or len(found) < 2 or basis == "color map":
        return ""
    if basis == "height":
        return "one color: all elements have the same height"
    return "one color: " + ("every element asks for the same curve" if curving else "curving is off")


# ---------------------------------------------------------------- the chosen filaments, for the generators and the files

DARK_INK, LIGHT_INK = "#1F2A30", "#FFFFFF"


def encode_filaments(filaments) -> str:
    """The filaments of a swatch as one text; "" for none."""
    return json.dumps([[f.name, f.color, f.finish] for f in filaments], separators=(",", ":")) if filaments else ""


def decode_filaments(text: str) -> tuple:
    """The filaments of such a text; raises ValueError for anything else."""
    if not text:
        return ()
    rows = json.loads(text)
    if not isinstance(rows, list) or not all(
            isinstance(r, list) and len(r) == 3 and all(isinstance(v, str) for v in r) and _COLOR.fullmatch(r[1])
            and r[2] in FINISHES for r in rows):
        raise ValueError("not a list of filaments")
    return tuple(Filament(name, color.upper(), finish) for name, color, finish in rows)


def painted(paint: dict, contour_beziers, elements) -> tuple:
    """The filament of every element (with its height). paint: "filaments" (as encode_filaments writes them), "by", and for
    their basis "order", "style", "regions", "seed", "curve" (on, seed, amount, randomness)."""
    swatch = decode_filaments(paint["filaments"])
    color_map = None
    if len(swatch) > 1 and paint["by"] == "color map":
        color_map = plan_color_map(contour_beziers, paint["style"], paint["regions"], len(swatch), paint["seed"])
    found = element_colors(elements, len(swatch), paint["by"], color_map=color_map, order=paint["order"],
                           curve=tuple(paint["curve"]))
    return tuple(swatch[i] for i in found)


def letter(i: int) -> str:
    """The letter of the i-th color of a swatch, the same on the drawing, in the element list and in the color match file."""
    return chr(ord("A") + i)


def letters_of(swatch, filaments) -> tuple:
    """The letter of every filament of `filaments` (those of the elements), by its place in the swatch."""
    return tuple(letter(swatch.index(f)) for f in filaments)


def list_text(elements, filaments, swatch, extra=()) -> str:
    """The list of which element is printed in which filament, as the text of a CSV file; swatch: the filaments in the order of
    their letters; extra: lines after the elements, for the other surfaces (what, name, color, finish)."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(("element", "letter", "filament", "color", "finish"))
    for e, f in sorted(zip(elements, filaments), key=lambda pair: pair[0].number):
        writer.writerow((e.number, letter(swatch.index(f)), f.name, f.color, f.finish))
    writer.writerows((what, "", *rest) for what, *rest in extra)
    return out.getvalue()


def ink(color: str) -> str:
    """The color of a number written on this color."""
    return LIGHT_INK if oklab(color)[0] < 0.62 else DARK_INK
