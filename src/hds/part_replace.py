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
  `OLD` is removed (it named the old part); `manufacturer` and `pn` change only when given. A
  wire holds its part number in WireViz only as the `mpn` of its one-wire cable or as its
  element of a bundle's list: there `NEW` is written and the sidecar `part_id` removed. A wire
  of a cable with several wires (one `mpn` for the whole cable), or whose cable or bundle element
  already names another part, is left as it was with the reason (`HarnessChange.refused`), so
  that no part is ever dropped (R104 TPL-10).

When `OLD` is the `mpn` of an item (HF7-03), its `pn` and sidecar `part_id` that are the part ID
of a `parts.json` record with the part number `OLD` named the old part too: they go as a `pn` or
`part_id` that was `OLD` goes (removed, the given `pn` written, or `NEW` when it is a part ID), so
that the BOM and the Production sheet never name two parts for one item. So does the sidecar
`part_id` of such a wire whose `mpn` (of its one-wire cable, its element of a bundle's list, or
of its cable) was `OLD`. Each change has its line.

`plan_replace` reads the project and lists the changes per harness first; it writes nothing.
It names the harnesses where a typed `NEW` is in no record of their `parts.json` (no part ID, no
part number): `part-number-unapproved` warns for such an item until the part is added and
picked (HF9-04; a warning that blocks no release, review entry 3 of 6.38.0).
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


def _ids_of(parts: Mapping[str, Mapping[str, Any]], number: str) -> set[str]:
    """The part IDs whose `parts.json` record has the part number `number` (HF7-03)."""
    return {
        str(pid)
        for pid, rec in parts.items()
        if isinstance(rec, Mapping) and str(rec.get("part_number") or "").strip() == number.strip()
    }


def _in(value: object, ids: Collection[str]) -> bool:
    return isinstance(value, str) and value in ids


def _was(mpn: object, wire: int, old: str) -> bool:
    """True when `mpn` (of a cable, before the replacement) gave wire `wire` the part `old`."""
    if isinstance(mpn, list):
        return 0 < wire <= len(mpn) and mpn[wire - 1] == old
    return mpn == old


def _new(v: object) -> str:
    """The new value of a change line: a field that is taken away reads `(removed)`."""
    return REMOVED if v is None else _show(v)


def _show(v: object) -> str:
    if v in (None, "", []):
        return NOT_GIVEN
    if isinstance(v, list):
        return ", ".join(str(x) if x not in (None, "") else NOT_GIVEN for x in v)
    return str(v)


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
    rep: Replacement,
    part: Mapping[str, Any] | None,
    cur: Mapping[str, Any],
    stale: Collection[str] = (),
) -> dict[str, Any]:
    """A bundle with a list of part numbers (one per wire): the wires whose `pn` or `mpn` is
    `old` get the new part. Its `pn`, `mpn` and `manufacturer` are written as lists of the
    bundle (the other wires keep theirs), each when the part gives it, as a replace of a whole
    item writes them (HF6-07: only `pn` was written, the BOM row had no MPN). A `pn` element of
    a wire whose `mpn` element is `old` and that is one of the part IDs `stale` (their record
    has the part number `old`) named the old part too (HF7-03). A list left with no value is
    taken away."""
    hits = sorted(
        {
            n
            for key in ("pn", "mpn")
            if isinstance(cur.get(key), list)
            for n, x in enumerate(cur[key])
            if x == rep.old
        }
    )
    if not hits:
        return {}
    lists = [len(v) for v in cur.values() if isinstance(v, list)]
    count = int(cur.get("wirecount") or len(cur.get("colors") or ()) or max(lists))
    if part is not None:
        fields = wireviz_part(rep.new, dict(part))
        want = {
            "pn": rep.pn or fields["pn"],
            "mpn": fields.get("mpn"),
            "manufacturer": rep.manufacturer or fields.get("manufacturer"),
        }
    else:
        want = {"mpn": rep.new, "pn": rep.pn, "manufacturer": rep.manufacturer}
    out: dict[str, Any] = {}
    mpns = cur.get("mpn")
    for key, value in want.items():
        old = cur.get(key)
        named = isinstance(old, list) and any(
            n < len(old)
            and (
                old[n] == rep.old
                or (key == "pn" and _in(old[n], stale) and _was(mpns, n + 1, rep.old))
            )
            for n in hits
        )
        if value is None and not named:
            continue  # nothing to write, and no element names the old part
        items = _bundle_list(old, count)
        for n in hits:
            items[n] = value or ""
        if not any(items):
            if old is not None:
                out[key] = None  # no wire of the bundle has a value left
        elif items != old:
            out[key] = items
    return out


