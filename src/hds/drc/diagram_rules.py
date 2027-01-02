# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The rules on a harness and the project around it: its block diagram (roadmap R26) and the
other harnesses of its folder (roadmap R85):

  interface-tie         a harness that names the interfaces it implements (sidecar
                        `harness.implements: [IF-1, ...]`, ids of the one `system.blocks.yaml` of
                        its folder) must really be the harness of each of them
  box-connector-shared  a box connector (sidecar `mates_device` and `mates_connector`) that
                        another harness of the same kind takes too (a warning)
  box-connector-unknown a `mates_device` that is no block of the block diagram, or a
                        `mates_connector` that the library device of the block does not have (a
                        warning, HF5-06)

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
diagram.

`box-connector-shared` (roadmap R85): a box connector takes one plug. When a connector of the
harness names a box connector (`mates_device: PCDU`, `mates_connector: J3`) that a connector of
another harness of the folder names too, and both harnesses are of the same kind, only one of
them can be mated: one warning for each such connector, naming the other harnesses and their
connectors. An FM and an EM harness are for two units. Only kinds that take a box connector
alone count (roadmap R141, `Types.alone_on_box`): by default the models of the project (`FM`,
`EM`, a model of `config/types.json`), and not a test harness of a kind that is no model
(`TVAC`), which replaces the flight harness on the bench (the rule passes for it: nothing is
missing). A team marks its own choice with `alone_on_box` in `config/types.json` (Types window:
*Takes a box connector alone*): `true` on its *Bench* kind, `false` on a model whose harnesses
it mates one at a time. A box connector of a block without models of the block
diagram of the folder (an EGSE, GSE or facility block) is not counted either. The open harness
is read from its view (the edits not saved yet count), the other harnesses from their sidecars,
with the connectors that their `.yml` still has. No pin, wire or value is judged (rule 5).
`hds.block_verify` gives the same warning, once for each box connector, in `blocks verify` and
the System tab Check (`shared_boxes`).

`interface-shield-missing` (roadmap R145): an interface type of `config/types.json` may say the
shield that every link of the type must have (`shield`, `hds.vocabulary`). For each link of such
a type that the harness builds, the rule looks at the wires of the harness that join the two
blocks (the nets, through splices, between the connectors that mate each block and carry the
interface: those with its name, else those that carry no other planned interface of the block;
a connector to another harness, `mates_harness`, stands for the far block of a chain):

- `overall`: each cable that carries such a wire has a shield (WireViz `shield`); one warning
  for each cable without one;
- `pairs`: the link has twisted groups (sidecar `twisted_group`), and each of them runs in a
  cable with a shield; one warning for each cable of a group without a shield, and one on the
  interface when no wire of the link is twisted. WireViz has no shield per pair inside a cable,
  so a team that wants each pair shielded on its own draws each pair as a cable of its own.
  Wires outside a group (a ground) are not judged.

