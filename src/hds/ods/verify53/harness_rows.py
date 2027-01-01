# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""What the harness sheet must hold: a row per near pin with the wire it takes, the far end, the
sums and the parts, worked out again from the view."""

from __future__ import annotations

import string
from collections import defaultdict
from fractions import Fraction
from itertools import count

from hds.adapter import ConnectorView, HarnessView, WireView
from hds.ods.verify53.base import (
    CON_HEAD,
    DEVICE_HEAD,
    K2_COLOR,
    K2_LENGTH,
    K2_SHIELD,
    K2_TYPE,
    K_COLOR,
    K_FAR_COLOR,
    K_FAR_DIR,
    K_FAR_FN,
    K_FAR_PINS,
    K_FAR_TYPE,
    K_JOINT,
    K_LENGTH,
    K_LEVEL,
    K_SHIELD,
    K_TYPE,
    LEAD_AT,
    LENGTH_HEAD,
    LENGTH_NOTE,
    OVERVIEW_LINE,
    SIDE_HEAD,
    TO_FILL,
    Expect,
    Value,
    _a,
    _after,
    _col,
    _colour,
    _far_ref,
    _function,
    _lead,
    _letters,
    _meta_text,
    _moved,
    _nat,
    _order,
    _pin_cell,
    _quoted,
    _ref,
    _revisions,
    _spliced,
    _word,
)
from hds.ods.verify53.ends_and_labels import (
    _Con,
    _description_of,
    _groups,
    _icd_order,
    _Line,
    _link_of,
    _match_key,
    _Mate,
    _mm,
    _open_on_purpose,
    _part_of,
    _pins_of,
    _plan_nos,
    _plan_value,
    _rows_order,
    _shielding,
    _two_ends,
    label_of,
)


class _HarnessSheet:
    """The harness sheet, worked out table by table in the order of the sheet: the header, the
    part tables, the wire of each near row, the title, the near blocks, the further wires, the
    sums per cable type and the reference pinout of each far box connector. `build()` gives it."""

    def __init__(
        self,
        view: HarnessView,
        name: str,
        mates: dict[str, _Mate],
        cons: dict[str, _Con],
        overview: str | None = None,
    ) -> None:
        self.view, self.name, self.mates, self.cons = view, name, mates, cons
        self.labels: dict[str, str] = {}
        self.overview = overview
        self.e = Expect(name, landscape=True, heading=(5, 8), paper="A3")
        self.splices = {c.id for c in view.connectors() if c.is_splice}
        self.wires = sorted(view.wires(), key=_order)
        self.groups = _groups(self.wires, self.splices)
        self.near, self.far = _two_ends(view)
        self.on_pin: dict[tuple[str, str], list[WireView]] = defaultdict(list)
        for w in self.wires:
            for cid, pin in ((w.from_connector, w.from_pin), (w.to_connector, w.to_pin)):
                if cid is not None and pin is not None:
                    self.on_pin[cid, pin].append(w)
        self.shielded = {c.id for c in view.cables() if c.shield}
        self.bundles = {c.id for c in view.cables() if c.category == "bundle"}
        self.cores = {c.id: c.wirecount for c in view.cables()}
        used = sorted({str(w.meta.part_id) for w in self.wires if w.meta.part_id}, key=_nat)
        given = _plan_nos(view)  # parts.json plan_no (TPL-30)
        self.number = {t: given[t] for t in used if t in given}
        free = (k for k in count(1) if k not in self.number.values())
        for t in used:
            if t not in self.number:
                self.number[t] = next(free)
        self.types = sorted(used, key=lambda t: self.number[t])
        # the blocks by the connector name, or by device and connector (TPL-27)
        self.by_device = _plan_value(view, "block_names") == "device"
        self.by_id = {c.id: c for c in view.connectors()}
        self.far_at = {c.id: K_FAR_PINS + n for n, c in enumerate(self.far)}
        self.group_at: dict[str, int] = {}
        nxt = K_FAR_PINS + len(self.far) + 1
        for c in self.far:
            if c.id in mates:
                self.group_at[c.id] = nxt
                nxt += 7
        self.last_col = K_FAR_PINS + max(len(self.far), 1) - 1
        self.e.scale_columns = (7, self.last_col)
        self.type_row: dict[str, int] = {}  # cable type -> its row in the cable type table
        self.per: dict[str, Value] = {}  # cable type -> its wires per cable
        # the rows of wires for the sums, and whether they are near rows (a wire after a joint
        # in Q and R)
        self.wire_ranges: list[tuple[int, int, bool]] = []
        self.pin_rows: list[int] = []  # the near pin rows, for Used in Row
        self.noted = False  # the yellow-row note is written once
        self.leads = any(_spliced(c) for c in view.connectors())  # TPL-04
        self.heads: list[int] = []  # the rows of the column heads of the near blocks
        self.lead_at: list[tuple[int, int, ConnectorView, str]] = []
        self.further_lead: list[tuple[int, WireView]] = []
        self.further_heads: int | None = None

    def build(self) -> Expect:
        self._header()
        r = self._connector_table(9)
        r = self._cable_type_table(r + 1)
        row = self._backshell_table(r + 1)
        plan_rows, further = self._near_rows()
        self._title()
        for n, (c, lines) in enumerate(plan_rows):
            row = self._near_block(n, row, c, lines)
        row = self._further_wires(row, further)
        sums, end = self._sums(row)
        end = self._reference_pinouts(sums, end)
        if self.leads:
            self._leads()
        self._wrap()
        self.e.print_range = f"H6:{_a(end, self.last_col)}"
        return self.e

    def _wrap(self) -> None:
        """A text below the heading rows (row 9) with a value in the cell to its right wraps
        (VIS4-12): its row is as tall as the text takes in its column."""
        e = self.e
        for (r, c), (v, _f) in e.cells.items():
            right = e.cells.get((r, c + 1))
            if r > 8 and isinstance(v, str) and v and right is not None and right[0] != "":
                e.wrapped.add((r, c))

    def _leads(self) -> None:
        """Insert the two Pigtail lead columns and fill them (TPL-04)."""
        e, view = self.e, self.view
        e.cells = {(r, _after(c)): (v, _moved(f)) for (r, c), (v, f) in e.cells.items()}
        e.opened = {(r, _after(c)): w for (r, c), w in e.opened.items()}
        e.wrapped = {(r, _after(c)) for r, c in e.wrapped}
        e.sizes = {(r, _after(c)): z for (r, c), z in e.sizes.items()}
        conditions: dict[tuple[int, int], set[tuple[str, str]]] = {}
        for (r, c), found in e.conditions.items():
            conditions[r, _after(c)] = set()
            for f, base in found:
                sheet, _, cell = base.rpartition(".")
                letters = cell.rstrip(string.digits)
                conditions[r, _after(c)].add(
                    (_moved(f), f"{sheet}.{_letters(letters)}{cell[len(letters) :]}")
                )
        e.conditions = conditions
        self.last_col = _after(self.last_col)
        e.scale_columns = (7, self.last_col)
        for r in self.heads:
            for col in LEAD_AT:
                self.wide(r, col, "Pigtail lead")
        for r, col, con, pin in self.lead_at:
            e.given(r, col, _lead(view, con, pin), "Pigtail lead")
        if self.further_heads is not None:
            self.wide(self.further_heads, LEAD_AT[0], "Pigtail leads")
        for r, w in self.further_lead:
            words = []
            for cid, pid in ((w.from_connector, w.from_pin), (w.to_connector, w.to_pin)):
                end = self.by_id.get(cid or "")
                if pid is not None and end is not None and _spliced(end):
                    words.append(f"{cid}.{pid}: {_lead(view, end, pid) or TO_FILL}")
            if words:
                e.set(r, LEAD_AT[0], "; ".join(words))
                if any(x.endswith(TO_FILL) for x in words):
                    e.opened[r, LEAD_AT[0]] = "Pigtail lead"

    # ---- small helpers

    def con_of(self, c: ConnectorView) -> _Con | None:
        return self.cons[self.mates[c.id].sheet] if c.id in self.mates else None

    def wide(self, r: int, c: int, text: str) -> None:
        self.e.set(r, c, text)
        self.e.wrapped.add((r, c))

    def copy(self, r: int, c: int, value: Value, ref: str) -> None:
        if value != "":
            self.e.set(r, c, value, ref)

    def kind(self, w: WireView) -> Value:
        return self.number[str(w.meta.part_id)] if w.meta.part_id else ""

    def far_words(self, cid: str, pin: str) -> tuple[str, str]:
        c = self.by_id[cid]
        con = self.con_of(c)
        if con is not None and pin in con.five:
            v = con.five[pin]
            return str(v[2]), v[1]
        return _word(c, pin), _function(c, pin)

    def per_cable(self, mine: list[WireView]) -> Value:
        """1 for a wire of a bundle, else the wires of `mine` in its cable; one value or none."""
        sizes = {
            1 if w.cable in self.bundles else sum(v.cable == w.cable for v in mine) for w in mine
        }
        return sizes.pop() if len(sizes) == 1 else TO_FILL

    def gauge_colours(self, r: int, mine: list[WireView]) -> None:
        gauges = sorted(
            {(f"{w.gauge} {w.gauge_unit}" if w.gauge_unit else str(w.gauge))
             for w in mine if w.gauge and not w.is_shield},
            key=_nat,
        )  # fmt: skip
        if gauges:
            self.e.set(r, 12, ", ".join(gauges))
        cores = sorted(
            {1 if w.cable in self.bundles else self.cores.get(w.cable, 0) for w in mine
             if w.cable in self.cores}
        )  # fmt: skip
        if cores:
            self.e.set(r, 14, cores[0] if len(cores) == 1 else ", ".join(map(str, cores)))
        colours = sorted({w.colour for w in mine if w.colour}, key=str.casefold)
        if colours:
            self.e.set(r, 15, ", ".join(_colour(c) for c in colours))
        self.e.set(r, 16, sum(not w.is_shield for w in mine))

    def wire_cells(
        self,
        r: int,
        w: WireView,
        at: int = K_TYPE,
        shield_at: int = K_SHIELD,
        length_at: int = K_LENGTH,
    ) -> Value:
        """Cable / Type, Shielding and the length of `w` in row `r` (the wire from the near
        pin, or with the other columns the wire after a joint); the type as shown."""
        e = self.e
        k = self.kind(w)
        e.given(r, at, k, "Cable / Type")
        s = _shielding(w, self.shielded)
        if s:
            e.set(r, shield_at, s)
        e.given(r, length_at, _mm(self.view, w), LENGTH_HEAD)
        return TO_FILL if k == "" else k

    def group(self, r: int, cid: str, p: str) -> None:
        """The five columns of the far box connector `cid` for its pin `p` in row `r`."""
        if cid not in self.group_at:
            return
        e = self.e
        col, con = self.group_at[cid], self.con_of(self.by_id[cid])
        assert con is not None
        if p not in con.five:
            e.set(r, col, _pin_cell(p))
            return
        e.set(r, col, con.five[p][0])
        for k in range(1, 5):
            self.copy(r, col + k, con.five[p][k], _far_ref(con.want.name, con.row[p], k))

    # ---- the header and the part tables

    def _header(self) -> None:
        e, view, on_pin = self.e, self.view, self.on_pin
        e.given(5, 7, _meta_text(view, "title"), "Title (WireViz metadata: title)")
        e.set(5, 13, view.name)
        revs = _revisions(view)
        # the latest Sub-Version of the change register after the revision (VIS5-09)
        sub = f", {view.meta.changes[-1].version}" if view.meta.changes else ""
        e.set(5, 21, "VERSION: " + (revs[-1][0] if revs else TO_FILL) + sub)
        marks = []
        if any(
            c.pin(p).role == "signal_ground" and not on_pin.get((c.id, p))
            for c in view.connectors()
            if c.id in self.mates
            for p in c.pins
        ):
            marks.append("[no SGND*]")
        left_open: list[str] = []
        for c in sorted(view.connectors(), key=lambda x: _nat(x.id)):
            if c.is_splice:
                continue
            texts = _open_on_purpose(view, c, roles=False)
            for word in texts.split(", ") if texts else ():
                if word not in left_open:
                    left_open.append(word)
        if left_open:
            marks.append("[" + ", ".join(left_open) + "]")
        if marks:
            e.set(5, 24, " ".join(marks))
        if self.overview:
            e.set(6, 7, OVERVIEW_LINE.format(file=self.overview))
        e.set(8, 7, LENGTH_NOTE)
        for col in (8, 12):
            e.set(1, col, "Column Search String")
            e.set(2, col, "#")

    def _connector_table(self, r: int) -> int:
        """The table of the connector parts from row `r`; the row after it."""
        e, view = self.e, self.view
        e.set(r, 7, "used Connectors")
        for col, t in ((7, "No."), (8, "Part No."), (14, "Quantity"), (15, "Remark"),
                       (16, "Connectors")):  # fmt: skip
            self.wide(r + 1, col, t)
        r += 2
        parts: dict[str, list[str]] = defaultdict(list)
        for c in view.connectors():
            part = _part_of(view, c)
            if part or not c.is_splice:  # a splice or joint only with a part of its own
                parts[part].append(c.id)
        for n, part in enumerate(sorted(parts, key=lambda p: (p == "", _nat(p))), 1):
            e.set(r, 7, n)
            e.given(r, 8, part, "Part No.")
            e.set(r, 14, len(parts[part]))
            words = _description_of(view, part)
            if words:
                e.set(r, 15, words)
            self.wide(r, 16, ", ".join(sorted(parts[part], key=_nat)))
            r += 1
        return r

    def _cable_type_table(self, r: int) -> int:
        """The table of the cable types from row `r`, then a row for each cable whose wires
        have no part number; the row after it."""
        e, wires = self.e, self.wires
        e.set(r, 7, "used Cable Types")
        per_head = "Wires of the type per cable (1 in a bundle)"
        for col, t in ((7, "No."), (8, "Part No."), (12, "Gauge"), (13, "Remark"),
                       (14, "Conductors per cable"), (15, "Colours"),
                       (16, "Wires of the type in this harness"), (17, per_head),
                       (19, "Total length [mm] rear to rear")):  # fmt: skip
            self.wide(r + 1, col, t)
        r += 2
        for t in self.types:
            mine = [w for w in wires if w.meta.part_id and str(w.meta.part_id) == t]
            e.set(r, 7, self.number[t])
            e.set(r, 8, t)
            self.gauge_colours(r, mine)
            self.per[t] = self.per_cable(mine)
            e.given(r, 17, self.per[t], per_head)
            self.type_row[t] = r
            r += 1
        loose = [w for w in wires if not w.meta.part_id and not w.is_shield]
        for cable in sorted({w.cable for w in loose}, key=_nat):
            mine = [w for w in loose if w.cable == cable]
            e.given(r, 8, None, "Part No.")
            self.gauge_colours(r, mine)
            e.set(r, 13, f"{cable}: {', '.join(w.id for w in mine)} without part_id")
            e.set(r, 17, self.per_cable(mine))
            r += 1
        return r

    def _backshell_table(self, r: int) -> int:
        """The (empty) table of the backshells from row `r`; the first row of the blocks."""
        self.e.set(r, 7, "used Backshells")
        for col, t in ((7, "No."), (8, "Part No."), (14, "Quantity"), (15, "Remark")):
            self.wide(r + 1, col, t)
        self.e.set(r + 2, 8, "No backshells.")
        return r + 4

    # ---- the wire of each near row, and the title

    def _near_rows(self) -> tuple[list[tuple[ConnectorView, list[_Line]]], list[WireView]]:
        """The pin rows of each near connector with the wire each one takes (the first free
        wire whose group reaches a far connector), and the wires no row takes."""
        far_rank = {c.id: n for n, c in enumerate(self.far)}
        taken: set[str] = set()
        plan_rows: list[tuple[ConnectorView, list[_Line]]] = []
        for c in self.near:
            con = self.con_of(c)
            if con is None:
                pins = [(p, False) for p in (_icd_order(c) or _rows_order(c) or list(c.pins))]
            else:
                pins = [(p, True) for p in (con.order or list(con.row))]
                pins += [
                    (p, False) for p in c.pins if p not in con.row and self.on_pin.get((c.id, p))
                ]
            lines: list[_Line] = []
            for p, boxed in pins:
                line = _Line(p, boxed, bool(self.on_pin.get((c.id, p))) if boxed else True)
                lines.append(line)
                for w in self.on_pin.get((c.id, p), []):
                    if w.id in taken:
                        continue
                    g = self.groups[w.id]
                    if not any(x[0] in far_rank for x in _pins_of(g, self.splices)):
                        continue
                    self._take(line, w, far_rank, taken)
                    break
            plan_rows.append((c, lines))
        return plan_rows, [w for w in self.wires if w.id not in taken]

    def _take(self, line: _Line, w: WireView, far_rank: dict[str, int], taken: set[str]) -> None:
        """Row `line` takes the wire `w`; through a joint (the splices of its group) also the
        first wire of the group to a far pin that no row has, in far, pin and wire order."""
        g = self.groups[w.id]
        line.wire = w
        taken.add(w.id)
        met = {cid for v in g for cid in (v.from_connector, v.to_connector) if cid in self.splices}
        free = [
            (far_rank[cid], _nat(pin), k, cid, pin, v)
            for k, v in enumerate(g)
            for cid, pin in ((v.from_connector, v.from_pin), (v.to_connector, v.to_pin))
            if cid in far_rank and pin is not None and (v.id not in taken or v is w)
        ]
        best = min(free, key=lambda f: f[:3]) if free else None
        if met:
            line.joint = " + ".join(sorted(met, key=_nat))
            if best is not None:
                line.second = best[5]
                taken.add(best[5].id)
        if best is not None:
            line.end = (best[3], best[4], best[5])

    def _far_title(self, f: ConnectorView) -> str:
        m = self.mates[f.id]
        return f"{m.device}-{m.plug}" if self.by_device else f.id

    def _side_text(self, cs: list[ConnectorView]) -> str:
        """The text of one side of the title."""
        return " + ".join(
            self.mates[c.id].device if self.con_of(c) is not None and self.by_device else c.id
            for c in cs
        )

    def _title(self) -> None:
        """H8, a text: no formula in the heading rows (LibreOffice shows 0 for it, VIS4-02)."""
        e = self.e
        near_t = self._side_text(self.near)
        far_t = self._side_text(self.far)
        value = f"Harness {e.cells[5, 7][0]}-{self.view.name}: {near_t}"
        if far_t:
            value += f" <–> {far_t}"
        e.set(7, 7, value)
        e.sizes[7, 7] = 14

    # ---- the near blocks

    def _near_block(self, n: int, row: int, c: ConnectorView, lines: list[_Line]) -> int:
        """The block of the near connector `c` from `row` (the `n`-th block); the next row."""
        con = self.con_of(c)
        top = self._block_head(n, row, c, con)
        first_pin = top + 1
        above = ""
        for k, line in enumerate(lines):
            # a run of rows into one joint names it on its first row; a row with no wire after
            # the joint names it always
            name = line.joint and (line.second is None or line.joint != above)
            self._pin_line(first_pin + k, c, con, line, bool(name))
            above = line.joint
        last = first_pin + max(len(lines), 1) - 1
        self.e.blocks.append((row, last))
        if lines:
            self.wire_ranges.append((first_pin, last, True))
            self.pin_rows.extend(range(first_pin, first_pin + len(lines)))
            self._block_conditions(first_pin, last)
        return last + 2

    def _block_head(self, n: int, row: int, c: ConnectorView, con: _Con | None) -> int:
        """The name, the part link, the ICD, the two side titles and the column heads of a
        block; the row of the heads."""
        e, view, mates = self.e, self.view, self.mates
        mate = mates.get(c.id)
        e.set(row, 1, f"{mate.device}-{mate.plug}" if mate and self.by_device else c.id)
        e.sizes[row, 1] = 14
        link = _link_of(view, c)
        if link:
            e.set(row + 1, 7, f"Part link: {link}")
        if con is not None and c.meta.icd_doc:
            e.set(row + 2, 1, str(c.meta.icd_doc))
        if con is not None:
            e.set(row + 3, 5, "Device Side")
            e.set(row + 4, 1, f"Data from {con.want.name}")
            e.set(row + 4, 5, con.description, _far_ref(con.want.name, 10, 1))
        e.set(row + 3, 7, "Harness Side")
        self._head(row + 4, 7, c)
        if self.far:  # the head of each far connector over its pin column (R111)
            e.set(row + 3, self.far_at[self.far[0].id], "Harness Side")
            for f in self.far:
                self._head(row + 4, self.far_at[f.id], f)
                e.wrapped.add((row + 4, self.far_at[f.id]))  # it stays in its column
        top = row + 5
        if con is not None:
            for k, t in enumerate(DEVICE_HEAD):
                self.wide(top, 1 + k, t)
            if con.face is not None:
                self.wide(top, 0, "Pin row")
        for k, t in enumerate(SIDE_HEAD):
            self.wide(top, 7 + k, t)
        self.heads.append(top)
        for f in self.far:
            fcon = self.con_of(f)
            self.wide(top, self.far_at[f.id], f"Pinout (of {mates[f.id].device if fcon else f.id})")
            if n == 0 and fcon is not None:
                col = self.group_at[f.id]
                e.set(top - 3, col, self._far_title(f))
                e.sizes[top - 3, col] = 14
                e.set(top - 2, col, "Device Side")
                e.set(top - 1, col, f"Data from {fcon.want.name}")
                for k, t in enumerate(CON_HEAD):
                    self.wide(top, col + k, t)
        return top

    def _head(self, r: int, col: int, c: ConnectorView) -> None:
        """The head of connector `c` at (r, col): its plan label, else TYPE [HARNESS:DEVICE:
        CONNECTOR] as a formula over its CON sheet, else TYPE [HARNESS:ID]."""
        e, view, mate, con = self.e, self.view, self.mates.get(c.id), self.con_of(c)
        typ = " ".join(x for x in (c.type, c.subtype) if x) or TO_FILL
        if c.id not in self.labels:  # once per connector: it heads a column in every block
            self.labels[c.id] = label_of(view, c)
        label = self.labels[c.id]
        if label:
            e.set(r, col, label)
        elif con is not None and mate is not None:
            e.set(
                r, col, f"{typ} [{view.name}:{mate.device}:{mate.plug}]",
                '"' + (typ + " [").replace('"', '""') + '"&[.N6]&":"&'
                + _far_ref(con.want.name, 0, 1) + '&":"&' + _far_ref(con.want.name, 1, 1) + '&"]"',
            )  # fmt: skip
        else:
            e.set(r, col, f"{typ} [{view.name}:{c.id}]")

    def _pin_line(
        self, r: int, c: ConnectorView, con: _Con | None, line: _Line, name: bool
    ) -> None:
        """Row `r` of a near pin: the device side, the harness side, the joint, the wire after
        it and the far end."""
        e = self.e
        p = line.pin
        if line.boxed and con is not None:
            at, five = con.row[p], con.five[p]
            e.set(r, 1, five[0], _far_ref(con.want.name, at, 0))
            for j in range(1, 5):
                self.copy(r, 1 + j, five[j], _far_ref(con.want.name, at, j))
            if con.face is not None:
                self.copy(r, 0, con.face[p], _far_ref(con.want.name, at, 5))
            if not line.wired:
                if not self.noted:
                    e.set(r, 8, "Not connected pins will be marked yellow")
                    self.noted = True
                return
            e.set(r, 7, five[0], _ref(r, 1))
            self.copy(r, 8, five[1], _ref(r, 2))
            self.copy(r, 9, five[2], _ref(r, 3))
            self.copy(r, K_LEVEL, five[3], _ref(r, 4))
        else:
            e.set(r, 7, _pin_cell(p))
            if _function(c, p):
                e.set(r, 8, _function(c, p))
            word = _word(c, p)
            if word:
                e.set(r, 9, word)
            if c.pin(p).level:
                e.set(r, K_LEVEL, str(c.pin(p).level))
        w = line.wire
        if w is None:
            return
        e.given(r, K_COLOR, _colour(w.colour), "Color")
        if _spliced(c):
            self.lead_at.append((r, LEAD_AT[0], c, p))
        shown = self.wire_cells(r, w)
        if name:
            e.set(r, K_JOINT, line.joint)
        typed_at = K_TYPE
        if line.second is not None:
            e.given(r, K2_COLOR, _colour(line.second.colour), "Color")
            shown = self.wire_cells(r, line.second, K2_TYPE, K2_SHIELD, K2_LENGTH)
            typed_at = K2_TYPE
        if line.end is None:
            return
        cid, pin, v = line.end
        e.set(r, self.far_at[cid], _pin_cell(pin))
        e.set(r, K_FAR_TYPE, shown, _ref(r, typed_at))
        e.given(r, K_FAR_COLOR, _colour(v.colour), "Color")
        if _spliced(self.by_id[cid]):
            self.lead_at.append((r, LEAD_AT[1], self.by_id[cid], pin))
        fcon = self.con_of(self.by_id[cid])
        if fcon is not None and pin in fcon.five:
            self.copy(r, K_FAR_DIR, fcon.five[pin][2], _far_ref(fcon.want.name, fcon.row[pin], 2))
            self.copy(r, K_FAR_FN, fcon.five[pin][1], _far_ref(fcon.want.name, fcon.row[pin], 1))
        else:
            word, fn = self.far_words(cid, pin)
            if word:
                e.set(r, K_FAR_DIR, word)
            if fn:
                e.set(r, K_FAR_FN, fn)
        self.group(r, cid, pin)

    def _block_conditions(self, first_pin: int, last: int) -> None:
        """The conditional styles of a block: GND against PWR, and the two search boxes."""
        e, name = self.e, self.name
        for col in (9, K_FAR_DIR):
            a, b = _ref(first_pin, 9), _ref(first_pin, K_FAR_DIR)
            pa = f'OR({a}="PWR";{a}="PWR-IN";{a}="PWR-OUT")'
            pb = f'OR({b}="PWR";{b}="PWR-IN";{b}="PWR-OUT")'
            gnd = f'OR(AND({a}="GND";{pb});AND({b}="GND";{pa}))'
            for x in range(first_pin, last + 1):
                e.conditions.setdefault((x, col), set()).add(
                    (gnd, f"{_quoted(name)}.{_a(first_pin, col)}")
                )
        for col in (8, 12):
            box = f"[.${_col(col)}$3]"
            search = f'IF({box}="";0;ISNUMBER(SEARCH({box};{_ref(first_pin, col)})))'
            for x in range(first_pin, last + 1):
                e.conditions.setdefault((x, col), set()).add(
                    (search, f"{_quoted(name)}.{_a(first_pin, col)}")
                )

    # ---- the further wires, the sums and the reference pinouts

    def _further_wires(self, row: int, further: list[WireView]) -> int:
        """The table of the wires that no near row takes, from `row`; the next row."""
        if not further:
            return row
        e = self.e
        e.set(row, 7, "Further wires")
        for col, t in ((7, "Wire"), (8, "From"), (9, "To"), (10, "Color"), (11, "Cable / Type"),
                       (12, "Shielding / (Grouping)"), (13, LENGTH_HEAD)):  # fmt: skip
            self.wide(row + 1, col, t)
        self.further_heads = row + 1
        start = row + 2
        for k, w in enumerate(further):
            r = start + k
            e.set(r, 7, w.id)
            e.set(
                r, 8, "open end" if w.from_connector is None else f"{w.from_connector}.{w.from_pin}"
            )
            e.set(r, 9, "open end" if w.to_connector is None else f"{w.to_connector}.{w.to_pin}")
            e.given(r, 10, _colour(w.colour), "Color")
            if any(_spliced(self.by_id.get(x or "")) for x in (w.from_connector, w.to_connector)):
                self.further_lead.append((r, w))
            self.wire_cells(r, w)
        self.wire_ranges.append((start, start + len(further) - 1, False))
        return start + len(further) + 1

    def _sums(self, row: int) -> tuple[int, int]:
        """The total length of each cable type from `row`; its first and its last row."""
        e = self.e
        sums = row
        e.set(row, 7, "Total length of each cable type")
        for col, t in ((7, "No."), (8, "Part No."), (13, "Total length [mm]")):
            self.wide(row + 1, col, t)
        r = row + 1
        for t in self.types:
            n = self.number[t]
            r += 1
            total, missing = Fraction(0), 0
            for a, b, near in self.wire_ranges:
                for x in range(a, b + 1):
                    for tc, lc in ((11, 13), (16, 17)) if near else ((11, 13),):
                        if e.cells.get((x, tc), ("", ""))[0] != n or (x, lc) not in e.cells:
                            continue
                        got = e.cells[x, lc][0]
                        if isinstance(got, str):
                            missing += 1
                        else:
                            total += Fraction(repr(got))
            e.set(r, 7, n)
            e.set(r, 8, t)
            wires_in = self.per[t]
            if isinstance(wires_in, str) or missing:
                e.given(r, 13, None, "Total length [mm]")
            else:
                whole = float(total / Fraction(repr(wires_in)))
                shown: Value = int(whole) if whole.is_integer() else round(whole, 9)
                terms = "+".join(
                    f"SUMIF([.{t}{a + 1}:.{t}{b + 1}];[.H{r + 1}];[.{n_}{a + 1}:.{n_}{b + 1}])"
                    for a, b, near in self.wire_ranges
                    for t, n_ in ((("L", "N"), ("Q", "R")) if near else (("L", "N"),))
                )
                e.set(r, 13, shown, f"({terms})/[.R{self.type_row[t] + 1}]")
            if missing:
                e.set(r, 14, f"{missing} wire{'s' if missing != 1 else ''} without a length")
            e.set(self.type_row[t], 19, e.cells[r, 13][0], f"[.N{r + 1}]")
        return sums, r

    def _reference_pinouts(self, sums: int, end: int) -> int:
        """The reference pinout of each far box connector, next to the sums; the last row."""
        e, pin_rows = self.e, self.pin_rows
        for f in self.far:
            if f.id not in self.group_at:
                continue
            col, con = self.group_at[f.id], self.con_of(f)
            assert con is not None
            e.set(sums, col, self._far_title(f))
            e.sizes[sums, col] = 14
            if f.meta.icd_doc:
                e.set(sums + 1, col, str(f.meta.icd_doc))
            # the line of the team template over the reference pinout (R111)
            mate = self.mates[f.id]
            source = self.view.connector(mate.source)  # the connector the CON sheet shows
            order = (
                "the pin order of the ICD (sidecar icd_order)"
                if source is not None and source.meta.icd_order
                else "the pin order of the harness (no ICD pin order given, sidecar icd_order)"
            )
            e.set(sums + 2, col, f"{mate.device} Reference Pinout Sorted from Source: {order}")
            e.set(sums + 3, col, f"Data from {con.want.name}")
            for k, t in enumerate((*CON_HEAD, "Used in Row")):
                self.wide(sums + 4, col + k, t)
            lo, hi = (pin_rows[0], pin_rows[-1]) if pin_rows else (0, -1)
            first_at: dict[tuple[int, Value], int] = {}
            for x in range(lo, hi + 1):
                held = e.cells.get((x, col))
                if held is not None and held[0] != "":
                    first_at.setdefault(_match_key(held[0]), x)
            r = sums + 4
            for p in con.row:
                r += 1
                five = con.five[p]
                e.set(r, col, five[0], _far_ref(con.want.name, con.row[p], 0))
                for j in range(1, 5):
                    self.copy(r, col + j, five[j], _far_ref(con.want.name, con.row[p], j))
                if hi < lo:
                    continue
                seen = first_at.get(_match_key(five[0]))
                m = f"MATCH({_ref(r, col)};[.{_a(lo, col)}:.{_a(hi, col)}];0)"
                e.set(r, col + 5, "" if seen is None else seen + 1, f'IF(ISNA({m});"";{m}+{lo})')
            end = max(end, r)
        return end


def _harness(
    view: HarnessView,
    name: str,
    mates: dict[str, _Mate],
    cons: dict[str, _Con],
    overview: str | None = None,
) -> Expect:
    return _HarnessSheet(view, name, mates, cons, overview).build()