def _bundle_list(value: object, count: int) -> list[str]:
    """The per-wire list of a bundle field: a list as it is (to the bundle's length), one
    value for every wire, or empty entries."""
    if isinstance(value, list):
        items = ["" if x is None else str(x) for x in value[:count]]
        return items + [""] * (count - len(items))
    if value in (None, ""):
        return [""] * count
    return [str(value)] * count


def apply_replace(
    doc: HarnessDoc,
    rep: Replacement,
    parts: Mapping[str, Mapping[str, Any]],
    refused: list[str] | None = None,
) -> list[str]:
    """Replace the part in `doc` (see the module text). Returns one line per change, each with
    its item (`connector J1: mpn EX-1 -> EX-2`); empty when the harness does not use the part.
    A wire whose part cannot be written is left as it was: its line with the reason goes to
    `refused` (when given), never to the changes."""
    part = parts.get(rep.new)
    # HF7-03: the part IDs whose record has the part number OLD name the old part too
    stale = _ids_of(parts, rep.old) - {rep.new}
    mpns = {cable: doc.cables[cable].get("mpn") for cable in doc.cables}  # before the changes
    lines: list[str] = []
    for cid in list(doc.connectors):
        lines += _replace_connector(doc, cid, rep, part, stale)
    for cable in list(doc.cables):
        cur = doc.cables[cable]
        hit = {k for k in ("mpn", "pn") if cur.get(k) == rep.old}
        if cur.get("mpn") == rep.old and _in(cur.get("pn"), stale):
            hit.add("pn")
        fields = _target(rep, part, cur, hit) if hit else _list_target(rep, part, cur, stale)
        if fields:
            lines += [
                f"cable {cable}: {k} {_show(cur.get(k))} -> {_new(v)}" for k, v in fields.items()
            ]
            doc.set_cable(cable, **fields)
    for cable, wires in list(doc.meta.wires.items()):
        for wire, wmeta in list(wires.items()):
            if not wire.isdigit():
                continue
            if wmeta.part_id == rep.old:
                _replace_wire(doc, rep, part, cable, int(wire), lines, refused)
            elif _in(wmeta.part_id, stale) and _was(mpns.get(cable), int(wire), rep.old):
                pid = rep.new if part is not None else None
                lines.append(f"wire {cable}:{wire}: sidecar part_id {wmeta.part_id} -> {_new(pid)}")
                doc.set_wire(cable, int(wire), part_id=pid)
    return lines


def _replace_connector(
    doc: HarnessDoc,
    cid: str,
    rep: Replacement,
    part: Mapping[str, Any] | None,
    stale: Collection[str],
) -> list[str]:
    """Replace the part in connector `cid` when it names `rep.old`; its change lines."""
    cur = doc.connectors[cid]
    meta = doc.meta.connector(cid)
    hit = {k for k in ("mpn", "pn") if cur.get(k) == rep.old}
    if meta.part_id == rep.old:
        hit.add("part_id")
    if cur.get("mpn") == rep.old:  # HF7-03: the own number and part ID of its record go too
        hit |= {"pn"} if _in(cur.get("pn"), stale) else set()
        hit |= {"part_id"} if _in(meta.part_id, stale) else set()
    if not hit:
        return []
    fields = _target(rep, part, cur, hit)
    lines = [f"connector {cid}: {k} {_show(cur.get(k))} -> {_new(v)}" for k, v in fields.items()]
    doc.set_connector(cid, **fields)
    pid = rep.new if part is not None else (None if "part_id" in hit else meta.part_id)
    if pid != meta.part_id:
        lines.append(f"connector {cid}: sidecar part_id {_show(meta.part_id)} -> {_new(pid)}")
        doc.meta.connectors[cid] = replace(meta, part_id=pid)
    return lines


def _replace_wire(
    doc: HarnessDoc,
    rep: Replacement,
    part: Mapping[str, Any] | None,
    cable: str,
    wire: int,
    lines: list[str],
    refused: list[str] | None,
) -> None:
    """Replace the sidecar part ID `rep.old` of one wire (see the module text)."""
    if part is not None:
        lines.append(f"wire {cable}:{wire}: sidecar part_id {rep.old} -> {rep.new}")
        doc.set_wire(cable, wire, part_id=rep.new)
        return
    why = _wire_mpn(doc, rep, cable, wire, lines)
    if why:
        if refused is not None:
            refused.append(f"wire {cable}:{wire}: part_id {rep.old} kept: {why}")
        return
    lines.append(f"wire {cable}:{wire}: sidecar part_id {rep.old} -> {REMOVED}")
    doc.set_wire(cable, wire, part_id=None)


