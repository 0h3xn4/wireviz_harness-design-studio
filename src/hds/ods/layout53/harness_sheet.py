# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The harness sheet (named after the harness): a row per near pin with the wire it takes and the
far end, the connector blocks and the whole sheet (`_HarnessSheet.build`), on the frame of
`hds.ods.layout53.sheet_frame`."""

from __future__ import annotations

from collections.abc import Sequence

from hds.adapter import ConnectorView, WireView
from hds.ods.layout53.base import (
    BOLD,
    BOX,
    COL_A,
    COL_B,
    COL_C,
    COL_D,
    COL_E,
    COL_F,
    COL_H,
    COL_I,
    COL_J,
    COL_K,
    COL_L,
    COL_M,
    COL_N,
    COL_O,
    COL_P,
    COL_Q,
    COL_R,
    COL_S,
    COL_T,
    COL_U,
    COL_V,
    COL_W,
    COL_X,
    COL_Y,
    DEVICE_HEAD,
    FILL,
    GREY,
    HARNESS_HEAD,
    HARNESS_HEADING,
    HARNESS_HEIGHT_MM,
    HARNESS_PAPER,
    HARNESS_WIDTH_MM,
    HEAD,
    HEAD_WRAP,
    LEAD_FAR,
    LEAD_NEAR,
    LENGTH_HEAD,
    LENGTH_NOTE,
    NOT_CONNECTED_TEXT,
    NOTE,
    OVERVIEW_LINE,
    OVERVIEW_ROW,
    PIN_HEAD,
    PIN_ROW_HEAD,
    RED_BOLD,
    SEARCH_LABEL,
    SEARCH_ROW,
    SEARCH_TEXT,
    TITLE,
    TYPED,
    YELLOW,
    Open,
    Value,
    _addr,
    _here,
    _is_power,
    _meta_text,
    _text,
    _there,
    cell_value,
    direction_word,
    pin_function,
    version_heading,
)
from hds.ods.layout53.connector_sheets import (
    ConSheet,
    _copy,
    _ends,
    _Far,
    _Row,
    connector_type,
    icd_pins,
    length_mm,
    reached_pins,
    row_order,
    shielding,
)
from hds.ods.layout53.sheet_frame import _end_text, _HarnessFrame, _part_link
from hds.ods.odf import Cell, Condition, Page, Sheet, Style, column
from hds.ods.plan import (
    DOT,
    TO_FILL,
    connector_label,
    fitted_heights,
    page_breaks,
    print_scale,
    row_heights,
)
from hds.pigtail import colour_text
from hds.pin_rows import natural_key


class _HarnessSheet(_HarnessFrame):
    """The harness sheet: the pin rows of each connector block on the frame."""

    def near_rows(self, c: ConnectorView) -> list[_Row]:
        """The pins of the box connector (with a row layout: row by row, then the pins in no
        row), then each pin of the connector with a wire that the box connector lacks; without
        a box connector, the pins of the connector (in the order of its row layout, if any)."""
        con = self.con_of(c)
        if con is None:
            pins = icd_pins(c) or row_order(c) or c.pins
            return [_Row(c, p, False, bool(self.attached.get((c.id, p)))) for p in pins]
        rows = [
            _Row(c, p, True, bool(self.attached.get((c.id, p)))) for p in (con.order or con.pins)
        ]
        rows += [
            _Row(c, p, False, True)
            for p in c.pins
            if p not in con.pins and self.attached.get((c.id, p))
        ]
        return rows

    def assign(self, blocks: list[tuple[ConnectorView, list[_Row]]]) -> list[WireView]:
        """The wire of each near row and the far pin it reaches; the further wires.

        A wire straight to a far pin is the row's only wire. A wire into a joint (a group of
        wires joined at splices) names the splices of its group, and takes the first wire of the
        group to a far pin (far connector order, then pin, then wire order) that no row has
        taken yet: the wire after the joint. A row that finds none has no far end."""
        far = {c.id: (n, c) for n, c in enumerate(self.sides.far)}
        on_row: set[str] = set()
        for c, rows in blocks:
            for row in rows:
                for w in self.attached.get((c.id, row.pin), []):
                    if w.id in on_row:
                        continue
                    group = self.joined[w.id]
                    if not any(p[0] in far for p in reached_pins(group, self.splices)):
                        continue
                    row.wire = w
                    joints = sorted(
                        {cid for x in group for cid, _ in _ends(x) if cid in self.splices},
                        key=natural_key,
                    )
                    ends = [
                        (far[cid][0], natural_key(pin), n, far[cid][1], pin, x)
                        for n, x in enumerate(group)
                        for cid, pin in _ends(x)
                        if cid in far and pin is not None and x.id not in on_row
                    ]
                    on_row.add(w.id)
                    if not joints:  # straight to the far pin
                        _, _, _, fc, pin, x = min(ends, key=lambda e: e[:3])
                        row.far = ((fc, pin, x),)
                        break
                    row.joint = " + ".join(joints)
                    if ends:
                        _, _, _, fc, pin, x = min(ends, key=lambda e: e[:3])
                        row.second, row.far = x, ((fc, pin, x),)
                        on_row.add(x.id)
                    break
        return [w for w in self.wires if w.id not in on_row]

    def build(self, layout: bool = True) -> tuple[Sheet, list[Open]]:
        """The sheet and its open values; without `layout`, no page breaks and no row heights
        (`front_sheets`)."""
        self.fill()
        return self.sheet(layout), self.g.open_values()

    def open_count(self) -> int:
        """The number of open values of the sheet, without making the sheet: its conditions,
        wrapped texts, column widths and cells only serve the plan file (R231)."""
        self.fill()
        if self.leads:
            self.insert_leads([], [16.0] * (self.last_col + 1))
        return len(self.g.open)

    def fill(self) -> None:
        """The cells and open values of the sheet, before its leads (`build`)."""
        g, view = self.g, self.view
        title = _meta_text(view, "title")
        g.given(5, COL_H, title, "Title (WireViz metadata: title)", BOLD)
        g.put(5, COL_N, view.name, BOLD)
        g.put(5, COL_V, version_heading(view), BOLD)
        marks = self.head_marks()
        if marks:
            g.put(5, COL_Y, marks, RED_BOLD)
        if self.overview:
            g.put(OVERVIEW_ROW, COL_H, OVERVIEW_LINE.format(file=self.overview), NOTE)
        g.put(8, COL_H, LENGTH_NOTE, NOTE)
        for col in (COL_I, COL_M):
            g.put(SEARCH_ROW - 1, col, SEARCH_LABEL, BOLD)
            g.put(SEARCH_ROW, col, SEARCH_TEXT, TYPED)
        row = self.part_tables(9)
        blocks = [(c, self.near_rows(c)) for c in self.sides.near]
        further = self.assign(blocks)
        self.title(7)
        for n, (c, rows) in enumerate(blocks):
            row = self.block(row, c, rows, first=n == 0)
        if further:
            row = self.further(row, further)
        sums = row
        last = self.sums(sums)
        for far in self.far:
            last = max(last, self.reference(sums, far))
        self._last = last

    def sheet(self, layout: bool) -> Sheet:
        """The sheet of the cells of `fill`, with its leads, conditions and widths."""
        g, view, last = self.g, self.view, self._last
        blocks = [(c, ()) for c in self.sides.near]
        conditions = []
        for first, end in self.block_rows:
            a, b = _here(first, COL_J), _here(first, COL_W)
            gnd = f'OR(AND({a}="GND";{_is_power(b)});AND({b}="GND";{_is_power(a)}))'
            for col in (COL_J, COL_W):
                conditions.append(
                    Condition(f"{_addr(first, col)}:{_addr(end, col)}", gnd, RED_BOLD)
                )
            for col in (COL_I, COL_M):
                box = f"[.${column(col)}${SEARCH_ROW + 1}]"
                search = f'IF({box}="";0;ISNUMBER(SEARCH({box};{_here(first, col)})))'
                conditions.append(
                    Condition(f"{_addr(first, col)}:{_addr(end, col)}", search, RED_BOLD)
                )
        faced = any((con := self.con_of(c)) is not None and con.pin_rows is not None
                    for c, _ in blocks)  # fmt: skip
        widths: list[float] = [16 if faced else 6, 16, 36, 16, 16, 40, 4]
        widths += [16, 36, 16, 22, 16, 22, 16]  # the harness side up to its Length
        widths += [16, 22, 16, 16, 22]  # Solder / Connection and the wire after it
        widths += [16, 16, 22, 16, 36]  # Level and the far end
        widths += [22] * max(len(self.far), 1) + [4]
        for far in self.far:
            if far.group_col is not None:
                widths += [16, 36, 16, 16, 40, 16, 4]
        if self.leads:
            conditions = self.insert_leads(conditions, widths)
        self.wrap_cells()
        self.fit_columns(widths)
        cells = g.rows()
        scale = print_scale(widths[COL_H : self.last_col + 1], HARNESS_WIDTH_MM)
        sheet = Sheet(
            self.name,
            cells,
            widths=tuple(widths),
            page=Page(HARNESS_PAPER, True, scale, f"{view.name}{DOT}{self.name}"),
            print_range=f"H6:{_addr(last, self.last_col)}",
            conditions=tuple(conditions),
            repeat_rows=HARNESS_HEADING,
            breaks=self.breaks(cells, widths, scale) if layout else (),
            heights=fitted_heights(cells, widths, HARNESS_HEADING[1] + 1) if layout else (),
        )
        return sheet

    def breaks(
        self, cells: Sequence[Sequence[Cell | None]], widths: Sequence[float], scale: int
    ) -> tuple[int, ...]:
        """The page breaks of the sheet: before a connector block that does not fit."""
        heights = row_heights(cells, widths)
        return page_breaks(heights, HARNESS_HEADING, self.blocks, scale, HARNESS_HEIGHT_MM)

    def block(self, row: int, c: ConnectorView, rows: list[_Row], first: bool) -> int:
        """One near connector: its heading rows, then one row per pin; the next free row."""
        g, view = self.g, self.view
        con = self.con_of(c)
        g.put(row, COL_B, self.block_name(c), TITLE)
        link = _part_link(view, c)
        if link:
            g.put(row + 1, COL_H, f"Part link: {link}", Style())
        if con is not None and c.meta.icd_doc:
            g.put(row + 2, COL_B, str(c.meta.icd_doc), Style())
        if con is not None:
            g.put(row + 3, COL_F, "Device Side", BOLD)
            g.put(row + 4, COL_B, f"Data from {con.name}", Style())
            g.put(row + 4, COL_F, con.description, Style(), _there(con.name, 10, 1))
        g.put(row + 3, COL_H, "Harness Side", BOLD)
        g.put(row + 4, COL_H, *self.head_label(c))
        if self.far:  # the far connectors' heads over their pin columns (R111)
            g.put(row + 3, self.far[0].pin_col, "Harness Side", BOLD)
            for far in self.far:
                value, _style, formula = self.head_label(far.connector)
                g.put(row + 4, far.pin_col, value, HEAD_WRAP, formula)
        head = row + 5
        if con is not None:
            for n, text in enumerate(DEVICE_HEAD):
                g.put(head, COL_B + n, text, HEAD)
            if con.pin_rows is not None:
                g.put(head, COL_A, PIN_ROW_HEAD, HEAD)
        for n, text in enumerate(HARNESS_HEAD):
            g.put(head, COL_H + n, text, HEAD)
        self.head_rows.append(head)
        for far in self.far:
            of = far.con.device if far.con is not None else far.connector.id
            g.put(head, far.pin_col, f"Pinout (of {of})", HEAD)
            if first and far.con is not None and far.group_col is not None:
                g.put(head - 3, far.group_col, self.block_name(far.connector), TITLE)
                g.put(head - 2, far.group_col, "Device Side", BOLD)
                g.put(head - 1, far.group_col, f"Data from {far.con.name}", Style())
                for n, text in enumerate(PIN_HEAD):
                    g.put(head, far.group_col + n, text, HEAD)
        start = head + 1
        before = ""  # the joint of the row above: a run into one joint names it once
        for n, r in enumerate(rows):
            named = bool(r.joint) and (r.second is None or r.joint != before)
            self.pin_row(start + n, r, con, named)
            before = r.joint
        end = start + max(len(rows), 1) - 1
        self.blocks.append((row, end))
        if rows:
            self.block_rows.append((start, end))
            self.wire_rows.append((start, end, True))
            self.harness_rows += range(start, start + len(rows))
        return end + 2

    def head_label(self, c: ConnectorView) -> tuple[Value, Style, str]:
        """The head of a connector over its pin column (the value, its style and its formula):
        the connector label of the plan (R100), as on Labels and the canvas; else TYPE
        [HARNESS:DEVICE:CONNECTOR] as in 5.3 (a formula over its CON sheet); else TYPE
        [HARNESS:ID]. A near block has it over the harness side, and each far connector over
        its far pin column (R111). Worked out once per connector: a far connector heads one column
        in every block, and the label reads all the wires."""
        if c.id not in self.heads:
            self.heads[c.id] = self._head_label(c)
        return self.heads[c.id]

    def _head_label(self, c: ConnectorView) -> tuple[Value, Style, str]:
        view, box, con = self.view, self.box.get(c.id), self.con_of(c)
        ctype = connector_type(c)
        label = connector_label(view, c)
        if label:
            return label, BOLD, ""
        if box is not None and con is not None:
            value = f"{ctype} [{view.name}:{con.device}:{box.connector}]"
            formula = (
                f'{_text(ctype + " [")}&{_here(5, COL_N)}&":"&{_there(con.name, 0, 1)}'
                f'&":"&{_there(con.name, 1, 1)}&"]"'
            )
            return value, BOLD, formula
        return f"{ctype} [{view.name}:{c.id}]", BOLD, ""

    def pin_row(self, row: int, r: _Row, con: ConSheet | None, named: bool = False) -> None:
        """One near pin row; `named`: the row names its joint in Solder / Connection."""
        g = self.g
        pin, w = r.pin, r.wire
        if r.box_pin and con is not None:
            pr, vals = con.pins[pin], con.values[pin]
            g.put(row, COL_B, vals[0], GREY, _there(con.name, pr, 0))
            for n in range(1, 5):
                g.put_cell(row, COL_B + n, _copy(vals[n], _there(con.name, pr, n)))
            if con.pin_rows is not None:
                g.put_cell(row, COL_A, _copy(con.pin_rows[pin], _there(con.name, pr, COL_F)))
            if not r.wired:
                self.yellow_rows.append(row)
                for col in range(COL_H, self.last_col + 1):
                    g.put(row, col, "", YELLOW)
                if not self.noted:
                    g.put(row, COL_I, NOT_CONNECTED_TEXT, YELLOW)
                    self.noted = True
                return
            g.put(row, COL_H, vals[0], BOX, _here(row, COL_B))
            g.put_cell(row, COL_I, _copy(vals[1], _here(row, COL_C)))
            g.put_cell(row, COL_J, _copy(vals[2], _here(row, COL_D)))
            g.put_cell(row, COL_T, _copy(vals[3], _here(row, COL_E)))
        else:
            c = r.connector
            g.put(row, COL_H, cell_value(pin))
            if pin_function(c, pin):
                g.put(row, COL_I, pin_function(c, pin))
            word = direction_word(c, pin)
            if word:
                g.put(row, COL_J, word)
            if c.pin(pin).level:
                g.put(row, COL_T, str(c.pin(pin).level))
        if w is None:
            return
        g.given(row, COL_K, colour_text(w.colour), "Color")
        if self.spliced_end(r.connector):
            self.lead_cells.append((row, LEAD_NEAR, r.connector, pin))
        kind = self.wire_cells(row, w)
        if named:
            g.put(row, COL_O, r.joint)
        if r.second is not None:  # the wire after the joint: its own colour, type and length
            v = r.second
            g.given(row, COL_P, colour_text(v.colour), "Color")
            kind = self.wire_cells(row, v, (COL_Q, COL_S, COL_R))
            source = COL_Q
        else:
            source = COL_L
        if not r.far:
            return
        far_c, far_pin, far_w = r.far[0]
        far = self.far_index[far_c.id]
        g.put(row, far.pin_col, cell_value(far_pin))
        g.put(row, COL_U, kind, FILL if kind == TO_FILL else BOX, _here(row, source))
        g.given(row, COL_V, colour_text(far_w.colour), "Color")
        if self.spliced_end(far_c):
            self.lead_cells.append((row, LEAD_FAR, far_c, far_pin))
        con_f = far.con
        if con_f is not None and far_pin in con_f.pins:
            pr, vals = con_f.pins[far_pin], con_f.values[far_pin]
            g.put_cell(row, COL_W, _copy(vals[2], _there(con_f.name, pr, 2)))
            g.put_cell(row, COL_X, _copy(vals[1], _there(con_f.name, pr, 1)))
        else:
            word, signal = self.far_words(far_c, far_pin)
            if word:
                g.put(row, COL_W, word)
            if signal:
                g.put(row, COL_X, signal)
        self.group_cells(row, far, far_pin)

    def far_words(self, c: ConnectorView, pin: str) -> tuple[str, str]:
        """The Direction word (device view) and the Function of a far pin, as values."""
        con = self.con_of(c)
        if con is not None and pin in con.values:
            vals = con.values[pin]
            return str(vals[2]), vals[1]
        return direction_word(c, pin), pin_function(c, pin)

    def group_cells(self, row: int, far: _Far, pin: str) -> None:
        """The far device side of a row: the far pin with the copies of its far `CON_...` row."""
        if far.group_col is None or far.con is None:
            return
        g, col, con = self.g, far.group_col, far.con
        if pin not in con.pins:
            g.put(row, col, cell_value(pin))
            return
        pr, vals = con.pins[pin], con.values[pin]
        g.put(row, col, vals[0])
        for n in range(1, 5):
            g.put_cell(row, col + n, _copy(vals[n], _there(con.name, pr, n)))

    def kind_or_empty(self, w: WireView) -> Value:
        return self.type_no[str(w.meta.part_id)] if w.meta.part_id else ""

    def wire_cells(
        self, row: int, w: WireView, cols: tuple[int, int, int] = (COL_L, COL_M, COL_N)
    ) -> Value:
        """Cable / Type, Shielding and Length of a wire in the columns `cols` of a row (the wire
        from the near pin, or the wire after a joint); the Cable / Type as shown."""
        g = self.g
        kind_col, shield_col, length_col = cols
        kind = self.kind_or_empty(w)
        g.given(row, kind_col, kind, "Cable / Type", TYPED)
        shield = shielding(w, self.shielded)
        if shield:
            g.put(row, shield_col, shield, TYPED)
        g.given(row, length_col, length_mm(self.view, w), LENGTH_HEAD, TYPED)
        return kind if kind != "" else TO_FILL

    def further(self, row: int, wires: list[WireView]) -> int:
        """*Further wires*: each wire that ends on no near row."""
        g = self.g
        g.put(row, COL_H, "Further wires", BOLD)
        heads = ((COL_H, "Wire"), (COL_I, "From"), (COL_J, "To"),
                 (COL_K, "Color"), (COL_L, "Cable / Type"),
                 (COL_M, "Shielding / (Grouping)"), (COL_N, LENGTH_HEAD))  # fmt: skip
        for col, text in heads:
            g.put(row + 1, col, text, HEAD)
        self.further_head = row + 1
        start = row + 2
        for n, w in enumerate(wires):
            r = start + n
            g.put(r, COL_H, w.id)
            g.put(r, COL_I, _end_text(w.from_connector, w.from_pin))
            g.put(r, COL_J, _end_text(w.to_connector, w.to_pin))
            g.given(r, COL_K, colour_text(w.colour), "Color")
            ends = [self.view.connector(cid) for cid, _ in _ends(w) if cid is not None]
            if any(c is not None and self.spliced_end(c) for c in ends):
                self.further_leads.append((r, w))
            self.wire_cells(r, w)
        self.wire_rows.append((start, start + len(wires) - 1, False))
        return start + len(wires) + 1
