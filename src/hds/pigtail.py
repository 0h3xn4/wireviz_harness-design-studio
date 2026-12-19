# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Pigtail colour codes by pin (roadmap R94).

A connector with a factory pigtail (a micro-D with its leads already crimped, as the AIT bench buys
it) names its colour code in the sidecar: `connectors.<c>.pigtail: MIL-STD-681`. The code is a
list of WireViz colour codes, pin 1 first, in `config/types.json` `colour_codes`
(`hds.vocabulary`; the shipped `MIL-STD-681` gives pins 1 to 100). The bench matches a lead by
its colour, not by its pin number, so the drawing must show the colour of the lead:

- `pin_number(pin)`: the place of a pin in the code is its **name read as a whole number**
  (pin `7` takes colour 7, whatever its place in the WireViz pin list). A pin whose name is no
  whole number (`A`, `S1`, `07a`) has no colour; the rule pigtail-colour says so.
- `expected(types, meta, cid, pin)`: the colour that a wire on that pin must have (None: the
  connector has no pigtail, the code is unknown, or the code has no colour for the pin).
- `fill_wire(doc, types, cable, wire)`: give a wire without a colour the colour of its pigtail
  end (the Workbench after a new wire, the `wires` import for a row without a colour). A wire
  whose two ends ask for two different colours is left as it is: the rule names both.
- `apply_pigtail(doc, types, cid)`: recolour every wire on the connector `cid` to its code
  (Apply pigtail colours: one undo step in the Workbench); returns what changed.
- `colour_words(code)` and `code_rows(...)`: the colour in words (`White/Black/Brown`) and the
  table of a code as the plan *Notes* sheet prints it.

Only WireViz `colors` of the cables change (rule 3: a multi-colour wire is the concatenation of
the codes, `WHBKBN`, which WireViz draws as a striped wire); the name of the code stays in the
sidecar. No colour is made up: the colours come from the code of the project."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from hds.colours import COLOUR_NAMES
from hds.meta import Meta
from hds.vocabulary import ColourCode, Types


class _Wire(Protocol):
    @property
    def cable(self) -> str: ...
    @property
    def wire(self) -> int: ...
    @property
    def from_connector(self) -> str | None: ...
    @property
    def from_pin(self) -> str | None: ...
    @property
    def to_connector(self) -> str | None: ...
    @property
    def to_pin(self) -> str | None: ...


class HarnessDoc(Protocol):
    """What this module needs of `hds.yaml_writer.HarnessDoc` (a layer above it): the wires,
    the values of a wire, the edit of a wire and the sidecar."""

    meta: Meta

    def wires(self) -> Sequence[_Wire]: ...
    def wire_fields(self, cable: str, wire: int) -> dict[str, Any]: ...
    def set_wire(self, cable: str, wire: int, **fields: Any) -> None: ...


@dataclass(frozen=True)
class Recolour:
    """One wire that Apply pigtail colours changed: the wire, the pin of the connector, the colour
    before ("" for none) and after."""

    cable: str
    wire: int
    pin: str
    old: str
    new: str

    @property
    def text(self) -> str:
        return f"{self.cable}:{self.wire} {self.old or 'none'} -> {self.new}"


@dataclass(frozen=True)
class Applied:
    """What `apply_pigtail` did: the wires it recoloured, and the pins with a wire that the code
    gives no colour (a name that is no whole number, or a number past the end of the code)."""

    code: str
    changed: tuple[Recolour, ...] = ()
    skipped: tuple[str, ...] = ()


def pin_number(pin: object) -> int | None:
    """The place of a pin in a colour code: its name as a whole number of 1 or more (`"7"` -> 7,
    `"07"` -> 7); None for any other name (`"A"`, `"S1"`, `"0"`)."""
    text = str(pin).strip()
    if not text.isascii() or not text.isdigit():
        return None
    n = int(text)
    return n if n >= 1 else None


def code_of(types: Types, meta: Meta, cid: str | None) -> tuple[str | None, ColourCode | None]:
    """The name of the pigtail code of the connector `cid` (sidecar `pigtail`; None: none) and
    the code of that name (None: the project has no code of that name)."""
    if cid is None:
        return None, None
    name = meta.connector(cid).pigtail
    return name, types.colour_code(name)


def expected(types: Types, meta: Meta, cid: str | None, pin: object) -> str | None:
    """The colour that a wire on pin `pin` of the connector `cid` must have: colour n of its
    pigtail code for the pin named n. None when the connector has no pigtail, its code is not a
    code of the project, or the code gives the pin no colour."""
    _name, code = code_of(types, meta, cid)
    n = pin_number(pin)
    return code.colour(n) if code is not None and n is not None else None