def _slot(value: object, count: int, index: int, new: str, old: str) -> list[str] | None:
    """The per-wire list of a bundle field with `new` at `index`; None when that wire already
    has another value (a single value names the part of every wire)."""
    if value in (None, "", []):
        items = [""] * count
    elif isinstance(value, list) and len(value) == count:
        items = ["" if x is None else str(x) for x in value]
    else:
        return None
    if items[index] not in ("", old, new):
        return None
    items[index] = new
    return items


def _wire_mpn(doc: HarnessDoc, rep: Replacement, cable: str, wire: int, lines: list[str]) -> str:
    """Write `rep.new` as the WireViz mpn of the wire (R104 TPL-10): the mpn of a one-wire cable,
    the element of the wire in the list of a bundle. Returns why it cannot be written ("": it
    was written, its lines added); then nothing changes and the sidecar part ID stays."""
    cur = doc.cables.get(cable)
    hint = f"give {rep.new} a part ID in parts.json (Config > Parts) and replace by that ID"
    if cur is None:
        return f"there is no cable {cable} in the harness"
    count = int(cur.get("wirecount") or len(cur.get("colors") or ()))
    fields: dict[str, Any] = {}
    if cur.get("category") == "bundle":
        for key, value in (("mpn", rep.new), ("manufacturer", rep.manufacturer), ("pn", rep.pn)):
            if not value:
                continue
            items = _slot(cur.get(key), count, wire - 1, value, rep.old)
            if items is None:
                return (
                    f"the bundle {cable} gives wire {wire} another {key} "
                    f"({_show(cur.get(key))}); change it in the cable or {hint}"
                )
            fields[key] = items
    elif count == 1:
        if cur.get("mpn") not in (None, "", rep.old, rep.new):
            return (
                f"the cable {cable} already has the mpn {cur['mpn']}; change it in the cable "
                f"or {hint}"
            )
        fields["mpn"] = rep.new
        if rep.manufacturer:
            fields["manufacturer"] = rep.manufacturer
        if rep.pn:
            fields["pn"] = rep.pn
    else:
        return (
            f"{cable} is a {count}-wire cable and WireViz holds one mpn for the whole cable, "
            f"not one per wire; {hint}, or make {cable} a bundle"
        )
    fields = {k: v for k, v in fields.items() if v != cur.get(k)}
    lines += [f"cable {cable}: {k} {_show(cur.get(k))} -> {_show(v)}" for k, v in fields.items()]
    if fields:
        doc.set_cable(cable, **fields)
    return ""


@dataclass
class HarnessChange:
    """The changes in one harness (`lines`), and whether its files can be written."""

    harness: str
    path: Path
    lines: list[str]
    writable: bool = True
    refused: list[str] = field(default_factory=list)  # items left as they were, with the reason


def item_of(line: str) -> str:
    """The item of a change line, for the count: a wire counts with its cable."""
    head = line.split(":", 1)[0]
    return "cable " + head[5:] if head.startswith("wire ") else head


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
    # the harnesses that change where `new` is no part ID and no part number of a record of
    # their parts.json: `part-number-unapproved` warns for it until it is added and picked
    new_unlisted: list[str] = field(default_factory=list)

    def summary(self) -> str:
        r = self.replacement
        n = sum(bool(c.lines) for c in self.changes)
        items = sum(len({item_of(ln) for ln in c.lines}) for c in self.changes)
        left = sum(len(c.refused) for c in self.changes)
        if not self.changes:
            text = f"{r.old} is used in no harness of {self.folder.name or self.folder}"
        else:
            text = f"{r.old} -> {r.new}: {_count(items, 'item')} in {_count(n, 'harness')}"
        if left:
            text += f"; {_count(left, 'item')} left"
        if self.problems:
            text += f"; {_count(len(self.problems), 'harness')} cannot be read"
        return text


def _count(n: int, word: str) -> str:
    """`1 item`, `3 items`, `1 harness`, `2 harnesses` (VIS4-22: no `item(s)`)."""
    if n == 1:
        return f"1 {word}"
    return f"{n} {word}es" if word.endswith(("s", "sh", "ch", "x")) else f"{n} {word}s"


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
        refused: list[str] = []
        lines = apply_replace(doc, rep, parts, refused)
        if not lines and not refused:
            plan.unused += 1
            continue
        if lines and rep.new not in parts and not _ids_of(parts, rep.new):
            plan.new_unlisted.append(stem)
        writable = can_write(path, meta_path_for(path))
        plan.changes.append(HarnessChange(stem, path, lines, writable, refused))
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
        if (pick is not None and change.harness not in pick) or not change.lines:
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
    "item_of",
    "plan_replace",
    "write_replace",
]
