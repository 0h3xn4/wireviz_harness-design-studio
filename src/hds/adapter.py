# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The one way into a harness: `wireviz.parse()` gives the real WireViz `Harness`, and this
module puts the sidecar (`hds.meta`) and the team values (`hds.config`) next to it in one
read-only view for the rules and the harness plan.

Nothing here builds connectors, cables or wires of its own: every value comes from the WireViz
objects (`Connector`, `Cable`, `Connection`) or from the sidecar."""

from __future__ import annotations

import copy
import re
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, fields
from difflib import get_close_matches
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml

from hds import dot_limit
from hds.config import Config, load_config
from hds.meta import (
    AccessoryMeta,
    ConnectorMeta,
    Meta,
    PinMeta,
    WireMeta,
    check_keys,
    load_meta,
    load_yaml,
    locate,
    meta_path_for,
    read_utf8,
    yaml_error,
)
from hds.thread_output import captured
from hds.yaml_words import MisreadWord, harness_words, name_keys, sidecar_words
from wireviz import wireviz  # the core engine: parse() and nothing parallel to it
from wireviz.DataClasses import AdditionalComponent, Cable, Connector
from wireviz.Harness import OLD_CONNECTOR_ATTR, Harness
from wireviz.wv_colors import get_color_hex

if TYPE_CHECKING:
    from hds.vocabulary import Types


class HarnessError(ValueError):
    """WireViz refused the file. The message is WireViz's own reason."""


class RenderStopped(HarnessError):
    """Graphviz `dot` did not finish a picture of `name` within its time limit and was stopped
    (`hds.dot_limit`, R200); `tries`: how many times it was tried."""

    def __init__(self, name: str, stopped: dot_limit.DotStopped, tries: int = 1) -> None:
        self.name, self.stopped, self.tries = name, stopped, tries
        super().__init__(dot_limit.stopped_text(name, stopped, tries))


# The pin keys of a connector in the harness files of a team's own WireViz tool (`hds.tool_import`).
TOOL_PIN_KEYS = ("pinlevel", "pinfunction")


class ToolFormatError(HarnessError):
    """The file is a harness of the tool format (`hds.tool_import`): it uses part templates that
    are kept in another file (`<<: *name`, as `wireviz --prepend` reads them), or the pin keys
    `pinlevel` and `pinfunction`. Upstream WireViz cannot read it as it is; the import can. The
    message says so in words an AIT engineer reads; `aliases` (the templates not found, in the
    order of the file), `line` (of the first, from 1) and `keys` (the tool keys found) let the
    command line and the Workbench offer the import."""

    def __init__(self, path: Path, aliases: Sequence[str], line: int, keys: Sequence[str]) -> None:
        self.path = path
        self.aliases = tuple(aliases)
        self.line = line
        self.keys = tuple(keys)
        super().__init__(tool_format_text(path.name, self.aliases, line, self.keys))


def tool_format_text(name: str, aliases: Sequence[str], line: int, keys: Sequence[str]) -> str:
    """The message of `ToolFormatError`: what the file is, why WireViz cannot read it and what
    to do, in plain words."""
    if aliases:
        shown = ", ".join(aliases[:3])
        if len(aliases) > 3:
            shown += f" and {len(aliases) - 3} more"
        n = len(aliases)
        return (
            f"{name} comes from your WireViz tool: it uses {n} part{'s' if n > 1 else ''} "
            f"from the templates file of the tool ({shown}; first on line {line}), so WireViz "
            f"cannot read it alone. Import it: the import keeps {name} as it is and makes a "
            "new .yml."
        )
    return (
        f"{name} comes from your WireViz tool: its connectors have {' and '.join(keys)} lists, "
        f"which WireViz does not read. Import it: the import keeps {name} as it is and makes a "
        "new .yml, with the pin levels and functions in the .meta.yaml file next to it."
    )


def tool_format_error(path: Path, text: str, data: object = None) -> ToolFormatError | None:
    """A `ToolFormatError` when the harness text `text` (and its data `data`, when YAML read it)
    is of the tool format: aliases whose anchors are not in the text, or connectors with the
    keys `TOOL_PIN_KEYS`. None otherwise, and for text that YAML cannot even tokenise. When
    YAML read the text (`data` given), every alias has its anchor, since YAML refuses an alias
    without one: only the connectors of `data` are looked at, and the text is not read a second
    time (a second YAML pass over each harness of a big project, PERF-01)."""
    defined: set[str] = set()
    used: dict[str, int] = {}
    keys: set[str] = set()
    try:
        for event in yaml.parse(text, Loader=yaml.SafeLoader) if data is None else ():
            anchor = getattr(event, "anchor", None)
            if isinstance(event, yaml.AliasEvent) and anchor is not None:
                line = event.start_mark.line + 1 if event.start_mark else 0
                used.setdefault(str(anchor), line)
            elif anchor is not None:
                defined.add(str(anchor))
            if isinstance(event, yaml.ScalarEvent) and event.value in TOOL_PIN_KEYS:
                keys.add(event.value)
    except (yaml.YAMLError, RecursionError):
        return None
    if isinstance(data, dict) and isinstance(data.get("connectors"), dict):
        for attrs in data["connectors"].values():
            if isinstance(attrs, dict):
                keys.update(k for k in TOOL_PIN_KEYS if k in attrs)
    missing = [(a, line) for a, line in used.items() if a not in defined]
    if not missing and not keys:
        return None
    first = missing[0][1] if missing else 0
    return ToolFormatError(
        path, [a for a, _ in missing], first, [k for k in TOOL_PIN_KEYS if k in keys]
    )


def pin_key(pin: object) -> str:
    """A pin or wire number as text: 1 and "1" are the same pin."""
    return str(pin)


def normal_designator(name: str, taken: Callable[[str], bool]) -> str:
    """The name of a part that WireViz made from a template (`__F_1` for the first `F.`) in the
    normal form: the template and the instance number, `F1`, or `F1-1` when the template ends
    with a digit (`F1` and 1 would give `F11`, a name like F11). When that name is `taken`, the
    instance number with a separator (`S-1` next to an `S1` of the file), then `S-1-2` and on:
    never a name that only looks like another (AUD-51). Other names stay."""
    if not (name.startswith("__") and "_" in name[2:]):
        return name
    template, number = name[2:].rsplit("_", 1)
    first = f"{template}-{number}" if template[-1:].isdigit() else f"{template}{number}"
    candidates = [first, f"{template}-{number}"]
    for new in candidates:
        if not taken(new):
            return new
    n = 2
    while taken(f"{template}-{number}-{n}"):
        n += 1
    return f"{template}-{number}-{n}"


