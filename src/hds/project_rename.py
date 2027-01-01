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
  block or a subsystem was renamed in `system.blocks.yaml`), and so does the key `old` of
  `devices` in `config/naming.json` (and in `config/kinds/<KIND>/naming.json`), matched as the
  rules match it (`hds.signal_names.device_key`), so that the endings and prefixes of the device
  follow it (HF3-21). The key is a JSON span edit: the rest of the file stays as it is. A key
  that the file has already for the new name is left (`Plan.kept`).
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

import json
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from hds.drc import CHECK_FIELDS
from hds.files import atomic_write, write_files
from hds.meta import ConnectorMeta, MetaError, meta_from_text
from hds.types_edit import _scalar, _value, sidecars

SIDECAR_SUFFIX = ".meta.yaml"
DEVICE, HARNESS, CONNECTOR = "mates_device", "mates_harness", "mates_connector"
LIBRARY, INTERFACE = "library", "interface"
KEYS = (DEVICE, HARNESS, CONNECTOR, LIBRARY, INTERFACE)
# the `key` of a `Change` of a device name in `devices` of naming.json (HF3-21)
NAMING_DEVICES = "devices"
NAMING_NAME = "naming.json"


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
        if self.key == NAMING_DEVICES:
            return f"{naming_label(self.path)}: devices {self.old} -> {self.new}"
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
    kept: list[str] = field(default_factory=list)  # values left as they are, one line each
    notes: list[str] = field(default_factory=list)  # what else the change does, one line each
    # how a change of a whole list (`harness.implements`, `IMPLEMENTS`) is written into a
    # sidecar text that changed since: (path, text, ids) -> text (`hds.block_tie`, V645-R-03)
    list_writer: Callable[[Path, str, Sequence[str]], str] | None = None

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
        return (
            [c.text() for c in self.changes]
            + [f"{line} (not read, left as it is)" for line in self.unreadable]
            + [f"{line} (left as it is)" for line in self.kept]
            + self.notes
        )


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


def naming_label(path: Path) -> str:
    """`naming.json`, or `kinds/FM/naming.json` for the file of a harness kind."""
    if path.parent.parent.name == "kinds":
        return f"kinds/{path.parent.name}/{path.name}"
    return path.name


def naming_files(folder: Path) -> list[Path]:
    """The `naming.json` files of the config folder of `folder`: the base file, then the file
    of each harness kind (`config/kinds/<KIND>/naming.json`), the ones that are there."""
    config = Path(folder) / "config"
    out = [config / NAMING_NAME] if (config / NAMING_NAME).is_file() else []
    kinds = config / "kinds"
    if kinds.is_dir():
        out += sorted(p for p in kinds.glob(f"*/{NAMING_NAME}") if p.is_file())
    return out


def naming_nodes(text: str) -> dict[str, yaml.ScalarNode]:
    """Device name -> the YAML node of its key in `devices` of the naming.json `text` (JSON is
    YAML, so the nodes give the span of each key). Raises `yaml.YAMLError`."""
    root = yaml.compose(text, Loader=yaml.SafeLoader)
    if not isinstance(root, yaml.MappingNode):
        return {}
    for key, value in root.value:
        if getattr(key, "value", None) == NAMING_DEVICES and isinstance(value, yaml.MappingNode):
            return {str(k.value): k for k, _v in value.value if isinstance(k, yaml.ScalarNode)}
    return {}


def _edited_json(text: str, edits: Sequence[tuple[yaml.ScalarNode, str]]) -> str:
    """`text` (JSON) with each key node replaced by the JSON text of its new name."""
    changed = text
    for node, new in sorted(edits, key=lambda e: e[0].start_mark.index, reverse=True):
        start, end = node.start_mark.index, node.end_mark.index
        changed = changed[:start] + json.dumps(new, ensure_ascii=False) + changed[end:]
    return changed


