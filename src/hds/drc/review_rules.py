# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The rules of a review of a harness plan: data that the build and the other rules need and that
the harness does not give, and the colour code of the project.

  part-number-missing  a connector (not a splice) or a cable with no part number: no WireViz `pn`
                       or `mpn`, and no sidecar `part_id` (of the connector, or of each wire of
                       the cable)
  part-generic         a connector, cable or wire whose part is a generic part of the reviewed
                       `parts.json` (R98: a default of the materials list): its sidecar
                       `part_id`, its WireViz `pn` (a part ID) or `mpn` (a part number) names it
                       (one finding for each connector and cable; the wires of a cable in one);
                       the actual part is still to be chosen (R99). A release blocker only when
                       `plan.json` `release_blockers` lists it. The report groups its findings
                       by the generic part (R104 TPL-06)
  level-missing        a pin with a wire whose sidecar gives no `level` (one finding for each
                       connector, with its pins)
  wire-colour          a wire whose pin signal (at either end) matches a pattern of
                       `config/colours.json` `signal_colours` and whose WireViz colour is not in
                       the list of that pattern (a wire on a pin of a pigtail connector is
                       left to pigtail-colour: its factory lead has the colour of the code)
  pigtail-colour       a wire on a pin of a connector with a pigtail colour code (sidecar
                       `pigtail`, roadmap R94) whose colour is not the colour of that pin in the
                       code (`config/types.json` `colour_codes`); a wire between two pigtail
                         pins whose codes ask for two colours is one finding that names both. The
                         report groups its findings by the pigtail connector (R104 TPL-06). An
                         end on a connector whose leads are spliced to the harness wires (sidecar
                         `pigtail_splice: true`, R104 TPL-04) is not compared: the plan prints its
                         lead colour, the wire colour is free (wire-colour checks it); a
                         `pigtail_splice` without a pigtail code is a finding
  plan-ends            the near and the far end of the harness (`hds.harness_sides`: the 5.3
                         harness sheet of the plan and the connection overview) cannot be told
                         from the wiring: an odd ring of connectors on splices, a connector both on
                         an input and an output of a joint, or a sidecar `plan_side` that the
                         wiring contradicts (one finding per joint, splice or wire); a place whose
                         connectors all have a `plan_side` is decided by the person
  part-unused          a connector or cable of the .yml that no connection set uses: WireViz
                       leaves it out of the drawing and the BOM, and no rule checks it
  length-missing       a cable with no length, or a length of 0 or less: the BOM orders 0 m
  gauge-unit-missing   a cable whose gauge in the .yml has no unit (`gauge: 24`): WireViz reads
                       it as mm², also when AWG is meant
  yaml-reads-as        a word of the .yml or of the sidecar, written without quotes where a name is
                       meant, that YAML reads as something else (roadmap R167, `hds.yaml_words`):
                       a pin label `NO` is false, a pin `010` is the pin 8, `1:20` is 80. One
                       finding for each word, with its line and column; the target is the
                       connector or cable of the place, else the file
  wireviz-warning      a warning of WireViz on the harness, in its own words: a `gauge_unit` or
                       `length_unit` that it ignores, a colour code that it does not know and
                       draws in its default colour
  text-not-drawable    a text of a connector or cable of the .yml (its name, type, manufacturer,
                       part numbers, notes, pins, pin labels, wire labels, accessories) with an
                       `&`, `<` or `>` that Graphviz reads as markup (`Smith & Sons`, `D-sub <9>`):
                       neither upstream WireViz nor HDS can draw the harness (E2E-H-04,
                       `hds.drawn_texts`). One finding for each text, naming the field

`part-unused`, `gauge-unit-missing`, `yaml-reads-as` and `text-not-drawable` read the YAML of the
harness only for what WireViz drops (a declared part that no connection uses, the gauge as written,
a word written without quotes) or draws as it is (a text with `&`); every other value is
WireViz's.

Why `part-number-missing` is a rule of its own: `part-unapproved` checks the parts that the
harness names against `parts.json` and says nothing about an item that names no part;
`connector-manufacturer` compares the manufacturers of two mating halves; `wire-specification`
checks the specification of an approved wire part. None of them reports an item with no part
number, so none of them can be extended without a change of its meaning.

