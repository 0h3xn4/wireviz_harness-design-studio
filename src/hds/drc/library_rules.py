# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The rule on a connector that came from the connector library (roadmap R4):

  library-drift   a connector whose sidecar names its library entry (`connectors.<c>.library`)
                  differs from that entry now: the entry changed (an ICD update), the connector
                  was edited in the harness, or both. With the sidecar `library_hash` (the hash
                  of the entry at the add, `side_hash`) the finding says which side changed
                  (`changed_side`); without it, it says that it cannot tell

The library folder is the `folder` of `config/library.json`. Without a connector that names an
entry, or without a library folder, the rule is not checked; an entry that cannot be read is not
checked either. An entry that the library no longer has is a finding.

What the comparison covers (`differences`), in this order:
- the part, both ways: WireViz `type`, `subtype`, `pn`, `mpn` and `manufacturer`;
- the pins, both ways: the same names in the same order;
- each pin label that the entry gives (a label of the harness where the entry gives none is the
  harness's own: its signal);
- the sidecar part fields, both ways (`hds.meta.PART_FIELDS`);
- each interface field that the entry gives (`hds.meta.ICD_FIELDS`);
- each field of the pin data that the entry gives (level, direction, function, ...).
The fields of one place in one harness (mates, label, the check record) and the WireViz look of
the connector (notes, colours, picture) are not compared.

The entry names follow `hds.library`: the file name without `.yml`, or `<name>:<item>` when the
file holds more than one connector or cable. This module reads the entry files through the
adapter (the rules sit below `hds.library`); `hds.library.update_entry` takes the library version
and uses `differences` to say what it took."""

from __future__ import annotations

import dataclasses
import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from hds.adapter import HarnessView, load_harness
from hds.config import ConfigError, library_entry_candidates, library_folder
from hds.meta import ICD_FIELDS, PART_FIELDS, ConnectorMeta, PinMeta
from hds.pin_rows import RowLayout, natural_key

from .context import Ctx, Out, Rule, and_list

RULE_ID = "library-drift"
# The WireViz attributes of a connector that name the part: compared both ways.
PART_ATTRS = ("type", "subtype", "pn", "mpn", "manufacturer")
MAX_SHOWN = 10  # the most differences that one finding lists


class EntryUnreadable(ValueError):
    """A library entry file cannot be read. The message says why."""


@dataclass(frozen=True)
class PartSide:
    """What the comparison reads of one connector: in a harness or in a library entry."""

    part: Mapping[str, str | None]  # PART_ATTRS -> text
    pins: tuple[str, ...]
    signals: Mapping[str, str]  # pin -> pin label (only labels that are not empty)
    meta: ConnectorMeta = field(default_factory=ConnectorMeta)
    pin_meta: Mapping[str, PinMeta] = field(default_factory=dict)

    def pin(self, pin: str) -> PinMeta:
        return self.pin_meta.get(pin, PinMeta())


def _text(value: object) -> str | None:
    return None if value is None or str(value) == "" else str(value)


def part_of(attrs: Mapping[str, Any] | object) -> dict[str, str | None]:
    """The part attributes (`PART_ATTRS`) of a connector: of its YAML mapping or of the WireViz
    connector, as texts."""
    if isinstance(attrs, Mapping):
        return {k: _text(attrs.get(k)) for k in PART_ATTRS}
    return {k: _text(getattr(attrs, k, None)) for k in PART_ATTRS}


def side_of(view: HarnessView, cid: str) -> PartSide:
    """The connector `cid` of `view` as the comparison reads it."""
    c = view.connector(cid)
    if c is None:
        raise KeyError(cid)
    return PartSide(
        part_of(view.harness.connectors[cid]), c.pins, dict(c.signals), c.meta, dict(c.pin_meta)
    )


def _show(value: object) -> str:
    if value is None or value == "":
        return "none"
    if isinstance(value, RowLayout):
        return value.text
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _differ(what: str, mine: object, theirs: object) -> str:
    return f"{what}: {_show(mine)} in the harness, {_show(theirs)} in the library"


def _span(pins: tuple[str, ...]) -> str:
    if not pins:
        return "no pins"
    return pins[0] if len(pins) == 1 else f"{pins[0]} to {pins[-1]}"


def _pins(mine: tuple[str, ...], theirs: tuple[str, ...]) -> str | None:
    if mine == theirs:
        return None
    if sorted(mine) == sorted(theirs):
        return "pins: the same pins in another order than in the library"
    new = [p for p in theirs if p not in mine]
    gone = [p for p in mine if p not in theirs]
    changes = []
    if new:
        changes.append(f"pin {new[0]} is new" if len(new) == 1 else f"pins {and_list(new)} are new")
    if gone:
        changes.append(
            f"pin {gone[0]} is not in it"
            if len(gone) == 1
            else f"pins {and_list(gone)} are not in it"
        )
    return (
        f"pins: {len(mine)} in the harness ({_span(mine)}), {len(theirs)} in the library "
        f"({'; '.join(changes)})"
    )


def differences(harness: PartSide, library: PartSide) -> list[str]:
    """What differs between a connector of a harness and its library entry, in words (see the
    module text for what is compared). Empty when they match."""
    out: list[str] = []
    for key in PART_ATTRS:
        if harness.part.get(key) != library.part.get(key):
            out.append(_differ(key, harness.part.get(key), library.part.get(key)))
    pins = _pins(harness.pins, library.pins)
    if pins:
        out.append(pins)
    common = [p for p in library.pins if p in harness.pins]
    for p in common:
        theirs = library.signals.get(p)
        if theirs and harness.signals.get(p) != theirs:
            out.append(_differ(f"pin label of pin {p}", harness.signals.get(p), theirs))
    for key in PART_FIELDS:
        mine, theirs = getattr(harness.meta, key), getattr(library.meta, key)
        if _show(mine) != _show(theirs):
            out.append(_differ(key, mine, theirs))
    for key in ICD_FIELDS:
        theirs = getattr(library.meta, key)
        if theirs is not None and _show(getattr(harness.meta, key)) != _show(theirs):
            out.append(_differ(key, getattr(harness.meta, key), theirs))
    for p in sorted(common, key=natural_key):
        mine_pin, their_pin = harness.pin(p), library.pin(p)
        for f in dataclasses.fields(PinMeta):
            theirs = getattr(their_pin, f.name)
            mine = getattr(mine_pin, f.name)
            if theirs is not None and _show(mine) != _show(theirs):
                out.append(_differ(f"{f.name} of pin {p}", mine, theirs))
    return out


# ---- which side changed (5.3 REQ-LIB-07) --------------------------------------------------------

LIBRARY = "library"  # the library entry changed since the add; the harness did not
HERE = "here"  # the connector was changed in the harness; the entry did not
BOTH = "both"  # both changed
# What a finding says about each side (the rule) and what the update says (`hds.library`).
SIDE_WORDS = {
    LIBRARY: "the library entry changed since the add; the connector was not edited here",
    HERE: "the connector was changed in this harness; the library entry is as it was at the add",
    BOTH: "the library entry changed since the add, and the connector was changed in this harness",
}
UNKNOWN_SIDE = (
    "the entry changed or the connector was edited here; the sidecar has no library_hash to tell "
    "which (add or update the connector from the library to record it)"
)


def side_hash(side: PartSide, given: PartSide | None = None) -> str:
    """A short hash (16 hexadecimal characters) of everything of a connector that the
    comparison can read: the part, the pins in order, the pin labels, the part and interface
    fields and the pin data. An add from the library records the hash of the entry in the
    sidecar (`library_hash`); the connector then has the same hash as long as nobody edits it,
    and the entry as long as the library does not change it. The fields of one place (mates,
    label, check record) are not in it.

    With `given` (the library entry), only the pin labels, interface fields and pin data that
    the entry gives are read of `side`: what the harness adds where the entry gives nothing (its
    own signal names, a level of a spare pin) is the harness's own and no edit of the part
    (HF3-02). The part, the pins and the part fields are always read."""
    pins = [str(p) for p in side.pins]

    def gives_label(p: str) -> bool:
        return given is None or bool(given.signals.get(p))

    def gives_field(key: str) -> bool:
        return given is None or key in PART_FIELDS or getattr(given.meta, key) is not None

    def gives_pin(p: str, name: str) -> bool:
        return given is None or getattr(given.pin(p), name) is not None

    fields_of = (*PART_FIELDS, *ICD_FIELDS)
    record = {
        "part": {k: v for k, v in side.part.items() if v is not None},
        "pins": pins,
        "signals": {
            str(p): str(s)
            for p, s in side.signals.items()
            if s and str(p) in pins and gives_label(str(p))
        },
        "fields": {
            k: _show(v)
            for k in fields_of
            if gives_field(k) and (v := getattr(side.meta, k)) is not None
        },
        "pin_data": {
            p: d
            for p in pins
            if (
                d := {
                    f.name: _show(v)
                    for f in dataclasses.fields(PinMeta)
                    if gives_pin(p, f.name) and (v := getattr(side.pin(p), f.name)) is not None
                }
            )
        },
    }
    text = json.dumps(record, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def changed_side(harness: PartSide, library: PartSide, recorded: str | None) -> str | None:
    """Which side changed since the add, from the hash `recorded` in the sidecar: `LIBRARY`,
    `HERE` or `BOTH`; None without a recorded hash, or when neither side changed. The harness
    counts as changed only in what the entry gives (`side_hash` with `given`): an own pin label
    or pin data where the entry gives none is not a change here, as the update keeps it
    (HF3-02). A label that the library took away since the add, while the harness kept it,
    reads as a change here (one hash cannot tell which keys the entry gave at the add)."""
    if not recorded:
        return None
    entry = side_hash(library) != recorded
    here = side_hash(harness) != recorded and side_hash(harness, library) != recorded
    if entry and here:
        return BOTH
    if entry:
        return LIBRARY
    return HERE if here else None


# ---- the entries of a library folder -----------------------------------------------------------


def find_entry(folder: Path, name: str, cache: dict[Path, Any] | None = None) -> PartSide | None:
    """The connector of the library entry `name` in `folder`, or None when the library has no
    such connector entry. Raises `EntryUnreadable` when its file cannot be read. `cache` keeps
    the files read in one check (file -> view, or the error). It reads only the files of
    `hds.config.library_entry_candidates`: the provenance lists the same files (roadmap R12)."""
    cache = {} if cache is None else cache
    for path in library_entry_candidates(folder, name):
        if path not in cache:
            try:
                cache[path] = load_harness(path)
            except (OSError, ValueError) as exc:  # HarnessError, MetaError
                cache[path] = EntryUnreadable(str(exc))
        view = cache[path]
        if isinstance(view, EntryUnreadable):
            raise view
        connectors, cables = list(view.harness.connectors), list(view.harness.cables)
        several = len(connectors) + len(cables) > 1
        for cid in connectors:
            if (f"{path.stem}:{cid}" if several else path.stem) == name:
                return side_of(view, cid)
    return None


# ---- the rule ------------------------------------------------------------------------------------


def _library_drift(ctx: Ctx, out: Out) -> None:
    named = {
        c.id: c.meta.library
        for c in sorted(ctx.connectors.values(), key=lambda x: natural_key(x.id))
        if c.meta.library
    }
    if not named:
        out.skip("No connector names a library entry (sidecar connectors.<c>.library)")
        return
    which = and_list(list(named))
    try:
        folder = library_folder(ctx.view.config.directory)
    except ConfigError as exc:
        out.skip(f"The connectors {which} name library entries, but {exc}")
        return
    if folder is None:
        out.skip(
            f"The connectors {which} name library entries, but there is no library folder: give "
            "folder in config/library.json"
        )
        return
    if not folder.is_dir():
        out.skip(
            f"The connectors {which} name library entries, but the library folder of "
            "config/library.json does not exist"
        )
        return
    cache: dict[Path, Any] = {}
    for cid, name in named.items():
        assert name is not None
        try:
            entry = find_entry(folder, name, cache)
        except EntryUnreadable as exc:
            out.skip(f"{cid}: the library entry {name} cannot be read: {exc}")
            continue
        if entry is None:
            out.hit(cid, f"{cid} names the library entry {name}, which the library does not have")
            continue
        mine = side_of(ctx.view, cid)
        found = differences(mine, entry)
        if not found:
            continue
        shown = found[:MAX_SHOWN]
        more = len(found) - len(shown)
        tail = f"; and {more} more" if more else ""
        side = changed_side(mine, entry, mine.meta.library_hash)
        why = SIDE_WORDS[side] if side else UNKNOWN_SIDE
        out.hit(
            cid, f"{cid} differs from its library entry {name} ({why}): {'; '.join(shown)}{tail}"
        )


LIBRARY_BASIS = (
    "It keeps a connector in step with the library entry it came from (REQ-LIB-07 and "
    "REQ-LIB-09 of 5.3). The design assessment has no requirement for it."
)

LIBRARY_RULES: tuple[Rule, ...] = (
    Rule(
        RULE_ID,
        "warning",
        "Connector differs from its library entry",
        (),
        "A connector added from the library no longer matches its library entry: the entry "
        "changed (an ICD update, for example), the connector was edited in the harness, or "
        "both. The finding says which side changed when the sidecar has library_hash.",
        "When the library changed, take the library version with 'harness-design-studio "
        "library update FILE CONNECTOR' (or Update from library in the library window). When "
        "the connector was changed here on purpose, save it to the library (Save to library "
        "under the entry name) or waive the warning with a reason; the update asks first "
        "(--force) and would undo the edit. The harness's own pin labels and pin data, where "
        "the entry gives none, are not an edit: the update keeps them.",
        _library_drift,
        basis=LIBRARY_BASIS,
    ),
)
