# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 6, batch K7 (Workbench).

HF6-08: Paste with columns refuses two pasted columns on one column of the pin table (the later
one won without a word), and a block without pin names does not put every column somewhere by
default. HF6-10: Delete with the connection overview shown deletes nothing (the overview only
reads the harness), and a deleted connector names the wires that go with it. HF6-12: typing
"14" into Inputs of Add solder joint does not raise Outputs to 2 on the first digit. HF6-22: F1
with the connection overview shown opens its part of the manual. EXAMPLE data only."""

from __future__ import annotations

from typing import Any

import pytest
from PySide6.QtWidgets import QApplication

from hds.gui import strings as S
from hds.gui.commands import DocStore, conn_id
from hds.gui.main_window import MainWindow
from hds.gui.manual_window import TAB_TOPICS
from hds.gui.pin_table import PinTableDialog, column_clash
from hds.meta import Point
from hds.yaml_writer import HarnessDoc


def _harness(doc: HarnessDoc) -> bool:
    doc.add_connector("J1", "1-4", type="EXAMPLE plug")
    doc.add_connector("J2", "1-4")
    for pin, name in (("1", "PWR_EX"), ("2", "RTN_EX"), ("3", "TM_EX")):
        doc.set_signal("J1", pin, name)
    doc.add_wire(("J1", "1"), ("J2", "1"))
    doc.add_wire(("J1", "2"), ("J2", "2"))
    doc.meta.layout["J1"] = Point(0, 0)
    doc.meta.layout["J2"] = Point(400, 0)
    return True


@pytest.fixture
def dialog(qtbot: Any, store: DocStore) -> PinTableDialog:
    store.apply("set-up", _harness)
    store.undo_stack.clear()
    d = PinTableDialog(store, "J1")
    qtbot.addWidget(d)
    d.present()
    return d


def _filled(window: MainWindow) -> MainWindow:
    assert window.store.apply("set-up", _harness)
    window.store.undo_stack.clear()
    window.tabs.setCurrentWidget(window.harness_page)
    QApplication.processEvents()
    return window


# ---- HF6-08 -------------------------------------------------------------------------------------
def test_two_columns_on_one_table_column_turn_paste_off_and_say_why(
    dialog: PinTableDialog, store: DocStore
) -> None:
    """Fails before the fix: Paste stayed on and column 3 overwrote the labels of column 2."""
    assert not dialog.paste_with_columns("1\tVBUS_A\tmain bus A\n2\tVRTN_A\treturn A\n")
    pick = dialog.column_dialog
    assert pick is not None
    pick.choices[1].setCurrentIndex(pick.choices[1].findData("signal"))  # VIS4-15: not preset
    assert pick.go.isEnabled() and pick.clash.isHidden()
    pick.choices[2].setCurrentIndex(pick.choices[2].findData("signal"))
    text = S.PASTE_COLUMNS_TWICE.format(columns="2 and 3", column="Pin label")
    assert not pick.go.isEnabled() and pick.clash.text() == text and not pick.clash.isHidden()
    pick.choices[2].setCurrentIndex(pick.choices[2].findData("description"))
    assert pick.go.isEnabled() and pick.clash.isHidden()


def test_the_paste_itself_refuses_two_columns_for_one(
    dialog: PinTableDialog, store: DocStore
) -> None:
    block = [["1", "VBUS_A", "main bus A"], ["2", "VRTN_A", "return A"]]
    assert not dialog.panel.paste_columns(0, ["pin", "signal", "signal"], block)
    assert "Columns 2 and 3 of the paste all go to Pin label" in dialog.outcome.text()
    assert store.undo_stack.count() == 0
    assert store.doc.meta.pin("J1", "1").function is None
    assert column_clash(["pin", "signal", "function"], {}) == ""


def test_a_block_without_pin_names_starts_with_one_column_only(
    dialog: PinTableDialog, store: DocStore
) -> None:
    """Fails before the fix: the defaults Pin, Pin label sent "in" and "out" to the labels once
    column 1 was set to Pin label. Since VIS4-15 no column is preset by its position: only what
    the values name (the direction words "in" and "out", the pin names) is."""
    assert not dialog.paste_with_columns("PWR_X\tin\nPWR_Y\tout\n")
    pick = dialog.column_dialog
    assert pick is not None
    assert pick.chosen() == [None, "direction"]
    # a block that starts with the pin names: Pin, the names left out (VIS4-15)
    assert not dialog.paste_with_columns("1\tVBUS_A\n2\tVRTN_A\n")
    pick = dialog.column_dialog
    assert pick is not None and pick.chosen() == ["pin", None]


# ---- HF6-10 -------------------------------------------------------------------------------------
def test_delete_in_the_connection_overview_deletes_nothing(window: MainWindow, qtbot: Any) -> None:
    """Fails before the fix: Delete took the connector chosen in the overview out of the
    harness."""
    store = _filled(window).store
    window.show_overview(True)
    assert window.harness_page.currentWidget() is window.overview
    qtbot.waitUntil(lambda: window.overview.lay is not None)
    window.overview.choose("node:J2")
    assert store.selection == [conn_id("J2")]
    assert not window.delete_selection()
    assert "J2" in store.doc.connectors and store.undo_stack.count() == 0
    assert window.statusBar().currentMessage() == S.OVERVIEW_DELETE
    window.show_overview(False)  # on the wire drawing it deletes as before
    assert window.delete_selection()
    assert "J2" not in store.doc.connectors


def test_a_deleted_connector_names_its_wires(window: MainWindow) -> None:
    store = _filled(window).store
    store.select([conn_id("J2")])
    assert window.delete_selection()
    what = S.WITH_THEIR_WIRES.format(what="1 connector", wires="2 wires")
    assert window.statusBar().currentMessage() == S.DELETED.format(what=what)


# ---- HF6-12 -------------------------------------------------------------------------------------
def test_typing_14_inputs_keeps_one_output(window: MainWindow, qtbot: Any) -> None:
    """Fails before the fix: the first digit 1 raised Outputs to 2 and it stayed there."""
    store = _filled(window).store
    joint = window.ask_solder_joint()
    joint.inputs.setFocus()
    joint.inputs.selectAll()
    qtbot.keyClicks(joint.inputs, "14")
    assert joint.outputs.value() == 1
    cid = joint.submit()
    assert cid is not None
    assert store.doc.pins(cid)[-2:] == ["IN14", "OUT"]
    # the arrows still keep at least 3 pins
    joint = window.ask_solder_joint()
    joint.inputs.setValue(1)
    assert joint.outputs.value() == 2


# ---- HF6-22 -------------------------------------------------------------------------------------
def test_f1_with_the_connection_overview_opens_its_part(window: MainWindow) -> None:
    _filled(window)
    assert window.help_topic() == TAB_TOPICS["harness"]
    window.show_overview(True)
    assert window.help_topic() == TAB_TOPICS["overview"]
    assert TAB_TOPICS["overview"][1] == "see-the-connection-overview"
    window.show_overview(False)
    assert window.help_topic() == TAB_TOPICS["harness"]
