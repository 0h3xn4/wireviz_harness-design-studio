# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Import the harness files and the part templates of a team's own WireViz tool into pure
WireViz with the sidecar, and into the connector library.

The tool format is WireViz YAML with two more keys on a connector, `pinlevel` and `pinfunction`
(one value for each pin, in the order of the pins, as `pinlabels`). A part can come from a
template: `<<: *name` merges the part `&name` of a templates file of the tool into the part.
A templates file is `<section>: [- &name {...}, ...]` (sections `connectors`, `devices`,
`splices`, `ferrules`, `cables`). The tool puts the text of its templates files in front of
the harness file, so that YAML resolves the anchors; this module does the same with the
templates files (or the templates folder) that the person gives, or that `find_templates`
finds next to the harness. Without them an anchor is not found: that is an error that names
the anchor, because a part is never guessed. Only when the person asks (`without_templates`)
such a part is imported with what the harness file says of it: the pins or wires that its
connections use, and a WireViz note that its template was not found (`_fill_stand_ins`).

What the import makes of a harness (`import_tool_harness`):
- `pinlevel` -> the sidecar pin `level`, `pinfunction` -> the sidecar pin `function`, by
  position, as the tool reads them; `pinlabels` stay (WireViz). The placeholders of the tool
  (`PLACEHOLDERS`: '', '-', '/', 'NC', ...) are not data: they are not written, and the notes
  list the pins that have them.
- A key that upstream WireViz does not know is not written; the notes name it.
- The picture of a part (`image.src`, relative to the harness or to the templates folder) is
  kept with the same relative path; `ToolHarnessDoc.save` copies it next to the output file.
  A path that leaves its folder, or a picture that is not there, is not written (a note).
- A text with an HTML link (`<a href=...>`) stays as it is; a note says that it holds a link.
  hds never opens it.
- A name that WireViz keeps but that hds or Graphviz cannot hold (`:`, `.`, `<`, `>`, `&`,
  spaces at the ends, a leading `__`, an arrow) gets a new name; the connections follow.
- `metadata.company` with HTML: WireViz writes the field into the title block of its HTML
  page as it is, and the tool puts a picture tag of the company logo there. The logo stays as
  a local picture: a new `<img>` tag with only its path, size and text, the path inside the
  folder of the harness (`logo/<name>` for a path that leaves it), and the save copies the
  picture next to the `.yml` (a note; a logo that is not found keeps its path, with a note to
  put the picture there). A link (`http:`, `data:`, ...) or a file that is no picture is not
  kept: hds opens no link. Other HTML loses its tags; only its text stays.
- A cable `length` of 0 is the empty value of the tool: it is not written. A length without a
  unit is written only when the person gives its unit (`length_unit`, `m` or `mm`): then the unit
  is written into the `.yml` (`length_unit`), with a note. Without it the length is not written
  (WireViz would read it in metres, a BOM 1000 times too long for a length meant in mm), with a
  note that names the value: the rule `length-missing` then reports the cable at each Check
  until the length is typed with its unit (HF3-05). No unit is guessed (rule 5). A gauge
  without a unit is not written, with a note: `24` may mean 24 AWG or 24 mm2, and hds does not
  guess (AUD-04).

An import over a harness that is there (`reimport`, R67): the import makes only the pin `level`
and `function` of the sidecar; every other key of the old sidecar (links, mates, requirement IDs,
check records, library links, waivers, layout) stays (`merge_sidecar`), a key whose connector,
pin or wire is gone is dropped, and `Reimport.lines` is the change list (`hds.diff` for the
harness). A harness that cannot be read stops the import, so that no sidecar goes without a word.

Many files at once (`import_tool_files`): each harness file of the given files and folders
(`harness_files`: a folder gives its harness files, not its templates files, sidecars or the
files that the import wrote) becomes `<stem>.yml` in one output folder, each with its own notes
or its problem. A file that fails does not stop the others.

