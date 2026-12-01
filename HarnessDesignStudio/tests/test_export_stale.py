# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""`export` from harness plans that are out of date (5.3.0, fast and easy, audit finding 7.1).

Before, `export` wrote the files of the last generate with exit 0 and no word when the design had
changed since, so a person could hand over a build workbook that does not match the design.
- `export` still writes the files (the last generated plans), with a warning
  `plans_out_of_date` in its text and in the `issues` of its `--json` document.
- `export --generate` generates first, then exports; the warning is gone.
- A project whose plans are current gets no such warning.

Every device, part and number here is EXAMPLE data from the examples."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from harness_design_studio.cli.main import main
from harness_design_studio.core import templates
from harness_design_studio.core.generation_status import generation_status
from harness_design_studio.core.io.loader import load_project
from harness_design_studio.resources import examples_path

WARNING = "[plans_out_of_date]"


def _stale_project(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Path:
    folder = tmp_path / "fs"
    templates.create_project(folder, "first-steps")
    assert main(["generate", str(folder)]) == 0
    root = examples_path()
    assert root is not None
    table = tmp_path / "interfaces.csv"
    shutil.copyfile(root / "templates" / "interfaces.csv", table)
    assert main(["import-interfaces", str(folder), str(table)]) == 0  # the design changes
    capsys.readouterr()
    assert generation_status(load_project(folder).project) == "stale"
    return folder


def test_export_warns_when_the_plans_are_out_of_date(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = _stale_project(tmp_path, capsys)
    assert main(["export", str(folder)]) == 0  # the files are still written
    out = capsys.readouterr().out
    assert f"warning: {WARNING}" in out and "export --generate" in out
    assert main(["export", str(folder), "--json"]) == 0
    issues = json.loads(capsys.readouterr().out)["issues"]
    assert any(i["code"] == "plans_out_of_date" and i["severity"] == "warning" for i in issues)


def test_export_generate_generates_first(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = _stale_project(tmp_path, capsys)
    assert main(["export", str(folder), "--generate"]) == 0
    assert WARNING not in capsys.readouterr().out
    assert generation_status(load_project(folder).project) == "current"
    assert main(["export", str(folder), "--generate", "--json"]) == 0  # nothing to generate now
    doc = json.loads(capsys.readouterr().out)
    assert doc["ok"] and not any(i["code"] == "plans_out_of_date" for i in doc["issues"])


def test_current_plans_give_no_warning(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    folder = tmp_path / "fs"
    templates.create_project(folder, "first-steps")
    assert main(["generate", str(folder)]) == 0
    capsys.readouterr()
    assert main(["export", str(folder)]) == 0
    assert WARNING not in capsys.readouterr().out


def test_the_export_window_says_so_and_offers_generate_first(
    qtbot: Any, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pytest.importorskip("PySide6")
    from harness_design_studio.gui import strings
    from harness_design_studio.gui.export_dialog import ExportDialog
    from tests.gui_helpers import make_window

    folder = _stale_project(tmp_path, capsys)
    win = make_window(tmp_path)
    qtbot.addWidget(win)
    assert win.open_project(folder)
    clicked: list[bool] = []
    dlg = ExportDialog(win.ctl, win.theme, generate_first=lambda: clicked.append(True))
    qtbot.addWidget(dlg)
    dlg.show()
    assert dlg.notice.text() == strings.EXP_PLANS_STALE
    assert dlg.notice.action.isVisible() and dlg.notice.action.text() == strings.EXP_GENERATE_FIRST
    assert dlg.export_btn.isEnabled()  # a warning, not a block: the person may still export
    dlg.notice.action.click()
    assert clicked == [True] and not dlg.isVisible()
