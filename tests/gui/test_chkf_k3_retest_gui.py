# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R175 batch K3: the R174 check pass findings CHKF-06 and CHKF-07 in the Retest list window
(R-CHKF-06, R-CHKF-07).

The window refuses a plan of another harness with the name of its harness, and says the counts
of a compare that the person started (Choose, Enter in the field) and the outcome of Write
retest list to a screen reader: before, a screen reader user heard nothing and could press
Write again. EXAMPLE data only."""

from __future__ import annotations

from pathlib import Path

import pytest

from hds.adapter import load_harness
from hds.gui import retest_dialog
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


@pytest.fixture
def spoken(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    said: list[str] = []
    monkeypatch.setattr(retest_dialog, "announce", lambda _widget, text: said.append(text))
    return said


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
    window: MainWindow, tmp_path: Path, spoken: list[str]
) -> None:
    dialog = _open(window, tmp_path)
    dialog.plan.setText(str(tmp_path / "W002.ods"))
    assert dialog.compare() is None
    text = dialog.outcome.text().replace("\u200b", "")
    assert "W002.ods is the plan of W002, not of W001" in text
    assert not dialog.write_button.isEnabled()
    assert spoken and "W002.ods is the plan of W002" in spoken[-1]


def test_the_counts_and_the_file_written_are_spoken(
    window: MainWindow, tmp_path: Path, spoken: list[str]
) -> None:
    dialog = _open(window, tmp_path)
    assert spoken == []  # the window opened with its counts: read with the window
    dialog.plan.setText(str(tmp_path / "W001.ods"))
    dialog.plan.editingFinished.emit()  # Enter in the field
    assert spoken[-1].startswith("Against W001.ods: 0 new, 0 changed")
    out = dialog.write()
    assert out is not None
    assert spoken[-1].startswith(f"Wrote {out.name}")
