# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Many harness files of the tool format at once (`import_tool_files`, R45): the harness files of
the given files and folders, each with its own result."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from hds.adapter import HarnessError
from hds.library import LibraryError
from hds.meta import MetaError, meta_path_for
from hds.tool_import.building import import_tool_harness
from hds.tool_import.reading import (
    IMPORTED_HEADER,
    TEMPLATE_SUFFIXES,
    ToolImportError,
    _anchors,
    _one_document,
    _read,
    find_templates,
    template_files,
    templates_needed,
)
from hds.tool_import.reimport_merge import Reimport, reimport
from hds.yaml_writer import DocError


# ---- many harness files at once -----------------------------------------------------------------
def _is_templates_file(path: Path) -> bool:
    """True when `path` defines anchors and has no connections: a templates file of the tool, no
    harness. A file that cannot be read counts as a harness (its import says why)."""
    try:
        text = _one_document(_read(path))
        own, _used = _anchors(text, path.name)
    except ToolImportError:
        return False
    return bool(own) and re.search(r"(?m)^connections\s*:", text) is None


def _written_by_import(path: Path) -> bool:
    try:
        with path.open(encoding="utf-8", errors="replace") as f:
            return f.readline().startswith(IMPORTED_HEADER)
    except OSError:
        return False


def harness_files(paths: Iterable[str | Path]) -> list[Path]:
    """The harness files of `paths`, each once, in the order given: a file as it is, a folder as
    its `.yaml` and `.yml` files (sorted by name, not in subfolders) without sidecars, hidden
    files, templates files of the tool (`_is_templates_file`) and the `.yml` files that the import
    wrote (`IMPORTED_HEADER`). Raises `ToolImportError` for a path that is not there."""
    out: list[Path] = []
    for p in map(Path, paths):
        if p.is_dir():
            found = sorted(
                (
                    f
                    for f in p.iterdir()
                    if f.is_file()
                    and f.suffix.lower() in TEMPLATE_SUFFIXES
                    and not f.name.startswith(".")
                    and not f.name.lower().endswith(".meta.yaml")
                ),
                key=lambda f: (f.name.casefold(), f.name),
            )
            out += [f for f in found if not _is_templates_file(f) and not _written_by_import(f)]
        elif p.is_file():
            out.append(p)
        else:
            raise ToolImportError(f"There is no harness file or folder {p}.")
    unique: dict[Path, Path] = {}
    for f in out:
        unique.setdefault(f.resolve(), f)
    return list(unique.values())


@dataclass
class FileResult:
    """What the import of one harness file of `import_tool_files` gave."""

    source: Path
    output: Path | None = None  # the .yml written (None: not written)
    notes: list[str] = field(default_factory=list)
    problem: str = ""  # why the file was not imported ("": it was)
    written: list[Path] = field(default_factory=list)  # every file written (sidecar, pictures)
    templates: list[Path] = field(default_factory=list)  # templates files found next to it
    # the import over a harness that was there (R67): its changes and the kept sidecar data
    changes: Reimport | None = None

    @property
    def ok(self) -> bool:
        return not self.problem


IMPORT_PROBLEMS = (ToolImportError, DocError, HarnessError, MetaError, LibraryError, OSError)


def import_tool_files(
    sources: Sequence[str | Path],
    folder: str | Path,
    templates: Sequence[str | Path] = (),
    *,
    extra_templates: Sequence[str | Path] = (),
    preferred_templates: Sequence[str | Path] = (),
    by_position: bool = False,
    without_templates: bool = False,
    length_unit: str | Mapping[str, str] | None = None,
    write: bool = True,
    misfits: list[tuple[str, str, int, int]] | None = None,
    bare: list[tuple[str, str, str]] | None = None,
    replace_sidecar: bool = False,
) -> list[FileResult]:
    """Import each harness file of `sources` (`harness_files`) into `folder/<stem>.yml` with its
    sidecar and pictures, as `import_tool_harness` does; one `FileResult` for each, in that
    order. A file that fails gets its `problem` and the others go on. Two files with the same
    output file, or an output that would replace an input file, are problems too. `templates`
    are used for every file; without them, the templates files of each file are looked for
    (`find_templates`: first among `preferred_templates`, then next to the file, then among
    `extra_templates`). `without_templates`: a file whose templates are not found is imported
    with stand-ins (`import_tool_harness`). `length_unit`: one unit for every file, or a unit
    for each file by its name (HF2-16; a file not in it keeps its bare lengths). `write=False`
    writes nothing (a trial: the results, `misfits` and `bare` tell what to ask the person).
    `misfits` gets (`<file>: <part>`, key, values, pins) of each pinlevel or pinfunction list
    of another length, `bare` gets (file, cable, length) of each length without a unit.
    Over a `.yml` that is there already, the sidecar keys that the import does not make are kept
    (`reimport`, R67; `FileResult.changes` lists them), unless `replace_sidecar`."""
    out_folder = Path(folder)
    files = harness_files(sources)
    taken: dict[Path, Path] = {}  # output -> its source
    inputs = {f.resolve() for f in files} | {f.resolve() for f in template_files(templates)}
    results: list[FileResult] = []
    for src in files:
        result = FileResult(src)
        results.append(result)
        target = out_folder / f"{src.stem}.yml"
        key = target.resolve()
        if key in inputs or meta_path_for(target).resolve() in inputs:
            result.problem = (
                f"its output file {target} is an input file; import into another folder."
            )
            continue
        if key in taken:
            result.problem = (
                f"the same output file {target.name} as {taken[key].name}; import one of them "
                "into another folder."
            )
            continue
        taken[key] = src
        try:
            used: list[str | Path] = list(templates)
            if not used:
                needed = templates_needed(src)
                result.templates = (
                    find_templates(src, needed, extra_templates, preferred_templates)
                    if needed
                    else []
                )
                used = list(result.templates)
            unit = length_unit.get(src.name) if isinstance(length_unit, Mapping) else length_unit
            file_misfits: list[tuple[str, str, int, int]] = []
            file_bare: list[tuple[str, str]] = []
            doc, result.notes = import_tool_harness(
                src,
                used,
                by_position=by_position,
                misfits=file_misfits,
                without_templates=without_templates,
                length_unit=unit,
                bare=file_bare,
            )
            if not replace_sidecar:
                result.changes = reimport(doc, target)
            if write:
                out_folder.mkdir(parents=True, exist_ok=True)
                result.written = [p for p in doc.save(target) if p is not None]
                result.written += list(doc.copied)
                result.output = target
        except IMPORT_PROBLEMS as exc:
            result.problem = str(exc) or type(exc).__name__
            result.notes = []
            result.changes = None
            continue
        if misfits is not None:
            misfits.extend((f"{src.name}: {p}", k, v, n) for p, k, v, n in file_misfits)
        if bare is not None:
            bare.extend((src.name, c, v) for c, v in file_bare)
    return results
