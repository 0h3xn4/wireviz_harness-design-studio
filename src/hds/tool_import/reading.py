# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The harness files and templates files of the tool format read as YAML: safe, size-checked,
with the anchors of the templates resolved (`find_templates`, `read_tool_templates`).

The base of `hds.tool_import` (roadmap R82): it imports no other module of the package."""

from __future__ import annotations

import copy
import json
import os
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

import yaml
from yaml.composer import ComposerError
from yaml.events import (
    AliasEvent,
    MappingEndEvent,
    MappingStartEvent,
    ScalarEvent,
    SequenceEndEvent,
    SequenceStartEvent,
)
from yaml.nodes import MappingNode, Node, ScalarNode, SequenceNode

from hds.meta import read_utf8, yaml_error
from wireviz.DataClasses import Cable, Connector

MAX_BYTES = 5 * 1024 * 1024  # the largest harness or templates file that the import reads
MAX_PICTURE_BYTES = 20 * 1024 * 1024  # the largest picture that the import copies
_MAX_ITEMS = 500_000  # the most values of one file after its anchors are resolved
_MAX_DEPTH = 64
TEMPLATE_SUFFIXES = (".yaml", ".yml")
LEVEL_KEY, FUNCTION_KEY = "pinlevel", "pinfunction"
# The values of the tool that mean "no value" (case is ignored).
PLACEHOLDERS = ("", "-", "--", "/", "NC", "N/C", "N.C.")
# The top-level keys of a harness that upstream WireViz reads.
WIREVIZ_KEYS = (
    "metadata",
    "options",
    "tweak",
    "connectors",
    "cables",
    "connections",
    "additional_bom_items",
)
# Sections of parts of the tool that are WireViz connectors (the tool lists them apart).
CONNECTOR_SECTIONS = ("connectors", "devices", "splices", "ferrules")
CONNECTOR_KEYS = frozenset(f.name for f in fields(Connector) if f.init) - {"name"}
CABLE_KEYS = frozenset(f.name for f in fields(Cable) if f.init) - {"name"}
# The name of the item in a library entry, for each section of a templates file.
TEMPLATE_ITEMS = {"connectors": "J1", "devices": "J1", "splices": "S1", "ferrules": "F1"}
CABLE_ITEM = "W1"
# Characters that hds or Graphviz cannot hold in a connector or cable name.
_BAD_NAME = re.compile(r"[:<>&\x00-\x1f\x7f]")
_LINK = re.compile(r"<a\s[^>]*href", re.IGNORECASE)
_ANY_TAG = re.compile(r"<[A-Za-z/!][^>]*>")
_SIZE = re.compile(r"\d{1,4}(\.\d{1,2})?(px|%)?")
_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]+:")
_BOM = "﻿"
# The key that marks a part whose template no file defines (`without_templates`): the import
# puts it into a stand-in template and takes it out of the part again.
_MISSING = "__hds_template_not_found__"
# Where `find_templates` looks for the templates files of a harness, relative to its folder:
# the folder itself, its `templates` folder and the `templates` folder next to it (the tool keeps
# its harnesses in a folder next to its templates folder).
TEMPLATE_PLACES = (".", "templates", "../templates")
_MAX_SEARCHED = 200  # the most files that `find_templates` reads
# The units that the person can give to the lengths without a unit (`length_unit`), with the
# words of the notes. WireViz reads a length without a unit in metres.
BARE_LENGTH_UNITS = {"m": "metres (m)", "mm": "millimetres (mm)"}
# The first line of a `.yml` that the import writes (`import_tool_harness`).
IMPORTED_HEADER = "# Imported from "


class ToolImportError(ValueError):
    """A file of the tool cannot be imported. The message names the file and, where known, the
    line."""


# ---- reading ------------------------------------------------------------------------------------
def template_files(paths: Iterable[str | Path]) -> list[Path]:
    """The templates files of `paths`: a file as it is, a folder as its `.yaml` and `.yml` files
    (sorted by name, not in subfolders, no sidecars and no hidden files)."""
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
            if not found:
                raise ToolImportError(f"{p}: the folder holds no .yaml templates file.")
            out.extend(found)
        elif p.is_file():
            out.append(p)
        else:
            raise ToolImportError(f"There is no templates file or folder {p}.")
    return list(dict.fromkeys(out))


@dataclass(frozen=True)
class _Piece:
    """One file of the text that YAML reads: its name and its first line in that text."""

    name: str
    first: int  # 0-based line in the joined text
    text: str


def _read(path: Path) -> str:
    """The text of `path`: UTF-8, at most `MAX_BYTES`."""
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise ToolImportError(f"{path.name}: the file cannot be read: {exc.strerror}") from exc
    if size > MAX_BYTES:
        raise ToolImportError(
            f"{path.name}: the file is larger than {MAX_BYTES // (1024 * 1024)} MB; "
            "this is not a harness or templates file."
        )
    try:
        text = read_utf8(path, ToolImportError)
    except OSError as exc:
        raise ToolImportError(f"{path.name}: the file cannot be read: {exc.strerror}") from exc
    return text.removeprefix(_BOM)


def _one_document(text: str) -> str:
    """`text` without a `---` line at its start (the same count of lines), so that the joined
    text is one YAML document."""
    lines = text.split("\n")
    for i, line in enumerate(lines):
        bare = line.strip()
        if not bare or bare.startswith("#"):
            continue
        if bare == "---" or line.startswith("--- "):
            lines[i] = line[3:]
        break
    out = "\n".join(lines)
    return out if out.endswith("\n") else out + "\n"


def _pieces(files: Sequence[Path]) -> list[_Piece]:
    out: list[_Piece] = []
    first = 0
    for f in files:
        text = _one_document(_read(f))
        out.append(_Piece(f.name, first, text))
        first += text.count("\n")
    return out


def _where(pieces: Sequence[_Piece], line: int) -> tuple[str, int]:
    """The file and its line (from 1) of the line `line` (0-based) of the joined text."""
    for p in reversed(pieces):
        if line >= p.first:
            return p.name, line - p.first + 1
    return pieces[0].name, line + 1


def _yaml_message(pieces: Sequence[_Piece], exc: Exception) -> str:
    mark = getattr(exc, "problem_mark", None) or getattr(exc, "context_mark", None)
    problem = getattr(exc, "problem", None) or (str(exc).splitlines() or ["syntax error"])[0]
    context = str(getattr(exc, "context", None) or "")
    first = getattr(exc, "context_mark", None)
    dup = re.match(r"found duplicate anchor '?([^';]+)'?", context)
    if dup and mark is not None and first is not None:
        name, line = _where(pieces, mark.line)
        name1, line1 = _where(pieces, first.line)
        return (
            f"{name}, line {line}: the anchor &{dup.group(1)} is defined a second time (first "
            f"in {name1}, line {line1}). Give each templates file once."
        )
    alias = re.match(r"found undefined alias '?([^']+)'?", str(problem))
    if alias and mark is not None:
        name, line = _where(pieces, mark.line)
        return (
            f"{name}, line {line}: the part template *{alias.group(1)} is not found. Give the "
            "templates file that defines it."
        )
    if mark is None:
        return f"{pieces[-1].name}: not valid YAML: {problem}"
    name, line = _where(pieces, mark.line)
    return f"{name}, line {line}, column {mark.column + 1}: not valid YAML: {problem}"


class _Loader(yaml.SafeLoader):
    """The safe YAML loader for joined files. It records each anchor with its node, and refuses
    a key that one mapping of one file holds twice (the same top-level key in two files is
    normal: the last one wins, as in the tool)."""

    def __init__(self, stream: str, pieces: Sequence[_Piece]) -> None:
        super().__init__(stream)
        self.starts = [p.first for p in pieces]
        self.anchored: list[tuple[str, Node]] = []

    def _piece(self, line: int) -> int:
        return max(i for i, s in enumerate(self.starts) if s <= line) if self.starts else 0

    def compose_node(self, parent: Node | None, index: Any) -> Node:
        # PyYAML always returns a node here; typed `Node` so that both the older stubs
        # (`Node | None`) and the newer ones (`Node`) accept the override.
        event = self.peek_event()  # type: ignore[no-untyped-call]
        anchor = None if isinstance(event, AliasEvent) else event.anchor
        node = super().compose_node(parent, index)
        assert node is not None  # for the older stubs, which say `Node | None`
        if anchor is not None:
            self.anchored.append((str(anchor), node))
        return node

    def compose_mapping_node(self, anchor: Any) -> MappingNode:
        node: MappingNode = super().compose_mapping_node(anchor)
        seen: dict[tuple[int, str, str], Node] = {}
        for key, _ in node.value:
            if not isinstance(key, ScalarNode) or key.tag == "tag:yaml.org,2002:merge":
                continue
            piece = self._piece(key.start_mark.line)
            first = seen.setdefault((piece, key.tag, key.value), key)
            if first is not key:
                raise ComposerError(
                    "while reading a mapping",
                    node.start_mark,
                    f"the key {key.value} is written twice (first on line "
                    f"{first.start_mark.line - self.starts[piece] + 1})",
                    key.start_mark,
                )
        return node


def _anchors(text: str, name: str) -> tuple[set[str], list[tuple[str, int]]]:
    """The anchors that `text` defines, and the aliases it uses with their lines."""
    defined: set[str] = set()
    used: list[tuple[str, int]] = []
    try:
        for event in yaml.parse(text, Loader=yaml.SafeLoader):
            anchor = getattr(event, "anchor", None)
            if anchor is None:
                continue
            if isinstance(event, AliasEvent):
                line = event.start_mark.line + 1 if event.start_mark else 0
                used.append((str(anchor), line))
            else:
                defined.add(str(anchor))
    except yaml.YAMLError as exc:
        raise ToolImportError(yaml_error(name, exc, text)) from exc
    return defined, used


def _check_size(name: str, data: object) -> None:
    """Refuse data that the anchors make too large or too deep (or that refers to itself)."""
    stack: list[tuple[object, int]] = [(data, 0)]
    count = 0
    while stack:
        value, depth = stack.pop()
        count += 1
        if count > _MAX_ITEMS or depth > _MAX_DEPTH:
            raise ToolImportError(
                f"{name}: the file is too large or nested too deep when its anchors are resolved."
            )
        if isinstance(value, Mapping):
            stack.extend((x, depth + 1) for kv in value.items() for x in kv)
        elif isinstance(value, list):
            stack.extend((x, depth + 1) for x in value)


def _compose(pieces: Sequence[_Piece]) -> tuple[_Loader, MappingNode | None]:
    loader = _Loader("".join(p.text for p in pieces), pieces)
    try:
        root = loader.get_single_node()
    except yaml.YAMLError as exc:
        loader.dispose()
        raise ToolImportError(_yaml_message(pieces, exc)) from exc
    except RecursionError:
        loader.dispose()
        raise ToolImportError(f"{pieces[-1].name}: the file is nested too deep.") from None
    if root is not None and not isinstance(root, MappingNode):
        loader.dispose()
        raise ToolImportError(f"{pieces[-1].name}: the file holds no mapping at the top.")
    return loader, root


def _construct(loader: _Loader, node: Node, pieces: Sequence[_Piece]) -> Any:
    try:
        return loader.construct_object(node, deep=True)
    except yaml.YAMLError as exc:
        raise ToolImportError(_yaml_message(pieces, exc)) from exc
    except RecursionError:
        raise ToolImportError(f"{pieces[-1].name}: the file is nested too deep.") from None


class MissingTemplatesError(ToolImportError):
    """A harness uses part templates (`<<: *name`) that no templates file given defines.
    `aliases` are their names (in the order of the file), `line` the line of the first one,
    `given` whether templates files were given at all."""

    def __init__(self, name: str, aliases: Sequence[str], line: int, given: bool) -> None:
        self.aliases = tuple(aliases)
        self.line = line
        self.given = given
        super().__init__(_missing_anchor(name, self.aliases, line, given))


def _missing_anchor(name: str, aliases: Sequence[str], line: int, given: bool) -> str:
    more = aliases[1:]
    also = f" (and {len(more)} more: {', '.join('*' + a for a in more[:5])})" if more else ""
    where = (
        "It is not in the templates files given. Give the templates file that defines it"
        if given
        else "The parts of your WireViz tool are in its templates file (the file that wireviz "
        "--prepend reads, for example templates.yaml). Give that file"
    )
    return (
        f"{name}, line {line}: the part template *{aliases[0]} is not found{also}. {where}. The "
        "import does not guess a part."
    )


def templates_needed(path: str | Path) -> list[str]:
    """The part templates (`<<: *name`) that the harness file `path` uses but does not define
    itself, in the order of the file: the import needs a templates file for each of them."""
    p = Path(path)
    own, used = _anchors(_one_document(_read(p)), p.name)
    return list(dict.fromkeys(a for a, _line in used if a not in own))


def _stand_ins(names: Sequence[str]) -> str:
    """A templates text with an empty stand-in for each template `names`: it holds only the
    key `_MISSING` with the name of the template, so that the import knows the part."""
    lines = [f"{_MISSING}:"]
    lines += [f"- &{n} {{{_MISSING}: {json.dumps(n)}}}" for n in names]
    return "\n".join(lines) + "\n"


def _anchor_texts(text: str, name: str) -> dict[str, str]:
    """The text of each anchored node of `text` (anchor -> the node as written, without the
    anchor and with the white space made single), to tell whether two files define a template
    in the same way."""
    out: dict[str, str] = {}
    open_: list[tuple[str, int, int]] = []  # anchor, start of its node, depth
    depth = 0
    try:
        for event in yaml.parse(text, Loader=yaml.SafeLoader):
            if isinstance(event, (MappingStartEvent, SequenceStartEvent)):
                if event.anchor is not None and event.start_mark is not None:
                    open_.append((str(event.anchor), event.start_mark.index, depth))
                depth += 1
            elif isinstance(event, (MappingEndEvent, SequenceEndEvent)):
                depth -= 1
                if open_ and open_[-1][2] == depth and event.end_mark is not None:
                    anchor, start, _ = open_.pop()
                    out[anchor] = text[start : event.end_mark.index]
            elif isinstance(event, ScalarEvent) and event.anchor is not None:
                if event.start_mark is not None and event.end_mark is not None:
                    out[str(event.anchor)] = text[event.start_mark.index : event.end_mark.index]
    except yaml.YAMLError as exc:
        raise ToolImportError(yaml_error(name, exc, text)) from exc
    return {a: " ".join(t.strip().removeprefix(f"&{a}").split()) for a, t in out.items()}


class TemplatesConflictError(ToolImportError):
    """More than one templates file next to the harness (or more than one of the files chosen)
    defines a part template that the harness needs, and they define it differently (HF2-17):
    the import does not pick one. `anchors` are the templates, `files` the files."""

    def __init__(self, name: str, anchors: Sequence[str], files: Sequence[Path]) -> None:
        self.anchors = tuple(anchors)
        self.files = tuple(files)
        shown = ", ".join("*" + a for a in self.anchors[:5])
        more = f" (and {len(self.anchors) - 5} more)" if len(self.anchors) > 5 else ""
        super().__init__(
            f"{name}: the templates files {', '.join(str(f) for f in self.files)} define the "
            f"part template {shown}{more} differently. The import does not pick one. Give the "
            "templates file to use (on the command line: --templates FILE), or move the old "
            "file away."
        )


def _candidate_tiers(
    harness: Path, extra: Sequence[str | Path], preferred: Sequence[str | Path] = ()
) -> list[list[Path]]:
    """The files that `find_templates` reads, in tiers that it asks in turn: the files
    `preferred` (chosen by the person for this import), then the `.yaml` and `.yml` files of
    `TEMPLATE_PLACES` next to the harness (not the harness, no sidecars, no hidden files), then
    `extra` (the files chosen for an earlier import, HF2-06). Each file once, at most
    `_MAX_SEARCHED` in all."""
    near: list[Path] = []
    for place in TEMPLATE_PLACES:
        folder = Path(os.path.normpath(harness.parent / place))
        try:
            if folder.is_dir():
                near += template_files([folder])
        except (ToolImportError, OSError):
            continue  # a folder without templates files, or one that cannot be read
    given = [[Path(e) for e in files if Path(e).is_file()] for files in (preferred, extra)]
    seen = {harness.resolve()}
    count = 0
    tiers: list[list[Path]] = []
    for tier in (given[0], near, given[1]):
        kept: list[Path] = []
        for f in tier:
            try:
                key = f.resolve()
            except OSError:
                continue
            if key not in seen and count < _MAX_SEARCHED:
                seen.add(key)
                kept.append(f)
                count += 1
        tiers.append(kept)
    return tiers


def find_templates(
    harness: str | Path,
    needed: Sequence[str],
    extra: Sequence[str | Path] = (),
    preferred: Sequence[str | Path] = (),
) -> list[Path]:
    """The templates files that define all the templates `needed` of the harness file `harness`
    (and the templates that those files use in turn), in an order that defines each template
    before it is used; [] when they are not all found. A template comes from the first tier of
    files that defines it (`_candidate_tiers`): the files `preferred`, then the templates files
    next to the harness (`TEMPLATE_PLACES`), then the files `extra` (for example the files
    chosen last time), so that a file of an earlier project never wins over the file next to
    the harness. Raises `TemplatesConflictError` when two files of one tier define a needed
    template differently. A file that cannot be read is skipped. Reads only; YAML with the
    safe loader."""
    path = Path(harness)
    tiers = _candidate_tiers(path, extra, preferred)
    defines: dict[Path, set[str]] = {}
    uses: dict[Path, set[str]] = {}
    bodies: dict[Path, dict[str, str]] = {}
    for f in (f for tier in tiers for f in tier):
        try:
            text = _one_document(_read(f))
            found, used = _anchors(text, f.name)
            if found:
                bodies[f] = _anchor_texts(text, f.name)
        except ToolImportError:
            continue
        if found:
            defines[f] = found
            uses[f] = {a for a, _ in used}
    conflicts: dict[str, list[Path]] = {}

    def owner_of(a: str) -> Path | None:
        for tier in tiers:
            having = [f for f in tier if a in defines.get(f, ())]
            if having:
                if len({bodies[f].get(a) for f in having}) > 1:
                    conflicts[a] = having
                return having[0]
        return None

    owner: dict[str, Path] = {}
    chosen: list[Path] = []
    todo = list(needed)
    while todo:
        a = todo.pop(0)
        if a in owner:
            continue
        src = owner_of(a)
        if src is None:
            return []
        owner[a] = src
        if src not in chosen:
            chosen.append(src)
            todo += [u for u in uses[src] if u not in defines[src]]
    if conflicts:
        files = list(dict.fromkeys(f for fs in conflicts.values() for f in fs))
        raise TemplatesConflictError(path.name, list(conflicts), files)
    files = list(defines)
    chosen.sort(key=files.index)  # the order of the folder, as the tool reads it
    ordered: list[Path] = []  # each file after the files that define what it uses

    def ready(f: Path) -> bool:
        return all(owner[u] in ordered or owner[u] == f for u in uses[f] if u in owner)

    while chosen:
        nxt = next((f for f in chosen if ready(f)), chosen[0])  # a loop: keep the order found
        ordered.append(nxt)
        chosen.remove(nxt)
    return ordered


def _load_harness(
    path: Path, templates: Sequence[Path], without_templates: bool = False
) -> tuple[dict[str, Any], set[str]]:
    """The harness file with the templates files in front of it, read as the tool reads it.
    Returns the data and the top-level keys that the harness file itself holds.
    `without_templates`: a template that no file defines is an empty stand-in (`_stand_ins`)
    instead of a `MissingTemplatesError`."""
    texts = [(f.name, _one_document(_read(f))) for f in templates]
    defined: set[str] = set()
    inner: list[str] = []  # the templates that the templates files use
    for name, text in texts:
        found, uses = _anchors(text, name)
        defined |= found
        inner += [a for a, _ in uses]
    htext = _one_document(_read(path))
    own, used = _anchors(htext, path.name)
    missing = [(a, line) for a, line in used if a not in defined and a not in own]
    if without_templates:
        absent = [a for a in [*inner, *(a for a, _ in missing)] if a not in defined]
        if absent:
            texts.insert(0, ("(templates not found)", _stand_ins(list(dict.fromkeys(absent)))))
    elif missing:
        names = list(dict.fromkeys(a for a, _ in missing))
        raise MissingTemplatesError(path.name, names, missing[0][1], bool(templates))
    pieces: list[_Piece] = []
    first = 0
    for name, text in texts:
        pieces.append(_Piece(name, first, text))
        first += text.count("\n")
    pieces.append(_Piece(path.name, first, htext))
    loader, root = _compose(pieces)
    try:
        if root is None:
            raise ToolImportError(f"{path.name}: the file is empty.")
        own_keys = {
            str(k.value)
            for k, _ in root.value
            if isinstance(k, ScalarNode) and k.start_mark.line >= first
        }
        data = _construct(loader, root, pieces)
    finally:
        loader.dispose()
    _check_size(path.name, data)
    if not isinstance(data, dict):
        raise ToolImportError(f"{path.name}: the file holds no harness.")
    return data, own_keys


@dataclass(frozen=True)
class _Template:
    anchor: str
    section: str | None  # the top-level key that holds it (None: deeper in a part)
    file: Path
    line: int  # in `file`, from 1
    data: dict[str, Any]


def _read_templates(files: Sequence[Path]) -> list[_Template]:
    """The anchored mappings of the templates files (read as one text, so that a file can use
    an anchor of a file before it)."""
    pieces = _pieces(files)
    loader, root = _compose(pieces)
    try:
        if root is None:
            return []
        section_of: dict[int, str] = {}
        for key, value in root.value:
            items: Iterable[Node] = ()
            if isinstance(value, SequenceNode):
                items = value.value
            elif isinstance(value, MappingNode):
                items = (v for _k, v in value.value)
            for node in items:
                section_of.setdefault(id(node), str(key.value))
        by_name = {f.name: f for f in files}
        out: list[_Template] = []
        for anchor, node in loader.anchored:
            if not isinstance(node, MappingNode):
                continue
            name, line = _where(pieces, node.start_mark.line)
            data = _construct(loader, node, pieces)
            _check_size(name, data)
            section = section_of.get(id(node))
            out.append(_Template(anchor, section, by_name[name], line, copy.deepcopy(dict(data))))
    finally:
        loader.dispose()
    return out


def read_tool_templates(path: str | Path) -> dict[str, dict[str, Any]]:
    """The part templates of a templates file (or of each file of a templates folder) of the
    tool: each anchor (`&name`) of a mapping, with the mapping (its merges resolved). Raises
    `ToolImportError` with the file and the line."""
    return {t.anchor: t.data for t in _read_templates(template_files([path]))}
