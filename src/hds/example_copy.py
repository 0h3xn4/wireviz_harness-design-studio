# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The examples that ship with the program (package data `hds/examples`), and a copy of one of
them into a folder that a person chooses (File > Open example… of the Workbench).

An example is a pure WireViz `.yml` file, its sidecar `<name>.meta.yaml` and the config folder
`config/` that the examples share. An example project (roadmap R32) is a subfolder with a block
diagram `system.blocks.yaml`, its harnesses and its own `config/`; a copy copies every file of the
subfolder into the chosen folder, which then is the project folder. A copy never writes over a
file: when the folder already holds one of the files with other content, nothing is copied (a
file with the same content is left as it is, so that two examples can go into one folder). Nor
does it copy into a folder whose `config/` holds files that are not the example's: that is the
config of the person's own project, and the example's invented values must not join it."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from hds.blocks import FILE_NAME
from hds.meta import meta_path_for

#: The folder of the examples in the installed package (and in the source tree).
EXAMPLES = Path(__file__).resolve().parent / "examples"
CONFIG = "config"
#: The kinds of file that an example project holds (the package data of pyproject.toml).
SUFFIXES = (".yml", ".yaml", ".json", ".csv", ".svg", ".png", ".net", ".ods")  # .svg: icons
# (R36); .png: logo/ (the PDF for print takes a raster logo, R91); .net: the KiCad netlist of the
# inputs of the flatsat; .ods: the materials list of its inputs (R98)


class ExampleError(OSError):
    """An example cannot be copied. The message says why."""


@dataclass(frozen=True)
class Example:
    name: str  # the file name without `.yml`, or the name of the project subfolder
    path: Path  # the `.yml` file, or the block diagram `system.blocks.yaml` of a project
    about: str  # the first comment line of the file, without `#` and `EXAMPLE:`
    project: bool = False  # a subfolder with a block diagram, its harnesses and its config

    @property
    def meta(self) -> Path:
        return meta_path_for(self.path)

    @property
    def label(self) -> str:
        """The name that a list shows: the file name, or the folder name with a slash."""
        return f"{self.name}/" if self.project else self.path.name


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


def _shipped(path: Path) -> bool:
    """A file of an example project, not a lock file or autosave copy that an editor left."""
    return path.suffix in SUFFIXES and not path.name.startswith(".")


def list_examples(folder: Path = EXAMPLES) -> list[Example]:
    """The examples in `folder`, by name, then the example projects (the subfolders with a block
    diagram), by name."""
    if not folder.is_dir():
        return []
    harnesses = [Example(p.stem, p, _about(p)) for p in sorted(folder.glob("*.yml"))]
    diagrams = sorted(p / FILE_NAME for p in folder.iterdir() if (p / FILE_NAME).is_file())
    projects = [Example(p.parent.name, p, _about(p), project=True) for p in diagrams]
    return harnesses + projects


def copy_plan(example: Example, target: Path) -> list[tuple[Path, Path]]:
    """The files that a copy of `example` into `target` writes: (source, destination)."""
    if example.project:
        source = example.path.parent
        files = sorted(p for p in source.rglob("*") if p.is_file() and _shipped(p))
        return [(p, target / p.relative_to(source)) for p in files]
    pairs = [(example.path, target / example.path.name)]
    if example.meta.is_file():
        pairs.append((example.meta, target / example.meta.name))
    config = example.path.parent / CONFIG
    if config.is_dir():
        pairs += [(p, target / CONFIG / p.name) for p in sorted(config.glob("*.json"))]
    return pairs


def _own_config(target: Path, written: set[Path]) -> list[Path]:
    """The files of `target/config` (and its subfolders) that are not files of the example
    (`written`): a config folder of the person's own project, which a copy must not add the
    example's invented values to (HF2-19). An example copied into the folder before is not
    one: its files are the same."""
    config = target / CONFIG
    try:
        found = sorted(p for p in config.rglob("*") if p.is_file()) if config.is_dir() else []
    except OSError:
        return []
    return [p for p in found if p not in written]


def copy_example(example: Example, target: Path) -> tuple[Path, Path | None]:
    """Copy the `.yml`, its sidecar and the config folder of `example` into the folder `target`
    (made when it is missing); for a project, every file of its folder. Returns the new `.yml`
    (for a project, the new `system.blocks.yaml`) and the new config folder (None when the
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
    own = _own_config(target, {dst for _, dst in pairs})
    if own:
        raise ExampleError(
            f"{target} has its own config folder ({own[0].name} is not a file of the example). "
            "The example's invented parts and limits would join it. Choose an empty folder."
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
