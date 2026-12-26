# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The pins of one link of the block diagram as the harnesses build it (roadmap R202).

The per-interface ICD, the connector, pin and signal at both units of one interface, is what a
systems engineer hands to a unit supplier and what the bench checks a mate against. The pins of
one device (`hds.device_pins`, R155) and the links across a subsystem boundary (R170, without
pins) do not give it: it was copied by hand from two device lists. This module gives it for one
link (`IF-5`), for the window **Pins of IF-5…** of the System tab, its Export… and `wires
--project DIR --link IF-5`:

- one section per model that the link needs (`hds.block_verify`: `Flatsat`, `EM`, `FM`, or `any`
  for a link to an EGSE, GSE or facility block), in the order of the check;
- in a section, one row per pair of box pins that a wire of a harness of that model joins
  between the two blocks (`block_verify.link_pairs`, the pins that the check of the lines reads:
  the connectors with the interface name, else those that carry no other planned interface of
  the pair), through matched inline pairs too: the box connector and pin at the from block, the
  signal (`TC_TX+ / TC_RX+` when the two ends name it differently), the line of the interface
  type that the wire carries at the from block (`config/types.json` `lines`, R71; `other` for a
  wire that carries none of them), the box connector and pin at the to block,
  the harnesses (all of a chain) and the wires at both ends, and the splices and joints passed
  (a net with a splice joins each pin at one end to each pin at the other: one row per pair);
- a line of the type that no wire of a harness carries is a row `missing` with that harness, as
  the warning `link-line-missing` says it; a type without lines leaves the column empty (not
  checked, rule 5);
- a model that no harness builds yet is a row `open`, and a harness that names the link but has
  no wire between the two blocks yet a row `no wire yet`; a harness that names the link but
  mates neither block (a block name in the wrong case, CHKH-09) a row `problem` with what the
  check says;
- a wire with a finding of the rules of a wire (`WIRE_RULES`: a power pin shorted to a return,
  two inputs or outputs joined, names that do not belong together) names the rules in Notes,
  and the line of its model counts those rows (CHKH-05): a crossed power and return pair reads
  like the normal TX/RX name pair of a data link otherwise;
- a harness of the folder that cannot be read is named in the line above the rows (CHKH-10):
  the rows of the others are listed, and a pin that it carries is missing from them.

It is a read-only view: nothing is written into a harness, a sidecar or the diagram, and the
block diagram never writes pins (rule 1). The harnesses are read through `hds.adapter`."""

from __future__ import annotations

import csv
import io
import json
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from hds.adapter import HarnessView
from hds.block_verify import (
    ANY,
    DONE,
    LINES_MISSING,
    NO_WIRE_YET,
    OPEN,
    PROBLEM,
    STARTED,
    LineCheck,
    ModelState,
    Planned,
    Verification,
    link_pairs,
    short,
    verify,
)
from hds.blocks import (
    FILE_NAME,
    BlocksError,
    Diagram,
    Interface,
    blocks_path,
    load_blocks,
    project_types,
)
from hds.connection_list import ProjectError, ProjectNets, load_views, readable_views
from hds.drc import run_rules
from hds.files import atomic_write, atomic_write_bytes
from hds.interfaces import NOT_GIVEN, DevicePin, FarEnd, device_pins
from hds.pin_rows import natural_key

FORMAT = "hds-link-pins"  # the `format` of the JSON
VERSION = 1
WIRED = ""  # the state of a row of two box pins that a wire joins
MISSING = "missing"  # a line of the interface type that no wire of the harness carries
NO_LINE = "other"  # a wire that carries none of the lines of the type (a supply wire, CHKH-07)
NO_LINE_WORDS = "not a line of the type"  # what NO_LINE says in the sentence of a row
PROBLEM_ROW = "problem"  # a harness names the link and the check cannot tie it (CHKH-09)
#: the rules of a wire whose findings a row names in Notes (CHKH-05)
WIRE_RULES = ("power-return-short", "wire-direction", "wire-signal-mismatch")
WIRED_WORD = "wired"  # the State cell of a wired row in the file (the window shows none)
#: the columns of the file that Export… and `wires --project DIR --link IF-5` write
EXPORT_COLUMNS = (
    "Model",
    "From block",
    "From connector",
    "From pin",
    "Signal",
    "Line",
    "To block",
    "To connector",
    "To pin",
    "Harness",
    "Wire",
    "State",
    "Notes",
)


def link_export_columns(i: Interface) -> tuple[str, ...]:
    """`EXPORT_COLUMNS` with the Signal heading naming the blocks of the link `i` (`Signal
    (OBC / TRX)`): `TC_TX+ / TC_RX+` gives the name at each end, and a supplier must not take
    the other unit's name for theirs (CHKH-08)."""
    return tuple(
        f"Signal ({i.from_block} / {i.to_block})" if c == "Signal" else c for c in EXPORT_COLUMNS
    )


