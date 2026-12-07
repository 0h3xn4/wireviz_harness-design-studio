# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The optional `config/` folder: team values that the rules need and that no tool may invent.

Files: `derating.json`, `emc.json`, `segregation.json`, `parts.json`. Each holds one JSON object.
`"placeholder": true` in a file says that a person has not reviewed its values yet: the rules
that need them report `not checked` and name the file. A file that is missing is the same as a
file with no values. Nothing here has a built-in default."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

CONFIG_FILES = ("derating", "emc", "segregation", "parts")


class ConfigError(ValueError):
    """A config file cannot be read. The message names the file."""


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
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ConfigError(f"{path.name}: {exc}") from exc
        if not isinstance(data, dict):
            raise ConfigError(f"{path.name}: the file holds one JSON object.")
        placeholder = data.get("placeholder", False)
        if not isinstance(placeholder, bool):
            raise ConfigError(f"{path.name}: placeholder is true or false.")
        files[name] = ConfigFile(name, data, True, placeholder)
    return Config(directory, files)
