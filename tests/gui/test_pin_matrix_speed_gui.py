# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R-PERF-81 (LAG2-06): the Pin matrix tab of a big harness. A harness of `IN_WINDOW_WIRES`
wires or more is read in a worker thread, after the table is painted: the window is not held
while WireViz parses it (0.15-0.2 s at each switch to the tab after a change of a harness of
1,244 wires), and the rows are the same. The columns of 200 or more rows are sized from their
widest texts, to the same widths as Qt (the first switch took 1.1-1.4 s). EXAMPLE data only."""

from __future__ import annotations

import sys
import threading
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtWidgets import QTableView

from hds.adapter import view_of
from hds.gui import pin_matrix_tab
from hds.gui import strings as S
from hds.gui.commands import DocStore
from hds.gui.pin_matrix_tab import IN_WINDOW_WIRES, PinMatrixTab, wire_count, without_pictures
from hds.pin_matrix import pin_matrix
from hds.yaml_writer import HarnessDoc

ROOT = Path(__file__).resolve().parents[2]


def _large(tmp_path: Path, units: int, cables: int) -> Path:
    sys.path.insert(0, str(ROOT / "tools"))
    try:
        import make_large_harness as gen
    finally:
        sys.path.remove(str(ROOT / "tools"))
    out = tmp_path / "large.yml"
    gen.write(out, units, cables, meta=True)
    return out


def _expected(doc: HarnessDoc) -> Any:
    return pin_matrix(view_of(without_pictures(doc.data), doc.meta))


@pytest.fixture
def readers(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """The threads that read a Pin matrix, in order."""
    seen: list[int] = []
    real = pin_matrix_tab.read_matrix

    def counted(doc: HarnessDoc) -> Any:
        seen.append(threading.get_ident())
        return real(doc)

    monkeypatch.setattr(pin_matrix_tab, "read_matrix", counted)
    return seen


def test_a_big_harness_is_read_beside_the_window(
    qtbot: Any, tmp_path: Path, readers: list[int]
) -> None:
    store = DocStore()
    store.open(_large(tmp_path, 10, 30))
    assert wire_count(store.doc) >= IN_WINDOW_WIRES
    tab = PinMatrixTab(store)
    qtbot.addWidget(tab)
    tab.resize(1000, 600)
    tab.show()
    qtbot.waitUntil(lambda: not tab.reading, timeout=30_000)
    assert readers and threading.get_ident() not in readers
    assert tab.model.matrix == _expected(store.doc) and tab.model.rowCount() > 0
    assert tab.note.text() == S.PIN_MATRIX_TEXT
    # a change while the tab shows: the last rows stay and the note says they are read again
    cid = next(iter(store.doc.connectors))
    store.apply("signal", lambda d: d.set_signal(cid, "1", "EX_A"))
    tab.refresh()
    assert tab.reading and tab.note.text() == S.PIN_MATRIX_READING_OLD
    # another change before the reading came back: the newest document is shown
    store.apply("signal", lambda d: d.set_signal(cid, "1", "EX_B"))
    tab.refresh()
    tab.wait()
    qtbot.waitUntil(lambda: not tab.reading, timeout=30_000)
    assert tab.model.matrix == _expected(store.doc)
    assert any("EX_B" in row.cells for row in tab.model.matrix.rows)
    assert threading.get_ident() not in readers


def test_a_small_harness_is_read_at_once(qtbot: Any, readers: list[int]) -> None:
    store = DocStore()

    def edit(doc: HarnessDoc) -> None:
        doc.add_connector("J1", "1-3")
        doc.add_connector("J2", "1-3")
        doc.add_wire(("J1", "1"), ("J2", "1"))

    store.apply("set-up", edit)
    tab = PinMatrixTab(store)
    qtbot.addWidget(tab)
    tab.refresh()
    assert not tab.reading and readers == [threading.get_ident()]
    assert tab.model.matrix == _expected(store.doc)


@pytest.mark.parametrize("shown", [False, True])
def test_the_columns_of_a_big_pin_matrix_are_as_wide_as_qt_makes_them(
    qtbot: Any, tmp_path: Path, shown: bool
) -> None:
    store = DocStore()
    store.open(_large(tmp_path, 10, 30))
    tab = PinMatrixTab(store)
    qtbot.addWidget(tab)
    tab.resize(1000, 600)
    if shown:
        tab.show()
        qtbot.waitExposed(tab)
    tab.refresh()
    tab.wait()
    view = tab.view
    assert view.model().rowCount() >= pin_matrix_tab.MANY_ROWS
    assert view.columnSpan(0, 0) > 1  # the heading row of a block spans the table
    head = view.model().index(0, 0)  # and it is wider than the first column
    assert len(view.model().data(head)) > 40
    for scroll in (0, view.model().rowCount() // 2):
        view.scrollTo(view.model().index(scroll, 0))
        for column in range(view.model().columnCount()):
            got, qt = view.sizeHintForColumn(column), QTableView.sizeHintForColumn(view, column)
            assert got == qt
