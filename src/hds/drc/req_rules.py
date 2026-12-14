# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The rule on the requirement IDs of the sidecar (roadmap R20):

  req-unknown   a harness, connector or wire names a requirement ID (sidecar `reqs`) that the
                known list of the project (`config/requirements.csv`, `hds.reqs`) does not have:
                a typing error, or a requirement that was withdrawn or renamed

Without an item that names a requirement, or without `config/requirements.csv`, the rule is not
checked: the tool knows no requirement of its own (rule 5). A file that cannot be read is not
checked either, and the reason names the line. The targets are `harness`, the connector ID and
the wire (`W1:1`, the shield `W1:s`), as a waiver names them."""

from __future__ import annotations

from hds.meta import Meta
from hds.pin_rows import natural_key
from hds.reqs import LABEL, RequirementsError, load_requirements

from .context import Ctx, Out, Rule, and_list

RULE_ID = "req-unknown"
HARNESS_TARGET = "harness"  # the target of the requirement IDs of the harness itself


def items_with_reqs(meta: Meta) -> list[tuple[str, str, tuple[str, ...]]]:
    """Each item of the sidecar that names requirement IDs, as (kind, target, IDs): the harness
    first, then the connectors and the wires in natural order. Kind is `harness`, `connector`
    or `wire`."""
    out: list[tuple[str, str, tuple[str, ...]]] = []
    if meta.harness.reqs:
        out.append(("harness", HARNESS_TARGET, meta.harness.reqs))
    for cid in sorted(meta.connectors, key=natural_key):
        reqs = meta.connectors[cid].reqs
        if reqs:
            out.append(("connector", cid, reqs))
    for cable in sorted(meta.wires, key=natural_key):
        wires = meta.wires[cable]
        for wire in sorted(wires, key=natural_key):
            reqs = wires[wire].reqs
            if reqs:
                out.append(("wire", f"{cable}:{wire}", reqs))
    return out


def _req_unknown(ctx: Ctx, out: Out) -> None:
    items = items_with_reqs(ctx.view.meta)
    if not items:
        out.skip("No harness, connector or wire names a requirement ID (sidecar reqs)")
        return
    try:
        known = load_requirements(ctx.view.config.directory)
    except RequirementsError as exc:
        out.skip(f"The sidecar names requirement IDs, but {exc}")
        return
    if known is None:
        out.skip(
            f"The sidecar names requirement IDs, but there is no {LABEL} with the known IDs of "
            "the project"
        )
        return
    for kind, target, reqs in items:
        unknown = [r for r in reqs if r not in known]
        if not unknown:
            continue
        what = "the harness" if kind == "harness" else f"{kind} {target}"
        ids = and_list(unknown)
        word = "ID" if len(unknown) == 1 else "IDs"
        out.hit(target, f"{what} names the requirement {word} {ids}, not in {LABEL}")


REQ_BASIS = (
    "It keeps the trace from a harness to the requirements of the project correct: an ID that "
    "the project does not know cannot be verified. The design assessment has no requirement "
    "for it."
)

REQ_RULES: tuple[Rule, ...] = (
    Rule(
        RULE_ID,
        "warning",
        "Requirement ID not in the project list",
        (),
        "An item names a requirement ID that config/requirements.csv does not list: a typing "
        "error, or a requirement that was withdrawn or renamed.",
        "Correct the ID in the sidecar (reqs), or add the requirement to config/requirements.csv "
        "from the requirement tool; waive the warning with a reason when the ID is right and the "
        "list is not yet up to date.",
        _req_unknown,
        basis=REQ_BASIS,
    ),
)
