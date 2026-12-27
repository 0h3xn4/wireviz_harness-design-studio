# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R232: the Wires table of a big harness sizes its columns from its widest texts only
(`widest_hint`), to the same widths as Qt, which asked the model for every role of 1,000 rows
of each column when a harness of 1,244 wires opened (0.6 s). EXAMPLE data only."""

from __future__ import annotations

import random
from typing import Any

import pytest
from PySide6.QtWidgets import QTableView

from hds.gui.cell_table import MANY_ROWS
from hds.gui.commands import DocStore
from hds.gui.wires_table import COLUMNS, WiresTable
from hds.yaml_writer import HarnessDoc


def _wires(count: int) -> Any:
    pick = random.Random(count)

    def edit(doc: HarnessDoc) -> None:
        for part in range(0, count, 500):  # a range names up to 1,000 pins
            pins = min(500, count - part)
            a, b = f"X{part // 250 + 1}", f"X{part // 250 + 2}"
            doc.add_connector(a, f"1-{pins}")
            doc.add_connector(b, f"1-{pins}")
            for n in range(1, pins + 1):
                colour = pick.choice(["RD", "BK", "WH", "GNYE", None])
                signal = "".join(pick.choice("AbcWIil_9") for _ in range(pick.randrange(0, 20)))
                doc.add_wire((a, str(n)), (b, str(n)), colour=colour, signal=signal or None)
        last = doc.wires()[-1]  # the widest text, past the first 1,000 rows
        doc.set_wire(last.cable, last.wire, signal="W" * 40)

    return edit


@pytest.mark.parametrize("shown", [False, True])
@pytest.mark.parametrize("count", [MANY_ROWS - 2, MANY_ROWS, 1100])
def test_the_columns_of_a_big_wires_table_are_as_wide_as_qt_makes_them(
    qtbot: Any, store: DocStore, count: int, shown: bool
) -> None:
    store.apply("set up", _wires(count))
    table = WiresTable(store)
    assert table.model.rowCount() == count + 1  # and the row of a new wire
    qtbot.addWidget(table)
    view = table.view
    if shown:
        table.resize(700, 400)
        table.show()
        qtbot.waitExposed(table)

    def same() -> None:
        for column in range(table.model.columnCount()):
            expected = QTableView.sizeHintForColumn(view, column)
            assert view.sizeHintForColumn(column) == expected, (count, column)

    same()
    view.scrollTo(table.model.index(count // 2, 0))
    same()
    first = store.doc.wires()[0]
    store.apply("length", lambda d: d.set_wire(first.cable, first.wire, length="1234.5 mm"))
    assert table.model.shown(0, COLUMNS.index("Length"))  # a Length shown
    same()
