# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Rename a signal in every harness of a project (roadmap R179).

Names change: an ICD revision renames `VBAT` to `+28V_BAT`, or a team takes the signal names of a
supplier. In HDS a signal is the pin label of a connector pin (WireViz `pinlabels`), and the wire
label (WireViz `wirelabels`) where one is written, in each harness that carries it. Renamed by
hand, harness by harness, one harness of a chain is easily missed; the chain then has two names,
and the signal search (R169), the mate sheets and the bench see two signals.

`plan_rename(folder, OLD, NEW)` reads each harness of the folder and lists first:

- every place that holds `OLD` as the whole label, case and all (`Place`): the harness, the
  connector and pin or the cable and wire, and pin label or wire label. Only these change;
- the **case twins** (`Vbat` beside `VBAT`): listed apart, never changed (a search-and-replace
  would take them);
- the **clashes**: a label that already names `NEW` (case ignored, as the signal search finds
  it) in a harness that holds `OLD`. Then nothing is renamed, so that two signals never become
  one without a word;
- the places where `NEW` is already a signal of a harness that does not hold `OLD` (`joined`,
  CHKG-01): the rename goes ahead, since joining a chain under one name is its main use (W101
  `VBAT`, W102 `+28V_BAT`), but the list and the summary name them, so that two feeds never
  become one signal without a word;
- what else names the signal and is not changed (`also`): the config files of the project
  (`emc.json` `shielded_signals`, `naming.json` `signal_map`, and the patterns of
  `colours.json` `signal_colours`, `naming.json` `role_map` and `plan.json`
  `label_not_connected` that match one name and not the other; the `lines` of an interface type
  of `types.json` that the old name carries and the new one does not, E2E-S-07), a library entry
  that gives a pin the old label (the rule library-drift then warns), and a sidecar pin
  `function` that holds the old name. A config file is often a team standard, so a person
  changes it there (D1).

`write_rename(plan)` writes every harness that changes as one step (`hds.files.write_files`:
all files or none, the old ones kept as `.bak`). Only the `.yml` changes; its sidecar stays as it
is. Each harness is read again first: when one changed since the list, nothing is written. Only
the label words change in the file text (`text_rename`, CHKG-04): anchors, connection ranges,
flow style and comments stay, and a label written once in an anchored template changes for each
connector that takes it. Where that is not possible, the file is written again in the HDS layout,
and the list says so (`HarnessChange.in_place`); the words of a file that YAML reads as something
else then stay as the file wrote them (R167). A label of a template that no connector or cable of
the harness takes is named under `also`, not changed. The Workbench changes the open harness
through its store instead, in one undo step (`apply_rename`).

