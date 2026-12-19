# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The independent check of a harness plan (`.ods`) against the harness it was written from.

    problems = verify_plan(Path("bench_plan.ods"), load_harness("bench.yml"))   # [] = OK

It imports neither the writer (`hds.ods.odf`) nor the layout (`hds.ods.plan`): the words, the
columns and the rows of the plan are stated here a second time and worked out again from the view
(the WireViz harness, the sidecar and the config), wire by wire rather than pin by pin. It reads
the bytes of the file and checks:

1. the package: a zip with `mimetype` first and stored, the five entries in order, each stored with
   the date 1980-01-01, and a manifest that lists them;
2. the XML, parsed with `defusedxml` (a DOCTYPE or entity declaration is refused);
3. `table:calculation-settings` with regular expressions and wildcards off;
4. the sheets *Start here*, *Production*, *Pin matrix*, *Cut list*, *BOM*, *Pinout*, *Labels*,
   *Test*, *Workmanship* (only when a reviewed `config/workmanship.json` gives references: the
   processes of the harness worked out again connector by connector, a block per splice and joint
   with its location `to fill in` and the review list), *Requirements* (only when an item of the
   sidecar names a requirement ID, `reqs`: the harness, the ID, its title in
   `config/requirements.csv` and the item), *Review* and *Provenance* in that order, and every cell
   of each: the value, its kind (text or number) and `to fill in` wherever the view holds no value;
   nothing more and nothing less. The length note on
   *Production* and *Cut list*; every length in mm (a unit without mm as written, with its unit);
   the cut length from rear to rear on *Cut list* (the length less the depth of each face end,
   worked out here again with fractions); the strip length at each wire
   end; the lines of the contact parts and of the open ends under the WireViz BOM; the crimp tool
   of the contact part of each pin (from a reviewed `config/parts.json`); the labels in the label
   format of `config/plan.json` (by default the typed label, else MPN [HARNESS:DEVICE:DEVICE
   CONNECTOR]; the sidecar label, HARNESS:DEVICE:DEVICE CONNECTOR, the type or the MPN before
   it, or the team's pattern with `{no}` for the signals left open on purpose:
   `hds.ods.verify53.label_of`), also in
   the heading of a connector block, and the label of the harness (sidecar `harness.label`) in the
   first row of *Labels*. *Review* is worked out again from the rule report (`hds.drc.run_drc`),
   the `to fill in` cells of the other sheets and the sources; *Start here* from the open ends,
   the connectors that no family of `parts.json` rates (R104 TPL-28), the same cells and the
   counts of the rule report. The kind of the harness (sidecar
   `harness.kind`) is in the second row of *Labels*. The heading of a splice block gives the
   termination of the splice (the sidecar `termination` of its pin). When a connector has rows
   in the sidecar, *Pinout* has the last column *Pin row*: the row of each pin on the face, empty
   for a pin in no row. When a wire has
   an EMC class in the sidecar, *Production* has the last column *EMC class* (after *Done*), and
   *Labels* too (the class at each wire end). On *Provenance*, the versions of Harness Design
   Studio and WireViz, and the name and SHA-256 of each input file, hashed here again from the
   files (a config file of the folder of the harness kind in place of the base file, and
   `config/requirements.csv` when it exists), and the
   row *Config set* when there is a config folder. Then, read from the sheets themselves: each
   connector has its block, each pin its row, each wire a row at each connected end on
   *Production*, one row on *Cut list*, one row on *Pin matrix* (at its A end), a row at each end
   on *Labels*, each connector pin of a wire a test on *Test* (worked out again per net, through
   the splices), and the harness a row on *Labels*. The *Pin matrix* is worked out
   again from the wires: the far ends of each block, a row per wire at its A end, `B end:` and
   `not connected`. The colour name beside each colour code on *Production*, *Pin matrix* and
   *Cut list* is the WireViz name of the code (`wireviz.wv_colors`), and the background of its
   cell is the WireViz colour of the code;
5. the search boxes: on each searched column, every data cell carries the conditional format
   `AND(box<>"";ISNUMBER(SEARCH(box;cell)))` with its base cell;
6. the print set-up of each sheet: A4 landscape, the fixed scale worked out here from the column
   widths of the file (the largest whole percent, at most 100, at which they print one page wide),
   no fit to pages, the heading rows repeated on every page (rows 1 to 3, or 1 to 4 with the
   length note), the print range, and the page breaks: on *Production*, *Pin matrix* and
   *Pinout* a break before each connector block that does not fit on what is left of a page
   (worked out here from an estimate of the row heights), on the other sheets none;
7. each number cell shows its number as it stores it: the text of the cell is the stored value
   (`office:value`), so a program that reads the text sees the same number.

