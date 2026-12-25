# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The frame of the harness sheet: its state, the title, the column widths, the wrapped cells, the
lead table, the part tables, the sums and the reference lines (`_HarnessFrame`). The rows of the
near pins are built on it in `hds.ods.layout53.harness_sheet`."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import replace
from fractions import Fraction

from hds.adapter import ConnectorView, HarnessView, WireView
from hds.config import (
    block_names,
    label_not_connected,
    not_connected_text,
    plan_numbers,
)
from hds.ods.fit import PADDING_MM, text_mm, word_mm
from hds.ods.layout53.base import (
    BOLD,
    BOX,
    COL_H,
    COL_I,
    COL_L,
    COL_M,
    COL_N,
    COL_O,
    COL_P,
    COL_Q,
    COL_R,
    COL_T,
    COL_Y,
    COLOUR_MM,
    CONDUCTORS,
    FILL,
    GREY,
    GROUP_WIDTH,
    HARNESS_HEADING,
    HEAD,
    LEAD_FAR,
    LEAD_HEAD,
    LEAD_MM,
    LEAD_NEAR,
    LEADS_HEAD,
    NO_BACKSHELLS,
    NO_SGND,
    NOTE,
    PIN_HEAD,
    REFERENCE_HARNESS,
    REFERENCE_ICD,
    REFERENCE_LINE,
    SUM_HEAD,
    SUMS_TITLE,
    TITLE,
    TOTAL_HEAD,
    USED_IN,
    USED_IN_ROW,
    WIRES_HERE,
    WIRES_PER,
    WRAP_BOX,
    YELLOW,
    Value,
    _here,
    _key,
    _mm_up,
    _span,
    _there,
    _wire_key,
    moved,
    moved_formula,
    moved_range,
    one_line,
)
from hds.ods.layout53.connector_sheets import (
    ConSheet,
    _copy,
    _ends,
    _Far,
    _Grid,
    boxes,
    joined_wires,
    plan_sides,
    type_numbers,
    used_connectors,
)
from hds.ods.odf import Condition, Style
from hds.ods.plan import (
    TO_FILL,
    has_leads,
    lead_text,
)
from hds.pigtail import colour_text
from hds.pin_rows import natural_key


def _end_text(cid: str | None, pin: str | None) -> str:
    return "open end" if cid is None else f"{cid}.{pin}"


def part_description(view: HarnessView, part: str) -> str:
    """The description of a part in a usable `config/parts.json` (the Remark of *used
    Connectors*, as the team template writes it), or ""."""
    f = view.config.file("parts")
    raw = f.values().get("parts") if f.usable and part else None
    entry = raw.get(part) if isinstance(raw, dict) else None
    text = entry.get("description") if isinstance(entry, dict) else None
    return one_line(text) if isinstance(text, str) and text.strip() else ""


def _part_link(view: HarnessView, c: ConnectorView) -> str:
    """The link of the part of a connector in a reviewed `config/parts.json`, or ""."""
    f = view.config.file("parts")
    raw = f.values().get("parts") if f.usable else None
    entry = raw.get(c.meta.part_id or "") if isinstance(raw, dict) else None
    link = entry.get("link") if isinstance(entry, dict) else None
    return link if isinstance(link, str) else ""


