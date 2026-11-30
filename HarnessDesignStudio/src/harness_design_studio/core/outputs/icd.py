# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The interface control document (ICD) of a project as a PDF (`system/icd.pdf`, 5.3.0).

    data = icd_pdf(project)                                  # the bytes of the PDF
    data = icd_pdf(project, options=IcdOptions(number="ICD-001", issue="1"))

The document is made from the design model and from nothing else: the devices, their connectors
and pins (signal, role, direction, level, current), the interfaces and the connections between
them, the harnesses that carry them, the checks and the release records. The rows come from the
functions that make the other outputs (the traceability, the connection list, the nets of a
harness, the checked state of a device), so the ICD says what the other files say. Nothing is
invented: a value the design does not hold is written `TBD` and is listed, numbered, in the
section *Open items* with what to set and where. The same model and options give the same bytes
(`pdfdoc.py`); the only date in it is the one the options or the release records give.

Sections: the cover with the approval table, the document control (the record of the issues, the
release records of the harnesses, how the document was made), the contents, then 1 Introduction,
2 System overview, 3 Device interfaces, 4 Interfaces and connections, 5 Harnesses, 6 Open items
and Annex A, the interface types.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from harness_design_studio.core import checks, describe, drc, legal_texts
from harness_design_studio.core import device_check as dc
from harness_design_studio.core import device_kinds as dk
from harness_design_studio.core.document import document_of
from harness_design_studio.core.links import (
    effective_role,
    natural_key,
    pin_direction,
    signal_index,
)
from harness_design_studio.core.model import (
    Connector,
    Harness,
    InterfaceInstance,
    Link,
    Pin,
    Project,
    RowLayout,
    ShieldGroup,
)
from harness_design_studio.core.nets import harness_nets
from harness_design_studio.core.origin import harness_origins
from harness_design_studio.core.row_layout import layout_of, layout_text

from . import system
from .canvas import fit_sheet
from .connections import carried_labels, interface_names
from .pdfdoc import (
    BulletList,
    Document,
    DocumentInfo,
    Figure,
    Inline,
    ListItem,
    Note,
    PageBreak,
    Para,
    Run,
    Spacer,
    Table,
    Toc,
)
from .stamp import Stamp, stamp_of
from .tables import data_num

ICD_PDF = "system/icd.pdf"
TITLE = "Interface Control Document"
TBD = "TBD"
NOT_STATED = "—"  # not stated, and not needed for this pin
DONE = "Done (x)"
# the shares of the width of the columns of a pin table, the same for every connector
PIN_WIDTHS = (0.065, 0.13, 0.085, 0.08, 0.1, 0.08, 0.085, 0.17, 0.08, 0.125)
ROLE_WORDS = {"signal_ground": "signal ground"}
GROUP = 5  # more objects with the same gap than this make one open item, not one each
ROLES_WITH_CURRENT = ("power", "return")
SHIELD_END_WORDS = {
    "backshell_360": "360° bond in the backshell",
    "pigtail": "pigtail",
    "floating": "floating (not bonded)",
}
SHIELD_KIND_WORDS = {
    "twisted_pair": "twisted pair",
    "shielded_pair": "shielded twisted pair",
    "overall_shield": "overall shield",
    "quad": "quad",
    "coax": "coax",
}
STATE_WORDS = {
    "draft": "draft",
    "in-review": "in review",
    "released": "released",
    "revised": "draft of a new version",
}
ORIGIN_WORDS = {
    "interfaces": "Generate (interfaces)",
    "link": "a connection",
    "drawn": "drawn by hand",
}
CATEGORY_WORDS = {"discrete": "discrete", "rf": "RF", "pyro": "pyrotechnic"}


@dataclass(frozen=True)
class IcdOptions:
    """What the design model does not hold: the document number, the issue, the date and the
    status of this copy. An empty value is `TBD` (the date: the day of the latest release record,
    else `TBD`; the status: *Draft*), and an empty number, issue or date is an open item."""

    number: str = ""
    issue: str = ""
    date: str = ""
    status: str = ""


@dataclass
class OpenItem:
    number: str  # OI-01
    where: str
    what: str
    action: str
    anchor: str = ""  # the section the object is described in


@dataclass
class _End:
    """The far end of a pin: a pin of a device connector, or an end that is no device pin."""

    device: str
    connector: str
    pin: str
    harness: str = ""
    wires: tuple[str, ...] = ()
    text: str = ""  # for an end on a loose end or a test connector


def anchor_of(kind: str, ident: str) -> str:
    """The anchor of an object's section: `dev-OBC1`, `con-OBC1-J01`, `if-IF-001`."""
    return f"{kind}-{ident}"


def end_text(device: str, connector: str, pin: str = "") -> str:
    head = connector if connector.startswith(device) or not device else f"{device} {connector}"
    return f"{head} pin {pin}" if pin else head


def _plain(value: object) -> str:
    return "" if value is None else str(value)