def template_names(harness: Harness) -> dict[str, str]:
    """The connectors that WireViz made from a template (`__F_1`) -> their normal name (`F1`),
    as the writer, the Workbench and `hds.verify_icd.normal_names` give them (VAL3-14)."""
    given: set[str] = set()
    out: dict[str, str] = {}
    for name in harness.connectors:
        new = normal_designator(
            name, lambda n: n in harness.connectors or n in harness.cables or n in given
        )
        given.add(new)
        if new != name:
            out[name] = new
    return out


def parse_harness(data: dict[str, Any] | str | Path, base_dir: Path | None = None) -> Harness:
    """`wireviz.parse()` for the Harness object only (no files, no Graphviz). A dict is copied
    first, because WireViz fills in missing sections of the dict it gets. `base_dir` resolves
    the image paths of a harness held in memory. The warnings of WireViz are dropped here:
    `parse_harness_warnings` keeps them."""
    return parse_harness_warnings(data, base_dir)[0]


def parse_harness_warnings(
    data: dict[str, Any] | str | Path, base_dir: Path | None = None
) -> tuple[Harness, tuple[str, ...]]:
    """`parse_harness`, and the warnings that WireViz prints for the harness, each line once in
    WireViz's own words: an ignored `gauge_unit` or `length_unit` while parsing, and an unknown
    colour code, which WireViz finds only when it draws (`wireviz_colour_warnings`) (AUD-23)."""
    if isinstance(data, dict):
        check_expanded_size(data)
    return _parse_warnings(data, base_dir)


def _parse_warnings(
    data: dict[str, Any] | str | Path, base_dir: Path | None = None
) -> tuple[Harness, tuple[str, ...]]:
    """`parse_harness_warnings` of `data` whose size is checked already."""
    inp = copy.deepcopy(data) if isinstance(data, dict) else data
    images: list[Any] = [base_dir] if base_dir is not None else []  # a new list: parse() appends
    try:
        with captured() as text:  # WireViz prints its warnings; they are kept below
            harness = wireviz.parse(inp, return_types="harness", image_paths=images)
    except Exception as exc:  # WireViz raises plain Exception for every input problem
        # a Python text of a hand-written shape in plain words, with the name (E2E-H-15): every
        # error that is not WireViz's own plain Exception is Python's (IndexError, TypeError...)
        said = input_problem(data) if type(exc) is not Exception else None
        raise HarnessError(said or str(exc) or type(exc).__name__) from exc
    assert isinstance(harness, Harness)
    check_wire_numbers(harness)
    check_part_shapes(harness)
    lines = [
        *_warning_lines(text.getvalue()),
        *wireviz_colour_warnings(harness),
        *unit_warnings(harness),
    ]
    return harness, tuple(dict.fromkeys(lines))


# the keys of a connector and of a cable that WireViz reads as a list (a text or a number there
# stops it with a Python error)
_LIST_KEYS = {
    "connectors": ("pins", "pinlabels", "pincolors"),
    "cables": ("colors", "wirelabels"),
}
# the list keys that WireViz cannot read as empty (null) (pins: with pin labels): it counts them
_NOT_NULL = {"connectors": ("pins", "pinlabels"), "cables": ("wirelabels",)}
_WORDS = {"connectors": "Connector", "cables": "Cable"}
_GIVE = {"connectors": "its pins (pincount or pins)", "cables": "its wires (wirecount or colors)"}
# the keys of an additional component of a connector or a cable
_PART_KEYS = {f.name for f in fields(AdditionalComponent) if f.init}
# the keys that WireViz renamed: WireViz itself says so, in its own words (`check_old`)
_OLD_KEYS = set(OLD_CONNECTOR_ATTR)
_CONNECTION = (
    "write each item as a connector or cable with its pins or wires (- X1: [1, 2]), or as a name"
)


def input_problem(data: object) -> str | None:
    """A plain sentence on the first shape of a hand-written harness that WireViz stops on with
    a Python error (E2E-H-15): a connector or cable with nothing under its name, a key that
    WireViz does not know, a text or a number where WireViz reads a list (`pins: 3`). None when
    none is found (`data` can be the file: it is read here)."""
    if isinstance(data, str | Path):
        try:
            data = load_yaml(Path(data).read_text(encoding="utf-8"))
        except (OSError, UnicodeError, yaml.YAMLError):
            return None
    if not isinstance(data, dict):
        return None
    for section, word in _WORDS.items():  # a name that YAML read as no text (VAL1-03)
        items = data.get(section)
        for key in items if isinstance(items, dict) else ():
            if not isinstance(key, str):
                read = "nothing" if key is None else repr(key).lower()
                return (
                    f"{word} {key}: YAML read this name as {read}, not as a text, so WireViz "
                    "cannot read the harness: write the name in quotes as the file means it "
                    "(yaml-reads-as)."
                )
    for section in ("metadata", "options", "tweak"):  # WireViz reads each as keywords
        if section in data and not isinstance(data[section], dict):
            return (
                f"The section {section} is {data[section]!r}, not a mapping: give its keys "
                f"under {section}:, or remove it."
            )
    known = {"connectors": _field_names(Connector), "cables": _field_names(Cable)}
    for section, word in _WORDS.items():
        items = data.get(section)
        for name, attrs in items.items() if isinstance(items, dict) else ():
            said = _item_problem(f"{word} {name}", attrs, known[section], section)
            if said is not None:
                return said
    sets = data.get("connections")
    sets = sets if isinstance(sets, list) else []
    for n, one in enumerate(sets, 1):
        said = _set_problem(n, one)
        if said is not None:
            return said
        first = next(i for i, other in enumerate(sets, 1) if other is one)
        if first < n:  # `- *name`: WireViz changes a set while it reads it, and reads it again
            return (
                f"Connection set {n} repeats connection set {first} through a YAML alias "
                "(*name): WireViz cannot read the same set twice. Write the set out again."
            )
    return None


def _set_problem(n: int, one: object) -> str | None:
    """The first shape of the connection set `one` (number `n`, from 1) that WireViz stops on
    with a Python error: a set that is no list, an item that is no name, list of names or
    mapping of one name to its pins or wires, a mapping with no name (E2E-H-15)."""
    if not isinstance(one, list):
        return f"Connection set {n} is {one!r}, not a list: {_CONNECTION}."
    for m, item in enumerate(one, 1):
        where = f"Connection set {n}, item {m}"
        if isinstance(item, str):
            continue
        if isinstance(item, list):
            wrong = [x for x in item if not isinstance(x, str)]
            if item and not wrong:
                continue
            what = f"holds {wrong[0]!r}" if item else "is an empty list"
            return f"{where} {what}, not a name: {_CONNECTION}."
        if not isinstance(item, dict):
            return f"{where} is {item!r}: {_CONNECTION}."
        if not item:
            return f"{where} has no name: {_CONNECTION}."
        name = next(iter(item))
        if not isinstance(name, str):
            return f"{where} names {name!r}, not a connector or cable: {_CONNECTION}."
    return None