Not checked: the cell styles (other than the colour backgrounds) and how a program shows the
file."""

from __future__ import annotations

import hashlib
import io
import math
import re
import zipfile
import zlib
from collections import Counter, deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from fractions import Fraction
from itertools import groupby
from pathlib import Path
from typing import Any
from xml.etree.ElementTree import Element

from hds import __version__ as HDS_VERSION
from hds.adapter import CableView, ConnectorView, HarnessView, WireView, snapshot
from hds.colours import COLOUR_HEX, COLOUR_NAMES
from hds.config import (
    ConfigError,
    library_entry_candidates,
    library_folder,
    pairs_names,
)
from hds.drc import DrcReport, run_drc
from hds.ods.verify53 import Expect, front_expected, label_of
from hds.ods.verify53 import _lead as lead_words
from hds.ods.verify53 import _spliced as spliced_end
from hds.reqs import RequirementsError, load_requirements
from hds.vocabulary import Types
from wireviz import __version__ as WIREVIZ_VERSION
from wireviz.wv_bom import bom_list, generate_bom

try:  # defusedxml refuses entity expansion and DTDs
    from defusedxml import ElementTree as _SafeET
except ImportError:  # pragma: no cover - defusedxml is a dependency of hds
    _SafeET = None

# ---- the words of the plan, stated here a second time -------------------------------------------

MIMETYPE = "application/vnd.oasis.opendocument.spreadsheet"
ENTRIES = ("mimetype", "META-INF/manifest.xml", "meta.xml", "styles.xml", "content.xml")
ZIP_DATE = (1980, 1, 1, 0, 0, 0)
TO_FILL = "to fill in"
SHEETS = (
    "Start here", "Production", "Pin matrix", "Cut list", "BOM", "Budget", "Pinout", "Labels",
    "Test", "Review", "Provenance",
)  # fmt: skip
OPEN_SHEETS = ("Production", "Cut list", "BOM", "Budget", "Pinout", "Labels", "Test")
BREAK_SHEETS = ("Production", "Pin matrix", "Pinout", "Workmanship")
COLOUR_SHEETS = ("Production", "Pin matrix", "Cut list")  # with the column Colour name
SEP = " · "
SEARCH = "Search:"
OPEN = "open end"
PAGE_MM = 276  # the printable width of A4 landscape, as the plan states it
PAGE_HEIGHT_MM = 175  # the printable height of A4 landscape, less the page header
LINE_MM = Fraction("4.52")  # one line of 10 pt
CHAR_MM = Fraction("1.9")  # one character of 10 pt
PAD_MM = Fraction(2)
TITLE_PT = 14
A4_LANDSCAPE = ("297mm", "210mm", "landscape")
MAX_MESSAGES = 50
MAX_REPEAT = 100_000
LENGTH = "Length [mm] (end to end)"
NOTE = (
    "Lengths are in mm. Length: the cable length of WireViz in mm, between the points of Length "
    "to (rear: the rear of the connector; face: its mating face); a length in a unit other than "
    "mm, cm or m is shown as written, with its unit."
)
CUT = "Cut length [mm] (rear to rear)"
CUT_NOTE = f"{NOTE} {CUT}: the length less the depth (depth_mm) of each end measured to the face."
MM = {"mm": 1, "cm": 10, "m": 1000}
NOT_CONNECTED = "not connected"
# the config files of a plan
PLAN_INPUTS = ("derating", "emc", "segregation", "parts", "plan", "colours", "workmanship")
# The headings of the `to fill in` cells that manufacture needs (counted first on Start here).
FOR_MAKING = {
    "Wire part", "Colour", "Gauge", LENGTH, "Length to (here)", "Length to (far end)",
    "Length to (A)", "Length to (B)", CUT, "Strip (here) [mm]", "Strip A [mm]",
    "Strip B [mm]", "Label", "Shield end (here)", "Shield end (far end)", "Qty", "P/N",
    "Termination", "Contact part", "Crimp tool", "Location",
    # the 5.3 layout
    "Part No.", "Color", "Cable / Type", "Length [mm] rear to rear",
    "Wires of the type per cable (1 in a bundle)", "Total length [mm] rear to rear",
    "Total length [mm]", "Pigtail lead",
}  # fmt: skip

HEADS = {
    "Start here": ("Open item", "Count", "Where"),
    "Production": (
        "Pin", "Signal", "Wire", "Goes to", "Wire part", "Colour", "Colour name", "Gauge",
        LENGTH, "Length to (here)", "Length to (far end)", "Label", "Shield end (here)",
        "Shield end (far end)", "Strip (here) [mm]", "Done",
    ),
    "Pin matrix": ("Pin", "Pin label", "Wire", "Colour", "Colour name", "Gauge", LENGTH),
    "Cut list": (
        "Wire", "Cable", "Colour", "Colour name", "Gauge", LENGTH, "Length to (A)",
        "Length to (B)", CUT, "Strip A [mm]", "Strip B [mm]", "From (A)", "To (B)", "Label",
    ),
    "Pinout": (
        "Pin", "Signal", "Direction", "Level", "Current [A]", "Role", "Termination",
        "Contact part", "Crimp tool", "Function", "Wires",
    ),
    "Labels": ("Item", "Kind", "End", "At", "Label"),
    "Budget": (
        "Line", "Item", "Part", "Count", "Length [mm]", "Mass per piece [g]",
        "Mass per metre [g/m]", "Mass [g]", "Note",
    ),
    "Test": (
        "Test", "Net", "Wires", "From", "To", "Signal", "Expected", "Result", "Checked by",
    ),
    "Requirements": ("Harness", "Requirement", "Title", "Item"),
    "Workmanship": ("Item", "Process or check", "Reference", "Location", "Done"),
    "Review": ("Kind", "Item", "Rule", "Requirement", "Text"),
    "Provenance": ("Item", "Value", "SHA-256"),
}  # fmt: skip
SEARCHED = {
    "Start here": (),
    "Production": ("Signal", "Wire", "Goes to", "Label"),
    "Pin matrix": ("Pin label", "Wire"),
    "Cut list": ("Cable", "From (A)", "To (B)", "Label"),
    "BOM": ("Description", "Designators"),
    "Budget": ("Item", "Part"),
    "Pinout": ("Signal", "Function", "Wires"),
    "Labels": ("At", "Label"),
    "Test": ("Wires", "From", "To", "Signal"),
    "Requirements": ("Requirement", "Title", "Item"),
    "Workmanship": ("Process or check", "Reference"),
    "Review": ("Item", "Rule", "Text"),
    "Provenance": ("Value",),
}
WORK_NOTE = (
    "The processes of this harness, each with the reference that the bench follows "
    "(config/workmanship.json); then a block for each splice and joint, and the review list "
    "of the splices and joints once for all of them, to tick in Done by hand. WireViz holds no "
    "place along the harness: fill in the location of each splice and joint."
)
WORK_BAND = "Processes of the harness and their references"
WORK_CHECKS = "Review list of each splice and joint: {names}"
WORK_TERMINATION = "connector termination"  # the connectors with a wired pin without termination
# the processes besides the pin terminations, in the order of the sheet
WORK_PROCESSES = (
    "splice", "joint", "shield", "sleeving", "stripping", "harness_identification",
    "connector_mating", "test",
)  # fmt: skip
BOM_PART_COLUMNS = ("P/N", "Manufacturer", "MPN", "Supplier", "SPN")
BUDGET_NOTE = (
    "Lengths are in mm, masses in g, from WireViz (lengths), the sidecar (part_id, contact_part) "
    "and config/parts.json (mass_g, mass_g_per_m); each cable counts all its wires and its "
    "shield over its length. Not counted: the jacket of a cable, sleeving, ties, labels, potting "
    "and anything else that is not a part of the sidecar."
)

Value = str | int | float
Rows = list[tuple[Value, ...]]

_NS = {
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
    "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
    "style": "urn:oasis:names:tc:opendocument:xmlns:style:1.0",
    "fo": "urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0",
    "manifest": "urn:oasis:names:tc:opendocument:xmlns:manifest:1.0",
}


def _q(prefix: str, name: str) -> str:
    return f"{{{_NS[prefix]}}}{name}"


class _Unreadable(ValueError):
    pass


# ---- what the plan must hold, worked out from the view ------------------------------------------


def _nat(text: str) -> tuple[tuple[tuple[int, int, str], ...], str]:
    """The natural order, stated here a second time: decimal digits as a number before text at
    the same place, text without case, the text itself between equal keys."""
    return tuple(
        (0, int(s), "") if d else (1, 0, s.casefold())
        for d, s in ((d, "".join(g)) for d, g in groupby(text, key=str.isdecimal))
    ), text


def _wire_order(w: WireView) -> tuple[object, ...]:
    return (_nat(w.cable), w.wire == "s", _nat(w.wire))


def _given(v: object) -> Value:
    if v is None or v == "":
        return TO_FILL
    if isinstance(v, int | float) and not isinstance(v, bool):
        return v
    return str(v)


def _num_text(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else repr(v)


def _col(c: int) -> str:
    name = ""
    c += 1
    while c:
        c, rest = divmod(c - 1, 26)
        name = chr(65 + rest) + name
    return name


def _plugs(view: HarnessView) -> list[ConnectorView]:
    """The connectors that are not splices, in natural order."""
    return sorted((c for c in view.connectors() if not c.is_splice), key=lambda c: _nat(c.id))


def _parts(view: HarnessView) -> dict[str, dict[str, Any]]:
    """The parts of `config/parts.json`, only when the file exists and is not a placeholder."""
    f = view.config.file("parts")
    if not f.present or f.placeholder:
        return {}
    raw = f.data.get("parts")
    return (
        {str(k): v for k, v in raw.items() if isinstance(v, dict)} if isinstance(raw, dict) else {}
    )


def _mates(device: str | None, harness: str | None) -> str:
    """As `hds.ods.plan.mates_text`, written again so that the check does not trust the plan."""
    if device:
        return device
    return f"harness {harness}" if harness else TO_FILL


def _heading(view: HarnessView, cid: str, pinout: bool) -> str:
    c = view.connector(cid)
    assert c is not None
    m = c.meta
    words = [
        cid,
        "splice" if c.is_splice else "connector",
        "type: " + (" ".join(filter(None, (c.type, c.subtype))) or TO_FILL),
        "part: " + (m.part_id or TO_FILL),
    ]
    if c.is_splice:
        first = c.pin_meta.get(c.pins[0]) if c.pins else None
        words.append("termination: " + ((first.termination if first else None) or TO_FILL))
    if not c.is_splice:
        words += [
            f"mates: {_mates(m.mates_device, m.mates_harness)} / {m.mates_connector or TO_FILL}",
            "length to: " + (m.length_to or TO_FILL),
        ]
        if label_of(view, c):
            words.append("label: " + label_of(view, c))
    if pinout:
        words += [
            "manufacturer: " + (m.manufacturer or TO_FILL),
            f"ICD: {m.icd_doc or TO_FILL} version {m.icd_version or TO_FILL}",
            "depth [mm]: " + (TO_FILL if m.depth_mm is None else _num_text(m.depth_mm)),
            "max mating cycles: "
            + (TO_FILL if m.max_mating_cycles is None else str(m.max_mating_cycles)),
        ]
    return SEP.join(words)


def _ends(view: HarnessView) -> dict[tuple[str, str], list[tuple[WireView, str]]]:
    """(connector, pin) -> the wire ends there, end "a" (from) or "b" (to)."""
    out: dict[tuple[str, str], list[tuple[WireView, str]]] = {}
    for w in view.wires():
        if w.from_connector is not None and w.from_pin is not None:
            out.setdefault((w.from_connector, w.from_pin), []).append((w, "a"))
        if w.to_connector is not None and w.to_pin is not None:
            out.setdefault((w.to_connector, w.to_pin), []).append((w, "b"))
    for ends in out.values():
        ends.sort(key=lambda e: (_wire_order(e[0]), e[1]))
    return out


def _shield(view: HarnessView, w: WireView, end: str, shielded: frozenset[str]) -> Value:
    if w.cable not in shielded:
        return "no shield"
    s = view.meta.wire(w.cable, "s")
    if end == "a":
        kind, pin = w.meta.shield_end_a or s.shield_end_a, w.meta.shield_pin_a or s.shield_pin_a
    else:
        kind, pin = w.meta.shield_end_b or s.shield_end_b, w.meta.shield_pin_b or s.shield_pin_b
    if not kind:
        return TO_FILL
    return kind + (f" (pin {pin})" if pin else "")


def _colour_words(code: str | None) -> str:
    """The name of a WireViz colour code, worked out here again: each colour of two letters in
    the words of `wireviz.wv_colors`, joined with "/"; a code it does not know as it is."""
    code = (code or "").strip()
    pieces = [code[i : i + 2] for i in range(0, len(code), 2)]
    if code.startswith("#") or len(code) % 2 or any(x not in COLOUR_NAMES for x in pieces):
        return code
    return "/".join(COLOUR_NAMES[x] for x in pieces)


def _colour_fill(code: str | None) -> str:
    """The background that the colour name cell of `code` must have ("" for none)."""
    code = (code or "").strip()
    if code.startswith("#"):
        first = code.split(":")[0].lower()
        return first if re.fullmatch(r"#[0-9a-f]{6}", first) else ""
    return str(COLOUR_HEX.get(code[:2], "")).lower()


def _gauge(w: WireView) -> Value:
    if w.is_shield or not w.gauge:
        return TO_FILL
    return w.gauge + (f" {w.gauge_unit}" if w.gauge_unit else "")


def _mm_of(length: Fraction, unit: str | None) -> Value:
    """A length in `unit` as the plan shows it: a number of mm, or for a unit without mm the
    text of the length and its unit."""
    if unit not in MM:
        return f"{_num_text(float(length))} {unit or TO_FILL}"
    mm = length * MM[str(unit)]
    return int(mm) if mm.denominator == 1 else float(mm)


def _length(w: WireView) -> Value:
    if not w.length > 0:
        return TO_FILL
    return _mm_of(Fraction(repr(round(w.length, 9))), w.length_unit)


def _measured_to(view: HarnessView, cid: str | None) -> Value:
    c = view.connector(cid) if cid else None
    return OPEN if c is None else _given(c.meta.length_to)


def _at(cid: str | None, pin: str | None) -> str:
    return OPEN if cid is None else f"{cid}.{pin}"


def _wire_label(w: WireView) -> Value:
    return _given(w.meta.label or w.label)


def _end_row(
    view: HarnessView,
    cid: str,
    pin: str,
    w: WireView,
    end: str,
    shielded: frozenset[str],
    emc: bool,
    leads: bool = False,
) -> tuple[Value, ...]:
    if end == "a":
        far, far_pin, strip = w.to_connector, w.to_pin, w.meta.strip_a_mm
    else:
        far, far_pin, strip = w.from_connector, w.from_pin, w.meta.strip_b_mm
    far_view = view.connector(far) if far else None
    goes = OPEN
    if far is not None:
        goes = f"{far}.{far_pin}" + (" (splice)" if far_view and far_view.is_splice else "")
    return (
        pin,
        _given(view.signal_of(cid, pin) or view.signal_of(far, far_pin)),
        f"{w.cable}:{w.wire}",
        goes,
        _given(w.meta.part_id),
        _given(w.colour),
        _colour_words(w.colour),
        *((_lead_here(view, cid, pin),) if leads else ()),
        _gauge(w),
        _length(w),
        _measured_to(view, cid),
        _measured_to(view, far),
        _wire_label(w),
        _shield(view, w, end, shielded),
        _shield(view, w, {"a": "b", "b": "a"}[end], shielded),
        _given(strip),
        *(("", _given(w.meta.emc_class)) if emc else ()),  # Done is empty, then the class
    )


def _leads(view: HarnessView) -> bool:
    """Whether a connector has spliced pigtail leads: Production and Cut list then have the
    column Pigtail lead after Colour name (HF6-01)."""
    return any(spliced_end(c) for c in view.connectors())


def _lead_here(view: HarnessView, cid: str, pin: str) -> Value:
    """The Pigtail lead cell of a Production row: the lead in words at a spliced end, `to fill
    in` when the code gives none, empty at any other end."""
    c = view.connector(cid)
    if c is None or not spliced_end(c):
        return ""
    return lead_words(view, c, pin) or TO_FILL


def _leads_of(view: HarnessView, w: WireView) -> str:
    """The Pigtail lead cell of a Cut list row: `J1.2: Brown (BN)` for each spliced end."""
    out = []
    for cid, pin in ((w.from_connector, w.from_pin), (w.to_connector, w.to_pin)):
        c = view.connector(cid) if cid is not None else None
        if c is not None and pin is not None and spliced_end(c):
            out.append(f"{cid}.{pin}: {lead_words(view, c, pin) or TO_FILL}")
    return "; ".join(out)


def _with_lead(head: tuple[str, ...], view: HarnessView) -> tuple[str, ...]:
    if not _leads(view):
        return head
    at = head.index("Colour name") + 1
    return (*head[:at], "Pigtail lead", *head[at:])


def _emc(view: HarnessView) -> bool:
    """Whether a wire has an EMC class in the sidecar (then Production has the last column)."""
    return any(w.meta.emc_class for w in view.wires())


def _production(view: HarnessView) -> Rows:
    ends = _ends(view)
    shielded = frozenset(c.id for c in view.cables() if c.shield)
    emc = _emc(view)
    leads = _leads(view)
    rows: Rows = []
    order = sorted(view.connectors(), key=lambda c: (c.is_splice, _nat(c.id)))
    for c in order:
        rows.append((_heading(view, c.id, False),))
        run: list[str] = []
        for p in [*c.pins, None]:  # None closes the last run
            here = ends.get((c.id, p), []) if p is not None else []
            signal = c.signals.get(p, "") if p is not None else ""
            if p is not None and not here and not signal:
                run.append(p)
                continue
            if run:
                pins = run[0] if len(run) == 1 else f"{run[0]} to {run[-1]}"
                rows.append((pins, "", NOT_CONNECTED))
                run = []
            if p is None:
                break
            if not here:
                rows.append((p, signal, NOT_CONNECTED))
            rows += [_end_row(view, c.id, p, w, end, shielded, emc, leads) for w, end in here]
    return rows


def _pin_matrix(view: HarnessView) -> tuple[tuple[str, ...], Rows]:
    """The headings and rows of Pin matrix, worked out wire by wire: a block for each connector
    that is the A end of a wire (Production order), its far connectors (natural order, an open
    end last) over their pairs of columns, then each pin in natural order: a row for each wire
    that starts there, `not connected` for a pin with no wire, `B end: <wires>` for a pin where
    wires only end."""
    starts: dict[str, dict[str, list[WireView]]] = {}
    arrive: dict[tuple[str, str], list[str]] = {}
    for w in sorted(view.wires(), key=_wire_order):
        if w.from_connector is not None and w.from_pin is not None:
            starts.setdefault(w.from_connector, {}).setdefault(w.from_pin, []).append(w)
        if w.to_connector is not None and w.to_pin is not None:
            arrive.setdefault((w.to_connector, w.to_pin), []).append(f"{w.cable}:{w.wire}")
    rows: Rows = []
    widest = 0
    base = len(HEADS["Pin matrix"])
    for c in sorted(view.connectors(), key=lambda x: (x.is_splice, _nat(x.id))):
        if c.id not in starts:
            continue
        far = {w.to_connector for ws in starts[c.id].values() for w in ws}
        order = sorted((f for f in far if f is not None), key=_nat) + (
            [None] if None in far else []
        )
        widest = max(widest, len(order))
        names = [OPEN if f is None else f for f in order]
        typ = " ".join(filter(None, (c.type, c.subtype))) or TO_FILL
        kind = "splice" if c.is_splice else "connector"
        rows.append((SEP.join((c.id, kind, f"type: {typ}", f"far ends: {', '.join(names)}")),))
        rows.append(
            ("",) * base + tuple(x for n in names for x in (f"{n}: pin", f"{n}: pin label"))
        )
        for p in sorted(c.pins, key=_nat):
            label = c.signals.get(p, "")
            mine = starts[c.id].get(p, [])
            if not mine:
                came = arrive.get((c.id, p))
                rows.append((p, label, "B end: " + ", ".join(came) if came else NOT_CONNECTED))
            for w in mine:
                pair: tuple[Value, ...] = (OPEN, "")
                if w.to_connector is not None:
                    pair = (str(w.to_pin), view.signal_of(w.to_connector, w.to_pin) or "")
                gap = ("",) * (2 * order.index(w.to_connector))
                rows.append(
                    (
                        p,
                        label,
                        f"{w.cable}:{w.wire}",
                        _given(w.colour),
                        _colour_words(w.colour),
                        _gauge(w),
                        _length(w),
                        *gap,
                        *pair,
                    )
                )
    head = HEADS["Pin matrix"]
    for n in range(1, widest + 1):
        head += (f"Far end {n}: pin", f"Far end {n}: pin label")
    return head, rows


def _off(view: HarnessView, cid: str | None) -> Fraction | None:
    """What one end takes off the length, in mm: nothing at an open or a rear end, the depth at
    a face end; None when that is not known."""
    c = view.connector(cid) if cid else None
    if c is None or c.meta.length_to == "rear":
        return Fraction(0)
    if c.meta.length_to == "face" and c.meta.depth_mm is not None:
        return Fraction(repr(c.meta.depth_mm))
    return None


def _cut(view: HarnessView, w: WireView) -> Value:
    """The length from rear to rear in mm, worked out with fractions."""
    a, b = _off(view, w.from_connector), _off(view, w.to_connector)
    if not w.length > 0 or a is None or b is None:
        return TO_FILL
    rest = Fraction(repr(round(w.length, 9)))
    if a + b:
        if w.length_unit not in MM:
            return TO_FILL
        rest -= (a + b) / MM[str(w.length_unit)]
    if rest <= 0:
        return "not longer than the depths"
    return _mm_of(rest, w.length_unit)


def _cut_list(view: HarnessView) -> Rows:
    leads = _leads(view)
    return [
        (
            f"{w.cable}:{w.wire}",
            w.cable,
            _given(w.colour),
            _colour_words(w.colour),
            *((_leads_of(view, w),) if leads else ()),
            _gauge(w),
            _length(w),
            _measured_to(view, w.from_connector),
            _measured_to(view, w.to_connector),
            _cut(view, w),
            _given(w.meta.strip_a_mm),
            _given(w.meta.strip_b_mm),
            _at(w.from_connector, w.from_pin),
            _at(w.to_connector, w.to_pin),
            _wire_label(w),
        )
        for w in sorted(view.wires(), key=_wire_order)
    ]


def _open_ends(view: HarnessView) -> list[str]:
    out = []
    for w in sorted(view.wires(), key=_wire_order):
        for end, cid in (("A", w.from_connector), ("B", w.to_connector)):
            if cid is None:
                out.append(f"{w.cable}:{w.wire} end {end}")
    return out


def _unwired(view: HarnessView) -> list[tuple[str, str]]:
    """The connectors, then the cables, of the YAML that no connection set names (neither as
    themselves nor as the template `T` of `T.X1`), each as (kind, name) in natural order."""
    sep = view.harness.options.template_separator
    names: set[str] = set()
    todo: list[object] = [view.yaml_data.get("connections")]
    while todo:
        x = todo.pop()
        if isinstance(x, list):
            todo += x
        elif isinstance(x, dict | str):
            for n in [x] if isinstance(x, str) else map(str, x):
                names |= {n, n.split(sep, 1)[0]}
    out = []
    for section, kind, made in (
        ("connectors", "connector", view.harness.connectors),
        ("cables", "cable", view.harness.cables),
    ):
        raw = view.yaml_data.get(section)
        declared = [str(k) for k in raw] if isinstance(raw, dict) else []
        out += [(kind, n) for n in sorted(declared, key=_nat) if n not in made and n not in names]
    return out


def _no_family(view: HarnessView) -> list[str]:
    """The connectors (no splice, no joint) with a pigtail code, or a WireViz type or subtype
    that holds the letters and digits of a family name before its `(`, that no pattern of any
    family of `parts.json` matches by contact part, mpn, type or part ID (R104 TPL-28), each as
    `J1 (MPN, pigtail CODE)` or `J1 (MPN, type TYPE)` in the order of the harness."""
    fams = view.config.file("parts").data.get("families")
    if not isinstance(fams, dict) or not fams:
        return []

    def bare(t: str) -> str:
        return "".join(ch for ch in t if ch.isalnum()).casefold()

    out = []
    for c in view.connectors():
        if c.is_splice or c.is_joint:
            continue
        mpn = getattr(view.harness.connectors.get(c.id), "mpn", None)
        mpn = mpn.strip() if isinstance(mpn, str) and mpn.strip() else None
        names = [mpn, c.type, c.meta.part_id, *(c.pin(p).contact_part for p in c.pins)]
        texts = [n.strip().casefold() for n in names if isinstance(n, str) and n.strip()]
        pats = [str(x).casefold() for r in fams.values() for x in r.get("match", [])]
        if any(fnmatchcase(t, x) for t in texts for x in pats):
            continue
        typed = " ".join(t.strip() for t in (c.type, c.subtype) if t and t.strip())
        stems = [bare(str(f).split("(")[0]) for f in fams]
        code = (c.meta.pigtail or "").strip()
        if not code and not any(st and st in bare(typed) for st in stems):
            continue
        part = mpn or (c.meta.part_id or "").strip() or "no MPN"
        out.append(f"{c.id} ({part}, {f'pigtail {code}' if code else f'type {typed}'})")
    return out


def _contacts(view: HarnessView) -> list[tuple[str, list[str]]]:
    found: dict[str, list[str]] = {}
    for c in sorted(view.connectors(), key=lambda x: _nat(x.id)):
        for p in c.pins:
            if c.pin(p).contact_part:
                found.setdefault(str(c.pin(p).contact_part), []).append(f"{c.id}.{p}")
    return sorted(found.items(), key=lambda kv: _nat(kv[0]))


def _bom(view: HarnessView) -> tuple[tuple[str, ...], Rows]:
    entries = generate_bom(view.harness)
    table = bom_list(entries)
    head = tuple(str(h) for h in table[0])
    rows: Rows = []
    for entry, texts in zip(entries, table[1:], strict=True):
        row: list[Value] = []
        for h, text in zip(head, texts, strict=True):
            if h == "Id":
                row.append(int(entry["id"]))
            elif h == "Qty":
                row.append(entry["qty"] if entry["qty"] > 0 else TO_FILL)
            elif h in BOM_PART_COLUMNS:
                row.append(text or TO_FILL)
            else:
                row.append(str(text))
        rows.append(tuple(row))

    def line(what: str, where: list[str]) -> tuple[Value, ...]:
        cells: dict[str, Value] = {
            "Description": what,
            "Qty": len(where),
            "Designators": ", ".join(where),
        }
        return tuple(cells.get(h, "") for h in head)

    contacts = _contacts(view)
    if contacts:
        rows.append(("Contact parts of the sidecar (contact_part); not in the WireViz BOM",))
        rows += [line(f"Contact part {part}", pins) for part, pins in contacts]
    loose = _open_ends(view)
    if loose:
        rows.append(("Open ends (a wire end on no connector); not in the WireViz BOM",))
        rows.append(line("Open end", loose))
    unwired = _unwired(view)
    if unwired:
        rows.append(
            (
                "Connectors and cables of the .yml without a wire (in no connection set); not in "
                "the WireViz BOM",
            )
        )
        for kind, what in (("connector", "Connector"), ("cable", "Cable")):
            names = [n for k, n in unwired if k == kind]
            if names:
                rows.append(line(f"{what} without a wire", names))
    return head, rows


# ---- Budget (worked out again with fractions: wire by wire, piece by piece) ----------------------


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def _frac_value(f: Fraction | None) -> Value:
    if f is None:
        return TO_FILL
    return int(f) if f.denominator == 1 else float(f)


def _cable_length(c: CableView) -> Fraction | None:
    unit = (c.length_unit or "").strip()
    if not c.length > 0 or unit not in MM:
        return None
    return Fraction(repr(round(c.length, 9))) * MM[unit]


def _budget_lengths(cables: list[CableView]) -> Rows:
    """The length per gauge (natural order, a cable without a gauge last) and per cable."""
    if not cables:
        return []
    gauges: dict[str, list[CableView]] = {}
    for c in cables:
        g = (f"{c.gauge} {c.gauge_unit}" if c.gauge_unit else c.gauge) if c.gauge else ""
        gauges.setdefault(g, []).append(c)

    def order(g: str) -> tuple[str, int, float, object]:  # by unit, then by number
        c = gauges[g][0]
        try:
            n = float(c.gauge or "")
        except ValueError:
            n = float("nan")
        plain = n == n and abs(n) != float("inf")
        return ((c.gauge_unit or "").casefold(), 0 if plain else 1, n if plain else 0, _nat(g))

    rows: Rows = [("Length per gauge",)]
    for g in sorted((k for k in gauges if k), key=order) + ([""] if "" in gauges else []):
        wires = sum(c.wirecount for c in gauges[g])
        lost = sum(c.wirecount for c in gauges[g] if _cable_length(c) is None)
        total = sum((_cable_length(c) or Fraction(0)) * c.wirecount for c in gauges[g])
        note = f"{_plural(lost, 'wire')} without a length in mm" if lost else ""
        rows.append(("gauge", g or TO_FILL, "", wires, TO_FILL if lost else
                     _frac_value(Fraction(total)), "", "", "", note))  # fmt: skip
    rows.append(("Length per cable",))
    for c in cables:
        rows.append(("cable", c.id, "", c.wirecount, _frac_value(_cable_length(c)),
                     "", "", "", ""))  # fmt: skip
    return rows


def _mass_of(view: HarnessView) -> Callable[[str | None, str, str], tuple[Fraction | None, str]]:
    """(part, key, what) -> (the mass `key` of the part in a reviewed parts.json, "") or (None,
    why not)."""
    f = view.config.file("parts")
    parts = _parts(view)
    problem = (
        "config/parts.json does not exist"
        if not f.present
        else f"{f.label} is a placeholder (not reviewed by a person yet)"
        if f.placeholder
        else ""
    )

    def mass(part: str | None, key: str, what: str) -> tuple[Fraction | None, str]:
        if not part:
            return None, f"no part_id of the {what} in the sidecar"
        if problem:
            return None, problem
        if part not in parts:
            return None, f"{part} is not in config/parts.json"
        v = parts[part].get(key)
        if isinstance(v, bool) or not isinstance(v, int | float) or not v >= 0:
            return None, f"config/parts.json gives no {key} for {part}"
        return Fraction(repr(v)) if isinstance(v, float) else Fraction(v), ""

    return mass


def _budget(view: HarnessView) -> Rows:
    """The rows of Budget: the length per gauge and per cable, then a mass line per connector
    (not a solder joint), contact part, cable and wire part, and shield, and the total."""
    cables = sorted(view.cables(), key=lambda c: _nat(c.id))
    mass = _mass_of(view)
    rows = [*_budget_lengths(cables), ("Mass",)]
    got: list[Fraction | None] = []

    def piece(kind: str, item: str, part: str | None, n: int) -> None:
        each, note = mass(part, "mass_g", kind)
        got.append(None if each is None else each * n)
        rows.append((kind, item, part or TO_FILL, n, "", _frac_value(each), "",
                     _frac_value(got[-1]), note))  # fmt: skip

    def run(kind: str, item: str, part: str | None, n: int, c: CableView) -> None:
        per_m, note = mass(part, "mass_g_per_m", kind)
        one = _cable_length(c)
        length = None if one is None else one * n
        if per_m is not None and length is None:
            note = (
                f"the cable {c.id} has no length"
                if not c.length > 0
                else f"the length unit of {c.id} ({c.length_unit or 'none'}) is not mm, cm or m"
            )
        got.append(None if per_m is None or length is None else per_m * length / 1000)
        rows.append((kind, item, part or TO_FILL, n, _frac_value(length), "",
                     _frac_value(per_m), _frac_value(got[-1]), note))  # fmt: skip

    plugs = sorted(view.connectors(), key=lambda c: _nat(c.id))
    for plug in plugs:
        if not plug.is_joint:
            piece("connector", plug.id, plug.meta.part_id, 1)
    contacts: dict[str, list[str]] = {}
    for plug in plugs:
        for p in plug.pins:
            if plug.pin(p).contact_part:
                contacts.setdefault(str(plug.pin(p).contact_part), []).append(plug.id)
    for part in sorted(contacts, key=_nat):
        piece("contact", ", ".join(dict.fromkeys(contacts[part])), part, len(contacts[part]))
    for c in cables:
        own: dict[str, int] = {}
        for n in range(1, c.wirecount + 1):
            pid = view.meta.wire(c.id, str(n)).part_id or ""
            own[pid] = own.get(pid, 0) + 1
        for pid in sorted((k for k in own if k), key=_nat) + ([""] if "" in own else []):
            run("wire", c.id, pid or None, own[pid], c)
        if c.shield:
            run("shield", f"{c.id}:s", view.meta.wire(c.id, "s").part_id, 1, c)
    lacking = got.count(None)
    total = sum((g for g in got if g is not None), Fraction(0))
    end = f"incomplete: {_plural(lacking, 'line')} without a mass" if lacking else "complete"
    rows.append(("total", "", "", "", "", "", "", _frac_value(total), end))
    return rows


def _faced(view: HarnessView) -> bool:
    """Whether a connector that is not a splice has rows in the sidecar."""
    return any(not c.is_splice and c.meta.rows is not None for c in view.connectors())


def _face_row(rows: tuple[tuple[str, ...], ...], pin: str) -> Value:
    """The row of `pin` (from 1), read here again from the rows; "" for a pin in no row."""
    return next((n for n, row in enumerate(rows, start=1) if pin in row), "")


def _crimp(
    parts: dict[str, dict[str, Any]], termination: str | None, part: str | None, types: Types
) -> Value:
    if types.crimped(termination) is False:  # solder, or crimped: false in config/types.json
        return ""
    tool = (parts.get(part) or {}).get("crimp_tool") if part else None
    return tool if isinstance(tool, str) and tool else TO_FILL


def _pinout(view: HarnessView) -> Rows:
    ends = _ends(view)
    faced = _faced(view)
    parts = _parts(view)
    rows: Rows = []
    for c in _plugs(view):
        face = c.meta.rows.rows if c.meta.rows is not None else ()
        rows.append((_heading(view, c.id, True),))
        for p in c.pins:
            m = c.pin(p)
            ids = list(dict.fromkeys(f"{w.cable}:{w.wire}" for w, _ in ends.get((c.id, p), [])))
            data: tuple[Value, ...] = (
                _given(c.signals.get(p)),
                _given(m.direction),
                _given(m.level),
                _given(m.current_a),
                _given(m.role),
                _given(m.termination),
                _given(m.contact_part),
                _crimp(parts, m.termination, m.contact_part, view.config.types),
                _given(m.function),
            )
            if not ids:  # a pin without a wire asks for nothing
                data = tuple("" if v == TO_FILL else v for v in data)
            rows.append(
                (
                    p,
                    *data,
                    ", ".join(ids) if ids else NOT_CONNECTED,
                    *((_face_row(face, p),) if faced else ()),
                )
            )
    return rows


def _labels(view: HarnessView) -> Rows:
    emc = _emc(view)
    kind = view.meta.harness.kind
    rows: Rows = [
        (view.name, "harness", "", "", _given(view.meta.harness.label)),
        (
            view.name,
            "harness kind",
            "",
            "",
            f"{kind} ({view.config.types.kind_name(kind) or kind})" if kind else TO_FILL,
        ),
    ]
    rows += [(c.id, "connector", "", "", _given(label_of(view, c))) for c in _plugs(view)]
    for w in sorted(view.wires(), key=_wire_order):
        wid, text = f"{w.cable}:{w.wire}", _wire_label(w)
        cls = (_given(w.meta.emc_class),) if emc else ()  # no class cell on the other rows
        rows.append((wid, "wire", "A", _at(w.from_connector, w.from_pin), text, *cls))
        rows.append((wid, "wire", "B", _at(w.to_connector, w.to_pin), text, *cls))
    return rows


_Node = tuple[str, str | None]  # a connector pin; (splice, None) for all the pins of a splice
_Net = tuple[list[_Node], list[str], list[str], bool]  # pins, splices, wires, has an open end


def _test_nets(
    wires: list[WireView], splice: set[str]
) -> tuple[list[_Net], dict[str, tuple[_Node | None, _Node | None]], dict[_Node, list[str]]]:
    """The nets of the Test sheet in their order, the two end nodes of each wire, and the wires
    at each node."""

    def node(cid: str | None, pin: str | None) -> _Node | None:
        return None if cid is None else (cid, None if cid in splice else pin)

    ends = {
        f"{w.cable}:{w.wire}": (node(w.from_connector, w.from_pin), node(w.to_connector, w.to_pin))
        for w in wires
    }
    order = [f"{w.cable}:{w.wire}" for w in wires]
    place = {wid: n for n, wid in enumerate(order)}
    at_node: dict[_Node, list[str]] = {}
    for wid in order:
        for e in ends[wid]:
            if e is not None:
                at_node.setdefault(e, []).append(wid)
    seen: set[str] = set()
    groups: list[_Net] = []
    for wid in order:
        if wid in seen:
            continue
        group: list[str] = []
        nodes: set[_Node] = set()
        todo = [wid]
        seen.add(wid)
        while todo:
            x = todo.pop()
            group.append(x)
            for e in ends[x]:
                if e is None or e in nodes:
                    continue
                nodes.add(e)
                for y in at_node[e]:
                    if y not in seen:
                        seen.add(y)
                        todo.append(y)
        group.sort(key=place.__getitem__)
        pins = sorted(
            (e for e in nodes if e[1] is not None), key=lambda e: (_nat(e[0]), _nat(str(e[1])))
        )
        spl = sorted((e[0] for e in nodes if e[1] is None), key=_nat)
        loose = any(e is None for x in group for e in ends[x])
        groups.append((pins, spl, group, loose))
    groups.sort(key=lambda g: (not g[0], (_nat(g[0][0][0]), _nat(str(g[0][0][1]))) if g[0] else ()))
    return groups, ends, at_node


def _test_way(
    ends: dict[str, tuple[_Node | None, _Node | None]],
    at_node: dict[_Node, list[str]],
    start: _Node,
    goal: _Node,
) -> str:
    """The wires from `start` to `goal` on the first way a walk in breadth finds."""
    back: dict[_Node, tuple[_Node, str]] = {}
    queue, reached = deque([start]), {start}
    while queue and goal not in reached:
        here = queue.popleft()
        for x in at_node.get(here, []):
            a, b = ends[x]
            for p, q in ((a, b), (b, a)):
                if p == here and q is not None and q not in reached:
                    reached.add(q)
                    back[q] = (here, x)
                    queue.append(q)
    steps: list[str] = []
    at = goal
    while at in back:
        at, x = back[at]
        steps.insert(0, x)
    return ", ".join(steps)


def _test(view: HarnessView) -> Rows:
    """The Test sheet, worked out here again: the nets by a walk over the wires (all the pins of
    a splice are one node), a continuity row from the first connector pin of a net to each other
    one with the wires of the first way a walk in breadth finds, a row without a test for a net
    with one pin or none, and an isolation row per net with a pin when there are two nets."""
    splice = {c.id for c in view.connectors() if c.is_splice}
    wires = sorted(view.wires(), key=_wire_order)
    by_wid = {f"{w.cable}:{w.wire}": w for w in wires}
    groups, ends, at_node = _test_nets(wires, splice)

    def sig(*pins: _Node) -> str:
        for c, p in pins:
            if view.signal_of(c, p):
                return str(view.signal_of(c, p))
        return ""

    rows: Rows = []
    for k, (pins, spl, group, loose) in enumerate(groups, 1):
        net = f"N{k}"
        if len(pins) > 1:
            for goal in pins[1:]:
                rows.append((net, _test_way(ends, at_node, pins[0], goal), _at(*pins[0]),
                             _at(*goal), sig(pins[0], goal), "continuity"))  # fmt: skip
            for w in (by_wid[x] for x in group):
                for cid, pin, other in ((w.from_connector, w.from_pin, w.to_connector),
                                        (w.to_connector, w.to_pin, w.from_connector)):  # fmt: skip
                    if other is None and cid is not None:
                        rows.append((net, f"{w.cable}:{w.wire}", _at(cid, pin), OPEN,
                                     sig((cid, pin)), "no continuity test (open end)"))  # fmt: skip
        elif pins:
            far = OPEN if loose else ", ".join(f"{s} (splice)" for s in spl)
            why = "no continuity test (" + ("open end)" if loose else "one pin)")
            rows.append((net, ", ".join(group), _at(*pins[0]), far, sig(pins[0]), why))
        else:
            w = by_wid[group[0]]
            rows.append((net, ", ".join(group), _at(w.from_connector, w.from_pin),
                         _at(w.to_connector, w.to_pin), "",
                         "no continuity test (no connector pin)"))  # fmt: skip
    if len(groups) > 1:
        for k, (pins, _spl, _group, _loose) in enumerate(groups, 1):
            if pins:
                rows.append((f"N{k}", "", _at(*pins[0]), "every other net", sig(*pins),
                             "isolation"))  # fmt: skip
    return [(n, *row) for n, row in enumerate(rows, 1)]


def _sources(view: HarnessView) -> Rows:
    rows: Rows = []
    for c in _plugs(view):
        m = c.meta
        rows.append(
            (
                "source",
                c.id,
                "",
                "",
                f"ICD: {m.icd_doc or TO_FILL} version {m.icd_version or TO_FILL}, "
                f"link: {m.icd_link or TO_FILL}",
            )
        )
    named = {c.meta.part_id for c in view.connectors()} | {w.meta.part_id for w in view.wires()}
    named |= {part for part, _ in _contacts(view)}
    parts = _parts(view)
    for pid in sorted(filter(None, named), key=_nat):
        if pid in parts:
            link = parts[pid].get("link")
            text = "part link: " + (link if isinstance(link, str) and link else TO_FILL)
        else:
            text = "part: not in a reviewed config/parts.json"
        rows.append(("source", pid, "", "", text))
    return rows


def _review(view: HarnessView, report: DrcReport, open_cells: list[tuple[str, str, str]]) -> Rows:
    rows: Rows = [
        (f.severity, f.target, f.rule_id, f.requirement, f.message) for f in report.findings
    ]
    rows += [
        ("waived", f.target, f.rule_id, f.requirement, f"{f.message} Waived because: "
         f"{f.waiver_reason}")
        for f in report.waived
    ]  # fmt: skip
    rows += [
        ("waiver without effect", w.waiver.target, w.waiver.rule_id, "",
         f"{w.why} (reason given: {w.waiver.reason})")
        for w in report.ignored_waivers
    ]  # fmt: skip
    rows += [("not checked", "", n.rule_id, n.requirement, n.reason) for n in report.not_checked]
    rows += [("value to fill in", f"{s} {cell}", "", "", h) for s, cell, h in open_cells]
    return rows + _sources(view)


def _start(
    view: HarnessView,
    report: DrcReport,
    open_cells: list[tuple[str, str, str]],
    front: tuple[str, ...] = (),
    work: bool = False,
) -> Rows:
    loose = _open_ends(view)
    sheets = (*front, *OPEN_SHEETS, *(("Workmanship",) if work else ()))

    def counted(cells: list[tuple[str, str, str]]) -> tuple[int, str]:
        per = [(s, [x[0] for x in cells].count(s)) for s in sheets]
        return len(cells), ", ".join(f"{s} {n}" for s, n in per if n)

    unwired = _unwired(view)
    rows: Rows = [("Ends not decided", len(loose), ", ".join(loose))]
    places = [f.target for f in report.findings if f.rule_id == "plan-ends"]
    if places:
        rows.append((
            "Near and far ends not clear", len(places),
            f"{', '.join(places)}: set Plan side (near or far) of their connectors; see the sheet "
            "Review",
        ))  # fmt: skip
    rows.append(("Parts without a wire", len(unwired), ", ".join(f"{n} ({k})" for k, n in unwired)))
    gaps = _no_family(view)
    if gaps:
        rows.append((
            "Connectors no family rates", len(gaps),
            f"{', '.join(gaps)}: add their MPN patterns to a family of config/parts.json (Config "
            "window: Add MPNs to families; or config --add-family-pattern)",
        ))  # fmt: skip
    rows += [
        ("Values to fill in for manufacture",
         *counted([x for x in open_cells if x[2] in FOR_MAKING])),
        ("Other values to fill in", *counted([x for x in open_cells if x[2] not in FOR_MAKING])),
    ]  # fmt: skip
    for what, n in (
        ("Open errors", sum(f.severity == "error" for f in report.findings)),
        ("Open warnings", sum(f.severity == "warning" for f in report.findings)),
        ("Waived warnings", len(report.waived)),
        ("Waivers without effect", len(report.ignored_waivers)),
        ("Not checked", len(report.not_checked)),
    ):
        rows.append((what, n, "see the sheet Review" if n else ""))
    if report.not_checked:
        by: Counter[str] = Counter()
        for x in report.not_checked:
            file = re.search(r"config/[\w./-]+?\.(?:json|csv)", x.reason)
            by[file.group(0) if file else "sidecar data" if "sidecar" in x.reason else "other"] += 1
        keys = sorted((k for k in by if k.startswith("config/")), key=_nat)
        keys += [k for k in ("sidecar data", "other") if k in by]
        text = "; ".join(f"{k}: {by[k]}" for k in keys)
        rows[-1] = ("Not checked", len(report.not_checked), f"{text}; see the sheet Review")
    return rows


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _name(path: Path, folder: Path | None) -> str:
    """The name of an input: relative to the harness folder, else its file name."""
    if folder is not None:
        try:
            return path.resolve().relative_to(folder.resolve()).as_posix()
        except ValueError:
            pass
    return path.name


def _library_rows(view: HarnessView, folder: Path | None) -> Rows:
    """The library files that the rule library-drift reads (roadmap R12): for each entry that a
    connector names, the entry files that can hold it (as the rule finds them) and their
    sidecars; sorted by file name. None without a library folder that exists."""
    names = {c.library for c in view.meta.connectors.values() if c.library}
    try:
        library = library_folder(view.config.directory) if names else None
    except ConfigError:
        library = None
    if library is None or not library.is_dir():
        return []
    files: set[Path] = set()
    for name in names:
        for path in library_entry_candidates(library, name):
            files.add(path)
            side = path.with_name(f"{path.stem}.meta.yaml")
            if side.is_file():
                files.add(side)
    ordered = sorted(files, key=lambda p: (p.name.casefold(), p.name))
    return [("Library file", _name(p, folder), _sha256(p)) for p in ordered]


def _requirements(view: HarnessView) -> Rows:
    """The sheet *Requirements*: each requirement ID of the sidecar (`reqs`) of the harness, of
    each connector, then of each wire, as the sidecar orders them (natural order of the keys),
    with its title in `config/requirements.csv`. Empty when no item names one: then the sheet is
    not there."""
    m = view.meta
    items: list[tuple[str, tuple[str, ...] | None]] = [("harness", m.harness.reqs)]
    items += [(f"connector {c}", m.connectors[c].reqs) for c in sorted(m.connectors, key=_nat)]
    for cable in sorted(m.wires, key=_nat):
        items += [
            (f"wire {cable}:{w}", m.wires[cable][w].reqs) for w in sorted(m.wires[cable], key=_nat)
        ]
    try:
        known = load_requirements(view.config.directory)
    except RequirementsError:
        known = None
    harness = view.path.name if view.path is not None else view.name
    rows: Rows = []
    for item, reqs in items:
        for rid in reqs or ():
            if known is None:
                title = ""
            elif rid in known:
                title = known.title(rid)
            else:
                title = "not in config/requirements.csv"
            rows.append((harness, rid, title, item))
    return rows


def _work_file(view: HarnessView) -> tuple[dict[str, str], list[str]] | None:
    """The references and the splice review list of `config/workmanship.json` when a person
    reviewed it and it gives references; else None (no sheet *Workmanship*)."""
    f = view.config.files.get("workmanship")
    if f is None or not f.present or f.placeholder:
        return None
    refs = f.data.get("references")
    if not isinstance(refs, dict) or not refs:
        return None
    checks = f.data.get("splice_checks")
    return {str(k): str(v) for k, v in refs.items()}, [str(c) for c in checks or []]


def _work_limit(view: HarnessView) -> int | None:
    """`max_wires_per_joint` of the reviewed `config/workmanship.json`, else None."""
    f = view.config.files.get("workmanship")
    value = f.data.get("max_wires_per_joint") if f is not None and f.present else None
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _work_terminations(plugs: list[ConnectorView], known: list[str]) -> list[tuple[str, str]]:
    """Each termination of a connector pin (not of a splice or joint) and its connectors."""
    used: dict[str, list[str]] = {}
    for c in plugs:
        if c.is_splice:
            continue
        for p in c.pins:
            term = c.pin_meta.get(p)
            name = term.termination if term is not None else None
            if name:
                at = used.setdefault(name, [])
                if c.id not in at:
                    at.append(c.id)
    names = [t for t in known if t in used]
    names += sorted((t for t in used if t not in known), key=_nat)
    return [(t, ", ".join(used[t])) for t in names]


def _work_bare(view: HarnessView, plugs: list[ConnectorView]) -> list[str]:
    """The connectors (not splices or joints) with a wired pin that has no termination."""
    ends = {(w.from_connector, w.from_pin) for w in view.wires() if w.from_pin is not None}
    ends |= {(w.to_connector, w.to_pin) for w in view.wires() if w.to_pin is not None}
    return [
        c.id
        for c in plugs
        if not c.is_splice
        and any(
            (c.id, p) in ends and not getattr(c.pin_meta.get(p), "termination", None)
            for p in c.pins
        )
    ]


def _work_processes(view: HarnessView, refs: dict[str, str]) -> list[tuple[str, str]]:
    """The processes of the harness and the item of each, connector by connector and cable by
    cable: the pin terminations, then the processes that the tool knows, then the team's own."""
    plugs = sorted(view.connectors(), key=lambda c: _nat(c.id))
    known = [t.key for t in view.config.types.terminations]
    found = _work_terminations(plugs, known)
    bare = _work_bare(view, plugs)
    if bare:
        found.append((WORK_TERMINATION, ", ".join(bare)))
    splices = [c.id for c in plugs if c.is_splice and not c.is_joint]
    joints = [c.id for c in plugs if c.is_joint]
    pigtails = [c.id for c in plugs if not c.is_splice and spliced_end(c)]
    nodes = [c for c in plugs if c.is_splice]
    shields = sorted((c.id for c in view.cables() if c.shield), key=_nat)
    for process, items in (
        ("splice", splices),
        ("joint", joints),
        ("pigtail_splice", pigtails),
        ("shield", shields),
        ("sleeving", [c.id for c in nodes]),
    ):
        if items:
            found.append((process, ", ".join(items)))
    if any(w.from_connector or w.to_connector for w in view.wires()):
        found.append(("stripping", "harness"))
    mating = ", ".join(c.id for c in plugs if not c.is_splice) or "harness"
    found += [("harness_identification", "harness"), ("connector_mating", mating)]
    found.append(("test", "harness"))
    seen = {p for p, _ in found} | set(known) | set(WORK_PROCESSES)
    seen |= {WORK_TERMINATION, "pigtail_splice"}
    return found + [(p, "harness") for p in refs if p not in seen]