EXPORT_WIDTHS = (16.0, 20.0, 18.0, 10.0, 28.0, 14.0, 20.0, 18.0, 10.0, 34.0, 30.0, 16.0, 40.0)
EXPORT_SUFFIXES = (".ods", ".csv", ".tsv")


@dataclass(frozen=True)
class LinkPin:
    """One row of the pins of a link: two box pins that a wire joins, or a row that says what
    is not there (`state`: `MISSING`, `NO_WIRE_YET` or `OPEN`). `harnesses`: the harness at the
    from block first, then the harnesses of the chain of inline pairs to the to block; `wires`:
    the wires on the pin at the from block (in the first harness), `far_wires`: those on the
    pin at the to block when that is in another harness (the last one)."""

    model: str
    from_connector: str = ""
    from_pin: str = ""
    signal: str = ""
    line: str = ""  # a line of the type, NO_LINE, or "" (the type has no lines; a state row)
    to_connector: str = ""
    to_pin: str = ""
    harnesses: tuple[str, ...] = ()
    kind: str | None = None
    wires: tuple[str, ...] = ()
    far_wires: tuple[str, ...] = ()
    state: str = WIRED
    notes: tuple[str, ...] = ()
    findings: tuple[str, ...] = ()  # the WIRE_RULES with a finding on its wires (CHKH-05)

    @property
    def wired(self) -> bool:
        return self.state == WIRED

    @property
    def harness(self) -> str:
        """The harness to open for the row: the one at the from block ("" for none)."""
        return self.harnesses[0] if self.harnesses else ""

    def harness_text(self) -> str:
        """`W103.yml (Flatsat)`, `W204.yml, W205.yml` for a chain, or ""."""
        names = ", ".join(self.harnesses)
        return f"{names} ({self.kind})" if names and self.kind else names

    def wire_text(self) -> str:
        """`W1:1`, with the wires of the far end in another harness after it: `W1:1; W205.yml
        W1:3`."""
        text = ", ".join(self.wires)
        if self.far_wires:
            far = f"{self.harnesses[-1]} {', '.join(self.far_wires)}"
            text = f"{text}; {far}" if text else far
        return text

    def notes_text(self) -> str:
        return "; ".join([*([self.state] if self.state else []), *self.notes])

    def cells(self) -> tuple[str, ...]:
        """The cells of the row in the window (`hds.gui.strings.LINKPINS_COLUMNS`)."""
        return (
            self.from_connector,
            self.from_pin,
            self.signal,
            self.line,
            self.to_connector,
            self.to_pin,
            self.harness_text(),
            self.wire_text(),
            self.notes_text(),
        )

    def export_cells(self, i: Interface) -> tuple[str, ...]:
        """The cells of the row in the file (`EXPORT_COLUMNS`): the blocks of the link `i` in
        each row, the state in a column of its own (`wired`, `missing`, `no wire yet`,
        `open`)."""
        names = ", ".join(self.harnesses)
        harness = f"{names} ({self.kind})" if names and self.kind else names
        return (
            self.model,
            i.from_block,
            self.from_connector,
            self.from_pin,
            self.signal,
            self.line,
            i.to_block,
            self.to_connector,
            self.to_pin,
            harness,
            self.wire_text(),
            self.state or WIRED_WORD,
            "; ".join(self.notes),
        )

    def sentence(self, i: Interface, several: bool = False) -> str:
        """The row as one sentence, for a screen reader: `PCDU J4 pin 1 to CAMERA J1 pin 1,
        +28V_CAM, not a line of the type: W103.yml (Flatsat), wire W1:1.`; with `several`
        models, the model first."""
        head = f"{self.model}: " if several else ""
        if self.state == OPEN:
            return f"{head}{OPEN}: {', '.join(self.notes)}."
        if self.state == MISSING:
            return f"{head}line {self.line} {MISSING}: no wire in {self.harness_text()}."
        if self.state == NO_WIRE_YET:
            return f"{head}{self.harness_text()}: {NO_WIRE_YET}."
        if self.state == PROBLEM_ROW:
            return f"{head}{PROBLEM_ROW}: {'; '.join(self.notes)}."
        where = (
            f"{i.from_block} {self.from_connector} pin {self.from_pin} to "
            f"{i.to_block} {self.to_connector} pin {self.to_pin}"
        )
        line = NO_LINE_WORDS if self.line == NO_LINE else self.line
        what = ", ".join(x for x in (self.signal, line) if x)
        many = "s" if len(self.wires) + len(self.far_wires) > 1 else ""
        wire = f", wire{many} {self.wire_text()}" if self.wire_text() else ""
        notes = f", {'; '.join(self.notes)}" if self.notes else ""
        return f"{head}{where}{', ' + what if what else ''}: {self.harness_text()}{wire}{notes}."

    def words(self) -> str:
        """What a filter looks in (case folded)."""
        return " ".join((self.model, *self.cells())).casefold()

    def items(self) -> tuple[str, ...]:
        """The items to select in the harness when the row is opened: its wires, else nothing
        (`hds.gui.commands` ids)."""
        return tuple(f"wire:{w}" for w in self.wires if ":" in w)

    def data(self) -> dict[str, Any]:
        return {
            "model": self.model,
            "from": {"connector": self.from_connector, "pin": self.from_pin},
            "to": {"connector": self.to_connector, "pin": self.to_pin},
            "signal": self.signal,
            "line": self.line,
            "harnesses": list(self.harnesses),
            "kind": self.kind,
            "wires": list(self.wires),
            "far_wires": list(self.far_wires),
            "state": self.state or WIRED_WORD,
            "notes": list(self.notes),
        }