def _field_names(cls: type) -> set[str]:
    return {f.name for f in fields(cls) if f.init and f.name != "name"}


def _item_problem(what: str, attrs: object, known: set[str], section: str) -> str | None:
    if attrs is None:
        return f"{what} has nothing under its name: give {_GIVE[section]}, or remove it."
    if not isinstance(attrs, dict):
        return f"{what} is {attrs!r}: give its keys under its name (pins, type, ...)."
    for key in attrs:
        if str(key) not in known and str(key) not in _OLD_KEYS:
            close = get_close_matches(str(key), sorted(known), n=1)
            hint = f" (did you mean {close[0]}?)" if close else ""
            return (
                f"{what} has the key {key}, which WireViz does not know{hint}. Correct its "
                "spelling, or remove it."
            )
    for key in _LIST_KEYS[section]:
        value = attrs.get(key)
        if value is not None and not isinstance(value, list):
            hint = (
                f" For {value} pins numbered from 1, write pincount: {value}."
                if key == "pins" and isinstance(value, int) and not isinstance(value, bool)
                else ""
            )
            return f"{what}: {key} is {value!r}, not a list: write it as [a, b, ...].{hint}"
    parts = attrs.get("additional_components")
    for part in parts if isinstance(parts, list) else ():
        wrong = [k for k in part if str(k) not in _PART_KEYS] if isinstance(part, dict) else []
        if wrong:
            close = get_close_matches(str(wrong[0]), sorted(_PART_KEYS), n=1)
            hint = f" (did you mean {close[0]}?)" if close else ""
            return (
                f"{what}: an additional component has the key {wrong[0]}, which WireViz does "
                f"not know{hint}. Correct its spelling, or remove it."
            )
    for key in _NOT_NULL[section]:
        if key in attrs and attrs[key] is None:
            return f"{what}: {key} is empty (null): write it as [a, b, ...], or remove the key."
    pins = attrs.get("pins") if section == "connectors" else None
    bad = [p for p in pins if isinstance(p, list | dict)] if isinstance(pins, list) else []
    if bad:
        return (
            f"{what}: pins holds {bad[0]!r}, which is no pin: write each pin as a number or a "
            "name (pins: [1, 2, A])."
        )
    return None


def check_wire_numbers(harness: Harness) -> None:
    """Raise `HarnessError` when a connection set uses a wire number of a cable that the cable
    does not have (wire 2 of a cable of `wirecount: 1`): WireViz reads the harness, but it stops
    when it draws it (E2E-H-15)."""
    for cid, c in harness.cables.items():
        count = int(c.wirecount or 0)
        for conn in c.connections:
            wire = conn.via_port
            # `[[1, 2], 2]` in a set: WireViz reads the wire "[1, 2]" and stops when it draws it
            if isinstance(wire, str) and wire != "s" or isinstance(wire, list | dict):
                raise HarnessError(
                    f"Cable {cid}: a connection set gives {wire} as a wire, which is no wire "
                    f"number: write each wire as a number, or s for the shield ({cid}: [1, 2])."
                )
            if isinstance(wire, int) and not isinstance(wire, bool) and not 1 <= wire <= count:
                raise HarnessError(
                    f"Cable {cid} has {count} wire{'s' if count != 1 else ''} (wirecount and "
                    f"colors), but a connection set uses its wire {wire}: WireViz cannot draw "
                    f"it. Give the cable {max(wire, count)} wires, or correct the connection set."
                )


