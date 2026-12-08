# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The optional `config/` folder: team values that the rules need and that no tool may invent.

Files: `derating.json`, `emc.json`, `segregation.json`, `parts.json`, `plan.json`. Each holds one
JSON object. `"placeholder": true` in a file says that a person has not reviewed its values yet:
the rules that need them report `not checked` and name the file, and the harness plan does not
use it. A file that is missing is the same as a file with no values. Nothing here has a built-in
default.

Two parts are strict, because the harness plan prints them as they are: the `crimp_tool` of a part
in `parts.json` is a text, and `plan.json` holds only `placeholder`, `_sources` and
`label_format` (one of `LABEL_FORMATS`). Anything else there is a `ConfigError`."""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from hds.files import atomic_write, disk_message

CONFIG_FILES = ("derating", "emc", "segregation", "parts", "plan")
# The label formats of the harness plan (`plan.json` `label_format`); the first is the default.
# `sidecar`: the label of the sidecar. `harness_device_connector`: a connector label
# HARNESS:DEVICE:DEVICE CONNECTOR, for example W001:MTQ1:J01.
LABEL_FORMATS = ("sidecar", "harness_device_connector")
PLAN_KEYS = ("placeholder", "_sources", "label_format")


class ConfigError(ValueError):
    """A config file cannot be read. The message names the file (and the line and column)."""


def _json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(
            f"{path.name}, line {exc.lineno}, column {exc.colno}: not valid JSON: {exc.msg}."
        ) from exc
    except UnicodeDecodeError as exc:
        raise ConfigError(f"{path.name}: the file is not UTF-8 text. Save it as UTF-8.") from exc
    except OSError as exc:
        raise ConfigError(disk_message(exc, path, writing=False)) from exc


@dataclass(frozen=True)
class ConfigFile:
    name: str
    data: dict[str, Any] = field(default_factory=dict)
    present: bool = False
    placeholder: bool = False

    @property
    def usable(self) -> bool:
        """True when the file exists and a person has reviewed it."""
        return self.present and not self.placeholder

    def values(self) -> dict[str, Any]:
        return {k: v for k, v in self.data.items() if k != "placeholder"}


@dataclass(frozen=True)
class Config:
    directory: Path | None = None
    files: dict[str, ConfigFile] = field(default_factory=dict)

    def file(self, name: str) -> ConfigFile:
        return self.files.get(name, ConfigFile(name))


def load_config(directory: Path | None) -> Config:
    """The config files of `directory`; an empty `Config` when there is no folder."""
    if directory is None or not directory.is_dir():
        return Config(directory)
    files: dict[str, ConfigFile] = {}
    for name in CONFIG_FILES:
        path = directory / f"{name}.json"
        if not path.is_file():
            files[name] = ConfigFile(name)
            continue
        data = _json(path)
        if not isinstance(data, dict):
            raise ConfigError(f"{path.name}: the file holds one JSON object.")
        placeholder = data.get("placeholder", False)
        if not isinstance(placeholder, bool):
            raise ConfigError(f"{path.name}: placeholder is true or false.")
        if name == "parts":
            _check_parts(path, data)
        elif name == "plan":
            _check_plan(path, data)
        files[name] = ConfigFile(name, data, True, placeholder)
    return Config(directory, files)


def _check_parts(path: Path, data: dict[str, Any]) -> None:
    """The `crimp_tool` of each part is a text that is not empty (or `null`)."""
    parts = data.get("parts")
    if not isinstance(parts, dict):
        return
    for pid, rec in parts.items():
        tool = rec.get("crimp_tool") if isinstance(rec, dict) else None
        if tool is not None and (not isinstance(tool, str) or not tool.strip()):
            raise ConfigError(
                f"{path.name}: parts.{pid}.crimp_tool: give a text that is not empty."
            )


def _check_plan(path: Path, data: dict[str, Any]) -> None:
    unknown = sorted(k for k in data if k not in PLAN_KEYS)
    if unknown:
        raise ConfigError(
            f"{path.name}: {unknown[0]}: unknown key; the keys are {', '.join(PLAN_KEYS)}."
        )
    fmt = data.get("label_format")
    if fmt is not None and fmt not in LABEL_FORMATS:
        raise ConfigError(f"{path.name}: label_format: give one of {', '.join(LABEL_FORMATS)}.")


LIBRARY_FILE = "library.json"
LIBRARY_KEYS = ("placeholder", "folder")


def library_folder(directory: Path | None) -> Path | None:
    """The connector library folder of `config/library.json` (key `folder`; a relative path is
    relative to the config folder). None when there is no config folder, no file, no `folder` or
    a placeholder file. The file is strict: another key, or a `folder` that is not a text, is a
    `ConfigError`. The folder need not exist yet. The file is optional and is not one of
    `CONFIG_FILES`: it tells where the library is and is no input of the rules or the plan."""
    if directory is None:
        return None
    path = Path(directory) / LIBRARY_FILE
    if not path.is_file():
        return None
    data = _json(path)
    if not isinstance(data, dict):
        raise ConfigError(f"{path.name}: the file holds one JSON object.")
    unknown = sorted(k for k in data if k not in LIBRARY_KEYS)
    if unknown:
        raise ConfigError(
            f"{path.name}: {unknown[0]}: unknown key; the keys are {', '.join(LIBRARY_KEYS)}."
        )
    placeholder = data.get("placeholder", False)
    if not isinstance(placeholder, bool):
        raise ConfigError(f"{path.name}: placeholder is true or false.")
    folder = data.get("folder")
    if folder is not None and (not isinstance(folder, str) or not folder.strip()):
        raise ConfigError(f"{path.name}: folder: give the folder as a text that is not empty.")
    if placeholder or folder is None:
        return None
    p = Path(folder.strip())
    return p if p.is_absolute() else Path(directory) / p


def label_format(config: Config) -> str:
    """The label format of the harness plan: `plan.json` `label_format` when a person has reviewed
    the file, else the default (the first of `LABEL_FORMATS`)."""
    f = config.file("plan")
    fmt = f.values().get("label_format") if f.usable else None
    return fmt if isinstance(fmt, str) and fmt in LABEL_FORMATS else LABEL_FORMATS[0]


# ---- writing: an empty folder and the opt-in standard profile ----------------------------------

# The standard profiles that `write_profile` knows. A profile is never applied by default.
PROFILES = ("ecss-q-st-30-11c",)

Q = "ECSS-Q-ST-30-11_"

# Table 6-41 of ECSS-Q-ST-30-11C: derating factor K for a fully loaded bundle, by count of wires
# (n wires use the next listed count).
BUNDLE_K: dict[str, float] = {
    "1": 1, "2": 0.9, "3": 0.81, "4": 0.76, "5": 0.71, "6": 0.66, "7": 0.62, "8": 0.6,
    "9": 0.59, "10": 0.57, "15": 0.49, "25": 0.4, "50": 0.29, "100": 0.21, "200": 0.15,
    "300": 0.12,
}  # fmt: skip
# Table 6-42: additional factor L for partially loaded bundles, by share of wires carrying current.
PARTIAL_L: dict[str, float] = {
    "below_25_percent": 1.2,
    "25_to_50_percent": 1.1,
    "above_50_percent": 1,
}


@dataclass(frozen=True)
class ProfileSetting:
    file: str
    key: str
    value: object
    source: str  # the requirement ID the value comes from
    note: str


# The values of each profile, as the standard states them, each with its requirement ID. The
# grounding of power and return (`power_return_gap_pins`) lives in `segregation.json` here.
PROFILE_SETTINGS: dict[str, tuple[ProfileSetting, ...]] = {
    "ecss-q-st-30-11c": (
        ProfileSetting("derating", "contact_current_factor", 0.5, Q + "0140051",
                       "Table 6-10 current 50 %"),
        ProfileSetting("derating", "connector_voltage_factor_withstand", 0.25, Q + "0140051",
                       "Table 6-10 working voltage: 25 % of the dielectric withstanding voltage"),
        ProfileSetting("derating", "connector_voltage_factor_rated", 0.75, Q + "0140051",
                       "Table 6-10 working voltage: 75 % of the rated voltage, whichever is lower"),
        ProfileSetting("derating", "connector_temperature_margin_c", 30, Q + "0140051",
                       "Table 6-10 maximum operating temperature 30 degC below the maximum rating"),
        ProfileSetting("derating", "rf_power_factor", 0.75, Q + "0140058",
                       "Table 6-11 RF power 75 %"),
        ProfileSetting("derating", "wire_voltage_factor", 0.5, Q + "0140213",
                       "6.32.4 a.1 voltage 50 %"),
        ProfileSetting("derating", "wire_temperature_margin_c", 50, Q + "0140213",
                       "6.32.4 a.2 wire surface temperature 50 degC below the maximum"),
        ProfileSetting("derating", "bundle_factor_by_count", BUNDLE_K, Q + "0140218",
                       "Table 6-41, K for a full bundle; n wires use the next listed count"),
        ProfileSetting("derating", "partial_load_factor", PARTIAL_L, Q + "0140220",
                       "Table 6-42, L for partially loaded bundles (not applied automatically)"),
        ProfileSetting("derating", "max_mating_cycles", 50, Q + "0140056",
                       "6.11.3 e and 6.12.3 c: at most 50 mating and de-mating cycles"),
        ProfileSetting("segregation", "power_return_gap_pins", 1, Q + "0140052",
                       "6.11.3 a: power and return separated by at least one unassigned contact"),
    ),
}  # fmt: skip

SOURCES_KEY = "_sources"  # in a file the profile wrote: key -> "requirement ID: note"


def _read_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    data = _json(path)
    if not isinstance(data, dict):
        raise ConfigError(f"{path.name}: the file holds one JSON object.")
    return data


def write_json(path: Path, data: dict[str, Any]) -> None:
    """A config file as people read it: `placeholder` first, then the keys sorted, UTF-8, with a
    newline at the end (the same bytes for the same data)."""
    ordered: dict[str, Any] = {}
    if "placeholder" in data:
        ordered["placeholder"] = data["placeholder"]
    for key in sorted(k for k in data if k != "placeholder"):
        ordered[key] = data[key]
    text = json.dumps(ordered, indent=2, ensure_ascii=False, sort_keys=False) + "\n"
    atomic_write(path, text, backup=False)


def _carries_values(data: dict[str, Any]) -> bool:
    return any(
        v is not None and v != {} and v != []
        for k, v in data.items()
        if k != "placeholder" and not k.startswith("_")
    )


def init_config(directory: Path) -> list[Path]:
    """Create `directory` and an empty placeholder file (`{"placeholder": true}`) for each of
    `CONFIG_FILES` that is missing. An existing file is never touched. Returns the files written."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for name in CONFIG_FILES:
        path = directory / f"{name}.json"
        if not path.exists():
            write_json(path, {"placeholder": True})
            written.append(path)
    return written


