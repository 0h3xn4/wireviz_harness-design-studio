# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The examples that ship with the program (package data `hds/examples`), and a copy of one of
them into a folder that a person chooses (File > Open example… of the Workbench).

An example is a pure WireViz `.yml` file, its sidecar `<name>.meta.yaml` and the config folder
`config/` that the examples share. A copy never writes over a file: when the folder already
holds one of the files with other content, nothing is copied (a file with the same content is
left as it is, so that two examples can go into one folder)."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from hds.meta import meta_path_for

#: The folder of the examples in the installed package (and in the source tree).
EXAMPLES = Path(__file__).resolve().parent / "examples"
CONFIG = "config"


class ExampleError(OSError):
    """An example cannot be copied. The message says why."""


@dataclass(frozen=True)
class Example:
    name: str  # the file name without `.yml`
    path: Path  # the `.yml` file
    about: str  # the first comment line of the file, without `#` and `EXAMPLE:`

    @property
    def meta(self) -> Path:
        return meta_path_for(self.path)


def _about(path: Path) -> str:
    """The first comment line of `path`, such as "a fictitious 28 V power lead"."""
    for line in path.read_text(encoding="utf-8").splitlines():
        text = line.strip()
        if not text.startswith("#"):
            break
        text = text.lstrip("#").strip()
        if text:
            return text.removeprefix("EXAMPLE:").strip()
    return ""


def list_examples(folder: Path = EXAMPLES) -> list[Example]:
    """The examples in `folder`, by name."""
    if not folder.is_dir():
        return []
    return [Example(p.stem, p, _about(p)) for p in sorted(folder.glob("*.yml"))]


def copy_plan(example: Example, target: Path) -> list[tuple[Path, Path]]:
    """The files that a copy of `example` into `target` writes: (source, destination)."""
    pairs = [(example.path, target / example.path.name)]
    if example.meta.is_file():
        pairs.append((example.meta, target / example.meta.name))
    config = example.path.parent / CONFIG
    if config.is_dir():
        pairs += [(p, target / CONFIG / p.name) for p in sorted(config.glob("*.json"))]
    return pairs


def copy_example(example: Example, target: Path) -> tuple[Path, Path | None]:
    """Copy the `.yml`, its sidecar and the config folder of `example` into the folder `target`
    (made when it is missing). Returns the new `.yml` and the new config folder (None when the
    example has none). Raises `ExampleError` when a file is there already or the disk refuses."""
    pairs = copy_plan(example, target)
    try:
        same = [dst for src, dst in pairs if dst.is_file() and dst.read_bytes() == src.read_bytes()]
    except OSError as exc:
        raise ExampleError(f"The example cannot be copied to {target}: {exc}") from exc
    taken = [dst for _, dst in pairs if dst.exists() and dst not in same]
    if taken:
        raise ExampleError(
            f"{taken[0]} is there already. Choose an empty folder; a copy writes over nothing."
        )
    try:
        for src, dst in pairs:
            if dst in same:
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
    except OSError as exc:
        raise ExampleError(f"The example cannot be copied to {target}: {exc}") from exc
    config = target / CONFIG
    return target / example.path.name, config if config.is_dir() else None