def _workmanship(view: HarnessView) -> Rows:
    """The sheet *Workmanship*, worked out again: the processes of the harness, then a block per
    splice and joint. Empty without references."""
    got = _work_file(view)
    if got is None:
        return []
    refs, checks = got
    rows: Rows = [(WORK_BAND,)]
    for p, item in _work_processes(view, refs):
        ref = TO_FILL if p == WORK_TERMINATION else refs.get(p) or TO_FILL
        if p == "pigtail_splice":  # the reference of splice when none of its own; place open
            rows.append((item, p, refs.get(p) or refs.get("splice") or TO_FILL, TO_FILL, ""))
            continue
        rows.append((item, p, ref, "", ""))
    wires = view.wires()
    limit = _work_limit(view)
    found = sorted((c for c in view.connectors() if c.is_splice), key=lambda c: _nat(c.id))
    for c in found:
        kind = "joint" if c.is_joint else "splice"
        first = c.pin_meta.get(c.pins[0]) if c.pins else None
        term = (first.termination if first is not None else None) or TO_FILL
        n = sum((w.from_connector == c.id) + (w.to_connector == c.id) for w in wires)
        count = (
            f"wires: {n} (joint-wire-count not checked: no max_wires_per_joint)"
            if limit is None
            else f"wires: {n} (max_wires_per_joint {limit})"
        )
        rows.append((SEP.join((c.id, kind, f"termination: {term}", count)),))
        rows.append((c.id, kind, refs.get(kind) or TO_FILL, TO_FILL, ""))
    if found and checks:
        names = ", ".join(c.id for c in found)
        rows.append((WORK_CHECKS.format(names=names),))
        rows += [(names, text, "", "", "") for text in checks]
    return rows


