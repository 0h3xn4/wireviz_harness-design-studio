# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A damaged settings file (a crash, a full disk) is reported when the Workbench starts, and a
value of the recent list that is no path is left out (validation part 3, VAL3-15: the Workbench
said nothing, every setting fell back to its default, and the start card showed a row
"@Invalid(, not found")."""

from __future__ import annotations

from pathlib import Path

from hds.gui import recent
from hds.gui.app import create_window

DAMAGED = "[General]\x00\x00\nrecent_files=@Invalid(\n[broken\nexport_pdf=true\n"


def test_a_damaged_settings_file_is_named_at_the_start(tmp_path: Path) -> None:
    assert recent.settings_problem() == ""  # a file that is not there yet is no problem
    assert recent.SETTINGS_FILE is not None
    recent.SETTINGS_FILE.write_bytes(DAMAGED.encode("utf-8"))
    problem = recent.settings_problem()
    assert "is damaged" in problem and str(recent.SETTINGS_FILE) in problem
    window = create_window()
    try:
        assert window.statusBar().currentMessage() == problem  # was: nothing
        assert recent.RecentFiles().files() == []  # was: a row "@Invalid("
    finally:
        window.close()
        window.deleteLater()


def test_only_whole_paths_are_recent_files(tmp_path: Path) -> None:
    harness = tmp_path / "W1.yml"
    harness.write_text("connectors: {}\n", encoding="utf-8")
    s = recent.settings()
    s.setValue(recent.KEY, ["@Invalid(", "relative/W2.yml", "bad\x01name", str(harness)])
    s.sync()
    assert recent.RecentFiles().files() == [harness]
    recent.RecentFiles().add(harness)  # the next write keeps the paths only
    assert recent.settings().value(recent.KEY) in (str(harness), [str(harness)])
