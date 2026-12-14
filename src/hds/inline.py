# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The inline connectors between the harnesses of a folder (roadmap R31): which connector of
which harness plugs into which, and the pairs that do not match.

A spacecraft harness is rarely one piece from box to box: a panel break, a bulkhead or a
separation connector splits an interface into two or three harnesses. The sidecar of such a
connector names the harness it plugs into (`mates_harness`, the file name without `.yml`, in the
same folder) and that harness's connector (`mates_connector`):

    W010.meta.yaml   connectors: {P5: {mates_harness: W011, mates_connector: J5}}
    W011.meta.yaml   connectors: {J5: {mates_harness: W010, mates_connector: P5}}

A pair **matches** when both connectors name each other and they have the same pin names (pins
are joined by pin name, as a WireViz mate joins them). The project views follow a pin through a
matched pair to the next harness (`hds.connection_list.ProjectNets`), so a link `OBC J2 -
Payload J1` over `W010.yml` and `W011.yml` is one link. Every other connector with
`mates_harness` is a finding `inline-pair` (a warning, not a release blocker: the other harness
may not be drawn yet):

- the sidecar gives `mates_harness` without `mates_connector`;
- the folder has no harness of that name, or it has no connector of that name;
- that connector does not name this one back (it names nothing, a device or another connector);
- the two connectors have different pin names (reported once, on the connector that sorts first).

Nothing is guessed: no pair is made from part numbers or names. Everything here reads; no
harness or sidecar is written."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from hds.adapter import HarnessView, pin_key
from hds.meta import ConnectorMeta
from hds.pin_rows import natural_key

CODE = "inline-pair"  # the finding of a pair that does not match


def stem(harness: str) -> str:
    """The name of a harness file as `mates_harness` gives it: without `.yml`."""
    return harness.removesuffix(".yml")


@dataclass(frozen=True, order=True)
class End:
    """A connector of a harness: the file name of the harness and the connector id."""

    harness: str
    connector: str

    def text(self) -> str:
        return f"{self.harness} {self.connector}"


@dataclass(frozen=True)
class PairFinding:
    """A connector with `mates_harness` whose pair does not match (`inline-pair`, a warning)."""

    harness: str  # the file name
    connector: str
    message: str
    code: str = CODE

    def text(self) -> str:
        return f"{self.harness} {self.connector}: {self.message} ({self.code})"

    def data(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "harness": self.harness,
            "connector": self.connector,
            "message": self.message,
        }


@dataclass(frozen=True)
class InlinePairs:
    """The matched inline pairs of a folder (each in both directions) and the findings."""

    harnesses: tuple[str, ...] = ()  # the file names, in the order they were read
    pairs: Mapping[End, End] = field(default_factory=dict)
    findings: tuple[PairFinding, ...] = ()

    def partner(self, harness: str, connector: str) -> End | None:
        """The connector that `connector` of `harness` plugs into, for a matched pair."""
        return self.pairs.get(End(harness, connector))

    def findings_of(self, harness: str) -> tuple[PairFinding, ...]:
        return tuple(f for f in self.findings if f.harness == harness)

    def chain(self, harness: str) -> tuple[str, ...]:
        """`harness` and every harness that matched pairs join to it (directly or through
        others), in the order of `harnesses`."""
        seen = {harness}
        todo = [harness]
        while todo:
            h = todo.pop()
            for a, b in self.pairs.items():
                if a.harness == h and b.harness not in seen:
                    seen.add(b.harness)
                    todo.append(b.harness)
        order = {h: n for n, h in enumerate(self.harnesses)}
        return tuple(sorted(seen, key=lambda h: (order.get(h, len(order)), h)))


def _connectors(view: HarnessView) -> dict[str, ConnectorMeta]:
    """The sidecar records of the connectors of the `.yml` (a sidecar entry of a connector that
    the harness no longer has is left out), in the order of the `.yml`."""
    in_yml = view.yaml_data.get("connectors") or {}
    return {str(cid): view.meta.connector(str(cid)) for cid in in_yml}


