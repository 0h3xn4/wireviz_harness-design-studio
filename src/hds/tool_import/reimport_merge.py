# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""An import over a harness that is there (R67): the new pin `level` and `function` merged into
the old sidecar (`merge_sidecar`), with the list of the changes (`Reimport`)."""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any

from hds.adapter import HarnessError, HarnessView, harness_keys
from hds.config import Config
from hds.diff import FieldChange, HarnessDiff, diff_views
from hds.meta import Meta, MetaError, PinMeta, WireMeta
from hds.pin_rows import natural_key
from hds.tool_import.building import _some
from hds.tool_import.reading import ToolImportError
from hds.yaml_writer import DocError, HarnessDoc

# ---- an import over a harness that exists (R67) -------------------------------------------------
#: The sidecar keys that the import makes: the pin `level` (from `pinlevel`) and `function` (from
#: `pinfunction`). An import over a harness takes these from the new file and keeps every other
#: key of the old sidecar (`merge_sidecar`).
IMPORT_PIN_KEYS = ("level", "function")


@dataclass
class Reimport:
    """What an import over the harness `old` changes (`plan_reimport`): the harness itself (the
    WireViz parts, `hds.diff`), and the sidecar: `meta` is the merged sidecar, `kept` the keys of
    the old sidecar that stay, `replaced` the keys of the import whose value changes, `dropped`
    the keys that go, each with why. The lines are key paths, such as `harness.implements`."""

    old: str  # the old harness, for the list ("W101.yml")
    meta: Meta
    harness: HarnessDiff
    kept: list[str] = field(default_factory=list)
    replaced: list[str] = field(default_factory=list)
    dropped: list[str] = field(default_factory=list)
    # the cables to which the tool file gives no length with a unit (none is written, HF4-25)
    no_length: frozenset[str] = frozenset()

    def lost_lengths(self) -> list[str]:
        """The cables whose length in the harness goes, because the tool file gives none with a
        unit: a length typed in HDS is lost by the import."""
        return [
            c.id
            for c in self.harness.changes
            if c.change == "changed"
            and c.kind == "cable"
            and c.id in self.no_length
            and any(f.name == "length" for f in c.fields)
        ]

    def summary(self) -> str:
        n = self.harness.counts()
        text = (
            f"Import over {self.old}: harness {n['added']} added, {n['removed']} removed, "
            f"{n['changed']} changed; sidecar {len(self.kept)} kept, {len(self.replaced)} "
            f"replaced, {len(self.dropped)} dropped."
        )
        lost = self.lost_lengths()
        if lost:
            text += (
                f" {len(lost)} length{'' if len(lost) == 1 else 's'} of the harness "
                f"({_some(lost)}) {'goes' if len(lost) == 1 else 'go'}: the tool file gives "
                "none with a unit."
            )
        return text

    def lines(self) -> list[str]:
        """The change list: the summary, then what is dropped and replaced (first, so that it is
        not missed in a long list), then the harness changes, then what is kept."""
        out = [self.summary()]
        out += [f"dropped  {d}" for d in self.dropped]
        out += [f"replaced {r}" for r in self.replaced]
        for c in self.harness.changes:
            out.append(f"{c.change:<8} {c.kind} {c.id}")
            if c.change == "changed":
                out += [f"           {f.name}: {self._field(c.kind, c.id, f)}" for f in c.fields]
        out += [f"kept     {k}" for k in self.kept]
        return out

    def _field(self, kind: str, cid: str, f: FieldChange) -> str:
        if kind == "cable" and f.name == "length" and cid in self.no_length:
            # WireViz reads a missing length as 0 m: say what really happens (HF4-25)
            return f"{_json(f.old)} -> none (the tool file gives no length with a unit)"
        return f"{_json(f.old)} -> {_json(f.new)}"


def _json(v: object) -> str:
    return "(none)" if v is None else json.dumps(v, ensure_ascii=False)


def _value(v: object) -> str:
    if isinstance(v, tuple):
        return "[" + ", ".join(map(str, v)) + "]"
    return str(v)


def _record_fields(rec: Any) -> dict[str, Any]:
    return {f.name: getattr(rec, f.name) for f in fields(rec)}


def _set(value: object) -> bool:
    return value is not None and value != ()


class _Merge:
    """The lists of `merge_sidecar` while it runs."""

    def __init__(self) -> None:
        self.kept: list[str] = []
        self.replaced: list[str] = []
        self.dropped: list[str] = []

    def gone(self, path: str, rec: Any, why: str) -> None:
        values = ", ".join(f"{k}: {_value(v)}" for k, v in _record_fields(rec).items() if _set(v))
        self.dropped.append(f"{path} ({values}): {why}" if values else f"{path}: {why}")

    def record(self, path: str, old: Any, new: Any, owned: Collection[str] = ()) -> Any:
        """`old` and `new` (records of one type, either None) as one: each field of `owned` from
        `new` only, each other field from `new` when it holds a value, else from `old`."""
        if old is None:
            return new
        if new is None:
            new = type(old)()
        values: dict[str, Any] = {}
        for name, was in _record_fields(old).items():
            now = getattr(new, name)
            if name in owned:
                values[name] = now
                if _set(was) and not _set(now):
                    self.dropped.append(
                        f"{path}.{name} ({_value(was)}): the new file gives no {name} here"
                    )
                elif _set(was) and was != now:
                    self.replaced.append(f"{path}.{name}: {_value(was)} -> {_value(now)}")
            elif _set(now):
                values[name] = now
                if _set(was) and was != now:
                    self.replaced.append(f"{path}.{name}: {_value(was)} -> {_value(now)}")
            else:
                values[name] = was
                if _set(was):
                    self.kept.append(f"{path}.{name}: {_value(was)}")
        return dataclasses.replace(new, **values)


def _owned_pin_keys(new: Meta, cid: str) -> set[str]:
    """The keys of `IMPORT_PIN_KEYS` that the new file gives for some pin of connector `cid`:
    the new file says them for the whole connector, so an old value of a pin without one goes."""
    return {
        k for k in IMPORT_PIN_KEYS for p in new.pins.get(cid, {}).values() if _set(getattr(p, k))
    }


def merge_sidecar(
    old: Meta,
    new: Meta,
    connectors: Mapping[str, Collection[str]],
    cables: Mapping[str, Collection[str]],
) -> tuple[Meta, list[str], list[str], list[str]]:
    """The sidecar of an import over a harness: the keys that the import makes (`new`; the pin
    keys of `IMPORT_PIN_KEYS` of each connector for which the new file gives them) and every
    other key of `old`, the sidecar of the harness before. `connectors` and `cables` are the
    objects of the new harness (`hds.adapter.harness_keys`): a key of `old` that names no object
    of them is dropped, as is a `rows` or an `icd_order` that names a pin the connector no
    longer has. Returns (merged sidecar, kept, replaced, dropped) with the key path of each
    line."""
    m = _Merge()
    out = Meta(waivers=list(old.waivers), changes=list(old.changes))
    out.harness = m.record("harness", old.harness, new.harness)
    for cid in sorted(old.connectors.keys() | new.connectors.keys(), key=natural_key):
        path = f"connectors.{cid}"
        if cid not in connectors:
            m.gone(path, old.connectors[cid], f"the new file has no connector {cid}")
            continue
        rec = m.record(path, old.connectors.get(cid), new.connectors.get(cid))
        if rec.rows is not None and rec.rows.missing(connectors[cid]):
            m.dropped.append(f"{path}.rows: connector {cid} has no longer all its pins")
            m.kept.remove(f"{path}.rows: {_value(rec.rows)}")
            rec = dataclasses.replace(rec, rows=None)
        if rec.icd_order and any(p not in connectors[cid] for p in rec.icd_order):
            m.dropped.append(f"{path}.icd_order: connector {cid} has no longer all its pins")
            line = f"{path}.icd_order: {_value(rec.icd_order)}"
            if line in m.kept:
                m.kept.remove(line)
            rec = dataclasses.replace(rec, icd_order=None)
        out.connectors[cid] = rec
    for cid in sorted(old.pins.keys() | new.pins.keys(), key=natural_key):
        owned = _owned_pin_keys(new, cid)
        olds, news = old.pins.get(cid, {}), new.pins.get(cid, {})
        pins: dict[str, PinMeta] = {}
        for pin in sorted(olds.keys() | news.keys(), key=natural_key):
            path = f"pins.{cid}.{pin}"
            if pin not in connectors.get(cid, ()):
                why = (
                    f"connector {cid} has no pin {pin}"
                    if cid in connectors
                    else (f"the new file has no connector {cid}")
                )
                m.gone(path, olds[pin], why)
                continue
            pins[pin] = m.record(path, olds.get(pin), news.get(pin), owned)
        if pins:
            out.pins[cid] = pins
    for cab in sorted(old.wires.keys() | new.wires.keys(), key=natural_key):
        olds_w, news_w = old.wires.get(cab, {}), new.wires.get(cab, {})
        wires: dict[str, WireMeta] = {}
        for wire in sorted(olds_w.keys() | news_w.keys(), key=natural_key):
            path = f"wires.{cab}.{wire}"
            if wire not in cables.get(cab, ()):
                why = (
                    f"cable {cab} has no wire {wire}"
                    if cab in cables
                    else (f"the new file has no cable {cab}")
                )
                m.gone(path, olds_w[wire], why)
                continue
            wires[wire] = m.record(path, olds_w.get(wire), news_w.get(wire))
        if wires:
            out.wires[cab] = wires
    out.waivers += [w for w in new.waivers if w not in out.waivers]
    m.kept += [f"waivers: {w.rule_id} @ {w.target}" for w in old.waivers]
    m.kept += [f"changes: {c.version}" for c in old.changes]  # the change register (R110)
    for cid, point in sorted({**old.layout, **new.layout}.items()):
        if cid in connectors:
            out.layout[cid] = point
        else:
            m.dropped.append(f"layout.{cid}: the new file has no connector {cid}")
    return out, m.kept, m.replaced, m.dropped


def _view(doc: HarnessDoc) -> HarnessView:
    """The WireViz parts of `doc` only (no sidecar), for `hds.diff`."""
    return HarnessView(doc.parse(), doc.data, Meta(), Config())


def plan_reimport(doc: HarnessDoc, old: HarnessDoc, old_name: str = "the harness") -> Reimport:
    """What the import `doc` changes over the harness `old` (the harness file or the open
    document before): the harness changes and the merged sidecar (`merge_sidecar`). Neither
    document changes; `apply_reimport` puts the merged sidecar into `doc`."""
    connectors, cables = harness_keys(doc.parse(), doc.data)
    meta, kept, replaced, dropped = merge_sidecar(old.meta, doc.meta, connectors, cables)
    harness = diff_views(_view(old), _view(doc), old_name, "the import")
    cables = doc.data.get("cables") or {}
    no_length = frozenset(
        str(cid) for cid, a in cables.items() if isinstance(a, dict) and "length" not in a
    )
    return Reimport(old_name, meta, harness, kept, replaced, dropped, no_length)


def apply_reimport(doc: HarnessDoc, plan: Reimport) -> None:
    """`doc` with the merged sidecar of `plan`; raises what `HarnessDoc.check` raises."""
    doc.meta = plan.meta
    doc.check()


def reimport(doc: HarnessDoc, target: str | Path) -> Reimport | None:
    """When the harness `target` exists: the plan of the import `doc` over it (`plan_reimport`),
    with the merged sidecar put into `doc`; None when there is no such file (`doc` stays). A
    harness that cannot be read is a `ToolImportError`, so that its sidecar is never replaced
    without a word (give `replace_sidecar` to replace it)."""
    path = Path(target)
    if not path.is_file():
        return None
    try:
        old = HarnessDoc.load(path)
    except (DocError, HarnessError, MetaError, OSError) as exc:
        raise ToolImportError(
            f"{path.name} is there already and cannot be read, so its sidecar data cannot be "
            f"kept: {exc} Correct it, or import with the sidecar replaced "
            "(--replace-sidecar)."
        ) from exc
    plan = plan_reimport(doc, old, path.name)
    apply_reimport(doc, plan)
    return plan