`colours.json` has no built-in mapping: without the file, with a placeholder file or with no
`signal_colours`, `wire-colour` is `not checked`. A pattern is an `fnmatch` pattern with case
(`*_P`, `PWR`, `PWR-RET`, `GND`), the same on Linux and Windows. When the signals of a wire match
more than one pattern, the colour must be in the list of each of them.

`pigtail-colour` reads the place of a pin in the code from its name read as a whole number (pin
`7` takes colour 7, `hds.pigtail.pin_number`); a pin whose name is no whole number, or whose
number the code does not reach, is listed as not checked. A connector that names a code which the
project does not have is a finding of its own (a typing mistake shows)."""

from __future__ import annotations

import re
from fnmatch import fnmatchcase
from typing import Any

from hds.config import reviewed_parts
from hds.drawn_texts import text_problems
from hds.drc.parts import generic_numbers
from hds.harness_sides import harness_sides
from hds.pigtail import colour_words, pin_number
from hds.pin_rows import natural_key

from .context import Ctx, Out, Rule, and_list, pin_ref

PART_BASIS = (
    "A part without a part number cannot be bought, checked against the list of approved parts "
    "(part-unapproved) or built as designed. The design assessment has no requirement for it."
)
GENERIC_BASIS = (
    "A generic part (a default of the team's materials list) stands in for a part that is not "
    "chosen yet: it cannot be ordered as such. The design assessment has no requirement for it."
)
LEVEL_BASIS = (
    "The rule level-conflict compares the levels at the two ends of a wire; a pin without a "
    "level is not compared. The design assessment has no requirement for it."
)
PLAN_ENDS_BASIS = (
    "The harness sheet of the team template is read row by row from the near end to the far end: "
    "a wrong split names wrong far connectors. The design assessment has no requirement for it."
)
REVIEW_PRACTICE = (
    "Good practice of harness design: the BOM, the cut list and the other rules need it. The "
    "design assessment has no requirement for it."
)
PIGTAIL_BASIS = (
    "It applies the pigtail colour code of the connector (sidecar pigtail, config/types.json "
    "colour_codes, such as MIL-STD-681): the bench matches a factory lead by its colour. The "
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


def _generic_in(value: object, ids: set[str], numbers: set[str]) -> list[str]:
    """The generic part IDs and part numbers in a WireViz `pn` or `mpn` (a text, or a list of
    one per wire of a bundle)."""
    values = value if isinstance(value, list) else [value]
    return [str(v) for v in values if str(v) in ids or str(v) in numbers]


def _part_generic(ctx: Ctx, out: Out) -> None:
    if ctx.parts(out) is None:  # no reviewed parts.json: says why
        return
    ids, numbers = generic_numbers(reviewed_parts(ctx.view.config))
    if not ids:
        return
    yaml = ctx.view.yaml_data
    for c in sorted(ctx.connectors.values(), key=lambda x: natural_key(x.id)):
        raw = (yaml.get("connectors") or {}).get(c.id) or {}
        found = [c.meta.part_id] if c.meta.part_id in ids else []
        found += _generic_in(raw.get("pn"), ids, numbers) + _generic_in(
            raw.get("mpn"), ids, numbers
        )
        if found:
            named = list(dict.fromkeys(found))
            out.hit(
                c.id,
                f"{c.id} has the generic part {and_list(named)}: choose the actual part",
                group=", ".join(named),
            )
    wires: dict[str, list[str]] = {}
    wire_parts: dict[str, list[str]] = {}
    for w in ctx.conductors():
        if w.meta.part_id in ids:
            wires.setdefault(w.cable, []).append(f"{w.cable}:{w.wire} ({w.meta.part_id})")
            wire_parts.setdefault(w.cable, []).append(str(w.meta.part_id))
    for cid in sorted(set(ctx.cables) | set(wires), key=natural_key):
        raw = (yaml.get("cables") or {}).get(cid) or {}
        found = _generic_in(raw.get("pn"), ids, numbers) + _generic_in(raw.get("mpn"), ids, numbers)
        parts = []
        if found:
            parts.append(
                f"the cable {cid} has the generic part {and_list(list(dict.fromkeys(found)))}"
            )
        if wires.get(cid):
            parts.append(f"the wires {and_list(wires[cid])} have a generic part")
        if parts:
            text = "; ".join(parts)
            group = ", ".join(dict.fromkeys(found + wire_parts.get(cid, [])))
            out.hit(cid, f"{text[0].upper()}{text[1:]}: choose the actual part", group=group)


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


def _pigtail_end(ctx: Ctx, cid: str | None, pid: str | None) -> str | None:
    """The colour that the pigtail code of connector `cid` gives the wire on its pin `pid` (None:
    none, also when its leads are spliced to the harness wire: that wire colour is free)."""
    c = ctx.connectors.get(cid or "")
    if c is None or pid is None or not c.meta.pigtail or c.meta.pigtail_splice:
        return None
    code = ctx.view.config.types.colour_code(c.meta.pigtail)
    n = pin_number(pid)
    return code.colour(n) if code is not None and n is not None else None


def _wire_colour(ctx: Ctx, out: Out) -> None:
    table = ctx.need(out, "colours", "signal_colours")
    if table is None:
        return
    patterns = sorted(table)
    for w in sorted(ctx.conductors(), key=lambda x: (natural_key(x.cable), natural_key(x.wire))):
        ends = ((w.from_connector, w.from_pin), (w.to_connector, w.to_pin))
        if any(_pigtail_end(ctx, cid, pid) is not None for cid, pid in ends):
            continue  # a factory pigtail lead: pigtail-colour checks it (R94)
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


# ---- pigtail-colour (R94) ---------------------------------------------------------------------


def _pigtail_colour(ctx: Ctx, out: Out) -> None:
    types = ctx.view.config.types
    pigtails: dict[str, str] = {
        c.id: str(c.meta.pigtail)
        for c in sorted(ctx.connectors.values(), key=lambda x: natural_key(x.id))
        if c.meta.pigtail
    }
    spliced = {c.id for c in ctx.connectors.values() if c.meta.pigtail_splice}
    for cid in sorted(spliced - set(pigtails), key=natural_key):
        out.hit(
            cid,
            f"{cid}: pigtail_splice is set but the connector has no pigtail colour code "
            "(sidecar pigtail): the plan cannot print the colours of its leads",
            group=cid,
        )
    for cid, name in pigtails.items():
        if types.colour_code(name) is None:
            out.hit(
                cid,
                f"{cid}: the pigtail colour code {name} is not a code of the project "
                f"(config/types.json colour_codes: {and_list(list(types.colour_code_keys()))}); "
                "its wires are not checked",
                group=cid,
            )
    for w in sorted(ctx.conductors(), key=lambda x: (natural_key(x.cable), natural_key(x.wire))):
        wanted: list[tuple[str, str, str, str]] = []  # (connector, pin, code, colour)
        for end, pin in ((w.from_connector, w.from_pin), (w.to_connector, w.to_pin)):
            got = pigtails.get(end or "")
            code = types.colour_code(got)
            if end is None or pin is None or got is None or code is None:
                continue
            cid, pid, name = end, pin, got
            n = pin_number(pid)
            colour = code.colour(n) if n is not None else None
            if colour is None:
                why = (
                    "its name is not a whole number"
                    if n is None
                    else f"the code gives pins 1 to {len(code.colours)} only"
                )
                if cid in spliced:
                    out.skip(
                        f"The colour of the lead on {pin_ref(cid, pid)} is not in the pigtail "
                        f"colour code {name} ({why}): the plan reads to fill in for it"
                    )
                else:
                    out.skip(
                        f"The colour of the wire on {pin_ref(cid, pid)} was not checked against "
                        f"the pigtail colour code {name}: {why}"
                    )
                continue
            if cid in spliced:
                continue  # spliced to the harness wire: the plan prints the lead colour
            wanted.append((cid, pid, name, colour))
        if not wanted:
            continue
        found = (w.colour or "").strip().upper()
        shown = found or "without a colour"
        if len({x[3] for x in wanted}) > 1:
            (a, p, na, ca), (b, q, nb, cb) = wanted[0], wanted[1]
            out.hit(
                w.id,
                f"{w.id} joins {pin_ref(a, p)} (pigtail colour code {na}: {ca}) and "
                f"{pin_ref(b, q)} (pigtail colour code {nb}: {cb}): the two codes ask for "
                f"different colours; the wire is {shown}",
                group=a,
            )
            continue
        cid, pid, name, colour = wanted[0]
        if found != colour:
            out.hit(
                w.id,
                f"{w.id} on {pin_ref(cid, pid)} is {shown}; the pigtail colour code {name} gives "
                f"pin {pid} the colour {colour} ({colour_words(colour)})",
                group=cid,
            )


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
    entries, made = ctx.cached(("templates", section), lambda: _templates(ctx, section))
    if name in entries:
        return entries[name]
    m = re.fullmatch(r"__(.+)_\d+", name)
    if m and m.group(1) in entries:
        return entries[m.group(1)]
    return made.get(name)


def _templates(
    ctx: Ctx, section: str
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """The entries of `section` as written, and the designator -> the entry of its template for
    each `T.designator` of the connection sets (the first one when a designator is made twice).
    Read once per check: a rule asks for each of 2,000 cables (R119)."""
    entries = declared(ctx, section)
    sep = ctx.view.harness.options.template_separator
    made: dict[str, dict[str, Any]] = {}
    for n in connection_names(ctx):
        template, s, designator = n.partition(sep)
        if s and template in entries:
            made.setdefault(designator, entries[template])
    return entries, made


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


# ---- plan-ends ----------------------------------------------------------------------------------


def _plan_ends(ctx: Ctx, out: Out) -> None:
    for c in harness_sides(ctx.view).conflicts:
        cons = and_list(list(c.connectors)) if c.connectors else "no connector"
        out.hit(
            c.place,
            f"The near and the far end of the harness plan cannot be told at {c.place} "
            f"({cons}): the wiring puts connectors that must be on opposite ends on one end. "
            f"Set Plan side (near or far) of {and_list(list(c.open or c.connectors))}",
        )


# ---- length-missing ----------------------------------------------------------------------------


def _length_missing(ctx: Ctx, out: Out) -> None:
    for c in sorted(ctx.cables.values(), key=lambda c: natural_key(c.id)):
        if c.length > 0:
            continue
        raw = template_of(ctx, "cables", c.id)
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


# ---- yaml-reads-as -------------------------------------------------------------------------------
def _yaml_reads_as(ctx: Ctx, out: Out) -> None:
    """One finding for each word of the files of the harness that YAML reads as something else
    (`HarnessView.yaml_words`). A harness held in memory (no file) has none."""
    view = ctx.view
    items = {*view.harness.cables, *view.harness.connectors}
    for word in view.yaml_words:
        words = word.place.split(" ")
        owner = words[0].split(".")
        if words[0].startswith("connections[") and len(words) > 1:
            name = words[1]  # connections[0] X2
        elif len(owner) > 1 and owner[0] in ("connectors", "pins", "wires", "accessories"):
            name = owner[1]  # pins.X1
        else:
            name = owner[0]  # X1 pinlabels
        out.hit(name if name in items else word.file, word.text)


# ---- wireviz-warning -----------------------------------------------------------------------------
_NAMED = re.compile(r"^(?:Cable|Connector) (\S+) ")
_COLOUR = re.compile(r"^Unknown color name: (\S+)")
_UNUSED = re.compile(r"^The following components are not referenced in any connection set: (.+)$")


def _wireviz_warning(ctx: Ctx, out: Out) -> None:
    """One finding for each warning of WireViz, in its own words. The target is the cable or
    connector that the warning names, `colour <code>` for an unknown colour code, else (a
    warning that names several templates or none) the harness."""
    view = ctx.view
    items = {*view.harness.cables, *view.harness.connectors}
    for text in view.wireviz_warnings:
        named = _NAMED.match(text)
        colour = _COLOUR.match(text)
        unused = _UNUSED.match(text)
        names = [n.strip() for n in unused[1].split(",")] if unused else []
        if named and named[1] in items:
            target = named[1]
        elif colour:
            target = f"colour {colour[1]}"
        elif len(names) == 1:  # a template of the .yml that no connection set uses
            target = names[0]
        else:
            target = view.name
        out.hit(target, f"WireViz: {text}")


# ---- text-not-drawable ---------------------------------------------------------------------------
def _text_not_drawable(ctx: Ctx, out: Out) -> None:
    """One finding for each text of a connector or cable of the .yml as written that Graphviz
    cannot draw (`hds.drawn_texts`); the target is the connector or cable."""
    for problem in text_problems(ctx.view.yaml_data):
        out.hit(problem.item, problem.message())


REVIEW_RULES: tuple[Rule, ...] = (
    Rule("part-number-missing", "warning", "Part numbers", (),
         "A connector or cable without a part number cannot be bought or checked against the "
         "approved parts, and the build sheet cannot name it.",
         "Enter the part number: pn or mpn of the connector or cable in the .yml, or part_id "
         "in the sidecar (of the connector, or of each wire of the cable).",
         _part_number_missing, basis=PART_BASIS),
    Rule("part-generic", "warning", "Generic parts", (),
         "A generic part of the materials list stands in for a part that is not chosen yet: the "
         "harness cannot be ordered or built with it.",
         "Choose the actual part: Design > Parts of the project… (Replace…) or parts replace "
         "OLD NEW --project DIR replaces it in every harness; waive the warning with a reason "
         "while the buy is open.", _part_generic, basis=GENERIC_BASIS),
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
    Rule("pigtail-colour", "warning", "Pigtail lead colours", (),
         "The bench finds a lead of a factory pigtail by its colour, not by its pin number: a "
         "wire drawn in another colour than the code of the pigtail gives it makes them cut or "
         "solder the wrong lead.",
         "Give the wire the colour of its pin in the pigtail colour code (Apply pigtail colours "
         "on the connector in the Workbench), or correct the code or the pigtail of the "
         "connector in the sidecar. When the bench splices the factory leads to the harness "
         "wires, tick Pigtail leads spliced (pigtail_splice) on the connector: the plan then "
         "prints the lead colours and the wire colour is free.", _pigtail_colour,
         basis=PIGTAIL_BASIS),
    Rule("plan-ends", "warning", "Near and far ends of the plan", (),
         "The harness sheet of the plan and the connection overview put each connector on the "
         "near or the far end; when the wiring does not tell them, a near row names a wrong far "
         "connector and the real ends land among the further wires.",
         "Set Plan side (near or far) of the connectors that the finding names, in the "
         "Inspector (sidecar plan_side), or correct the wiring (connectors on the IN pins of a "
         "solder joint are near, on its OUT pins far).", _plan_ends, basis=PLAN_ENDS_BASIS),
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
    Rule("yaml-reads-as", "warning", "Words that YAML reads as something else", (),
         "YAML reads some words and numbers written without quotes as something else: a pin "
         "label NO (normally open) is false and gone, ON is true (the pin 1), the pin 010 is "
         "the pin 8. The drawing, the plan and the rules then show another pin or no label.",
         "Write the word in quotes ('NO', '010'), or the number as meant (10). The Workbench "
         "offers Quote them when it opens such a file.", _yaml_reads_as,
         basis=REVIEW_PRACTICE),
    Rule("wireviz-warning", "warning", "Warnings of WireViz", (),
         "WireViz goes on after a warning: it ignores a unit that contradicts the value and "
         "draws an unknown colour code in its default colour, so the drawing, the BOM and the "
         "plan show something else than the .yml says.",
         "Correct the .yml as the warning says: one unit for the gauge or the length, the "
         "WireViz colour codes (for example RD, GNYE), and a connection set for each connector "
         "and cable of the .yml (or remove the one that no connection set uses).",
         _wireviz_warning,
         basis=REVIEW_PRACTICE),
    Rule("text-not-drawable", "error", "Texts that WireViz cannot draw", (),
         "WireViz puts the texts of connectors and cables into the drawing as Graphviz markup: "
         "an &, < or > there (Smith & Sons, D-sub <9>) stops the drawing, so neither upstream "
         "WireViz nor the Preview and Export can make the SVG, PNG or HTML of the harness.",
         "Change the text that the finding names: write and for &, and words or brackets for < "
         "and > (Smith and Sons, D-sub (9)). A link <a href=...>text</a>, the Graphviz text "
         "tags <b>, <i>, <br/> and a character reference such as &amp; still draw.",
         _text_not_drawable, basis=REVIEW_PRACTICE),
)  # fmt: skip
