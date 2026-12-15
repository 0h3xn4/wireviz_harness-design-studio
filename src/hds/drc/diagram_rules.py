# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The rule on the tie between a harness and the block diagram of its project (roadmap R26):

  interface-tie   a harness that names the interfaces it implements (sidecar
                  `harness.implements: [IF-1, ...]`, ids of the one `system.blocks.yaml` of its
                  folder) must really be the harness of each of them

For each interface that the harness implements (`tie_problems`):

- the block diagram has the interface (error `unknown-interface`);
- a connector of the harness mates each of its two blocks (sidecar `mates_device` = the block
  name; error `not-joined`). An interface split at inline connectors (roadmap R31) is met by the
  harnesses of the chain together: the devices that the harnesses joined by matched inline pairs
  (`hds.inline`, sidecar `mates_harness`) mate count for each of them;
- a link between two flight blocks needs one harness per model that both blocks have: the
  harness kind (`harness.kind`) must be one of them (error `kind-not-model`; warning `no-kind`
  when the harness has no kind). A link to an EGSE, GSE or facility block takes one harness of
  any kind;
- no other harness of the folder of the same kind implements it too (error `claimed-twice`;
  the other harnesses are read through their sidecars only). The harnesses of its own chain
  implement it together, so they are no second claim.

Without `implements` the rule is not checked (the harness ties to no planned interface; `blocks
verify` still matches it by device pair and interface name). Without a folder (a harness that is
not saved) it is not checked. A harness that implements interfaces in a folder without a block
diagram, or with one that cannot be read, is a finding. An interface that has no harness yet is
open work, not a problem: `blocks verify` lists it. The rule never changes the harness or the
diagram."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from pathlib import Path

from hds.adapter import HarnessView, load_harness
from hds.blocks import FILE_NAME, BlocksError, Diagram, blocks_path, load_blocks
from hds.inline import inline_pairs
from hds.meta import MetaError, load_meta, meta_path_for

from .context import Ctx, Out, Rule, and_list

RULE_ID = "interface-tie"
TARGET = "harness.implements"  # the target of a finding about the whole list


@dataclass(frozen=True)
class TieProblem:
    """A problem of one interface that a harness implements. `code`: `unknown-interface`,
    `not-joined`, `kind-not-model`, `claimed-twice` (errors) or `no-kind` (a warning)."""

    interface: str
    code: str
    severity: str
    message: str


def ends_text(diagram: Diagram, iid: str) -> str:
    """`IF-3 (OBC - Payload, RS422 data)`: an interface id with its blocks and its name."""
    i = diagram.interface(iid)
    if i is None:
        return iid
    return f"{iid} ({i.from_block} - {i.to_block}, {i.label})"


def tie_problems(
    diagram: Diagram,
    harness: str,
    kind: str | None,
    implements: Collection[str],
    mates: Collection[str],
    others: Mapping[str, tuple[str | None, Collection[str]]] | None = None,
    chain: Collection[str] = (),
) -> list[TieProblem]:
    """The problems of the harness `harness` (its kind, the interface ids it implements and the
    devices its connectors mate, also through its inline chain) against `diagram`. `others`: the
    other harnesses of the folder, by name, with their kind and the ids they implement (for
    `claimed-twice`). `chain`: the harnesses that matched inline pairs join to it (R31); they
    implement an interface together with it, not twice."""
    out: list[TieProblem] = []
    for iid in implements:
        i = diagram.interface(iid)
        if i is None:
            out.append(
                TieProblem(
                    iid,
                    "unknown-interface",
                    "error",
                    f"{harness} implements {iid}, which the block diagram {FILE_NAME} does not "
                    "have: correct harness.implements, or add the interface to the diagram.",
                )
            )
            continue
        what = ends_text(diagram, iid)
        missing = [b for b in dict.fromkeys(i.ends) if b not in mates]
        if missing:
            out.append(
                TieProblem(
                    iid,
                    "not-joined",
                    "error",
                    f"{harness} implements {what}, but no connector of it mates "
                    f"{and_list(missing)} (sidecar mates_device): add the end connector, or "
                    "correct harness.implements.",
                )
            )
        need = diagram.needed_models(i)
        if need is not None:
            have = ", ".join(need) if need else "none"
            if kind is None:
                out.append(
                    TieProblem(
                        iid,
                        "no-kind",
                        "warning",
                        f"{harness} implements {what}, which needs one harness per model "
                        f"({have}), but the harness has no kind: set harness.kind.",
                    )
                )
            elif kind not in need:
                out.append(
                    TieProblem(
                        iid,
                        "kind-not-model",
                        "error",
                        f"{harness} is a {kind} harness, but the models that {i.from_block} and "
                        f"{i.to_block} both have are: {have}.",
                    )
                )
        twins = [
            name
            for name, (their_kind, theirs) in sorted((others or {}).items())
            if iid in theirs and their_kind == kind and name not in chain
        ]
        if twins:
            of = f"{kind} harness" if kind else "harness without a kind"
            out.append(
                TieProblem(
                    iid,
                    "claimed-twice",
                    "error",
                    f"{harness} and {and_list(twins)} both implement {what} as a {of}: one "
                    "harness per model; correct harness.implements of one of them.",
                )
            )
    return out