def _settings(name: str) -> tuple[ProfileSetting, ...]:
    if name not in PROFILE_SETTINGS:
        raise ValueError(f"unknown profile {name!r}; choose one of {', '.join(PROFILES)}")
    return PROFILE_SETTINGS[name]


def profile_kept(directory: Path, name: str) -> list[tuple[ProfileSetting, object]]:
    """The values of profile `name` that `write_profile` leaves alone because a person has set
    another value (setting, the person's value), in the order of the profile."""
    directory = Path(directory)
    out: list[tuple[ProfileSetting, object]] = []
    for s in _settings(name):
        current = _read_json(directory / f"{s.file}.json").get(s.key)
        if current is not None and current != s.value:
            out.append((s, current))
    return out


def write_profile(directory: Path, name: str, reviewed: bool = False) -> list[Path]:
    """Apply the opt-in standard profile `name` (one of `PROFILES`) to the config folder.

    `reviewed=False`: each value of the profile is written only where the key is missing or
    `null`. A value a person has already set is KEPT, even when it differs from the standard
    (keep-user-values; `profile_kept` lists those). Each value added is recorded under `_sources`
    with its requirement ID, and every file that gets a value is marked `"placeholder": true`,
    also one that was reviewed before: the new values are not reviewed. A file that gets nothing
    is not written.

    `reviewed=True`: writes no value at all. It records that a person has reviewed the files of
    the profile: `placeholder` becomes false, only for files that exist and carry values.

    Returns the files written, in a stable order."""
    directory = Path(directory)
    settings = _settings(name)
    files = sorted({s.file for s in settings})
    written: list[Path] = []
    if reviewed:
        for fname in files:
            path = directory / f"{fname}.json"
            data = _read_json(path)
            if path.is_file() and _carries_values(data) and data.get("placeholder") is not False:
                data["placeholder"] = False
                write_json(path, data)
                written.append(path)
        return written
    directory.mkdir(parents=True, exist_ok=True)
    for fname in files:
        path = directory / f"{fname}.json"
        data = _read_json(path)
        added = False
        sources = dict(data.get(SOURCES_KEY) or {})
        for s in settings:
            if s.file != fname or data.get(s.key) is not None:
                continue
            data[s.key] = copy.deepcopy(s.value)  # never shared with the table
            sources[s.key] = f"{s.source}: {s.note}"
            added = True
        if added:
            data[SOURCES_KEY] = dict(sorted(sources.items()))
            data["placeholder"] = True  # the values the profile set are not reviewed
            write_json(path, data)
            written.append(path)
    return written