class _Icd:
    def __init__(self, project: Project, stamp: Stamp, options: IcdOptions) -> None:
        self.p = project
        self.stamp = stamp
        self.opt = options
        self.index = signal_index(project)
        self.units = sorted(project.units, key=natural_key)
        self.boxes: dict[str, list[Connector]] = defaultdict(list)
        for c in sorted(project.connectors.values(), key=lambda x: natural_key(x.id)):
            if c.unit_id:
                self.boxes[c.unit_id].append(c)
        self.far = self._far_ends()
        self.link_names = interface_names(project)
        self.findings = sorted(
            [*checks.find(project), *drc.run(project)],
            key=lambda f: ({"error": 0, "warning": 1, "info": 2}[f.severity], f.id),
        )
        self.origins = harness_origins(project)
        self.items: list[OpenItem] = []
        self.item_of: dict[str, list[str]] = defaultdict(list)  # anchor -> open item numbers
        self.example = bool(
            any(t.unverified for t in project.interface_types.values())
            or any(p.unverified for p in project.parts.values())
            or project.placeholder_configs()
        )

    # ---- what the model says ----------------------------------------------------------------

    def _mates(self) -> dict[str, tuple[str, str]]:
        """Cable connector -> (harness, the device connector it plugs into)."""
        out: dict[str, tuple[str, str]] = {}
        for h in self.p.harnesses.values():
            for c in h.connectors:
                if c.mates_with:
                    out[c.id] = (h.id, c.mates_with)
        return out

    def _far_ends(self) -> dict[tuple[str, str], list[_End]]:
        """(device connector, pin) -> the far ends of the pin: through the nets of every harness,
        else through the pairs of the connections."""
        out: dict[tuple[str, str], list[_End]] = defaultdict(list)
        for h in sorted(self.p.harnesses.values(), key=lambda x: x.id):
            cons = {c.id: c for c in h.connectors}
            for net in harness_nets(h):
                ends: list[tuple[tuple[str, str], _End]] = []
                for cid, pin in net.ends:
                    c = cons.get(cid)
                    if c is None:
                        continue
                    box = self.p.connectors.get(c.mates_with or "")
                    if box is not None and box.unit_id:
                        ends.append(
                            ((box.id, pin), _End(box.unit_id, box.id, pin, h.id, net.wires))
                        )
                    else:
                        words = "loose end" if c.role == "loose" else f"{c.role} connector"
                        ends.append(
                            (
                                (cid, pin),
                                _End("", cid, pin, h.id, net.wires, f"{cid} pin {pin} ({words})"),
                            )
                        )
                for key, _me in ends:
                    if key[0] not in self.p.connectors:
                        continue
                    for other_key, other in ends:
                        if other_key != key:
                            out[key].append(other)
        for link in sorted(self.p.links.values(), key=lambda x: x.id):
            a, b = self.p.connectors.get(link.a_connector), self.p.connectors.get(link.b_connector)
            if a is None or b is None:
                continue
            for pair in link.pairs:
                ka, kb = (a.id, pair.a_pin), (b.id, pair.b_pin)
                if not any(e.connector == b.id and e.pin == pair.b_pin for e in out[ka]):
                    out[ka].append(_End(b.unit_id or "", b.id, pair.b_pin, link.harness_id or ""))
                if not any(e.connector == a.id and e.pin == pair.a_pin for e in out[kb]):
                    out[kb].append(_End(a.unit_id or "", a.id, pair.a_pin, link.harness_id or ""))
        return out

    def _direction(self, c: Connector, pin: Pin) -> tuple[str, bool]:
        """The direction of a pin and whether the pin states it (False: from the interface type)."""
        if pin.direction:
            return pin.direction, True
        return pin_direction(self.p, c, pin, self.index), False

    def _role(self, c: Connector, pin: Pin) -> str:
        return effective_role(pin, self.p, c, self.index)

    def _category(self, pin: Pin) -> str:
        """The category of the interface the pin is allocated to ("" when none)."""
        i = self.p.interfaces.get(pin.interface_id or "")
        t = self.p.interface_types.get(i.type_id) if i is not None else None
        return t.category if t is not None else ""

    def _needs(self, c: Connector, pin: Pin) -> tuple[bool, bool, bool]:
        """Whether the ICD needs a level, a current and a direction of this pin: a level for
        every pin with a signal (not a shield or a spare), a current for a power or return pin or a
        pin of a power interface, a direction for a signal pin that is not on a power or ground
        interface."""
        if not pin.signal:
            return False, False, False
        role, cat = self._role(c, pin), self._category(pin)
        power = role in ROLES_WITH_CURRENT or cat == "power"
        ground = role in ("ground", "signal_ground", "shield") or cat == "ground"
        return (
            role not in ("shield", "spare"),
            power,
            role in ("signal", "") and not power and not ground,
        )

    def _used(self, c: Connector, pin: Pin) -> bool:
        return bool(pin.signal or pin.interface_id or self.far.get((c.id, pin.id)))

    def _interfaces_on(self, c: Connector) -> list[str]:
        return sorted({p.interface_id for p in c.pins if p.interface_id}, key=natural_key)

    def _wires_of(self, iface: str) -> list[tuple[Harness, str]]:
        out = []
        for h in sorted(self.p.harnesses.values(), key=lambda x: x.id):
            out += [(h, w.id) for w in h.wires if w.interface_id == iface]
        return out

    def _types_used(self) -> list[str]:
        used = {i.type_id for i in self.p.interfaces.values()}
        for c in self.p.connectors.values():
            used.update(c.carries)
        for di_types in self._link_types().values():
            used.update(di_types)
        return sorted((t for t in used if t in self.p.interface_types), key=natural_key)

    def _link_types(self) -> dict[str, list[str]]:
        from .tables import carried_types

        return carried_types(self.p)

    # ---- open items --------------------------------------------------------------------------

    def _item(
        self, where: str, what: str, action: str, anchor: str = "", objects: Sequence[str] = ()
    ) -> str:
        """Add an open item; `objects` are the anchors of the sections that list it too."""
        number = f"OI-{len(self.items) + 1:02d}"
        self.items.append(OpenItem(number, where, what, action, anchor))
        for target in dict.fromkeys([anchor, *objects]):
            if target:
                self.item_of[target].append(number)
        return number

    @staticmethod
    def _list(names: Sequence[str], most: int = 12) -> str:
        shown = ", ".join(names[:most])
        return shown + (f" and {len(names) - most} more" if len(names) > most else "")

    def collect_items(self) -> None:
        cli = "harness-design-studio"
        if not self.opt.number:
            self._item(
                "Document",
                "The document number is not set.",
                f"Give it when you make the document: `{cli} icd DIR --number NUMBER`.",
                "doc-control",
            )
        if not self.opt.issue:
            self._item(
                "Document",
                "The issue is not set.",
                f"Give it when you make the document: `{cli} icd DIR --issue ISSUE`.",
                "doc-control",
            )
        if not self._date():
            self._item(
                "Document",
                "The date is not set and no release record gives one.",
                f"Give it when you make the document: `{cli} icd DIR --date YYYY-MM-DD`.",
                "doc-control",
            )
        placeholders = self.p.placeholder_configs()
        if placeholders:
            self._item(
                "Settings",
                f"These settings files hold placeholder values: {', '.join(placeholders)}.",
                f"Review the values in *Settings > All settings*, or with `{cli} settings DIR`; `{cli} config DIR` shows the files.",
                "sec-conventions",
            )
        self._type_items()
        self._device_items()
        self._pin_items()
        self._interface_items()
        for link in sorted(self.p.links.values(), key=lambda x: natural_key(x.id)):
            if not link.pairs:
                self._item(
                    f"Connection {link.id}",
                    "The connection has no pin pairs.",
                    "Accept the proposed pairs in the window of the connection, or `import-connections`.",
                    anchor_of("link", link.id),
                )
        for f in self.findings:
            if f.severity != "error" or f.waiver is not None:
                continue
            self._item(
                f"Finding {f.id}",
                f"{f.title} {f.why}".strip(),
                f"Fix it ({f.fix_label}), or record a deviation; `{cli} drc DIR` lists it."
                if f.fix_label
                else f"Fix it, or record a deviation; `{cli} drc DIR` lists it.",
                "sec-findings",
            )

    def _type_items(self) -> None:
        action = "Check the signals, the construction and the shielding against the standard. Then clear *unverified* of the type (`logical/interface_types.json`)."
        found = [t for t in self._types_used() if self.p.interface_types[t].unverified]
        if len(found) > GROUP:
            names = [self.p.interface_types[t].name for t in found]
            self._item(
                "Interface types",
                f"{len(found)} interface types are example data that no engineer has verified: {self._list(names)}.",
                action,
                "annex-types",
                [anchor_of("type", t) for t in found],
            )
            return
        for tid in found:
            self._item(
                f"Interface type {self.p.interface_types[tid].name}",
                "The type is example data that no engineer has verified.",
                action,
                anchor_of("type", tid),
            )

    def _device_items(self) -> None:
        cli = "harness-design-studio"
        states = {uid: dc.check_state(self.p, uid) for uid in self.units}
        unchecked = [uid for uid in self.units if states[uid] == dc.NOT_CHECKED]
        action = f"Check each device against its ICD, then *Mark as checked…* in the Devices tab, or `{cli} device-checked DIR DEVICE --by NAME`."
        if len(unchecked) > GROUP:
            self._item(
                "Devices",
                f"{len(unchecked)} devices are not checked against their ICD: {self._list(unchecked)}.",
                action,
                "sec-devices",
                [anchor_of("dev", u) for u in unchecked],
            )
        else:
            for uid in unchecked:
                self._item(
                    f"Device {uid}",
                    "The device is not checked against its ICD.",
                    action.replace("each device", "the device").replace("DEVICE", uid),
                    anchor_of("dev", uid),
                )
        for uid in self.units:
            if states[uid] == dc.CHANGED:
                self._item(
                    f"Device {uid}",
                    f"The device changed after its check ({dc.check_words(self.p.units[uid].checked)}).",
                    f"Check it again, then *Mark as checked…*, or `{cli} device-checked DIR {uid} --by NAME`.",
                    anchor_of("dev", uid),
                )

    def _pin_items(self) -> None:
        cons = [c for uid in self.units for c in self.boxes.get(uid, [])]
        source = [c.id for c in cons if not c.source_doc or not c.source_version]
        source_action = "Set *Source* and *Source version* on the connector card of the Devices tab, or the columns Source and Source version of `import-pinout`."
        if len(source) > GROUP:
            self._item(
                "Device connectors",
                f"{len(source)} connectors do not name the source ICD of their pinout (document and version): {self._list(source)}.",
                source_action,
                "sec-devices",
                [anchor_of("con", c) for c in source],
            )
        else:
            for cid in source:
                self._item(
                    f"Connector {cid}",
                    "The source ICD of the pinout is not named (document and version).",
                    source_action,
                    anchor_of("con", cid),
                )
        gaps: dict[str, dict[str, list[str]]] = {"level": {}, "current": {}, "direction": {}}
        for c in cons:
            for pin in sorted(c.pins, key=lambda x: natural_key(x.id)):
                need_level, need_current, need_direction = self._needs(c, pin)
                if need_level and not pin.level:
                    gaps["level"].setdefault(c.id, []).append(pin.id)
                if need_current and pin.current_a is None:
                    gaps["current"].setdefault(c.id, []).append(pin.id)
                if need_direction and not self._direction(c, pin)[0]:
                    gaps["direction"].setdefault(c.id, []).append(pin.id)
        words = {
            "level": (
                "a level",
                ("pin with a signal", "pins with a signal"),
                "Set the column *Level* of the pin table in the Devices tab, or the column Level of `import-pinout`.",
            ),
            "current": (
                "a current",
                ("power or return pin", "power or return pins"),
                "Set the column *Current (A)* of the pin table in the Devices tab, or the column Current of `import-pinout`.",
            ),
            "direction": (
                "a direction",
                ("signal pin", "signal pins"),
                "Set the column *Direction* of the pin table in the Devices tab, or the column Direction of `import-pinout`.",
            ),
        }
        for key, per in gaps.items():
            what, pins_word, action = words[key]
            if len(per) > GROUP:
                total = sum(len(v) for v in per.values())
                self._item(
                    "Device connectors",
                    f"{count(total, *pins_word)} on {len(per)} connectors have no {what[2:]}: {self._list(list(per))}.",
                    action,
                    "sec-devices",
                    [anchor_of("con", c) for c in per],
                )
                continue
            for cid, pins in per.items():
                self._item(
                    f"Connector {cid}",
                    f"No {what[2:]} on {count(len(pins), *pins_word)}: "
                    f"{'pin' if len(pins) == 1 else 'pins'} {pin_ranges(pins)}.",
                    action,
                    anchor_of("con", cid),
                )

    def _interface_items(self) -> None:
        unrouted: list[str] = []
        powered: list[tuple[str, list[str]]] = []
        chosen = [
            i.id
            for i in self.p.interfaces.values()
            if any(e.connector_id and e.auto for e in i.endpoints)
        ]
        grouped = len(chosen) > GROUP
        if grouped:
            ids = sorted(chosen, key=natural_key)
            self._item(
                "Interfaces",
                f"The tool chose the device connectors of {len(ids)} interfaces; nobody has confirmed the choice: {self._list(ids)}.",
                "Confirm or change the connectors in the inspector of each interface.",
                "sec-summary",
                [anchor_of("if", x) for x in ids],
            )
        for i in sorted(self.p.interfaces.values(), key=lambda x: natural_key(x.id)):
            a = anchor_of("if", i.id)
            t = self.p.interface_types.get(i.type_id)
            missing = [e.unit_id for e in i.endpoints if not e.connector_id]
            if missing:
                self._item(
                    f"Interface {i.id}",
                    f"No connector is chosen at {', '.join(missing)}.",
                    "Choose the connector in the inspector of the interface, or run Generate (`harness-design-studio generate DIR`).",
                    a,
                )
            auto = [
                f"{e.connector_id} at {e.unit_id}" for e in i.endpoints if e.connector_id and e.auto
            ]
            if auto and not grouped:
                self._item(
                    f"Interface {i.id}",
                    f"The tool chose {' and '.join(auto)}; nobody has confirmed the choice.",
                    "Confirm or change the connectors in the inspector of the interface.",
                    a,
                )
            if t is not None and t.category == "power":
                gone = [
                    w
                    for w, v in (("maximum current", i.max_current_a), ("voltage", i.voltage_v))
                    if v is None
                ]
                if gone:
                    powered.append((i.id, gone))
            if not self._wires_of(i.id):
                unrouted.append(i.id)
        power_action = (
            "Set *Max current (A)* and *Voltage (V)* of the interface in the Interfaces list."
        )
        if len(powered) > GROUP:
            ids = [iid for iid, _gone in powered]
            self._item(
                "Interfaces",
                f"{len(ids)} power interfaces have no maximum current or no voltage: "
                f"{self._list(ids)}.",
                power_action.replace("the interface", "each interface"),
                "sec-summary",
                [anchor_of("if", x) for x in ids],
            )
        else:
            for iid, gone in powered:
                self._item(
                    f"Interface {iid}",
                    f"The power interface has no {' and no '.join(gone)}.",
                    power_action,
                    anchor_of("if", iid),
                )
        action = "Run Generate (`harness-design-studio generate DIR`), or draw the harness."
        if len(unrouted) > GROUP:
            self._item(
                "Interfaces",
                f"{len(unrouted)} interfaces are in no harness yet: {self._list(unrouted)}.",
                action,
                "sec-summary",
                [anchor_of("if", x) for x in unrouted],
            )
        else:
            for iid in unrouted:
                self._item(
                    f"Interface {iid}",
                    "No harness carries the interface yet.",
                    action,
                    anchor_of("if", iid),
                )

    def _ref(self, anchor: str) -> list[Run]:
        """The open items of an object, as links to them."""
        out: list[Run] = []
        for k, n in enumerate(self.item_of.get(anchor, [])):
            out += [Run(", " if k else ""), Run(n, link="#oi-" + n)]
        return out

    # ---- the document ------------------------------------------------------------------------

    def _date(self) -> str:
        if self.opt.date:
            return self.opt.date
        dates = [e.when for e in self.p.changelog.values() if e.kind == "release"]
        return max(dates) if dates else ""

    def build(self) -> Document:
        self.collect_items()
        number = self.opt.number or TBD
        issue = self.opt.issue or TBD
        info = DocumentInfo(
            title=f"{TITLE}: {self.p.meta.name}",
            number=number,
            issue=issue,
            subject=self.stamp.meta,
            header=f"{TITLE} · {self.p.meta.name}",
            footer=self.stamp.line,
            keywords="interface control document, ICD, harness",
        )
        doc = Document(info)
        self.doc = doc
        self._cover()
        self._control()
        doc.add(PageBreak())
        doc.add(Para([Run("Contents", "bold")], size=15, colour=doc.theme.accent, space_after=6.0))
        doc.add(Toc(depth=2))
        doc.add(PageBreak())
        self._introduction()
        self._overview()
        self._devices()
        self._interfaces()
        self._harnesses()
        self._open_items()
        self._annex()
        return doc

    # cover ----------------------------------------------------------------------------------

    def _cover(self) -> None:
        d, t = self.doc, self.doc.theme
        meta = document_of(self.p)
        d.add(PageBreak("cover"), Spacer(70.0, discardable=False))
        d.add(Para([Run(TITLE.upper(), "bold")], size=10.0, colour=t.accent, space_after=8.0))
        d.add(
            Para(
                [Run(meta.title or self.p.meta.name, "bold")],
                size=26.0,
                leading=31.0,
                space_after=6.0,
            )
        )
        if meta.title and meta.title != self.p.meta.name:
            d.add(Para.of(self.p.meta.name, size=13.0, colour=t.muted, space_after=4.0))
        if self.p.meta.description:
            d.add(Para.of(self.p.meta.description, size=10.0, colour=t.muted, space_after=14.0))
        else:
            d.add(Spacer(14.0))
        rows: list[list[Inline]] = [
            ["Document number", self.opt.number or TBD],
            ["Issue", self.opt.issue or TBD],
            ["Date", self._date() or TBD],
            ["Status", self.opt.status or "Draft"],
        ]
        if meta.system:
            rows.append(["System code", meta.system])
        if meta.company:
            rows.append(["Organisation", meta.company])
        rows.append(
            ["Made from", f"model {self.stamp.short} (harness-design-studio {self.stamp.version})"]
        )
        d.add(
            _table(
                None,
                rows,
                bold_first=True,
                zebra=False,
                widths=[0.3, 0.7],
                size=9.0,
                space_after=16.0,
            )
        )
        d.add(Para([Run("Approval", "bold")], size=11.0, colour=t.accent, space_after=4.0))
        sign = [[role, "", "", ""] for role in ("Prepared", "Checked", "Approved")]
        d.add(
            _table(
                ["Role", "Name", "Signature", "Date"],
                sign,
                widths=[0.18, 0.34, 0.3, 0.18],
                zebra=False,
                size=9.0,
                bold_first=True,
                space_after=14.0,
                keep=True,
                min_row_height=26.0,
            )
        )
        if self.example:
            d.add(
                Note(
                    "example",
                    "EXAMPLE data",
                    [
                        "This document is made from a design that holds example data: interface types or parts that no engineer has verified, or settings with placeholder values. Do not use it to build or to fly. Section 6 lists what is open."
                    ],
                )
            )
        d.add(
            Para.of(
                f"{legal_texts.DISCLAIMER} {legal_texts.INTENDED_USE}",
                size=7.6,
                colour=t.muted,
                space_before=4.0,
            )
        )

    # document control -----------------------------------------------------------------------

    def _control(self) -> None:
        d, t = self.doc, self.doc.theme
        d.add(PageBreak())
        d.heading(1, "Document control", numbered=False, anchor="doc-control")
        d.heading(2, "Issue record", numbered=False, toc=False)
        d.add(
            _table(
                ["Issue", "Date", "Status", "Made from", "Reason"],
                [
                    [
                        self.opt.issue or TBD,
                        self._date() or TBD,
                        self.opt.status or "Draft",
                        f"model {self.stamp.short}",
                        "Made by the tool from the design model.",
                    ]
                ],
                zebra=False,
            )
        )
        d.heading(2, "Release records of the harnesses", numbered=False, toc=False)
        log = sorted(self.p.changelog.values(), key=lambda e: e.id)
        if log:
            from harness_design_studio.core.vcs.report import EVENTS

            rows: list[list[Inline]] = [
                [
                    e.id,
                    e.harness_id,
                    e.version,
                    EVENTS[e.kind],
                    e.by,
                    e.when,
                    e.comment or NOT_STATED,
                ]
                for e in log
            ]
            d.add(
                _table(
                    ["Entry", "Harness", "Version", "Event", "By", "Date", "Comment"],
                    rows,
                    mono=frozenset({0, 1}),
                )
            )
        else:
            d.add(Para.of("No harness has a review or release record yet."))
        d.heading(2, "How this document was made", numbered=False, toc=False)
        d.add(
            _table(
                None,
                [
                    ["Tool", f"harness-design-studio {self.stamp.version}"],
                    ["Model hash", [Run(self.stamp.model_hash, "mono")]],
                    ["Project", self.p.meta.name],
                    ["Notice", self.stamp.notice],
                ],
                bold_first=True,
                zebra=False,
                widths=[0.22, 0.78],
            )
        )
        d.add(
            Para.of(
                "The tool makes this document from the design model alone. The same model and the same options give the same file, byte for byte. A change of the design makes a new model hash. Compare the hash above with the one of the other outputs to know that they describe the same design.",
                colour=t.text,
            )
        )
        d.add(Para.of(legal_texts.NOT_REVIEWED, size=8.0, colour=t.muted))

    # 1 introduction -------------------------------------------------------------------------

    def _introduction(self) -> None:
        d = self.doc
        p = self.p
        d.add(PageBreak())
        d.heading(1, "Introduction")
        d.heading(2, "Purpose")
        d.add(
            Para.of(
                f"This document defines the electrical interfaces between the devices of {p.meta.name}. It gives, for each device connector, the pins, the signals and their properties, and where each pin goes. It is the agreement between the device suppliers and the harness design."
            )
        )
        d.heading(2, "Scope")
        cons = sum(len(v) for v in self.boxes.values())
        d.add(
            Para.of(
                f"The document covers {count(len(p.units), 'device', 'devices')}, {count(cons, 'device connector', 'device connectors')}, {count(len(p.interfaces), 'interface', 'interfaces')}, {count(len(p.links), 'connection', 'connections')} and {count(len(p.harnesses), 'harness', 'harnesses')} of the design model. It does not give the lengths, the parts list or the build data of the harnesses: the build workbook of each harness gives them."
            )
        )
        d.heading(2, "Applicable and reference documents")
        refs = self._references()
        if refs:
            d.add(
                _table(["Ref.", "Document", "Issue", "Used for", "Link"], refs, mono=frozenset({0}))
            )
        else:
            d.add(Para.of("The design names no source document and no datasheet."))
        d.add(Para.of("A connector without a named source ICD is an open item (section 6)."))
        d.heading(2, "Terms and abbreviations", anchor="sec-terms")
        terms: list[list[Inline]] = [
            ["ICD", "Interface control document."],
            ["Device", "A unit of equipment with connectors (a box)."],
            ["Device connector", "A connector on a device. Its pins are given in section 3."],
            ["Interface", "A logical link of one interface type between two devices."],
            ["Connection", "Two device connectors joined pin to pin, as a person paired them."],
            ["Harness", "The cables, connectors and wires that make interfaces and connections."],
            ["Net", "The pins that the wires of a harness join."],
            [
                "Role",
                "What a pin is for: power, return, ground, signal, signal ground, shield or spare.",
            ],
            ["Level", "The electrical level of a pin, as the device ICD writes it."],
            [
                "TBD",
                "To be defined: the design does not hold the value yet. Section 6 lists each one.",
            ],
        ]
        for tid in self._types_used():
            ty = self.p.interface_types[tid]
            terms.append(
                [
                    ty.name,
                    f"Interface type {tid}: {CATEGORY_WORDS.get(ty.category, ty.category)}, {ty.construction.replace('_', ' ')} (Annex A).",
                ]
            )
        d.add(_table(["Term", "Meaning"], terms, bold_first=True, widths=[0.24, 0.76]))
        d.heading(2, "Conventions", anchor="sec-conventions")
        d.add(
            BulletList(
                [
                    ListItem(
                        "The direction of a pin is seen from its device: out is an output of the device, in is an input."
                    ),
                    ListItem(
                        [
                            Run("A role or a direction in "),
                            Run("italic", "italic"),
                            Run(
                                " is worked out by the tool from the signal name and the interface type. The pin does not state it."
                            ),
                        ]
                    ),
                    ListItem(
                        "A level is needed for every pin with a signal, a current for every power and return pin, and a direction for every signal pin that is not on a power or ground interface."
                    ),
                    ListItem(
                        [
                            Run(TBD, "bold"),
                            Run(
                                " marks a value that the design does not hold yet. Each one is an open item in section 6."
                            ),
                        ]
                    ),
                    ListItem(
                        f"{NOT_STATED} marks a value that is not stated and is not needed for that pin."
                    ),
                    ListItem(
                        "Currents are in amperes (A), voltages in volts (V) and impedances in ohms (Ω)."
                    ),
                    ListItem("Pins are given in the order a person reads them: 2 before 10."),
                    ListItem(
                        "A far end is the pin at the other end of the net: device connector and pin."
                    ),
                ]
            )
        )
        if self.example:
            d.add(
                Note(
                    "example",
                    "EXAMPLE data",
                    [
                        "The design holds example data. Each example value is an open item in section 6."
                    ],
                )
            )

    def _references(self) -> list[list[Inline]]:
        docs: dict[tuple[str, str], tuple[list[str], str]] = {}
        for cons in self.boxes.values():
            for c in cons:
                if c.source_doc:
                    key = (c.source_doc, c.source_version or "")
                    names, link = docs.get(key, ([], ""))
                    names.append(c.id)
                    docs[key] = (names, link or (c.source_link or ""))
        rows: list[list[Inline]] = []
        for k, ((doc, version), (names, link)) in enumerate(sorted(docs.items()), start=1):
            rows.append(
                [
                    f"RD-{k}",
                    doc,
                    version or TBD,
                    ", ".join(names),
                    [Run(link, link=link)] if link else NOT_STATED,
                ]
            )
        used_parts = {c.part_id for cs in self.boxes.values() for c in cs}
        n = len(rows)
        for pid in sorted(used_parts):
            part = self.p.parts.get(pid)
            if part is None or not part.link:
                continue
            n += 1
            name = " ".join(v for v in (part.manufacturer, part.part_number) if v) or pid
            rows.append(
                [
                    f"RD-{n}",
                    f"Datasheet of {name}",
                    NOT_STATED,
                    f"part {pid}",
                    [Run(part.link, link=part.link)],
                ]
            )
        return rows

    # 2 system overview ----------------------------------------------------------------------

    def _overview(self) -> None:
        d, p = self.doc, self.p
        d.add(PageBreak())
        d.heading(1, "System overview")
        d.heading(2, "Devices")
        rows: list[list[Inline]] = []
        cats = describe.unit_categories(p)
        for uid in self.units:
            u = p.units[uid]
            kind = dk.looks_for(p, uid, cats).kind.label
            cons = ", ".join(c.id for c in self.boxes.get(uid, [])) or NOT_STATED
            state = dc.check_state(p, uid)
            checked = dc.state_text(u.checked, state)
            rows.append(
                [
                    [Run(uid, "mono", link="#" + anchor_of("dev", uid))],
                    u.name,
                    f"{kind}; {u.subsystem}",
                    cons,
                    checked,
                ]
            )
        d.add(_table(["Device", "Name", "Kind; subsystem", "Connectors", "Checked"], rows))
        sheet = fit_sheet(system.block_diagram(p, self.stamp))
        if p.units:
            d.add(PageBreak("landscape"))
            d.heading(2, "Block diagram")
            d.add(
                Figure(
                    sheet=sheet,
                    caption=f"Block diagram of {p.meta.name}: devices by zone, interfaces and connections by category.",
                    max_height=400.0,
                )
            )
            d.add(PageBreak("body"))
        d.heading(2, "Interface summary", anchor="sec-summary")
        summary = self._summary_rows()
        if summary:
            d.add(_table(["ID", "Name", "From", "To", "Carries", "Harness"], summary))
        else:
            d.add(Para.of("The design has no interface and no connection yet."))

    def _summary_rows(self) -> list[list[Inline]]:
        p = self.p
        rows: list[list[Inline]] = []
        for i in sorted(p.interfaces.values(), key=lambda x: natural_key(x.id)):
            ends = [
                end_text(e.unit_id, e.connector_id or "")
                if e.connector_id
                else f"{e.unit_id} ({TBD} connector)"
                for e in i.endpoints
            ]
            t = p.interface_types.get(i.type_id)
            hs = sorted({h.id for h, _w in self._wires_of(i.id)})
            rows.append([
                [Run(i.id, "mono", link="#" + anchor_of("if", i.id))], i.name,
                ends[0] if ends else TBD, ends[1] if len(ends) > 1 else TBD,
                t.name if t else i.type_id, ", ".join(hs) or "none yet",
            ])  # fmt: skip
        labels = carried_labels(p)
        for link in sorted(p.links.values(), key=lambda x: natural_key(x.id)):
            a, b = p.connectors.get(link.a_connector), p.connectors.get(link.b_connector)
            rows.append([
                [Run(link.id, "mono", link="#" + anchor_of("link", link.id))],
                link.name or "connection",
                end_text(a.unit_id or "", a.id) if a else link.a_connector,
                end_text(b.unit_id or "", b.id) if b else link.b_connector,
                labels.get(link.id, "") or "not known from the signals",
                link.harness_id or "none yet",
            ])  # fmt: skip
        return rows

    # 3 device interfaces --------------------------------------------------------------------

    def _devices(self) -> None:
        d, p = self.doc, self.p
        d.add(PageBreak())
        d.heading(1, "Device interfaces", anchor="sec-devices")
        d.add(
            Para.of(
                "One section for each device: its properties, its connectors, and the pins of each connector."
            )
        )
        if not self.units:
            d.add(Para.of("The design has no device yet."))
        cats = describe.unit_categories(p)
        for uid in self.units:
            u = p.units[uid]
            anchor = anchor_of("dev", uid)
            d.heading(2, f"{uid}: {u.name}", anchor=anchor)
            looks = dk.looks_for(p, uid, cats)
            kind = looks.kind.label + (" (set by hand)" if looks.source == "manual" else "")
            state = dc.check_state(p, uid)
            props: list[list[Inline]] = [
                ["Name", u.name],
                ["Kind", kind],
                ["Subsystem", u.subsystem],
                ["Zone", u.zone or NOT_STATED],
                ["Side", u.side],
                ["Checked", dc.state_text(u.checked, state)],
            ]
            proposed = dc.proposed_icd(p, uid)
            if proposed:
                props.append(["Device ICD", proposed])
            if u.notes:
                props.append(["Notes", u.notes])
            refs = self._ref(anchor)
            if refs:
                props.append(["Open items", refs])
            d.add(props_table(props, keep_with_next=True))
            cons = self.boxes.get(uid, [])
            if not cons:
                d.add(Para.of("The device has no connector yet."))
                continue
            d.add(
                _table(
                    [
                        "Connector",
                        "Port",
                        "Part",
                        "Gender",
                        "Pins used",
                        "Mates with",
                        "Source ICD",
                    ],
                    [self._connector_row(c) for c in cons],
                    mono=frozenset({0}),
                )
            )
            for c in cons:
                self._connector(c)

    def _part_text(self, pid: str) -> str:
        part = self.p.parts.get(pid)
        if part is None:
            return pid
        name = " ".join(v for v in (part.manufacturer, part.part_number) if v)
        return f"{pid} ({name})" if name else pid

    def _mating(self, c: Connector) -> str:
        found = sorted(
            {
                (h.id, cc.part_id)
                for h in self.p.harnesses.values()
                for cc in h.connectors
                if cc.mates_with == c.id
            }
        )
        if found:
            return "; ".join(f"{part} ({hid})" for hid, part in found)
        part = self.p.parts.get(c.part_id)
        if part is not None and part.mates_with:
            return f"{part.mates_with} (by the part)"
        return NOT_STATED

    def _connector_row(self, c: Connector) -> list[Inline]:
        part = self.p.parts.get(c.part_id)
        total = len(c.pins) if c.pins else (part.pin_count if part and part.pin_count else 0)
        used = sum(1 for pin in c.pins if self._used(c, pin))
        source = " ".join(v for v in (c.source_doc, c.source_version) if v) or TBD
        return [
            [Run(c.id, "mono", link="#" + anchor_of("con", c.id))],
            c.name, self._part_text(c.part_id), c.gender, f"{used} of {total}", self._mating(c), source,
        ]  # fmt: skip

    def _connector(self, c: Connector) -> None:
        d = self.doc
        anchor = anchor_of("con", c.id)
        d.heading(3, f"Connector {c.id}", anchor=anchor, toc=False)
        facts: list[Run] = [
            Run("Port ", "bold"),
            Run(c.name),
            Run("   Part ", "bold"),
            Run(self._part_text(c.part_id)),
            Run("   Gender ", "bold"),
            Run(c.gender),
        ]
        if c.keying:
            facts += [Run("   Keying ", "bold"), Run(c.keying)]
        if c.carries:
            names = [
                self.p.interface_types[t].name if t in self.p.interface_types else t
                for t in c.carries
            ]
            facts += [Run("   Carries ", "bold"), Run(", ".join(names))]
        face = layout_of(self.p, c)
        if face is not None and any(face.rows):
            face_rows = RowLayout(rows=[list(r) for r in face.rows if r], rings=face.rings)
            whose = {"own": "its own", "part": f"of part {face.source_id}"}.get(
                face.source, face.source_id
            )
            facts += [Run("   Face rows ", "bold"), Run(f"{layout_text(face_rows)} ({whose})")]
        d.add(Para(runs_of_inline(facts), size=8.6, space_after=3.0, keep_with_next=True))
        src: list[Run] = [Run("Source ICD ", "bold")]
        if c.source_doc:
            src.append(
                Run(
                    " ".join(v for v in (c.source_doc, c.source_version or f"(version {TBD})") if v)
                )
            )
            if c.source_link:
                src += [Run("   "), Run(c.source_link, link=c.source_link)]
        else:
            src.append(Run(TBD, "bold"))
        refs = self._ref(anchor)
        if refs:
            src += [Run("   Open items ", "bold"), *refs]
        d.add(Para(src, size=8.6, space_after=4.0, keep_with_next=True))
        if c.notes:
            d.add(Para.of(c.notes, size=8.6, space_after=4.0, keep_with_next=True))
        rows = self._pin_rows(c)
        if rows:
            d.add(
                _table(
                    [
                        "Pin",
                        "Signal",
                        "Role",
                        "Dir.",
                        "Level",
                        "Current (A)",
                        "Interface",
                        "Far end",
                        "Harness",
                        "Wire",
                    ],
                    rows,
                    mono=frozenset({0}),
                    widths=list(PIN_WIDTHS),
                )
            )
        else:
            d.add(Para.of("The connector has no pins yet."))

    def _spare(self, c: Connector, pin: Pin) -> bool:
        stated = pin.signal or pin.role not in ("", "spare") or pin.level or pin.current_a
        return not (stated or self._used(c, pin))

    def _pin_rows(self, c: Connector) -> list[list[Inline]]:
        """The rows of the pin table; three or more spare pins in a row are one row."""
        rows: list[list[Inline]] = []
        run: list[Pin] = []

        def flush() -> None:
            if len(run) >= 3:
                text = f"spare ({len(run)} pins)"
                rows.append(
                    [
                        f"{run[0].id}–{run[-1].id}",
                        [Run(text, "italic", colour="#5B6573")],
                        *[NOT_STATED] * 8,
                    ]
                )
            else:
                rows.extend(self._pin_row(c, x) for x in run)
            run.clear()

        for pin in sorted(c.pins, key=lambda x: natural_key(x.id)):
            if self._spare(c, pin):
                run.append(pin)
                continue
            flush()
            rows.append(self._pin_row(c, pin))
        flush()
        return rows

    def _pin_row(self, c: Connector, pin: Pin) -> list[Inline]:
        used = self._used(c, pin)
        need_level, need_current, need_direction = self._needs(c, pin)
        if not used and not pin.signal:
            signal: Inline = [Run("spare", "italic", colour="#5B6573")]
        else:
            signal = pin.signal or TBD
        role_text = self._role(c, pin) if pin.signal else pin.role
        role: Inline = (
            [Run(ROLE_WORDS.get(role_text, role_text), "regular" if pin.role else "italic")]
            if role_text
            else NOT_STATED
        )
        direction, stated = self._direction(c, pin)
        if direction:
            dir_cell: Inline = [Run(direction, "regular" if stated else "italic")]
        else:
            dir_cell = TBD if need_direction else NOT_STATED
        level: Inline = pin.level or (TBD if need_level else NOT_STATED)
        if pin.current_a is not None:
            current: Inline = data_num(pin.current_a)
        else:
            current = TBD if need_current else NOT_STATED
        iface: Inline = NOT_STATED
        if pin.interface_id:
            iface = [Run(pin.interface_id, link="#" + anchor_of("if", pin.interface_id))]
        else:
            for link in self.p.links.values():
                for pair in link.pairs:
                    side = (
                        (pair.a_pin, pair.b_pin)
                        if link.a_connector == c.id
                        else (pair.b_pin, pair.a_pin)
                        if link.b_connector == c.id
                        else None
                    )
                    if side and side[0] == pin.id:
                        key = (link.id, pair.a_pin, pair.b_pin)
                        name = self.link_names.get(key, "")
                        iface = [
                            Run(link.id, link="#" + anchor_of("link", link.id)),
                            Run(f": {name}" if name else ""),
                        ]
        ends = self.far.get((c.id, pin.id), [])
        far: Inline = NOT_STATED
        harness, wires = NOT_STATED, NOT_STATED
        if ends:
            far_runs: list[Run] = []
            for k, e in enumerate(ends):
                if k:
                    far_runs.append(Run("\n"))
                text = e.text or end_text(e.device, e.connector, e.pin)
                far_runs.append(
                    Run(text, link="#" + anchor_of("con", e.connector) if not e.text else "")
                )
            far = far_runs
            harness = ", ".join(sorted({e.harness for e in ends if e.harness})) or "none yet"
            wires = ", ".join(sorted({w for e in ends for w in e.wires})) or NOT_STATED
        return [pin.id, signal, role, dir_cell, level, current, iface, far, harness, wires]

    # 4 interfaces and connections -------------------------------------------------------------

    def _interfaces(self) -> None:
        d, p = self.doc, self.p
        d.add(PageBreak())
        d.heading(1, "Interfaces and connections")
        d.add(
            Para.of(
                "Each interface and each connection: its ends, what it carries, the pin pairs, the shields and the currents."
            )
        )
        d.heading(2, "Interfaces")
        if not p.interfaces:
            d.add(Para.of("The design has no interface. The connections below join the devices."))
        for i in sorted(p.interfaces.values(), key=lambda x: natural_key(x.id)):
            self._interface(i)
        d.heading(2, "Connections")
        if not p.links:
            d.add(Para.of("The design has no connection. The interfaces above join the devices."))
        for link in sorted(p.links.values(), key=lambda x: natural_key(x.id)):
            self._link(link)

    def _interface(self, i: InterfaceInstance) -> None:
        d, p = self.doc, self.p
        anchor = anchor_of("if", i.id)
        d.heading(3, f"{i.id}: {i.name}", anchor=anchor, toc=False)
        t = p.interface_types.get(i.type_id)
        ends = [
            end_text(e.unit_id, e.connector_id or "")
            if e.connector_id
            else f"{e.unit_id}, connector {TBD}"
            for e in i.endpoints
        ]
        power = t is not None and t.category == "power"
        props: list[list[Inline]] = [
            [
                "Type",
                [
                    Run(
                        t.name if t else i.type_id,
                        link="#" + anchor_of("type", i.type_id) if t else "",
                    )
                ],
            ],
            ["Ends", " and ".join(ends) or TBD],
            ["Chain", i.redundancy],
            [
                "Flow",
                {
                    "a_to_b": "from the first end to the second",
                    "b_to_a": "from the second end to the first",
                    "bidirectional": "both ways",
                }.get(i.flow, "not stated"),
            ],
            [
                "Maximum current",
                f"{data_num(i.max_current_a)} A"
                if i.max_current_a is not None
                else (TBD if power else NOT_STATED),
            ],
            [
                "Voltage",
                f"{data_num(i.voltage_v)} V"
                if i.voltage_v is not None
                else (TBD if power else NOT_STATED),
            ],
        ]
        if i.requirement_id:
            props.append(["Requirement", i.requirement_id])
        if i.notes:
            props.append(["Notes", i.notes])
        refs = self._ref(anchor)
        if refs:
            props.append(["Open items", refs])
        d.add(props_table(props, keep_with_next=True))
        wires = self._wires_of(i.id)
        if not wires:
            pins = [
                (c, pin)
                for c in p.connectors.values()
                for pin in c.pins
                if pin.interface_id == i.id
            ]
            if pins:
                rows: list[list[Inline]] = [
                    [end_text(c.unit_id or "", c.id), pin.id, pin.signal or TBD]
                    for c, pin in sorted(
                        pins, key=lambda x: (natural_key(x[0].id), natural_key(x[1].id))
                    )
                ]
                d.add(_table(["Device connector", "Pin", "Signal"], rows))
            d.add(
                Note(
                    "open",
                    "Not in a harness",
                    [
                        "No harness carries this interface yet. Its pin pairs follow when a harness is made."
                    ],
                )
            )
            return
        first = i.endpoints[0].unit_id if i.endpoints else ""
        rows = []
        shields: dict[str, tuple[Harness, ShieldGroup]] = {}
        for h, wid in wires:
            w = next(x for x in h.wires if x.id == wid)
            ends_w = [
                self._wire_end(h, w.from_connector, w.from_pin),
                self._wire_end(h, w.to_connector, w.to_pin),
            ]
            if ends_w[1][0] == first and ends_w[0][0] != first:
                ends_w.reverse()
            group = next((sg for sg in h.shields if wid in sg.wire_ids), None)
            if group is not None:
                shields[group.id] = (h, group)
            rows.append([
                w.signal or TBD, ends_w[0][1], ends_w[1][1], [Run(wid, "mono")], h.id,
                f"{group.id} ({SHIELD_KIND_WORDS.get(group.kind, group.kind)})" if group else NOT_STATED,
            ])  # fmt: skip
        d.add(
            _table(
                ["Signal", "End A", "End B", "Wire", "Harness", "Pair or shield"],
                rows,
                space_after=5.0,
                widths=[0.13, 0.21, 0.21, 0.12, 0.09, 0.24],
            )
        )
        if any(g.kind != "twisted_pair" for _h, g in shields.values()):
            srows: list[list[Inline]] = []
            for gid in sorted(shields, key=natural_key):
                h, g = shields[gid]
                srows.append(
                    [
                        gid,
                        SHIELD_KIND_WORDS.get(g.kind, g.kind),
                        self._shield_end(g, "a"),
                        self._shield_end(g, "b"),
                    ]
                )
            d.add(_table(["Group", "Kind", "End A", "End B"], srows, space_after=5.0))
        d.add(Spacer(4.0))

    def _wire_end(self, h: Harness, cid: str, pin: str) -> tuple[str, str]:
        c = next((x for x in h.connectors if x.id == cid), None)
        box = self.p.connectors.get(c.mates_with or "") if c is not None else None
        if box is not None and box.unit_id:
            return box.unit_id, end_text(box.unit_id, box.id, pin)
        role = c.role if c is not None else "unknown"
        return "", f"{cid} pin {pin} ({'loose end' if role == 'loose' else role + ' connector'})"

    def _shield_end(self, g: ShieldGroup, which: str) -> str:
        end: str = g.end_a if which == "a" else g.end_b
        place = g.at_a if which == "a" else g.at_b
        text = SHIELD_END_WORDS.get(end, end)
        if g.kind == "twisted_pair":
            return "no shield"
        if place is not None:
            bits = [place.connector]
            if place.pin:
                bits.append(f"pin {place.pin}")
            if place.backshell:
                bits.append(f"backshell {place.backshell}")
            text += f", at {' '.join(bits)}"
        elif end != "floating":
            text += ", place not stated"
        return text

    def _link(self, link: Link) -> None:
        d, p = self.doc, self.p
        anchor = anchor_of("link", link.id)
        a, b = p.connectors.get(link.a_connector), p.connectors.get(link.b_connector)
        title = link.name or f"{link.a_connector} to {link.b_connector}"
        d.heading(3, f"{link.id}: {title}", anchor=anchor, toc=False)
        labels = carried_labels(p)
        props: list[list[Inline]] = [
            [
                "Ends",
                f"{end_text(a.unit_id or '', a.id) if a else link.a_connector} and {end_text(b.unit_id or '', b.id) if b else link.b_connector}",
            ],
            ["Carries", labels.get(link.id, "") or "not known from the signals"],
            ["Harness", link.harness_id or "none yet"],
        ]
        if link.note:
            props.append(["Note", link.note])
        refs = self._ref(anchor)
        if refs:
            props.append(["Open items", refs])
        d.add(props_table(props, keep_with_next=True))
        rows: list[list[Inline]] = []
        for pair in sorted(link.pairs, key=lambda x: (natural_key(x.a_pin), natural_key(x.b_pin))):
            pa = next((x for x in a.pins if x.id == pair.a_pin), None) if a else None
            pb = next((x for x in b.pins if x.id == pair.b_pin), None) if b else None
            rows.append([
                pair.a_pin, (pa.signal if pa else "") or TBD, pair.b_pin, (pb.signal if pb else "") or TBD,
                self.link_names.get((link.id, pair.a_pin, pair.b_pin), "") or NOT_STATED,
            ])  # fmt: skip
        if rows:
            d.add(
                _table(
                    [
                        f"{link.a_connector} pin",
                        "Signal",
                        f"{link.b_connector} pin",
                        "Signal",
                        "Interface type",
                    ],
                    rows,
                    mono=frozenset({0, 2}),
                    space_after=5.0,
                )
            )
        d.add(Spacer(4.0))

    # 5 harnesses ------------------------------------------------------------------------------

    def _harnesses(self) -> None:
        d, p = self.doc, self.p
        d.add(PageBreak())
        d.heading(1, "Harnesses")
        d.add(
            Para.of(
                "Which harness makes which interfaces and connections, and its release state. The build workbook of each harness gives its wires, lengths and parts."
            )
        )
        if not p.harnesses:
            d.add(Para.of("The design has no harness yet."))
            return
        rows: list[list[Inline]] = []
        for h in sorted(p.harnesses.values(), key=lambda x: natural_key(x.id)):
            carries = sorted({w.interface_id for w in h.wires if w.interface_id}, key=natural_key)
            carries += sorted(
                (x.id for x in p.links.values() if x.harness_id == h.id), key=natural_key
            )
            ends = sorted({c.mates_with for c in h.connectors if c.mates_with}, key=natural_key)
            state = STATE_WORDS.get(describe.harness_state(h, p), h.status)
            release = state
            if h.status == "released":
                who = ", ".join(v for v in (h.released_on, h.approver) if v)
                release = f"released{' ' + who if who else ''}"
            rows.append([
                [Run(h.id, "mono")], h.name, h.version, release, ORIGIN_WORDS.get(self.origins.get(h.id, ""), ""),
                ", ".join(carries) or NOT_STATED, ", ".join(ends) or NOT_STATED,
            ])  # fmt: skip
        d.add(
            _table(
                ["Harness", "Name", "Version", "State", "Made by", "Carries", "Device connectors"],
                rows,
            )
        )

    # 6 open items -----------------------------------------------------------------------------

    def _open_items(self) -> None:
        d = self.doc
        d.add(PageBreak())
        d.heading(1, "Open items", anchor="sec-open")
        if not self.items:
            d.add(
                Note(
                    "ok",
                    "No open item",
                    [
                        "The design holds every value this document asks for, and no error finding is open."
                    ],
                )
            )
        else:
            d.add(
                Para.of(
                    f"{count(len(self.items), 'item is', 'items are')} open. Each says what is missing and where to set it. Tick an item when it is done, then make the document again: a closed item is no longer listed.",
                    keep_with_next=True,
                )
            )
            rows: list[list[Inline]] = []
            for it in self.items:
                where: Inline = [Run(it.where, link="#" + it.anchor if it.anchor else "")]
                rows.append([[Run(it.number, "bold")], where, it.what, _action_runs(it.action), ""])
            d.add(
                _table(
                    ["No.", "Where", "What is open", "What to do", DONE],
                    rows,
                    widths=[0.08, 0.17, 0.33, 0.34, 0.08],
                    row_anchors=["oi-" + it.number for it in self.items],
                )
            )
        d.heading(2, "Findings of the checks", anchor="sec-findings")
        errors = [f for f in self.findings if f.severity == "error" and f.waiver is None]
        warnings = [f for f in self.findings if f.severity == "warning" and f.waiver is None]
        waived = [f for f in self.findings if f.waiver is not None]
        d.add(
            Para.of(
                f"The logical checks and the design rules give {count(len(errors), 'open error', 'open errors')}, {count(len(warnings), 'open warning', 'open warnings')} and {count(len(waived), 'waived finding or deviation', 'waived findings or deviations')}. Each open error is an item above. The command drc lists them all, and so does the file system/drc_report.md of the outputs."
            )
        )
        if warnings:
            rows = [[[Run(f.id, "mono")], f.title] for f in warnings[:60]]
            d.add(_table(["Open warning", "Statement"], rows, widths=[0.36, 0.64]))
            if len(warnings) > 60:
                d.add(
                    Para.of(
                        f"{count(len(warnings) - 60, 'more warning', 'more warnings')}: see the command drc."
                    )
                )

    # annex A ----------------------------------------------------------------------------------

    def _annex(self) -> None:
        d, p = self.doc, self.p
        d.add(PageBreak())
        d.heading(1, "Interface types", annex=True, anchor="annex-types")
        types = self._types_used()
        if not types:
            d.add(Para.of("The design uses no interface type."))
        for tid in types:
            t = p.interface_types[tid]
            anchor = anchor_of("type", tid)
            d.heading(2, f"{t.name} ({tid})", anchor=anchor)
            props: list[list[Inline]] = [
                ["Category", CATEGORY_WORDS.get(t.category, t.category)],
                ["Construction", t.construction.replace("_", " ")],
                ["Shielding", t.shielding.replace("_", " ")],
                [
                    "Impedance",
                    f"{data_num(t.impedance_ohm)} Ω"
                    if t.impedance_ohm is not None
                    else (TBD if t.construction in ("coax", "twinax") else NOT_STATED),
                ],
                ["EMC class", t.emc_class or NOT_STATED],
                [
                    "Default gauge",
                    f"AWG {t.default_gauge_awg}" if t.default_gauge_awg is not None else NOT_STATED,
                ],
                [
                    "Status",
                    "EXAMPLE data, not verified" if t.unverified else "verified by the project",
                ],
            ]
            if t.notes:
                props.append(["Notes", t.notes])
            refs = self._ref(anchor)
            if refs:
                props.append(["Open items", refs])
            d.add(props_table(props, keep_with_next=True))
            sig = [[s.name, s.direction, s.pair or NOT_STATED] for s in t.signals]
            if sig:
                d.add(
                    _table(
                        ["Signal", "Direction", "Pair"],
                        sig,
                        mono=frozenset({0}),
                        widths=[0.4, 0.3, 0.3],
                    )
                )


