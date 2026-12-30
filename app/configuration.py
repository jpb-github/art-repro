"""The configuration file (configuration.json) that "Generate" keeps beside its files: the form as typed, also the settings that
do not apply, and the outputs that were checked; read back by "File > Load configuration...". No Qt is used here."""
import json
import os
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from app.about import APP_NAME, read_version
from app.outputs import CHOICES
from core.catalogue import get_part
from core.params import normalise_values

NAME = "configuration.json"
DERIVED = ("swatch_filaments",)          # follows from the swatch and the filament library, not from the user


class ConfigurationError(Exception):
    """The file cannot be read or is not a configuration of this application."""


@dataclass(frozen=True)
class Configuration:
    values: dict                 # name -> value as the form takes it; a setting that is missing or refused is not in it
    outputs: tuple               # keys of app.outputs.CHOICES
    notes: tuple                 # what of the file could not be taken


def _params() -> tuple:
    return get_part("framed_art_front").params


def _spelled(p, value):
    """The one spelling of an accepted value ("300" and "300mm", "Flat" and "flat"); raises ValueError for a refused one."""
    if p.kind == "bool" and not isinstance(value, (bool, str)) or p.kind != "bool" and (
            isinstance(value, bool) or not isinstance(value, (str, int, float))):
        raise ValueError("not a value of this setting")
    try:
        return normalise_values((replace(p, when=""),), {p.name: value})[p.name]
    except (TypeError, OverflowError) as e:
        raise ValueError(str(e))


def canonical(values: dict) -> dict:
    """What `values` set, to compare two of them: every setting of the form but the derived ones, a missing one its default."""
    out = {}
    for p in _params():
        if p.name in DERIVED:
            continue
        value = values.get(p.name, p.default)
        try:
            out[p.name] = _spelled(p, value)
        except ValueError:
            out[p.name] = str(value)
    return out


def write(path, values: dict, outputs: tuple) -> None:
    """Write the file (its folder is made) through a temporary one; raises OSError."""
    path = Path(path)
    data = {"application": APP_NAME, "version": read_version(), "saved": datetime.now().isoformat(sep=" ", timespec="seconds"),
            "outputs": list(outputs), "settings": dict(values)}
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    try:
        temp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def read(path) -> Configuration:
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, RecursionError) as e:
        raise ConfigurationError("%s cannot be read: %s" % (path, e))
    if not (isinstance(data, dict) and data.get("application") == APP_NAME and isinstance(data.get("settings"), dict)
            and isinstance(data.get("outputs"), list)):
        raise ConfigurationError("%s is not a configuration of %s." % (path, APP_NAME))
    settings, known = data["settings"], {p.name: p for p in _params()}
    values, refused = {}, []
    for name, p in known.items():
        if name not in settings:
            continue
        try:
            _spelled(p, settings[name])
        except ValueError:
            refused.append(p.label)
        else:
            values[name] = settings[name]
    unknown = sorted(set(settings) - set(known))
    notes = []
    if unknown:
        notes.append("Unknown settings, left out: %s" % ", ".join(unknown))
    if refused:
        notes.append("Values not accepted, the default is used: %s" % ", ".join(refused))
    keys = [key for key, _ in CHOICES]
    return Configuration(values, tuple(k for k in keys if k in data["outputs"]), tuple(notes))
