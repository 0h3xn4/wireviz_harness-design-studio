# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The rules on the build data of the sidecar: where lengths are measured to, where each shield
end lands, and the record of a person's check of a connector against its ICD.

  depth-missing            a connector whose lengths are measured to its face (`length_to: face`)
                           but whose sidecar gives no `depth_mm` (a depth is never guessed)
  termination-unknown      a pin termination that the project does not know (the shipped
                           `crimp` and `solder`, and those of `config/types.json`): a typing
                           mistake, or a termination that was renamed
  shield-place-not-stated  a shield end of kind `pigtail` with no `shield_pin_a` / `shield_pin_b`
  shield-pin-missing       a shield pin that the connector at that end does not have
  shield-pin-wired         a shield pin on which a wire ends as well
  connector-check-stale    a check record (`checked_by`, `checked_on`, `checked_sha256`) that is
                           not complete, or whose hash no longer matches the connector

A shield end is named `<cable>:s/a` (the end at the From connectors of the cable) or
`<cable>:s/b` (the To end). The wires of a cable must agree on the shield ends and pins.

What the check hash covers (`connector_hash`): the interface of the connector as an ICD states
it. That is, from the .yml: the type, the subtype and each pin with its pin label, in order; from
the sidecar: the record of each pin (direction, level, current, role, termination, contact part,
function) and the connector fields icd_doc, icd_version, part_id, mates_device, mates_connector
and rows, and mates_harness when it is given (so the hash of a connector without it is the same
as before 6.18). The name of the connector, its wires, its place on the canvas, the build data
(depth, length_to, manufacturer, mating cycles, ICD link) and the check record itself are not in
it."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from hds.adapter import ConnectorView, HarnessView
from hds.pin_rows import natural_key

from .context import Ctx, Out, Rule, and_list, pin_ref
from .rules import shield_ends

ENDS = ("a", "b")

# The connector fields of the sidecar that the check hash covers.
HASHED_FIELDS = ("icd_doc", "icd_version", "part_id", "mates_device", "mates_connector", "rows")
CHECK_FIELDS = ("checked_by", "checked_on", "checked_sha256")


def connector_record(c: ConnectorView) -> dict[str, Any]:
    """What the check hash of a connector covers (see the module text), as plain data."""
    m = c.meta.to_dict()
    return {
        "type": c.type,
        "subtype": c.subtype,
        "pins": [[p, c.signals.get(p, "")] for p in c.pins],
        "pin_data": {p: d for p in c.pins if (d := c.pin(p).to_dict())},
        **{k: m.get(k) for k in HASHED_FIELDS},
        **({"mates_harness": m["mates_harness"]} if m.get("mates_harness") else {}),
    }


def connector_hash(view: HarnessView, cid: str) -> str:
    """The SHA-256 (64 hexadecimal characters) of what a check of connector `cid` covers: the
    record of `connector_record` as compact JSON with sorted keys, in UTF-8. A person records it
    in `connectors.<cid>.checked_sha256`. Raises KeyError for a connector that is not there."""
    c = view.connector(cid)
    if c is None:
        raise KeyError(cid)
    text = json.dumps(
        connector_record(c), sort_keys=True, ensure_ascii=False, separators=(",", ":")
    )
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ---- termination-unknown ------------------------------------------------------------------------


def _termination_unknown(ctx: Ctx, out: Out) -> None:
    types = ctx.view.config.types
    known = types.termination_keys()
    for c in sorted(ctx.connectors.values(), key=lambda x: natural_key(x.id)):
        unknown: dict[str, list[str]] = {}
        for p in c.pins:
            t = c.pin(p).termination
            if t and t not in known:
                unknown.setdefault(t, []).append(str(p))
        for t, pins in unknown.items():
            target = pin_ref(c.id, pins[0]) if len(pins) == 1 else c.id
            out.hit(
                target,
                f"{'Pin' if len(pins) == 1 else 'Pins'} {and_list(pins)} of {c.id} "
                f"{'has' if len(pins) == 1 else 'have'} the termination {t}, which the project "
                f"does not know (its terminations are {and_list(list(known))})",
            )


# ---- depth-missing -------------------------------------------------------------------------------