def _number(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _shape_problem(harness: Harness) -> str | None:
    """The first value that WireViz reads but stops on with a Python error when it makes the
    BOM or the drawing: a colour code that is no text, an additional component that is no
    mapping, has no type or a quantity that is no number, a line of additional_bom_items that
    is no mapping or whose qty is no number (E2E-H-15)."""
    for word, table in (("Connector", harness.connectors), ("Cable", harness.cables)):
        for name, item in table.items():
            codes = [("color", item.color)]
            codes += [("pincolors", x) for x in getattr(item, "pincolors", None) or ()]
            codes += [("colors", x) for x in getattr(item, "colors", None) or ()]
            wrong = next(((k, x) for k, x in codes if x and not isinstance(x, str)), None)
            if wrong is not None:
                return (
                    f"{word} {name}: {wrong[0]} holds {wrong[1]!r}, which is no colour code: "
                    "write a WireViz code such as RD, BK or GNYE."
                )
            for part in item.additional_components:
                said = _part_problem(part)
                if said is not None:
                    return f"{word} {name}: an additional component {said}"
    for line in harness.additional_bom_items:
        if not isinstance(line, dict):
            return (
                f"additional_bom_items holds {line!r}: write each line with its keys "
                "(description, qty, ...)."
            )
        if "qty" in line and not _number(line["qty"]):
            return (
                f"additional_bom_items: the line {line.get('description')!r} has the qty "
                f"{line['qty']!r}, which is no number: write a number, or remove it."
            )
    return None


def _part_problem(part: object) -> str | None:
    if not isinstance(part, AdditionalComponent):
        return f"is {part!r}: write it with its keys (type, qty, ...)."
    if not isinstance(part.type, str):
        return f"has the type {part.type!r}: write its type as a text."
    if not _number(part.qty):
        return f"({part.type}) has the qty {part.qty!r}, which is no number: write a number."
    return None


def check_part_shapes(harness: Harness) -> None:
    """Raise `HarnessError` for a value that WireViz reads but cannot list in its BOM or draw
    (`_shape_problem`): the file opens as WireViz would stop on it, with the name."""
    said = _shape_problem(harness)
    if said is not None:
        raise HarnessError(f"{said} WireViz cannot make its BOM and drawing.")


def drawing_png(data: dict[str, Any], base_dir: Path) -> tuple[bytes, str]:
    """The drawing of the WireViz `data` as WireViz makes it (`wireviz.parse()`, Graphviz
    `dot`; no file is written): the PNG and the Graphviz source of the graph. `base_dir` resolves
    the image paths. What WireViz prints is dropped (the export reports it). For the size of the
    printed drawing (`hds.print_sheet.drawing_size`, R104 TPL-17). Raises HarnessError
    (`RenderStopped` when `dot` did not finish in its time limit)."""
    check_expanded_size(data)
    dot_limit.install()  # a dot that never answers is stopped (R200)
    try:
        with captured():
            png, harness = wireviz.parse(
                copy.deepcopy(data), return_types=("png", "harness"), image_paths=[base_dir]
            )
    except dot_limit.DotStopped as exc:
        raise RenderStopped("the harness", exc) from exc
    except Exception as exc:  # WireViz and Graphviz raise plain exceptions
        raise HarnessError(f"WireViz cannot draw the harness: {exc or type(exc).__name__}") from exc
    return png, harness.graph.source


# The most nodes (mappings, lists, keys and values) that a harness may hold once its YAML aliases
# are expanded: 16 times the 121,000 of the 20,000-wire harness of tests/test_performance.py.
# WireViz expands the aliases, so a few hundred bytes of nested aliases would take minutes and
# gigabytes to render (AUD-65).
MAX_EXPANDED_NODES = 2_000_000


def check_expanded_size(data: object, label: str = "the harness") -> None:
    """Raise `HarnessError` when `data` (YAML as read, with its aliases as shared objects) holds
    more than `MAX_EXPANDED_NODES` nodes once the aliases are expanded. Counts each shared
    object once (memo), so the count itself is fast."""
    memo: dict[int, int] = {}

    def size(obj: object) -> int:
        if isinstance(obj, dict):
            items: list[object] = [*obj.keys(), *obj.values()]
        elif isinstance(obj, list):
            items = list(obj)
        else:
            return 1
        known = memo.get(id(obj))
        if known is not None:
            return known
        memo[id(obj)] = MAX_EXPANDED_NODES + 1  # a cycle counts as too large
        n = 1 + sum(size(v) for v in items)
        memo[id(obj)] = n
        return n

    try:
        n = size(data)
    except RecursionError:
        n = MAX_EXPANDED_NODES + 1
    if n > MAX_EXPANDED_NODES:
        raise HarnessError(
            f"{label} holds too much once its YAML aliases (*name) are expanded: more than "
            f"{MAX_EXPANDED_NODES:,} entries. Write the repeated parts out, or use fewer nested "
            "aliases."
        )


def _warning_lines(text: str) -> list[str]:
    """The warnings of the printed `text`, one for each warning: WireViz prints a warning that
    lists names as a line that ends with `:` and the names on the next line; the two are one
    warning (`The following components are not referenced in any connection set: J3, X5`)."""
    out: list[str] = []
    joined = False
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("Warning:"):
            line = line[len("Warning:") :].strip()
        if not line:
            continue
        if out and out[-1].endswith(":") and not joined:
            out[-1] = f"{out[-1]} {line}"
            joined = True
            continue
        out.append(line)
        joined = False
    return out


def unit_text(unit: object) -> str | None:
    """The length unit of a cable as text: a number or a list that a hand-written file gives as
    `length_unit` (WireViz draws it) is a unit that no rule knows, never a Python error in a
    rule (V645-E-05). None stays None."""
    return unit if unit is None or isinstance(unit, str) else str(unit)


def unit_warnings(harness: Harness) -> list[str]:
    """A warning for each cable whose `length_unit` is not a text (`length_unit: 2`): WireViz
    draws it, and the rules read the length as not checked (V645-E-05)."""
    return [
        f"Cable {cid}: length_unit is {c.length_unit!r}, not a text: the rules do not check its "
        "length. Write one of m, cm, mm, km, in or ft."
        for cid, c in harness.cables.items()
        if c.length_unit is not None and not isinstance(c.length_unit, str)
    ]


def wireviz_colour_warnings(harness: Harness) -> list[str]:
    """The colour codes of the harness that WireViz does not know, as WireViz says it when it
    draws them (`Unknown color name: QQ`): the colours of the connectors, the cables and their
    wires, each looked up with WireViz's own `get_color_hex`."""
    codes: list[str] = []
    for c in harness.connectors.values():
        codes += [str(c.color)] if c.color else []
    for c in harness.cables.values():
        codes += [str(c.color)] if c.color else []
        codes += [str(x) for x in c.colors if x]
    with captured() as text:
        for code in dict.fromkeys(codes):
            get_color_hex(code)
    return _warning_lines(text.getvalue())


End = tuple[str, str]  # (connector, pin)


def join_ends(
    wire: str, parts: Sequence[tuple[End | None, End | None]]
) -> list[tuple[End | None, End | None, list[int]]]:
    """Join the parts of one cable wire (`wire` is `cable:wire`, for the message): each part is
    the (from, to) end of one WireViz connection of that wire, None for an end without a
    connector. A cable connected in two sets (`J1 -> W1`, then `W1 -> J2`) gives two parts with
    one end each; they are one wire with two ends (AUD-01). Returns (from, to, the indices of
    the parts) for each wire: one joined wire, or the parts as they are when none has a loose
    end, or when only one end is given (an open end). Raises `HarnessError` when the parts of a
    wire with a loose end give more than two ends: a wire has two ends."""
    if not any((a is None) != (b is None) for a, b in parts):
        return [(a, b, [i]) for i, (a, b) in enumerate(parts)]
    found = [e for a, b in parts for e in (a, b) if e is not None]
    if len(found) > 2:
        names = ", ".join(f"{c}:{p}" for c, p in found)
        raise HarnessError(
            f"The wire {wire} has {len(found)} ends ({names}); a wire has two. Connect the "
            "other ends with a splice, or give each its own wire."
        )
    if len(found) < 2:
        return [(a, b, [i]) for i, (a, b) in enumerate(parts)]
    first = next((a for a, _ in parts if a is not None), found[0])
    last = found[1] if found[0] == first else found[0]
    return [(first, last, list(range(len(parts))))]


def _count(value: object) -> int:
    """A count from the YAML: a whole number, or the length of a list; else 0."""
    if isinstance(value, list):
        return len(value)
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def harness_keys(
    harness: Harness, data: dict[str, Any] | None = None
) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    """Each connector with its pins, and each cable with its wires (`"s"` for a shield): the
    names that a sidecar key may use. WireViz keeps only the connectors and cables that a
    connection uses; `data` (the YAML) adds the others."""
    connectors = {cid: {pin_key(p) for p in c.pins} for cid, c in harness.connectors.items()}
    cables: dict[str, set[str]] = {}
    for cid, c in harness.cables.items():
        wires = {str(n) for n in range(1, int(c.wirecount or 0) + 1)}
        wires |= {pin_key(conn.via_port) for conn in c.connections}
        if c.shield:
            wires.add("s")
        cables[cid] = wires
    data = data or {}
    declared = data.get("connectors")
    for cid, attrs in declared.items() if isinstance(declared, dict) else ():
        a = attrs if isinstance(attrs, dict) else {}
        if isinstance(a.get("pins"), list):
            pins = {pin_key(x) for x in a["pins"]}
        elif a.get("style") == "simple":
            pins = {"1"}
        else:
            n = _count(a.get("pincount")) or _count(a.get("pinlabels"))
            pins = {str(i) for i in range(1, n + 1)}
        connectors.setdefault(str(cid), set()).update(pins)
    declared = data.get("cables")
    for cid, attrs in declared.items() if isinstance(declared, dict) else ():
        a = attrs if isinstance(attrs, dict) else {}
        n = _count(a.get("wirecount")) or _count(a.get("colors"))
        wires = {str(i) for i in range(1, n + 1)} | ({"s"} if a.get("shield") else set())
        cables.setdefault(str(cid), set()).update(wires)
    return connectors, cables


# ---- the company logo of the HTML page (`metadata.company`) -------------------------------------
# WireViz writes `metadata.company` into the title block of its HTML page as it is, so a team puts
# a picture tag of its logo there. The logo is a local file next to the harness: hds never opens
# a link, and it keeps only relative paths inside the folder of the harness (`logo_paths`).
LOGO_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".bmp", ".webp")
# a tag ends at the first `>` outside a quoted attribute value
IMG_TAG = re.compile(r"""<img\b(?:[^>"']|"[^"]*"|'[^']*')*>""", re.IGNORECASE)
HTML_TAG = re.compile(r"""<[A-Za-z/!](?:[^>"']|"[^"]*"|'[^']*')*>""")
_HTML_ATTR = re.compile(r"""([A-Za-z_:][-\w:.]*)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+))""")
_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")