def _plan_naming(plan: Plan, folder: Path, old: str, new: str) -> None:
    """Add to `plan` the key of `devices` of each naming.json of the folder that names `old`
    (HF3-21)."""
    from hds.signal_names import device_key

    for path in naming_files(folder):
        try:
            text = path.read_text(encoding="utf-8")
            nodes = naming_nodes(text)
        except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
            plan.unreadable.append(f"{naming_label(path)}: {_reason(exc)}")
            continue
        found = [name for name in nodes if device_key(name) == device_key(old)]
        if not found or found == [new]:
            continue
        taken = [n for n in nodes if device_key(n) == device_key(new) and n not in found]
        if taken:
            plan.kept.append(
                f"{naming_label(path)}: devices has {taken[0]} already; {found[0]} stays"
            )
            continue
        names = [name for name in found if name != new]
        plan.changes += [Change(path, "", NAMING_DEVICES, name, new) for name in names]
        edits = [(nodes[name], new) for name in names]
        plan.before[path] = text
        plan.writes[path] = _edited_json(text, edits)


def _read(text: str, node: yaml.ScalarNode) -> str:
    value = yaml.safe_load(_value(text, node))
    return "" if value is None else str(value)


def _plan(
    folder: Path,
    pick: Callable[[str, dict[str, str]], dict[str, str]],
    skip: tuple[str, ...] = (),
    only: Collection[str] | None = None,
    needle: str = "",
) -> Plan:
    """The plan of the folder: `pick(connector, values) -> {key: new}` gives the values of one
    connector to change (`values`: key -> the text of the value). `only`: the harnesses (file
    names without `.yml`) whose sidecars are read (None: all). `needle`: a value that `pick`
    needs to find in a sidecar before it changes anything there; a sidecar whose text cannot
    hold it is not parsed (LAG2-03: each rename parsed every sidecar of the folder)."""
    plan = Plan()
    for path in sidecars(Path(folder)):
        stem = path.name.removesuffix(SIDECAR_SUFFIX)
        if stem in skip or (only is not None and stem not in only):
            continue
        try:
            text = path.read_text(encoding="utf-8")
            if needle and not _may_hold(text, needle):
                continue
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


def _may_hold(text: str, value: str) -> bool:
    """False when no YAML scalar of `text` can be `value`: the value is not in the text as it
    is, and nothing could spell it otherwise (an escape or a line join of a double-quoted
    scalar needs a backslash, a quote in a single-quoted one is written twice, and a line
    break in a scalar folds into a space)."""
    return value in text or "\\" in text or "'" in value or " " in value or not value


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

    plan = _plan(folder, pick)
    _plan_naming(plan, Path(folder), old, new)
    _stale_note(plan)
    return plan


CHECK_KEYS = CHECK_FIELDS  # the ICD check record of a connector (only a person writes it)
MAX_NAMED = 6  # the connectors of a note named one by one


def checked_connectors(text: str) -> set[str]:
    """The connectors of the sidecar text that hold an ICD check record (one of
    `CHECK_KEYS`). Raises `yaml.YAMLError`."""
    root = yaml.compose(text, Loader=yaml.SafeLoader)
    out: set[str] = set()
    if not isinstance(root, yaml.MappingNode):
        return out
    for key, value in root.value:
        if getattr(key, "value", None) != "connectors" or not isinstance(value, yaml.MappingNode):
            continue
        for ck, cv in value.value:
            if isinstance(cv, yaml.MappingNode) and any(
                getattr(fk, "value", None) in CHECK_KEYS for fk, _fv in cv.value
            ):
                out.add(str(ck.value))
    return out


