# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Starting points shipped with the tool: example projects and import templates.

`create_project` makes a new project folder from an example (so a beginner can start from
something that works) with a `.gitattributes` for teams that use Git, and the files an example
keeps beside its model (`extensions/`, `device-libraries.json` and the library folders it names);
`copy_import_templates` copies the CSV, netlist and script templates.
Both only read the bundled files and write where the caller says; nothing is overwritten.
"""

import csv
import os
import shutil
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from harness_design_studio.core.errors import HarnessError
from harness_design_studio.core.io.loader import load_project
from harness_design_studio.core.io.saver import save_project
from harness_design_studio.core.library_pointer import FILE as LIBRARIES_FILE
from harness_design_studio.core.library_pointer import PointerError, read_pointer
from harness_design_studio.core.mergefix import write_gitattributes
from harness_design_studio.core.model import Project, evolve
from harness_design_studio.resources import examples_path


class TemplateError(HarnessError):
    """A template cannot be used (unknown name, folder not empty, files missing)."""


START = "start"  # the group of the five projects of 1.0.0, listed first: where a newcomer begins
FEATURE = "feature"  # the group of the small projects that show one feature each (design of 5.1.0)
GROUPS = (START, FEATURE)  # in the order of `new --list`, the New project dialog and the record


@dataclass(frozen=True)
class TemplateInfo:
    name: str
    title: str
    summary: str
    group: str  # one of GROUPS


# The one list of the examples: name, title (the project name of the shipped folder), the line of
# `new --list` and the group, in the order of the list. The folders are built by
# tools/build_examples.py, which reads the titles from here.
TEMPLATES = (
    TemplateInfo(
        "blank",
        "My project",
        "An empty project: starter parts and interface types, no devices.",
        START,
    ),
    TemplateInfo(
        "first-steps",
        "First steps: reaction wheel link",
        "Three devices, a power link and an RS-422 link. Nothing is generated yet: start here.",
        START,
    ),
    TemplateInfo(
        "minimal-satellite",
        "Minimal satellite",
        "Seven devices, nominal only: power, computer, radio, wheel and sun sensor. Adapt it.",
        START,
    ),
    TemplateInfo(
        "small-satellite",
        "Small satellite (reference)",
        "14 devices with nominal and redundant chains. Generate it to see a realistic system.",
        START,
    ),
    TemplateInfo(
        "flatsat",
        "Flatsat (EXAMPLE numbers, not engineering data)",
        "A complete bench: 23 flight and ground devices, generated, with example numbers.",
        START,
    ),
    TemplateInfo(
        "full-connectors",
        "Full connectors",
        "Three devices whose connectors have a signal on every pin: fixed pinouts, ports and pin "
        "rows; generated.",
        FEATURE,
    ),
    TemplateInfo(
        "names-and-ports",
        "Names and ports",
        "OBC1 talks to TTC1 and TTC2 on one connector; its ports are named after them, and a "
        "signal map reads the team's words.",
        FEATURE,
    ),
    TemplateInfo(
        "splice-by-hand",
        "Splice by hand (EXAMPLE)",
        "A power line drawn by hand from one output to two devices through two splices of an "
        "EXAMPLE part.",
        FEATURE,
    ),
    TemplateInfo(
        "splice-from-connection",
        "Splice from a connection (EXAMPLE)",
        "A connection that joins one pin to two (a junction), with pin currents; its harness "
        "carries the splices.",
        FEATURE,
    ),
    TemplateInfo(
        "branching-harness",
        "Branching harness (EXAMPLE)",
        "Four devices; Generate makes harnesses that branch where one connector serves two "
        "devices.",
        FEATURE,
    ),
    TemplateInfo(
        "loose-cable-end",
        "Loose cable end (EXAMPLE)",
        "A cable from a port with its far end loose, and a leg added to it; a release asks for a "
        "reason.",
        FEATURE,
    ),
    TemplateInfo(
        "shields-and-ends",
        "Shields and their ends (EXAMPLE)",
        "A grounding concept, shield groups, pigtails landed on pins and 360-degree ends on "
        "backshells.",
        FEATURE,
    ),
    TemplateInfo(
        "lengths-to-the-face",
        "Lengths to the face (EXAMPLE)",
        "Segments measured to the mating face; the depth of each connector and backshell is "
        "taken off each wire.",
        FEATURE,
    ),
    TemplateInfo(
        "released-harness",
        "Released harness (EXAMPLE)",
        "A harness reviewed and released with a checklist, then its next version started: diff, "
        "log and the version report.",
        FEATURE,
    ),
    TemplateInfo(
        "overrides-and-deviations",
        "Overrides and deviations (EXAMPLE)",
        "A value set by hand with its reason, a warning waived and two errors accepted as "
        "deviations.",
        FEATURE,
    ),
    TemplateInfo(
        "device-library",
        "Device library",
        "Devices taken from a library folder in the project: one copy, one checked, one the "
        "library has changed.",
        FEATURE,
    ),
    TemplateInfo(
        "build-data-and-as-built",
        "Build data and as-built (EXAMPLE)",
        "Strip lengths, contacts, accessories, a pin colour code and a Cover for the plans; then a "
        "record of what was built.",
        FEATURE,
    ),
    TemplateInfo(
        "imports-from-files",
        "Imports from files (EXAMPLE)",
        "first-steps built from the import templates: parts, lengths, build data, a netlist and a "
        "pinout, each import recorded.",
        FEATURE,
    ),
    TemplateInfo(
        "extensions",
        "Extensions (EXAMPLE)",
        "A rule and a table in data files, and a Python plug-in that stays off until you trust it.",
        FEATURE,
    ),
)


def template_info(name: str) -> TemplateInfo | None:
    """The listed example of that name, or None."""
    return next((t for t in TEMPLATES if t.name == name), None)


def in_group(group: str) -> tuple[TemplateInfo, ...]:
    """The examples of one group, in the order of the list."""
    return tuple(t for t in TEMPLATES if t.group == group)


def _usable(dest: Path) -> bool:
    """A folder that does not exist yet, or exists and is empty."""
    if dest.is_symlink():  # a link (also a dangling one) is never written through
        return False
    return not dest.exists() or (dest.is_dir() and not any(dest.iterdir()))


def _root() -> Path:
    root = examples_path()
    if root is None:
        raise TemplateError("The bundled examples are missing from this installation.")
    return root


def create_project(
    dest: Path,
    template: str,
    name: str | None = None,
    *,
    journal: bool = False,
    annotate_config: bool = False,
) -> Project:
    """Write a new project to `dest` (a missing or empty folder) from the named example. With
    `journal` the project starts a change journal (`journal.jsonl`); the command `new` and the
    editor's New project ask for it, the builders of the examples and the tests do not, so that the
    files they make do not depend on the time or on who ran them. With `annotate_config` every
    config file carries its comments (`_about`: unit, range, source and use of each key; opt-in,
    off by default; `core.annotate`). The example's `extensions/`, `device-libraries.json` and
    the library folders it names come with it (`_copy_beside`); a plug-in stays untrusted."""
    known = {t.name: t for t in TEMPLATES}
    if template not in known:
        raise TemplateError(f"Unknown template '{template}'. Choose one of: {', '.join(known)}.")
    if not _usable(dest):
        raise TemplateError(f"{dest} already exists and is not an empty folder; choose a new one.")
    if name is not None and not name.strip():
        raise TemplateError("The project name must not be empty.")
    loaded = load_project(_root() / "projects" / template)
    if loaded.has_errors:
        raise TemplateError(f"The bundled example '{template}' is damaged.")
    project = loaded.project
    if name is not None:
        project.meta = evolve(project.meta, name=name.strip())
    if annotate_config:
        from harness_design_studio.core import annotate

        annotate.annotate(project)
    save_project(project, dest)
    write_gitattributes(dest)  # so that two people who both press Generate can merge (merge-fix)
    _copy_beside(_root() / "projects" / template, dest, template)
    if journal:
        from harness_design_studio.core import journal as journal_module

        journal_module.start(project, "New project from the example '" + template + "'.")
        save_project(project, dest)
    return project


# The folder of a project's extensions (`core.extensions.manager.FOLDER`, not imported here: a
# project without extensions never reaches that package).
EXTENSIONS_FOLDER = "extensions"


def _copy_beside(source: Path, dest: Path, template: str) -> None:
    """Copy the files an example keeps beside its model (design of 5.1.0, part C, T7): the folder
    `extensions/`, the file `device-libraries.json`, and the library folders it names that lie
    inside the example's folder. Nothing else: the model is written by `save_project`, so an
    example cannot carry a stale file into a project. A path with `..`, a link and a folder whose
    place the new project has taken already (`config`, `.`) are not copied, and no file is written
    over one that exists. The trust of a plug-in is the person's (`core.extensions.trust`, in the
    settings folder) and is never copied."""
    folders = [EXTENSIONS_FOLDER]
    pointer = source / LIBRARIES_FILE
    if pointer.is_file() and not pointer.is_symlink():
        try:
            paths = read_pointer(source)
        except PointerError as exc:
            raise TemplateError(f"The bundled example '{template}' is damaged.") from exc
        _copy_file(pointer, dest / LIBRARIES_FILE)
        folders += [os.path.normpath(p) for p in paths]
    base = source.resolve()
    for rel in dict.fromkeys(folders):
        parts = Path(rel).parts
        if not parts or ".." in parts or rel == os.curdir:
            continue  # outside the example's folder, or the folder itself
        folder = source / rel
        if any((source / Path(*parts[: k + 1])).is_symlink() for k in range(len(parts))):
            continue  # a link is never followed
        if not folder.is_dir() or not folder.resolve().is_relative_to(base):
            continue
        if (dest / rel).exists() or (dest / rel).is_symlink():
            continue  # a folder of the model (or a link): never copied into
        _copy_tree(folder, dest / rel)


def _copy_tree(folder: Path, target: Path) -> None:
    """Every file and folder of `folder` into `target` (a new folder), links left out."""
    target.mkdir(parents=True)
    for entry in sorted(folder.iterdir()):
        if entry.is_symlink():
            continue
        if entry.is_dir():
            _copy_tree(entry, target / entry.name)
        elif entry.is_file():
            _copy_file(entry, target / entry.name)


def _copy_file(path: Path, target: Path) -> None:
    """The bytes of `path` into `target`, which must not exist yet."""
    with target.open("xb") as out:
        out.write(path.read_bytes())


def copy_import_templates(dest: Path) -> list[Path]:
    """Copy the import templates into `dest` (a new or empty folder); returns the files made."""
    if not _usable(dest):
        raise TemplateError(f"{dest} already exists and is not an empty folder; choose a new one.")
    source = _root() / "templates"
    if not source.is_dir():
        raise TemplateError("The bundled templates are missing from this installation.")
    shutil.copytree(source, dest, dirs_exist_ok=True)
    return sorted(p for p in dest.rglob("*") if p.is_file())


IMPORT_TEMPLATES_FOLDER = "import-templates"


def save_import_templates(parent: Path) -> Path:
    """*Save the import templates…* of the editor (5.2.0, design part E, owner answer G11): the
    templates go into a new folder `import-templates` inside `parent`, or `import-templates-2`,
    `-3` … when that name is taken, since a person picks a folder that exists. The copy is made in
    a temporary folder beside it and renamed, so a failure leaves nothing half written. Returns the
    new folder; raises `TemplateError` (no templates) or `OSError` (no room, no right to write)."""
    import tempfile

    parent = Path(parent)
    if not parent.is_dir():
        raise TemplateError(f"{parent} is not a folder.")
    n = 1
    while True:
        name = IMPORT_TEMPLATES_FOLDER if n == 1 else f"{IMPORT_TEMPLATES_FOLDER}-{n}"
        dest = parent / name
        if not dest.exists() and not dest.is_symlink():
            break
        n += 1
    work = Path(tempfile.mkdtemp(prefix=".import-templates-", dir=parent))
    try:
        copy_import_templates(work / "t")
        (work / "t").rename(dest)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return dest


EXAMPLE_COLOUR_CODE = "pigtail-colour-code-EXAMPLE.csv"
EXAMPLE_CODE_NAME = "example"


def example_colour_code(parts: Sequence[str]) -> dict[str, object]:
    """The colour code of the users' template (`templates/pigtail-colour-code-EXAMPLE.csv`, design
    of 3.0.0 section 6 and appendix A) as an entry of `colour_codes` in `config/harness_plan.json`,
    for the connector `parts` a person names: marked `"example": true` (Q26). It is an example, not
    a standard and not a supplier's table, and it is applied only when a person takes it."""
    path = _root() / "templates" / EXAMPLE_COLOUR_CODE
    if not path.is_file():
        raise TemplateError("The bundled example colour code is missing from this installation.")
    with path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    pins = {pin.strip(): colour.strip() for pin, colour in rows[1:]}
    return {"name": EXAMPLE_CODE_NAME, "parts": list(parts), "pins": pins, "example": True}