def _depth_missing(ctx: Ctx, out: Out) -> None:
    wired = {cid for cid, _pin in ctx.used_pins()}
    unknown: list[str] = []
    for c in sorted(ctx.connectors.values(), key=lambda x: natural_key(x.id)):
        if c.is_splice:
            continue
        m = c.meta
        if m.length_to == "face" and m.depth_mm is None:
            out.hit(
                c.id,
                f"The lengths at {c.id} are measured to the face of the connector (length_to: "
                "face), but the sidecar gives no depth_mm: the length of the wire inside the "
                "connector is not known",
            )
        elif m.length_to is None and c.id in wired:
            unknown.append(c.id)
    if unknown:
        out.skip(
            f"The sidecar does not say where the lengths at {and_list(unknown)} are measured to "
            "(connectors.<connector>.length_to), so a missing depth was not looked for"
        )


# ---- shield ends ---------------------------------------------------------------------------------


def _end_connectors(ctx: Ctx, cable: str, end: str) -> list[str]:
    """The connectors at end `a` (From) or `b` (To) of a cable, splices left out."""
    found = set()
    for w in ctx.wires:
        if w.cable != cable:
            continue
        cid = w.from_connector if end == "a" else w.to_connector
        c = ctx.connectors.get(cid or "")
        if c is not None and not c.is_splice:
            found.add(c.id)
    return sorted(found, key=natural_key)


def _shield_pin(ctx: Ctx, cable: str, end: str) -> tuple[str | None, str]:
    """The pin that the sidecar gives for a shield end, and a problem ("" for none)."""
    metas = list(ctx.view.meta.wires.get(cable, {}).values())
    pins = {p for m in metas if (p := getattr(m, f"shield_pin_{end}"))}
    if len(pins) > 1:
        return None, f"the wires of {cable} state different shield pins at end {end}"
    return next(iter(pins), None), ""


def _shield_place(ctx: Ctx, out: Out, judge: Any) -> None:
    """Run `judge(cable, end, kind, pin, connector)` for each end of each shielded cable whose
    shield ends and pins the sidecar states without a conflict; say what was not checked."""
    for cable in ctx.shielded_cables():
        a, b, problem = shield_ends(ctx, cable)
        if problem:
            out.skip(f"Shield of {cable} not checked: {problem}")
            continue
        for end, kind in zip(ENDS, (a, b), strict=True):
            pin, problem = _shield_pin(ctx, cable, end)
            if problem:
                out.skip(f"Shield of {cable} not checked: {problem}")
                continue
            here = _end_connectors(ctx, cable, end)
            if pin is not None and len(here) != 1:
                where = f"at {and_list(here)}" if here else "at no connector"
                out.skip(
                    f"The shield pin of {cable} at end {end} was not checked: the end is {where}"
                )
                continue
            judge(cable, end, kind, pin, here[0] if here else None)


def _place_not_stated(ctx: Ctx, out: Out) -> None:
    def judge(cable: str, end: str, kind: str | None, pin: str | None, cid: str | None) -> None:
        if kind == "pigtail" and pin is None:
            at = f" at {cid}" if cid else ""
            out.hit(
                f"{cable}:s/{end}",
                f"The shield of {cable} ends in a pigtail at end {end}{at}, but the sidecar does "
                f"not say on which pin it lands (shield_pin_{end})",
            )

    _shield_place(ctx, out, judge)


def _pin_missing(ctx: Ctx, out: Out) -> None:
    def judge(cable: str, end: str, kind: str | None, pin: str | None, cid: str | None) -> None:
        if pin is None or cid is None or pin in ctx.connectors[cid].pins:
            return
        out.hit(
            f"{cable}:s/{end}",
            f"The shield of {cable} lands at end {end} on pin {pin} of {cid} (shield_pin_{end}), "
            f"but {cid} has no pin {pin}",
        )

    _shield_place(ctx, out, judge)


def _pin_wired(ctx: Ctx, out: Out) -> None:
    def judge(cable: str, end: str, kind: str | None, pin: str | None, cid: str | None) -> None:
        if pin is None or cid is None or pin not in ctx.connectors[cid].pins:
            return
        node = (cid, pin)
        wired = sorted(
            {w.id for w in ctx.conductors() if node in ctx.wire_ends(w)}, key=natural_key
        )
        if wired:
            what = (
                f"the wire {wired[0]} ends"
                if len(wired) == 1
                else f"the wires {and_list(wired)} end"
            )
            out.hit(
                f"{cable}:s/{end}",
                f"The shield of {cable} lands at end {end} on pin {pin_ref(cid, pin)}, where "
                f"{what} as well",
            )

    _shield_place(ctx, out, judge)