def _stale_note(plan: Plan) -> None:
    """E2E-S-05: `mates_device` is in the hash of the ICD check record of a connector
    (`hds.drc.connector_hash`), so a renamed block makes the record of each of its connectors
    stale (`connector-check-stale`, a release blocker). The plan says so and names them, as the
    port rename does."""
    named: list[str] = []
    for path, text in plan.before.items():
        try:
            checked = checked_connectors(text)
        except yaml.YAMLError:
            continue
        stem = path.name.removesuffix(SIDECAR_SUFFIX)
        named += [
            f"{stem} {c.connector}"
            for c in plan.changes
            if c.path == path and c.key == DEVICE and c.connector in checked
        ]
    if not named:
        return
    shown = ", ".join(named[:MAX_NAMED])
    if len(named) > MAX_NAMED:
        shown += f" and {len(named) - MAX_NAMED} more"
    what = "1 connector has" if len(named) == 1 else f"{len(named)} connectors have"
    plan.notes.append(
        f"Note: {what} an ICD check record ({CHECK_KEYS[0]}) that goes stale with the new name "
        f"({shown}): check them against the ICD again before a release (connector-check-stale)."
    )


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

    return _plan(folder, pick, skip=(old, new), needle=old)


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


# ---- requirement IDs (HF2-04, HF2-15) ----------------------------------------------------------
REQS = "reqs"


def _req_files(folder: Path) -> list[Path]:
    """The files of the project folder that name requirement IDs: the harness sidecars and the
    block diagram."""
    from hds.blocks import FILE_NAME

    blocks = Path(folder) / FILE_NAME
    return [*sidecars(Path(folder)), *([blocks] if blocks.is_file() else [])]


_ReqNode = tuple[tuple[str, ...], yaml.ScalarNode, yaml.SequenceNode]


def _req_nodes(node: yaml.Node, where: tuple[str, ...] = ()) -> list[_ReqNode]:
    """(the keys down to it, the node, its list) of each ID in a list `reqs` in the YAML tree
    `node`."""
    out: list[_ReqNode] = []
    if isinstance(node, yaml.MappingNode):
        for key, value in node.value:
            name = str(getattr(key, "value", ""))
            if name == REQS and isinstance(value, yaml.SequenceNode):
                out += [(where, v, value) for v in value.value if isinstance(v, yaml.ScalarNode)]
            else:
                out += _req_nodes(value, (*where, name))
    elif isinstance(node, yaml.SequenceNode):
        for item in node.value:
            pairs = item.value if isinstance(item, yaml.MappingNode) else []
            ident = next((str(v.value) for k, v in pairs if getattr(k, "value", None) == "id"), "")
            out += _req_nodes(item, (*where, ident))
    return out


def _req_place(path: Path, where: tuple[str, ...]) -> str:
    """Where an ID is named, for a person: `W101` (the harness), `W101 OBC_J1`, `block PCDU`,
    `interface IF-1`."""
    if path.name.endswith(SIDECAR_SUFFIX):
        harness = path.name.removesuffix(SIDECAR_SUFFIX)
        inner = [w for w in where[1:] if w] if where and where[0] != "harness" else []
        return " ".join([harness, *inner[:2]])
    kind = {"blocks": "block", "interfaces": "interface", "subsystems": "subsystem"}
    if len(where) >= 2 and where[0] in kind:
        return f"{kind[where[0]]} {where[1]}"
    return path.name


def requirement_users(folder: Path, rid: str) -> list[str]:
    """Where the project folder names the requirement `rid`: each harness and each block or
    interface of the block diagram once (`_req_place`), in the order of the files. A file that
    cannot be read is left out."""
    out: list[str] = []
    for path in _req_files(folder):
        try:
            text = path.read_text(encoding="utf-8")
            nodes = _req_nodes(
                yaml.compose(text, Loader=yaml.SafeLoader) or yaml.MappingNode("", [])
            )
        except (OSError, UnicodeDecodeError, yaml.YAMLError):
            continue
        for where, node, _list in nodes:
            if _read(text, node) == rid:
                place = _req_place(path, where)
                if path.name.endswith(SIDECAR_SUFFIX):
                    place = path.name.removesuffix(SIDECAR_SUFFIX)
                if place not in out:
                    out.append(place)
    return out