def company_logos(value: object) -> list[dict[str, str]]:
    """The attributes of each `<img>` tag of the text `value` (`metadata.company`), names in
    lower case."""
    if not isinstance(value, str):
        return []
    out: list[dict[str, str]] = []
    for tag in IMG_TAG.findall(value):
        attrs: dict[str, str] = {}
        for m in _HTML_ATTR.finditer(tag[4:]):
            attrs.setdefault(m.group(1).lower(), next(g for g in m.groups()[1:] if g is not None))
        out.append(attrs)
    return out


def company_text(value: object) -> str:
    """The text of `metadata.company` without its HTML tags (a logo tag gives no text)."""
    if value is None:
        return ""
    return " ".join(HTML_TAG.sub(" ", str(value)).split())


def logo_path(src: str) -> str | None:
    """`src` of a logo tag as a relative path in `/` form inside the folder of the harness, or
    None: a link (`http:`, `data:`, ...), an absolute path, a path out of the folder (`..`) or
    a file that is no picture."""
    text = src.strip().replace("\\", "/")
    if not text or _SCHEME.match(text) or text.startswith("/"):
        return None
    parts = [p for p in text.split("/") if p not in ("", ".")]
    if not parts or ".." in parts or not parts[-1].lower().endswith(LOGO_SUFFIXES):
        return None
    return "/".join(parts)


def logo_paths(data: object) -> set[str]:
    """The logo pictures of `metadata.company` of the harness `data` that a save copies with it
    (`logo_path`)."""
    meta = data.get("metadata") if isinstance(data, dict) else None
    company = meta.get("company") if isinstance(meta, dict) else None
    out: set[str] = set()
    for attrs in company_logos(company):
        rel = logo_path(attrs.get("src", ""))
        if rel is not None:
            out.add(rel)
    return out


def check_sidecar(
    harness: Harness,
    meta: Meta,
    data: dict[str, Any] | None = None,
    meta_path: Path | None = None,
    name: str = "the harness",
) -> None:
    """Raise `hds.meta.MetaError` when a key of the sidecar names no connector, pin, cable or
    wire of the harness (`harness` and its YAML `data`)."""
    connectors, cables = harness_keys(harness, data)
    misread = None if meta_path is None else (lambda key: _misread_key(meta_path, key))
    check_keys(meta, connectors, cables, meta_path, name, accessory_counts(harness, data), misread)


def _misread_key(meta_path: Path, key_path: str) -> str | None:
    """The advice for the sidecar key `key_path` (`pins.K1.False`) that names nothing because
    YAML read the key as something else than the sidecar writes it (`NO` is false, E2E-H-16);
    None when it is no such key. Read only when a key names nothing."""
    place, _, key = key_path.rpartition(".")
    try:
        text = meta_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None
    for w in sidecar_words(text, meta_path.name):
        if w.place == place and w.read.lower() == key.lower():
            return (
                f"YAML reads the key {w.written} (line {w.line}) as {w.read}: the key holds the "
                f"data of {w.written}, so keep it and write it as {w.fix}."
            )
    return None


def accessory_counts(harness: Harness, data: dict[str, Any] | None = None) -> dict[str, int]:
    """The count of the accessories (WireViz `additional_components`) of each connector and
    cable that has some: the rows that a sidecar key under `accessories` may name. The YAML
    `data` holds also the connectors and cables that no connection uses."""
    out: dict[str, int] = {}
    for table in (harness.connectors, harness.cables):
        for cid, c in table.items():
            if c.additional_components:
                out[str(cid)] = len(c.additional_components)
    for section in ("connectors", "cables"):
        declared = (data or {}).get(section)
        for cid, attrs in declared.items() if isinstance(declared, dict) else ():
            items = attrs.get("additional_components") if isinstance(attrs, dict) else None
            n = sum(isinstance(a, dict) for a in items) if isinstance(items, list) else 0
            if n:
                out[str(cid)] = n
    return out


def name_key_message(text: str, name: str) -> str:
    """The rule `yaml-reads-as` in words for the first connector or cable name of the harness
    `text` (the file `name`) that YAML reads as no text (`hds.yaml_words.name_keys`: `12`,
    `1:20`, `ON`), with its line and column and how to write it, for a harness that WireViz
    could not read; "" when there is none (VAL1-03). WireViz itself stops on such a name with a
    Python error that names neither the name nor the fix."""
    words = name_keys(text, name)
    if not words:
        return ""
    w = words[0]
    more = len(words) - 1
    tail = f" ({more} more name{'s' if more > 1 else ''} like it)" if more else ""
    word = {**_WORDS, "connections": "The connection set names"}[w.place]
    return (
        f"{name}, line {w.line}, column {w.column}: {word} {w.written}: YAML reads this name as "
        f"{w.read}, not as a text, so WireViz cannot read the harness: write the name in quotes "
        f"('{w.written}') here and wherever the file names it (yaml-reads-as){tail}."
    )


