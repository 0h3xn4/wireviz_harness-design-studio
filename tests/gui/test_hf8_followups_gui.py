# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The follow-ups of the HF8 fixes (FU-01 to FU-03 of ROADMAP-6.37.md) in the Workbench.

- FU-01 (rest of HF8-32): every cell editor of a `CellTable` has the name of its cell, but the
  choice box of the multiplier column of the Inspector accessories table had none: a screen
  reader user could not tell which row it edits.
- FU-02 (rest of HF8-09): the Insert entries change nothing on the connection overview, but the
  Add connector, Connect by signal names and Connect pins windows opened on the drawing and left
  open still added there. Their Add now asks the main window first, as Add solder joint does.
- FU-03 (rest of HF8-24): the Export window keeps a filled plan and writes the overview PDF
  beside it without saying that the plan does not name the overview.

Each test fails before the fix. EXAMPLE data only."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QStyleOptionViewItem, QTreeWidgetItem, QWidget
from test_export_gui import _bench, _write_results
from test_hf8_n8_gui import _overview, _state

from hds.gui import strings as S
from hds.gui.add_connector_dialog import AddConnectorDialog
from hds.gui.commands import DocStore, conn_id
from hds.gui.edit_dialogs import ConnectDialog, ConnectPinsDialog
from hds.gui.inspector import Inspector
from hds.gui.main_window import MainWindow
from hds.yaml_writer import ACCESSORY_KEYS, HarnessDoc

needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")


# ---- FU-01: the multiplier box of the accessories table has the name of its cell -----------------
def _accessory(doc: HarnessDoc) -> None:
    doc.add_connector("J1", "1-4")
    doc.set_accessory("connector", "J1", 0, "type", "Contact")


def test_the_multiplier_box_has_the_name_of_its_cell(store: DocStore) -> None:
    """Fails before: the box had no accessible name, while every other cell editor has one."""
    ins = Inspector(store)
    store.apply("set-up", _accessory)
    store.select([conn_id("J1")])
    table = ins.accessories
    assert table is not None
    column = ACCESSORY_KEYS.index("qty_multiplier")
    host = QWidget()  # the parent of the editor: it lives while the test reads it
    delegate = table.itemDelegateForColumn(column)
    assert delegate is not None
    named = delegate.createEditor(host, QStyleOptionViewItem(), table.cells.index(0, column))
    assert isinstance(named, QComboBox)
    title = S.ACCESSORY_COLUMNS[column]
    assert named.accessibleName() == S.CELL_EDITOR_NAME.format(column=title, row="Type Contact")
    # the empty row that adds one: named by its number, as `cell_table` does
    empty = delegate.createEditor(host, QStyleOptionViewItem(), table.cells.index(1, column))
    assert empty.accessibleName() == S.CELL_EDITOR_ROW.format(column=title, row=2)


# ---- FU-02: a window left open from the drawing adds nothing on the overview ---------------------
def _refused(window: MainWindow, key: str) -> None:
    what = S.OVERVIEW_REFUSED_WHAT[key]
    assert window.statusBar().currentMessage() == S.OVERVIEW_REFUSED.format(what=what)
    assert window.store.undo_stack.count() == 0 and window.store.is_saved
    assert window.harness_page.currentWidget() is window.overview


def test_an_open_add_connector_window_adds_nothing_on_the_overview(
    window: MainWindow, qtbot: Any
) -> None:
    """Fails before: Add in the window added J3 while the overview showed."""
    _overview(window, qtbot)
    window.show_overview(False)
    dialog = window.add_connector()
    assert isinstance(dialog, AddConnectorDialog)
    dialog.name.setText("J3")
    dialog.pins.setText("1-2")
    window.show_overview(True)
    before = _state(window)
    dialog.add_button.click()
    assert _state(window) == before
    _refused(window, "add_connector")
    window.show_overview(False)  # on the drawing it adds, as before
    assert dialog.submit() == "J3" and "J3" in window.store.doc.connectors


def _with_names(doc: HarnessDoc) -> bool:
    doc.add_connector("J1", "1-2")
    doc.add_connector("J2", "1-2")
    for cid in ("J1", "J2"):
        doc.set_signal(cid, "1", "SIG_A")
        doc.set_signal(cid, "2", "SIG_B")
    return True


def test_an_open_connect_window_adds_no_wires_on_the_overview(
    window: MainWindow, qtbot: Any
) -> None:
    """Fails before: Add wires in Connect by signal names wired J1 to J2 from the overview."""
    store = window.store
    assert store.apply("set-up", _with_names)
    store.undo_stack.clear()
    window.tabs.setCurrentWidget(window.harness_page)
    store.select([conn_id("J1"), conn_id("J2")])
    dialog = window.connect_by_signals()
    assert isinstance(dialog, ConnectDialog) and dialog.matches
    window.show_overview(True)
    qtbot.waitUntil(lambda: window.overview.lay is not None)
    before = _state(window)
    dialog.add_button.click()
    assert _state(window) == before
    _refused(window, "connect_signals")
    window.show_overview(False)
    item = dialog.tree.topLevelItem(0)
    assert isinstance(item, QTreeWidgetItem)
    item.setCheckState(0, Qt.CheckState.Checked)
    assert dialog.add()  # on the drawing it adds, as before


def test_an_open_connect_pins_window_adds_no_wires_on_the_overview(
    window: MainWindow, qtbot: Any
) -> None:
    """Fails before: Add wires in Connect pins wired J1 to J2 from the overview."""
    _overview(window, qtbot)
    window.show_overview(False)
    window.store.select([conn_id("J1"), conn_id("J2")])
    dialog = window.connect_pins("J1")
    assert isinstance(dialog, ConnectPinsDialog)
    dialog.to_cid.setCurrentText("J2")
    dialog.from_pins.setText("3-4")
    dialog.to_pins.setText("3-4")
    assert dialog.update_preview()
    window.show_overview(True)
    before = _state(window)
    dialog.add_button.click()
    assert _state(window) == before
    _refused(window, "connect_pins")
    window.show_overview(False)
    assert len(dialog.add()) == 2  # on the drawing it adds, as before


# ---- FU-03: the Export window says that the kept plan does not name the overview -----------------
@needs_dot
def test_the_export_window_says_the_kept_plan_does_not_name_the_overview(
    window: MainWindow, tmp_path: Path
) -> None:
    """Fails before: the window said "Plan kept" and named the overview PDF, but not that the
    plan was made without it."""
    window.open_file(_bench(tmp_path / "lead"))
    dialog = window.show_export()
    out = tmp_path / "out"
    dialog.folder.edit.setText(str(out))
    assert dialog.export(wait=True) is not None  # no overview yet
    plan = out / "bench.ods"
    _write_results(plan, ["PASS"])
    filled = plan.read_bytes()
    dialog.overview_tick.setChecked(True)
    result = dialog.export(wait=True)
    assert result is not None and result.plan_kept == 1
    assert result.unnamed_overview == "bench.overview.pdf"
    assert plan.read_bytes() == filled
    note = S.EXPORT_PLAN_NO_OVERVIEW.format(name="bench.ods", file="bench.overview.pdf")
    assert note in dialog.outcome.text()
