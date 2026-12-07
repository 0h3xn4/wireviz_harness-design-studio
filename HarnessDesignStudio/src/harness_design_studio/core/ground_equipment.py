# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Ground equipment in one step (design of 5.5.0, `docs/ait/DESIGN_5.5_GSE.md` section 5, part E).

    names = template_names()                    # [("CIT", "Communication interface tester"), ...]
    plan = plan_add_ground(project, "FL", name="Chamber flange")   # one undo step
    jumpers = parse_jumpers(project, "OBC1-J1", "1-2, 3-4")
    ops, hid, notes = plan_plug(project, "inhibit", "OBC1-J1", jumpers)

The templates are a device library shipped with the tool: one `NAME.device.json` per template in
`resources/ground_equipment/` (written by `tools/build_ground_equipment.py`), read with the code of
2.2.0 (`core/device_library.py`). Each keeps the rules of `core/device_file.py`; its parts are
project parts of category connector, pending and unverified (EXAMPLE data), made once per project.
A device added from it is an unlinked copy (no import record): a later version of the tool changes
nothing in the project. Its kind is set: ground support, except for the umbilical connector, which
is flight hardware with a ground side.

The pass-through pairs of a template (`PASS_THROUGH`; section 6.2) cannot be stored in a device
file. `plan_add_ground` gives them as connector-ID pairs of the new device; the setting that keeps
them (`model.pass_through`) is part C of the design.

Two templates are harnesses, not devices: the inhibit plug (red tag; the safe plug of the design)
and the enable plug (green tag; the arm plug). The screen says *inhibit* for *safe*, a word the
text a person sees does not use (`tests/test_promise_words.py`). A plug is a cable connector that
plugs into a device connector, with jumper wires from pin to pin of that one connector
(`plan_plug`).

Nothing here changes the project format."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from functools import cache
from typing import Any

from harness_design_studio.resources import ground_equipment_path

from . import device_library as dl
from .commands import Op
from .devices import check_pin
from .edit import EditError, clone_with
from .io import canonical
from .manual_harness import plan_add_connector, plan_new_harness
from .model import Project
from .wires import plan_add_wires

# The templates, in the order of the list of the design (section 5.2).
TEMPLATE_IDS: tuple[str, ...] = (
    "CIT",
    "BOB",
    "PIT",
    "PSU",
    "ELOAD",
    "BATSIM",
    "SASIM",
    "FL",
    "UMB",
    "SAVER",
    "PP",
    "SCOPE",
    "DMM",
)
NOTE = "EXAMPLE pinout. Check it against the manual of your equipment."
PART_PREFIX = "GSE-EXAMPLE-"

# The connectors of a template that pass through pin for pin (connector tails; section 6.2).
PASS_THROUGH: dict[str, tuple[tuple[str, str], ...]] = {
    "BOB": (("J1", "J2"), ("J1", "TP")),
    "PIT": (("J1", "J2"), ("J1", "TP")),
    "FL": (("J1O", "J1I"), ("J2O", "J2I"), ("J3O", "J3I"), ("J4O", "J4I")),
    "UMB": (("J1O", "J1I"),),
    "SAVER": (("J1", "J2"),),
    "PP": (("F1", "R1"), ("F2", "R2"), ("F3", "R3"), ("F4", "R4")),
}


@dataclass(frozen=True)
class Plug:
    """A harness template: a plug with jumpers. `flight` False: an inhibit plug, which comes off
    before flight (a test harness once the test harness IDs of 5.4.0 are in)."""

    id: str
    prefix: str  # the start of the harness name
    flight: bool


PLUGS: dict[str, Plug] = {
    "inhibit": Plug("inhibit", "Inhibit plug (red tag)", False),
    "enable": Plug("enable", "Enable plug (green tag)", True),
}


class GroundEquipmentError(EditError):
    """A template cannot be found or read; the message says why."""


# ---- the templates ------------------------------------------------------------------------------


@cache
def _read(tid: str) -> dict[str, Any]:
    folder = ground_equipment_path()
    if folder is None:
        raise GroundEquipmentError("The ground equipment templates are not installed.")
    path = folder / f"{tid}.device.json"
    try:
        data = canonical.loads_strict(path.read_bytes())
    except OSError as exc:
        raise GroundEquipmentError(f"The template {tid} could not be read.") from exc
    return dl.check_library(data)


def template_data(tid: str) -> dict[str, Any]:
    """The content of the template `tid` (a one-device file; a fresh copy each call)."""
    if tid not in TEMPLATE_IDS:
        raise GroundEquipmentError(f"There is no ground equipment template '{tid}'.")
    return canonical.loads_strict(canonical.dumps(_read(tid)))  # type: ignore[no-any-return]


def template_name(tid: str) -> str:
    return str(template_data(tid)["devices"][0]["unit"]["name"])


def template_names() -> list[tuple[str, str]]:
    """(ID letters, name) of every template, in the order of the design."""
    return [(tid, template_name(tid)) for tid in TEMPLATE_IDS]


def template_connectors(tid: str) -> list[tuple[str, str, list[str]]]:
    """(connector name, what it is for, pin names) of a template: the pin name is the signal
    where the template gives one, else the pin number. For a preview of the template."""
    rec = template_data(tid)["devices"][0]
    return [
        (
            str(c["name"]),
            str(c.get("notes", "")),
            [str(p.get("signal") or p["id"]) for p in c["pins"]],
        )
        for c in rec["connectors"]
    ]


def find_template(text: str) -> str:
    """The template ID that `text` names: its ID letters or its name, without regard to case."""
    want = text.strip().casefold()
    for tid, name in template_names():
        if want in (tid.casefold(), name.casefold()):
            return tid
    raise GroundEquipmentError(
        f"There is no ground equipment template '{text.strip()}'. "
        f"The templates are {', '.join(TEMPLATE_IDS)}."
    )