@dataclass(frozen=True)
class Section:
    """The rows of one model of a link, with its state in the check (`ModelState`)."""

    model: str
    state: ModelState
    rows: tuple[LinkPin, ...]

    def wires(self) -> set[tuple[str, str]]:
        """The wires of its rows, each once: (harness, wire)."""
        out = {(r.harness, w) for r in self.rows if r.wired for w in r.wires}
        return out | {(r.harnesses[-1], w) for r in self.rows if r.wired for w in r.far_wires}

    def text(self, lines: Sequence[str]) -> str:
        """`Flatsat: 2 pin pairs, 2 wires in W103, every line of the type carried`, `FM: open,
        no harness yet`."""
        s = self.state
        names = ", ".join(short(h) for h in s.harnesses)
        if s.state == OPEN:
            return f"{self.model}: open, no harness yet"
        if s.state == STARTED:
            return f"{self.model}: {names} ({NO_WIRE_YET})"
        k, n = sum(r.wired for r in self.rows), len(self.wires())
        text = f"{self.model}: {k} pin pair{'' if k == 1 else 's'}, {n} wire{'' if n == 1 else 's'}"
        if names:  # a harness that mates no block of the link is named in its row (CHKH-09)
            text += f" in {names}"
        missing = list(dict.fromkeys(r.line for r in self.rows if r.state == MISSING))
        if s.state == PROBLEM:
            text += " (problem: see Check)"
        flagged = sum(1 for r in self.rows if r.wired and r.findings)
        if flagged:  # a crossed pair must not read as clean (CHKH-05)
            text += f", {flagged} row{'' if flagged == 1 else 's'} with rule findings (see Check)"
        if missing:
            text += f", {MISSING} {', '.join(missing)}"
        elif lines and n:
            text += ", every line of the type carried"
        return text


