"""Writes app/assets/filaments.csv, the standard colors of the framed art: generic colors, of no manufacturer, over the whole
spectrum in every vividness and shininess. Real filaments that come near them are in app/assets/filament_database.xlsx.

    .venv\\Scripts\\python tools/make_filaments.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core.colors import FINISHES, oklch, screen_color  # noqa: E402

# hue in OKLCH, and the lightness at which the hue is at its most vivid
HUES = (("red", 27, 0.57), ("coral", 40, 0.70), ("orange", 55, 0.72), ("amber", 75, 0.80), ("yellow", 100, 0.91),
        ("lime", 125, 0.83), ("green", 145, 0.66), ("teal", 180, 0.75), ("cyan", 220, 0.76), ("blue", 262, 0.52),
        ("violet", 298, 0.52), ("magenta", 340, 0.60), ("rose", 8, 0.64))
# vividness -> (lightness, chroma); None: the lightness of the hue
LEVELS = (("pastel", 0.87, 0.075), ("vivid", None, 0.22), ("muted", 0.63, 0.070), ("deep", 0.38, 0.095))
# name -> (lightness, chroma, hue)
EARTHS = (("terracotta", 0.60, 0.115, 40), ("brick", 0.47, 0.115, 32), ("rust", 0.55, 0.130, 47), ("clay", 0.66, 0.080, 52),
          ("caramel", 0.62, 0.110, 62), ("sand", 0.71, 0.062, 80), ("ochre", 0.70, 0.125, 78), ("mustard", 0.71, 0.124, 90),
          ("olive", 0.56, 0.095, 112), ("moss", 0.50, 0.085, 122), ("brown", 0.43, 0.070, 55), ("bark", 0.33, 0.040, 62))
NEUTRALS = (("white", "#F7F7F5"), ("ivory", "#F0E9D8"), ("light grey", "#CACCCE"), ("grey", "#8E9092"), ("slate grey", "#5E6368"),
            ("charcoal", "#35383B"), ("black", "#141516"))
# the colors of metals, which shine: name -> color
METALS = {"silk": (("gold", "#D6AC45"), ("rose gold", "#D69A8C"), ("copper", "#B96E45"), ("bronze", "#8C6B3F"),
                   ("silver", "#BEC2C8")),
          "metallic": (("gold", "#C9A23C"), ("rose gold", "#C98C80"), ("copper", "#AE6540"), ("bronze", "#7F6038"),
                       ("brass", "#AD9654"), ("silver", "#ADB1B7"), ("gunmetal", "#4B5159"))}
# finish -> (added to the lightness, factor of the chroma): the finishes stay apart a little, as filaments do
SHADE = {"matte": (0.0, 0.95), "normal": (0.012, 1.0), "silk": (0.024, 0.93), "metallic": (-0.022, 0.90)}


def palette() -> list:
    """(name, color, finish) of every standard color."""
    out = []
    for finish in FINISHES:
        lift, strength = SHADE[finish]

        def add(name, color):
            out.append(("%s %s" % (finish.capitalize(), name), color, finish))

        for level, light, chroma in LEVELS:
            for hue, angle, own in HUES:
                add("%s %s" % (level, hue), screen_color((light or own) + lift, chroma * strength, angle))
        for name, light, chroma, angle in EARTHS:
            add("earthy %s" % name, screen_color(light + lift, chroma * strength, angle))
        for name, color in NEUTRALS:
            light, chroma, angle = oklch(color)
            add(name, screen_color(min(max(light + lift, 0.0), 0.995), chroma, angle) if lift else color)
        for name, color in METALS.get(finish, ()):
            add(name, color)
    return out


def text() -> str:
    head = ["# Standard colors, of no manufacturer: replace with your own filaments in filaments.csv of the settings folder.",
            "# metallic stands for metallic and glitter. Written by tools/make_filaments.py.", "name,color,finish"]
    return "\n".join(head + ["%s,%s,%s" % entry for entry in palette()]) + "\n"


if __name__ == "__main__":
    (ROOT / "app" / "assets" / "filaments.csv").write_text(text(), encoding="utf-8", newline="\n")
    print(len(palette()), "colors written")