# ---- adding a device ----------------------------------------------------------------------------


@dataclass
class GroundPlan:
    ops: list[Op]
    unit_id: str
    template_id: str
    pass_through: list[tuple[str, str]] = field(default_factory=list)  # connector-ID pairs
    notes: list[str] = field(default_factory=list)


def free_device_id(project: Project, letters: str) -> str:
    """`FL1`, `FL2` ...: the first ID of these letters that the project does not use."""
    taken = {u.casefold() for u in project.units} | {c.casefold() for c in project.all_connectors()}
    n = 1
    while f"{letters}{n}".casefold() in taken:
        n += 1
    return f"{letters}{n}"


def plan_add_ground(project: Project, template_id: str, name: str | None = None) -> GroundPlan:
    """The ops that add the template `template_id` as a new device (one undo step): its ID is the
    template's letters and the next free number (`FL1`), its name `name` or the template's, its
    kind and pins as in the template, and the parts it needs that the project lacks."""
    if project.read_only:
        raise EditError("This project is open read-only; nothing can be added.")
    data = template_data(template_id)
    rec = data["devices"][0]
    uid = free_device_id(project, template_id)
    unit = rec["unit"]
    unit["id"] = uid
    title = (name or "").strip()
    if title:
        unit["name"] = title
    for c in rec["connectors"]:
        c["id"] = f"{uid}-{dl.connector_tail(str(c['id']), template_id)}"
        c["unit_id"] = uid
    plan = dl.plan_device_import(project, data, [uid])
    row = plan.rows[0] if plan.rows else None
    if row is None or not row.ok:
        raise EditError(row.message if row else f"The template {template_id} could not be added.")
    pairs = [(f"{uid}-{a}", f"{uid}-{b}") for a, b in PASS_THROUGH.get(template_id, ())]
    notes = [n for n in plan.notes if not n.startswith("Part ")]
    return GroundPlan(plan.ops, row.new_id, template_id, pairs, notes)


# ---- the plugs ----------------------------------------------------------------------------------

_JUMPER_SPLIT = re.compile(r"[,;\n]+")
_JUMPER_SEPS = (">", ":", "/", " ", "-")


def find_plug(text: str) -> Plug:
    want = text.strip().casefold()
    for plug in PLUGS.values():
        if want in (plug.id, plug.prefix.casefold()):
            return plug
    raise GroundEquipmentError(f"There is no plug template '{text.strip()}'.")


def parse_jumpers(project: Project, connector_id: str, text: str) -> list[tuple[str, str]]:
    """The jumpers typed as pin pairs, `1-2, 3-4` (or `1:2`, `1 2`, `1>2`), on the pins of the
    device connector `connector_id`. A pin name may itself hold a dash: the pair is split where
    both halves are pins of the connector. Raises `EditError` with the reason."""
    box = project.connectors.get(connector_id)
    if box is None or box.role != "box":
        raise EditError(f"'{connector_id}' is not a connector of a device.")
    pins = {p.id.casefold(): p.id for p in box.pins}
    out: list[tuple[str, str]] = []
    for item in (t.strip() for t in _JUMPER_SPLIT.split(text or "")):
        if not item:
            continue
        pair = _split_pair(item, pins)
        if pair is None:
            raise EditError(
                f"'{item}' is not a pair of pins of {connector_id}; write a jumper as 1-2."
            )
        if pair[0] == pair[1]:
            raise EditError(f"The jumper '{item}' starts and ends on the same pin.")
        out.append(pair)
    return out


def _split_pair(item: str, pins: dict[str, str]) -> tuple[str, str] | None:
    for sep in _JUMPER_SEPS:
        start = 0
        while (k := item.find(sep, start)) > 0:
            a, b = item[:k].strip(), item[k + len(sep) :].strip()
            if a.casefold() in pins and b.casefold() in pins:
                return pins[a.casefold()], pins[b.casefold()]
            start = k + 1
    return None


def plug_name(plug: Plug, connector_id: str, name: str | None = None) -> str:
    """The harness name: it starts with the plug's words (*Inhibit plug (red tag)*)."""
    title = (name or "").strip()
    if not title:
        return f"{plug.prefix} {connector_id}"
    if title.casefold().startswith(plug.prefix.casefold()):
        return title
    return f"{plug.prefix} {title}"


def plan_plug(
    project: Project,
    plug_id: str,
    connector_id: str,
    jumpers: Sequence[tuple[str, str]],
    name: str | None = None,
) -> tuple[list[Op], str, list[str]]:
    """The ops for a plug (one undo step): a new harness whose one connector plugs into the
    device connector `connector_id`, with a jumper wire for each pin pair. Returns the ops, the
    harness ID and notes. Raises `EditError` with the reason."""
    plug = find_plug(plug_id)
    box = project.connectors.get(connector_id)
    if box is None or box.role != "box":
        raise EditError(f"'{connector_id}' is not a connector of a device.")
    for a, b in jumpers:
        check_pin(a)
        check_pin(b)
    ops, hid = plan_new_harness(project, plug_name(plug, connector_id, name))
    more, cid = plan_add_connector(clone_with(project, ops), hid, mates_with=connector_id)
    ops += more
    if jumpers:
        ends = [(cid, a, cid, b, None) for a, b in jumpers]
        ops += plan_add_wires(clone_with(project, ops), hid, ends)
    notes: list[str] = []
    if not jumpers:
        notes.append("The plug has no jumper yet; add them in the harness editor.")
    return ops, hid, notes