def locate_harness_error(name: str, text: str, message: str) -> str:
    """A WireViz error of the file `name` with the line and column of the connector or cable
    that it names (the first one it names), when the text holds one, and the words of that
    connector or cable that YAML reads as something else (`misread_hint`)."""
    try:
        root = load_yaml(text)
    except yaml.YAMLError:
        root = None
    best: tuple[int, str] | None = None
    if isinstance(root, dict):
        for section in ("connectors", "cables"):
            names = root.get(section)
            for key in names if isinstance(names, dict) else {}:
                m = re.search(rf"(?<![\w.-]){re.escape(str(key))}(?![\w-])", message)
                if m and (best is None or m.start() < best[0]):
                    best = (m.start(), f"{section}.{key}")
    pos = locate(text, best[1], key=True) if best else None
    where = f", line {pos[0]}, column {pos[1]}" if pos else ""
    return f"{name}{where}: {message}{misread_hint(text, message)}"


def misread_hint(text: str, message: str) -> str:
    """The words of the harness `text` that YAML reads as something else, on the connectors and
    cables that the WireViz error `message` names, as a sentence to add to it; "" when there is
    none (R167: `ON` among the pin labels is true, which is pin 1, and WireViz says that X1:1
    is defined both in pinlabels and pins)."""
    words = [
        w
        for w in harness_words(text)
        if not w.part  # a part number or a note is no name that a connection uses
        and re.search(rf"(?<![\w.-]){re.escape(w.place.split(' ')[0])}(?![\w-])", message)
    ]
    if not words:
        return ""
    said = ", ".join(f"{w.written} in {w.place} as {w.read}" for w in words)
    bools = any(w.read in ("true", "false") for w in words)
    note = " (true is 1 and false is 0 to WireViz)" if bools else ""
    if any(w.read.startswith("the text ") for w in words):
        note += " (while 07 is the number 7)"
    more = ", and the others alike" if len(words) > 1 else ""
    return f" YAML reads {said}{note}. Write {words[0].fix}{more}."


def _end(name: object, pin: object) -> End | None:
    return None if name is None or pin is None else (str(name), pin_key(pin))


def _cable_wires(
    cable: str, connections: Sequence[Any]
) -> list[tuple[str, End | None, End | None]]:
    """(wire, from, to) of the WireViz connections of a cable, in their order, with the two
    halves of a wire joined (`join_ends`)."""
    groups: dict[str, list[int]] = {}
    for i, conn in enumerate(connections):
        groups.setdefault(pin_key(conn.via_port), []).append(i)
    out: list[tuple[str, End | None, End | None]] = []
    for i, conn in enumerate(connections):
        wire = pin_key(conn.via_port)
        group = groups[wire]
        parts = [
            (
                _end(connections[k].from_name, connections[k].from_pin),
                _end(connections[k].to_name, connections[k].to_pin),
            )
            for k in group
        ]
        if len(group) == 1:
            out.append((wire, *parts[0]))
            continue
        for a, b, members in join_ends(f"{cable}:{wire}", parts):
            if group[members[0]] == i:
                out.append((wire, a, b))
    return out


def check_wire_ends(harness: Harness) -> None:
    """Raise `HarnessError` when a wire of the harness has more than two ends (`join_ends`), or
    when two pins of a connector have the same name as text (`check_pin_names`)."""
    check_pin_names(harness)
    for cid, c in harness.cables.items():
        _cable_wires(cid, c.connections)


def check_pin_names(harness: Harness) -> None:
    """Raise `HarnessError` when two pins of a connector are the same text (`pin_key`), such as
    the number `1` and the text `"1"`: WireViz keeps them apart, but the sidecar, the rules and
    the plan name a pin by its text and would make them one pin (AUD-49)."""
    for cid, c in harness.connectors.items():
        seen: dict[str, object] = {}
        for p in c.pins:
            key = pin_key(p)
            if key in seen and seen[key] is not p and seen[key] != p:
                raise HarnessError(
                    f"Connector {cid} has two pins named {key} ({seen[key]!r} and {p!r}: a "
                    "number and a text). Give each pin its own name."
                )
            seen.setdefault(key, p)


NO_PIN_META = PinMeta()  # the record of a pin without one (immutable: shared, R231)


@dataclass(frozen=True)
class ConnectorView:
    id: str
    type: str | None
    subtype: str | None
    pins: tuple[str, ...]
    signals: dict[str, str]  # pin -> pin label (WireViz `pinlabels`)
    # `style: simple`, or a joint: all pins are one electrical node (rules, nets, plan)
    is_splice: bool
    meta: ConnectorMeta
    pin_meta: dict[str, PinMeta]
    # a joint (sidecar `joint: true`): a WireViz connector with input pins and an output pin
    is_joint: bool = False

    def pin(self, pin: object) -> PinMeta:
        return self.pin_meta.get(pin_key(pin), NO_PIN_META)


@dataclass(frozen=True)
class CableView:
    id: str
    wirecount: int
    category: str | None
    gauge: str | None  # as WireViz holds it ("0.5", "24")
    gauge_unit: str | None
    length: float
    length_unit: str | None
    colors: tuple[str, ...]
    wirelabels: tuple[str, ...]
    shield: bool


@dataclass(frozen=True)
class AccessoryView:
    """One accessory of a connector or a cable (a WireViz `additional_component`: backshell,
    sleeving, tie, label), as WireViz reads it, and its sidecar record (roadmap R146). `row` is
    its place in the list of its owner, from 1, as the Inspector shows it. `multiplier_value`
    is the value of the owner that WireViz multiplies `qty` by (`pincount`, `length`, ...; 1
    without a multiplier): `quantity` is the BOM quantity."""

    owner_kind: str  # "connector" or "cable"
    owner: str
    row: int
    type: str
    subtype: str | None
    qty: float
    unit: str | None
    multiplier: str | None
    multiplier_value: float
    meta: AccessoryMeta

    @property
    def quantity(self) -> float:
        return self.qty * self.multiplier_value

    @property
    def name(self) -> str:
        """`J1 accessory 2: Heat shrink, 12 mm`: the owner, the row and the description."""
        what = self.type.strip() + (f", {self.subtype.strip()}" if self.subtype else "")
        return f"{self.owner} accessory {self.row}: {what}"