The harness builds a link when its sidecar names the interface id (`harness.implements`), or,
without that list, when a connector at one of the two blocks has the name of the interface. A
type without `shield` is not checked, and no type ships with one (rule 5): the team says what it
needs. The rule never changes the harness."""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Generic, TypeVar

import yaml

from hds.adapter import HarnessView, WireView, load_harness
from hds.blocks import (
    FILE_NAME,
    BlocksError,
    Diagram,
    Interface,
    blocks_from_text,
    blocks_path,
    project_types,
)
from hds.config import ConfigError, library_entry_candidates, library_folder
from hds.inline import InlinePairs, inline_pairs
from hds.meta import (
    ConnectorMeta,
    Meta,
    MetaError,
    interface_names,
    load_yaml,
    meta_from_text,
    meta_path_for,
    read_utf8,
)
from hds.vocabulary import Types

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
    views: Collection[tuple[str, HarnessView]],
    harness: str,
    pairs: InlinePairs | None = None,
) -> tuple[set[str], tuple[str, ...]]:
    """The devices that `harness` (a file name of `views`, the harnesses of one folder) mates,
    with those of the harnesses that matched inline pairs join to it (R31), and the harnesses
    of that chain (`harness` among them). `pairs`: the inline pairs of `views`, for a caller
    that asks for each harness of a folder (found once, not once per harness)."""
    views = list(views)
    by_name = dict(views)
    chain = (pairs if pairs is not None else inline_pairs(views)).chain(harness)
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


T = TypeVar("T")
Tie = tuple[str | None, tuple[str, ...]]  # the kind and the implemented interfaces of a harness


@dataclass(frozen=True)
class _Listed:
    """A `*.yml` file of a folder as the sibling rules see it: its path as listed, its resolved
    path (to leave out the harness itself) and its sidecar (None: there is none)."""

    path: Path
    resolved: Path
    side: Path | None


@dataclass
class _FolderRun:
    """What one run over the harnesses of a folder (`folder_run`) read of the folder: each
    listing, and what each file gave (by the reader and the path). Lives as long as the run."""

    listings: dict[Path, tuple[_Listed, ...]] = field(default_factory=dict)
    parsed: dict[tuple[int, Path], object] = field(default_factory=dict)
    devices: dict[Path, frozenset[str]] = field(default_factory=dict)


_RUN: ContextVar[_FolderRun | None] = ContextVar("hds_drc_folder_run", default=None)


@contextmanager
def folder_run() -> Iterator[None]:
    """Within it, the rules read each other harness of a folder once, not once for each harness
    whose rules run (SPD-04: a run over a folder read every sidecar again for each harness, which
    grows with the square of the harnesses): the listing of the folder and the text of each
    sidecar, `.yml` and block diagram that `interface-tie`, `box-connector-shared`,
    `box-connector-unknown` and the naming rule read are kept until it ends. For a run that
    reads the files of a folder and writes none of them (`drc --project`, the values to fill in,
    the project report, Export project); the files read are those of its start, so the rules of
    every harness judge the same folder. Outside it, each file is read again at each call (the
    text decides, so an edit is never missed). Nested: the outer run counts. Per thread (a
    `ContextVar`): the Workbench's own rules are not in a worker's run."""
    if _RUN.get() is not None:
        yield
        return
    token = _RUN.set(_FolderRun())
    try:
        yield
    finally:
        _RUN.reset(token)


def _listing(folder: Path) -> tuple[_Listed, ...]:
    """The `*.yml` files of `folder` in name order (`sorted(folder.glob("*.yml"))`), once per
    `folder_run`."""
    run = _RUN.get()
    if run is not None:
        hit = run.listings.get(folder)
        if hit is not None:
            return hit
    out = []
    for path in sorted(folder.glob("*.yml")):
        side = meta_path_for(path)
        out.append(_Listed(path, path.resolve(), side if side.is_file() else None))
    listed = tuple(out)
    if run is not None:
        run.listings[folder] = listed
    return listed


class _Parsed(Generic[T]):
    """The last reading of each file, by its path: the text and what the text gave. The text
    decides, not the time of the file, so an edit is never missed. One entry per file. Within a
    `folder_run`, a file is read once for the whole run."""

    def __init__(self, parse: Callable[[Path, str], T]) -> None:
        self._parse = parse
        self._last: dict[Path, tuple[str, T]] = {}

    def __call__(self, path: Path, error: type[ValueError]) -> T:
        run = _RUN.get()
        if run is None:
            return self._read(path, error)
        key = (id(self), path)
        if key in run.parsed:
            return run.parsed[key]  # type: ignore[return-value]  # what this reader gave
        value = self._read(path, error)  # a file that cannot be read is tried again
        run.parsed[key] = value
        return value

    def _read(self, path: Path, error: type[ValueError]) -> T:
        text = read_utf8(path, error)
        key = path.resolve()
        hit = self._last.get(key)
        if hit is not None and hit[0] == text:
            return hit[1]
        value = self._parse(path, text)
        self._last[key] = (text, value)
        return value


def _meta_of(path: Path, text: str) -> Meta:
    return meta_from_text(path, text)


# the sidecars of the other harnesses, parsed once while their text stays (`interface-tie` and
# `box-connector-shared` read the same parse)
_sidecar_meta = _Parsed(_meta_of)


def _sidecar_ties(path: Path, error: type[ValueError]) -> Tie:
    h = _sidecar_meta(path, error).harness
    return h.kind, tuple(h.implements)


_diagrams = _Parsed(blocks_from_text)


def _mates_of(path: Path, text: str) -> frozenset[str]:
    connectors = meta_from_text(path, text).connectors.values()
    return frozenset(str(m.mates_device) for m in connectors if m.mates_device)


_sidecar_mates = _Parsed(_mates_of)


def project_devices(folder: Path) -> set[str]:
    """The device names of the project in `folder`: each block and subsystem of its block
    diagram and each `mates_device` of the sidecars of the folder (HF3-21). A file that cannot
    be read is left out: its own check reports it. Once per `folder_run`."""
    run = _RUN.get()
    if run is not None:
        hit = run.devices.get(folder)
        if hit is None:
            hit = run.devices[folder] = frozenset(_project_devices(folder))
        return set(hit)
    return _project_devices(folder)


def _project_devices(folder: Path) -> set[str]:
    out: set[str] = set()
    path = blocks_path(folder)
    if path.is_file():
        try:
            diagram = _diagrams(path, BlocksError)
            out |= {b.name for b in diagram.blocks} | {s.name for s in diagram.subsystems}
        except (OSError, BlocksError):
            pass
    for listed in _listing(folder):
        if listed.side is not None:
            try:
                out |= _sidecar_mates(listed.side, MetaError)
            except (OSError, MetaError):
                continue
    return out


def sibling_ties(folder: Path, own: Path | None) -> dict[str, Tie]:
    """The kind and the implemented interfaces of each other harness of `folder` (`*.yml` with
    a sidecar), by file name. A sidecar that cannot be read is left out: the rules of that
    harness report it."""
    out: dict[str, Tie] = {}
    mine = own.resolve() if own is not None else None
    for listed in _listing(folder):
        if listed.resolved == mine or listed.side is None:
            continue
        try:
            kind, implements = _sidecar_ties(listed.side, MetaError)
        except (OSError, MetaError):
            continue
        if implements:
            out[listed.path.name] = (kind, implements)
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
        if types is None:
            types = project_types(folder / "config")
        diagram = replace(_diagrams(path, BlocksError), types=types)
    except (OSError, BlocksError) as exc:
        out.hit(TARGET, f"The block diagram {FILE_NAME} cannot be read: {exc}")
        return
    name = view.path.name
    mates, chain = chain_mates(chain_views(view), name)
    others = sibling_ties(folder, view.path)
    for p in tie_problems(diagram, name, view.meta.harness.kind, ids, mates, others, chain):
        out.hit(p.interface, p.message, p.severity)


# ---- box-connector-shared (roadmap R85) ------------------------------------------------------
BOX_RULE_ID = "box-connector-shared"
BoxUse = tuple[str, str, str]  # (device, box connector, connector of the harness)
BoxKey = tuple[str, str, str]  # (device, box connector, harness kind)


def _uses(
    connectors: Mapping[str, ConnectorMeta], in_yml: Collection[object]
) -> tuple[BoxUse, ...]:
    return tuple(
        (str(m.mates_device), str(m.mates_connector), str(cid))
        for cid, m in connectors.items()
        if cid in in_yml and m.mates_device and m.mates_connector
    )


def box_uses(view: HarnessView) -> tuple[BoxUse, ...]:
    """The box connectors that the connectors of the harness name (sidecar `mates_device` and
    `mates_connector`, both given), as (device, box connector, connector). Read from the
    connectors of the `.yml`, as `mated_devices`: a sidecar entry of a connector that the `.yml`
    no longer has does not count."""
    return _uses(view.meta.connectors, view.yaml_data.get("connectors") or {})


def counted_kind(types: Types, kind: str | None) -> bool:
    """Whether harnesses of `kind` count for `box-connector-shared`: a kind that takes a box
    connector alone (`Types.alone_on_box`, roadmap R141). By default that is a model of the
    project (`FM`, `EM`, a model of `config/types.json`); a test harness of a kind that is no
    model (`TVAC`) replaces the flight harness on the bench, unless the team marks the kind with
    `alone_on_box: true`. A harness without a kind is for no model."""
    return types.alone_on_box(kind)


def unticked_kind(types: Types, kind: str | None) -> bool:
    """Whether the team marked `kind` as not taking a box connector alone (its own
    `alone_on_box: false` under `harness_kinds`, the tick *Takes a box connector alone* taken
    away; HF9-03): `box-connector-shared` then says it did not check the kind, not that it
    passed. A kind that is no model and has no word of its own (`TVAC`) is not counted by
    default, which is no setting that was switched off."""
    own = next((k for k in types.own_kinds if k.key == kind), None)
    return own is not None and own.alone_on_box is False


def unticked_reason(kind: str) -> str:
    """Why `box-connector-shared` did not check the harnesses of the unticked kind `kind`."""
    return (
        f"The kind {kind} is marked as not taking a box connector alone (Types of the "
        "project…: Takes a box connector alone is not ticked), so a second harness of that "
        "kind on the same box connector is not looked for"
    )


def counted_device(diagram: Diagram | None, device: str) -> bool:
    """Whether the box connectors of `device` count: not those of a block of the diagram that has
    no models (an EGSE, GSE or facility block). Without a diagram, or for a device that is no
    block of it, they count."""
    if diagram is None:
        return True
    block = diagram.block(device)
    return block is None or diagram.has_models(block)


def shared_boxes(
    harnesses: Sequence[tuple[str, str | None, Sequence[BoxUse]]],
    types: Types,
    diagram: Diagram | None = None,
    counted: Callable[[Types, str | None], bool] = counted_kind,
) -> dict[BoxKey, list[tuple[str, str]]]:
    """The box connectors that two or more harnesses of one counted kind take: (device, box
    connector, kind) -> the (harness, connector) that take it, in the order of `harnesses`
    (name, kind, `box_uses`). Names compare as written, as in the connection list. `counted`
    says which kinds count (`unticked_kind`: those that are not checked, HF9-03)."""
    by: dict[BoxKey, list[tuple[str, str]]] = {}
    for name, kind, uses in harnesses:
        if kind is None or not counted(types, kind):
            continue
        for device, box, cid in uses:
            if counted_device(diagram, device):
                by.setdefault((device, box, kind), []).append((name, cid))
    return {k: v for k, v in by.items() if len({h for h, _ in v}) > 1}


def box_message(device: str, box: str, kind: str, takers: Sequence[str]) -> str:
    """`PCDU J3 takes W104 and W117, both FM: a box connector takes one plug, ...`"""
    every = "both" if len(takers) == 2 else "all"
    return (
        f"{device} {box} takes {and_list(list(takers))}, {every} {kind}: a box connector takes "
        "one plug, so only one of them can be mated."
    )


def _yml_connectors_of(path: Path, text: str) -> frozenset[str]:
    try:
        data = load_yaml(text)
    except yaml.YAMLError:
        raise MetaError(f"{path.name}: the harness cannot be read") from None
    connectors = data.get("connectors") if isinstance(data, dict) else None
    return frozenset(str(k) for k in connectors) if isinstance(connectors, dict) else frozenset()


_yml_connectors = _Parsed(_yml_connectors_of)


def sibling_boxes(
    folder: Path, own: Path, kind: str, boxes: Collection[tuple[str, str]]
) -> list[tuple[str, str | None, tuple[BoxUse, ...]]]:
    """The other harnesses of `folder` (`*.yml` with a sidecar) of the kind `kind` that name one
    of the box connectors `boxes` (device, box connector): their file name, kind and box
    connectors (`box_uses`). Only the `.yml` of such a harness is read (its connectors: a
    sidecar entry of a connector that is gone does not count). A file that cannot be read is
    left out: the rules of that harness report it."""
    out: list[tuple[str, str | None, tuple[BoxUse, ...]]] = []
    mine = own.resolve()
    for listed in _listing(folder):
        path = listed.path
        if listed.resolved == mine or listed.side is None:
            continue
        try:
            meta = _sidecar_meta(listed.side, MetaError)
            if meta.harness.kind != kind:
                continue
            named = _uses(meta.connectors, meta.connectors)
            if not any((d, b) in boxes for d, b, _ in named):
                continue
            in_yml = _yml_connectors(path, MetaError)
        except (OSError, MetaError):
            continue
        out.append((path.name, kind, _uses(meta.connectors, in_yml)))
    return out


def _types_of(view: HarnessView, folder: Path) -> Types:
    types = view.config.types if view.config.directory is not None else None
    return types if types is not None else project_types(folder / "config")


def _diagram_of(folder: Path, types: Types) -> Diagram | None:
    """The block diagram of `folder` with `types`; None without one, or when it cannot be read
    (its own check reports it; every box connector then counts)."""
    path = blocks_path(folder)
    if not path.is_file():
        return None
    try:
        return replace(_diagrams(path, BlocksError), types=types)
    except (OSError, BlocksError):
        return None


def _also_named(shared: Mapping[BoxKey, Sequence[tuple[str, str]]], name: str) -> str:
    """`; PCDU J2 is also named by W101`: the box connectors of the harness `name` that other
    harnesses of its (unticked) kind name too, "" for none."""
    parts = []
    for (device, box, _), takers in shared.items():
        others = list(dict.fromkeys(h.removesuffix(".yml") for h, _ in takers if h != name))
        if others and any(h == name for h, _ in takers):
            parts.append(f"{device} {box} is also named by {and_list(others)}")
    return "; " + "; ".join(parts) if parts else ""


def _unticked_shared(
    path: Path, kind: str, mine: tuple[BoxUse, ...], types: Types
) -> dict[BoxKey, list[tuple[str, str]]]:
    """The box connectors of the harness `path` (of the unticked kind `kind`) that other
    harnesses of its kind take too, as `shared_boxes` gives them."""
    siblings = sibling_boxes(path.parent, path, kind, {(d, b) for d, b, _ in mine})
    if not siblings:
        return {}
    harnesses = [(path.name, kind, mine), *siblings]
    return shared_boxes(harnesses, types, _diagram_of(path.parent, types), unticked_kind)


def _box_connector_shared(ctx: Ctx, out: Out) -> None:
    view = ctx.view
    kind = view.meta.harness.kind
    mine = box_uses(view)
    if not mine:
        out.skip("No connector names a box connector (sidecar mates_device and mates_connector)")
        return
    if view.path is None:
        out.skip("The harness is not saved: the other harnesses of its folder are not known")
        return
    if kind is None:
        out.skip(
            "The harness has no kind (sidecar harness.kind), so it is for no model: a second "
            "harness on its box connectors is not looked for"
        )
        return
    folder = view.path.parent
    try:
        types = _types_of(view, folder)
    except BlocksError as exc:
        out.skip(f"The types of the project cannot be read: {exc}")
        return
    name = view.path.name
    if not counted_kind(types, kind):
        if unticked_kind(types, kind):  # HF9-03: a check switched off is not checked
            shared = _unticked_shared(view.path, kind, mine, types)
            out.skip(unticked_reason(kind) + _also_named(shared, name))
        return  # a kind that is not alone on a box connector (a test harness): passes
    siblings = sibling_boxes(folder, view.path, kind, {(d, b) for d, b, _ in mine})
    if not siblings:
        return
    shared = shared_boxes([(name, kind, mine), *siblings], types, _diagram_of(folder, types))
    for (device, box, _), takers in shared.items():
        others = [f"{h.removesuffix('.yml')} {c}" for h, c in takers if h != name]
        for h, cid in takers:
            if h == name:
                out.hit(cid, box_message(device, box, kind, [f"{cid} of this harness", *others]))


# ---- box-connector-unknown (HF5-06) -------------------------------------------------------------
UNKNOWN_RULE_ID = "box-connector-unknown"


def _device_connectors_of(path: Path, text: str) -> tuple[str, ...]:
    try:
        data = load_yaml(text)
    except yaml.YAMLError:
        raise MetaError(f"{path.name}: the library device cannot be read") from None
    connectors = data.get("connectors") if isinstance(data, dict) else None
    return tuple(str(k) for k in connectors) if isinstance(connectors, dict) else ()


_device_files = _Parsed(_device_connectors_of)


def device_connectors(config: Path | None, device: str) -> tuple[str, ...] | None:
    """The connectors of the library device `device` (the entry file of that name in the library
    folder of `config/library.json`, as `hds.library` reads a device), in file order. None when
    there is no library, no such device, or it cannot be read: nothing is then compared."""
    try:
        lib = library_folder(config) if config is not None else None
        if lib is None or not lib.is_dir():
            return None
        files = [p for p in library_entry_candidates(lib, device) if p.stem == device]
        if not files:
            return None
        found = _device_files(files[0], MetaError)
    except (ConfigError, MetaError, OSError):
        return None
    return found or None


def near_name(name: str, names: Collection[str]) -> str | None:
    """The one name of `names` that differs from `name` only in case (`pcdu` -> `PCDU`); None
    when there is none or more than one. Names are never folded silently: the finding names
    it as a question."""
    found = [n for n in names if n != name and n.casefold() == name.casefold()]
    return found[0] if len(found) == 1 else None


def unknown_device_text(device: str, blocks: Collection[str]) -> str:
    """`... names pcdu, which is no block of the block diagram (did you mean PCDU?) ...`"""
    near = near_name(device, blocks)
    hint = f" (did you mean {near}?)" if near else ""
    return f"{device} is no block of the block diagram{hint}"


def unknown_connector_text(
    device: str, connector: str, library_device: str, connectors: Sequence[str]
) -> str:
    """`... the library device PCDU has no connector j4 (did you mean J4?); it has J1, J2 ...`"""
    near = near_name(connector, connectors)
    hint = f" (did you mean {device} {near}?)" if near else ""
    return (
        f"the library device {library_device} has no connector {connector}{hint}; it has "
        f"{and_list(list(connectors))}"
    )


def _box_connector_unknown(ctx: Ctx, out: Out) -> None:
    view = ctx.view
    in_yml = view.yaml_data.get("connectors") or {}
    mine = [
        (str(cid), m) for cid, m in view.meta.connectors.items() if cid in in_yml and m.mates_device
    ]
    if not mine:
        out.skip("No connector names a device it mates (sidecar mates_device)")
        return
    if view.path is None:
        out.skip("The harness is not saved: the block diagram of its folder is not known")
        return
    folder = view.path.parent
    path = blocks_path(folder)
    if not path.is_file():
        out.skip(f"Its folder has no block diagram {FILE_NAME}: the devices are not compared")
        return
    try:
        diagram = _diagrams(path, BlocksError)
    except (OSError, BlocksError) as exc:
        out.skip(f"The block diagram {FILE_NAME} cannot be read: {exc}")
        return
    blocks = {b.name for b in diagram.blocks}
    config = view.config.directory
    # A harness of the project (it implements a link or mates a block) must mate blocks only; a
    # loose harness of the folder that mates none is only told about a case slip.
    of_project = bool(view.meta.harness.implements) or any(
        str(m.mates_device) in blocks for _, m in mine
    )
    for cid, m in mine:
        device = str(m.mates_device)
        if device not in blocks:
            if of_project or near_name(device, blocks):
                out.hit(cid, f"{cid} mates {unknown_device_text(device, blocks)}.")
            continue
        box = m.mates_connector
        block = diagram.block(device)
        name = (block.library if block is not None else None) or device
        connectors = device_connectors(config, name) if box else None
        if box and connectors and str(box) not in connectors:
            text = unknown_connector_text(device, str(box), name, connectors)
            out.hit(cid, f"{cid} mates {device} {box}, but {text}.")


# ---- interface-shield-missing (roadmap R145) ----------------------------------------------------
SHIELD_RULE_ID = "interface-shield-missing"
_IGNORED = re.compile(r"[\s_-]+")


def same_name(a: str | tuple[str, ...] | None, b: str | tuple[str, ...] | None) -> bool:
    """True when two interface names are the same name (without case, spaces, `-` and `_`). A
    connector may carry several interfaces (sidecar `interface` as a list, decision D4): then
    one of its names is enough."""
    keys = {_IGNORED.sub("", n).casefold() for n in interface_names(a)}
    return any(_IGNORED.sub("", n).casefold() in keys for n in interface_names(b))


def _carrying(ctx: Ctx, diagram: Diagram, i: Interface, block: str) -> set[str]:
    """The connectors of the harness that mate `block` for the link `i`: those with the name of
    `i`, else those that carry no other planned interface of the block (as `blocks verify`)."""
    mates = [c for c in ctx.connectors.values() if c.meta.mates_device == block]
    named = {c.id for c in mates if same_name(c.meta.interface, i.name)}
    if named:
        return named
    others = [o for o in diagram.interfaces if o.id != i.id and block in o.ends]
    return {c.id for c in mates if not any(same_name(o.name, c.meta.interface) for o in others)}


def link_wires(ctx: Ctx, diagram: Diagram, i: Interface) -> list[WireView]:
    """The wires of the harness that join the two blocks of the link `i` (shields left out):
    the nets that reach a connector of each block that carries it, or one of them and a
    connector to another harness (`mates_harness`: the chain goes on there)."""
    a, b = (_carrying(ctx, diagram, i, block) for block in i.ends)
    inline = {c.id for c in ctx.connectors.values() if c.meta.mates_harness}
    by_id = {w.id: w for w in ctx.conductors()}
    out: list[WireView] = []
    for net in ctx.nets():
        at = {cid for cid, _ in net.ends}
        if (at & a and at & b) or (at & (a | b) and at & inline):
            out += [by_id[w] for w in net.wires if w in by_id]
    return out


def built_links(ctx: Ctx, diagram: Diagram) -> list[Interface]:
    """The links of `diagram` that the harness builds: the ids its sidecar names
    (`harness.implements`), else the links whose name a connector at one of its blocks has."""
    ids = ctx.view.meta.harness.implements
    if ids:
        return [i for iid in ids if (i := diagram.interface(iid)) is not None]
    return [
        i
        for i in diagram.interfaces
        if any(
            c.meta.mates_device in i.ends and same_name(c.meta.interface, i.name)
            for c in ctx.connectors.values()
        )
    ]


def link_line_pins(ctx: Ctx) -> dict[tuple[str, str], tuple[str, str, str]]:
    """Pin -> (line, link id, block) for each pin whose signal is the name of a line of the
    interface type of a link that the harness builds (`built_links`), on a connector that
    carries the link at one of its blocks (`_carrying`) and has no library record
    (`mates_connector`): there the name is that of the line of the link (New harness… names
    the pins so), not the direction of the pin; a library connector names its pins as the
    device does. Empty for a harness not saved, or a folder without a readable block diagram.
    Made once per check; `wire-direction` reads it."""
    return ctx.cached("link_line_pins", lambda: _link_line_pins(ctx))


def _link_line_pins(ctx: Ctx) -> dict[tuple[str, str], tuple[str, str, str]]:
    view = ctx.view
    if view.path is None:
        return {}
    folder = view.path.parent
    diagram = _diagram_of(folder, _types_of(view, folder))
    if diagram is None:
        return {}
    out: dict[tuple[str, str], tuple[str, str, str]] = {}
    for i in built_links(ctx, diagram):
        lines = set(diagram.types.interface_lines(i.type))
        if not lines:
            continue
        for block in i.ends:
            for cid in _carrying(ctx, diagram, i, block):
                c = ctx.connectors[cid]
                if c.meta.mates_connector:  # the names of the library device
                    continue
                for pin in c.pins:
                    signal = ctx.signal((cid, pin))
                    if signal in lines:
                        out[(cid, pin)] = (signal, i.id, block)
    return out


SHIELD_WORDS = {"overall": "an overall shield", "pairs": "shielded twisted pairs"}


def _shield_problems(
    ctx: Ctx, i: Interface, shield: str, wires: Sequence[WireView]
) -> tuple[dict[str, list[str]], str | None]:
    """The cables of `wires` without the shield that `shield` asks for (cable -> its wires) and,
    for `pairs`, the problem of a link without a twisted group."""
    if shield == "pairs":
        wires = [w for w in wires if w.meta.twisted_group]
        if not wires:
            return {}, "no wire of it in this harness is in a twisted group (twisted_group)"
    bad: dict[str, list[str]] = {}
    for w in wires:
        cable = ctx.cables.get(w.cable)
        if cable is not None and not cable.shield:
            bad.setdefault(w.cable, []).append(w.id)
    return bad, None


def _shield_diagram(ctx: Ctx, out: Out) -> Diagram | None:
    """The block diagram of the folder of the harness with the types of the project; None (and
    why, as a skip) when it is not known or no interface type asks for a shield."""
    view = ctx.view
    if view.path is None:
        out.skip("The harness is not saved: the block diagram of its folder is not known")
        return None
    folder = view.path.parent
    path = blocks_path(folder)
    if not path.is_file():
        out.skip(f"Its folder has no block diagram {FILE_NAME}: no link asks for a shield")
        return None
    try:
        types = _types_of(view, folder)
        diagram = replace(_diagrams(path, BlocksError), types=types)
    except (OSError, BlocksError) as exc:
        out.skip(f"The block diagram {FILE_NAME} or the types of the project cannot be read: {exc}")
        return None
    if not any(t.shield for t in types.interface_types):
        out.skip(
            "No interface type of the project asks for a shield (shield in config/types.json, "
            "Types of the project: Shield it must have)"
        )
        return None
    return diagram


def _interface_shield_missing(ctx: Ctx, out: Out) -> None:
    diagram = _shield_diagram(ctx, out)
    if diagram is None:
        return
    found: dict[str, list[str]] = {}  # cable -> what it lacks, one text per link
    for i in built_links(ctx, diagram):
        shield = diagram.types.interface_shield(i.type)
        if shield is None:
            continue
        wires = link_wires(ctx, diagram, i)
        if not wires:
            out.skip(f"{ends_text(diagram, i.id)}: no wire of this harness joins its blocks yet")
            continue
        asks = f"{ends_text(diagram, i.id)}, whose interface type {i.type} asks for "
        asks += SHIELD_WORDS[shield]
        bad, problem = _shield_problems(ctx, i, shield, wires)
        if problem is not None:
            out.hit(i.id, f"The harness builds {asks}, but {problem}.")
        for cable, ids in bad.items():
            found.setdefault(cable, []).append(f"{asks} (wires {and_list(ids)})")
    for cable, texts in found.items():
        out.hit(cable, f"Cable {cable} has no shield, but it carries {'; and '.join(texts)}.")


DIAGRAM_BASIS = (
    "It keeps a harness in step with the block diagram of its project, the plan of the systems "
    "engineer (roadmap R26). The design assessment has no requirement for it."
)

BOX_BASIS = (
    "It finds two harnesses of one unit planned onto one box connector at design time, not on "
    "the bench the day they are mated (roadmap R85). The design assessment has no requirement "
    "for it."
)

UNKNOWN_BASIS = (
    "It finds a box connector typed by hand with a slip (a case slip, an old name after a device "
    "change) at design time, where box-connector-shared and the mate sheets would compare it "
    "with nothing (HF5-06). The design assessment has no requirement for it."
)

SHIELD_BASIS = (
    "A team rule: the team says in config/types.json which interface types need a shield "
    "(roadmap R145), so the shield that the systems engineer plans reaches the harness that "
    "AIT builds. No standard value is built in; the design assessment has no requirement for "
    "it."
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
    Rule(
        BOX_RULE_ID,
        "warning",
        "Box connector taken by two harnesses of one kind",
        (),
        "A connector of the harness names a box connector (mates_device and mates_connector) "
        "that a connector of another harness of the folder of the same kind names too. A box "
        "connector takes one plug, so only one of them can be mated. Only kinds that take a box "
        "connector alone count: the models, unless the team says otherwise in Types of the "
        "project (Takes a box connector alone; alone_on_box in config/types.json), so a test "
        "kind such as Bench counts only when ticked. The box connectors of a block without "
        "models (EGSE, GSE, facility) do not count.",
        "Pick a free box connector of the device (Inspector: Mates connector), or set the right "
        "kind when the harnesses are for different units. When the harnesses are mated one at a "
        "time on purpose, waive the warning with the reason, or untick Takes a box connector "
        "alone for the kind when all its harnesses are mated that way.",
        _box_connector_shared,
        basis=BOX_BASIS,
    ),
    Rule(
        UNKNOWN_RULE_ID,
        "warning",
        "Box connector that the project does not know",
        (),
        "A connector of the harness names a device it mates (mates_device) that is no block of "
        "the block diagram of the folder, or a box connector (mates_connector) that the library "
        "device of that block does not have. A name that differs only in case is named, never "
        "taken as the same.",
        "Correct mates_device or mates_connector (Inspector: Mates device, Mates connector), or "
        "add the block or the connector of the device.",
        _box_connector_unknown,
        basis=UNKNOWN_BASIS,
    ),
    Rule(
        SHIELD_RULE_ID,
        "warning",
        "Link without the shield of its interface type",
        (),
        "The harness builds a link of the block diagram whose interface type asks for a shield "
        "(shield in config/types.json: overall or pairs), but a cable that carries its wires "
        "has no shield, or, for pairs, no wire of the link is twisted. The plan of the systems "
        "engineer then never reaches the harness, and the gap shows at the EMC test.",
        "Use a shielded cable for the wires of the link (Inspector: cable Shield), twist its "
        "pairs (twisted_group), or waive the warning with the reason when the link is shielded "
        "another way (an overall braid of the bundle). The team sets what a type needs in Types "
        "of the project (Shield it must have).",
        _interface_shield_missing,
        basis=SHIELD_BASIS,
    ),
)
