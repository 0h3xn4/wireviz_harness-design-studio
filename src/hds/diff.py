# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The difference of two harnesses (`harness-design-studio diff OLD NEW`).

Both harnesses come from `hds.adapter` (that is, from `wireviz.parse()`) with their sidecars.
Each one is put flat as (kind, id) -> {field: value}: the WireViz connectors, pins, cables,
wires, connections and mates, the harness metadata, and the sidecar records. Two flat forms
give the objects that are added, removed or changed, with the old and the new value of each
changed field. Nothing here reads WireViz YAML itself.

A baseline can be a file, or a file of a Git revision (`REV:PATH`, read with the local
`git show`, see `hds.git_show`)."""

from __future__ import annotations

import dataclasses
import json
import re
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

import yaml

from hds.adapter import HarnessView, load_harness, load_harness_text
from hds.meta import Meta, MetaError, load_yaml, located, meta_path_for, yaml_error
from hds.pin_rows import natural_key

Flat = dict[tuple[str, str], dict[str, Any]]

#: The kinds of object, in the order of the report.
KINDS = (
    "harness",
    "connector",
    "pin",
    "cable",
    "wire",
    "connection",
    "mate",
    "sidecar harness",
    "sidecar connector",
    "sidecar pin",
    "sidecar wire",
    "waiver",
    "change",
    "layout",
)

#: The WireViz attributes of a connector and of a cable that the diff compares (pins, pin
#: labels, wires, gauge and length are objects or fields of their own).
CONNECTOR_FIELDS = (
    "type",
    "subtype",
    "category",
    "style",
    "pincount",
    "manufacturer",
    "mpn",
    "supplier",
    "spn",
    "pn",
    "color",
    "notes",
    "image",
    "loops",
    "hide_disconnected_pins",
    "ignore_in_bom",
    "additional_components",
)
CABLE_FIELDS = (
    "category",
    "type",
    "wirecount",
    "shield",
    "color",
    "color_code",
    "manufacturer",
    "mpn",
    "supplier",
    "spn",
    "pn",
    "notes",
    "image",
    "ignore_in_bom",
    "additional_components",
)
HARNESS_PARTS = ("metadata", "options", "tweak", "additional_bom_items")
#: The part data that WireViz takes as a list, one per wire, for a bundle: a list of one (a
#: bundle of one wire) is compared as its value, as a file of HDS 6.43 holds it (V645-R-05).
PART_LISTS = ("manufacturer", "mpn", "supplier", "spn", "pn")
#: The keys that make a WireViz harness file (one of them at least, V645-R-04).
HARNESS_KEYS = ("connectors", "cables", "connections")

_DRIVE = re.compile(r"^[A-Za-z]:[\\/]")  # C:\ or C:/ is a Windows path, not REV:PATH


@dataclass(frozen=True)
class FieldChange:
    name: str
    old: Any
    new: Any


@dataclass(frozen=True)
class ObjectChange:
    kind: str
    id: str
    change: str  # "added" | "removed" | "changed"
    fields: tuple[FieldChange, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "id": self.id,
            "change": self.change,
            "fields": [{"name": f.name, "old": f.old, "new": f.new} for f in self.fields],
        }


@dataclass
class HarnessDiff:
    old: str  # what the old harness is, for the report ("HEAD~1:harness.yml")
    new: str
    changes: list[ObjectChange] = field(default_factory=list)

    @property
    def equal(self) -> bool:
        return not self.changes

    def counts(self) -> dict[str, int]:
        kinds = ("added", "removed", "changed")
        return {k: sum(c.change == k for c in self.changes) for k in kinds}

    def to_dict(self) -> dict[str, Any]:
        return {
            "old": self.old,
            "new": self.new,
            "equal": self.equal,
            "counts": self.counts(),
            "changes": [c.to_dict() for c in self.changes],
        }

    def to_text(self) -> str:
        lines = [f"Harness diff: {self.old} -> {self.new}"]
        if self.equal:
            lines.append("The harnesses are equal.")
            return "\n".join(lines)
        n = self.counts()
        lines.append(f"{n['added']} added, {n['removed']} removed, {n['changed']} changed")
        kind = None
        for c in self.changes:
            if c.kind != kind:
                kind = c.kind
                lines += ["", f"{kind}:"]
            lines.append(f"  {c.change:<8} {c.id}")
            for f in c.fields:
                if c.change == "changed":
                    lines.append(f"      {f.name}: {_show(f.old)} -> {_show(f.new)}")
                else:
                    value = f.new if c.change == "added" else f.old
                    lines.append(f"      {f.name}: {_show(value)}")
        return "\n".join(lines)


# ---- the flat form ------------------------------------------------------------------------------
def _plain(v: Any) -> Any:
    """A value as JSON can hold it (WireViz holds dataclasses, enums and numbers)."""
    if v is None or isinstance(v, (bool, int, str)):
        return v
    if isinstance(v, float):
        return int(v) if v.is_integer() else v
    if dataclasses.is_dataclass(v) and not isinstance(v, type):
        return {f.name: _plain(getattr(v, f.name)) for f in dataclasses.fields(v)}
    if isinstance(v, dict):
        return {str(k): _plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    return str(v)


def _empty(v: Any) -> bool:
    return v is None or v == [] or v == {} or v is False


def _record(values: dict[str, Any]) -> dict[str, Any]:
    """Only the fields that hold a value: a field that is absent and one that is empty are equal."""
    out = {k: _plain(v) for k, v in values.items()}
    return {k: v for k, v in out.items() if not _empty(v)}


def _with_unit(value: Any, unit: str | None) -> str | None:
    if value is None:
        return None
    text = str(_plain(value))
    return f"{text} {unit}" if unit else text


def _end(connector: str | None, pin: str | None) -> str:
    if connector is None:
        return "-"
    return connector if pin is None else f"{connector}:{pin}"


def flatten(view: HarnessView) -> Flat:
    """The harness and its sidecar as (kind, id) -> {field: value}."""
    h = view.harness
    flat: Flat = {}
    for part in HARNESS_PARTS:
        value = _plain(getattr(h, part, None))
        if isinstance(value, dict):
            rec = _record(value)
        else:
            rec = _record({"items": value})
        if rec:
            flat[("harness", part)] = rec
    for cv in view.connectors():
        c = h.connectors[cv.id]
        flat[("connector", cv.id)] = _record({k: getattr(c, k, None) for k in CONNECTOR_FIELDS})
        colours = {str(p): col for p, col in zip(c.pins, c.pincolors, strict=False)}
        for p in cv.pins:
            flat[("pin", f"{cv.id}:{p}")] = _record(
                {"label": cv.signals.get(p), "colour": colours.get(p)}
            )
    for cab in view.cables():
        c = h.cables[cab.id]
        rec = {k: getattr(c, k, None) for k in CABLE_FIELDS}
        for k in PART_LISTS:  # `pn: [FS-W26]` of a bundle of one wire is `pn: FS-W26`
            value = rec.get(k)
            if isinstance(value, (list, tuple)) and len(value) == 1:
                rec[k] = value[0]
        rec["gauge"] = _with_unit(cab.gauge, cab.gauge_unit)
        rec["length"] = _with_unit(cab.length, cab.length_unit)
        flat[("cable", cab.id)] = _record(rec)
        numbers = [str(n) for n in range(1, cab.wirecount + 1)] + (["s"] if cab.shield else [])
        for n in numbers:
            i = int(n) - 1 if n.isdigit() else -1
            flat[("wire", f"{cab.id}:{n}")] = _record(
                {
                    "colour": cab.colors[i] if 0 <= i < len(cab.colors) else None,
                    "label": cab.wirelabels[i] if 0 <= i < len(cab.wirelabels) else None,
                }
            )
    ends: dict[str, list[str]] = {}
    for w in view.wires():
        a, b = _end(w.from_connector, w.from_pin), _end(w.to_connector, w.to_pin)
        ends.setdefault(w.id, []).append(f"{a} -> {b}")
    for wid, items in ends.items():
        flat[("connection", wid)] = {"ends": sorted(items)}
    for mate in h.mates:
        m = _plain(mate)
        a = _end(m["from_name"], None if m.get("from_pin") is None else str(m["from_pin"]))
        b = _end(m["to_name"], None if m.get("to_pin") is None else str(m["to_pin"]))
        flat[("mate", f"{a} -> {b}")] = _record({"shape": m.get("shape")})
    _flatten_meta(flat, view.meta)
    return flat


def _flatten_meta(flat: Flat, meta: Meta) -> None:
    data = meta.to_dict()
    if data.get("harness"):
        flat[("sidecar harness", "harness")] = data["harness"]
    for cid, rec in data.get("connectors", {}).items():
        flat[("sidecar connector", cid)] = rec
    for kind, key in (("sidecar pin", "pins"), ("sidecar wire", "wires")):
        for owner, items in data.get(key, {}).items():
            for n, rec in items.items():
                flat[(kind, f"{owner}:{n}")] = rec
    for i, w in enumerate(data.get("waivers", [])):
        wid = f"{w['rule_id']} @ {w['target']}"
        if ("waiver", wid) in flat:
            wid = f"{wid} #{i + 1}"
        flat[("waiver", wid)] = {"reason": w["reason"]}
    for rec in data.get("changes", []):  # the change register (R110), by version
        flat[("change", rec["version"])] = {k: v for k, v in rec.items() if k != "version"}
    for cid, pos in data.get("layout", {}).items():
        flat[("layout", cid)] = pos


# ---- the comparison -----------------------------------------------------------------------------


def compare(old: Flat, new: Flat, old_name: str = "old", new_name: str = "new") -> HarnessDiff:
    """The objects of `new` that are not in `old` (added), those of `old` that are not in `new`
    (removed), and those whose fields differ (changed)."""
    changes: list[ObjectChange] = []
    for key in sorted(
        old.keys() | new.keys(), key=lambda k: (KINDS.index(k[0]), natural_key(k[1]))
    ):
        kind, oid = key
        if key not in old:
            fields = tuple(FieldChange(n, None, v) for n, v in new[key].items())
            changes.append(ObjectChange(kind, oid, "added", fields))
        elif key not in new:
            fields = tuple(FieldChange(n, v, None) for n, v in old[key].items())
            changes.append(ObjectChange(kind, oid, "removed", fields))
        else:
            a, b = old[key], new[key]
            names = list(a) + [n for n in b if n not in a]
            fields = tuple(
                FieldChange(n, a.get(n), b.get(n)) for n in names if a.get(n) != b.get(n)
            )
            if fields:
                changes.append(ObjectChange(kind, oid, "changed", fields))
    return HarnessDiff(old_name, new_name, changes)


def diff_views(old: HarnessView, new: HarnessView, old_name: str, new_name: str) -> HarnessDiff:
    return compare(flatten(old), flatten(new), old_name, new_name)


def _show(v: Any) -> str:
    if v is None:
        return "(none)"
    if isinstance(v, str):
        return v if v.strip() == v and v else json.dumps(v, ensure_ascii=False)
    return json.dumps(v, ensure_ascii=False)


# ---- reading a baseline -------------------------------------------------------------------------
def fields_text(change: ObjectChange) -> str:
    """The fields of one change in one line (File > Compare with file…): `name: old -> new` for a
    change, `name: value` for an object added or removed."""
    out = []
    for f in change.fields:
        if change.change == "changed":
            out.append(f"{f.name}: {_show(f.old)} -> {_show(f.new)}")
        else:
            out.append(f"{f.name}: {_show(f.new if change.change == 'added' else f.old)}")
    return "; ".join(out)


def split_rev(arg: str) -> tuple[str, str] | None:
    """`REV:PATH` -> (REV, PATH), or None when `arg` is a file name (a file that exists, a
    Windows path such as `C:\\h.yml`, or text without a colon)."""
    if ":" not in arg or Path(arg).exists() or _DRIVE.match(arg):
        return None
    rev, _, path = arg.partition(":")
    if not rev or not path:
        return None
    return rev, path


def load_file(path: Path) -> HarnessView:
    """A harness file and its sidecar next to it, through the adapter. NotAHarness when the file
    holds no harness (a sidecar, the block diagram, another YAML file, V645-R-04): it would be
    compared as an empty harness."""
    if not path.is_file():
        raise FileNotFoundError(f"There is no file {path}.")
    view = load_harness(path)
    if not (view.connectors() or view.cables() or view.wires()):
        why = _no_harness(path)
        if why:
            raise NotAHarness(f"{path.name} {why}: choose the .yml file of a harness.")
    return view


class NotAHarness(ValueError):
    """The file given as a harness holds none (V645-R-04)."""


def _no_harness(path: Path) -> str:
    """Why the file `path` with nothing in it to compare is no harness file (`is the sidecar of
    a harness`, `is the block diagram of the project`, `holds no connectors, cables or
    connections`); empty when it is one (an empty harness file of WireViz)."""
    from hds.blocks import FILE_NAME, TOP_KEYS
    from hds.meta import TOP_KEYS as META_KEYS

    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError):
        return ""  # the adapter read it: nothing more to say
    keys = set(data) if isinstance(data, dict) else set()
    if path.name.endswith(meta_path_for(Path("x.yml")).name[1:]) or (
        keys and keys <= set(META_KEYS) and keys - set(HARNESS_KEYS)
    ):
        return "is the sidecar of a harness"
    if path.name == FILE_NAME or (keys and keys <= set(TOP_KEYS)):
        return "is the block diagram of the project"
    if keys <= {*HARNESS_KEYS, *HARNESS_PARTS} and (keys or data == {}):
        return ""  # an empty harness of WireViz
    return "holds no connectors, cables or connections"


def load_revision(rev: str, path: str, cwd: Path, base_dir: Path | None = None) -> HarnessView:
    """The harness `path` of Git revision `rev`, and its sidecar of the same revision (none when
    the revision has no sidecar). `path` is as Git reads it: relative to the top of the
    repository, or to `cwd` when it starts with `./`. The image paths of the harness are read
    in `base_dir` (default: the folder of `path` in `cwd`)."""
    from hds.git_show import git_show

    text = git_show(rev, path, cwd)
    if text is None:
        raise FileNotFoundError(f"The revision {rev} has no file {path}.")
    meta_text = git_show(rev, revision_meta_path(path), cwd)
    folder = base_dir if base_dir is not None else cwd / PurePosixPath(path).parent
    return revision_view(rev, path, text, meta_text, folder)


def revision_meta_path(path: str) -> str:
    """The path of the sidecar of the harness `path` of a revision, as Git reads it (`./` kept)."""
    name = PurePosixPath(path).name
    return path[: len(path) - len(name)] + meta_path_for(Path(name)).name


def revision_view(
    rev: str, path: str, text: str, meta_text: str | None, base_dir: Path
) -> HarnessView:
    """The harness `path` of revision `rev` from its text `text` and the text of its sidecar
    `meta_text` (None: the revision has none), as `load_revision` reads it; the image paths in
    `base_dir`. For a caller that read the texts of many files at once (the project diff)."""
    meta_path = revision_meta_path(path)
    meta = Meta()
    if meta_text is not None:
        try:
            meta = Meta.from_dict(load_yaml(meta_text))
        except yaml.YAMLError as exc:
            raise MetaError(yaml_error(f"{rev}:{meta_path}", exc, meta_text)) from exc
        except MetaError as exc:
            unknown = ": unknown " in str(exc)
            raise MetaError(
                located(f"{rev}:{meta_path}", meta_text, str(exc), key=unknown)
            ) from exc
    return load_harness_text(text, meta, base_dir, f"{rev}:{path}")