@dataclass(frozen=True)
class WireView:
    """One connection of a WireViz cable: a wire (or the shield, `wire == "s"`) and its ends.
    An end without a connector is `None`."""

    cable: str
    wire: str
    from_connector: str | None
    from_pin: str | None
    to_connector: str | None
    to_pin: str | None
    colour: str | None
    gauge: str | None
    gauge_unit: str | None
    length: float
    length_unit: str | None
    label: str | None  # WireViz `wirelabels`
    meta: WireMeta

    @property
    def id(self) -> str:
        return f"{self.cable}:{self.wire}"

    @property
    def is_shield(self) -> bool:
        return self.wire == "s"


@dataclass(frozen=True)
class HarnessView:
    """Read-only: the WireViz harness, the YAML it came from, the sidecar and the config.
    `path` and `meta_path` are the files that were read (None for a harness held in memory, or
    when there is no sidecar file)."""

    harness: Harness
    yaml_data: dict[str, Any]
    meta: Meta
    config: Config
    path: Path | None = None
    meta_path: Path | None = None
    # what WireViz warned about while reading the harness (`parse_harness_warnings`)
    wireviz_warnings: tuple[str, ...] = ()
    # the words of the .yml and the sidecar that YAML reads as something else (R167)
    yaml_words: tuple[MisreadWord, ...] = ()

    @property
    def name(self) -> str:
        return self.path.stem if self.path else "harness"

    def connectors(self) -> list[ConnectorView]:
        out = []
        for cid, c in self.harness.connectors.items():
            pins = tuple(pin_key(p) for p in c.pins)
            labels = {
                pin_key(p): str(lab) for p, lab in zip(c.pins, c.pinlabels, strict=False) if lab
            }
            meta = self.meta.connector(cid)
            joint = meta.joint is True
            out.append(
                ConnectorView(
                    id=cid,
                    type=None if c.type is None else str(c.type),
                    subtype=None if c.subtype is None else str(c.subtype),
                    pins=pins,
                    signals=labels,
                    is_splice=c.style == "simple" or joint,
                    meta=meta,
                    pin_meta={p: self.meta.pin(cid, p) for p in pins},
                    is_joint=joint,
                )
            )
        return out

    def connector(self, cid: str) -> ConnectorView | None:
        return next((c for c in self.connectors() if c.id == cid), None)

    def cables(self) -> list[CableView]:
        out = []
        for cid, c in self.harness.cables.items():
            out.append(
                CableView(
                    id=cid,
                    wirecount=int(c.wirecount or 0),
                    category=c.category,
                    gauge=None if c.gauge is None else str(c.gauge),
                    gauge_unit=c.gauge_unit,
                    length=float(c.length or 0),
                    length_unit=unit_text(c.length_unit),
                    colors=tuple(str(x) for x in c.colors),
                    wirelabels=tuple(str(x) for x in c.wirelabels),
                    shield=bool(c.shield),
                )
            )
        return out

    def accessories(self) -> list[AccessoryView]:
        """The accessories of the connectors, then of the cables, each in the order of the
        `.yml` (as WireViz holds the connectors and cables that a connection uses)."""
        out = []
        for kind, table in (("connector", self.harness.connectors), ("cable", self.harness.cables)):
            for cid, c in table.items():
                for row, a in enumerate(c.additional_components, start=1):
                    out.append(
                        AccessoryView(
                            owner_kind=kind,
                            owner=str(cid),
                            row=row,
                            type=str(a.type),
                            subtype=None if a.subtype is None else str(a.subtype),
                            qty=float(a.qty),
                            unit=None if a.unit is None else str(a.unit),
                            multiplier=a.qty_multiplier or None,
                            multiplier_value=float(c.get_qty_multiplier(a.qty_multiplier)),
                            meta=self.meta.accessory(str(cid), row),
                        )
                    )
        return out

    def wires(self) -> list[WireView]:
        """One `WireView` for each wire of each cable. A wire that WireViz holds as two
        connections with one end each (two connection sets) is one wire with both ends, at the
        place of its first connection (`join_ends`)."""
        out = []
        for cid, c in self.harness.cables.items():
            for wire, a, b in _cable_wires(cid, c.connections):
                n = int(wire) - 1 if wire.isdigit() else -1
                colour = str(c.colors[n]) if 0 <= n < len(c.colors) else None
                label = str(c.wirelabels[n]) if 0 <= n < len(c.wirelabels) else None
                out.append(
                    WireView(
                        cable=cid,
                        wire=wire,
                        from_connector=None if a is None else a[0],
                        from_pin=None if a is None else a[1],
                        to_connector=None if b is None else b[0],
                        to_pin=None if b is None else b[1],
                        colour=colour or None,
                        gauge=None if c.gauge is None else str(c.gauge),
                        gauge_unit=c.gauge_unit,
                        length=float(c.length or 0),
                        length_unit=unit_text(c.length_unit),
                        label=label or None,
                        meta=self.meta.wire(cid, wire),
                    )
                )
        return out

    def signal_of(self, connector: str | None, pin: str | None) -> str | None:
        """The pin label of a pin (its signal), or None."""
        if connector is None or pin is None:
            return None
        c = self.harness.connectors.get(connector)
        if c is None:
            return None
        for p, lab in zip(c.pins, c.pinlabels, strict=False):
            if pin_key(p) == pin and lab:
                return str(lab)
        return None

    def ends(self) -> Iterator[tuple[str, str]]:
        """Every connector pin of the harness, in order."""
        for c in self.connectors():
            for p in c.pins:
                yield c.id, p


@dataclass(frozen=True)
class SnapshotView(HarnessView):
    """The same view, but each list is made once and kept: for a long read of one harness (the
    harness plan and its check of 20,000 wires). Use it only while the harness and the sidecar
    do not change; `snapshot(view)` makes one."""

    @cached_property
    def _connectors(self) -> tuple[ConnectorView, ...]:
        return tuple(HarnessView.connectors(self))

    @cached_property
    def _by_id(self) -> dict[str, ConnectorView]:
        return {c.id: c for c in self._connectors}

    @cached_property
    def _wires(self) -> tuple[WireView, ...]:
        return tuple(HarnessView.wires(self))

    @cached_property
    def _cables(self) -> tuple[CableView, ...]:
        return tuple(HarnessView.cables(self))

    def connectors(self) -> list[ConnectorView]:
        return list(self._connectors)

    def connector(self, cid: str) -> ConnectorView | None:
        return self._by_id.get(cid)

    def cables(self) -> list[CableView]:
        return list(self._cables)

    def wires(self) -> list[WireView]:
        return list(self._wires)

    @cached_property
    def _signals(self) -> dict[tuple[str, str], str]:
        return signal_index(self)

    def signal_of(self, connector: str | None, pin: str | None) -> str | None:
        if connector is None or pin is None:
            return None
        return self._signals.get((connector, pin))