# ---- connector-check-stale -----------------------------------------------------------------------


def _check_stale(ctx: Ctx, out: Out) -> None:
    checked = [
        c
        for c in sorted(ctx.connectors.values(), key=lambda x: natural_key(x.id))
        if any(getattr(c.meta, k) for k in CHECK_FIELDS)
    ]
    if not checked:
        out.skip(
            "No connector records a check against its ICD (sidecar checked_by, checked_on and "
            "checked_sha256)"
        )
        return
    for c in checked:
        m = c.meta
        missing = [k for k in CHECK_FIELDS if not getattr(m, k)]
        if missing:
            out.hit(
                c.id,
                f"The check record of {c.id} is not complete: {and_list(missing)} "
                f"{'is' if len(missing) == 1 else 'are'} missing. A check record names who "
                "checked (checked_by), on which day (checked_on) and the hash of what was "
                "checked (checked_sha256)",
            )
            continue
        now = connector_hash(ctx.view, c.id)
        if now == m.checked_sha256:
            continue
        icd = (
            f"{m.icd_doc} version {m.icd_version or '(none given)'}"
            if m.icd_doc
            else "an ICD that the sidecar does not name"
        )
        out.hit(
            c.id,
            f"{c.id} was checked by {m.checked_by} on {m.checked_on} against {icd}, but it "
            f"changed since: the recorded hash is {(m.checked_sha256 or '')[:12]}..., the hash "
            f"now is {now[:12]}...",
        )


BUILD_BASIS = (
    "The harness plan shows this build data; a value that is missing or names nothing cannot be "
    "built. The design assessment has no requirement for it."
)

BUILD_RULES: tuple[Rule, ...] = (
    Rule("shield-place-not-stated", "warning", "Place of a shield pigtail", (),
         "A pigtail whose pin is not stated cannot be built as designed.",
         "Enter in the sidecar the pin on which the pigtail lands (shield_pin_a or "
         "shield_pin_b), or change the shield end.", _place_not_stated, basis=BUILD_BASIS),
    Rule("shield-pin-missing", "warning", "Shield pin that does not exist", (),
         "A shield that lands on a pin the connector does not have cannot be built.",
         "Correct shield_pin_a or shield_pin_b in the sidecar, or add the pin to the connector "
         "in the .yml.", _pin_missing, basis=BUILD_BASIS),
    Rule("shield-pin-wired", "warning", "Shield pin with a wire", (),
         "A shield on the pin of a wire joins the shield to that signal.",
         "Land the shield on a free pin, or move the wire; waive the warning with a reason if "
         "the design joins them.", _pin_wired, basis=BUILD_BASIS),
    Rule("depth-missing", "warning", "Depth of a connector", (),
         "A length measured to the face of a connector needs the depth of the connector to give "
         "the length of the wire; the tool never guesses a depth.",
         "Enter depth_mm of the connector in the sidecar (from its data sheet), or set "
         "length_to to rear if the lengths are measured to the rear.", _depth_missing,
         basis=BUILD_BASIS),
    Rule("termination-unknown", "warning", "Termination the project does not know", (),
         "A termination that the project does not know is a typing mistake or an old name: the "
         "harness plan cannot tell whether the pin is crimped.",
         "Correct the termination of the pin in the sidecar, or add it to the project "
         "(Design > Types of the project…, or config/types.json terminations).",
         _termination_unknown, basis=BUILD_BASIS),
    Rule("connector-check-stale", "warning", "Check of a connector against its ICD", (),
         "A check record that no longer matches the connector says that something was checked "
         "that is not there now.",
         "Check the connector against its ICD again. Then record your name, the day and the "
         "hash that 'harness-design-studio drc FILE --connector-hash ID' prints in the "
         "sidecar.", _check_stale,
         basis="It keeps the record of a person's check of a connector against its ICD true. "
         "The design assessment has no requirement for it."),
)  # fmt: skip