def _sheets(view: HarnessView) -> tuple[str, ...]:
    """The work sheets of the plan of `view` in order: *Workmanship* after *Test* only when a
    reviewed `config/workmanship.json` gives references, *Requirements* before *Review* only
    when an item names a requirement ID."""
    out: tuple[str, ...] = SHEETS
    if _workmanship(view):
        at = out.index("Test") + 1
        out = (*out[:at], "Workmanship", *out[at:])
    if not _requirements(view):
        return out
    at = out.index("Review")
    return (*out[:at], "Requirements", *out[at:])


def _provenance(view: HarnessView) -> Rows:
    rows: Rows = [
        ("Made by", f"Harness Design Studio {HDS_VERSION}", ""),
        ("WireViz", f"WireViz {WIREVIZ_VERSION}", ""),
    ]
    folder = view.path.parent if view.path is not None else None
    if view.path is not None:
        rows.append(("Harness file", _name(view.path, folder), _sha256(view.path)))
    if view.meta_path is not None and view.meta_path.is_file():
        rows.append(("Sidecar", _name(view.meta_path, folder), _sha256(view.meta_path)))
    directory = view.config.directory
    kind = view.config.kind
    own: list[str] = []
    for name in PLAN_INPUTS:
        f = view.config.files.get(name)
        path = None
        if directory is not None:
            path = directory / f"{name}.json"
            if kind and f is not None and f.kind == kind:  # the file of the kind folder
                path = directory / "kinds" / kind / f"{name}.json"
                own.append(f"kinds/{kind}/{name}.json")
        if f is None or not f.present or path is None or not path.is_file():
            continue
        flag = " (placeholder)" if f.placeholder else ""
        rows.append(("Config file", _name(path, folder) + flag, _sha256(path)))
    naming = view.config.files.get("naming")  # read by the rules only for how names pair
    if directory is not None and naming is not None and pairs_names(naming):
        path = naming.path or directory / "naming.json"
        if path.is_file():
            flag = " (placeholder)" if naming.placeholder else ""
            rows.append(("Config file", _name(path, folder) + flag, _sha256(path)))
    known = directory / "requirements.csv" if directory is not None else None
    if known is not None and known.is_file():  # the known requirement IDs (rule req-unknown)
        rows.append(("Config file", _name(known, folder), _sha256(known)))
    rows += _library_rows(view, folder)
    if directory is not None:
        if not kind:
            text = "the base files (no harness kind)"
        elif not own:
            text = f"harness kind {kind}: no file in kinds/{kind}/, the base files"
        else:
            text = f"harness kind {kind}: {', '.join(own)} replace the base files"
        rows.append(("Config set", text, ""))
    return rows