def mated_devices(view: HarnessView) -> set[str]:
    """The devices that the connectors of the harness mate (sidecar `mates_device`). Read from
    the connectors of the `.yml`, not from the WireViz harness: WireViz leaves out a connector
    that no connection set uses yet, and a new harness has only its end connectors."""
    in_yml = view.yaml_data.get("connectors") or {}
    return {
        str(m.mates_device)
        for cid, m in view.meta.connectors.items()
        if cid in in_yml and m.mates_device
    }


def chain_mates(
    views: Collection[tuple[str, HarnessView]], harness: str
) -> tuple[set[str], tuple[str, ...]]:
    """The devices that `harness` (a file name of `views`, the harnesses of one folder) mates,
    with those of the harnesses that matched inline pairs join to it (R31), and the harnesses
    of that chain (`harness` among them)."""
    views = list(views)
    by_name = dict(views)
    chain = inline_pairs(views).chain(harness)
    mates: set[str] = set()
    for h in chain:
        mates |= mated_devices(by_name[h])
    return mates, chain


def chain_views(view: HarnessView) -> list[tuple[str, HarnessView]]:
    """`view` (a saved harness) and the harnesses of its folder that its inline connectors name
    (sidecar `mates_harness`), and theirs in turn, read through the adapter. A harness that is
    not there or cannot be read is left out: `drc --project` reports the pair."""
    assert view.path is not None
    folder = view.path.parent
    out = [(view.path.name, view)]
    known = {view.path.name}
    todo = [view]
    while todo:
        for m in todo.pop().meta.connectors.values():
            name = f"{m.mates_harness}.yml"
            if m.mates_harness is None or name in known:
                continue
            known.add(name)
            path = folder / name
            if not path.is_file():
                continue
            try:
                other = load_harness(path)
            except (OSError, ValueError):
                continue
            out.append((name, other))
            todo.append(other)
    return out


def sibling_ties(folder: Path, own: Path | None) -> dict[str, tuple[str | None, tuple[str, ...]]]:
    """The kind and the implemented interfaces of each other harness of `folder` (`*.yml` with
    a sidecar), by file name. A sidecar that cannot be read is left out: the rules of that
    harness report it."""
    out: dict[str, tuple[str | None, tuple[str, ...]]] = {}
    for path in sorted(folder.glob("*.yml")):
        if own is not None and path.resolve() == own.resolve():
            continue
        side = meta_path_for(path)
        if not side.is_file():
            continue
        try:
            h = load_meta(side).harness
        except (OSError, MetaError):
            continue
        if h.implements:
            out[path.name] = (h.kind, h.implements)
    return out


def _interface_tie(ctx: Ctx, out: Out) -> None:
    view = ctx.view
    ids = view.meta.harness.implements
    if not ids:
        out.skip(
            "The harness implements no interface of the block diagram (sidecar harness.implements)"
        )
        return
    if view.path is None:
        out.skip(
            f"The harness implements {and_list(list(ids))}, but it is not saved: the block "
            "diagram of its folder is not known"
        )
        return
    folder = view.path.parent
    path = blocks_path(folder)
    if not path.is_file():
        out.hit(
            TARGET,
            f"The harness implements {and_list(list(ids))}, but its folder has no block diagram "
            f"{FILE_NAME}",
        )
        return
    try:
        types = view.config.types if view.config.directory is not None else None
        diagram = load_blocks(path, types)
    except (OSError, BlocksError) as exc:
        out.hit(TARGET, f"The block diagram {FILE_NAME} cannot be read: {exc}")
        return
    name = view.path.name
    mates, chain = chain_mates(chain_views(view), name)
    others = sibling_ties(folder, view.path)
    for p in tie_problems(diagram, name, view.meta.harness.kind, ids, mates, others, chain):
        out.hit(p.interface, p.message, p.severity)


DIAGRAM_BASIS = (
    "It keeps a harness in step with the block diagram of its project, the plan of the systems "
    "engineer (roadmap R26). The design assessment has no requirement for it."
)

DIAGRAM_RULES: tuple[Rule, ...] = (
    Rule(
        RULE_ID,
        "error",
        "Harness does not implement its planned interface",
        (),
        "The harness names interfaces of the block diagram that it implements "
        "(harness.implements), but one of them is not in the diagram, the harness does not mate "
        "both of its blocks, its kind is not a model of both blocks, or another harness of the "
        "same kind implements it too.",
        "Add the missing end connector (with mates_device), set the harness kind, or correct "
        "harness.implements (Inspector: Implements; block diagram: Implement in open harness).",
        _interface_tie,
        basis=DIAGRAM_BASIS,
    ),
)
