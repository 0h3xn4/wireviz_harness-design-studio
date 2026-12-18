# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The part templates of the tool written into the connector library (`import_tool_templates`)."""

from __future__ import annotations

import copy
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from hds.adapter import HarnessError, check_sidecar, parse_harness
from hds.files import atomic_write, remove_with_backup
from hds.library import CABLE_PLACE_ATTRS, ENTRY_SUFFIXES, CableEntry, LibraryError, read_file
from hds.meta import MetaError, meta_path_for
from hds.tool_import.building import (
    _clean_part,
    _Notes,
    _Pictures,
    _pictures_of,
    _pin_meta,
    _some,
    _target,
    _with_sources,
)
from hds.tool_import.reading import (
    CABLE_ITEM,
    CABLE_KEYS,
    CONNECTOR_KEYS,
    TEMPLATE_ITEMS,
    ToolImportError,
    _read_templates,
    _Template,
    template_files,
)
from hds.yaml_writer import HarnessDoc, copy_picture, normalise, same_picture

# ---- the templates into the library -------------------------------------------------------------
_ENTRY_BAD = re.compile(r"[^A-Za-z0-9_.+-]")


def _entry_name(anchor: str, taken: set[str]) -> str:
    base = _ENTRY_BAD.sub("_", anchor).strip(".")
    if not base:
        base = "template"
    if base.lower().endswith(".meta"):
        base += "_"
    new, n = base, 2
    while new.casefold() in taken:
        new = f"{base}_{n}"
        n += 1
    taken.add(new.casefold())
    return new


@dataclass
class _Entry:
    name: str
    item: str
    doc: HarnessDoc


def _template_entry(t: _Template, name: str, notes: _Notes, pictures: _Pictures) -> _Entry | None:
    """The library entry of one template, or None (with a note) when it is not one."""
    owner = f"*{t.anchor}"
    if t.section == "cables":
        item = CABLE_ITEM
        attrs, tool = _clean_part(owner, t.data, CABLE_KEYS, notes, pictures)
        for key in tool:
            notes.dropped.setdefault(key, []).append(owner)
        place = [k for k in CABLE_PLACE_ATTRS if k in attrs]
        if place:
            notes.add(
                f"{owner}: the library does not keep {', '.join(place)} (values of one harness)."
            )
            for k in place:
                del attrs[k]
        count = CableEntry(name, t.file, item, attrs).wirecount
        if count < 1:
            notes.add(f"{owner}: the cable has no wirecount and no colours: not imported.")
            return None
        raw: dict[str, Any] = {
            "cables": {item: attrs},
            "connections": [[{item: [n]}] for n in range(1, count + 1)],
        }
    else:
        item = TEMPLATE_ITEMS[str(t.section)]
        attrs, tool = _clean_part(owner, t.data, CONNECTOR_KEYS, notes, pictures)
        raw = {"connectors": {item: attrs}, "connections": [[item]]}
    try:
        normal = normalise(_with_sources(raw, pictures.files))
    except HarnessError as exc:
        notes.add(f"{owner}: WireViz cannot read it ({exc}): not imported.")
        return None
    section = "cables" if item == CABLE_ITEM else "connectors"
    if "image" in attrs:
        normal[section][item]["image"] = copy.deepcopy(attrs["image"])
    doc = HarnessDoc(normal)
    if item != CABLE_ITEM:
        pins = _pin_meta(owner, tool, doc.pins(item), notes)
        if pins:
            doc.meta.pins[item] = pins
    return _Entry(name, item, doc)


def _taken(folder: Path, name: str) -> Path | None:
    for s in ENTRY_SUFFIXES:
        if (folder / f"{name}{s}").exists():
            return folder / f"{name}{s}"
    return None


def _write_entry(entry: _Entry, folder: Path, header: str) -> list[Path]:
    path = _taken(folder, entry.name) or folder / f"{entry.name}.yml"
    entry.doc.header_yml = header
    written = []
    if atomic_write(path, entry.doc.to_yaml()):
        written.append(path)
    mp = meta_path_for(path)
    meta = entry.doc.to_meta()
    if meta is None:
        remove_with_backup(mp)
    elif atomic_write(mp, meta):
        written.append(mp)
    read_file(path)  # the library reads it back
    return written


