# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
# mypy: disable-error-code="no-untyped-def,no-untyped-call"
"""5.2.0, pull request 6 (design section 5.2): *Take back…* under a waived line of the Problems
list takes back a waiver or a deviation after a question, as one undo step; the finding is open
again; No changes nothing; a read-only project has the button off. Run on a copy of
`overrides-and-deviations` (one waiver, two deviations)."""

import pytest

pytest.importorskip("PySide6")
pytestmark = pytest.mark.gui

from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402

from harness_design_studio.core import templates  # noqa: E402
from harness_design_studio.gui import strings  # noqa: E402
from harness_design_studio.gui.controller import EditorController  # noqa: E402
from harness_design_studio.gui.panels import ProblemsPanel  # noqa: E402

WAIVED = "connector-lookalike.PCDU1-J01"
DEVIATION = "current-over-wire.W002-001"


@pytest.fixture
def panel(qtbot, tmp_path):
    folder = tmp_path / "od"
    templates.create_project(folder, "overrides-and-deviations")
    ctl = EditorController(drc_delay_ms=600_000)
    ctl.open_path(folder)
    ctl.run_drc_now()
    p = ProblemsPanel(ctl)
    qtbot.addWidget(p)
    p.asked = []  # type: ignore[attr-defined]
    p.ask = lambda title, text: p.asked.append(text) or True  # type: ignore[attr-defined,method-assign]
    p.refresh()
    return p


def _button(panel, finding_id: str) -> QPushButton:
    button = panel.findChild(QPushButton, f"take-back-{finding_id}")
    assert isinstance(button, QPushButton), finding_id
    return button


def test_take_back_a_waiver_is_one_undo_step(panel) -> None:
    ctl = panel.ctl
    before = ctl.history.revision
    _button(panel, WAIVED).click()
    QApplication.processEvents()
    assert panel.asked == [strings.TAKE_BACK_WAIVER_ASK.format(WAIVED)]
    assert WAIVED not in ctl.project.waivers
    assert ctl.history.revision == before + 1
    assert ctl.history.next_undo_label == strings.STEP_TAKE_BACK_WAIVER.format(WAIVED)
    ctl.undo()
    assert WAIVED in ctl.project.waivers


def test_take_back_a_deviation_asks_its_own_question(panel) -> None:
    _button(panel, DEVIATION).click()
    QApplication.processEvents()
    assert panel.asked == [strings.TAKE_BACK_DEVIATION_ASK.format(DEVIATION)]
    assert DEVIATION not in panel.ctl.project.waivers
    assert panel.ctl.history.next_undo_label == strings.STEP_TAKE_BACK_DEVIATION.format(DEVIATION)


def test_no_changes_nothing(panel) -> None:
    panel.ask = lambda title, text: False
    before = panel.ctl.history.revision
    _button(panel, WAIVED).click()
    QApplication.processEvents()
    assert WAIVED in panel.ctl.project.waivers and panel.ctl.history.revision == before


def test_a_read_only_project_has_the_button_off(panel) -> None:
    panel.ctl.project.read_only = True
    panel._signature = None  # the list is built again
    panel.refresh()
    button = _button(panel, WAIVED)
    assert not button.isEnabled() and button.toolTip() == strings.WHY_READ_ONLY
