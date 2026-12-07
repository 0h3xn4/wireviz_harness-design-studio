# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Ground equipment and plugs in the windows of Add device and New harness, and Ctrl+K (design of
5.5.0, part E)."""

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402

from harness_design_studio.core import ground_equipment as ge  # noqa: E402
from harness_design_studio.gui import strings  # noqa: E402
from harness_design_studio.gui.main_window import MainWindow  # noqa: E402
from harness_design_studio.gui.own_design_dialog import OwnDesignDialog  # noqa: E402
from tests.gui_helpers import make_window  # noqa: E402

PROGRAM_DEFAULT = MainWindow.workbench_default


@pytest.fixture
def win(qtbot, tmp_path, monkeypatch):  # type: ignore[no-untyped-def]
    monkeypatch.setattr(MainWindow, "workbench_default", PROGRAM_DEFAULT)
    monkeypatch.setattr(MainWindow, "start_with_sample", False)
    w = make_window(tmp_path)
    qtbot.addWidget(w)
    w._show_area("model", tab="diagram")
    QApplication.processEvents()
    return w


def choose(dlg: OwnDesignDialog, data: str) -> None:
    i = dlg.start.findData(data)
    assert i >= 0, data
    dlg.start.setCurrentIndex(i)


def test_start_from_lists_every_ground_template(win) -> None:  # type: ignore[no-untyped-def]
    dlg = OwnDesignDialog(win, win.theme, win.ctl.project, "device")
    found = [dlg.start.itemData(i) for i in range(dlg.start.count())]
    assert [d for d in found if str(d).startswith("gse:")] == [f"gse:{t}" for t in ge.TEMPLATE_IDS]
    choose(dlg, "gse:FL")
    assert dlg.ground_id() == "FL" and dlg.template_id() == ""
    assert dlg.name.text() == "TVAC chamber flange (connector sluice)"  # filled in
    assert "J1O" in dlg.notes.text() and "Passes through" in dlg.notes.text()
    assert dlg.ok is not None and dlg.ok.isEnabled()
    choose(dlg, "")  # back to typed rows: the filled-in name goes again
    assert dlg.name.text() == ""


def test_add_device_from_a_ground_template_is_one_undo_step(win) -> None:  # type: ignore[no-untyped-def]
    def run(dlg: OwnDesignDialog) -> int:
        choose(dlg, "gse:PSU")
        dlg.name.setText("Bench supply A")
        return QDialog.DialogCode.Accepted

    win.run_dialog = run
    win.wb_add_btn.click()
    QApplication.processEvents()
    unit = win.ctl.project.units["PSU1"]
    assert unit.name == "Bench supply A" and unit.kind == "ground_support"
    win.ctl.undo()  # one step
    assert "PSU1" not in win.ctl.project.units


def test_ctrl_k_opens_the_window_at_the_ground_equipment(win, qtbot) -> None:  # type: ignore[no-untyped-def]
    seen: list[OwnDesignDialog] = []

    def run(dlg: OwnDesignDialog) -> int:
        seen.append(dlg)
        return QDialog.DialogCode.Rejected

    win.run_dialog = run
    labels = {e.label: e for e in win.palette_entries()}
    assert strings.A_ADD_GROUND_PALETTE in labels
    labels[strings.A_ADD_GROUND_PALETTE].run()
    assert seen and seen[0].ground_id() == ge.TEMPLATE_IDS[0]
    assert win.findChild(type(win.act_add_ground), "act-add-ground") is not None


def test_an_inhibit_plug_from_new_harness(win) -> None:  # type: ignore[no-untyped-def]
    assert win.ctl.add_ground_device("SAVER") == "SAVER1"

    def run(dlg: OwnDesignDialog) -> int:
        choose(dlg, "plug:inhibit")
        assert dlg.plug_into.isVisibleTo(dlg)
        i = dlg.plug_into.findData("SAVER1-J1")
        dlg.plug_into.setCurrentIndex(i)
        dlg.jumper_edit.setText("1-1")
        assert dlg.ok is not None and not dlg.ok.isEnabled()
        dlg.jumper_edit.setText("1-2, 3-4")
        assert dlg.ok.isEnabled(), dlg.notice.text()
        return QDialog.DialogCode.Accepted

    win.run_dialog = run
    win.wb_harness_btn.click()
    QApplication.processEvents()
    [h] = win.ctl.project.harnesses.values()
    assert h.name.startswith("Inhibit plug (red tag)")
    assert h.connectors[0].mates_with == "SAVER1-J1" and len(h.wires) == 2
    win.ctl.undo()
    assert not win.ctl.project.harnesses


def test_a_plug_needs_a_device_connector(win) -> None:  # type: ignore[no-untyped-def]
    dlg = OwnDesignDialog(win, win.theme, win.ctl.project, "harness")
    assert not dlg.plug_into.isVisibleTo(dlg)
    choose(dlg, "plug:enable")
    assert dlg.ok is not None and not dlg.ok.isEnabled()
    assert dlg.notice.text() == strings.GSE_NO_CONNECTOR