def _pins(view: HarnessView, cid: str) -> tuple[str, ...] | None:
    """The pin names of a connector, or None when WireViz has no such connector (no wire uses
    it yet)."""
    c = view.harness.connectors.get(cid)
    return None if c is None else tuple(pin_key(p) for p in c.pins)


def _plugs_into(m: ConnectorMeta) -> str:
    if m.mates_device is not None:
        return f"the device {m.mates_device}"
    return f"{m.mates_connector or 'no connector'} of {m.mates_harness}.yml"


def _pin_list(pins: set[str]) -> str:
    return ", ".join(sorted(pins, key=natural_key)) or "none"


def inline_pairs(
    views: Sequence[tuple[str, HarnessView]], unreadable: Collection[str] = ()
) -> InlinePairs:
    """The inline pairs of `views` (file name, view), the harnesses of one folder.
    `unreadable`: the file names of the harnesses of the folder that cannot be read."""
    by_stem = {stem(name): (name, view) for name, view in views}
    pairs: dict[End, End] = {}
    findings: list[PairFinding] = []
    for name, view in views:
        for cid, m in _connectors(view).items():
            if m.mates_harness is None:
                continue
            other_file = f"{m.mates_harness}.yml"
            if m.mates_connector is None:
                findings.append(
                    PairFinding(
                        name,
                        cid,
                        f"the sidecar names mates_harness {m.mates_harness} but no "
                        f"mates_connector: give the connector of {other_file} that {cid} plugs "
                        "into.",
                    )
                )
                continue
            other = by_stem.get(m.mates_harness)
            if other is None and other_file in unreadable:
                findings.append(
                    PairFinding(
                        name,
                        cid,
                        f"{cid} plugs into {m.mates_connector} of {other_file}, which cannot be "
                        "read: the link is not traced past it.",
                    )
                )
                continue
            if other is None:
                findings.append(
                    PairFinding(
                        name,
                        cid,
                        f"{cid} plugs into {m.mates_connector} of {other_file}, which is not in "
                        "the folder: the link is not traced past it.",
                    )
                )
                continue
            oname, oview = other
            there = _connectors(oview)
            mc = m.mates_connector
            if mc not in there:
                findings.append(
                    PairFinding(
                        name,
                        cid,
                        f"{cid} plugs into {mc} of {oname}, which has no connector {mc}: "
                        "correct mates_connector.",
                    )
                )
                continue
            om = there[mc]
            if not (
                om.mates_harness is not None
                and om.mates_harness == stem(name)
                and om.mates_connector == cid
            ):
                if om.mates_device is None and om.mates_harness is None:
                    why = (
                        f"{oname} {mc} does not name it back: give {mc} mates_harness: "
                        f"{stem(name)} and mates_connector: {cid}."
                    )
                else:
                    why = (
                        f"{oname} {mc} plugs into {_plugs_into(om)}, not into {cid} of {name}: "
                        "correct one of the two."
                    )
                findings.append(PairFinding(name, cid, why))
                continue
            here, far = End(name, cid), End(oname, mc)
            pa, pb = _pins(view, cid), _pins(oview, mc)
            if pa is not None and pb is not None and set(pa) != set(pb):
                if here <= far:
                    only_a, only_b = set(pa) - set(pb), set(pb) - set(pa)
                    findings.append(
                        PairFinding(
                            name,
                            cid,
                            f"{cid} and {far.text()} have different pins (only in {cid}: "
                            f"{_pin_list(only_a)}; only in {mc}: {_pin_list(only_b)}): the "
                            "link is not traced past them.",
                        )
                    )
                continue
            pairs[here] = far
    return InlinePairs(tuple(name for name, _ in views), pairs, tuple(findings))


__all__ = ["CODE", "End", "InlinePairs", "PairFinding", "inline_pairs", "stem"]