@dataclass(frozen=True)
class LinkPins:
    """The pins of one link (see the module): its sections, one per model."""

    interface: Interface
    lines: tuple[str, ...]  # the lines of its type (R71); () when the type lists none
    sections: tuple[Section, ...]
    unread: tuple[str, ...] = ()  # harnesses of the folder that cannot be read (CHKH-10)

    @property
    def rows(self) -> tuple[LinkPin, ...]:
        return tuple(r for s in self.sections for r in s.rows)

    @property
    def several(self) -> bool:
        return len(self.sections) > 1

    def of_model(self, model: str | None) -> LinkPins:
        """Only the section of `model` (and `any`); all for None."""
        if model is None:
            return self
        keep = tuple(s for s in self.sections if s.model.casefold() in (model.casefold(), ANY))
        return LinkPins(self.interface, self.lines, keep, self.unread)

    def summary(self) -> str:
        """`IF-5 (PCDU ↔ CAMERA, 28 V power camera), type power: Flatsat: 2 pin pairs, 2 wires
        in W103, every line of the type carried.`, with a note when the type lists no lines."""
        i = self.interface
        parts = [s.text(self.lines) for s in self.sections] or ["no model needs it"]
        text = f"{i.title}, type {i.type}: {'; '.join(parts)}."
        if not self.lines:
            text += f" Lines not checked: the type {i.type} lists none."
        if self.unread:  # the others are listed; a pin that it carries is missing (CHKH-10)
            names = "; ".join(_unread_text(u) for u in self.unread)
            text += (
                f" Not counted, it cannot be read: {names}. A pin that it carries is missing here."
            )
        return text

    def data(self) -> dict[str, Any]:
        i = self.interface
        return {
            "format": FORMAT,
            "version": VERSION,
            "interface": {
                "id": i.id,
                "name": i.name,
                "type": i.type,
                "from": i.from_block,
                "to": i.to_block,
            },
            "lines": list(self.lines),
            "models": [
                {"model": s.model, "state": s.state.state, "rows": [r.data() for r in s.rows]}
                for s in self.sections
            ],
        }

    def json(self) -> str:
        return json.dumps(self.data(), indent=2, ensure_ascii=False) + "\n"


def _unread_text(entry: str) -> str:
    """`W103.yml: why` on one line, the file name once when the reason starts with it."""
    name, _, why = " ".join(entry.split()).partition(": ")
    return why if why.startswith(name) else f"{name}: {why}"


def _line_of(signal: str, checks: Sequence[LineCheck]) -> str:
    """The line that the check of the lines gave to one of the signal names of a wire."""
    names = {s.strip() for s in signal.split(",") if s.strip()}
    return next((line for c in checks for line, s in c.given if s in names), "")


def _far_pin(pins: Sequence[DevicePin], p: DevicePin, f: FarEnd) -> DevicePin | None:
    """The pin of the far end `f` of `p` (in the last harness of its chain)."""
    harness = f.via[-1] if f.via else p.harness
    return next(
        (
            q
            for q in pins
            if (q.device, q.box_connector, q.pin, q.harness, q.connector)
            == (f.device, f.box_connector, f.pin, harness, f.harness_connector)
        ),
        None,
    )


def _wired_rows(
    diagram: Diagram,
    i: Interface,
    model: str,
    harnesses: Sequence[str],
    pins: Sequence[DevicePin],
    checks: Sequence[LineCheck],
    kinds: dict[str, str | None],
    lines: Sequence[str],
    findings_of: Callable[[str], Mapping[str, tuple[str, ...]]],
) -> tuple[list[LinkPin], set[str]]:
    """The rows of the pairs of box pins that the `harnesses` of one model join, each pair once
    (from the end at the from block), and the harnesses that gave a row. `findings_of(h)`: the
    rules of `WIRE_RULES` with a finding per wire of the harness `h`."""
    rows: dict[tuple[object, ...], LinkPin] = {}
    built: set[str] = set()
    for h in harnesses:
        for p, f in link_pairs(diagram, i, h, pins):
            if p.device != i.from_block:
                continue  # the same pair comes from the other end too
            built.add(h)
            chain = (p.harness, *f.via)
            far = _far_pin(pins, p, f)
            far_wires = far.wires if far is not None and far.harness != p.harness else ()
            there = far.signal if far is not None else ""
            signal = " / ".join(dict.fromkeys(x for x in (p.signal, there) if x))
            mine = [c for c in checks if c.harness in chain]
            # the line at the from block: taken from the far end, a +28V wire whose far end
            # names RTN read as the return of a crossed pair (CHKH-05); the far end only when
            # the from pin names no signal
            line = (_line_of(p.signal or there, mine)) if lines else ""
            rules = tuple(
                dict.fromkeys(
                    [
                        *(r for w in p.wires for r in findings_of(p.harness).get(w, ())),
                        *(r for w in far_wires for r in findings_of(chain[-1]).get(w, ())),
                    ]
                )
            )
            notes: tuple[str, ...] = (f"via {', '.join(f.joints)}",) if f.joints else ()
            if rules:
                notes += (f"Check: {', '.join(rules)}",)
            key = (p.box_connector, p.pin, f.box_connector, f.pin, chain, p.connector)
            rows.setdefault(
                key,
                LinkPin(
                    model,
                    p.box_connector or NOT_GIVEN,
                    p.pin,
                    signal,
                    line or (NO_LINE if lines else ""),
                    f.box_connector or NOT_GIVEN,
                    f.pin,
                    chain,
                    kinds.get(p.harness),
                    p.wires,
                    far_wires,
                    notes=notes,
                    findings=rules,
                ),
            )
    order = sorted(
        rows.values(),
        key=lambda r: (
            natural_key(r.from_connector),
            natural_key(r.from_pin),
            natural_key(r.to_connector),
            natural_key(r.to_pin),
            r.harnesses,
        ),
    )
    return order, built


