# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The rules of a review of a harness plan: data that the build and the other rules need and that
the harness does not give, and the colour code of the project.

  part-number-missing  a connector (not a splice) or a cable with no part number: no WireViz `pn`
                       or `mpn`, and no sidecar `part_id` (of the connector, or of each wire of
                       the cable)
  level-missing        a pin with a wire whose sidecar gives no `level` (one finding for each
                       connector, with its pins)
  wire-colour          a wire whose pin signal (at either end) matches a pattern of
                       `config/colours.json` `signal_colours` and whose WireViz colour is not in
                       the list of that pattern

Why `part-number-missing` is a rule of its own: `part-unapproved` checks the parts that the
harness names against `parts.json` and says nothing about an item that names no part;
`connector-manufacturer` compares the manufacturers of two mating halves; `wire-specification`
checks the specification of an approved wire part. None of them reports an item with no part
number, so none of them can be extended without a change of its meaning.

`colours.json` has no built-in mapping: without the file, with a placeholder file or with no
`signal_colours`, `wire-colour` is `not checked`. A pattern is an `fnmatch` pattern with case
(`*_P`, `PWR`, `PWR-RET`, `GND`), the same on Linux and Windows. When the signals of a wire match
more than one pattern, the colour must be in the list of each of them."""

from __future__ import annotations

from fnmatch import fnmatchcase
from typing import Any

from .context import Ctx, Out, Rule, and_list, pin_ref
from .report import natural_key

PART_BASIS = (
    "A part without a part number cannot be bought, checked against the list of approved parts "
    "(part-unapproved) or built as designed. The design assessment has no requirement for it."
)
LEVEL_BASIS = (
    "The rule level-conflict compares the levels at the two ends of a wire; a pin without a "
    "level is not compared. The design assessment has no requirement for it."
)
COLOUR_BASIS = (
    "It applies the project's own colour code of signals (colours.json); the design assessment "
    "has no requirement for it."
)


def has_part_number(obj: Any) -> bool:
    """True when a WireViz connector or cable has a `pn` or `mpn` that is not empty (for a cable
    of the category bundle, a list with one value that is not empty)."""
    for key in ("pn", "mpn"):
        value = getattr(obj, key, None)
        for v in value if isinstance(value, list) else [value]:
            if v is not None and str(v).strip():
                return True
    return False


def _part_number_missing(ctx: Ctx, out: Out) -> None:
    harness = ctx.view.harness
    for c in sorted(ctx.connectors.values(), key=lambda x: natural_key(x.id)):
        if c.is_splice or c.meta.part_id or has_part_number(harness.connectors[c.id]):
            continue
        out.hit(
            c.id,
            f"{c.id} has no part number: no WireViz pn or mpn, and no part_id in the sidecar",
        )
    wires: dict[str, list[str]] = {}
    for w in ctx.conductors():
        wires.setdefault(w.cable, []).append(w.wire)
    for cid in sorted(ctx.cables, key=natural_key):
        if has_part_number(harness.cables[cid]):
            continue
        own = sorted(set(wires.get(cid, [])), key=natural_key)
        without = [n for n in own if not ctx.view.meta.wire(cid, n).part_id]
        if own and not without:
            continue  # each wire names its part in the sidecar
        which = and_list([f"{cid}:{n}" for n in without])
        what = f"; the wire {which} has" if len(without) == 1 else f"; the wires {which} have"
        out.hit(
            cid,
            f"The cable {cid} has no part number: no WireViz pn or mpn{what if own else ''} no "
            "part_id in the sidecar",
        )


def _level_missing(ctx: Ctx, out: Out) -> None:
    wired: dict[str, set[str]] = {}
    for w in ctx.conductors():
        for cid, pid in ctx.wire_ends(w):
            wired.setdefault(cid, set()).add(pid)
    for cid in sorted(wired, key=natural_key):
        c = ctx.connectors[cid]
        missing = [p for p in c.pins if p in wired[cid] and not (c.pin(p).level or "").strip()]
        if not missing:
            continue
        pins = f"pin {missing[0]} has" if len(missing) == 1 else f"pins {and_list(missing)} have"
        out.hit(
            cid,
            f"{cid}: {pins} a wire but no level in the sidecar (pins.{cid}.<pin>.level)",
        )


def _wire_colour(ctx: Ctx, out: Out) -> None:
    table = ctx.need(out, "colours", "signal_colours")
    if table is None:
        return
    patterns = sorted(table)
    for w in sorted(ctx.conductors(), key=lambda x: (natural_key(x.cable), natural_key(x.wire))):
        colour = (w.colour or "").strip()
        for cid, pid in ((w.from_connector, w.from_pin), (w.to_connector, w.to_pin)):
            signal = ctx.signal((cid, pid)) if cid is not None and pid is not None else None
            if not signal:
                continue
            bad = [p for p in patterns if fnmatchcase(signal, p) and colour not in table[p]]
            if not bad:
                continue
            p = bad[0]
            allowed = and_list(list(table[p]))
            shown = colour or "without a colour"
            out.hit(
                w.id,
                f"{w.id} (signal {signal} at {pin_ref(str(cid), str(pid))}) is {shown}; "
                f"colours.json allows {allowed} for {p}",
            )
            break  # one finding for each wire


REVIEW_RULES: tuple[Rule, ...] = (
    Rule("part-number-missing", "warning", "Part numbers", (),
         "A connector or cable without a part number cannot be bought or checked against the "
         "approved parts, and the build sheet cannot name it.",
         "Enter the part number: pn or mpn of the connector or cable in the .yml, or part_id "
         "in the sidecar (of the connector, or of each wire of the cable).",
         _part_number_missing, basis=PART_BASIS),
    Rule("level-missing", "warning", "Signal levels of wired pins", (),
         "A pin with a wire and no level is left out of the check of levels, so a wire between "
         "two levels that must stay apart is not found.",
         "Enter the level of the pin in the sidecar (pins.<connector>.<pin>.level), for example "
         "from the ICD of the device.", _level_missing, basis=LEVEL_BASIS),
    Rule("wire-colour", "warning", "Wire colours of signals", (),
         "A wire in a colour that the colour code of the project does not give for its signal "
         "can be connected or tested in the wrong place.",
         "Give the wire a colour that colours.json allows for its signal, or correct the "
         "pattern in colours.json.", _wire_colour, basis=COLOUR_BASIS),
)  # fmt: skip