def wire_expected(doc: HarnessDoc, types: Types, cable: str, wire: int) -> str | None:
    """The colour that the pigtail ends of a wire ask for: the one colour that its ends on a
    pigtail pin give; None when no end gives one or two ends give different colours."""
    found = {
        c
        for part in doc.wires()
        if (part.cable, part.wire) == (cable, wire)
        for cid, pin in ((part.from_connector, part.from_pin), (part.to_connector, part.to_pin))
        if (c := expected(types, doc.meta, cid, pin)) is not None
    }
    return next(iter(found)) if len(found) == 1 else None


def fill_wire(doc: HarnessDoc, types: Types, cable: str, wire: int) -> str | None:
    """Give the wire the colour of its pigtail end when it has no colour yet (a typed colour is
    never replaced). Returns the colour set, or None when nothing changed."""
    if doc.wire_fields(cable, wire)["colour"]:
        return None
    colour = wire_expected(doc, types, cable, wire)
    if colour is None:
        return None
    doc.set_wire(cable, wire, colour=colour)
    return colour


def recolour_wire(doc: HarnessDoc, types: Types, cable: str, wire: int) -> str | None:
    """Give the wire the colour of its pigtail end, also when it has another colour (a wire end
    moved onto a pigtail pin). Returns the colour set, or None when nothing changed."""
    colour = wire_expected(doc, types, cable, wire)
    old = str(doc.wire_fields(cable, wire)["colour"] or "")
    if colour is None or old.upper() == colour:
        return None
    doc.set_wire(cable, wire, colour=colour)
    return colour


def fill_wires(doc: HarnessDoc, types: Types, wires: Iterable[tuple[str, int]]) -> int:
    """`fill_wire` for each of `wires`; the number of wires that got a colour."""
    return sum(fill_wire(doc, types, c, w) is not None for c, w in dict.fromkeys(wires))


def apply_pigtail(doc: HarnessDoc, types: Types, cid: str) -> Applied:
    """Recolour every wire on the connector `cid` to its pigtail code: the wire on the pin named
    n gets colour n. A wire with another colour on its other end keeps the colour of this
    connector (the rule pigtail-colour then names both codes). Raises `ValueError` when the
    connector has no pigtail code, or a code that the project does not have."""
    name, code = code_of(types, doc.meta, cid)
    if name is None:
        raise ValueError(f"{cid} has no pigtail colour code (sidecar pigtail).")
    if code is None:
        raise ValueError(
            f"{cid}: the pigtail colour code {name} is not a code of the project "
            "(config/types.json colour_codes)."
        )
    changed: list[Recolour] = []
    skipped: list[str] = []
    seen: set[tuple[str, int]] = set()
    for w in doc.wires():
        for end, pin in ((w.from_connector, w.from_pin), (w.to_connector, w.to_pin)):
            if end != cid or pin is None or (w.cable, w.wire) in seen:
                continue
            n = pin_number(pin)
            colour = code.colour(n) if n is not None else None
            if colour is None:
                if pin not in skipped:
                    skipped.append(pin)
                continue
            seen.add((w.cable, w.wire))
            old = str(doc.wire_fields(w.cable, w.wire)["colour"] or "")
            if old.upper() != colour:
                doc.set_wire(w.cable, w.wire, colour=colour)
                changed.append(Recolour(w.cable, w.wire, pin, old, colour))
    return Applied(name, tuple(changed), tuple(skipped))


def colour_words(code: str) -> str:
    """A WireViz colour code in words, each colour with a capital letter: `WHBKBN` ->
    `White/Black/Brown` (the names of WireViz)."""
    parts = [code[i : i + 2] for i in range(0, len(code), 2)]
    return "/".join(COLOUR_NAMES.get(p, p).capitalize() for p in parts)


def codes_in_use(meta: Meta, connectors: Iterable[str]) -> dict[str, list[str]]:
    """The pigtail code names of the connectors `connectors` (in their order) -> the connectors
    that use each, in the order of first use."""
    out: dict[str, list[str]] = {}
    for cid in connectors:
        name = meta.connector(cid).pigtail
        if name:
            out.setdefault(name, []).append(cid)
    return out


def last_pin(pins: Iterable[str]) -> int:
    """The highest pin number among `pins` (0 when none is a whole number)."""
    return max((n for p in pins if (n := pin_number(p)) is not None), default=0)


def code_rows(code: ColourCode, last: int) -> list[tuple[int, str]]:
    """The rows of the table of a code up to pin `last` (at most the length of the code):
    (pin number, colour in words)."""
    return [(n, colour_words(c)) for n, c in enumerate(code.colours[: max(last, 0)], start=1)]


__all__ = [
    "Applied",
    "Recolour",
    "apply_pigtail",
    "code_of",
    "code_rows",
    "codes_in_use",
    "colour_words",
    "expected",
    "fill_wire",
    "fill_wires",
    "last_pin",
    "pin_number",
    "recolour_wire",
    "wire_expected",
]