TBD_COLOUR = "#A34E00"  # an open value stands out in a table, also in grey print (bold)


def _table(header: list[str] | None, rows: Sequence[Sequence[Inline]], **kw: Any) -> Table:
    """A table whose TBD cells are bold and coloured, so a reader sees what is open."""
    marked = [[[Run(TBD, "bold", colour=TBD_COLOUR)] if c == TBD else c for c in r] for r in rows]
    return Table(header, marked, **kw)


def props_table(props: Sequence[Sequence[Inline]], keep_with_next: bool = False) -> Table:
    """Properties as a table of two pairs a row (name, value, name, value); a long value (more
    than 40 characters, or the open items) takes a row of its own."""
    rows: list[list[Inline]] = []
    pending: list[Inline] = []
    for name, value in props:
        wide = not isinstance(value, str) and name == "Open items" or len(_text(value)) > 40
        if wide:
            if pending:
                rows.append([*pending, "", ""])
                pending = []
            rows.append([name, value, "", ""])
            continue
        pending += [name, value]
        if len(pending) == 4:
            rows.append(pending)
            pending = []
    if pending:
        rows.append([*pending, "", ""])
    return _table(
        None,
        rows,
        bold_cols=frozenset({0, 2}),
        zebra=False,
        widths=[0.17, 0.33, 0.17, 0.33],
        spans={k for k, r in enumerate(rows) if r[2] == "" and r[3] == ""},
        space_after=5.0,
        keep_with_next=keep_with_next,
    )