def _missing_rows(
    model: str, lines: Sequence[str], checks: Sequence[LineCheck], kinds: dict[str, str | None]
) -> list[LinkPin]:
    """One row per line of the type that a harness of the model has no wire for (the warning
    `link-line-missing`), with the harnesses that lack it."""
    out: list[LinkPin] = []
    for line in lines:
        short_of = tuple(c.harness for c in checks if line in c.missing)
        if short_of:
            note = (f"no wire carries {line}",)
            kind = kinds.get(short_of[0])
            out.append(
                LinkPin(model, line=line, harnesses=short_of, kind=kind, state=MISSING, notes=note)
            )
    return out


def _section(
    diagram: Diagram,
    p: Planned,
    s: ModelState,
    pins: Sequence[DevicePin],
    kinds: dict[str, str | None],
    claims: Mapping[str, tuple[str, ...]],
    findings_of: Callable[[str], Mapping[str, tuple[str, ...]]],
    near: Sequence[str] = (),
    unread: Sequence[str] = (),
) -> Section:
    """The rows of one model. `near`: the check's words on a block of the link that a harness
    names in another case ("did you mean CAMERA?"); `unread`: the harnesses that cannot be
    read, which may build it."""
    i = p.interface
    if s.state != OPEN and not s.harnesses and p.problems:
        # a harness names the link and the check cannot tie it (a block name in the wrong case,
        # CHKH-09): "no harness builds it yet" sent the person to start a second one
        names = tuple(h for h in claims.get(i.id, ()) if kinds.get(h, s.model) in (s.model, None))
        names = names or claims.get(i.id, ())
        words = tuple(dict.fromkeys([*(f.message for f in p.problems), *near]))
        kind = kinds.get(names[0]) if names else None
        row = LinkPin(s.model, harnesses=names, kind=kind, state=PROBLEM_ROW, notes=words)
        return Section(s.model, s, (row,))
    if s.state == OPEN or not s.harnesses:
        why = "no harness builds it yet"
        if unread:  # one that cannot be read may build it (CHKH-10)
            why = f"no harness that can be read builds it yet ({', '.join(unread)} cannot be)"
        return Section(s.model, s, (LinkPin(s.model, state=OPEN, notes=(why,)),))
    checks = [c for c in p.line_checks if c.harness in s.harnesses]
    rows, built = _wired_rows(
        diagram, i, s.model, s.harnesses, pins, checks, kinds, p.lines, findings_of
    )
    rows += (
        _missing_rows(s.model, p.lines, checks, kinds) if s.state in (DONE, LINES_MISSING) else []
    )
    for h in s.harnesses:
        if h not in built and not any(h in r.harnesses for r in rows):
            rows.append(LinkPin(s.model, harnesses=(h,), kind=kinds.get(h), state=NO_WIRE_YET))
    return Section(s.model, s, tuple(rows))


