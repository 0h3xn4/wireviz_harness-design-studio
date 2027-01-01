# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The words, sheets and columns of the harness plan stated a second time, and the helpers that
work out a wire, its ends and its lengths again from the view.

The base of `hds.ods.verify` (roadmap R108): it imports no other module of the package."""

from __future__ import annotations

import re
from fractions import Fraction
from itertools import groupby
from typing import Any

from hds.adapter import ConnectorView, HarnessView, WireView
from hds.colours import COLOUR_HEX, COLOUR_NAMES
from hds.ods.verify53 import _lead as lead_words
from hds.ods.verify53 import _spliced as spliced_end
from hds.ods.verify53 import label_of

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
A3_LANDSCAPE = ("420mm", "297mm", "landscape")  # the 5.3 harness sheet (VIS10-20)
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
# the units of a length in the budget, with their exact factors by definition (VAL1-11: as the
# rule voltage-drop reads them); the other sheets give mm for mm, cm and m only (`MM`)
BUDGET_MM: dict[str, Fraction] = {
    "mm": Fraction(1),
    "cm": Fraction(10),
    "m": Fraction(1000),
    "km": Fraction(1000000),
    "in": Fraction(254, 10),
    "ft": Fraction(3048, 10),
}
BUDGET_UNITS = "mm, cm, m, km, in or ft"
NOT_CONNECTED = "not connected"
B_END = "B end: "  # a pin where wires end and none starts (Pin matrix)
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
    "shield over its length. Each accessory of a connector or a cable counts with the part_id of "
    "its row in the sidecar: its length (unit mm, cm, m, km, in or ft, or multiplier length) "
    "times "
    "mass_g_per_m, else its BOM quantity times mass_g. The jacket of a cable belongs in the "
    "mass_g_per_m of the cable part. Not counted: anything that is neither a part nor an "
    "accessory (potting that is not listed as one, the additional_bom_items of the harness)."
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
