# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The rules on splices and joints that a workmanship standard asks for (roadmap R97):

  splice-undefined     a splice or joint with no termination type (the sidecar `termination` of
                       its first pin): the bench cannot tell how to make it
  joint-wire-count     a splice or joint with more wires than `config/workmanship.json`
                       `max_wires_per_joint`
  shield-splice-count  a splice with more cable shields than `max_shield_wires_per_splice` (the
                       drain wire is not counted)

The limits are the team's (or an opt-in profile's, `nasa-std-8739.4a`); without one the rule is
not checked. No limit is built in."""

from __future__ import annotations

from hds.workmanship import FILE, node_kind, node_termination, nodes, wires_at

from .context import Ctx, Out, Rule

NASA = "NASA-STD-8739.4A with Change 2"


def _splice_undefined(ctx: Ctx, out: Out) -> None:
    for c in nodes(ctx.view):
        if node_termination(c):
            continue
        kind = node_kind(c)
        pin = c.pins[0] if c.pins else "1"
        out.hit(
            c.id,
            f"The {kind} {c.id} has no termination type (sidecar pins.{c.id}.{pin}.termination, "
            "such as crimp or solder): the bench cannot tell how to make it",
        )


def _counted(ctx: Ctx, out: Out, key: str, shields_only: bool) -> None:
    found = []
    for c in nodes(ctx.view):
        ends = wires_at(ctx.wires, c.id)
        if shields_only:
            ends = [w for w in ends if w.is_shield]
        if ends:
            found.append((c, ends))
    if not found:
        return
    limit = ctx.need(out, FILE, key)
    if limit is None:
        return
    for c, ends in found:
        if len(ends) <= limit:
            continue
        names = ", ".join(dict.fromkeys(w.id for w in ends))
        if shields_only:
            text = (
                f"{len(ends)} cable shields end on the splice {c.id} ({names}); "
                f"config/workmanship.json {key} is {limit} (the drain wire is not counted)"
            )
        else:
            text = (
                f"{len(ends)} wires end on the {node_kind(c)} {c.id} ({names}); "
                f"config/workmanship.json {key} is {limit}"
            )
        out.hit(c.id, text)


def _joint_wire_count(ctx: Ctx, out: Out) -> None:
    _counted(ctx, out, "max_wires_per_joint", shields_only=False)


def _shield_splice_count(ctx: Ctx, out: Out) -> None:
    _counted(ctx, out, "max_shield_wires_per_splice", shields_only=True)


WORKMANSHIP_RULES: tuple[Rule, ...] = (
    Rule("splice-undefined", "warning", "Splice or joint without a termination type", (),
         "A splice or joint whose type is not given is made as the bench guesses; a missing "
         "splice type is a known cause of rework.",
         "Give the splice or joint its termination (Inspector: Termination of the splice, or "
         "the sidecar termination of its pin), for example crimp or solder.",
         _splice_undefined,
         basis=f"{NASA} 7.2.38: a splice is identified and fully defined on the drawings, with "
         "its type and location. The design assessment has no requirement for it."),
    Rule("joint-wire-count", "warning", "Wires in one splice or joint", (),
         "A splice or joint with more wires than the team allows cannot be made and covered as "
         "the process says.",
         "Split the splice or joint into two, or move wires to another one; waive the warning "
         "with a reason when the process allows it.",
         _joint_wire_count,
         basis="The limit of the team in config/workmanship.json max_wires_per_joint. The "
         "design assessment has no requirement for it."),
    Rule("shield-splice-count", "warning", "Cable shields in one splice", (),
         "Too many shield grounding wires in one splice cannot be terminated as the process "
         "says.",
         "Ground the shields over two splices, each with its own drain wire; waive the "
         "warning with a reason when the process allows it.",
         _shield_splice_count,
         basis=f"{NASA} 11.3.2 (group grounding of shields), through config/workmanship.json "
         "max_shield_wires_per_splice. The design assessment has no requirement for it."),
)  # fmt: skip
