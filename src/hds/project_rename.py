# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Carry the rename of a block, a connector or a harness through the sidecars of the project
(roadmap R43).

A harness names the things it plugs into in its sidecar: a connector gives `mates_device` (a
block of the block diagram, by name) or `mates_harness` (another harness of the same folder, by
its file name without `.yml`) with `mates_connector` (the connector of that harness). When a
block, a connector or a harness gets a new name in one place, these values in the other
sidecars still give the old one: `blocks verify` then shows the harnesses as `not-in-diagram`
and the project check `inline-pair` reports a pair that does not match. This module finds those
values and changes them, the way `hds.types_edit` carries the rename of a type:

- `plan_device(folder, old, new)`: each `mates_device: old` of the folder becomes `new` (a
  block or a subsystem was renamed in `system.blocks.yaml`).
- `plan_harness(folder, old, new, connectors)`: each `mates_harness: old` becomes `new` (the
  harness was saved under a new name), and with it each `mates_connector` that `connectors`
  renames (old -> new), on the connectors that name that harness.
- `plan_connector(folder, harness, old, new)`: a connector of `harness` was renamed; each
  `mates_connector: old` of a connector with `mates_harness: harness` becomes `new`.
- `plan_port(folder, blocks, device, old, new)`: the port (connector) `old` of the library device
  `device` was renamed on the System tab; each `mates_connector: old` beside a `mates_device` of
  one of `blocks` (the blocks of that device) becomes `new`, and `library: device:old` becomes
  `device:new` (HF2-08).
- `plan_interface(folder, harnesses, old, new)`: a planned interface was renamed on the System
  tab; each connector `interface:` of the sidecars of `harnesses` (the harnesses tied to it) that
  gives the old name becomes `new` (HF2-10). Library devices are left alone: they are shared.