@dataclass
class _Want:
    head: tuple[str, ...]
    rows: Rows
    note: str = ""
    searched: tuple[str, ...] = ()

    @property
    def first(self) -> int:
        """The 0-based row of the first data row: after the title, the note, the search boxes
        and the column headings."""
        return 4 if self.note else 3

    @property
    def heading(self) -> tuple[int, int]:
        return (0, self.first - 1)

    def grid(self, sheet: str, title: str) -> dict[tuple[int, int], Value]:
        out: dict[tuple[int, int], Value] = {(0, 0): f"{title}{SEP}{sheet}"}
        if self.note:
            out[1, 0] = self.note
        if any(name in self.head for name in self.searched):
            out[self.first - 2, 0] = SEARCH
        for c, h in enumerate(self.head):
            out[self.first - 1, c] = h
        for r, row in enumerate(self.rows, start=self.first):
            for c, v in enumerate(row):
                if v != "":
                    out[r, c] = v
        return out

    @property
    def last_row(self) -> int:
        """The 1-based number of the last row of the print range and the search formats."""
        return max(self.first + len(self.rows), self.first + 1)


def _open_cells(sheet: str, want: _Want) -> list[tuple[str, str, str]]:
    return [
        (sheet, f"{_col(c)}{r + 1}", want.head[c])
        for r, row in enumerate(want.rows, start=want.first)
        for c, v in enumerate(row)
        if v == TO_FILL
    ]


