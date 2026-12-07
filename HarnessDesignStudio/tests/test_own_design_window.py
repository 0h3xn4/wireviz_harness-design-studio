# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The Workbench's window for your own device and your own harness (design of 5.4.0, part C)."""

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402

from harness_design_studio.core.model.physical import LOOSE_ROLE  # noqa: E402
from harness_design_studio.gui.main_window import MainWindow  # noqa: E402
from harness_design_studio.gui.own_design_dialog import OwnDesignDialog  # noqa: E402
from tests.gui_helpers import make_window  # noqa: E402

PROGRAM_DEFAULT = MainWindow.workbench_default  # read at import, before the fixture of conftest


@pytest.fixture
def win(qtbot, tmp_path, monkeypatch):  # type: ignore[no-untyped-def]
    monkeypatch.setattr(MainWindow, "workbench_default", PROGRAM_DEFAULT)
    monkeypatch.setattr(MainWindow, "start_with_sample", False)
    w = make_window(tmp_path)
    qtbot.addWidget(w)
    w._show_area("model", tab="diagram")
    QApplication.processEvents()
    return w


def fill(name: str, *rows: tuple[str, str]):  # type: ignore[no-untyped-def]
    """A `run_dialog` that types `name` and the connector rows, then presses OK."""
    seen: list[OwnDesignDialog] = []

    def run(dlg: OwnDesignDialog) -> int:
        seen.append(dlg)
        dlg.name.setText(name)
        for i, (cname, pins) in enumerate(rows):
            n, p = dlg.rows[i] if i < len(dlg.rows) else dlg.add_row()
            n.setText(cname)
            p.setText(pins)
        assert dlg.ok is not None and dlg.ok.isEnabled(), dlg.notice.text()
        return QDialog.DialogCode.Accepted

    return run, seen


def test_add_device_takes_its_connectors_and_pins_in_one_window(win) -> None:  # type: ignore[no-untyped-def]
    win.run_dialog, seen = fill("Breakout box", ("J1", "1-4"), ("J2", "1, 2, +28V"))
    win.wb_add_btn.click()
    QApplication.processEvents()
    p = win.ctl.project
    [unit] = p.units.values()
    conns = sorted((c for c in p.connectors.values() if c.unit_id == unit.id), key=lambda c: c.name)
    assert unit.name == "Breakout box"
    assert [(c.name, [x.id for x in c.pins]) for c in conns] == [
        ("J1", ["1", "2", "3", "4"]),
        ("J2", ["1", "2", "3"]),
    ]
    assert conns[1].pins[2].signal == "+28V"
    assert seen[0].notes.isVisibleTo(seen[0]) and "+28V" in seen[0].notes.text()
    assert win.ctl.history.can_undo
    win.ctl.undo()  # one step
    assert not win.ctl.project.units


def test_a_row_left_empty_gives_the_starter_connector(win) -> None:  # type: ignore[no-untyped-def]
    win.run_dialog, _ = fill("DUT")
    win.wb_add_btn.click()
    [unit] = win.ctl.project.units.values()
    assert any(c.unit_id == unit.id for c in win.ctl.project.connectors.values())


def test_ok_waits_for_a_name_and_says_what_is_wrong(win) -> None:  # type: ignore[no-untyped-def]
    dlg = OwnDesignDialog(win, win.theme, win.ctl.project, "device")
    assert dlg.ok is not None and not dlg.ok.isEnabled()
    dlg.name.setText("DUT")
    assert dlg.ok.isEnabled()
    dlg.rows[0][1].setText("8-1")
    assert not dlg.ok.isEnabled() and "backwards" in dlg.notice.text()
    dlg.add_row()
    assert dlg.rows[1][0].text() == "J2"


def test_new_harness_takes_its_connectors_and_needs_no_device(win) -> None:  # type: ignore[no-untyped-def]
    win.run_dialog, seen = fill("Test lead A", ("P1", "4"), ("P2", "1-4"))
    win.wb_harness_btn.click()
    QApplication.processEvents()
    assert seen[0].rows[0][0].text() == "P1"
    # Start from offers the plugs (design of 5.5.0, part E); the rows are the default
    assert seen[0].start.isVisibleTo(seen[0]) and seen[0].start.currentData() == ""
    p = win.ctl.project
    [h] = p.harnesses.values()
    assert h.name == "Test lead A" and not p.units
    assert [c.name for c in h.connectors] == ["P1", "P2"]
    assert all(c.role == LOOSE_ROLE and len(c.pins) == 4 for c in h.connectors)