Whole names only: no pattern rename (`VBAT*`), and no wire or pin is added, moved or removed.

    plan = plan_rename(folder, "VBAT", "+28V_BAT")
    if not plan.blocked():
        write_rename(plan)"""

from __future__ import annotations

import json
from collections.abc import Callable, Collection, Iterator, Mapping
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from pathlib import Path

import yaml
from yaml.nodes import MappingNode, Node, ScalarNode, SequenceNode

from hds.adapter import HarnessError
from hds.config import Config, ConfigError, library_folder, load_config
from hds.drawn_texts import INSTEAD, undrawable_char
from hds.files import can_write, write_files
from hds.library import Library, LibraryError, load_library
from hds.library_users import harness_files
from hds.meta import MetaError, meta_path_for, read_utf8
from hds.signal_names import carries_line, naming_of
from hds.vocabulary import TYPES_LABEL
from hds.yaml_words import harness_words, written_again
from hds.yaml_writer import DocError, HarnessDoc, same_data_text

PIN_LABEL = "pin label"
WIRE_LABEL = "wire label"
FUNCTION = "sidecar function"
#: the keys of the label lists, per section of a harness
LABEL_KEYS = (("connectors", "pinlabels", PIN_LABEL), ("cables", "wirelabels", WIRE_LABEL))
MERGE_TAG = "tag:yaml.org,2002:merge"

#: (config file, key, how the key names signals): `names` a list of names compared without case
#: (as the rule signal-unshielded reads it), `map` a mapping of names (team name -> project name),
#: `patterns` fnmatch patterns with case (the keys of a mapping or the items of a list)
CONFIG_KEYS = (
    ("emc", "shielded_signals", "names"),
    ("naming", "signal_map", "map"),
    ("colours", "signal_colours", "patterns"),
    ("naming", "role_map", "patterns"),
    ("plan", "label_not_connected", "patterns"),
)

#: the errors of reading a harness
READ_ERRORS = (OSError, ValueError, DocError, HarnessError, MetaError)


class RenameError(ValueError):
    """The rename cannot be planned or written; the message says why."""


@dataclass(frozen=True)
class Place:
    """A label of a harness: `item` is `connector X1` or `cable W1`, `at` is `pin 3` or
    `wire 2`, `field` is `PIN_LABEL`, `WIRE_LABEL` or `FUNCTION`, `text` the label."""

    harness: str  # the file name without `.yml`
    item: str
    at: str
    field: str
    text: str

    def line(self) -> str:
        """`connector X1 pin 3: pin label VBAT`."""
        return f"{self.item} {self.at}: {self.field} {self.text}"

    def change(self, new: str) -> str:
        """`connector X1 pin 3: pin label VBAT -> +28V_BAT`."""
        return f"{self.line()} -> {new}"

    def full(self) -> str:
        """The line with its harness in front: `W101: connector X1 pin 3: pin label VBAT`."""
        return f"{self.harness}: {self.line()}"


def check_names(old: str, new: str) -> tuple[str, str]:
    """The two names without spaces at the ends. Raises `RenameError` for an empty name, a name
    with a line break, the same name twice, or a new name that Graphviz cannot draw (`A & B`,
    `hds.drawn_texts`; VAL2-01)."""
    old, new = old.strip(), new.strip()
    if not old or not new:
        raise RenameError("Give the signal to rename and its new name.")
    if any(c in s for s in (old, new) for c in "\r\n\t"):
        raise RenameError("A signal name is one line: give it without a line break or tab.")
    if old == new:
        raise RenameError(f"{old} would keep its name; give another new name.")
    char = undrawable_char(new)
    if char is not None:  # the harness could no longer be drawn (VAL2-01)
        raise RenameError(
            f"The new name “{new}” holds “{char}”, which WireViz cannot draw (Graphviz reads it "
            f"as markup): {INSTEAD[char]}."
        )
    return old, new


def labels(doc: HarnessDoc, harness: str) -> Iterator[Place]:
    """Every pin label and wire label of `doc` that is not empty, in the order of the file."""
    for cid, c in doc.connectors.items():
        texts = c.get("pinlabels") or []
        for pin, text in zip(doc.pins(cid), texts, strict=False):
            if text not in (None, ""):
                yield Place(harness, f"connector {cid}", f"pin {pin}", PIN_LABEL, str(text))
    for cable, c in doc.cables.items():
        for n, text in enumerate(c.get("wirelabels") or [], 1):
            if text not in (None, ""):
                yield Place(harness, f"cable {cable}", f"wire {n}", WIRE_LABEL, str(text))


def functions(doc: HarnessDoc, harness: str, name: str) -> list[Place]:
    """The pins whose sidecar `function` is `name` (the signal of a pin without a label)."""
    return [
        Place(harness, f"connector {cid}", f"pin {pin}", FUNCTION, name)
        for cid, pins in doc.meta.pins.items()
        for pin, pm in pins.items()
        if pm.function is not None and pm.function.strip() == name
    ]


def apply_rename(doc: HarnessDoc, old: str, new: str) -> list[Place]:
    """Rename every label `old` of `doc` (whole label, case and all) to `new`. Returns the places
    changed (empty when the harness does not hold the signal)."""
    found = [p for p in labels(doc, "") if p.text == old]
    for p in found:
        name = p.item.split(" ", 1)[1]
        number = p.at.split(" ", 1)[1]
        if p.field == PIN_LABEL:
            doc.set_signal(name, number, new)
        else:
            doc.set_wire_label(name, int(number), new)
    return found


@dataclass
class HarnessChange:
    """The places of one harness that change; whether its file can be written; why WireViz
    would refuse it after the rename ("" when it would not)."""

    harness: str
    path: Path
    places: list[Place]
    writable: bool = True
    refused: str = ""
    in_place: bool = True  # only the label words change in the file text (else written again)


@dataclass
class RenamePlan:
    """The rename of `old` to `new` in the harnesses of `folder`."""

    folder: Path
    old: str
    new: str
    changes: list[HarnessChange] = field(default_factory=list)
    twins: list[Place] = field(default_factory=list)  # other case: listed, not changed
    clashes: list[Place] = field(default_factory=list)  # NEW is taken there: nothing is renamed
    joined: list[Place] = field(default_factory=list)  # NEW of a harness without OLD: joined
    also: list[str] = field(default_factory=list)  # named elsewhere: change it there too
    functions: list[Place] = field(default_factory=list)  # sidecar functions that hold OLD
    problems: list[tuple[Path, str]] = field(default_factory=list)  # cannot be read
    unused: int = 0  # the harnesses that do not hold the signal

    def count(self) -> int:
        return sum(len(c.places) for c in self.changes)

    def blocked(self) -> str:
        """Why nothing can be written ("" when the rename can go ahead)."""
        if not self.changes:  # the summary names the signal already (WALKWIN-08)
            if self.functions:
                return (
                    f"it is only the sidecar function of {_count(len(self.functions), 'pin')}, "
                    "and a function is no signal: a signal is a pin label or a wire label"
                )
            return "a signal is a pin label or a wire label"
        if self.clashes:
            where = "; ".join(p.full() for p in self.clashes)
            return (
                f"{self.new} is already a signal of a harness that holds {self.old} ({where}): "
                "a rename would join two signals of one harness into one. If they are one "
                "signal, change those labels in the Inspector; else choose another name"
            )
        refused = [f"{c.harness}: {c.refused}" for c in self.changes if c.refused]
        if refused:
            return f"WireViz would refuse the new name: {'; '.join(refused)}"
        left = [c.harness for c in self.changes if not c.writable]
        if left:
            return (
                f"{', '.join(left)} cannot be written (write-protected, or the folder is), so "
                "no harness is renamed: all of them or none"
            )
        return ""

    def summary(self) -> str:
        """`VBAT -> +28V_BAT: 7 labels in 3 harnesses` and what is left or cannot be read."""
        n = len(self.changes)
        if not self.changes:
            text = f"{self.old} is the label of no pin and no wire of {self._folder_name()}"
        else:
            count = _count(self.count(), "label")
            text = f"{self.old} -> {self.new}: {count} in {_count(n, 'harness')}"
        if self.joined:
            text += f"; {self.new} is already a signal of {', '.join(self.joined_harnesses())}"
        if self.twins:
            text += f"; {_count(len(self.twins), 'case twin')} not changed"
        if self.problems:
            text += f"; {_count(len(self.problems), 'harness')} cannot be read"
        return text

    def joined_harnesses(self) -> list[str]:
        """The harnesses without `old` where `new` is a signal already (CHKG-01)."""
        return list(dict.fromkeys(p.harness for p in self.joined))

    def twins_beside(self) -> list[Place]:
        """The case twins in a harness that is renamed: they stay a signal of their own there."""
        renamed = {c.harness for c in self.changes}
        return [p for p in self.twins if p.harness in renamed]

    def twins_apart(self) -> list[Place]:
        """The case twins in the other harnesses: each can be renamed by itself."""
        renamed = {c.harness for c in self.changes}
        return [p for p in self.twins if p.harness not in renamed]

    def _folder_name(self) -> str:
        return self.folder.name or str(self.folder)


def _count(n: int, word: str) -> str:
    """`1 label`, `3 labels`, `1 harness`, `2 harnesses`."""
    if n == 1:
        return f"1 {word}"
    return f"{n} {word}es" if word.endswith(("s", "sh", "ch", "x")) else f"{n} {word}s"


def _config_lines(folder: Path, kinds: Collection[str | None], old: str, new: str) -> list[str]:
    """What the config files of the project (the base files and those of each kind) say of the
    two names: a name or mapping that names `old`, a pattern that matches one name only."""
    path = folder / "config"
    if not path.is_dir():
        return []
    out: dict[str, None] = {}
    for kind in kinds:
        try:
            config = load_config(path, kind)
        except (ConfigError, OSError):
            continue
        for name, key, how in CONFIG_KEYS:
            f = config.file(name)
            if not f.present:
                continue
            for line in _config_hits(f.values().get(key), how, old, new):
                out[f"{f.label} {key} {line}"] = None
        for line in _types_lines(config, old, new):
            out[line] = None
    return list(out)


def _types_lines(config: Config, old: str, new: str) -> list[str]:
    """The interface types of `config/types.json` with a line (`lines`, R71) that the wires
    named `old` carry and the wires named `new` do not (E2E-S-07: after the rename,
    link-line-missing appeared on the links of that type without a word). A line is matched as
    the link check matches it (`hds.signal_names.carries_line`, with the naming of the project)."""
    f = config.file("naming")
    naming = naming_of(f.values() if f.usable else None)
    out = []
    for t in config.types.interface_types:
        for line in t.lines:
            if carries_line(line, old, naming) and not carries_line(line, new, naming):
                which = "" if line == old else f", which {old} carries and {new} does not"
                out.append(
                    f"{TYPES_LABEL} interface type {t.key} lines name {line}{which}: change it "
                    "there too, or the links of that type warn link-line-missing"
                )
    return out


def _config_hits(value: object, how: str, old: str, new: str) -> list[str]:
    hits: list[str] = []
    if how == "names" and isinstance(value, list):
        hits += [
            f"names {x}: change it there too"
            for x in value
            if isinstance(x, str) and x.strip().casefold() == old.casefold()
        ]
    elif how == "map" and isinstance(value, Mapping):
        hits += [
            f"maps {k} -> {v}: change it there too"
            for k, v in value.items()
            if old in (str(k).strip(), str(v).strip())
        ]
    elif how == "patterns" and isinstance(value, (Mapping, list)):
        for p in value:
            if not isinstance(p, str):
                continue
            a, b = fnmatchcase(old, p), fnmatchcase(new, p)
            if a and not b:
                hits.append(f"pattern {p} matches {old}, not {new}: check it there")
            elif b and not a:
                hits.append(f"pattern {p} matches {new}, not {old}: check it there")
    return hits


def _library(folder: Path) -> Library | None:
    """The connector library of the project (`config/library.json`), or None."""
    path = folder / "config"
    try:
        lib = library_folder(path if path.is_dir() else None)
        return load_library(lib) if lib is not None else None
    except (ConfigError, LibraryError, OSError):
        return None


def _library_lines(
    doc: HarnessDoc, places: list[Place], lib: Library | None, old: str
) -> list[str]:
    """The library entries that give a renamed pin the old label: library-drift warns for the
    connector until the entry has the new name."""
    if lib is None:
        return []
    entries = {e.name: e for e in lib.entries}
    out: list[str] = []
    for p in places:
        if p.field != PIN_LABEL:
            continue
        cid = p.item.split(" ", 1)[1]
        name = doc.meta.connector(cid).library
        entry = entries.get(name) if name else None
        pin = p.at.split(" ", 1)[1]
        if entry is not None and entry.signals.get(pin) == old:
            out.append(
                f"library entry {entry.name} gives pin {pin} the label {old}: "
                f"the rule library-drift warns for {p.harness} {cid} until the entry has the "
                "new name; change it there too"
            )
    return out


def _function_lines(doc: HarnessDoc, places: list[Place]) -> list[str]:
    """What to do with each sidecar function that holds the old name. A function that a library
    device gives (the connector came from the library) is changed in the device, not in the
    sidecar, else the rule library-drift warns (WALKWIN-02)."""
    out: list[str] = []
    for p in places:
        cid = p.item.split(" ", 1)[1]
        source = doc.meta.connector(cid).library
        if not source:
            out.append(f"{p.full()}: change it there too")
            continue
        device, _, connector = source.partition(":")
        out.append(
            f"{p.full()}: it comes from the library device {device} (connector {connector}): "
            "change it in the device (Insert > Devices…, Edit device…, or its device table) and "
            "update the harness from the library, not in the sidecar. If it is the signal, give "
            "the device pin a signal (pin label) there"
        )
    return out


def _value(node: Node, key: str) -> Node | None:
    """The value of `key` in the mapping `node`, also when it comes by a merge (`<<: *dsub9`)."""
    if not isinstance(node, MappingNode):
        return None
    merged: list[Node] = []
    for k, v in node.value:
        if isinstance(k, ScalarNode) and k.tag == MERGE_TAG:
            merged += v.value if isinstance(v, SequenceNode) else [v]
        elif isinstance(k, ScalarNode) and k.value == key:
            return v if isinstance(v, Node) else None
    for m in merged:
        found = _value(m, key)
        if found is not None:
            return found
    return None


def _label_nodes(root: Node, old: str) -> dict[int, ScalarNode]:
    """The label words `old` that a connector or cable of the harness takes (by id: a word of an
    anchored template is one word for each connector that takes it)."""
    nodes: dict[int, ScalarNode] = {}
    for section, key, _what in LABEL_KEYS:
        items = _value(root, section)
        if not isinstance(items, MappingNode):
            continue
        for _name, item in items.value:
            seq = _value(item, key)
            if isinstance(seq, SequenceNode):
                for s in seq.value:
                    if isinstance(s, ScalarNode) and s.value == old:
                        nodes[id(s)] = s
    return nodes


def _elsewhere(root: Node, old: str, taken: Collection[int]) -> Iterator[tuple[str, ScalarNode]]:
    """The label words `old` outside the connectors and cables (a `templates:` entry) that are
    not in `taken`: (the top key, the word)."""
    if not isinstance(root, MappingNode):
        return
    keys = {key: what for _s, key, what in LABEL_KEYS}
    skip = {s for s, _k, _w in LABEL_KEYS}
    stack: list[tuple[str, Node]] = [
        (str(k.value), v) for k, v in root.value if str(k.value) not in skip
    ]
    seen: set[int] = set()
    while stack:
        top, node = stack.pop()
        if id(node) in seen:
            continue
        seen.add(id(node))
        if isinstance(node, MappingNode):
            for k, v in node.value:
                if isinstance(v, SequenceNode) and str(k.value) in keys:
                    yield from (
                        (f"{top} {keys[str(k.value)]}", s)
                        for s in v.value
                        if isinstance(s, ScalarNode) and s.value == old and id(s) not in taken
                    )
                else:
                    stack.append((top, v))
        elif isinstance(node, SequenceNode):
            stack += [(top, v) for v in node.value]


def _plain(new: str) -> bool:
    """Whether `new` can be written without quotes in a flow list, a block list and a mapping,
    read back by standard YAML as the same text."""
    tests = ((f"[{new}]", [new]), (f"- {new}", [new]), (f"k: {new}", {"k": new}))
    try:
        return all(yaml.safe_load(t) == want for t, want in tests)
    except yaml.YAMLError:
        return False


def _scalar(new: str, style: str | None) -> str | None:
    """`new` written as a YAML word in the quote style of the word it replaces (None: a block
    text, not edited in place)."""
    if style == "'":
        return "'" + new.replace("'", "''") + "'"
    if style == '"' or (not style and not _plain(new)):
        return json.dumps(new, ensure_ascii=False)
    return new if not style else None


def text_rename(text: str, doc: HarnessDoc, old: str, new: str, base: Path) -> str | None:
    """`text` (the file of `doc`) with each label word `old` replaced in place by `new`
    (CHKG-04), or None when that is not possible: then the file is written again in the HDS
    layout. The text is read back and must give the document of `apply_rename`."""
    try:
        root = yaml.compose(text, Loader=yaml.SafeLoader)
    except yaml.YAMLError:
        return None
    if not isinstance(root, MappingNode):
        return None
    nodes = _label_nodes(root, old)
    if not nodes:
        return None
    out = text
    for node in sorted(nodes.values(), key=lambda n: n.start_mark.index, reverse=True):
        word = _scalar(new, node.style)
        if word is None:
            return None
        out = out[: node.start_mark.index] + word + out[node.end_mark.index :]
    want = doc.copy()
    apply_rename(want, old, new)
    try:
        got = HarnessDoc.from_yaml(out, base)
    except (DocError, HarnessError, ValueError, yaml.YAMLError):
        return None
    # a template that holds the word for the connectors changes with them
    held = {str(k.value) for k, v in root.value if _holds(v, nodes)} - {s for s, *_ in LABEL_KEYS}
    same = all(got.data.get(k) == want.data.get(k) for k in {*got.data, *want.data} - held)
    return out if same else None


def _holds(node: Node, nodes: Mapping[int, Node]) -> bool:
    """Whether one of `nodes` is in the tree of `node`."""
    stack, seen = [node], set()
    while stack:
        n = stack.pop()
        if id(n) in nodes:
            return True
        if id(n) in seen:
            continue
        seen.add(id(n))
        if isinstance(n, MappingNode):
            stack += [v for _k, v in n.value]
        elif isinstance(n, SequenceNode):
            stack += n.value
    return False


def _template_lines(text: str, harness: str, old: str, in_place: bool) -> list[str]:
    """The label words `old` of a template (outside the connectors and cables) that the rename
    does not change: no connector or cable takes them, or the file is written again."""
    if old not in text:
        return []
    try:
        root = yaml.compose(text, Loader=yaml.SafeLoader)
    except yaml.YAMLError:
        return []
    if root is None:
        return []
    taken = _label_nodes(root, old) if in_place else {}
    return [
        f"{harness}: {where} {old} (line {node.start_mark.line + 1}): change it there too"
        for where, node in _elsewhere(root, old, taken)
    ]


def plan_rename(
    folder: str | Path,
    old: str,
    new: str,
    docs: Mapping[str, HarnessDoc] | None = None,
    writable: Mapping[str, bool] | None = None,
    step: Callable[[int, int], object] | None = None,
) -> RenamePlan:
    """What the rename of `old` to `new` changes in each harness of `folder`; nothing is written.
    `docs` gives the document to read in place of the file (the open harness, by name without
    `.yml`), `writable` whether it can be written (default: its files). `step(k, n)` is called
    before harness k of n is read (the progress line of the Workbench, R-PERF-32). Raises
    `RenameError` for names that cannot be used (`check_names`)."""
    old, new = check_names(old, new)
    root = Path(folder)
    plan = RenamePlan(root, old, new)
    docs = docs or {}
    writable = writable or {}
    lib: Library | None = None
    lib_read = False
    kinds: dict[str | None, None] = {None: None}
    paths = harness_files(root)
    for k, path in enumerate(paths, 1):
        if step is not None:
            step(k, len(paths))
        stem = path.name.removesuffix(".yml")
        text = ""
        try:
            if stem in docs:
                doc = docs[stem].copy()
            else:
                text = read_utf8(path, DocError)
                doc = HarnessDoc.load(path)
        except READ_ERRORS as exc:
            plan.problems.append((path, " ".join(str(exc).split())))
            continue
        kinds[doc.meta.harness.kind] = None
        found = list(labels(doc, stem))
        twins = [p for p in found if p.text != old and p.text.casefold() == old.casefold()]
        mine = [p for p in found if p.text == old]
        held = functions(doc, stem, old)
        plan.functions += held
        plan.also += _function_lines(doc, held)
        if not mine:
            plan.twins += twins
            plan.joined += [p for p in found if p.text.casefold() == new.casefold()]
            plan.also += _template_lines(text, stem, old, True)
            plan.unused += 1
            continue
        in_place = bool(text) and text_rename(text, doc, old, new, path.parent) is not None
        plan.also += _template_lines(text, stem, old, in_place)
        clashes = [p for p in found if p.text != old and p.text.casefold() == new.casefold()]
        plan.clashes += clashes
        plan.twins += [p for p in twins if p not in clashes]
        if not lib_read:
            lib, lib_read = _library(root), True
        plan.also += _library_lines(doc, mine, lib, old)
        apply_rename(doc, old, new)
        refused = ""
        try:
            doc.check()
        except (DocError, HarnessError, ValueError) as exc:
            refused = " ".join(str(exc).split())
        ok = writable.get(stem, can_write(path, meta_path_for(path)))
        plan.changes.append(HarnessChange(stem, path, mine, ok, refused, in_place or not text))
    plan.also = _config_lines(root, kinds, old, new) + plan.also
    return plan


def write_rename(
    plan: RenamePlan,
    skip: Collection[str] = (),
    step: Callable[[int, int], object] | None = None,
) -> list[Path]:
    """Write the harnesses of `plan` (not those of `skip`: the open harness, changed through
    the store) as one step: all files or none, each old file kept as `.bak`. Each harness is
    read again first; when it changed since the plan, nothing is written. `step(k, n)` is
    called before harness k of the n to write is read again (R-PERF-32). Raises `RenameError`
    (blocked, or a harness changed or cannot be read) or `hds.files.PairError` (a disk error:
    nothing was changed, `hds.files.files_message` words it). Returns the files written."""
    why = plan.blocked()
    if why:
        raise RenameError(why + ".")
    writes: dict[Path, str] = {}
    changes = [c for c in plan.changes if c.harness not in skip]
    for k, change in enumerate(changes, 1):
        if step is not None:
            step(k, len(changes))
        path = change.path
        try:
            text = read_utf8(path, DocError)
            doc = HarnessDoc.load(path)
        except READ_ERRORS as exc:
            raise RenameError(f"{path.name} cannot be read: {exc} Nothing was renamed.") from exc
        edited = text_rename(text, doc, plan.old, plan.new, path.parent)
        done = apply_rename(doc, plan.old, plan.new)
        if [p.line() for p in done] != [p.line() for p in change.places]:
            raise RenameError(
                f"{path.name} changed since the list was made. List the places again; nothing "
                "was renamed."
            )
        doc.check()
        if edited is not None:  # only the label words change (CHKG-04)
            writes[path] = edited
            continue
        yml = written_again(doc.to_yaml(), harness_words(text, path.name))
        writes[path] = same_data_text(path, yml)
    return write_files(writes)


__all__ = [
    "FUNCTION",
    "PIN_LABEL",
    "WIRE_LABEL",
    "HarnessChange",
    "Place",
    "RenameError",
    "RenamePlan",
    "apply_rename",
    "check_names",
    "labels",
    "plan_rename",
    "text_rename",
    "write_rename",
]