class _HarnessFrame:
    """The state of the harness sheet and the parts of it around the pin rows."""

    def __init__(
        self,
        view: HarnessView,
        name: str,
        cons: dict[str, ConSheet],
        overview: str | None = None,
    ) -> None:
        self.view, self.name = view, name
        self.overview = overview
        self.g = _Grid(name)
        self.box = boxes(view)
        self.cons = cons
        self.sides = plan_sides(view)
        self.heads: dict[str, tuple[Value, Style, str]] = {}  # head_label per connector
        self.splices = {c.id for c in view.connectors() if c.is_splice}
        wires = sorted(view.wires(), key=_wire_key)
        self.wires = wires
        self.joined = joined_wires(wires, self.splices)
        self.attached: dict[tuple[str, str], list[WireView]] = defaultdict(list)
        for w in wires:
            for cid, pin in _ends(w):
                if cid is not None and pin is not None:
                    self.attached[cid, pin].append(w)
        self.shielded = frozenset(c.id for c in view.cables() if c.shield)
        self.type_no = type_numbers(
            {str(w.meta.part_id) for w in wires if w.meta.part_id}, plan_numbers(view.config)
        )
        self.cable_types = sorted(self.type_no, key=lambda p: self.type_no[p])
        self.names = block_names(view.config)  # how the blocks are named (R104 TPL-27)
        self.type_rows: dict[str, int] = {}
        self.per_cable: dict[str, Value] = {}
        group = COL_Y + len(self.sides.far) + 1
        self.far: list[_Far] = []
        self.far_index: dict[str, _Far] = {}
        for n, c in enumerate(self.sides.far):
            con = self.con_of(c)
            f = _Far(c, con, COL_Y + n, group if con else None)
            self.far.append(f)
            self.far_index[c.id] = f
            group += GROUP_WIDTH if con else 0
        self.last_col = COL_Y + max(len(self.sides.far), 1) - 1
        self.block_rows: list[tuple[int, int]] = []
        # the rows of wires for the sums: (first, last, rows of a near block with the wire after
        # a joint in Q and R)
        self.wire_rows: list[tuple[int, int, bool]] = []
        self.harness_rows: list[int] = []
        self.blocks: list[tuple[int, int]] = []
        self.noted = False
        # spliced pigtail leads (TPL-04): the lead columns are inserted once the sheet is built
        self.leads = has_leads(view)
        self.head_rows: list[int] = []  # the column heads of the near blocks
        self.yellow_rows: list[int] = []
        self.lead_cells: list[tuple[int, int, ConnectorView, str]] = []  # row, column, end
        self.further_leads: list[tuple[int, WireView]] = []
        self.further_head: int | None = None

    def con_of(self, c: ConnectorView) -> ConSheet | None:
        box = self.box.get(c.id)
        return self.cons[box.sheet] if box is not None else None

    def block_name(self, c: ConnectorView) -> str:
        """The title of the block of a connector: its name in the harness, or with plan.json
        block_names device the device and its connector (R104 TPL-27)."""
        box = self.box.get(c.id)
        return f"{box.device}-{box.connector}" if box and self.names == "device" else c.id

    def fit_columns(self, widths: list[float]) -> None:
        """Widen each column to the longest word of its column headings, so that no heading
        breaks inside a word, and of its wrapped texts (up to `COLOUR_MM`: `PWR-RET` and
        `SENSE_GND` stay whole), and a Color or Pigtail lead column of the near blocks to its
        longest colour (`Brown (BN)` on one line, up to `COLOUR_MM`) (VIS4-12)."""
        colours: dict[int, float] = {}
        for (r, c), cell in self.g.cells.items():
            if not cell.style.wrap or not isinstance(cell.value, str) or c >= len(widths):
                continue
            pad = 2 * cell.style.padding_mm  # the padding takes room from the text (CHK-C04)
            if cell.style == HEAD:
                widths[c] = max(widths[c], _mm_up(word_mm(cell.value, bold=True) + pad))
                if r in self.head_rows and cell.value in ("Color", LEAD_HEAD):
                    # a lead with its length (R111) gets more room: Brown (BN), 150 mm
                    colours[c] = LEAD_MM if cell.value == LEAD_HEAD else COLOUR_MM
            elif r > HARNESS_HEADING[1]:
                need = min(word_mm(cell.value, cell.style.bold) + pad, COLOUR_MM)
                widths[c] = max(widths[c], _mm_up(need))
        for first, end in self.block_rows:
            for r in range(first, end + 1):
                for c, most in colours.items():
                    found = self.g.cells.get((r, c))
                    if found is not None and isinstance(found.value, str) and found.value:
                        pad = 2 * found.style.padding_mm
                        need = min(text_mm(found.value) + PADDING_MM + pad, most)
                        widths[c] = max(widths[c], _mm_up(need))

    def wrap_cells(self) -> None:
        """A text below the heading rows that has a value to its right wraps, where the value
        would cut it at the edge of its column; its row gets the height (VIS4-12)."""
        cells = self.g.cells
        for (r, c), cell in list(cells.items()):
            if r <= HARNESS_HEADING[1] or cell.style.wrap or not isinstance(cell.value, str):
                continue
            right = cells.get((r, c + 1))
            if cell.value and right is not None and right.value != "":
                cells[r, c] = replace(cell, style=replace(cell.style, wrap=True))

    def insert_leads(self, conditions: list[Condition], widths: list[float]) -> list[Condition]:
        """Insert the two lead columns (after the near and the far Color) and fill them: the
        cells, the open values, the formulas, the conditions and the widths move; returns the
        moved conditions (TPL-04)."""
        g = self.g
        g.cells = {
            (r, moved(c)): replace(cell, formula=moved_formula(cell.formula))
            for (r, c), cell in g.cells.items()
        }
        g.open = {(r, moved(c)): what for (r, c), what in g.open.items()}
        widths.insert(LEAD_NEAR, 16)
        widths.insert(LEAD_FAR, 16)
        self.last_col = moved(self.last_col)
        for row in self.head_rows:
            g.put(row, LEAD_NEAR, LEAD_HEAD, HEAD)
            g.put(row, LEAD_FAR, LEAD_HEAD, HEAD)
        for row in self.yellow_rows:
            g.put(row, LEAD_NEAR, "", YELLOW)
            g.put(row, LEAD_FAR, "", YELLOW)
        for row, col, end, end_pin in self.lead_cells:
            g.given(row, col, lead_text(self.view, end, end_pin), LEAD_HEAD)
        if self.further_head is not None:
            g.put(self.further_head, LEAD_NEAR, LEADS_HEAD, HEAD)
        for row, w in self.further_leads:
            parts, missing = [], False
            for cid, pid in _ends(w):
                c = self.view.connector(cid) if cid is not None else None
                if c is None or pid is None or not (c.meta.pigtail and c.meta.pigtail_splice):
                    continue
                text = lead_text(self.view, c, pid)
                missing = missing or not text
                parts.append(f"{_end_text(cid, pid)}: {text or TO_FILL}")
            if parts:
                g.put(row, LEAD_NEAR, "; ".join(parts), FILL if missing else BOX)
                if missing:
                    g.open[row, LEAD_NEAR] = LEAD_HEAD
        return [
            Condition(moved_range(x.cells), moved_formula(x.formula), x.style) for x in conditions
        ]

    def spliced_end(self, c: ConnectorView) -> bool:
        return self.leads and bool(c.meta.pigtail and c.meta.pigtail_splice)

    def head_marks(self) -> str:
        """The marks of the head: `[no SGND*]` when a signal ground pin of a box connector has
        no wire, then `[no X, no Y]` for the signals that plan.json label_not_connected names
        and a connector leaves without a wire (the field {no} of a label, R100)."""
        marks = [NO_SGND] if self.signal_ground_open() else []
        patterns = label_not_connected(self.view.config)
        found: dict[str, None] = {}
        if patterns:
            for c in sorted(self.view.connectors(), key=lambda x: natural_key(x.id)):
                if c.is_splice:
                    continue
                wired = {p for p in c.pins if self.attached.get((c.id, p))}
                for p in c.pins:
                    text = not_connected_text(patterns, [p], c.signals, wired)
                    if text:
                        found[text] = None
        if found:
            marks.append("[" + ", ".join(found) + "]")
        return " ".join(marks)

    def signal_ground_open(self) -> bool:
        """True when a pin of role `signal_ground` of a box connector has no wire."""
        for c in self.view.connectors():
            if c.id not in self.box:
                continue
            for p in c.pins:
                if c.pin(p).role == "signal_ground" and not self.attached.get((c.id, p)):
                    return True
        return False

    def title(self, row: int) -> None:
        """H8: Harness <H6>-<N6>: the near blocks <–> the far blocks, each by its connector name
        in the harness, or with plan.json block_names device by the device of its CON_ sheet
        (R104 TPL-27). A text, not a formula: H8 is in the heading rows, which print on every
        page, and LibreOffice shows 0 for a formula there (VIS4-02)."""
        shown = []
        for end in (self.sides.near, self.sides.far):
            texts = []
            for c in end:
                con = self.con_of(c)
                texts.append(con.device if con is not None and self.names == "device" else c.id)
            shown.append(" + ".join(texts))
        h6 = self.g.cells[5, COL_H].value
        value = f"Harness {h6}-{self.view.name}: {shown[0]}"
        if shown[1]:
            value += f" <–> {shown[1]}"
        self.g.put(row, COL_H, value, TITLE)

    def part_tables(self, row: int) -> int:
        """*used Connectors*, *used Cable Types* and *used Backshells*; the next free row."""
        g = self.g
        g.put(row, COL_H, "used Connectors", BOLD)
        for col, head in ((COL_H, "No."), (COL_I, "Part No."), (COL_O, "Quantity"),
                          (COL_P, "Remark"), (COL_Q, USED_IN)):  # fmt: skip
            g.put(row + 1, col, head, HEAD)
        row += 2
        for n, (part, ids) in enumerate(used_connectors(self.view), start=1):
            g.put(row, COL_H, n)
            g.given(row, COL_I, part, "Part No.")
            g.put(row, COL_O, len(ids))
            remark = part_description(self.view, part)
            if remark:
                g.put(row, COL_P, remark)
            g.put(row, COL_Q, ", ".join(ids), WRAP_BOX)  # nothing to its right; the page ends
            row += 1
        row += 1
        g.put(row, COL_H, "used Cable Types", BOLD)
        heads = ((COL_H, "No."), (COL_I, "Part No."), (COL_M, "Gauge"),
                 (COL_N, "Remark"), (COL_O, CONDUCTORS), (COL_P, "Colours"),
                 (COL_Q, WIRES_HERE), (COL_R, WIRES_PER), (COL_T, TOTAL_HEAD))  # fmt: skip
        for col, head in heads:
            g.put(row + 1, col, head, HEAD)
        row += 2
        for part in self.cable_types:
            ws = [w for w in self.wires if w.meta.part_id and str(w.meta.part_id) == part]
            per = self.wires_per_cable(ws)
            g.put(row, COL_H, self.type_no[part])
            g.put(row, COL_I, part)
            self.type_cells(row, ws)
            g.given(row, COL_R, "" if per == TO_FILL else per, WIRES_PER)
            self.per_cable[part] = per
            self.type_rows[part] = row
            row += 1
        by_cable: dict[str, list[WireView]] = defaultdict(list)
        for w in self.wires:
            if not w.meta.part_id and not w.is_shield:
                by_cable[w.cable].append(w)
        for cable in sorted(by_cable, key=natural_key):
            ws = by_cable[cable]
            g.given(row, COL_I, None, "Part No.")
            self.type_cells(row, ws)
            g.put(row, COL_N, f"{cable}: {', '.join(w.id for w in ws)} without part_id")
            g.put(row, COL_R, self.wires_per_cable(ws))
            row += 1
        row += 1
        g.put(row, COL_H, "used Backshells", BOLD)
        for col, head in ((COL_H, "No."), (COL_I, "Part No."), (COL_O, "Quantity"),
                          (COL_P, "Remark")):  # fmt: skip
            g.put(row + 1, col, head, HEAD)
        g.put(row + 2, COL_I, NO_BACKSHELLS, Style())
        return row + 4

    def wires_per_cable(self, ws: Sequence[WireView]) -> Value:
        """The wires of one type in one cable: 1 in a WireViz bundle (each wire a part of its
        own), else the wires of the type in the cable; `to fill in` when cables differ."""
        cables = {c.id: c for c in self.view.cables()}
        counts: dict[str, int] = defaultdict(int)
        for w in ws:
            counts[w.cable] += 1
        sizes = {
            1 if w.cable in cables and cables[w.cable].category == "bundle" else counts[w.cable]
            for w in ws
        }
        return sizes.pop() if len(sizes) == 1 else TO_FILL

    def type_cells(self, row: int, ws: Sequence[WireView]) -> None:
        """Gauge, Conductors per cable (the WireViz wirecount; 1 for a wire of a bundle),
        Colours and the number of wires of a row of used Cable Types."""
        cables = {c.id: c for c in self.view.cables()}
        gauges = sorted({f"{w.gauge} {w.gauge_unit}" if w.gauge_unit else str(w.gauge)
                         for w in ws if w.gauge and not w.is_shield}, key=natural_key)  # fmt: skip
        colours = sorted({w.colour for w in ws if w.colour}, key=str.casefold)
        cores = sorted(
            {
                1 if cables[w.cable].category == "bundle" else cables[w.cable].wirecount
                for w in ws
                if w.cable in cables
            }
        )
        self.g.put(row, COL_M, ", ".join(gauges))
        if len(cores) == 1:
            self.g.put(row, COL_O, cores[0])
        elif cores:
            self.g.put(row, COL_O, ", ".join(str(n) for n in cores))
        self.g.put(row, COL_P, ", ".join(colour_text(c) for c in colours))
        self.g.put(row, COL_Q, sum(1 for w in ws if not w.is_shield))

    def sums(self, row: int) -> int:
        """*Total length of each cable type*: one row per type; the last row used. A type with a
        wire without a length has no total (`to fill in`), not the sum of the others."""
        g = self.g
        g.put(row, COL_H, SUMS_TITLE, BOLD)
        for col, text in ((COL_H, "No."), (COL_I, "Part No."), (COL_N, SUM_HEAD)):
            g.put(row + 1, col, text, HEAD)
        lengths: dict[int, list[Fraction]] = defaultdict(list)
        missing: dict[int, int] = defaultdict(int)
        for first, last, joints in self.wire_rows:
            pairs = ((COL_L, COL_N), (COL_Q, COL_R)) if joints else ((COL_L, COL_N),)
            for x in range(first, last + 1):
                for kind_col, length_col in pairs:
                    t, length = g.get(x, kind_col), g.get(x, length_col)
                    if t is None or length is None or isinstance(t.value, str):
                        continue
                    if isinstance(length.value, str):
                        missing[int(t.value)] += 1
                    else:
                        lengths[int(t.value)].append(Fraction(repr(length.value)))
        r = row + 1
        for part in self.cable_types:
            no = self.type_no[part]
            r += 1
            type_row, per = self.type_rows[part], self.per_cable[part]
            g.put(r, COL_H, no)
            g.put(r, COL_I, part)
            if isinstance(per, str) or missing[no]:
                g.given(r, COL_N, None, SUM_HEAD)
            else:
                terms = [
                    f"SUMIF({_span(kc, a, b)};{_here(r, COL_H)};{_span(lc, a, b)})"
                    for a, b, joints in self.wire_rows
                    for kc, lc in (
                        ((COL_L, COL_N), (COL_Q, COL_R)) if joints else ((COL_L, COL_N),)
                    )
                ]
                total = float(sum(lengths[no], Fraction(0)) / per)
                total = int(total) if total.is_integer() else round(total, 9)
                g.put(r, COL_N, total, BOX, f"({'+'.join(terms)})/{_here(type_row, COL_R)}")
            if missing[no]:
                g.put(
                    r,
                    COL_O,
                    f"{missing[no]} wire{'s' if missing[no] != 1 else ''} without a length",
                    Style(),
                )
            shown = g.cells[r, COL_N].value
            g.put(type_row, COL_T, shown, FILL if shown == TO_FILL else BOX, _here(r, COL_N))
        return r

    def reference(self, row: int, far: _Far) -> int:
        """The reference pinout of a far box connector under its device side group; the last
        row."""
        if far.con is None or far.group_col is None:
            return row
        g, col, con = self.g, far.group_col, far.con
        g.put(row, col, self.block_name(far.connector), TITLE)
        if far.connector.meta.icd_doc:
            g.put(row + 1, col, str(far.connector.meta.icd_doc), Style())
        source = self.view.connector(self.box[far.connector.id].source)  # its CON sheet's
        order = REFERENCE_ICD if source is not None and source.meta.icd_order else REFERENCE_HARNESS
        g.put(row + 2, col, REFERENCE_LINE.format(device=con.device, order=order), NOTE)
        row += 1  # the line of the team template (R111)
        g.put(row + 2, col, f"Data from {con.name}", Style())
        for n, text in enumerate((*PIN_HEAD, USED_IN_ROW)):
            g.put(row + 3, col + n, text, HEAD)
        first, last = (
            (self.harness_rows[0], self.harness_rows[-1]) if self.harness_rows else (0, -1)
        )
        found: dict[tuple[int, Value], int] = {}
        for x in range(first, last + 1):
            cell = g.get(x, col)
            if cell is not None and cell.value != "":
                found.setdefault(_key(cell.value), x)
        r = row + 3
        for pin in con.pins:
            r += 1
            pr, vals = con.pins[pin], con.values[pin]
            g.put(r, col, vals[0], GREY, _there(con.name, pr, 0))
            for n in range(1, 5):
                g.put_cell(r, col + n, _copy(vals[n], _there(con.name, pr, n)))
            if last < first:
                continue
            used = found.get(_key(vals[0]))
            match = f"MATCH({_here(r, col)};{_span(col, first, last)};0)"
            g.put(
                r, col + 5, "" if used is None else used + 1, BOX,
                f'IF(ISNA({match});"";{match}+{first})',
            )  # fmt: skip
        return r
