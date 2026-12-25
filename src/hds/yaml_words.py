# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Words that YAML reads as something else (roadmap R167).

WireViz and HDS read their files with the safe loader of PyYAML, which follows YAML 1.1. Written
without quotes, some words and numbers are not the text that they look like:

  NO, No, no, OFF, Off, off, false    are false   (a relay contact `NO` is gone)
  YES, Yes, yes, ON, On, on, true     are true    (`ON` is the pin 1 to WireViz)
  010, 017                            are octal   (pin `010` is pin 8)
  1:20                                is base 60  (80)
  0x1A, 1_000                         are numbers (26, 1000)
  1.10, 2.50, .5                      are floats  (1.1, 2.5, 0.5)
  null, ~                             are nothing

HDS's own writers quote such words (`yaml.safe_dump` writes `'NO'`), so only a file written by
hand or by another tool has them. This module finds them where a file means a name (a pin label,
a pin, a connector, cable or wire name, a sidecar key or text field, a text of the block
diagram), from the YAML nodes of the text, and never where a number is meant (a length, a
gauge). It changes nothing: the readers read the file as before, so every file that opens
still opens. `harness_words` and `sidecar_words` give the words of a harness and its sidecar
(the rule `yaml-reads-as`, the Workbench's *Quote them*), `blocks_words` those of a
`system.blocks.yaml` (`blocks check`); `quoted` writes the same text with each of them in
quotes, and nothing else changed."""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from typing import Any

import yaml
from yaml.constructor import SafeConstructor
from yaml.nodes import MappingNode, Node, ScalarNode, SequenceNode

from hds.meta import (
    TEXT_OR_NUMBER,
    AccessoryMeta,
    ConnectorMeta,
    HarnessMeta,
    PinMeta,
    WireMeta,
    field_schema,
)

RULE_ID = "yaml-reads-as"

_TAG = "tag:yaml.org,2002:"
_DECIMAL = re.compile(r"[-+]?[0-9]+")
_PLAIN_DECIMAL = re.compile(r"[-+]?(?:0|[1-9][0-9]*)")  # read as written: no need to build it
_BUILD = SafeConstructor()
# the C parser of PyYAML when it is there (the same nodes, about seven times faster for the
# 20,000 wires of REQ-PERF-01), else the Python one
_LOADER: Any = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
_WHOLE = re.compile(r"[-+]?[0-9][0-9_]*")  # what WireViz reads as a whole number in a connection


@dataclass(frozen=True)
class MisreadWord:
    """A plain word of a YAML text that YAML reads as something else than the text it is."""

    file: str  # the file name, for the message
    place: str  # where the name is meant: `X1 pinlabels`, `connectors`, `pins.X1`
    written: str  # the word as the file writes it (`NO`, `010`)
    read: str  # what YAML reads, in its words (`false`, `8`)
    line: int  # from 1
    column: int  # from 1
    start: int  # the index of the word in the text
    end: int  # the index after the word
    number: bool = False  # a pin or a wire: a number is a name there too

    @property
    def replacement(self) -> str:
        """The word as *Quote them* writes it: in quotes; a pin or a wire such as `010` as the
        whole number it says (`10`), because WireViz reads a pin of a connection set written
        as text (`'010'`) as a whole number again, and the pin would not be found."""
        if self.number and _WHOLE.fullmatch(self.written):
            return str(int(self.written.replace("_", ""), 10))
        return f"'{self.written}'"

    @property
    def fix(self) -> str:
        """How to write the word so that it is read as written."""
        new = self.replacement
        return f"{new} (in quotes)" if new.startswith("'") else new

    @property
    def message(self) -> str:
        """`X1 pinlabels: NO is read as false; write 'NO' (in quotes)`."""
        return f"{self.place}: {self.written} is read as {self.read}; write {self.fix}"

    @property
    def text(self) -> str:
        """The message with the file, the line and the column in front."""
        return f"{self.file}, line {self.line}, column {self.column}: {self.message}"


def read_as(node: ScalarNode) -> str | None:
    """What YAML reads for the plain scalar `node` when it is not the text that it writes (in
    the words of YAML: `false`, `8`, `1.1`, `null`); None when it reads the text as written, or
    a number written as a plain decimal number (`7`, `01`: pin 1 stays pin 1)."""
    if node.style or not node.tag.startswith(_TAG):  # quoted ('NO'), a block text (|)
        return None
    kind, text = node.tag[len(_TAG) :], node.value
    if kind == "str" or not text or (kind == "int" and _PLAIN_DECIMAL.fullmatch(text)):
        return None
    try:
        value = _BUILD.yaml_constructors[node.tag](_BUILD, node)  # not kept in its cache
    except (yaml.YAMLError, ValueError, KeyError):
        return None
    if kind == "bool":
        return "true" if value else "false"
    if kind == "null":
        return "null (nothing)"
    if kind == "int":
        if _DECIMAL.fullmatch(text) and int(text, 10) == value:
            return None
        return str(value)
    if kind == "float":
        return None if str(value) == text else str(value)
    return None  # a date reads as the same digits; binary or merge keys are no names


class _Finder:
    """Collects the misread words of one text."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.found: dict[int, MisreadWord] = {}  # by the index of the word: an alias once

    def judge(self, node: Node | None, place: str, number: bool = False) -> None:
        if not isinstance(node, ScalarNode):
            return
        read = read_as(node)
        if read is None or node.start_mark.index in self.found:
            return
        mark = node.start_mark
        self.found[mark.index] = MisreadWord(
            self.name,
            place,
            node.value,
            read,
            mark.line + 1,
            mark.column + 1,
            mark.index,
            node.end_mark.index,
            number,
        )

    def judge_items(self, node: Node | None, place: str, number: bool = False) -> None:
        """Each scalar of the list `node` (a single scalar too), and of the lists in it."""
        if isinstance(node, SequenceNode):
            for item in node.value:
                self.judge_items(item, place, number)
        else:
            self.judge(node, place, number)

    def words(self) -> tuple[MisreadWord, ...]:
        return tuple(sorted(self.found.values(), key=lambda w: w.start))


def _root(text: str) -> MappingNode | None:
    try:
        root = yaml.compose(text, Loader=_LOADER)
    except (yaml.YAMLError, RecursionError):
        return None  # the reader says what is wrong
    return root if isinstance(root, MappingNode) else None


def _items(node: Node | None) -> Iterator[tuple[ScalarNode, Node]]:
    """The (key, value) pairs of the mapping `node` whose key is a scalar."""
    if isinstance(node, MappingNode):
        for k, v in node.value:
            if isinstance(k, ScalarNode):
                yield k, v


def _section(root: MappingNode, key: str) -> Node | None:
    return next((v for k, v in _items(root) if k.value == key), None)


def harness_words(text: str, name: str = "the harness") -> tuple[MisreadWord, ...]:
    """The misread words of the WireViz text `text` (the file `name`) where it means a name:
    connector and cable names, pin labels, pins and loops of a connector, wire labels of a
    cable, and the component names, pins and wire numbers of the connection sets."""
    root = _root(text)
    if root is None:
        return ()
    f = _Finder(name)
    for key, attrs in _items(_section(root, "connectors")):
        f.judge(key, "connectors")
        for field, value in _items(attrs):
            if field.value in ("pins", "pinlabels", "loops"):
                f.judge_items(value, f"{key.value} {field.value}", field.value != "pinlabels")
    for key, attrs in _items(_section(root, "cables")):
        f.judge(key, "cables")
        for field, value in _items(attrs):
            if field.value == "wirelabels":
                f.judge_items(value, f"{key.value} {field.value}")
    sets = _section(root, "connections")
    for i, group in enumerate(sets.value if isinstance(sets, SequenceNode) else ()):
        for entry in group.value if isinstance(group, SequenceNode) else (group,):
            if isinstance(entry, ScalarNode):
                f.judge(entry, f"connections[{i}]")
            for key, pins in _items(entry):
                f.judge(key, f"connections[{i}]")
                f.judge_items(pins, f"connections[{i}] {key.value}", True)
    return f.words()


# the sidecar sections whose records name things, and the record of each level below
_RECORDS: dict[str, tuple[type, int]] = {
    "connectors": (ConnectorMeta, 1),
    "pins": (PinMeta, 2),
    "wires": (WireMeta, 2),
    "accessories": (AccessoryMeta, 2),
}


def _text_fields(record: type) -> frozenset[str]:
    checks: Mapping[str, Any] = getattr(record, "CHECKS", {})
    out = set()
    for k, check in checks.items():
        try:
            if field_schema(check) is TEXT_OR_NUMBER:  # a text field (a number is text too)
                out.add(k)
        except KeyError:  # a check of a structured value: no text
            continue
    return frozenset(out)


def sidecar_words(text: str, name: str = "the sidecar") -> tuple[MisreadWord, ...]:
    """The misread words of the sidecar text `text` (the file `name`): the keys of
    `connectors`, `pins`, `wires` and `accessories` (connector, pin, cable, wire and row names)
    and the values of the text fields of each record (a part ID, a level, a label). A field
    that holds a number (a current, a length) is not judged."""
    root = _root(text)
    if root is None:
        return ()
    f = _Finder(name)
    for field, value in _items(_section(root, "harness")):
        if field.value in _text_fields(HarnessMeta):
            f.judge(value, f"harness.{field.value}")
    for section, (record, depth) in _RECORDS.items():
        texts = _text_fields(record)
        level: list[tuple[str, Node]] = [(section, n) for n in [_section(root, section)] if n]
        for _ in range(depth):
            below: list[tuple[str, Node]] = []
            for path, node in level:
                for key, value in _items(node):
                    f.judge(key, path, path.count(".") == 1)  # a pin, a wire or a row
                    below.append((f"{path}.{key.value}", value))
            level = below
        for path, node in level:
            for field, value in _items(node):
                if field.value in texts:
                    f.judge(value, f"{path}.{field.value}")
    return f.words()


def blocks_words(text: str, name: str = "system.blocks.yaml") -> tuple[MisreadWord, ...]:
    """The misread words of the texts of a block diagram file that take a number as text: the
    notes of a block and a subsystem, the name and the notes of an interface. (A name, an ID or
    a type that YAML reads as a number or as true or false does not open: its message says to
    write it in quotes.)"""
    root = _root(text)
    if root is None:
        return ()
    f = _Finder(name)
    for section in ("blocks", "subsystems"):
        for key, attrs in _items(_section(root, section)):
            for field, value in _items(attrs):
                if field.value == "notes":
                    f.judge(value, f"{section}.{key.value}.notes")
    links = _section(root, "interfaces")
    for i, link in enumerate(links.value if isinstance(links, SequenceNode) else ()):
        for field, value in _items(link):
            if field.value in ("name", "notes"):
                f.judge(value, f"interfaces[{i}].{field.value}")
    return f.words()


def quoted(text: str, words: Iterable[MisreadWord]) -> str:
    """`text` with each word of `words` (found in this text) as `MisreadWord.replacement` writes
    it (in single quotes; a pin `010` as `10`), and nothing else changed: the file reads the
    same, but each word as the text or the number it writes."""
    out = text
    for w in sorted(words, key=lambda w: w.start, reverse=True):
        if out[w.start : w.end] == w.written:
            out = f"{out[: w.start]}{w.replacement}{out[w.end :]}"
    return out
