# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Checks and export on the Workbench (design of 5.4.0, part E; sections 7.1 and 7.2).

On the Workbench the design rules run when the person asks (Run checks, the Export window), not
after each edit. The Export window shows only what makes the written files wrong; the other
findings are one line, "N notes for a production harness", with a button to see them."""

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from harness_design_studio.core import export_check  # noqa: E402
from harness_design_studio.core.checks import Finding  # noqa: E402
from harness_design_studio.core.commands import apply_ops  # noqa: E402
from harness_design_studio.core.model import Waiver, evolve  # noqa: E402
from harness_design_studio.core.own_design import (  # noqa: E402
    ConnectorSpec,
    plan_own_harness,
    plan_wire_list,
)
from harness_design_studio.core.samples import start_project  # noqa: E402
from harness_design_studio.gui import strings  # noqa: E402
from harness_design_studio.gui.export_dialog import ExportDialog  # noqa: E402
from harness_design_studio.gui.main_window import MainWindow  # noqa: E402
from tests.gui_helpers import hold_drc, make_window  # noqa: E402
from tests.test_workbench import PROGRAM_DEFAULT  # noqa: E402

# EXAMPLE data: a fictitious test lead
SPECS = [ConnectorSpec("P1", "1-4"), ConnectorSpec("P2", "1-4")]


@pytest.fixture
def win(qtbot, tmp_path, monkeypatch):  # type: ignore[no-untyped-def]
    monkeypatch.setattr(MainWindow, "workbench_default", PROGRAM_DEFAULT)
    monkeypatch.setattr(MainWindow, "start_with_sample", False)
    w = make_window(tmp_path)
    qtbot.addWidget(w)
    w._show_area("model", tab="diagram")
    QApplication.processEvents()
    yield w
    hold_drc(w)


def lead(win) -> str:  # type: ignore[no-untyped-def]
    hid = win.ctl.add_own_harness("Lead", SPECS)
    assert hid is not None
    ops, problems = plan_wire_list(win.ctl.project, hid, "P1.1 P2.1 TX\nP1.2 P2.2 RX")
    assert not problems and win.ctl.run("Wires", ops)
    QApplication.processEvents()
    return str(hid)


def test_no_check_while_you_draw(win) -> None:  # type: ignore[no-untyped-def]
    assert win.workbench_on() and win.ctl.checks_on_request
    lead(win)
    assert not win.ctl.drc_scheduled and not win.ctl.drc_busy()
    win.quick_btn.click()  # Full tool: the check in the background comes back at once
    QApplication.processEvents()
    assert not win.ctl.checks_on_request and win.ctl.drc_busy()
    win.ctl.wait_drc()
    win.quick_btn.click()
    QApplication.processEvents()
    assert win.ctl.checks_on_request and not win.ctl.drc_scheduled


def test_run_checks_runs_when_asked(qtbot, win) -> None:  # type: ignore[no-untyped-def]
    lead(win)
    assert not win.ctl.drc_current
    win.act_check.trigger()  # (also in Ctrl+K: tests/test_workbench.py)
    qtbot.waitUntil(lambda: win.ctl.drc_current, timeout=30_000)


def test_the_export_window_of_the_workbench(qtbot, win) -> None:  # type: ignore[no-untyped-def]
    lead(win)
    dlg = ExportDialog(win.ctl, win.theme, win, workbench=True)
    qtbot.addWidget(dlg)
    qtbot.waitUntil(lambda: win.ctl.drc_current and not win.ctl.drc_busy(), timeout=30_000)
    QApplication.processEvents()
    notes = dlg.notes()
    assert notes  # starter parts, no lengths: things to look at before a flight harness
    assert dlg.notes_line.text() == strings.EXP_NOTES[len(notes) > 1].format(len(notes))
    assert not dlg.wrong.isVisibleTo(dlg)  # nothing makes the files wrong
    assert not dlg.notes_list.isVisibleTo(dlg)
    dlg.notes_btn.click()
    assert dlg.notes_list.isVisibleTo(dlg) and notes[0].title in dlg.notes_list.text()
    assert dlg.notes_btn.text() == strings.EXP_NOTES_HIDE
    dlg.notes_btn.click()
    assert not dlg.notes_list.isVisibleTo(dlg)
    for box in (dlg.icd, dlg.open_data, dlg.run_record):  # fewer choices on the Workbench
        assert not box.isVisibleTo(dlg)
    assert dlg.drawings.isVisibleTo(dlg) and dlg.plans.isVisibleTo(dlg)
    dlg.deleteLater()


def test_the_full_tool_export_window_is_the_one_of_5_3(qtbot, win) -> None:  # type: ignore[no-untyped-def]
    dlg = ExportDialog(win.ctl, win.theme, win)
    qtbot.addWidget(dlg)
    assert not dlg.notes_line.isVisibleTo(dlg) and not dlg.notes_btn.isVisibleTo(dlg)
    assert dlg.icd.isVisibleTo(dlg) and dlg.open_data.isVisibleTo(dlg)
    dlg.deleteLater()


# ---- core ------------------------------------------------------------------------------------


def test_what_makes_the_files_wrong() -> None:
    p = start_project()
    ops, hid, _ = plan_own_harness(p, "Lead", SPECS)
    apply_ops(p, ops)
    apply_ops(p, plan_wire_list(p, hid, "P1.1 P2.1")[0])
    assert export_check.output_problems(p) == []
    h = p.harnesses[hid]
    bad = evolve(h.wires[0], to_pin="9")  # as a file edited by hand could hold it
    p.harnesses[hid] = evolve(h, wires=[bad, evolve(bad, id=f"{bad.id}b", to_pin="1", to_connector=bad.from_connector)])  # fmt: skip
    found = export_check.output_problems(p)
    assert any("does not exist" in t for t in found)
    assert any("same pin" in t for t in found)


def test_the_notes_are_the_open_errors_and_warnings() -> None:
    def f(fid: str, severity: str, waived: bool = False) -> Finding:
        w = (
            Waiver(
                id="r.X", rule="r", object_id="X", justification="EXAMPLE: accepted on the bench"
            )
            if waived
            else None
        )
        return Finding(fid, "r", severity, "X", "t", "w", waiver=w)  # type: ignore[arg-type]

    found = [f("a", "error"), f("b", "warning"), f("c", "info"), f("d", "warning", waived=True)]
    assert [n.id for n in export_check.production_notes(found)] == ["a", "b"]
