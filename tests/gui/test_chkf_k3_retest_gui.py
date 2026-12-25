# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R175 batch K3: the R174 check pass findings CHKF-06 and A11Y-84 in the Retest list window
(R-CHKF-06, R-A11Y-84).

The window refuses a plan of another harness with the name of its harness. Its intro is one
short sentence, the rest is said on the plan field, and the outcome line follows a frameless
box: NVDA on Windows read the 70-word intro and the counts again on Tab, four times in nine
Tabs (A11Y-84, the A11YWIN-03/-09 pattern). EXAMPLE data only."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget

from hds.adapter import load_harness
from hds.gui import strings as S
from hds.gui.main_window import MainWindow
from hds.gui.retest_dialog import RetestDialog
from hds.ods import write_plan

THREE = """\
connectors:
  J1: {pins: [1, 2, 3, 4], pinlabels: [PWR, RTN, SIG, SPARE]}
  J2: {pins: [1, 2, 3, 4], pinlabels: [PWR, RTN, SIG, SPARE]}
cables:
  W1: {wirecount: 3, colors: [RD, BK, WH], gauge: 0.5 mm2, length: 1, length_unit: m}
connections:
  - - J1: [1-3]
    - W1: [1-3]
    - J2: [1-3]
"""


def _open(window: MainWindow, tmp_path: Path) -> RetestDialog:
    yml = tmp_path / "W001.yml"
    yml.write_text(THREE, encoding="utf-8")
    other = tmp_path / "W002.yml"
    other.write_text(THREE.replace("gauge: 0.5", "gauge: 0.25"), encoding="utf-8")
    write_plan(load_harness(yml), tmp_path / "W001.ods")
    write_plan(load_harness(other), tmp_path / "W002.ods")
    assert window.open_file(yml)
    dialog = window.show_retest()
    assert isinstance(dialog, RetestDialog)
    return dialog


def test_a_plan_of_another_harness_is_refused_in_the_window(
    window: MainWindow, tmp_path: Path
) -> None:
    dialog = _open(window, tmp_path)
    dialog.plan.setText(str(tmp_path / "W002.ods"))
    assert dialog.compare() is None
    text = dialog.outcome.text().replace("\u200b", "")
    assert "W002.ods is the plan of W002, not of W001" in text
    assert not dialog.write_button.isEnabled()


def test_the_intro_is_one_short_sentence_and_the_rest_is_on_the_field(
    window: MainWindow, tmp_path: Path
) -> None:
    text = " ".join(S.RETEST_TEXT.split())
    assert len(text.split()) < 25 and text.count(". ") == 0
    dialog = _open(window, tmp_path)
    assert dialog.plan.accessibleDescription() == S.RETEST_PLAN_HELP
    assert dialog.plan.toolTip() == S.RETEST_PLAN_HELP


def test_the_outcome_follows_a_frameless_box_and_is_a_tab_stop(
    window: MainWindow, tmp_path: Path
) -> None:
    dialog = _open(window, tmp_path)
    box = dialog.plan.parentWidget()
    assert isinstance(box, QWidget) and box is not dialog
    items = [dialog.box.itemAt(i).widget() for i in range(dialog.box.count())]
    assert items.index(dialog.outcome) == items.index(box) + 1
    assert dialog.outcome.focusPolicy() == Qt.FocusPolicy.StrongFocus
