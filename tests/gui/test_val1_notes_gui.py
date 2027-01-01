# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""VAL1-04 in the Workbench (R-VAL1-04): the Check window shows the notes on the method of a
report (voltage-drop adds no drop over the return wire) in a group of their own, and none of
them under Not checked; a report without notes shows no such group. Fails before the fix: the
note was a not-checked row. All values are EXAMPLE data."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from test_drc_currents import drop

from hds.gui import strings as S
from hds.gui.check_dialog import CheckDialog
from hds.gui.commands import DocStore


def _groups(d: CheckDialog) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for i in range(d.tree.topLevelItemCount()):
        g = d.tree.topLevelItem(i)
        assert g is not None
        rows = [g.child(n) for n in range(g.childCount())]
        out[g.text(0)] = [f"{r.text(0)}: {r.text(2)}" for r in rows if r is not None]
    return out


def test_the_check_window_lists_the_notes_apart(qtbot: object, tmp_path: Path) -> None:
    report = drop(tmp_path, 1)
    d = CheckDialog(DocStore())
    qtbot.addWidget(d)  # type: ignore[attr-defined]
    d.report = report
    d._fill(report)
    groups = _groups(d)
    notes = groups[S.GROUP_NOTES.format(n=1)]
    assert notes == [f"voltage-drop: {report.notes[0].text}"]
    not_checked = groups[S.GROUP_NOT_CHECKED.format(n=len(report.not_checked))]
    assert not any(row.startswith("voltage-drop:") for row in not_checked)
    [item] = d.tree.findItems(report.notes[0].text, Qt.MatchFlag.MatchRecursive, 2)
    d.tree.setCurrentItem(item)
    assert d.selected_finding() is None  # a note is nothing to waive


def test_a_report_without_notes_has_no_notes_group(qtbot: object, tmp_path: Path) -> None:
    report = drop(tmp_path, None)  # no limit: not checked, and no note
    d = CheckDialog(DocStore())
    qtbot.addWidget(d)  # type: ignore[attr-defined]
    d.report = report
    d._fill(report)
    assert not any(t.startswith("Notes on the method") for t in _groups(d))
