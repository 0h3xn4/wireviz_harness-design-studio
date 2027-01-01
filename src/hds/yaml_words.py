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
  08, 09                              are texts   (while 07 is the number 7)

HDS's own writers quote such words (`yaml.safe_dump` writes `'NO'`), so only a file written by
hand or by another tool has them. This module finds them where a file means a name (a pin label,
a pin, a connector, cable or wire name, a part number, a manufacturer or a note of a part, a
sidecar key or text field, an own field, a text of the block diagram), from the YAML nodes of
the text, and never where a number is meant (a length, a gauge, a quantity, an own field of the
kind number). It changes nothing: the readers read the file as before, so every file that opens
still opens. `harness_words` and `sidecar_words` give the words of a harness and its sidecar
(the rule `yaml-reads-as`, the Workbench's *Quote them*), `blocks_words` those of a
`system.blocks.yaml` (`blocks check`); `quoted` writes the same text with each of them in
quotes, and nothing else changed."""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping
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
# a pin written with a leading zero that is no octal number (08, 09, 0019): YAML 1.1 reads it as
# the text '08', while 07 is the number 7, so a connection to the pin 8 finds no pin (CHKF-03)
_ZERO_TEXT = re.compile(r"0[0-9]*[89][0-9]*")
# the texts of a part of WireViz (a connector, a cable, one of their additional_components, a
# line of additional_bom_items) that the BOM lists (CHKF-01): a part number 0123 is 83 there.
# The numbers of a part (gauge, length, wirecount, qty) and its colours are never judged.
PART_TEXTS = frozenset(
    ("pn", "mpn", "spn", "manufacturer", "supplier", "type", "subtype", "notes", "description")
)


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
    part: bool = False  # a text of a part (a part number, a note), not a name that a pin uses
    nth: int = 0  # the count of the scalars judged at `place` before it (`written_again`)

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
        """`X1 pinlabels: NO is read as false; write 'NO' (in quotes)`; `X1 pins: 08 is read as
        the text '08', while 07 is the number 7; write 8`."""
        note = ", while 07 is the number 7" if self.read.startswith("the text ") else ""
        if self.written.lower() == self.read and not self.number:  # `false` itself (CHKF-04)
            meant = "NO, OFF or N" if self.read == "false" else "YES, ON or Y"
            return (
                f"{self.place}: {self.written} is read as {self.read}; if a name was meant, "
                f"the file may once have said {meant} (an earlier copy may be in "
                f"{self.file}.bak): write that name in quotes, or {self.fix}"
            )
        return f"{self.place}: {self.written} is read as {self.read}{note}; write {self.fix}"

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


def zero_text(node: ScalarNode) -> str | None:
    """What YAML reads for the plain scalar `node` of a pin when it writes a whole number with a
    leading zero that is no octal number (`08`, `09`): the text, while `07` is the number 7;
    None for any other scalar."""
    if node.style or node.tag != f"{_TAG}str" or not _ZERO_TEXT.fullmatch(node.value):
        return None
    return f"the text '{node.value}'"


class _Finder:
    """Collects the misread words of one text."""

    def __init__(self, name: str, every: bool = False) -> None:
        self.name = name
        self.found: dict[int, MisreadWord] = {}  # by the index of the word: an alias once
        self.count: dict[str, int] = {}  # the scalars judged at each place so far
        # with `every`: each scalar judged, by its place, in the order of the text
        self.seen: dict[str, list[ScalarNode]] | None = {} if every else None

    def judge(
        self,
        node: Node | None,
        place: str,
        number: bool = False,
        zero: bool = False,
        part: bool = False,
    ) -> None:
        """`node` when YAML reads it as something else than it writes; with `zero` (a pin of a
        connector, a pin or wire key of the sidecar) a pin such as `08` that is read as a text
        too (`zero_text`)."""
        if not isinstance(node, ScalarNode):
            return
        nth = self.count.get(place, 0)
        self.count[place] = nth + 1
        if self.seen is not None:
            self.seen.setdefault(place, []).append(node)
        read = read_as(node)
        if read is None and zero:
            read = zero_text(node)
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
            part,
            nth,
        )

    def judge_items(
        self, node: Node | None, place: str, number: bool = False, zero: bool = False
    ) -> None:
        """Each scalar of the list `node` (a single scalar too), and of the lists in it."""
        if isinstance(node, SequenceNode):
            for item in node.value:
                self.judge_items(item, place, number, zero)
        else:
            self.judge(node, place, number, zero)

    def judge_part(self, attrs: Node | None, place: str) -> None:
        """The texts of the part `attrs` that the BOM lists (`PART_TEXTS`), and those of each
        of its `additional_components`."""
        for field, value in _items(attrs):
            if field.value in PART_TEXTS:
                self.judge(value, f"{place} {field.value}", part=True)
            elif field.value == "additional_components" and isinstance(value, SequenceNode):
                for i, item in enumerate(value.value):
                    self.judge_part(item, f"{place} additional_components[{i}]")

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
    connector and cable names, pin labels, pins and loops of a connector (`08` too, a text
    while `07` is a number), wire labels of a cable, the component names, pins and wire
    numbers of the connection sets, and the texts of each part that the BOM lists (part
    numbers, manufacturer, supplier, type, notes: `PART_TEXTS`) of a connector, a cable, their
    additional components and the lines of `additional_bom_items`."""
    root = _root(text)
    if root is None:
        return ()
    f = _Finder(name)
    _scan_harness(f, root)
    return f.words()


def name_keys(text: str, name: str = "the harness") -> tuple[MisreadWord, ...]:
    """The connector and cable names of the WireViz text `text` (the file `name`) that YAML
    reads as no text at all: a number (`12`, `1:20` is 80, `1.5`), true or false (`ON`, `NO`),
    or nothing (`~`). WireViz needs a name as text and stops on them with a Python error
    (VAL1-03). Unlike `harness_words`, a plain decimal number such as `12` is one too: it is read
    as written, but as a number. The place is `connectors`, `cables` or `connections` (a name in
    a connection set), in the order of the text."""
    root = _root(text)
    if root is None:
        return ()
    keys = [
        (section, key) for section in ("connectors", "cables")
        for key, _attrs in _items(_section(root, section))
    ]  # fmt: skip
    sets = _section(root, "connections")
    for group in sets.value if isinstance(sets, SequenceNode) else ():
        for entry in group.value if isinstance(group, SequenceNode) else (group,):
            keys += [("connections", key) for key, _pins in _items(entry)]
    out: list[MisreadWord] = []
    for section, key in keys:
        if key.style or key.tag == f"{_TAG}str" or not key.tag.startswith(_TAG):
            continue
        read = read_as(key) or key.value
        if key.tag in (f"{_TAG}int", f"{_TAG}float"):
            read = f"the number {read}"
        mark = key.start_mark
        out.append(
            MisreadWord(
                name, section, key.value, read, mark.line + 1, mark.column + 1, mark.index,
                key.end_mark.index,
            )
        )  # fmt: skip
    return tuple(sorted(out, key=lambda w: w.start))


def _scan_harness(f: _Finder, root: MappingNode) -> None:
    for key, attrs in _items(_section(root, "connectors")):
        f.judge(key, "connectors")
        for field, value in _items(attrs):
            if field.value in ("pins", "pinlabels", "loops"):
                pin = field.value != "pinlabels"
                f.judge_items(value, f"{key.value} {field.value}", pin, zero=pin)
        f.judge_part(attrs, str(key.value))
    for key, attrs in _items(_section(root, "cables")):
        f.judge(key, "cables")
        for field, value in _items(attrs):
            if field.value == "wirelabels":
                f.judge_items(value, f"{key.value} {field.value}")
        f.judge_part(attrs, str(key.value))
    extra = _section(root, "additional_bom_items")
    for i, line in enumerate(extra.value if isinstance(extra, SequenceNode) else ()):
        f.judge_part(line, f"additional_bom_items[{i}]")
    sets = _section(root, "connections")
    for i, group in enumerate(sets.value if isinstance(sets, SequenceNode) else ()):
        for entry in group.value if isinstance(group, SequenceNode) else (group,):
            if isinstance(entry, ScalarNode):
                f.judge(entry, f"connections[{i}]")
            for key, pins in _items(entry):
                f.judge(key, f"connections[{i}]")
                f.judge_items(pins, f"connections[{i}] {key.value}", True)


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


def sidecar_words(
    text: str, name: str = "the sidecar", numbers: Collection[str] = ()
) -> tuple[MisreadWord, ...]:
    """The misread words of the sidecar text `text` (the file `name`): the keys of
    `connectors`, `pins`, `wires` and `accessories` (connector, pin, cable, wire and row names)
    and the values of the text fields of each record (a part ID, a level, a label), and the own
    fields of the harness (`harness.fields`: a serial number 0123 is 83) except those of the
    kind number, which `numbers` names (`harness_fields` of `config/types.json`). A field that
    holds a number (a current, a length) is not judged."""
    root = _root(text)
    if root is None:
        return ()
    f = _Finder(name)
    _scan_sidecar(f, root, numbers)
    return f.words()


def _scan_sidecar(f: _Finder, root: MappingNode, numbers: Collection[str]) -> None:
    for field, value in _items(_section(root, "harness")):
        if field.value in _text_fields(HarnessMeta):
            f.judge(value, f"harness.{field.value}")
        elif field.value == "fields":
            for own, v in _items(value):
                if own.value not in numbers:
                    f.judge(v, f"harness.fields.{own.value}")
    for section, (record, depth) in _RECORDS.items():
        texts = _text_fields(record)
        level: list[tuple[str, Node]] = [(section, n) for n in [_section(root, section)] if n]
        for _ in range(depth):
            below: list[tuple[str, Node]] = []
            for path, node in level:
                for key, value in _items(node):
                    pin = path.count(".") == 1  # a pin, a wire or a row
                    f.judge(key, path, pin, zero=pin and section in ("pins", "wires"))
                    below.append((f"{path}.{key.value}", value))
            level = below
        for path, node in level:
            for field, value in _items(node):
                if field.value in texts:
                    f.judge(value, f"{path}.{field.value}")


# the names of the own fields of the kind number of a block type or an interface type:
# (`block` or `interface`, the type) -> the field names (`Types.block_fields`, `.number`)
NumberFields = Callable[[str, str], Collection[str]]


def _own_fields(
    f: _Finder, attrs: Node, place: str, kind: str, numbers: NumberFields | None
) -> None:
    """The values of the own fields (`fields:`) of a block or an interface whose field is not
    of the kind number (all of them when `numbers` is None)."""
    kind_of = next((v.value for k, v in _items(attrs) if k.value == "type"), None)
    skip: Collection[str] = ()
    if numbers is not None and isinstance(kind_of, str):
        skip = numbers(kind, kind_of)
    for field, value in _items(attrs):
        if field.value == "fields":
            for own, v in _items(value):
                if own.value not in skip:
                    f.judge(v, f"{place}.fields.{own.value}")


def blocks_words(
    text: str, name: str = "system.blocks.yaml", numbers: NumberFields | None = None
) -> tuple[MisreadWord, ...]:
    """The misread words of the texts of a block diagram file that take a number as text: the
    notes of a block and a subsystem, the name and the notes of an interface, and the values of
    the own fields of a block or an interface, except a field of the kind number (`numbers`
    names them by type: a part number 0123 is 83, a power 1.10 is 1.1 as meant). (A name, an
    ID or a type that YAML reads as a number or as true or false does not open: its message
    says to write it in quotes.)"""
    root = _root(text)
    if root is None:
        return ()
    f = _Finder(name)
    for section in ("blocks", "subsystems"):
        for key, attrs in _items(_section(root, section)):
            for field, value in _items(attrs):
                if field.value == "notes":
                    f.judge(value, f"{section}.{key.value}.notes")
            if section == "blocks":
                _own_fields(f, attrs, f"blocks.{key.value}", "block", numbers)
    links = _section(root, "interfaces")
    for i, link in enumerate(links.value if isinstance(links, SequenceNode) else ()):
        for field, value in _items(link):
            if field.value in ("name", "notes"):
                f.judge(value, f"interfaces[{i}].{field.value}")
        _own_fields(f, link, f"interfaces[{i}]", "interface", numbers)
    return f.words()


def _value(text: str) -> object:
    """What YAML reads for the scalar `text` (a word, or a scalar cut out of a text)."""
    try:
        return yaml.load(text, Loader=_LOADER)
    except yaml.YAMLError:
        return None


def _same(read: object, now: object) -> bool:
    """Whether the value `now` (written by a writer) is still the value `read` of a word: the
    same kind and value (false is not 0), or a number written as its text (`83`, `'83'`)."""
    if type(read) is type(now):
        return read == now
    if isinstance(read, (int, float)) and not isinstance(read, bool) and isinstance(now, str):
        return str(read) == now
    return False


def written_again(
    text: str,
    words: Iterable[MisreadWord],
    sidecar: bool = False,
    numbers: Collection[str] = (),
) -> str:
    """`text`, the harness (or with `sidecar` the sidecar, whose own fields of the kind number
    are `numbers`) as a writer writes it from the data read, with each word of `words` (found
    in the file before, at its place and `nth` scalar there) written as that file wrote it, in
    quotes (`'NO'`), where the value there is still the value that YAML read (CHKF-04: after
    Not now, a save wrote `false` for a relay contact `NO`, and the name was gone). A pin or a
    wire (`number`) stays as read: its number is what the connections use. A value changed
    since is written as it is now."""
    todo = [w for w in words if not w.number]
    root = _root(text) if todo else None
    if root is None:
        return text
    f = _Finder("", every=True)
    if sidecar:
        _scan_sidecar(f, root, numbers)
    else:
        _scan_harness(f, root)
    assert f.seen is not None
    spans: dict[int, tuple[int, str]] = {}
    for w in todo:
        nodes = f.seen.get(w.place, [])
        if w.nth >= len(nodes):
            continue
        node = nodes[w.nth]
        start, end = node.start_mark.index, node.end_mark.index
        if _same(_value(w.written), _value(text[start:end])):
            spans[start] = (end, w.replacement)
    out = text
    for start in sorted(spans, reverse=True):
        end, new = spans[start]
        out = f"{out[:start]}{new}{out[end:]}"
    return out


def quote_conflicts(text: str, words: Iterable[MisreadWord]) -> tuple[str, ...]:
    """Why *Quote them* cannot write the pins of `words` in the harness `text` as the numbers
    they say (CHKF-05): a pin `010` of X2 is read as 8, and a connection names the pin 8 of X2
    (the file works as read); written as 10, that connection finds no pin. A pin of a
    connection that is one of `words` itself is written alike, so it is no conflict. One
    sentence for each such pin; none when every pin can be written. Connection numbers are
    never changed on a guess."""
    words = tuple(words)
    pins = [w for w in words if w.number and w.place.endswith(" pins")]
    root = _root(text) if pins else None
    if root is None:
        return ()
    quoting = {w.start for w in words}
    used: dict[str, list[tuple[int, object]]] = {}
    sets = _section(root, "connections")
    for i, group in enumerate(sets.value if isinstance(sets, SequenceNode) else ()):
        for entry in group.value if isinstance(group, SequenceNode) else (group,):
            for key, value in _items(entry):
                for node in _scalars(value):
                    if node.start_mark.index not in quoting:
                        for pin in _pins_of(
                            _value(text[node.start_mark.index : node.end_mark.index])
                        ):
                            used.setdefault(str(key.value), []).append((i, pin))
    out: list[str] = []
    for w in pins:
        connector = w.place[: -len(" pins")]
        read = _value(w.written)
        if not isinstance(read, int) or isinstance(read, bool) or w.replacement == str(read):
            continue
        hit = next((i for i, pin in used.get(connector, ()) if pin == read), None)
        if hit is not None:
            out.append(
                f"{w.place}: {w.written} would become {w.replacement}, but connections[{hit}] "
                f"names the pin {read} of {connector} (what {w.written} is read as); change "
                "that pin of the connection first"
            )
    return tuple(out)


def _scalars(node: Node | None) -> Iterator[ScalarNode]:
    """The scalars of the list `node` (a single scalar too), and of the lists in it."""
    if isinstance(node, SequenceNode):
        for item in node.value:
            yield from _scalars(item)
    elif isinstance(node, ScalarNode):
        yield node


def _pins_of(value: object) -> Iterator[object]:
    """The pins of one item of a connection set, a range `1-4` as its numbers (as WireViz
    expands it)."""
    text = str(value)
    a, dash, b = text.partition("-")
    if dash and _DECIMAL.fullmatch(a) and _DECIMAL.fullmatch(b):
        lo, hi = int(a), int(b)
        yield from range(lo, hi + 1) if lo <= hi else range(lo, hi - 1, -1)
    elif _DECIMAL.fullmatch(text):
        yield int(text)
    else:
        yield value


def quoted(text: str, words: Iterable[MisreadWord]) -> str:
    """`text` with each word of `words` (found in this text) as `MisreadWord.replacement` writes
    it (in single quotes; a pin `010` as `10`), and nothing else changed: the file reads the
    same, but each word as the text or the number it writes."""
    out = text
    for w in sorted(words, key=lambda w: w.start, reverse=True):
        if out[w.start : w.end] == w.written:
            out = f"{out[: w.start]}{w.replacement}{out[w.end :]}"
    return out
