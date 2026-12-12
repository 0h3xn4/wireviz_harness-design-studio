# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The Check window shows one line of the release check (roadmap R2): no blocker, or the
blockers by kind with each one in the tooltip. EXAMPLE values only."""

from __future__ import annotations

from pathlib import Path

from hds.gui import strings as S
from hds.gui.main_window import MainWindow

OPEN_END = """\
connectors:
  J1: {pins: [1, 2], pinlabels: [PWR, SIG]}
  J2: {pins: [1, 2], pinlabels: [PWR, SIG]}
cables:
  W1: {wirecount: 1, colors: [RD], gauge: 0.5 mm2, length: 1, length_unit: m}
  W2: {wirecount: 1, colors: [BK], gauge: 0.5 mm2, length: 1, length_unit: m}
connections:
  - - J1: [1]
    - W1: [1]
    - J2: [1]
  - - J1: [2]
    - W2: [1]
"""


def test_the_bench_lead_without_config_is_not_ready(window: MainWindow, bench_yml: Path) -> None:
    assert window.open_file(bench_yml)
    dialog = window.show_check()
    assert dialog.release_line.text() == S.RELEASE_NOT_READY.format(kinds="missing config: 1")
    assert "config-missing config" in dialog.release_line.toolTip()


def test_a_waived_harness_has_no_release_blocker(window: MainWindow, tmp_path: Path) -> None:
    yml = tmp_path / "lead.yml"
    yml.write_text(OPEN_END, encoding="utf-8")
    (tmp_path / "lead.meta.yaml").write_text(
        "waivers:\n"
        "  - {rule_id: wire-end-open, target: 'W2:1', reason: EXAMPLE flying lead}\n"
        "  - {rule_id: config-missing, target: config, reason: EXAMPLE bench lead}\n",
        encoding="utf-8",
    )
    assert window.open_file(yml)
    dialog = window.show_check()
    assert dialog.release_line.text() == S.RELEASE_NONE


def test_an_open_wire_end_shows_on_the_release_line(window: MainWindow, tmp_path: Path) -> None:
    yml = tmp_path / "lead.yml"
    yml.write_text(OPEN_END, encoding="utf-8")
    assert window.open_file(yml)
    dialog = window.show_check()
    line = dialog.release_line
    kinds = "open wire ends: 1, missing config: 1"
    assert line.text() == S.RELEASE_NOT_READY.format(kinds=kinds)
    assert "wire-end-open W2:1" in line.toolTip()
    dialog._stale()  # the harness changed: the line is old, so it goes
    assert line.text() == ""
    dialog.run()
    assert "open wire ends: 1" in line.text()
