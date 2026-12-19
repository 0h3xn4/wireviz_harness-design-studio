# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Replace a part number in every harness of a project (roadmap R99, the BOM step): a generic
part of the materials list (R98) by the actual part, once the buy has chosen it.

`OLD` is the part as the parts list of the project names it (`hds.project_parts`): a WireViz
`mpn`, a WireViz `pn` (the part ID that a pick writes) or a sidecar `part_id`. Each connector and
cable whose `mpn` or `pn` is `OLD` (one element of a bundle's list too), each connector whose
sidecar `part_id` is `OLD` and each wire whose sidecar `part_id` is `OLD` changes:

- `NEW` is a part ID of the reviewed `parts.json` of the harness: the WireViz `pn` becomes `NEW`,
  `mpn` and `manufacturer` those of the record (`hds.drc.parts.wireviz_part`), and the sidecar
  `part_id` `NEW`;
- else `NEW` is the manufacturer part number: `mpn` becomes `NEW`; a `pn` or `part_id` that was
  `OLD` is removed (it named the old part); `manufacturer` and `pn` change only when given.

`plan_replace` reads the project and lists the changes per harness first; it writes nothing.
`write_replace` writes each harness of the plan once, through `HarnessDoc.save` (the `.yml` and
its sidecar as one step, each old file kept as `.bak`). A file that cannot be written is not
touched and is named with the reason; the others are still written. The Workbench changes the
open harness through its store instead, in one undo step (`apply_replace`).

    plan = plan_replace(folder, "FS-GEN-MD09-F", "FS-MD09-F")
    result = write_replace(plan)"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from hds.adapter import config_for
from hds.config import ConfigError, reviewed_parts
from hds.drc.parts import wireviz_part
from hds.files import can_write
from hds.library_users import harness_files
from hds.meta import meta_path_for
from hds.project_parts import project_config_dir
from hds.yaml_writer import HarnessDoc

PART_FIELDS = ("pn", "manufacturer", "mpn")
REMOVED = "(removed)"
NOT_GIVEN = "(not given)"


class ReplaceError(ValueError):
    """The replacement cannot be planned (an empty part number, the same part twice)."""


@dataclass(frozen=True)
class Replacement:
    """What replaces `old`: the part number `new`, and the `manufacturer` and `pn` to write
    (None: not given)."""

    old: str
    new: str
    manufacturer: str | None = None
    pn: str | None = None

    def __post_init__(self) -> None:
        if not self.old.strip() or not self.new.strip():
            raise ReplaceError("Give the part number to replace and the one that replaces it.")
        if self.old.strip() == self.new.strip():
            raise ReplaceError(f"{self.old} would replace itself; give another part number.")


def _show(v: object) -> str:
    if v in (None, "", []):
        return NOT_GIVEN
    return ", ".join(str(x) for x in v) if isinstance(v, list) else str(v)


def _target(
    rep: Replacement, part: Mapping[str, Any] | None, cur: Mapping[str, Any], hit: set[str]
) -> dict[str, Any]:
    """The new WireViz part fields of one item whose fields `hit` (of `mpn`, `pn`, `part_id`)
    named the old part; None removes a field."""
    out: dict[str, Any] = {}
    if part is not None:
        fields = wireviz_part(rep.new, dict(part))
        out["pn"] = rep.pn or fields["pn"]
        if "mpn" in fields:
            out["mpn"] = fields["mpn"]
        elif "mpn" in hit:
            out["mpn"] = None
        if rep.manufacturer or "manufacturer" in fields:
            out["manufacturer"] = rep.manufacturer or fields["manufacturer"]
    else:
        out["mpn"] = rep.new
        if rep.manufacturer:
            out["manufacturer"] = rep.manufacturer
        if rep.pn:
            out["pn"] = rep.pn
        elif "pn" in hit:
            out["pn"] = None
    return {k: v for k, v in out.items() if v != cur.get(k)}


def _list_target(
    rep: Replacement, part: Mapping[str, Any] | None, cur: Mapping[str, Any]
) -> dict[str, Any]:
    """A bundle with a list of part numbers (one per wire): the elements that are `old`."""
    out: dict[str, Any] = {}
    new_mpn = rep.new if part is None else wireviz_part(rep.new, dict(part)).get("mpn")
    for key, value in (("mpn", new_mpn), ("pn", rep.pn or (rep.new if part else None))):
        old = cur.get(key)
        if isinstance(old, list) and rep.old in old:
            out[key] = [value if x == rep.old else x for x in old]
    return out


def apply_replace(
    doc: HarnessDoc, rep: Replacement, parts: Mapping[str, Mapping[str, Any]]
) -> list[str]:
    """Replace the part in `doc` (see the module text). Returns one line per change, each with
    its item (`connector J1: mpn EX-1 -> EX-2`); empty when the harness does not use the part."""
    part = parts.get(rep.new)
    lines: list[str] = []
    for cid in list(doc.connectors):
        cur = doc.connectors[cid]
        meta = doc.meta.connector(cid)
        hit = {k for k in ("mpn", "pn") if cur.get(k) == rep.old}
        if meta.part_id == rep.old:
            hit.add("part_id")
        if not hit:
            continue
        fields = _target(rep, part, cur, hit)
        lines += [
            f"connector {cid}: {k} {_show(cur.get(k))} -> {_show(v)}" for k, v in fields.items()
        ]
        doc.set_connector(cid, **fields)
        pid = rep.new if part is not None else (None if "part_id" in hit else meta.part_id)
        if pid != meta.part_id:
            lines.append(f"connector {cid}: sidecar part_id {_show(meta.part_id)} -> {_show(pid)}")
            doc.meta.connectors[cid] = replace(meta, part_id=pid)
    for cable in list(doc.cables):
        cur = doc.cables[cable]
        hit = {k for k in ("mpn", "pn") if cur.get(k) == rep.old}
        fields = _target(rep, part, cur, hit) if hit else _list_target(rep, part, cur)
        if fields:
            lines += [
                f"cable {cable}: {k} {_show(cur.get(k))} -> {_show(v)}" for k, v in fields.items()
            ]
            doc.set_cable(cable, **fields)
    new_pid = rep.new if part is not None else None
    for cable, wires in list(doc.meta.wires.items()):
        for wire, wmeta in list(wires.items()):
            if wmeta.part_id == rep.old and wire.isdigit():
                lines.append(f"wire {cable}:{wire}: sidecar part_id {rep.old} -> {_show(new_pid)}")
                doc.set_wire(cable, int(wire), part_id=new_pid)
    return lines


@dataclass
class HarnessChange:
    """The changes in one harness (`lines`), and whether its files can be written."""

    harness: str
    path: Path
    lines: list[str]
    writable: bool = True


@dataclass
class ReplacePlan:
    """The replacement in the harnesses of `folder`: those that change, the number that do not
    use the part, and those that cannot be read (file, reason). `new_is_part` names the
    harnesses where `new` is a part ID of their `parts.json`."""

    folder: Path
    replacement: Replacement
    changes: list[HarnessChange] = field(default_factory=list)
    unused: int = 0
    problems: list[tuple[Path, str]] = field(default_factory=list)
    new_is_part: list[str] = field(default_factory=list)

    def summary(self) -> str:
        r = self.replacement
        n = len(self.changes)
        items = sum(len({ln.split(":", 1)[0] for ln in c.lines}) for c in self.changes)
        if not n:
            text = f"{r.old} is used in no harness of {self.folder.name or self.folder}"
        else:
            text = f"{r.old} -> {r.new}: {items} items in {n} harness(es)"
        if self.problems:
            text += f"; {len(self.problems)} harness(es) cannot be read"
        return text


def doc_parts(doc: HarnessDoc, folder: Path) -> dict[str, dict[str, Any]]:
    """The reviewed parts of the config of a harness of the project (its kind folder); empty
    when there is none or it cannot be read."""
    try:
        return reviewed_parts(config_for(project_config_dir(folder), doc.meta))
    except (ConfigError, OSError):
        return {}


def plan_replace(
    folder: str | Path,
    rep: Replacement,
    docs: Mapping[str, HarnessDoc] | None = None,
) -> ReplacePlan:
    """What the replacement changes in each harness of `folder`; nothing is written. `docs`
    gives the document to read in place of the file (the open harness, by name without
    `.yml`)."""
    root = Path(folder)
    plan = ReplacePlan(root, rep)
    docs = docs or {}
    for path in harness_files(root):
        stem = path.name.removesuffix(".yml")
        try:
            doc = docs[stem].copy() if stem in docs else HarnessDoc.load(path)
        except (OSError, ValueError) as exc:
            plan.problems.append((path, str(exc)))
            continue
        parts = doc_parts(doc, root)
        if rep.new in parts:
            plan.new_is_part.append(stem)
        lines = apply_replace(doc, rep, parts)
        if not lines:
            plan.unused += 1
            continue
        writable = can_write(path, meta_path_for(path))
        plan.changes.append(HarnessChange(stem, path, lines, writable))
    return plan


@dataclass
class ReplaceResult:
    """What `write_replace` did: the harnesses written (with their lines) and those left with
    the reason."""

    written: list[tuple[str, list[str]]] = field(default_factory=list)
    left: list[tuple[str, str]] = field(default_factory=list)


def write_replace(
    plan: ReplacePlan,
    pick: Collection[str] | None = None,
    skip: Mapping[str, str] | None = None,
) -> ReplaceResult:
    """Write the harnesses of `plan` (`pick`: only these), each once with its `.bak`. `skip`
    names harnesses not to touch and why (the open harness, changed through the store). A file
    that cannot be written is left with the reason; the others are still written."""
    result = ReplaceResult()
    skip = skip or {}
    for change in plan.changes:
        if pick is not None and change.harness not in pick:
            continue
        if change.harness in skip:
            result.left.append((change.harness, skip[change.harness]))
            continue
        if not can_write(change.path, meta_path_for(change.path)):
            result.left.append((change.harness, "the file or its folder cannot be written"))
            continue
        try:
            doc = HarnessDoc.load(change.path)
            lines = apply_replace(doc, plan.replacement, doc_parts(doc, plan.folder))
            if lines:
                doc.save(change.path)
        except (OSError, ValueError) as exc:
            result.left.append((change.harness, str(exc)))
            continue
        result.written.append((change.harness, lines))
    return result


__all__ = [
    "HarnessChange",
    "ReplaceError",
    "ReplacePlan",
    "ReplaceResult",
    "Replacement",
    "apply_replace",
    "doc_parts",
    "plan_replace",
    "write_replace",
]