def _expected(view: HarnessView, front: list[Expect] | None = None) -> dict[str, _Want]:
    bom_head, bom_rows = _bom(view)
    pin_row = ("Pin row",) if _faced(view) else ()
    matrix_head, matrix_rows = _pin_matrix(view)
    out = {
        "Production": _Want(
            _with_lead(HEADS["Production"] + (("EMC class",) if _emc(view) else ()), view),
            _production(view),
            NOTE,
        ),
        "Pin matrix": _Want(matrix_head, matrix_rows, NOTE),
        "Cut list": _Want(_with_lead(HEADS["Cut list"], view), _cut_list(view), CUT_NOTE),
        "BOM": _Want(bom_head, bom_rows),
        "Budget": _Want(HEADS["Budget"], _budget(view), BUDGET_NOTE),
        "Pinout": _Want(HEADS["Pinout"] + pin_row, _pinout(view)),
        "Labels": _Want(HEADS["Labels"] + (("EMC class",) if _emc(view) else ()), _labels(view)),
        "Test": _Want(HEADS["Test"], _test(view)),
    }
    front = front or []
    open_cells = [cell for f in front for cell in f.open_cells()]
    work = _workmanship(view)
    if work:
        out["Workmanship"] = _Want(HEADS["Workmanship"], work, WORK_NOTE)
    counted = (*OPEN_SHEETS, *(("Workmanship",) if work else ()))
    open_cells += [cell for s in counted for cell in _open_cells(s, out[s])]
    report = run_drc(view)
    names = tuple(f.name for f in front)
    out["Start here"] = _Want(
        HEADS["Start here"], _start(view, report, open_cells, names, bool(work))
    )
    out["Review"] = _Want(HEADS["Review"], _review(view, report, open_cells))
    out["Provenance"] = _Want(HEADS["Provenance"], _provenance(view))
    reqs = _requirements(view)
    if reqs:
        out["Requirements"] = _Want(HEADS["Requirements"], reqs)
    for name, want in out.items():
        want.searched = SEARCHED[name]
    return out


def _heights(want: _Want, mm: list[float]) -> list[Fraction]:
    """The estimated height (mm at 100 %) of each row: one line, the title in proportion to its
    font, a column heading as many lines as its text takes in its column."""
    width = [Fraction(str(w)) for w in mm]
    heights = [LINE_MM * TITLE_PT / 10] + [LINE_MM] * (want.first - 1)
    for row in want.rows:  # a text of several lines takes a line each
        heights.append(LINE_MM * max(str(v).count("\n") + 1 for v in row))
    for c, h in enumerate(want.head):
        room = max(width[c] - PAD_MM, Fraction(1)) if c < len(width) else Fraction(1)
        lines = max(1, math.ceil(len(h) * CHAR_MM / room))
        heights[want.first - 1] = max(heights[want.first - 1], LINE_MM * lines)
    return heights


def _breaks(want: _Want, mm: list[float], scale: int) -> list[int]:
    """The 0-based rows before which a page starts: the first row of a connector block that does
    not fit on what is left of the page (unless the page is empty)."""
    heights = _heights(want, mm)
    starts = [r for r, row in enumerate(want.rows, start=want.first) if len(row) == 1]
    ends = [*starts[1:], len(heights)] if starts else []  # no block without a wire
    block = {s: sum(heights[s:e], Fraction(0)) for s, e in zip(starts, ends, strict=True)}
    page = Fraction(PAGE_HEIGHT_MM * 100, scale) - sum(heights[: want.first])
    out: list[int] = []
    filled = Fraction(0)
    for r in range(want.first, len(heights)):
        if r in block and filled > 0 and filled + block[r] > page:
            out.append(r)
            filled = Fraction(0)
        if filled > 0 and filled + heights[r] > page:
            filled = Fraction(0)
        filled += heights[r]
    return out


# ---- reading the file -----------------------------------------------------------------------


def _parse(name: str, data: bytes) -> Element:
    if _SafeET is not None:
        try:
            root: Element = _SafeET.fromstring(data, forbid_dtd=True)
        except Exception as exc:  # defusedxml raises its own errors and ParseError
            raise _Unreadable(f"{name} cannot be read as safe XML ({type(exc).__name__})") from exc
        return root
    low = data.lower()  # pragma: no cover - the fallback without defusedxml
    if b"<!doctype" in low or b"<!entity" in low:  # pragma: no cover
        raise _Unreadable(f"{name} holds a DOCTYPE or entity declaration")
    from xml.etree import ElementTree  # pragma: no cover

    return ElementTree.fromstring(data)  # pragma: no cover  # noqa: S314


def _package(data: bytes) -> tuple[list[str], dict[str, bytes]]:
    problems: list[str] = []
    entries: dict[str, bytes] = {}
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            infos = z.infolist()
            names = [i.filename for i in infos]
            if names[:1] != ["mimetype"]:
                problems.append("package: mimetype is not the first entry")
            if names != list(ENTRIES):
                problems.append(f"package: the entries are {', '.join(names) or 'none'}")
            for i in infos:
                if i.compress_type != zipfile.ZIP_STORED and i.filename == "mimetype":
                    problems.append("package: mimetype is compressed; it must be stored")
                if i.date_time != ZIP_DATE:
                    problems.append(f"package: {i.filename} is dated {i.date_time}, not 1980-01-01")
            for name in dict.fromkeys(names):
                if name in ENTRIES:
                    entries[name] = z.read(name)
    except (zipfile.BadZipFile, zlib.error, OSError, EOFError, KeyError, ValueError) as exc:
        return [*problems, f"package: not a readable zip ({type(exc).__name__})"], entries
    if entries.get("mimetype", MIMETYPE.encode()) != MIMETYPE.encode():
        problems.append(f"package: the mimetype is not {MIMETYPE}")
    return problems, entries