def _text(value: Inline) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, Run):
        return value.text
    return "".join(v if isinstance(v, str) else v.text for v in value)


def count(n: int, one: str, many: str) -> str:
    """`1 device`, `2 devices`: the number and the word that goes with it."""
    return f"{n} {one if n == 1 else many}"


def pin_ranges(pins: Sequence[str]) -> str:
    """Pins in reading order, runs of numbers written as ranges: `1 to 9, 12, A1`."""
    out: list[str] = []
    run: list[int] = []

    def flush() -> None:
        if run:
            out.append(f"{run[0]} to {run[-1]}" if len(run) > 2 else ", ".join(map(str, run)))
            run.clear()

    for pin in pins:
        if pin.isdigit() and str(int(pin)) == pin and (not run or int(pin) == run[-1] + 1):
            run.append(int(pin))
            continue
        flush()
        if pin.isdigit() and str(int(pin)) == pin:
            run.append(int(pin))
        else:
            out.append(pin)
    flush()
    return ", ".join(out)


def runs_of_inline(parts: Sequence[Run | str]) -> list[Run]:
    return [Run(x) if isinstance(x, str) else x for x in parts]


def _action_runs(text: str) -> list[Run]:
    """The text of an action: `command` in monospace, *place* in italic."""
    out: list[Run] = []
    for k, part in enumerate(text.split("`")):
        if k % 2:
            out.append(Run(part, "mono"))
            continue
        for j, bit in enumerate(part.split("*")):
            if bit:
                out.append(Run(bit, "italic" if j % 2 else "regular"))
    return out


def icd_document(
    project: Project, stamp: Stamp | None = None, options: IcdOptions | None = None
) -> tuple[Document, list[OpenItem]]:
    """The document (not yet laid out) and its open items."""
    builder = _Icd(project, stamp or stamp_of(project), options or IcdOptions())
    doc = builder.build()
    return doc, builder.items


def icd_pdf(
    project: Project, stamp: Stamp | None = None, options: IcdOptions | None = None
) -> bytes:
    """The interface control document of the project as the bytes of a PDF."""
    doc, _items = icd_document(project, stamp, options)
    return doc.build()


__all__ = ["ICD_PDF", "TBD", "IcdOptions", "OpenItem", "icd_document", "icd_pdf"]