def link_pins(
    diagram: Diagram,
    verification: Verification,
    views: Sequence[tuple[str, HarnessView]],
    iid: str,
    pins: Sequence[DevicePin] | None = None,
    unread: Sequence[str] = (),
) -> LinkPins:
    """The pins of the link `iid` of `diagram` that the harnesses `views` (file name, view)
    build, by the check `verification` of the same harnesses (`hds.block_verify.verify`).
    `pins`: `hds.interfaces.device_pins(views)` when the caller has them. `unread`: the harnesses
    of the folder that cannot be read (`W103.yml: why`), named in the summary (CHKH-10). Raises
    `ProjectError` for an id that the diagram does not hold."""
    planned = verification.planned_of(iid)
    if planned is None:
        known = ", ".join(i.id for i in diagram.interfaces) or "none"
        raise ProjectError(f"The block diagram has no link {iid!r} (the ids are exact): {known}.")
    if pins is None:
        pins = device_pins(views, ProjectNets(views))
    kinds = {name: view.meta.harness.kind for name, view in views}
    claims: dict[str, tuple[str, ...]] = {}
    for name, view in views:
        for tied in view.meta.harness.implements:
            claims[tied] = (*claims.get(tied, ()), name)
    by_name = dict(views)
    found: dict[str, dict[str, tuple[str, ...]]] = {}

    def findings_of(harness: str) -> Mapping[str, tuple[str, ...]]:
        if harness not in found and harness in by_name:
            per: dict[str, tuple[str, ...]] = {}
            for f in run_rules(by_name[harness], WIRE_RULES):
                per[f.target] = (*per.get(f.target, ()), f.rule_id)
            found[harness] = per
        return found.get(harness, {})

    ends = {planned.interface.from_block.casefold(), planned.interface.to_block.casefold()}
    near = tuple(
        f.message
        for f in verification.findings
        if f.code == "not-in-diagram" and f.target.casefold() in ends
    )
    names = tuple(u.split(":", 1)[0] for u in unread)
    sections = tuple(
        _section(diagram, planned, s, pins, kinds, claims, findings_of, near, names)
        for s in planned.states
    )
    lines = diagram.types.interface_lines(planned.interface.type)
    return LinkPins(planned.interface, tuple(lines), sections, tuple(unread))


@dataclass(frozen=True)
class LinkCheck:
    """What the pins of each link of a folder are read from: the readable harnesses, their
    check, their device pins and the harnesses that cannot be read. The Workbench makes it once
    per change of the harnesses and reads the rows of each link from it (CHKH-11: a second link
    checked the whole project again)."""

    views: tuple[tuple[str, HarnessView], ...]
    verification: Verification
    pins: tuple[DevicePin, ...]
    unread: tuple[str, ...] = ()

    @classmethod
    def of(
        cls,
        diagram: Diagram,
        folder: str | Path | None,
        error: str | None,
        views: Sequence[tuple[str, HarnessView]],
    ) -> LinkCheck:
        """The check of `views`; with `error` (a harness of `folder` cannot be read) the
        harnesses of the folder that can be read, and the others named (CHKH-10)."""
        unread: list[str] = []
        if error is not None and folder is not None:
            views, unread = readable_views(folder)
        pins = tuple(device_pins(views, ProjectNets(views)))
        return cls(tuple(views), verify(diagram, views), pins, tuple(unread))


def read_diagram(folder: str | Path, config: str | Path | None = None) -> Diagram:
    """The block diagram of `folder` (its `config/types.json`, or that of `config`). Raises
    `ProjectError` when it is missing, cannot be read or has errors (`blocks check` says
    which): the check of the harnesses needs a diagram without errors."""
    path = blocks_path(folder)
    if not path.is_file():
        name = Path(folder).resolve().name or str(folder)  # `.` names the folder (WALKWIN-07)
        raise ProjectError(f"{name} has no {FILE_NAME}: the links come from it.")
    types_dir = Path(config) if config is not None else Path(folder) / "config"
    try:
        diagram = load_blocks(path, project_types(types_dir))
    except (BlocksError, OSError) as exc:
        raise ProjectError(f"{FILE_NAME} cannot be read: {exc}") from exc
    if any(p.severity == "error" for p in diagram.check()):
        raise ProjectError(f"{FILE_NAME} has errors: fix them first (blocks check).")
    return diagram


def read_link_pins(folder: str | Path, iid: str, config: str | Path | None = None) -> LinkPins:
    """The pins of the link `iid` of the folder (reads only; raises `ProjectError` as
    `read_diagram` and `hds.connection_list.load_views`, and for an unknown id). A harness that
    cannot be read is left out and named in the summary (CHKH-10)."""
    diagram = read_diagram(folder, config)
    views, unread = readable_views(folder)
    if not views and not unread:
        views = load_views(folder)  # raises: no folder, or no .yml file in it
    return link_pins(diagram, verify(diagram, views), views, iid, unread=unread)