def _manifest(root: Element) -> list[str]:
    listed = {
        e.get(_q("manifest", "full-path"), "") for e in root.iter(_q("manifest", "file-entry"))
    }
    want = {"/", *ENTRIES[2:]}
    if listed != want:
        return [f"manifest: lists {sorted(listed)}, not {sorted(want)}"]
    return []


@dataclass
class _Got:
    kind: str  # "float", "string" or ""
    value: str | float
    shown: str = ""  # the text of the cell (what a reader that ignores the value sees)
    stored: str = ""  # a number: `office:value` as the file holds it


@dataclass
class _Table:
    name: str
    cells: dict[tuple[int, int], _Got] = field(default_factory=dict)
    maps: dict[tuple[int, int], tuple[tuple[str, str], ...]] = field(default_factory=dict)
    widths: list[str | None] = field(default_factory=list)  # the style name of each column
    heading: tuple[int, int] | None = None
    print_range: str = ""
    style: str = ""
    breaks: list[int] = field(default_factory=list)  # rows with a page break before them
    fills: dict[tuple[int, int], str] = field(default_factory=dict)  # cell -> background
    formulas: dict[tuple[int, int], str] = field(default_factory=dict)  # without "of:="


def _count(e: Element, attr: str) -> int:
    n = int(e.get(_q("table", attr), "1"))
    if not 1 <= n <= MAX_REPEAT:
        raise _Unreadable(f"a {attr} of {n} is not a count a plan has")
    return n


def _text(p: Element) -> str:
    out = [p.text or ""]
    for child in p:
        if child.tag == _q("text", "s"):
            out.append(" " * int(child.get(_q("text", "c"), "1")))
        elif child.tag == _q("text", "tab"):
            out.append("\t")
        elif child.tag == _q("text", "line-break"):
            out.append("\n")
        else:
            out.append(_text(child))
        out.append(child.tail or "")
    return "".join(out)


def _cell_maps(content: Element) -> dict[str, tuple[tuple[str, str], ...]]:
    out = {}
    for st in content.iter(_q("style", "style")):
        maps = []
        for m in st.findall(_q("style", "map")):
            cond = m.get(_q("style", "condition"), "")
            if cond.startswith("is-true-formula(") and cond.endswith(")"):
                cond = cond[len("is-true-formula(") : -1]
            maps.append((cond, m.get(_q("style", "base-cell-address"), "")))
        if maps:
            out[st.get(_q("style", "name"), "")] = tuple(maps)
    return out


def _cell_fills(content: Element) -> dict[str, str]:
    """Cell style name -> its background colour (`fo:background-color`), for the styles that
    have one."""
    out = {}
    for st in content.iter(_q("style", "style")):
        props = st.find(_q("style", "table-cell-properties"))
        colour = props.get(_q("fo", "background-color"), "") if props is not None else ""
        if st.get(_q("style", "family")) == "table-cell" and colour:
            out[st.get(_q("style", "name"), "")] = colour.lower()
    return out


def _break_styles(content: Element) -> set[str]:
    """The row styles that start a printed page (`fo:break-before="page"`)."""
    out = set()
    for st in content.iter(_q("style", "style")):
        props = st.find(_q("style", "table-row-properties"))
        if st.get(_q("style", "family")) == "table-row" and props is not None:
            if props.get(_q("fo", "break-before")) == "page":
                out.add(st.get(_q("style", "name"), ""))
    return out


def _tables(content: Element) -> list[_Table]:
    maps = _cell_maps(content)
    fills = _cell_fills(content)
    page_rows = _break_styles(content)
    out = []
    for table in content.iter(_q("table", "table")):
        t = _Table(
            table.get(_q("table", "name"), ""),
            print_range=table.get(_q("table", "print-ranges"), ""),
            style=table.get(_q("table", "style-name"), ""),
        )
        for col in table.iter(_q("table", "table-column")):
            t.widths += [col.get(_q("table", "style-name"))] * _count(
                col, "number-columns-repeated"
            )
        r = 0
        for child in table:
            group = child.tag == _q("table", "table-header-rows")
            if not group and child.tag != _q("table", "table-row"):
                continue
            first = r
            for row in child.iter(_q("table", "table-row")) if group else [child]:
                n_rows = _count(row, "number-rows-repeated")
                if row.get(_q("table", "style-name"), "") in page_rows:
                    t.breaks.append(r)
                c = 0
                for cell in row:
                    n = _count(cell, "number-columns-repeated")
                    kind = cell.get(_q("office", "value-type"), "")
                    shown = "\n".join(_text(p) for p in cell.findall(_q("text", "p")))
                    value: str | float = shown
                    stored = ""
                    if kind == "float":
                        stored = cell.get(_q("office", "value"), "")
                        value = float(stored or "nan")
                    formula = cell.get(_q("table", "formula"), "")
                    style_name = cell.get(_q("table", "style-name"), "")
                    style = maps.get(style_name, ())
                    fill = fills.get(style_name, "")
                    for rr in range(r, r + n_rows):
                        for cc in range(c, c + n):
                            if kind or shown:
                                t.cells[rr, cc] = _Got(kind, value, shown, stored)
                            if style:
                                t.maps[rr, cc] = style
                            if fill:
                                t.fills[rr, cc] = fill
                            if formula:
                                t.formulas[rr, cc] = formula.removeprefix("of:=")
                    c += n
                r += n_rows
            if group and r > first:
                t.heading = (first, r - 1)
        out.append(t)
    return out


def _quoted(sheet: str) -> str:
    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", sheet):
        return sheet
    return "'" + sheet.replace("'", "''") + "'"


# ---- the checks -------------------------------------------------------------------------------


def _show(v: object) -> str:
    return "nothing" if v is None else repr(v)


def _same(want: Value, got: _Got | None) -> bool:
    if got is None:
        return False
    if isinstance(want, str):
        return got.kind == "string" and got.value == want
    return (
        got.kind == "float"
        and isinstance(got.value, float)
        and math.isclose(got.value, float(want), rel_tol=0, abs_tol=1e-9)
    )


def _shown_text(sheet: str, at: str, got: _Got | None) -> Iterable[str]:
    """A number cell shows its number as the file stores it (`office:value`): a program that
    reads the text, not the value, must see the same number."""
    if got is not None and got.kind == "float" and got.shown != got.stored:
        yield f"{sheet} {at}: shows {got.shown!r}, but holds the number {got.stored}"


def _check_cells(sheet: str, t: _Table, want: dict[tuple[int, int], Value]) -> Iterable[str]:
    for r, c in sorted({*want, *t.cells}):
        w, g = want.get((r, c)), t.cells.get((r, c))
        if w is None:
            if g is not None and g.value != "":
                yield f"{sheet} {_col(c)}{r + 1}: holds {g.value!r}, where the plan has nothing"
        elif not _same(w, g):
            yield f"{sheet} {_col(c)}{r + 1}: expected {w!r}, found {_show(g and g.value)}"
        else:
            yield from _shown_text(sheet, f"{_col(c)}{r + 1}", g)


def _check_search(sheet: str, t: _Table, want: _Want) -> Iterable[str]:
    box, first = want.first - 1, want.first + 1  # 1-based rows of the boxes and the first data
    for name in SEARCHED[sheet]:
        if name not in want.head:
            continue
        c = want.head.index(name)
        L = _col(c)
        formula = f'AND([.${L}${box}]<>"";ISNUMBER(SEARCH([.${L}${box}];[.{L}{first}])))'
        base = f"{_quoted(sheet)}.{L}{first}"
        if (box - 1, c) in t.cells:
            yield f"{sheet} {L}{box}: the search box of {name} is not empty"
        missing = [
            r
            for r in range(want.first, want.last_row)
            if (formula, base) not in t.maps.get((r, c), ())
        ]
        if missing:
            yield (
                f"{sheet} column {L} ({name}): {len(missing)} cell(s) from {L}{missing[0] + 1} "
                'lack the search format AND(box<>"";ISNUMBER(SEARCH(box;cell)))'
            )


def _check_colours(sheet: str, t: _Table, want: _Want) -> Iterable[str]:
    """Each colour name cell has the WireViz colour of its code as its background (none when the
    code is `to fill in`)."""
    if "Colour name" not in want.head:
        return
    code_col, name_col = want.head.index("Colour"), want.head.index("Colour name")
    for r, row in enumerate(want.rows, start=want.first):
        code = row[code_col] if len(row) > name_col else ""
        if code == "" or not isinstance(code, str):
            continue
        need = "" if code == TO_FILL else _colour_fill(code)
        got = t.fills.get((r, name_col), "")
        if got != need:
            yield (
                f"{sheet} {_col(name_col)}{r + 1}: the background is {got or 'none'}, not "
                f"{need or 'none'} (the WireViz colour of {code})"
            )


def _pages(content: Element, styles: Element) -> tuple[dict[str, str], dict[str, Element | None]]:
    """Column widths by column style; page-layout properties by table style."""
    widths: dict[str, str] = {}
    masters: dict[str, str] = {}
    for st in content.iter(_q("style", "style")):
        name, family = st.get(_q("style", "name"), ""), st.get(_q("style", "family"), "")
        if family == "table-column":
            props = st.find(_q("style", "table-column-properties"))
            widths[name] = props.get(_q("style", "column-width"), "") if props is not None else ""
        elif family == "table":
            masters[name] = st.get(_q("style", "master-page-name"), "")
    layouts = {
        lay.get(_q("style", "name"), ""): lay.find(_q("style", "page-layout-properties"))
        for lay in styles.iter(_q("style", "page-layout"))
    }
    pages = {
        m.get(_q("style", "name"), ""): layouts.get(m.get(_q("style", "page-layout-name"), ""))
        for m in styles.iter(_q("style", "master-page"))
    }
    return widths, {t: pages.get(mp) for t, mp in masters.items()}


def _check_print(
    sheet: str,
    t: _Table,
    want: _Want,
    widths: dict[str, str],
    pages: dict[str, Element | None],
) -> Iterable[str]:
    last_col = _col(len(want.head) - 1)
    q = _quoted(sheet)
    rng = f"{q}.A1:{q}.{last_col}{want.last_row}"
    if t.print_range != rng:
        yield f"{sheet}: prints the range {t.print_range or 'of the whole sheet'!r}, not {rng!r}"
    if t.heading != want.heading:
        got = f"rows {t.heading[0] + 1} to {t.heading[1] + 1}" if t.heading else "no rows"
        yield f"{sheet}: repeats {got} on every printed page, not rows 1 to {want.first}"
    page = pages.get(t.style)
    if page is None:
        yield f"{sheet}: has no page layout"
        return
    got_page = tuple(
        page.get(_q(*a), "")
        for a in (("fo", "page-width"), ("fo", "page-height"), ("style", "print-orientation"))
    )
    if got_page != A4_LANDSCAPE:
        yield f"{sheet}: the page is {' '.join(got_page)}, not A4 landscape"
    if page.get(_q("style", "scale-to-pages")) is not None:
        yield f"{sheet}: is fitted to pages; the plan prints at a fixed scale"
    mm: list[float] = []
    for c in range(len(want.head)):
        style = t.widths[c] if c < len(t.widths) else None
        m = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)mm", widths.get(style or "", ""))
        if m is None:
            yield f"{sheet}: column {_col(c)} has no width in mm"
            return
        mm.append(float(m.group(1)))
    total = sum(mm)
    scale = 100 if total <= 0 else min(100, max(10, math.floor(PAGE_MM * 100 / total)))
    if page.get(_q("style", "scale-to")) != f"{scale}%":
        found = page.get(_q("style", "scale-to")) or "no fixed scale"
        yield f"{sheet}: prints at {found}, not {scale}% (one page wide at its column widths)"
    breaks = _breaks(want, mm, scale) if sheet in BREAK_SHEETS else []
    if t.breaks != breaks:
        shown = ", ".join(str(r + 1) for r in t.breaks) or "none"
        need = ", ".join(str(r + 1) for r in breaks) or "none"
        yield f"{sheet}: starts a page before the rows {shown}, not before the rows {need}"


