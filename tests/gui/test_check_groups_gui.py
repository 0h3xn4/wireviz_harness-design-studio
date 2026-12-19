# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The Check window groups a flood of warnings (R104 TPL-06): the warnings of one rule and part
or connector that the text report folds into one line are one closed row, after the errors and
the design rules; it opens to each finding, Show selects all of them, one of them can be waived,
and a check again keeps the row open. EXAMPLE names only."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QTreeWidgetItem

from hds.gui import strings as S
from hds.gui.check_dialog import CheckDialog
from hds.gui.main_window import MainWindow

N = 8


def _harness(tmp_path: Path) -> Path:
    pins = list(range(1, N + 1))
    names = ", ".join(f"S{i}" for i in pins)
    cables = "".join(f"  W{i}: {{wirecount: 1, colors: [WH]}}\n" for i in pins)
    conns = "".join(f"  - [{{J1: [{i}]}}, {{W{i}: [1]}}, {{J2: [{i}]}}]\n" for i in pins)
    yml = tmp_path / "EXAMPLE.yml"
    yml.write_text(
        f"connectors:\n  J1: {{pins: {pins}, pinlabels: [{names}], pn: EX-1}}\n"
        f"  J2: {{pins: {pins}, pinlabels: [{names}], pn: EX-2}}\n"
        f"cables:\n{cables}connections:\n{conns}",
        encoding="utf-8",
    )
    return yml


def _rows(item: QTreeWidgetItem) -> list[QTreeWidgetItem]:
    return [c for c in (item.child(i) for i in range(item.childCount())) if c is not None]


def _length_row(dialog: CheckDialog) -> QTreeWidgetItem:
    findings = dialog.tree.topLevelItem(0)
    assert findings is not None and findings.text(0) == S.GROUP_FINDINGS.format(
        n=len(dialog.report.findings)
    )
    return next(r for r in _rows(findings) if r.text(0).endswith("length-missing"))


def test_a_flood_of_warnings_is_one_closed_row(window: MainWindow, tmp_path: Path) -> None:
    assert window.open_file(_harness(tmp_path))
    dialog = window.show_check()
    row = _length_row(dialog)
    assert row.childCount() == N and not row.isExpanded()
    assert row.text(2).startswith(f"{N} findings of Cable length: W1, W2, W3 and {N - 3} more")
    findings = dialog.tree.topLevelItem(0)
    assert findings is not None
    names = [r.text(0) for r in _rows(findings)]
    # the design rule (wire-direction, read from names: S1 ... carry no direction) before the
    # review of the plan data: length-missing is the last row
    assert names[-1].endswith("length-missing")
    dialog.tree.setCurrentItem(row)
    assert not dialog.waive_button.isEnabled() and dialog.show_button.isEnabled()
    ids = dialog.show_selected()
    assert len(ids) == N  # every cable of the row


def test_one_finding_of_a_row_is_waived_and_the_row_stays_open(
    window: MainWindow, tmp_path: Path, qtbot: object
) -> None:
    assert window.open_file(_harness(tmp_path))
    dialog = window.show_check()
    row = _length_row(dialog)
    row.setExpanded(True)
    dialog.tree.setCurrentItem(row.child(1))
    assert dialog.selected_finding().target == "W2"
    w = dialog.waive_selected()
    assert w is not None
    w.reason.setText("EXAMPLE")
    w.by.setText("EXAMPLE")
    assert w.submit()
    row = _length_row(dialog)
    assert row.isExpanded() and row.childCount() == N - 1
    current = dialog.tree.currentItem()
    assert current is not None and current.parent() is row and current.text(1) == "W3"
