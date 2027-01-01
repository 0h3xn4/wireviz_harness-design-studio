# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Tie harnesses to their planned interfaces by id (roadmap R54, HF2-10).

A harness without `harness.implements` is tied to a planned interface of the block diagram by
the interface name of its end connectors (`hds.block_verify`). Such a tie breaks without a word
when a name changes on one side only: a link renamed in the diagram, a typo in an imported tool
harness, two links of the same name. `offer_ties` lists, for each harness tied by name, the
interface ids to write into its sidecar (`harness.implements`), so that the tie no longer
depends on names. Nothing is written before the person has seen the list: the System tab Check
window offers **Tie by id…** and the command line has `blocks verify --tie` (with `--dry-run`).

A harness is offered only when the names tie it without doubt and the explicit tie would hold:

- each interface it is counted for carries its name on a link of the harness between the two
  blocks (a harness counted for the one open interface of a pair without a name, `not-named`,
  is left: name the connectors first);
- no other interface of the same pair has the same name (two links of the same name: the
  person chooses in Implements);
- the tie by id gives no error of the rule `interface-tie` (`hds.drc.tie_problems`): the kind
  is a model of both blocks, and no other harness of the same kind implements it too.

Every other harness tied by name is listed with the reason (`TieOffer.left`). The sidecar keeps
its comments and its layout: the line `implements: [IF-n]` goes into its `harness:` mapping as
a text edit (`with_implements`), and the result is read back; when the edit cannot be made
that way, the sidecar is written in the form that a save of the Workbench writes. The plan is a
`hds.project_rename.Plan` (one change per sidecar, key `implements`), so the Workbench writes it
with the `.bak` copies, and undoes and redoes it as it does a carried rename: a sidecar that
changed since is left as it is."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

import yaml

from hds.adapter import HarnessView
from hds.block_verify import Verification, _names, _per_harness, same_name, verify
from hds.blocks import Diagram
from hds.drc import chain_mates, tie_problems
from hds.inline import inline_pairs
from hds.interfaces import InterfaceRow, device_pins
from hds.meta import MetaError, dump_meta, meta_from_text, meta_path_for
from hds.project_rename import Change, Plan
from hds.types_edit import sidecars
from hds.yaml_writer import leading_comments

KEY = "implements"  # the key of each change of the plan
WHERE = "harness"  # the "connector" of each change: the harness mapping of the sidecar


@dataclass(frozen=True)
class Tie:
    """A harness (file name) and the interface ids its names tie it to."""

    harness: str
    ids: tuple[str, ...]

    def text(self) -> str:
        return f"{self.harness}: implements {', '.join(self.ids)}"


@dataclass(frozen=True)
class Left:
    """A harness tied by name that is not offered, and why."""

    harness: str
    why: str

    def text(self) -> str:
        return f"{self.harness}: {self.why}"


@dataclass
class TieOffer:
    """The ties to write (`ties`, with the sidecar plan `plan`) and the harnesses tied by name
    that are left as they are (`left`)."""

    ties: list[Tie] = field(default_factory=list)
    left: list[Left] = field(default_factory=list)
    plan: Plan = field(default_factory=Plan)

    @property
    def empty(self) -> bool:
        return not self.ties

    @property
    def lines(self) -> list[str]:
        """One line per sidecar that changes, then one per harness left as it is."""
        return [
            *(f"{meta_name(t.harness)}: harness.implements {_flow(t.ids)}" for t in self.ties),
            *(f"{x.text()} (left as it is)" for x in self.left),
        ]


def meta_name(harness: str) -> str:
    """The sidecar file name of a harness file name: `W104.yml` -> `W104.meta.yaml`."""
    return meta_path_for(Path(harness)).name


# ---- what to tie ------------------------------------------------------------------------------
def offer_ties(
    folder: Path,
    diagram: Diagram,
    views: Sequence[tuple[str, HarnessView]],
    result: Verification | None = None,
    rows_of: Mapping[str, Sequence[InterfaceRow]] | None = None,
) -> TieOffer:
    """The ties by id for the harnesses `views` of the project folder `folder` that `diagram`
    ties by name (see the module). `result`: the verification of these views, when the caller
    has it; `rows_of`: the links between two devices of each harness alone, when the caller has
    them (`ViewParts.rows_of`: the Check of the System tab, SPD-02). Reads the sidecars; writes
    nothing."""
    result = result if result is not None else verify(diagram, views)
    if rows_of is None:
        rows_of = _per_harness(device_pins(views))
    kinds = {n: v.meta.harness.kind for n, v in views}
    explicit = {
        n: (kinds[n], v.meta.harness.implements) for n, v in views if v.meta.harness.implements
    }
    offer = TieOffer()
    wanted: list[Tie] = []
    for name, view in views:
        ids = result.covers.get(name, ())
        if view.meta.harness.implements or not ids:
            continue
        why = _doubt(diagram, ids, rows_of.get(name, []))
        if why:
            offer.left.append(Left(name, why))
        else:
            wanted.append(Tie(name, tuple(ids)))
    pairs = inline_pairs(views)
    for tie in wanted:
        others = dict(explicit)
        others.update({t.harness: (kinds[t.harness], t.ids) for t in wanted if t != tie})
        mates, chain = chain_mates(views, tie.harness, pairs)
        kind = kinds[tie.harness]
        found = tie_problems(diagram, tie.harness, kind, tie.ids, mates, others, chain)
        errors = [p for p in found if p.severity == "error"]
        if errors:
            offer.left.append(Left(tie.harness, f"a tie by id would not hold: {errors[0].message}"))
            continue
        path = meta_path_for(Path(folder) / tie.harness)
        try:
            text = path.read_text(encoding="utf-8")
            changed = with_implements(path, text, tie.ids)
        except (OSError, UnicodeDecodeError, MetaError) as exc:
            offer.plan.unreadable.append(f"{path.name}: {exc}")
            offer.left.append(Left(tie.harness, "its sidecar cannot be read"))
            continue
        offer.ties.append(tie)
        offer.plan.changes.append(Change(path, WHERE, KEY, "", ", ".join(tie.ids)))
        offer.plan.before[path] = text
        offer.plan.writes[path] = changed
    return offer