def _check_coverage(
    view: HarnessView, tables: dict[str, _Table], expected: dict[str, _Want]
) -> Iterable[str]:
    """Read from the sheets themselves: every connector, pin and wire is where it belongs."""

    def column_texts(sheet: str, c: int) -> Counter[str]:
        t = tables.get(sheet)
        if t is None:
            return Counter()
        first = expected[sheet].first
        return Counter(str(g.value) for (r, cc), g in t.cells.items() if cc == c and r >= first)

    bands = {b.split(SEP, 1)[0] for b in column_texts("Production", 0) if SEP in b}
    pin_bands = {b.split(SEP, 1)[0] for b in column_texts("Pinout", 0) if SEP in b}
    label_items = column_texts("Labels", 0)
    for c in view.connectors():
        if c.id not in bands:
            yield f"Production: connector {c.id} has no block"
        if not c.is_splice and c.id not in pin_bands:
            yield f"Pinout: connector {c.id} has no block"
        if not c.is_splice and label_items[c.id] != 1:
            yield f"Labels: connector {c.id} is in {label_items[c.id]} row(s), not 1"
    if label_items[view.name] < 1:
        yield f"Labels: the harness {view.name} has no row"
    if "Workmanship" in expected:
        yield from _work_coverage(view, column_texts("Workmanship", 0))
    wires_prod = column_texts("Production", 2)
    wires_matrix = column_texts("Pin matrix", 2)
    wires_cut = column_texts("Cut list", 0)
    tested = column_texts("Test", 3) + column_texts("Test", 4)
    for w in view.wires():
        wid = f"{w.cable}:{w.wire}"
        n = (w.from_connector is not None) + (w.to_connector is not None)
        if wires_prod[wid] != n:
            found = wires_prod[wid]
            yield f"Production: wire {wid} is in {found} row(s), not {n} (one per end)"
        if wires_cut[wid] != 1:
            yield f"Cut list: wire {wid} is in {wires_cut[wid]} row(s), not 1"
        for cid, pin in ((w.from_connector, w.from_pin), (w.to_connector, w.to_pin)):
            plug = view.connector(cid) if cid is not None else None
            if plug is not None and not plug.is_splice and not tested[f"{cid}.{pin}"]:
                yield f"Test: pin {cid}.{pin} of wire {wid} is in no test"
        if w.from_connector is not None and wires_matrix[wid] != 1:
            yield f"Pin matrix: wire {wid} is in {wires_matrix[wid]} row(s), not 1"
        if label_items[wid] != 2:
            yield f"Labels: wire {wid} is in {label_items[wid]} row(s), not 2 (one per end)"


def _work_coverage(view: HarnessView, items: Counter[str]) -> Iterable[str]:
    """Each splice and joint has its block and its row with the location on *Workmanship*."""
    bands = {b.split(SEP, 1)[0] for b in items if SEP in b}
    for c in view.connectors():
        kind = "joint" if c.is_joint else "splice"
        if c.is_splice and c.id not in bands:
            yield f"Workmanship: the {kind} {c.id} has no block"
        elif c.is_splice and items[c.id] < 1:
            yield f"Workmanship: the {kind} {c.id} has no row with its location"


def _front_cells(t: _Table, want: Expect) -> Iterable[str]:
    """Each cell of a 5.3 sheet: its value, its shown text and its formula."""
    sheet = want.name
    for r, c in sorted({*want.cells, *t.cells, *t.formulas}):
        at = f"{sheet} {_col(c)}{r + 1}"
        w, g, f = want.cells.get((r, c)), t.cells.get((r, c)), t.formulas.get((r, c), "")
        if w is None:
            if (g is not None and g.value != "") or f:
                kind = " (a formula)" if f else ""
                yield (f"{at}: holds {_show(g and g.value)}{kind}, where the plan has nothing")
            continue
        value, formula = w
        if value == "" and (g is None or g.value == ""):
            pass
        elif not _same(value, g):
            yield f"{at}: expected {value!r}, found {_show(g and g.value)}"
        else:
            yield from _shown_text(sheet, f"{_col(c)}{r + 1}", g)
        if f != formula:
            yield f"{at}: the formula is {f or 'none'!r}, not {formula or 'none'!r}"


def _front_print_rows(t: _Table, want: Expect) -> Iterable[str]:
    """The conditional formats, the print range and the heading rows of a 5.3 sheet."""
    sheet = want.name
    for (r, c), maps_needed in sorted(want.conditions.items()):
        lacking = maps_needed - set(t.maps.get((r, c), ()))
        if lacking:
            yield f"{sheet} {_col(c)}{r + 1}: lacks the conditional format {sorted(lacking)[0][0]}"
    q = _quoted(sheet)
    if want.print_range:
        first, _, last = want.print_range.partition(":")
        rng = f"{q}.{first}:{q}.{last}"
        if t.print_range != rng:
            got_range = t.print_range or "of the whole sheet"
            yield f"{sheet}: prints the range {got_range!r}, not {rng!r}"
    elif t.print_range:
        yield f"{sheet}: prints the range {t.print_range!r}, not the whole sheet"
    if t.heading != want.heading:
        got_rows = f"rows {t.heading[0] + 1} to {t.heading[1] + 1}" if t.heading else "no rows"
        need = f"rows {want.heading[0] + 1} to {want.heading[1] + 1}" if want.heading else "no rows"
        yield f"{sheet}: repeats {got_rows} on every printed page, not {need}"


def _front_page(
    t: _Table, want: Expect, widths: dict[str, str], pages: dict[str, Element | None]
) -> Iterable[str]:
    """The page of a 5.3 sheet: A4 in its orientation, a fixed scale that fits the scale
    columns on one page width, and the page breaks before the blocks that do not fit."""
    sheet = want.name
    page = pages.get(t.style)
    if page is None:
        yield f"{sheet}: has no page layout"
        return
    a4 = A4_LANDSCAPE if want.landscape else ("210mm", "297mm", "portrait")
    got_page = tuple(
        page.get(_q(*a), "")
        for a in (("fo", "page-width"), ("fo", "page-height"), ("style", "print-orientation"))
    )
    if got_page != a4:
        yield f"{sheet}: the page is {' '.join(got_page)}, not A4 {a4[2]}"
    if page.get(_q("style", "scale-to-pages")) is not None:
        yield f"{sheet}: is fitted to pages; the plan prints at a fixed scale"
    mm: list[float] = []
    for style in t.widths:
        m = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)mm", widths.get(style or "", ""))
        mm.append(float(m.group(1)) if m else 0.0)
    lo, hi = want.scale_columns or (0, len(mm) - 1)
    total = sum(mm[lo : hi + 1])
    scale = 100 if total <= 0 else min(100, max(10, math.floor(want.page_mm() * 100 / total)))
    if page.get(_q("style", "scale-to")) != f"{scale}%":
        found = page.get(_q("style", "scale-to")) or "no fixed scale"
        yield f"{sheet}: prints at {found}, not {scale}% (one page wide at its column widths)"
    breaks = want.breaks(mm, scale)
    if t.breaks != breaks:
        shown = ", ".join(str(r + 1) for r in t.breaks) or "none"
        need = ", ".join(str(r + 1) for r in breaks) or "none"
        yield f"{sheet}: starts a page before the rows {shown}, not before the rows {need}"


def _check_front(
    t: _Table,
    want: Expect,
    widths: dict[str, str],
    pages: dict[str, Element | None],
) -> Iterable[str]:
    """A sheet of the 5.3 layout: each cell (value and formula), the conditional formats, the
    print set-up (page, scale, print range, heading rows, page breaks)."""
    yield from _front_cells(t, want)
    yield from _front_print_rows(t, want)
    yield from _front_page(t, want, widths, pages)


def _check(path: Path, view: HarnessView, overview: str | None = None) -> list[str]:
    view = snapshot(view)  # each list of the harness once, not once per row
    try:
        data = Path(path).read_bytes()
    except OSError as exc:
        return [f"the plan cannot be read ({type(exc).__name__})"]
    problems, entries = _package(data)
    if any(name not in entries for name in ("META-INF/manifest.xml", "styles.xml", "content.xml")):
        return [*problems, "package: the manifest, styles.xml or content.xml is missing"]
    try:
        problems += _manifest(_parse("META-INF/manifest.xml", entries["META-INF/manifest.xml"]))
        content = _parse("content.xml", entries["content.xml"])
        styles = _parse("styles.xml", entries["styles.xml"])
        tables = _tables(content)
    except (_Unreadable, ValueError) as exc:
        return [*problems, str(exc)]
    sheet_el = content.find(f"{_q('office', 'body')}/{_q('office', 'spreadsheet')}")
    calc = None if sheet_el is None else sheet_el.find(_q("table", "calculation-settings"))
    for a in ("use-regular-expressions", "use-wildcards"):
        if calc is None or calc.get(_q("table", a)) != "false":
            problems.append(f"content.xml: table:calculation-settings does not set table:{a}=false")
    tool_line = f"Harness Design Studio {HDS_VERSION}, WireViz {WIREVIZ_VERSION}"
    front = front_expected(view, tool_line, overview)
    sheets = _sheets(view)
    order = (*(f.name for f in front), *sheets)
    names = tuple(t.name for t in tables)
    if names != order:
        problems.append(f"the sheets are {', '.join(names) or 'none'}, not {', '.join(order)}")
    by_name = {t.name: t for t in tables}
    expected = _expected(view, front)
    widths, pages = _pages(content, styles)
    for want_front in front:
        t = by_name.get(want_front.name)
        if t is not None:
            problems += _check_front(t, want_front, widths, pages)
    for sheet in sheets:
        t = by_name.get(sheet)
        if t is None:
            continue
        want = expected[sheet]
        problems += _check_cells(sheet, t, want.grid(sheet, view.name))
        problems += _check_search(sheet, t, want)
        if sheet in COLOUR_SHEETS:
            problems += _check_colours(sheet, t, want)
        problems += _check_print(sheet, t, want, widths, pages)
    problems += _check_coverage(view, by_name, expected)
    return problems


def verify_plan(path: Path, view: HarnessView, overview: str | None = None) -> list[str]:
    """The problems of the plan at `path` against `view`, one sentence each; [] when it holds
    exactly what the view says. At most `MAX_MESSAGES` are listed, then a count of the rest.
    `overview`: the file of the connection overview PDF that the plan names (R102)."""
    problems = list(dict.fromkeys(_check(path, view, overview)))
    if len(problems) > MAX_MESSAGES:
        rest = len(problems) - MAX_MESSAGES
        problems = [*problems[:MAX_MESSAGES], f"... and {rest} more problem(s)"]
    return problems


__all__ = ["verify_plan"]