def link_id(diagram: Diagram, text: str) -> str | None:
    """The id of the link that `text` names: the id itself, else the one id that differs only
    in case (`if-5` for `IF-5`); None when no link or several fit."""
    ids = [i.id for i in diagram.interfaces]
    if text in ids:
        return text
    twins = [x for x in ids if x.casefold() == text.strip().casefold()]
    return twins[0] if len(twins) == 1 else None


def link_pins_file_name(iid: str, text: str = "", suffix: str = ".ods") -> str:
    """The file name that Export… suggests: `IF-5-pins.ods`, or with the filter of the window
    `IF-5-GND-pins.ods`, so that a filtered list is not taken for the whole table (CHKF-10)."""

    def part(s: str) -> str:
        return re.sub(r"[^\w.+-]+", "_", s.strip()).strip("_.")

    name, filt = part(iid) or "link", part(text)
    return f"{name}-{filt}-pins{suffix}" if filt else f"{name}-pins{suffix}"


def link_pins_title(pins: LinkPins, folder: str, shown: int, total: int, text: str = "") -> str:
    """The title line of the file: `Pins of IF-5 (PCDU ↔ CAMERA, 28 V power camera) (flatsat):
    all 3 rows`, or with the filter of the window `... : 1 of 3 rows, only those with "RTN" (the
    filter of the window)`, so that a filtered list is never taken for the whole table."""
    head = f"Pins of {pins.interface.title} ({folder}): "
    # a harness that cannot be read: its pins are missing from the file too (CHKH-10)
    names = ", ".join(u.split(":", 1)[0] for u in pins.unread)
    tail = f"; not counted, cannot be read: {names}" if names else ""
    if not text.strip():
        return head + f"all {total} row{'' if total == 1 else 's'}{tail}"
    return head + (
        f'{shown} of {total} rows, only those with "{text.strip()}" (the filter of the window)'
        f"{tail}"
    )


def link_pins_text(pins: LinkPins, rows: Sequence[LinkPin], delimiter: str = "\t") -> str:
    """The rows as TSV (or CSV with `delimiter=","`): the heading row first (`link_export_columns`;
    no title line, CHKF-10), then one line per row."""
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=delimiter, lineterminator="\n")
    w.writerow(link_export_columns(pins.interface))
    for r in rows:
        w.writerow(r.export_cells(pins.interface))
    return buf.getvalue()


def link_pins_ods(pins: LinkPins, rows: Sequence[LinkPin], title: str) -> bytes:
    """The `.ods` bytes: one sheet *Pins of IF-5*, the title line above its heading row. The
    same rows always give the same bytes."""
    from hds.ods import table_sheet, tables_ods, titled_sheet

    cells = [r.export_cells(pins.interface) for r in rows]
    name = f"Pins of {pins.interface.id}"[:31]
    sheet = table_sheet(title, name, link_export_columns(pins.interface), cells, EXPORT_WIDTHS)
    return tables_ods(title, (titled_sheet(sheet, title),))


def write_link_pins(pins: LinkPins, rows: Sequence[LinkPin], title: str, path: str | Path) -> Path:
    """Write the rows to `path` (`.ods`, `.csv` or `.tsv`; `title` goes above the heading row
    of the `.ods` only). Returns the path."""
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix not in EXPORT_SUFFIXES:
        raise ProjectError(f"{p.name}: the pins of a link are written to .ods, .csv or .tsv.")
    p.parent.mkdir(parents=True, exist_ok=True)
    if suffix == ".ods":
        atomic_write_bytes(p, link_pins_ods(pins, rows, title), backup=False)
    else:
        atomic_write(p, link_pins_text(pins, rows, "\t" if suffix == ".tsv" else ","), backup=False)
    return p


__all__ = [
    "EXPORT_COLUMNS",
    "WIRE_RULES",
    "link_export_columns",
    "EXPORT_SUFFIXES",
    "MISSING",
    "NO_LINE",
    "WIRED",
    "LinkCheck",
    "LinkPin",
    "LinkPins",
    "Section",
    "link_id",
    "link_pins",
    "link_pins_file_name",
    "link_pins_ods",
    "link_pins_text",
    "link_pins_title",
    "read_diagram",
    "read_link_pins",
    "write_link_pins",
]
