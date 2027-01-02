# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Find a signal in the whole project (roadmap R169).

At the bench and in reviews people ask "where does `+28V_OBC` go?" across every harness of the
project. Edit > Find works in the open harness only, and a signal is named in each harness on its
own, so one harness of a chain is easily missed. This module gives one row per wire of each
harness of a folder, with the names it is found by:

- `Signal`: the label of the wire, else the signals of the pins at its ends (the pin label, else
  the sidecar `function`, as the connection list reads them); a wire with neither takes the names
  of its net, so that every wire of a supply that is named at one pin only is found;
- `Harness` (the file name) and `Kind` (`harness.kind`), and `Wire` (`W1:3`, as Find selects it);
- `From` and `To`: each end of the wire, as the device and connector it mates (`PCDU J2 1`), the
  connector and pin of the harness (`X1:3`), or the splice or joint (`SP1`); an end on a matched
  inline connector is followed into the next harnesses as the connection list follows a far end
  (`OBC J5 3 via W202.yml`), so that every harness on the way is named; a pin that the far
  harness leads back into this harness is left to the rows of this harness.

`find_signal(rows, NAME)` keeps the rows with a name that matches NAME, case ignored, with `*` (any
text) and `?` (one character): `+28V*` finds `+28V_OBC` and `+28V_TRX`, so a signal named two ways
is found by one pattern. A wire without any name is never found (Edit > Find lists it in its
harness). The rows are a read-only view: no harness file or sidecar is written and nothing is
stored."""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Sequence
from dataclasses import dataclass
from fnmatch import fnmatchcase

from hds.adapter import ConnectorView, HarnessView
from hds.connection_list import ProjectNets, Reached, pin_signal
from hds.give_way import give_way
from hds.pin_rows import natural_key
from hds.verify_icd import End, Link, Net, Pin

COLUMNS = ("Signal", "Harness", "Kind", "Wire", "From", "To")


# slots: a project of 400 harnesses has tens of thousands of these, kept while it is open
# (V645-S-03)
@dataclass(frozen=True, slots=True)
class SignalRow:
    """One wire of a harness of the folder and the names it is found by."""

    signal: str  # the names shown: "+28V_OBC", or "CAN_H, CAN_L" for a wire with two names
    names: tuple[str, ...]  # every name the row is found by: its own and those of its net
    harness: str  # the file name
    kind: str | None  # the harness kind (None: no kind)
    wire: str  # "W1:3"
    start: str  # "PCDU J2 1", "X1:3", "SP1", "OBC J5 3 via W202.yml"
    end: str

    def harness_text(self) -> str:
        """`W101` or `W101 (FM)`: the harness without `.yml`, with its kind."""
        name = self.harness.removesuffix(".yml")
        return f"{name} ({self.kind})" if self.kind else name

    def text(self) -> str:
        """The row in one line: `+28V_OBC · W101 W1:1 · PCDU J2 1 → OBC J1 1`."""
        return f"{self.signal} · {self.harness_text()} {self.wire} · {self.start} → {self.end}"

    def cells(self) -> tuple[str, ...]:
        """The cells of the row (`COLUMNS`)."""
        return (self.signal, self.harness, self.kind or "", self.wire, self.start, self.end)

    def data(self) -> dict[str, object]:
        """The row for `--format json`."""
        return {
            "signal": self.signal,
            "names": list(self.names),
            "harness": self.harness,
            "kind": self.kind,
            "wire": self.wire,
            "from": self.start,
            "to": self.end,
        }

    def items(self) -> tuple[str, ...]:
        """The item to select when the harness is opened (`hds.gui.commands` ids)."""
        return (f"wire:{self.wire}",)


def _box(c: ConnectorView | None) -> str | None:
    """`PCDU J2` (the device and connector that `c` mates), `PCDU`, or None."""
    if c is None or c.meta.mates_device is None:
        return None
    m = c.meta
    return m.mates_device if m.mates_connector is None else f"{m.mates_device} {m.mates_connector}"


def _place(project: ProjectNets, harness: str, pin: Pin) -> str:
    box = _box(project.connector(harness, pin[0]))
    return f"{pin[0]}:{pin[1]}" if box is None else f"{box} {pin[1]}"


def _reached_text(project: ProjectNets, r: Reached) -> str:
    return f"{_place(project, r.harness, (r.connector, r.pin))} via {', '.join(r.via)}"


def _end_text(project: ProjectNets, harness: str, end: End | None, net: Net) -> str:
    """One end of a wire: the box pin it mates, the pins beyond a matched inline connector, the
    connector pin of the harness, or the splice or joint; "" for a loose end."""
    if end is None:
        return ""
    if end[1] is None:
        return end[0]  # a splice or a joint
    pin = (end[0], end[1])
    if _box(project.connector(harness, pin[0])) is None:
        seen = {(harness, p) for p in net.pins}
        reached = project.beyond(harness, pin, seen) or []
        # a pin that the far harness leads back into this one is a row of this harness itself
        reached = [r for r in reached if r.harness != harness] or reached
        if reached:
            return ", ".join(_reached_text(project, r) for r in reached)
    return _place(project, harness, pin)


def _own_names(project: ProjectNets, harness: str, k: Link) -> tuple[str, ...]:
    """The names of one wire: its label, else the signals of the pins at its ends."""
    if k.signals:
        return tuple(dict.fromkeys(s for s in k.signals if s))
    names: list[str] = []
    for end in (k.a, k.b):
        if end is None or end[1] is None:
            continue
        c = project.connector(harness, end[0])
        if c is not None and (name := pin_signal(c, end[1], ())):
            names.append(name)
    return tuple(dict.fromkeys(names))


def signal_rows(
    views: Sequence[tuple[str, HarnessView]], project: ProjectNets | None = None
) -> list[SignalRow]:
    """One row per wire of the harnesses `views` (file name, view), in the order of the signal,
    then of the harness and the wire. `project`: their nets when the caller has them already."""
    if project is None:
        project = ProjectNets(views)
    order = {name: n for n, (name, _) in enumerate(views)}
    out: list[SignalRow] = []
    for harness, view in views:
        kind = view.meta.harness.kind
        for net in project.nets(harness):
            give_way()  # a worker of the Workbench may let other work go first (V645-S-01)
            own = {id(k): _own_names(project, harness, k) for k in net.links}
            shared = tuple(dict.fromkeys(n for names in own.values() for n in names))
            for k in net.links:
                mine = own[id(k)]
                out.append(
                    SignalRow(
                        ", ".join(mine or shared),
                        tuple(dict.fromkeys((*mine, *shared))),
                        harness,
                        kind,
                        k.source,
                        _end_text(project, harness, k.a, net),
                        _end_text(project, harness, k.b, net),
                    )
                )
    out.sort(key=lambda r: (natural_key(r.signal), order[r.harness], natural_key(r.wire)))
    return out


def signal_matches(row: SignalRow, pattern: str) -> bool:
    """Whether a name of `row` matches `pattern`, case ignored; `*` is any text, `?` one
    character (no other pattern signs: `[` is a letter)."""
    want = pattern.strip().casefold().replace("[", "[[]")
    return bool(want) and any(fnmatchcase(n.casefold(), want) for n in row.names)


def find_signal(rows: Sequence[SignalRow], pattern: str) -> list[SignalRow]:
    """The rows with a name that matches `pattern` (`signal_matches`)."""
    return [r for r in rows if signal_matches(r, pattern)]


def signal_near(rows: Sequence[SignalRow], pattern: str) -> list[str]:
    """The signal names of `rows` that contain the text of `pattern` (case ignored, without its
    `*` and `?`), sorted: what `+28V` may have meant when no name is `+28V` whole."""
    want = pattern.replace("*", "").replace("?", "").strip().casefold()
    if not want:
        return []
    names = {n for r in rows for n in r.names if want in n.casefold()}
    return sorted(names, key=natural_key)


def signal_summary(pattern: str, rows: Sequence[SignalRow], near: Sequence[str] = ()) -> str:
    """`+28V*: 4 wires in 2 harnesses (W101, W102).`, or that no wire carries it, with the
    names `near` that contain the text (`signal_near`) and the pattern to try (CHKF-08)."""
    if not rows and near:
        shown = ", ".join(near[:4]) + (", …" if len(near) > 4 else "")
        n = len(near)
        return (
            f"{pattern}: no wire carries exactly this signal; {n} name{'' if n == 1 else 's'} "
            f"contain{'s' if n == 1 else ''} it ({shown}): try '{pattern.strip()}*' (case is "
            "ignored; * stands for any text, ? for one character)."
        )
    if not rows:
        return (
            f"{pattern}: no wire of the folder carries this signal (case is ignored; * stands "
            "for any text, ? for one character)."
        )
    harnesses = sorted({r.harness.removesuffix(".yml") for r in rows}, key=natural_key)
    n, h = len(rows), len(harnesses)
    return (
        f"{pattern}: {n} wire{'' if n == 1 else 's'} in {h} harness{'' if h == 1 else 'es'} "
        f"({', '.join(harnesses)})."
    )


def signal_text(rows: Sequence[SignalRow], delimiter: str = "\t") -> str:
    """The rows as TSV (or CSV with `delimiter=","`), with the heading row."""
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=delimiter, lineterminator="\n")
    w.writerow(COLUMNS)
    for r in rows:
        w.writerow(r.cells())
    return buf.getvalue()


def signal_json(pattern: str, rows: Sequence[SignalRow]) -> str:
    """The rows as JSON: the pattern and one object per wire."""
    data = {"signal": pattern, "wires": [r.data() for r in rows]}
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


__all__ = [
    "COLUMNS",
    "SignalRow",
    "find_signal",
    "signal_json",
    "signal_matches",
    "signal_rows",
    "signal_near",
    "signal_summary",
    "signal_text",
]