def _doubt(diagram: Diagram, ids: Sequence[str], rows: Sequence[InterfaceRow]) -> str:
    """Why the interfaces `ids` that a harness is counted for do not tie it without doubt ("":
    they do). `rows`: the links between two blocks of the harness alone."""
    for iid in ids:
        i = diagram.interface(iid)
        if i is None:
            return f"{iid} is not in the block diagram"
        pair = frozenset(i.ends)
        twins = [
            o.id
            for o in diagram.interfaces
            if o.id != iid and frozenset(o.ends) == pair and same_name(o.name, i.name)
        ]
        if twins:
            return (
                f"tied by name to {iid} and {', '.join(twins)}, which have the same name: "
                "choose the one it builds in Implements"
            )
        mine = [r for r in rows if frozenset((r.device_a, r.device_b or "")) == pair]
        if not any(same_name(i.name, n) for r in mine for n in _names(r)):
            return (
                f"counted for {iid} only because it is the one open link of the pair; give its "
                "connectors the interface name first"
            )
    return ""


# ---- a new id of a link (REC-09) ---------------------------------------------------------------
def plan_link_id(folder: Path, old: str, new: str) -> Plan:
    """The sidecars of the folder whose `harness.implements` names the link id `old`, with
    `new` in its place (the link got a new id on the System tab, REC-09): one change per
    sidecar, key `implements`, the old and the new list as their values (`IF-2, IF-5` ->
    `IF-9, IF-5`), so that the Workbench writes, undoes and redoes it as a Tie by id. A list
    that names `new` already keeps it once. A sidecar that cannot be read is listed and left
    alone. Writes nothing."""
    plan = Plan(list_writer=with_implements)  # an undo after other edits (V645-R-03)
    if not old or new == old:
        return plan
    for path in sidecars(Path(folder)):
        try:
            text = path.read_text(encoding="utf-8")
            if old not in text and "\\" not in text and "'" not in text:
                continue  # no scalar of the text can be the id (LAG2-03)
            ids = meta_from_text(path, text).harness.implements
            if old not in ids:
                continue
            after = tuple(dict.fromkeys(new if i == old else i for i in ids))
            changed = with_implements(path, text, after)
        except (OSError, UnicodeDecodeError, MetaError) as exc:
            why = str(exc)  # a MetaError names the file already
            plan.unreadable.append(why if why.startswith(path.name) else f"{path.name}: {why}")
            continue
        plan.changes.append(Change(path, WHERE, KEY, ", ".join(ids), ", ".join(after)))
        plan.before[path] = text
        plan.writes[path] = changed
    return plan


# ---- the text of a sidecar --------------------------------------------------------------------
def _flow(ids: Sequence[str]) -> str:
    return f"[{', '.join(ids)}]"


def with_implements(path: Path, text: str, ids: Sequence[str]) -> str:
    """The sidecar text `text` with `harness.implements: [ids]`: a text edit that keeps its
    comments and its layout when one can be made and reads back as the same sidecar with the
    ids; else the sidecar in the form a save writes (its leading comments kept). Raises
    `MetaError` when the sidecar cannot be read."""
    meta = meta_from_text(path, text)
    want = replace(meta, harness=replace(meta.harness, implements=tuple(ids)))
    edited = _edited(text, tuple(ids))
    if edited is not None:
        try:
            if meta_from_text(path, edited).to_dict() == want.to_dict():
                return edited
        except MetaError:
            pass
    return leading_comments(text) + dump_meta(want)


def _line_start(text: str, index: int) -> int:
    return text.rfind("\n", 0, index) + 1


def _edited(text: str, ids: tuple[str, ...]) -> str | None:
    """`text` with the implements line put in by a text edit (None: no safe edit)."""
    line = f"implements: {_flow(ids)}"
    try:
        root = yaml.compose(text, Loader=yaml.SafeLoader)
    except yaml.YAMLError:
        return None
    if root is None:  # only comments
        end = "" if not text or text.endswith("\n") else "\n"
        return f"{text}{end}harness:\n  {line}\n"
    if not isinstance(root, yaml.MappingNode) or root.flow_style or not root.value:
        return None
    for key, value in root.value:
        if getattr(key, "value", None) != WHERE:
            continue
        if isinstance(value, yaml.MappingNode):
            for k, v in value.value:
                if getattr(k, "value", None) == KEY:  # `implements: []`: the value goes
                    return text[: v.start_mark.index] + _flow(ids) + text[v.end_mark.index :]
            if value.flow_style:  # `harness: {kind: FM}`
                at = value.start_mark.index + 1
                return text[:at] + line + (", " if value.value else "") + text[at:]
            first = value.value[0][0]
            start = _line_start(text, first.start_mark.index)
            indent = " " * int(first.start_mark.column)
            return text[:start] + indent + line + "\n" + text[start:]
        return None  # `harness:` with nothing or a scalar: the form of a save
    start = _line_start(text, root.value[0][0].start_mark.index)
    return text[:start] + f"harness:\n  {line}\n" + text[start:]