def signal_index(view: HarnessView) -> dict[tuple[str, str], str]:
    """The signal of each pin that has one, by (connector, pin): what `view.signal_of` gives
    (the label of the first pin of that key that has one), in one dict for many lookups."""
    out: dict[tuple[str, str], str] = {}
    for cid, c in view.harness.connectors.items():
        for p, lab in zip(c.pins, c.pinlabels, strict=False):
            if lab:
                out.setdefault((cid, pin_key(p)), str(lab))  # the first, as signal_of
    return out


def snapshot(view: HarnessView) -> HarnessView:
    """`view` as a `SnapshotView` (itself when it is one already)."""
    if isinstance(view, SnapshotView):
        return view
    return SnapshotView(**{f.name: getattr(view, f.name) for f in fields(view)})


def load_harness(
    yaml_path: str | Path,
    meta_path: str | Path | None = None,
    config_dir: str | Path | None = None,
) -> HarnessView:
    """Parse `yaml_path` with WireViz and add the sidecar (default: `<name>.meta.yaml` next to
    it, when it exists) and the config folder (default: none). The kind of the harness (sidecar
    `harness.kind`) chooses the config files (`config_for`)."""
    path = Path(yaml_path)
    text = read_utf8(path, HarnessError)
    try:
        data = load_yaml(text)
    except yaml.YAMLError as exc:
        raise (tool_format_error(path, text) or HarnessError(yaml_error(path, exc, text))) from exc
    if not isinstance(data, dict):
        raise HarnessError(f"{path.name}: the file holds no WireViz harness (no mapping at top).")
    tool = tool_format_error(path, text, data)
    if tool is not None:
        raise tool
    check_expanded_size(data, path.name)
    try:
        # WireViz gets a copy of the data that was read, not the file to read again (it would
        # read the same text with yaml.safe_load: a third of each load), with the folder that it
        # adds for a file: the images resolve the same (`_image_folder`)
        try:
            folder = _image_folder(path)
        except OSError:  # the file went away since it was read: WireViz says what it says
            harness, warnings = _parse_warnings(path)
        else:
            harness, warnings = _parse_warnings(data, folder)
    except HarnessError as exc:
        raise HarnessError(
            name_key_message(text, path.name) or locate_harness_error(path.name, text, str(exc))
        ) from exc
    try:
        check_wire_ends(harness)
    except HarnessError as exc:
        raise HarnessError(locate_harness_error(path.name, text, str(exc))) from exc
    mp = Path(meta_path) if meta_path is not None else meta_path_for(path)
    meta = load_meta(mp)
    check_sidecar(harness, meta, data, mp, path.name)
    config = config_for(config_dir, meta)
    return HarnessView(
        harness,
        data,
        meta,
        config,
        path,
        mp if mp.is_file() else None,
        wireviz_warnings=warnings,
        yaml_words=file_words(path, text, mp, config.types),
    )


def _image_folder(path: Path) -> Path:
    """The folder that `wireviz.parse(path)` adds to the image paths for the harness file
    `path`: the folder of the file with its links resolved."""
    return path.expanduser().resolve(strict=True).parent.resolve()


def file_words(
    path: Path, text: str, meta_path: Path | None, types: Types | None = None
) -> tuple[MisreadWord, ...]:
    """The words of the harness `path` (whose text is `text`) and of its sidecar `meta_path`
    that YAML reads as something else (`hds.yaml_words`); an own field of the harness of the
    kind number in `types` is not judged. A sidecar that cannot be read gives none: its reader
    says why."""
    numbers = {f.name for f in (types.harness_fields if types else ()) if f.number}
    words = harness_words(text, path.name)
    if meta_path is not None and meta_path.is_file():
        try:
            # as read_utf8 reads it: the places of the words are in the text with its line ends
            mtext = meta_path.read_bytes().decode("utf-8")
            words += sidecar_words(mtext, meta_path.name, numbers)
        except (OSError, UnicodeDecodeError):
            pass
    return words


def load_harness_text(
    text: str,
    meta: Meta | None = None,
    base_dir: Path | None = None,
    label: str = "harness",
) -> HarnessView:
    """The same view for the text of a harness file that is not on disk (for example a file of
    a Git revision). `label` names it in a message; `base_dir` resolves its image paths."""
    try:
        data = load_yaml(text)
    except yaml.YAMLError as exc:
        raise HarnessError(yaml_error(label, exc, text)) from exc
    if not isinstance(data, dict):
        raise HarnessError(f"{label} holds no WireViz harness (no mapping at the top).")
    try:
        harness, warnings = parse_harness_warnings(data, base_dir)
    except HarnessError as exc:
        raise HarnessError(
            name_key_message(text, label) or locate_harness_error(label, text, str(exc))
        ) from exc
    try:
        check_wire_ends(harness)
    except HarnessError as exc:
        raise HarnessError(locate_harness_error(label, text, str(exc))) from exc
    meta = meta or Meta()
    check_sidecar(harness, meta, data, None, label)
    words = harness_words(text, label)
    return HarnessView(harness, data, meta, Config(), wireviz_warnings=warnings, yaml_words=words)


def config_for(config_dir: str | Path | None, meta: Meta) -> Config:
    """The config files of the folder `config_dir` for a harness with the sidecar `meta`: the
    base files, and the files of `config/kinds/<KIND>/` for the kind of the harness (sidecar
    `harness.kind`), each of which changes the keys that it holds of the base file of the same
    name (6.48.0)."""
    return load_config(Path(config_dir) if config_dir is not None else None, meta.harness.kind)


def view_of(
    data: dict[str, Any],
    meta: Meta | None = None,
    config: Config | None = None,
    path: str | Path | None = None,
) -> HarnessView:
    """The same view for a harness held in memory (the editor, the tests). `path` is the file
    of the harness in the editor, when it has one: the rules that read its folder (the block
    diagram, the harnesses that it mates with) then check it as `drc` checks the saved file. The
    view reads `data` and `meta`, not that file."""
    harness, warnings = parse_harness_warnings(data)
    check_wire_ends(harness)
    return HarnessView(
        harness,
        copy.deepcopy(data),
        meta or Meta(),
        config or Config(),
        Path(path) if path is not None else None,
        wireviz_warnings=warnings,
    )