def _template_entries(
    found: Sequence[_Template], notes: _Notes, pictures: _Pictures
) -> list[_Entry]:
    """The library entry of each template of a connector or cable section, with its entry name
    (a note when the name is not the anchor); a note for each template of another section."""
    entries: list[_Entry] = []
    taken: set[str] = set()
    for t in found:
        owner = f"*{t.anchor}"
        if t.section is None:
            continue
        if t.section != "cables" and t.section not in TEMPLATE_ITEMS:
            notes.add(
                f"{owner} ({t.section}): the library holds connectors and cables only: not "
                "imported."
            )
            continue
        name = _entry_name(t.anchor, taken)
        if name != t.anchor:
            notes.add(f"{owner}: the entry name is {name} (a file name).")
        entry = _template_entry(t, name, notes, pictures)
        if entry is not None:
            entries.append(entry)
    return entries


def _picture_plan(
    entries: Sequence[_Entry], pictures: _Pictures, folder: Path, replace: bool
) -> list[tuple[Path, Path]]:
    """The pictures to copy into the library folder (source, target). An entry or a different
    picture of the same name in the library is a `LibraryError` unless `replace`."""
    there = [e.name for e in entries if _taken(folder, e.name)]
    used = sorted(set().union(*(_pictures_of(e.doc.data) for e in entries)))
    plan = [(pictures.files[r], _target(folder, r)) for r in used if r in pictures.files]
    other = [
        str(t.relative_to(folder.resolve()))
        for s, t in plan
        if t.exists() and not same_picture(s, t)
    ]
    if (there or other) and not replace:
        what = [*there, *(f"the picture {o}" for o in other)]
        raise LibraryError(
            f"The library has {_some(what)} already. Give --replace to replace them; nothing "
            "is written."
        )
    return plan


def _write_library(
    entries: Sequence[_Entry], plan: Sequence[tuple[Path, Path]], folder: Path
) -> list[Path]:
    """Copy the pictures and write the entries into the library folder; the files written."""
    written: list[Path] = []
    try:
        folder.mkdir(parents=True, exist_ok=True)
        for source, target in plan:
            if copy_picture(source, target):
                written.append(target)
        for e in entries:
            kind = "Cable" if e.item == CABLE_ITEM else "Part"
            header = (
                f"# {kind} {e.name} of the connector library, from the templates of the tool.\n"
                "# Pure WireViz YAML.\n"
            )
            written.extend(_write_entry(e, folder, header))
    except OSError as exc:
        raise LibraryError(f"The library cannot be written: {exc}") from exc
    return written


def import_tool_templates(
    path: str | Path,
    library_dir: str | Path,
    *,
    replace: bool = False,
    notes: list[str] | None = None,
    by_position: bool = False,
    misaligned: list[str] | None = None,
    misfits: list[tuple[str, str, int, int]] | None = None,
) -> list[Path]:
    """Each template of a templates file (or of each file of a templates folder) of the tool as
    one entry of the library `library_dir`: a part of `connectors`, `devices`, `splices` or
    `ferrules` as a connector entry (pure WireViz, the pin level and function in the sidecar),
    a part of `cables` as a cable entry. The entry name is the anchor name. The pictures of the
    parts are copied into the library folder with their relative path. Templates of other
    sections, templates that WireViz refuses and cables without wires are listed in `notes`
    (when given) and not written. Everything is checked first: when an entry or a different
    picture of the same name is in the library and not `replace`, nothing is written. Returns
    the files written; writes only into `library_dir`. `by_position` and `misaligned` as for
    `import_tool_harness` (`misaligned` is filled before anything is checked or written)."""
    files = template_files([path])
    folder = Path(library_dir)
    found = _read_templates(files)
    out_notes = _Notes(by_position)
    pictures = _Pictures([f.parent for f in files])
    entries = _template_entries(found, out_notes, pictures)
    if misaligned is not None:
        misaligned.extend(out_notes.misaligned)
    if misfits is not None:
        misfits.extend(out_notes.misfits)
    plan = _picture_plan(entries, pictures, folder, replace)
    for e in entries:  # each entry with its pictures in the library folder, before a write
        try:
            data = _with_sources(e.doc.data, pictures.files)
            check_sidecar(parse_harness(data), e.doc.meta, e.doc.data)
        except (HarnessError, MetaError) as exc:
            raise ToolImportError(f"*{e.name}: WireViz cannot read it: {exc}") from exc
    written = _write_library(entries, plan, folder)
    if not entries:
        out_notes.add("The files hold no connector or cable template to import.")
    if notes is not None:
        notes.extend(out_notes.finish())
    return written