A file is never larger than `MAX_BYTES` (a picture `MAX_PICTURE_BYTES`); YAML is read with the
safe loader only. `import_tool_harness` writes no file; `ToolHarnessDoc.save` writes the `.yml`,
the sidecar and the pictures next to the given file; `import_tool_templates` writes only into
the given library folder."""

from __future__ import annotations

import copy
import dataclasses
import html
import json
import os
import re
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, fields
from decimal import Decimal
from pathlib import Path, PurePosixPath, PureWindowsPath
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

from hds.adapter import (
    HTML_TAG,
    IMG_TAG,
    LOGO_SUFFIXES,
    HarnessError,
    HarnessView,
    check_sidecar,
    company_logos,
    company_text,
    harness_keys,
    logo_path,
    logo_paths,
    parse_harness,
)
from hds.config import Config
from hds.diff import FieldChange, HarnessDiff, diff_views
from hds.files import atomic_write, remove_with_backup
from hds.library import CABLE_PLACE_ATTRS, ENTRY_SUFFIXES, CableEntry, LibraryError, read_file
from hds.meta import Meta, MetaError, PinMeta, WireMeta, meta_path_for, read_utf8, yaml_error
from hds.pin_rows import natural_key
from hds.yaml_writer import (
    DocError,
    HarnessDoc,
    copy_picture,
    length_number,
    normalise,
    same_picture,
)
from wireviz.DataClasses import Cable, Connector
from wireviz.wv_helper import expand, is_arrow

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

    def compose_node(self, parent: Node | None, index: Any) -> Node | None:
        event = self.peek_event()  # type: ignore[no-untyped-call]
        anchor = None if isinstance(event, AliasEvent) else event.anchor
        node = super().compose_node(parent, index)
        if anchor is not None and node is not None:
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


# ---- notes --------------------------------------------------------------------------------------
class _Notes:
    """The notes for the person, in the order found; the same note once."""

    def __init__(self, by_position: bool = False, length_unit: str | None = None) -> None:
        self.lines: list[str] = []
        # the unit that the person gives to the lengths without a unit (None: kept as written)
        self.length_unit = length_unit
        self.bare: list[tuple[str, str]] = []  # (cable, length as written) without a unit
        self.dropped: dict[str, list[str]] = {}  # an unknown key -> the parts with it
        self.links: list[str] = []  # the parts with a link in a text
        self.moved: list[str] = []  # the parts whose pin levels or functions moved
        self.grouped: dict[str, list[str]] = {}  # a note -> the parts it is about
        # read a `pinlevel` or `pinfunction` list of another length than the pins by position
        # (the person confirmed it); else such a list is not written (AUD-52)
        self.by_position = by_position
        self.misaligned: list[str] = []  # the parts with such a list that was not written
        # (part, key, values, pins) of each such list
        self.misfits: list[tuple[str, str, int, int]] = []
        # a part whose template no file defines (new name -> name in the file, template)
        self.stand_ins: dict[str, tuple[str, str]] = {}
        self.unfound: list[str] = []  # the stand-ins that were imported

    def group(self, text: str, owner: str) -> None:
        """One note for each `text`, with the list of the parts (`owner`) it is about."""
        owners = self.grouped.setdefault(text, [])
        if owner not in owners:
            owners.append(owner)

    def add(self, text: str) -> None:
        if text not in self.lines:
            self.lines.append(text)

    def finish(self) -> list[str]:
        if self.unfound:  # first: these parts are not complete
            self.lines.insert(
                0,
                f"{_some(self.unfound)}: the template is not found, so "
                f"{'this part has' if len(self.unfound) == 1 else 'these parts have'} only "
                "the pins and wires that the harness uses, and no type or part number. The "
                "drawing says so. Import again with the templates file to get the full parts.",
            )
        for text, parts in self.grouped.items():
            self.add(f"{_some(parts)}: {text}")
        for key, parts in self.dropped.items():
            self.add(f"The key {key} is not a WireViz key: not written ({_some(parts)}).")
        if self.links:
            self.add(
                f"{_some(self.links)}: a text holds an HTML link (<a href=...>). It stays as "
                "text; hds does not open it."
            )
        if self.moved:
            self.add(
                f"The pin levels and functions (pinlevel, pinfunction) of {_some(self.moved)} "
                "are kept in the .meta.yaml file next to the harness."
            )
        self.dropped, self.links, self.moved, self.grouped = {}, [], [], {}
        self.unfound = []
        return list(self.lines)


def _some(items: Sequence[str], n: int = 5) -> str:
    """The first `n` names of `items`; a name with a comma in quotes, so that the list reads
    right ("Single wire, PTFE, red" is one cable)."""
    shown = [f'"{x}"' if "," in x else x for x in items[:n]]
    return ", ".join(shown) + (f" and {len(items) - n} more" if len(items) > n else "")


# ---- pictures -----------------------------------------------------------------------------------
class _Pictures:
    """The pictures of the parts: each relative `image.src` and the file it names in one of
    `bases` (the folders of the harness and of the templates files)."""

    def __init__(self, bases: Sequence[Path]) -> None:
        self.bases = list(dict.fromkeys(b.resolve() for b in bases))
        self.files: dict[str, Path] = {}

    def take(self, owner: str, image: object, notes: _Notes) -> dict[str, Any] | None:
        """The image of a part with its relative `src`, or None (with a note) when it cannot be
        kept."""
        src = image.get("src") if isinstance(image, Mapping) else None
        if not isinstance(src, str) or not src.strip():
            notes.add(f"{owner}: the image has no src (a picture file): not written.")
            return None
        rel = _relative(src)
        if rel is None:
            notes.add(
                f"{owner}: the picture {src} is not a path inside the folder of the files: not "
                "written."
            )
            return None
        if rel not in self.files:
            for base in self.bases:
                found = (base / rel).resolve()
                if found.is_relative_to(base) and found.is_file():
                    self.files[rel] = found
                    break
            else:
                notes.add(
                    f"{owner}: the picture {rel} is not next to the harness or the templates: "
                    "not written."
                )
                return None
        if self.files[rel].stat().st_size > MAX_PICTURE_BYTES:
            notes.add(f"{owner}: the picture {rel} is larger than 20 MB: not written.")
            del self.files[rel]
            return None
        assert isinstance(image, Mapping)
        return {**image, "src": rel}


def _relative(src: str) -> str | None:
    """`src` as a relative path in `/` form that stays inside its folder, or None."""
    text = src.strip().replace("\\", "/")
    if PurePosixPath(text).is_absolute() or PureWindowsPath(text).drive:
        return None
    parts = [p for p in PurePosixPath(text).parts if p not in ("", ".")]
    if not parts or ".." in parts:
        return None
    return "/".join(parts)


def _with_sources(data: Mapping[str, Any], files: Mapping[str, Path]) -> dict[str, Any]:
    """A copy of the WireViz data with each picture path replaced by its source file."""
    out = copy.deepcopy(dict(data))
    for section in ("connectors", "cables"):
        for attrs in (out.get(section) or {}).values():
            image = attrs.get("image") if isinstance(attrs, dict) else None
            if isinstance(image, dict) and image.get("src") in files:
                image["src"] = str(files[image["src"]])
    return out


def _pictures_of(data: Mapping[str, Any]) -> set[str]:
    out: set[str] = set()
    for section in ("connectors", "cables"):
        for attrs in (data.get(section) or {}).values():
            image = attrs.get("image") if isinstance(attrs, dict) else None
            if isinstance(image, dict) and isinstance(image.get("src"), str):
                out.add(image["src"])
    return out


def _target(folder: Path, rel: str) -> Path:
    target = (folder / rel).resolve()
    if not target.is_relative_to(folder.resolve()):
        raise ToolImportError(f"The picture {rel} would leave the folder {folder}.")
    return target


# ---- the parts ----------------------------------------------------------------------------------
def _is_placeholder(value: object) -> bool:
    return value is None or (
        isinstance(value, str) and value.strip().casefold() in {p.casefold() for p in PLACEHOLDERS}
    )


def _shown(value: object) -> str:
    return "empty" if value is None or str(value).strip() == "" else str(value).strip()


def _pins_text(pins: Sequence[str]) -> str:
    shown = ", ".join(pins[:12]) + (f" and {len(pins) - 12} more" if len(pins) > 12 else "")
    return f"pin {shown}" if len(pins) == 1 else f"pins {shown}"


def _has_link(value: object) -> bool:
    if isinstance(value, str):
        return bool(_LINK.search(value))
    if isinstance(value, Mapping):
        return any(_has_link(v) for v in value.values())
    if isinstance(value, list):
        return any(_has_link(v) for v in value)
    return False


def _clean_part(
    owner: str,
    attrs: object,
    allowed: frozenset[str],
    notes: _Notes,
    pictures: _Pictures,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """The WireViz attributes of a part, and its tool keys (`pinlevel`, `pinfunction`)."""
    if attrs is None:
        attrs = {}
    if not isinstance(attrs, Mapping):
        raise ToolImportError(f"{owner}: give the part as a mapping of keys.")
    out: dict[str, Any] = {}
    tool: dict[str, Any] = {}
    for key, value in attrs.items():
        k = str(key)
        if k in (LEVEL_KEY, FUNCTION_KEY, _MISSING):
            tool[k] = value
        elif k not in allowed:
            notes.dropped.setdefault(k, []).append(owner)
        elif k == "image":
            image = pictures.take(owner, value, notes)
            if image is not None:
                out[k] = image
        else:
            out[k] = value
    if _has_link(out) and owner not in notes.links:
        notes.links.append(owner)
    return out, tool


def _number(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            return None
    return None


def _num_text(value: object) -> str:
    n = _number(value)
    return str(value).strip() if n is None else (str(int(n)) if n.is_integer() else str(n))


def _cable_values(owner: str, attrs: dict[str, Any], notes: _Notes) -> None:
    """The length 0 of the tool is no length; a length without a unit gets the unit that the
    person gave (`notes.length_unit`), else it is not written, with a note that names it
    (HF3-05); a gauge without a unit is not written, with a note."""
    if "length" in attrs:
        n = _number(attrs["length"])
        if n == 0:
            del attrs["length"]
            notes.group("the length 0 is the empty value of the tool: not written.", owner)
        elif n is not None and "length_unit" not in attrs:
            shown = _shown(attrs["length"])
            notes.bare.append((owner, shown))
            if notes.length_unit is None:
                del attrs["length"]  # WireViz would read it in metres (HF3-05)
                notes.group(
                    f"the length {shown} has no unit: not written (WireViz would read it in "
                    "metres). Check reports the cable (length-missing) until you type the "
                    f"length with its unit, {shown} mm or {shown} m as the drawing of the tool "
                    "says.",
                    owner,
                )
            else:
                attrs["length"] = length_number(Decimal(repr(n)))
                attrs["length_unit"] = notes.length_unit
                notes.group(
                    "the length had no unit; it is written in "
                    f"{BARE_LENGTH_UNITS[notes.length_unit]}, as chosen. Check it.",
                    owner,
                )
    gauge = attrs.get("gauge")
    if "gauge" in attrs and _number(gauge) is not None and "gauge_unit" not in attrs:
        del attrs["gauge"]  # 24 may be 24 AWG or 24 mm2: not guessed (AUD-04)
        text = _num_text(gauge)
        notes.group(
            f"the gauge {text} has no unit: not written. Give it with its unit, for example "
            f"{text} AWG or {text} mm2.",
            owner,
        )


def _pin_values(
    owner: str, key: str, word: str, values: object, pins: Sequence[str], notes: _Notes
) -> dict[str, str]:
    """`pinlevel` or `pinfunction` of a part, read by position as the tool reads them: pin ->
    text. Placeholders and values that are not a text are left out, with a note."""
    if values is None:
        return {}
    if not isinstance(values, list):
        notes.add(f"{owner}: {key} is not a list of values (one for each pin): not written.")
        return {}
    if values and len(values) != len(pins):
        if not notes.by_position:  # decision D20: refused unless the person confirms (AUD-52)
            notes.add(
                f"{owner}: {key} has {len(values)} values for {len(pins)} pins, so it is left "
                "out: which value belongs to which pin is not sure. Correct the list in the "
                "file, or import again and use the list from pin 1 on."
            )
            notes.misaligned.append(owner)
            notes.misfits.append((owner, key, len(values), len(pins)))
            return {}
        notes.add(
            f"{owner}: {key} has {len(values)} values for {len(pins)} pins. They are read in "
            "the order of the pins, as asked; check them."
        )
    out: dict[str, str] = {}
    placeholders: list[str] = []
    shown: list[str] = []
    other: list[str] = []
    for pin, value in zip(pins, values, strict=False):
        if _is_placeholder(value):
            placeholders.append(pin)
            if _shown(value) not in shown:
                shown.append(_shown(value))
        elif isinstance(value, bool) or not isinstance(value, (str, int, float)):
            other.append(pin)
        else:
            out[pin] = str(value).strip()
    if placeholders:
        notes.add(
            f"{owner}: the {word} of {_pins_text(placeholders)} is a placeholder of the tool "
            f"({', '.join(shown)}), not data: not written."
        )
    if other:
        notes.add(
            f"{owner}: the {word} of {_pins_text(other)} is not a text (write it in quotes): "
            "not written."
        )
    if len(values) > len(pins):
        notes.add(f"{owner}: the {key} values after the last pin are not written.")
    return out


def _pin_meta(
    owner: str, tool: Mapping[str, Any], pins: Sequence[str], notes: _Notes
) -> dict[str, PinMeta]:
    levels = _pin_values(owner, LEVEL_KEY, "level", tool.get(LEVEL_KEY), pins, notes)
    functions = _pin_values(owner, FUNCTION_KEY, "function", tool.get(FUNCTION_KEY), pins, notes)
    out: dict[str, PinMeta] = {}
    for pin in pins:
        rec = {k: v for k, v in (("level", levels.get(pin)), ("function", functions.get(pin))) if v}
        if rec:
            try:
                out[pin] = PinMeta.read(f"pins.{pin}", rec)
            except MetaError as exc:  # not expected: the values are texts
                raise ToolImportError(f"{owner}: {exc}") from exc
    if out and owner not in notes.moved:
        notes.moved.append(owner)
    return out


# ---- names --------------------------------------------------------------------------------------
def _name_problem(name: object, sep: str) -> str | None:
    """Why `name` cannot be a connector or cable name in hds, or None."""
    if not isinstance(name, str):
        return "it is not a text"
    if not name.strip():
        return "it is empty"
    if name != name.strip():
        return "it has spaces at the ends"
    if sep and sep in name:
        return f"it holds '{sep}', which WireViz reads as a template"
    m = _BAD_NAME.search(name)
    if m:
        ch = m.group(0)
        return f"it holds '{ch}'" if ch.isprintable() else "it holds a control character"
    if name.startswith("__"):
        return "it starts with __"
    if is_arrow(name):
        return "WireViz reads it as an arrow"
    return None


def _new_name(name: object, sep: str, taken: set[str], prefix: str) -> str:
    base = _BAD_NAME.sub("_", str(name))
    if sep:
        base = base.replace(sep, "_")
    base = base.strip().lstrip("_").strip()
    if not base or is_arrow(base):
        base = prefix
    new, n = base, 2
    while new in taken or _name_problem(new, sep):
        new = f"{base}_{n}"
        n += 1
    return new


def _names(
    connectors: Sequence[object], cables: Sequence[object], sep: str, notes: _Notes, file: str
) -> tuple[dict[object, str], dict[object, str]]:
    """The new name of each connector and cable (the same name where it can stay)."""
    both = set(connectors) & set(cables)
    if both:
        raise ToolImportError(
            f"{file}: {sorted(map(str, both))[0]} is the name of a connector and of a cable. "
            "Give one of them another name in the tool."
        )
    taken = {str(n) for n in [*connectors, *cables] if _name_problem(n, sep) is None}
    maps: list[dict[object, str]] = []
    for names, prefix, word in ((connectors, "J", "connector"), (cables, "W", "cable")):
        rename: dict[object, str] = {}
        for name in names:
            why = _name_problem(name, sep)
            if why is None:
                rename[name] = str(name)
                continue
            new = _new_name(name, sep, taken, prefix)
            taken.add(new)
            rename[name] = new
            notes.add(f"The {word} name '{name}' cannot stay ({why}): it is {new} now.")
        maps.append(rename)
    return maps[0], maps[1]


def _hashable(value: object) -> bool:
    return isinstance(value, (str, int, float, bool)) or value is None


def _rename_item(item: object, rename: Mapping[object, str]) -> object:
    if isinstance(item, Mapping):
        return {(rename.get(k, k) if _hashable(k) else k): v for k, v in item.items()}
    if isinstance(item, list):
        return [_rename_item(x, rename) for x in item]
    if _hashable(item) and item in rename:
        return rename[item]
    return item


# ---- the harness --------------------------------------------------------------------------------
def _used_pins(connections: object) -> dict[str, list[Any]]:
    """The pins (of a connector) or wires (of a cable) that the connection sets use, by name, in
    the order of the file (WireViz ranges such as `1-4` expanded)."""
    used: dict[str, list[Any]] = {}
    for entry in connections if isinstance(connections, list) else []:
        for item in entry if isinstance(entry, list) else []:
            if not isinstance(item, dict):
                continue
            for name, pins in item.items():
                if not isinstance(name, str) or not isinstance(pins, (list, int, str)):
                    continue
                seen = used.setdefault(name, [])
                for x in expand(pins):
                    if x not in seen:
                        seen.append(x)
    return used


def _fill_stand_ins(raw: dict[str, Any], notes: _Notes) -> None:
    """The parts whose template no file defines (`without_templates`) with only what the
    harness file says: a connector without pins gets the pins that its wires use, a cable
    without wires as many wires as the highest wire number used (and a shield when `s` is
    used). A WireViz note on the part says that its template was not found, so the drawing
    shows it. A part that no wire uses is left out. Nothing else is filled in (rule 5)."""
    if not notes.stand_ins:
        return
    used = _used_pins(raw.get("connections"))
    connectors = raw.get("connectors") or {}
    cables = raw.get("cables") or {}
    for new, (owner, template) in notes.stand_ins.items():
        pins = used.get(new, [])
        part = connectors.get(new) if new in connectors else cables.get(new)
        if not isinstance(part, dict):
            continue
        if new in connectors and not any(
            part.get(k) for k in ("pincount", "pins", "pinlabels", "pincolors")
        ):
            numbers = sorted(x for x in pins if isinstance(x, int))
            pins = numbers + [x for x in pins if not isinstance(x, int)]
            if not pins:
                del connectors[new]
                notes.group(f"left out: template {template} not found and no wire uses it.", owner)
                continue
            part["pins"] = pins
        elif new in cables and not part.get("wirecount") and not part.get("colors"):
            wires = [x for x in pins if isinstance(x, int)]
            if not wires:
                del cables[new]
                notes.group(f"left out: template {template} not found and no wire uses it.", owner)
                continue
            part["wirecount"] = max(wires)
            if "s" in pins:
                part["shield"] = True
        text = f"Template {template} not found"
        old = part.get("notes")
        part["notes"] = f"{old}\n{text}" if isinstance(old, str) and old else text
        notes.unfound.append(owner)


class ToolHarnessDoc(HarnessDoc):
    """A harness imported from the tool. `pictures` maps each picture path of the `.yml`
    (relative, `/` form) to its source file; `check` finds them there and `save` copies them
    next to the file, as for each `HarnessDoc` (see `hds.yaml_writer`)."""

    def __init__(
        self,
        data: dict[str, Any] | None = None,
        meta: Meta | None = None,
        pictures: Mapping[str, Path] | None = None,
    ) -> None:
        super().__init__(data, meta, pictures=pictures)


def _logo_tag(rel: str, attrs: Mapping[str, str]) -> str:
    """A new `<img>` tag of the logo `rel`: only its picture, its size and its text, so that
    the HTML page of WireViz gets nothing else from the field."""
    out = f'<img src="{html.escape(rel, quote=True)}"'
    for key in ("width", "height"):
        value = attrs.get(key, "").strip()
        if _SIZE.fullmatch(value):
            out += f' {key}="{value}"'
    alt = attrs.get("alt", "").strip()
    if alt:
        out += f' alt="{html.escape(alt, quote=True)}"'
    return out + ">"


def _local_picture(src: str) -> bool:
    """True when `src` is the relative path of a picture file (`..` allowed), not a link, an
    absolute path or another kind of file."""
    text = src.strip().replace("\\", "/")
    if not text or _SCHEME.match(text) or PurePosixPath(text).is_absolute():
        return False
    return not PureWindowsPath(text).drive and text.lower().endswith(LOGO_SUFFIXES)


def _find_logo(src: str, pictures: _Pictures) -> Path | None:
    """The local picture file of the logo path `src` (relative to the harness or to a templates
    folder; `..` is allowed, as the tool writes it), or None."""
    if not _local_picture(src):
        return None
    text = src.strip().replace("\\", "/")
    for base in pictures.bases:
        found = (base / text).resolve()
        if found.is_file() and found.stat().st_size <= MAX_PICTURE_BYTES:
            return found
    return None


def _company(meta: dict[str, Any], notes: _Notes, pictures: _Pictures) -> None:
    """`metadata.company` with the logo of the tool kept as a local picture (a new `<img>` tag
    with a path in the folder of the harness; the save copies the file) and the other HTML
    removed. A link or a file that is no picture is not kept."""
    value = meta.get("company")
    if not isinstance(value, str) or not _ANY_TAG.search(value):
        return
    tags: list[str] = []
    for attrs in company_logos(value):
        src = attrs.get("src", "")
        found = _find_logo(src, pictures)
        rel = logo_path(src)
        if rel is None and not _local_picture(src):
            notes.add(
                f"metadata.company: the logo {src or '(no src)'} is not a picture file on this "
                "computer (a link, or another kind of file): not written. hds opens no link."
            )
            continue
        if rel is None:  # out of the folder of the harness: next to it, in logo/
            rel = f"logo/{PurePosixPath(src.strip().replace(chr(92), '/')).name}"
        if found is not None:
            if pictures.files.setdefault(rel, found) != found:
                notes.add(f"metadata.company: two logos are named {rel}: the first one is kept.")
                continue
            notes.add(
                f"metadata.company: the logo {src} is kept as {rel}; the save copies it next to "
                "the .yml, and the HTML page shows it in the title block."
            )
        else:
            notes.add(
                f"metadata.company: the logo file {src} is not there. Put the logo at {rel} "
                "next to the saved .yml: the HTML page shows it from there."
            )
        tags.append(_logo_tag(rel, attrs))
    others = IMG_TAG.sub(" ", value)
    text = company_text(others)
    if HTML_TAG.search(others):
        notes.add(
            "metadata.company held other HTML: only its text is kept (WireViz writes the field "
            "into its HTML page as it is)."
        )
    company = " ".join([*tags, text]).strip()
    if company:
        meta["company"] = company
    else:
        del meta["company"]


def _parts(
    data: Mapping[str, Any], own: set[str], file: str, notes: _Notes
) -> list[tuple[object, Any]]:
    """The connectors of the harness, also those of the other part sections of the tool
    (`devices`, `splices`, `ferrules`), in the order of the file."""
    out: list[tuple[object, Any]] = []
    for section in CONNECTOR_SECTIONS:
        if section not in own:
            continue
        parts = data.get(section)
        if parts is None:
            continue
        if not isinstance(parts, Mapping):
            raise ToolImportError(f"{file}: {section}: give a mapping of parts with their names.")
        if section != "connectors" and parts:
            notes.add(f"The {section} of the tool are WireViz connectors now.")
        out.extend(parts.items())
    return out


def _top_level(
    data: Mapping[str, Any], own: set[str], notes: _Notes, pictures: _Pictures
) -> dict[str, Any]:
    """The WireViz top-level keys of the harness file (not those of the templates), with a note
    for each other key; the HTML of `metadata.company` is made text."""
    for key in data:
        if key in own and key not in WIREVIZ_KEYS and key not in CONNECTOR_SECTIONS:
            notes.add(f"The top-level key {key} is not a WireViz key: not written.")
    raw: dict[str, Any] = {k: data[k] for k in WIREVIZ_KEYS if k in own and k in data}
    if isinstance(raw.get("metadata"), dict):
        raw["metadata"] = dict(raw["metadata"])
        _company(raw["metadata"], notes, pictures)
    return raw


def _separator(raw: Mapping[str, Any]) -> str:
    """The template separator of WireViz (`options.template_separator`, default `.`)."""
    options = raw.get("options")
    return str(options.get("template_separator", ".")) if isinstance(options, dict) else "."


def _harness_parts(
    data: Mapping[str, Any], own: set[str], file: str, notes: _Notes
) -> tuple[list[tuple[object, Any]], list[tuple[object, Any]]]:
    """The connectors (of all part sections) and the cables of the harness file, in the order of
    the file. A connector written twice is a `ToolImportError`."""
    conn_parts = _parts(data, own, file, notes)
    cab_src = data.get("cables") if "cables" in own else None
    if cab_src is not None and not isinstance(cab_src, Mapping):
        raise ToolImportError(f"{file}: cables: give a mapping of cables with their names.")
    cab_parts = list((cab_src or {}).items())
    seen: set[object] = set()
    for name, _ in conn_parts:
        if name in seen:
            raise ToolImportError(f"{file}: the connector {name} is written twice.")
        seen.add(name)
    return conn_parts, cab_parts


_ToolKeys = dict[str, tuple[str, dict[str, Any]]]  # new name -> (tool name, tool-only keys)


def _clean_harness_parts(
    conn_parts: Sequence[tuple[object, Any]],
    cab_parts: Sequence[tuple[object, Any]],
    names: tuple[Mapping[object, str], Mapping[object, str]],
    notes: _Notes,
    pictures: _Pictures,
) -> tuple[dict[str, Any], dict[str, Any], _ToolKeys]:
    """The WireViz connectors and cables under their new names, and the keys of the tool of each
    connector (pinlevel, pinfunction) for the sidecar. A key of the tool in a cable is dropped
    (a note)."""
    conn_names, cab_names = names
    connectors: dict[str, Any] = {}
    tool_keys: _ToolKeys = {}
    for name, attrs in conn_parts:
        new = conn_names[name]
        connectors[new], tool = _clean_part(str(name), attrs, CONNECTOR_KEYS, notes, pictures)
        if _MISSING in tool:
            notes.stand_ins[new] = (str(name), str(tool.pop(_MISSING)))
        tool_keys[new] = (str(name), tool)
    cables: dict[str, Any] = {}
    for name, attrs in cab_parts:
        new = cab_names[name]
        cables[new], tool = _clean_part(str(name), attrs, CABLE_KEYS, notes, pictures)
        if _MISSING in tool:
            notes.stand_ins[new] = (str(name), str(tool.pop(_MISSING)))
        for key in tool:
            notes.dropped.setdefault(key, []).append(str(name))
        _cable_values(str(name), cables[new], notes)
    return connectors, cables, tool_keys


def _harness_doc(raw: dict[str, Any], pictures: _Pictures, file: str) -> ToolHarnessDoc:
    """The document of the imported WireViz data in the normal form, with the relative picture
    paths of `raw` and the pictures that it uses."""
    try:
        normal = normalise(_with_sources(raw, pictures.files))
    except HarnessError as exc:
        raise ToolImportError(f"{file}: WireViz cannot read the imported harness: {exc}") from exc
    for section in ("connectors", "cables"):  # the relative picture paths again
        for name, attrs in normal[section].items():
            image = raw[section].get(name, {}).get("image")
            if image is not None and "image" in attrs:
                attrs["image"] = copy.deepcopy(image)
    used = _pictures_of(normal) | logo_paths(normal)
    return ToolHarnessDoc(normal, pictures={r: f for r, f in pictures.files.items() if r in used})


def import_tool_harness(
    path: str | Path,
    templates: Sequence[str | Path] = (),
    *,
    by_position: bool = False,
    misaligned: list[str] | None = None,
    misfits: list[tuple[str, str, int, int]] | None = None,
    without_templates: bool = False,
    length_unit: str | None = None,
    bare: list[tuple[str, str]] | None = None,
) -> tuple[ToolHarnessDoc, list[str]]:
    """A harness file of the tool as a pure WireViz document with its sidecar, and the notes
    for the person: keys moved and dropped, placeholders, names given anew, pictures, links.
    `templates` are templates files or folders (`template_files`); their text is put in front
    of the harness file, as the tool does, so that `<<: *name` finds its part. Raises
    `ToolImportError` (with the file and the line) when a file cannot be read, an anchor is not
    found, or WireViz refuses the result. Writes no file; `ToolHarnessDoc.save` writes the
    harness with its pictures. A `pinlevel` or `pinfunction` list with another number of values
    than the part has pins is not written (a note) unless `by_position`: then it is read in
    the order of the pins, as the tool reads it. `misaligned` (when given) gets the parts whose
    list was not written for that reason, so that a caller can ask the person (AUD-52), and
    `misfits` (when given) gets (part, key, values, pins) of each such list.
    `without_templates`: a part whose template no file defines is imported with only what the
    harness file says (`_fill_stand_ins`), with a note, instead of a `MissingTemplatesError`.
    `length_unit` (`m` or `mm`, `BARE_LENGTH_UNITS`): the unit of the cable lengths without a
    unit, written into the result; None leaves them out of the `.yml`, with a note that names
    each value (WireViz would read them in metres). `bare`
    (when given) gets (cable, length as written) of each such length, so that a caller can ask
    the person for their unit."""
    if length_unit is not None and length_unit not in BARE_LENGTH_UNITS:
        raise ToolImportError(
            f"'{length_unit}' is not a unit for the lengths without a unit; give m or mm."
        )
    path = Path(path)
    files = template_files(templates)
    data, own = _load_harness(path, files, without_templates)
    notes = _Notes(by_position, length_unit)
    pictures = _Pictures([path.parent, *(f.parent for f in files)])
    raw = _top_level(data, own, notes, pictures)
    sep = _separator(raw)
    conn_parts, cab_parts = _harness_parts(data, own, path.name, notes)
    names = _names([n for n, _ in conn_parts], [n for n, _ in cab_parts], sep, notes, path.name)
    raw["connectors"], raw["cables"], tool_keys = _clean_harness_parts(
        conn_parts, cab_parts, names, notes, pictures
    )
    rename = {**names[0], **names[1]}
    connections = raw.get("connections")
    if connections is not None:
        if not isinstance(connections, list):
            raise ToolImportError(f"{path.name}: connections: give a list of connection sets.")
        raw["connections"] = [_rename_item(entry, rename) for entry in connections]
    _fill_stand_ins(raw, notes)
    doc = _harness_doc(raw, pictures, path.name)
    for cid, (owner, tool) in tool_keys.items():
        if cid not in doc.connectors:
            continue
        pins = _pin_meta(owner, tool, doc.pins(cid), notes)
        if pins:
            doc.meta.pins[cid] = pins
    try:
        doc.check()
    except (HarnessError, MetaError) as exc:
        raise ToolImportError(
            f"{path.name}: WireViz cannot read the imported harness: {exc}"
        ) from exc
    shown = "".join(c if c.isprintable() else "_" for c in path.name)
    doc.header_yml = (
        f"{IMPORTED_HEADER}{shown} (the harness format of the tool).\n"
        "# Pure WireViz YAML; the pin levels and functions are in the sidecar .meta.yaml.\n"
    )
    if misaligned is not None:
        misaligned.extend(notes.misaligned)
    if misfits is not None:
        misfits.extend(notes.misfits)
    if bare is not None:
        bare.extend(notes.bare)
    return doc, notes.finish()


# ---- an import over a harness that exists (R67) -------------------------------------------------
#: The sidecar keys that the import makes: the pin `level` (from `pinlevel`) and `function` (from
#: `pinfunction`). An import over a harness takes these from the new file and keeps every other
#: key of the old sidecar (`merge_sidecar`).
IMPORT_PIN_KEYS = ("level", "function")


@dataclass
class Reimport:
    """What an import over the harness `old` changes (`plan_reimport`): the harness itself (the
    WireViz parts, `hds.diff`), and the sidecar: `meta` is the merged sidecar, `kept` the keys of
    the old sidecar that stay, `replaced` the keys of the import whose value changes, `dropped`
    the keys that go, each with why. The lines are key paths, such as `harness.implements`."""

    old: str  # the old harness, for the list ("W101.yml")
    meta: Meta
    harness: HarnessDiff
    kept: list[str] = field(default_factory=list)
    replaced: list[str] = field(default_factory=list)
    dropped: list[str] = field(default_factory=list)
    # the cables to which the tool file gives no length with a unit (none is written, HF4-25)
    no_length: frozenset[str] = frozenset()

    def lost_lengths(self) -> list[str]:
        """The cables whose length in the harness goes, because the tool file gives none with a
        unit: a length typed in HDS is lost by the import."""
        return [
            c.id
            for c in self.harness.changes
            if c.change == "changed"
            and c.kind == "cable"
            and c.id in self.no_length
            and any(f.name == "length" for f in c.fields)
        ]

    def summary(self) -> str:
        n = self.harness.counts()
        text = (
            f"Import over {self.old}: harness {n['added']} added, {n['removed']} removed, "
            f"{n['changed']} changed; sidecar {len(self.kept)} kept, {len(self.replaced)} "
            f"replaced, {len(self.dropped)} dropped."
        )
        lost = self.lost_lengths()
        if lost:
            text += (
                f" {len(lost)} length{'' if len(lost) == 1 else 's'} of the harness "
                f"({_some(lost)}) {'goes' if len(lost) == 1 else 'go'}: the tool file gives "
                "none with a unit."
            )
        return text

    def lines(self) -> list[str]:
        """The change list: the summary, then what is dropped and replaced (first, so that it is
        not missed in a long list), then the harness changes, then what is kept."""
        out = [self.summary()]
        out += [f"dropped  {d}" for d in self.dropped]
        out += [f"replaced {r}" for r in self.replaced]
        for c in self.harness.changes:
            out.append(f"{c.change:<8} {c.kind} {c.id}")
            if c.change == "changed":
                out += [f"           {f.name}: {self._field(c.kind, c.id, f)}" for f in c.fields]
        out += [f"kept     {k}" for k in self.kept]
        return out

    def _field(self, kind: str, cid: str, f: FieldChange) -> str:
        if kind == "cable" and f.name == "length" and cid in self.no_length:
            # WireViz reads a missing length as 0 m: say what really happens (HF4-25)
            return f"{_json(f.old)} -> none (the tool file gives no length with a unit)"
        return f"{_json(f.old)} -> {_json(f.new)}"


def _json(v: object) -> str:
    return "(none)" if v is None else json.dumps(v, ensure_ascii=False)


def _value(v: object) -> str:
    if isinstance(v, tuple):
        return "[" + ", ".join(map(str, v)) + "]"
    return str(v)


def _record_fields(rec: Any) -> dict[str, Any]:
    return {f.name: getattr(rec, f.name) for f in fields(rec)}


def _set(value: object) -> bool:
    return value is not None and value != ()


class _Merge:
    """The lists of `merge_sidecar` while it runs."""

    def __init__(self) -> None:
        self.kept: list[str] = []
        self.replaced: list[str] = []
        self.dropped: list[str] = []

    def gone(self, path: str, rec: Any, why: str) -> None:
        values = ", ".join(f"{k}: {_value(v)}" for k, v in _record_fields(rec).items() if _set(v))
        self.dropped.append(f"{path} ({values}): {why}" if values else f"{path}: {why}")

    def record(self, path: str, old: Any, new: Any, owned: Collection[str] = ()) -> Any:
        """`old` and `new` (records of one type, either None) as one: each field of `owned` from
        `new` only, each other field from `new` when it holds a value, else from `old`."""
        if old is None:
            return new
        if new is None:
            new = type(old)()
        values: dict[str, Any] = {}
        for name, was in _record_fields(old).items():
            now = getattr(new, name)
            if name in owned:
                values[name] = now
                if _set(was) and not _set(now):
                    self.dropped.append(
                        f"{path}.{name} ({_value(was)}): the new file gives no {name} here"
                    )
                elif _set(was) and was != now:
                    self.replaced.append(f"{path}.{name}: {_value(was)} -> {_value(now)}")
            elif _set(now):
                values[name] = now
                if _set(was) and was != now:
                    self.replaced.append(f"{path}.{name}: {_value(was)} -> {_value(now)}")
            else:
                values[name] = was
                if _set(was):
                    self.kept.append(f"{path}.{name}: {_value(was)}")
        return dataclasses.replace(new, **values)


def _owned_pin_keys(new: Meta, cid: str) -> set[str]:
    """The keys of `IMPORT_PIN_KEYS` that the new file gives for some pin of connector `cid`:
    the new file says them for the whole connector, so an old value of a pin without one goes."""
    return {
        k for k in IMPORT_PIN_KEYS for p in new.pins.get(cid, {}).values() if _set(getattr(p, k))
    }


def merge_sidecar(
    old: Meta,
    new: Meta,
    connectors: Mapping[str, Collection[str]],
    cables: Mapping[str, Collection[str]],
) -> tuple[Meta, list[str], list[str], list[str]]:
    """The sidecar of an import over a harness: the keys that the import makes (`new`; the pin
    keys of `IMPORT_PIN_KEYS` of each connector for which the new file gives them) and every
    other key of `old`, the sidecar of the harness before. `connectors` and `cables` are the
    objects of the new harness (`hds.adapter.harness_keys`): a key of `old` that names no object
    of them is dropped, as is a `rows` that names a pin the connector no longer has. Returns
    (merged sidecar, kept, replaced, dropped) with the key path of each line."""
    m = _Merge()
    out = Meta(waivers=list(old.waivers))
    out.harness = m.record("harness", old.harness, new.harness)
    for cid in sorted(old.connectors.keys() | new.connectors.keys(), key=natural_key):
        path = f"connectors.{cid}"
        if cid not in connectors:
            m.gone(path, old.connectors[cid], f"the new file has no connector {cid}")
            continue
        rec = m.record(path, old.connectors.get(cid), new.connectors.get(cid))
        if rec.rows is not None and rec.rows.missing(connectors[cid]):
            m.dropped.append(f"{path}.rows: connector {cid} has no longer all its pins")
            m.kept.remove(f"{path}.rows: {_value(rec.rows)}")
            rec = dataclasses.replace(rec, rows=None)
        out.connectors[cid] = rec
    for cid in sorted(old.pins.keys() | new.pins.keys(), key=natural_key):
        owned = _owned_pin_keys(new, cid)
        olds, news = old.pins.get(cid, {}), new.pins.get(cid, {})
        pins: dict[str, PinMeta] = {}
        for pin in sorted(olds.keys() | news.keys(), key=natural_key):
            path = f"pins.{cid}.{pin}"
            if pin not in connectors.get(cid, ()):
                why = (
                    f"connector {cid} has no pin {pin}"
                    if cid in connectors
                    else (f"the new file has no connector {cid}")
                )
                m.gone(path, olds[pin], why)
                continue
            pins[pin] = m.record(path, olds.get(pin), news.get(pin), owned)
        if pins:
            out.pins[cid] = pins
    for cab in sorted(old.wires.keys() | new.wires.keys(), key=natural_key):
        olds_w, news_w = old.wires.get(cab, {}), new.wires.get(cab, {})
        wires: dict[str, WireMeta] = {}
        for wire in sorted(olds_w.keys() | news_w.keys(), key=natural_key):
            path = f"wires.{cab}.{wire}"
            if wire not in cables.get(cab, ()):
                why = (
                    f"cable {cab} has no wire {wire}"
                    if cab in cables
                    else (f"the new file has no cable {cab}")
                )
                m.gone(path, olds_w[wire], why)
                continue
            wires[wire] = m.record(path, olds_w.get(wire), news_w.get(wire))
        if wires:
            out.wires[cab] = wires
    out.waivers += [w for w in new.waivers if w not in out.waivers]
    m.kept += [f"waivers: {w.rule_id} @ {w.target}" for w in old.waivers]
    for cid, point in sorted({**old.layout, **new.layout}.items()):
        if cid in connectors:
            out.layout[cid] = point
        else:
            m.dropped.append(f"layout.{cid}: the new file has no connector {cid}")
    return out, m.kept, m.replaced, m.dropped


def _view(doc: HarnessDoc) -> HarnessView:
    """The WireViz parts of `doc` only (no sidecar), for `hds.diff`."""
    return HarnessView(doc.parse(), doc.data, Meta(), Config())


def plan_reimport(doc: HarnessDoc, old: HarnessDoc, old_name: str = "the harness") -> Reimport:
    """What the import `doc` changes over the harness `old` (the harness file or the open
    document before): the harness changes and the merged sidecar (`merge_sidecar`). Neither
    document changes; `apply_reimport` puts the merged sidecar into `doc`."""
    connectors, cables = harness_keys(doc.parse(), doc.data)
    meta, kept, replaced, dropped = merge_sidecar(old.meta, doc.meta, connectors, cables)
    harness = diff_views(_view(old), _view(doc), old_name, "the import")
    cables = doc.data.get("cables") or {}
    no_length = frozenset(
        str(cid) for cid, a in cables.items() if isinstance(a, dict) and "length" not in a
    )
    return Reimport(old_name, meta, harness, kept, replaced, dropped, no_length)


def apply_reimport(doc: HarnessDoc, plan: Reimport) -> None:
    """`doc` with the merged sidecar of `plan`; raises what `HarnessDoc.check` raises."""
    doc.meta = plan.meta
    doc.check()


def reimport(doc: HarnessDoc, target: str | Path) -> Reimport | None:
    """When the harness `target` exists: the plan of the import `doc` over it (`plan_reimport`),
    with the merged sidecar put into `doc`; None when there is no such file (`doc` stays). A
    harness that cannot be read is a `ToolImportError`, so that its sidecar is never replaced
    without a word (give `replace_sidecar` to replace it)."""
    path = Path(target)
    if not path.is_file():
        return None
    try:
        old = HarnessDoc.load(path)
    except (DocError, HarnessError, MetaError, OSError) as exc:
        raise ToolImportError(
            f"{path.name} is there already and cannot be read, so its sidecar data cannot be "
            f"kept: {exc} Correct it, or import with the sidecar replaced "
            "(--replace-sidecar)."
        ) from exc
    plan = plan_reimport(doc, old, path.name)
    apply_reimport(doc, plan)
    return plan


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


__all__ = [
    "MAX_BYTES",
    "PLACEHOLDERS",
    "TemplatesConflictError",
    "ToolHarnessDoc",
    "ToolImportError",
    "find_templates",
    "import_tool_harness",
    "import_tool_templates",
    "read_tool_templates",
    "template_files",
]