A plan lists every value it changes (`Plan.lines`) before `apply` writes anything, so that the
command line and the Workbench show the list first and nothing changes without it. Only the
sidecars of the folder itself are read (the same folder as `blocks verify`, not subfolders); the
sidecar of the harness that is renamed is left out (its own save writes it). A sidecar that
cannot be read is listed and left alone. A sidecar changes only in those values: its comments
and its layout stay (a YAML span edit), and each file is written atomically with its `.bak`.
The harness `.yml` files never change here (rule 3): WireViz holds none of these values.
`undo` writes the values of before back, one value at a time: a value that still holds what
`apply` wrote goes back, a value that changed since is left (and listed), and an edit elsewhere
in the file does not stop the undo (HF2-22). `redo` works the other way round."""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from hds.files import atomic_write
from hds.meta import ConnectorMeta, MetaError
from hds.types_edit import _scalar, _value, sidecars

SIDECAR_SUFFIX = ".meta.yaml"
DEVICE, HARNESS, CONNECTOR = "mates_device", "mates_harness", "mates_connector"
LIBRARY, INTERFACE = "library", "interface"
KEYS = (DEVICE, HARNESS, CONNECTOR, LIBRARY, INTERFACE)


class ProjectRenameError(ValueError):
    """The new name cannot be written into a sidecar (a path for a harness, an empty name)."""


@dataclass(frozen=True)
class Change:
    """One value of a sidecar that names the old name: in `path`, connector `connector`, the
    key `key` (one of `KEYS`) goes from `old` to `new`."""

    path: Path
    connector: str
    key: str
    old: str
    new: str

    def text(self) -> str:
        return f"{self.path.name}: {self.connector} {self.key} {self.old} -> {self.new}"

    def reverse(self) -> Change:
        return Change(self.path, self.connector, self.key, self.new, self.old)


@dataclass
class Plan:
    """What a carry-through writes: the values it changes, the new text of each sidecar (and
    the text before, for `undo`), and the sidecars it could not read (`unreadable`: one line
    each, file name and why)."""

    changes: list[Change] = field(default_factory=list)
    writes: dict[Path, str] = field(default_factory=dict)
    before: dict[Path, str] = field(default_factory=dict)
    unreadable: list[str] = field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not self.writes

    @property
    def files(self) -> list[str]:
        """The names of the sidecars that change, in order."""
        return [p.name for p in self.writes]

    @property
    def lines(self) -> list[str]:
        """One line per value that changes, then one per sidecar that cannot be read."""
        return [c.text() for c in self.changes] + [
            f"{line} (not read, left as it is)" for line in self.unreadable
        ]


# ---- the values of a sidecar ------------------------------------------------------------------
def mates_nodes(text: str) -> dict[str, dict[str, yaml.ScalarNode]]:
    """Connector -> {key: YAML node of the value} for the `KEYS` (`mates_device`,
    `mates_harness`, `mates_connector`, `library`, `interface`) of each connector of the sidecar
    text. Raises `yaml.YAMLError`."""
    root = yaml.compose(text, Loader=yaml.SafeLoader)
    out: dict[str, dict[str, yaml.ScalarNode]] = {}
    if not isinstance(root, yaml.MappingNode):
        return out
    for key, value in root.value:
        if getattr(key, "value", None) != "connectors" or not isinstance(value, yaml.MappingNode):
            continue
        for ck, cv in value.value:
            if not isinstance(cv, yaml.MappingNode):
                continue
            found = {
                str(fk.value): fv
                for fk, fv in cv.value
                if getattr(fk, "value", None) in KEYS and isinstance(fv, yaml.ScalarNode)
            }
            if found:
                out[str(ck.value)] = found
    return out


def _read(text: str, node: yaml.ScalarNode) -> str:
    value = yaml.safe_load(_value(text, node))
    return "" if value is None else str(value)


def _plan(
    folder: Path,
    pick: Callable[[str, dict[str, str]], dict[str, str]],
    skip: tuple[str, ...] = (),
    only: Collection[str] | None = None,
) -> Plan:
    """The plan of the folder: `pick(connector, values) -> {key: new}` gives the values of one
    connector to change (`values`: key -> the text of the value). `only`: the harnesses (file
    names without `.yml`) whose sidecars are read (None: all)."""
    plan = Plan()
    for path in sidecars(Path(folder)):
        stem = path.name.removesuffix(SIDECAR_SUFFIX)
        if stem in skip or (only is not None and stem not in only):
            continue
        try:
            text = path.read_text(encoding="utf-8")
            nodes = mates_nodes(text)
        except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
            plan.unreadable.append(f"{path.name}: {_reason(exc)}")
            continue
        edits: list[tuple[yaml.ScalarNode, str]] = []
        for connector, found in nodes.items():
            values = {k: _read(text, n) for k, n in found.items()}
            for key, new in pick(connector, values).items():
                plan.changes.append(Change(path, connector, key, values[key], new))
                edits.append((found[key], new))
        if not edits:
            continue
        plan.before[path] = text
        plan.writes[path] = _edited(text, edits)
    return plan


def _edited(text: str, edits: Sequence[tuple[yaml.ScalarNode, str]]) -> str:
    """`text` with the value of each node replaced (a span edit: the rest stays as it is)."""
    changed = text
    for node, new in sorted(edits, key=lambda e: e[0].start_mark.index, reverse=True):
        changed = changed[: node.start_mark.index] + _scalar(new) + changed[node.end_mark.index :]
    return changed


def _reason(exc: Exception) -> str:
    if isinstance(exc, yaml.YAMLError):
        return "not valid YAML"
    if isinstance(exc, UnicodeDecodeError):
        return "not UTF-8 text"
    return str(exc)


def _check(key: str, new: str) -> str:
    new = new.strip()
    try:
        ConnectorMeta.CHECKS[key](f"{key}", new)
    except MetaError as exc:
        raise ProjectRenameError(str(exc)) from None
    return new


# ---- the plans --------------------------------------------------------------------------------
def plan_device(folder: Path, old: str, new: str) -> Plan:
    """Each `mates_device: old` of the sidecars of the folder becomes `new`."""
    new = _check(DEVICE, new)
    if new == old:
        return Plan()

    def pick(_connector: str, values: dict[str, str]) -> dict[str, str]:
        return {DEVICE: new} if values.get(DEVICE) == old else {}

    return _plan(folder, pick)


def plan_harness(
    folder: Path,
    old: str,
    new: str,
    connectors: Mapping[str, str] | None = None,
) -> Plan:
    """The harness `old` (a file name without `.yml`) is now `new`, and its connectors renamed
    as `connectors` gives (old -> new): each `mates_harness: old` of the other sidecars of the
    folder becomes `new`, and each `mates_connector` beside it that `connectors` renames gets
    the new name too. The sidecars of `old` and `new` themselves are left out."""
    new = _check(HARNESS, new)
    moves = {k: _check(CONNECTOR, v) for k, v in (connectors or {}).items() if k != v}
    if new == old and not moves:
        return Plan()

    def pick(_connector: str, values: dict[str, str]) -> dict[str, str]:
        if values.get(HARNESS) != old:
            return {}
        out: dict[str, str] = {}
        if new != old:
            out[HARNESS] = new
        partner = values.get(CONNECTOR)
        if partner is not None and partner in moves:
            out[CONNECTOR] = moves[partner]
        return out

    return _plan(folder, pick, skip=(old, new))


def plan_connector(folder: Path, harness: str, old: str, new: str) -> Plan:
    """Connector `old` of the harness `harness` (a file name without `.yml`) is now `new`: each
    `mates_connector: old` beside a `mates_harness: harness` of the other sidecars becomes
    `new`."""
    return plan_harness(folder, harness, harness, {old: new})


def plan_port(folder: Path, blocks: Collection[str], device: str, old: str, new: str) -> Plan:
    """The port `old` of the library device `device` is now `new` (System tab, HF2-08): each
    `mates_connector: old` beside a `mates_device` of one of `blocks` (the blocks whose device it
    is) becomes `new`, and each `library: device:old` (the library entry the connector came
    from) becomes `device:new`."""
    new = _check(CONNECTOR, new)
    if new == old:
        return Plan()
    names = set(blocks)
    entry_old, entry_new = f"{device}:{old}", f"{device}:{new}"

    def pick(_connector: str, values: dict[str, str]) -> dict[str, str]:
        out: dict[str, str] = {}
        if values.get(DEVICE) in names and values.get(CONNECTOR) == old:
            out[CONNECTOR] = new
        if values.get(LIBRARY) == entry_old:
            out[LIBRARY] = entry_new
        return out

    return _plan(folder, pick)


def plan_interface(
    folder: Path,
    harnesses: Collection[str],
    old: str,
    new: str,
    devices: Collection[str] | None = None,
    same: Callable[[str, str], bool] = lambda a, b: a == b,
) -> Plan:
    """The planned interface named `old` is now named `new` (System tab, HF2-10): each connector
    `interface:` that gives the same name as `old` (`same`: the comparison of names, such as
    `hds.block_verify.same_name`) in the sidecars of `harnesses` (file names without `.yml`:
    the harnesses tied to the interface) becomes `new`; with `devices`, only on connectors
    whose `mates_device` is one of them (the two blocks of the interface). An empty new name
    changes nothing (a harness keeps the name it gives)."""
    new = new.strip()
    if not new or not old or new == old or not harnesses:
        return Plan()
    ends = None if devices is None else set(devices)

    def pick(_connector: str, values: dict[str, str]) -> dict[str, str]:
        now = values.get(INTERFACE)
        if now is None or not same(now, old):
            return {}
        if ends is not None and values.get(DEVICE) not in ends:
            return {}
        return {INTERFACE: new}

    return _plan(folder, pick, only=set(harnesses))


def follow(moves: Mapping[str, str], old: str, new: str) -> dict[str, str]:
    """The connector renames `moves` (name on disk -> name now) after one more rename `old` ->
    `new`: a chain J1 -> J2 -> J3 is kept as J1 -> J3, and a rename back to the name on disk
    is dropped."""
    out = dict(moves)
    first = next((k for k, v in out.items() if v == old), old)
    out.pop(first, None)
    if first != new:
        out[first] = new
    return out


# ---- writing ----------------------------------------------------------------------------------
def apply(plan: Plan) -> list[Path]:
    """Write the plan: each sidecar atomically, with its `.bak`. Returns the files written."""
    done: list[Path] = []
    for path, text in plan.writes.items():
        if atomic_write(path, text):
            done.append(path)
    return done


def undo(plan: Plan) -> tuple[list[Path], list[Path]]:
    """Write the values of before back into the sidecars of `plan`, each value only where it
    still holds what `apply` wrote. Returns (the files written back, the files with a value
    that changed since and was left)."""
    return _swap(plan, plan.writes, plan.before, back=True)


def redo(plan: Plan) -> tuple[list[Path], list[Path]]:
    """`apply` again after `undo`: each value only where it still holds the value of before.
    Returns (the files written, the files with a value that changed since and was left)."""
    return _swap(plan, plan.before, plan.writes, back=False)


def _swap(
    plan: Plan, expect: Mapping[Path, str], write: Mapping[Path, str], back: bool
) -> tuple[list[Path], list[Path]]:
    done: list[Path] = []
    left: list[Path] = []
    for path in plan.writes:
        try:
            now = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            left.append(path)
            continue
        if now == expect[path]:  # the file is as the step left it: the whole text
            atomic_write(path, write[path])
            done.append(path)
            continue
        # changed since (a save elsewhere in the file): value by value (HF2-22)
        changes = [c.reverse() if back else c for c in plan.changes if c.path == path]
        try:
            nodes = mates_nodes(now)
        except yaml.YAMLError:
            left.append(path)
            continue
        edits: list[tuple[yaml.ScalarNode, str]] = []
        missed = False
        for c in changes:
            node = nodes.get(c.connector, {}).get(c.key)
            if node is not None and _read(now, node) == c.new:
                continue  # already the value to write
            if node is None or _read(now, node) != c.old:
                missed = True
                continue
            edits.append((node, c.new))
        if edits:
            atomic_write(path, _edited(now, edits))
            done.append(path)
        if missed:
            left.append(path)
    return done, left
