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
  part-unused          a connector or cable of the .yml that no connection set uses: WireViz
                       leaves it out of the drawing and the BOM, and no rule checks it
  length-missing       a cable with no length, or a length of 0 or less: the BOM orders 0 m;
                       for a length without a unit that the tool import did not write
                       (sidecar `imported.bare_lengths`), the finding names it (HF3-05)
  gauge-unit-missing   a cable whose gauge in the .yml has no unit (`gauge: 24`): WireViz reads
                       it as mm², also when AWG is meant
  wireviz-warning      a warning of WireViz on the harness, in its own words: a `gauge_unit` or
                       `length_unit` that it ignores, a colour code that it does not know and
                       draws in its default colour

The last three read the YAML of the harness only for what WireViz drops (a declared part that no
connection uses, the gauge as written); every other value is WireViz's.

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

import re
from fnmatch import fnmatchcase
from typing import Any

from hds.pin_rows import natural_key

from .context import Ctx, Out, Rule, and_list, pin_ref

PART_BASIS = (
    "A part without a part number cannot be bought, checked against the list of approved parts "
    "(part-unapproved) or built as designed. The design assessment has no requirement for it."
)
LEVEL_BASIS = (
    "The rule level-conflict compares the levels at the two ends of a wire; a pin without a "
    "level is not compared. The design assessment has no requirement for it."
)
REVIEW_PRACTICE = (
    "Good practice of harness design: the BOM, the cut list and the other rules need it. The "
    "design assessment has no requirement for it."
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


# ---- the YAML as written ---------------------------------------------------------------------


def declared(ctx: Ctx, section: str) -> dict[str, dict[str, Any]]:
    """The connectors or cables of the YAML (`section`) as written, by name."""
    raw = ctx.view.yaml_data.get(section)
    if not isinstance(raw, dict):
        return {}
    return {str(k): (v if isinstance(v, dict) else {}) for k, v in raw.items()}


def connection_names(ctx: Ctx) -> list[str]:
    """The designators that the connection sets of the YAML name, as written (`J1`, `W1`,
    `X.J5`, `X.`), in order: the keys of the entries and the plain names of a list."""
    found: list[str] = []

    def walk(x: object) -> None:
        if isinstance(x, str):
            found.append(x)
        elif isinstance(x, dict):
            found.extend(str(k) for k in x)
        elif isinstance(x, list):
            for item in x:
                walk(item)

    walk(ctx.view.yaml_data.get("connections"))
    return found


def template_of(ctx: Ctx, section: str, name: str) -> dict[str, Any] | None:
    """The YAML of the connector or cable `name` of the WireViz harness: its own entry, or the
    entry of the template it was made from (`T.name`, or `T.` for the name `__T_<n>` that
    WireViz makes up). None when neither is found."""
    entries = declared(ctx, section)
    if name in entries:
        return entries[name]
    sep = ctx.view.harness.options.template_separator
    m = re.fullmatch(r"__(.+)_\d+", name)
    if m and m.group(1) in entries:
        return entries[m.group(1)]
    for n in connection_names(ctx):
        template, s, designator = n.partition(sep)
        if s and designator == name and template in entries:
            return entries[template]
    return None


# ---- part-unused -------------------------------------------------------------------------------


def _part_unused(ctx: Ctx, out: Out) -> None:
    sep = ctx.view.harness.options.template_separator
    templates = {n.partition(sep)[0] for n in connection_names(ctx) if sep in n}
    used = {
        "connectors": set(ctx.view.harness.connectors),
        "cables": set(ctx.view.harness.cables),
    }
    words = {"connectors": "Connector", "cables": "Cable"}
    for section in ("connectors", "cables"):
        for name in sorted(declared(ctx, section), key=natural_key):
            if name in used[section] or name in templates:
                continue
            out.hit(
                name,
                f"{words[section]} {name} is in the .yml but in no connection set: WireViz "
                "leaves it out of the drawing and the BOM, and no rule checks it",
            )


# ---- length-missing ----------------------------------------------------------------------------


def _length_missing(ctx: Ctx, out: Out) -> None:
    for c in sorted(ctx.cables.values(), key=lambda c: natural_key(c.id)):
        if c.length > 0:
            continue
        raw = template_of(ctx, "cables", c.id)
        bare = ctx.view.meta.imported.bare_lengths.get(c.id)
        if raw is not None and raw.get("length") is None and bare is not None:
            out.hit(
                c.id,
                f"Cable {c.id} has no length: the import found the length {bare} with no unit "
                f"and did not write it (WireViz would read it in metres). Type it with its "
                f"unit, {bare} m or {bare} mm as the drawing of the tool says; until then the "
                "BOM orders 0 m of it and the cut list has no length to cut",
            )
            continue
        if raw is not None and raw.get("length") is None:
            what = "has no length"
        else:
            what = f"has the length {c.length:g} {c.length_unit or ''}".rstrip()
        out.hit(
            c.id,
            f"Cable {c.id} {what}: the BOM orders {c.length:g} {c.length_unit or 'm'} of it and "
            "the cut list has no length to cut",
        )


# ---- gauge-unit-missing ------------------------------------------------------------------------


def bare_gauge(raw: dict[str, Any]) -> str | None:
    """The gauge of a cable's YAML when it is a plain number with no `gauge_unit` (`gauge: 24`),
    as written; else None. (WireViz refuses a text gauge without a unit.)"""
    g = raw.get("gauge")
    if raw.get("gauge_unit") is not None or isinstance(g, bool) or not isinstance(g, (int, float)):
        return None
    return f"{g:g}"


def _gauge_unit_missing(ctx: Ctx, out: Out) -> None:
    unknown: list[str] = []
    for c in sorted(ctx.cables.values(), key=lambda c: natural_key(c.id)):
        if c.gauge is None:
            continue
        raw = template_of(ctx, "cables", c.id)
        if raw is None:
            unknown.append(c.id)
            continue
        g = bare_gauge(raw)
        if g is not None:
            out.hit(
                c.id,
                f"Cable {c.id} gives the gauge {g} with no unit: WireViz reads it as {g} mm². "
                f"Write {g} AWG or {g} mm2, whichever is meant",
            )
    if unknown:
        out.skip(
            f"The unit of the gauge was not looked up for {and_list(unknown)}: the cable is not "
            "in the cables of the .yml"
        )


# ---- wireviz-warning -----------------------------------------------------------------------------
_NAMED = re.compile(r"^(?:Cable|Connector) (\S+) ")
_COLOUR = re.compile(r"^Unknown color name: (\S+)")


def _wireviz_warning(ctx: Ctx, out: Out) -> None:
    view = ctx.view
    for text in view.wireviz_warnings:
        named = _NAMED.match(text)
        colour = _COLOUR.match(text)
        if named and (named[1] in view.harness.cables or named[1] in view.harness.connectors):
            target = named[1]
        elif colour:
            target = f"colour {colour[1]}"
        else:
            target = view.name
        out.hit(target, f"WireViz: {text}")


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
    Rule("part-unused", "warning", "Declared but unused parts", (),
         "A connector or cable that no connection set uses is not in the drawing, the BOM or "
         "the plan, so it is neither ordered, labelled nor checked.",
         "Wire the connector or cable in a connection set, or remove it from the .yml; waive "
         "the warning with a reason for a part that stays unwired by design.", _part_unused,
         basis=REVIEW_PRACTICE),
    Rule("length-missing", "warning", "Cable length", (),
         "A cable with no length, or a length of 0 or less, is ordered as 0 m and has no cut "
         "length.",
         "Give the cable a length above 0 (WireViz length and length_unit).", _length_missing,
         basis=REVIEW_PRACTICE),
    Rule("gauge-unit-missing", "warning", "Unit of the gauge", (),
         "WireViz reads a gauge without a unit as mm², so 24 meant as 24 AWG becomes 24 mm² in "
         "the BOM and the cut list.",
         "Write the unit with the gauge: 24 AWG or 0.5 mm2.", _gauge_unit_missing,
         basis=REVIEW_PRACTICE),
    Rule("wireviz-warning", "warning", "Warnings of WireViz", (),
         "WireViz goes on after a warning: it ignores a unit that contradicts the value and "
         "draws an unknown colour code in its default colour, so the drawing, the BOM and the "
         "plan show something else than the .yml says.",
         "Correct the .yml as the warning says: one unit for the gauge or the length, and the "
         "WireViz colour codes (for example RD, GNYE).", _wireviz_warning,
         basis=REVIEW_PRACTICE),
)  # fmt: skip