def plan_requirement(folder: Path, old: str, new: str) -> Plan:
    """Each ID `old` in a list `reqs` of the sidecars and of the block diagram of the folder
    becomes `new` (an ID renamed in Design > Requirements…). A list that holds `new` already is
    left as it is (an ID once per list) and listed in `Plan.kept`. The key of each change is
    `reqs`, its connector the place (`_req_place`)."""
    new = new.strip()
    if not new or "," in new:
        raise ProjectRenameError(f"{new!r} cannot be a requirement ID.")
    plan = Plan()
    for path in _req_files(folder):
        try:
            text = path.read_text(encoding="utf-8")
            nodes = _req_nodes(
                yaml.compose(text, Loader=yaml.SafeLoader) or yaml.MappingNode("", [])
            )
        except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
            plan.unreadable.append(f"{path.name}: {_reason(exc)}")
            continue
        edits = []
        for where, node, items in nodes:
            if _read(text, node) != old:
                continue
            if any(_read(text, v) == new for v in items.value if isinstance(v, yaml.ScalarNode)):
                plan.kept.append(f"{path.name}: {_req_place(path, where)} names {new} already")
                continue
            edits.append((where, node))
        if not edits:
            continue
        changed = text
        for where, node in sorted(edits, key=lambda e: e[1].start_mark.index, reverse=True):
            changed = (
                changed[: node.start_mark.index] + _scalar(new) + changed[node.end_mark.index :]
            )
            plan.changes.insert(0, Change(path, _req_place(path, where), REQS, old, new))
        plan.before[path] = text
        plan.writes[path] = changed
    return plan


# ---- writing ----------------------------------------------------------------------------------
def apply(plan: Plan) -> list[Path]:
    """Write the plan: all sidecars as one step, each with its `.bak`; after a failure none of
    them is changed (`hds.files.write_files`, CHK-B02: a rename half done left the project at
    odds with itself). Raises `hds.files.PairError`. Returns the files written."""
    return write_files(plan.writes)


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
        # the list harness.implements of a link id or a Tie by id: as one value (V645-R-03)
        lists = [c for c in changes if (c.connector, c.key) == IMPLEMENTS]
        changes = [c for c in changes if (c.connector, c.key) != IMPLEMENTS]
        naming = any(c.key == NAMING_DEVICES for c in changes)
        try:
            nodes = mates_nodes(now) if not naming else {"": naming_nodes(now)}
        except yaml.YAMLError:
            left.append(path)
            continue
        edits: list[tuple[yaml.ScalarNode, str]] = []
        missed = False
        for c in changes:
            if naming:  # the key itself is the value
                if c.new in nodes[""] and c.old not in nodes[""]:
                    continue  # already the name to write
                node = nodes[""].get(c.old)
            else:
                node = nodes.get(c.connector, {}).get(c.key)
            if node is not None and _read(now, node) == c.new:
                continue  # already the value to write
            if node is None or _read(now, node) != c.old:
                missed = True
                continue
            edits.append((node, c.new))
        out = (_edited_json if naming else _edited)(now, edits) if edits else now
        out, missed_list = _implements_swapped(path, out, lists, plan.list_writer)
        if out != now:
            atomic_write(path, out)
            done.append(path)
        if missed or missed_list:
            left.append(path)
    return done, left


#: (connector, key) of the changes of `hds.block_tie`: the list `harness.implements`
IMPLEMENTS = ("harness", "implements")


def _implements_swapped(
    path: Path,
    text: str,
    changes: Sequence[Change],
    writer: Callable[[Path, str, Sequence[str]], str] | None,
) -> tuple[str, bool]:
    """`text` with each change of `harness.implements` made by `writer` where the list still
    holds the old value (the ids joined by ", "), and whether one was missed (the list holds
    neither, or there is no writer). The undo of a new link id left the sidecar as it was once
    anything else in it had changed (V645-R-03)."""
    missed = False
    for c in changes:
        if writer is None:
            missed = True
            continue
        try:
            ids = ", ".join(meta_from_text(path, text).harness.implements)
            if ids == c.new:
                continue  # already the list to write
            if ids != c.old:
                missed = True
                continue
            text = writer(path, text, [i for i in c.new.split(", ") if i])
        except MetaError:
            missed = True
    return text, missed
