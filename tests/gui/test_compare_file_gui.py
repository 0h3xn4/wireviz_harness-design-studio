# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""File > Compare with file… (REC-19, R-REC-19): the open harness against another file of it,
such as a copy that came back from the cable maker, with the logic of `diff OLD NEW`. Before
REC-19 the Workbench had no way to compare two files of a harness (`docs/example_coverage.csv`
gave "-")."""

from __future__ import annotations

import shutil
from pathlib import Path

import yaml
from PySide6.QtWidgets import QApplication

from hds.diff import diff_views, load_file
from hds.gui import compare_dialog
from hds.gui import strings as S
from hds.gui.commands import conn_id
from hds.gui.compare_dialog import CompareDialog
from hds.gui.main_window import MainWindow

FLATSAT = Path(compare_dialog.__file__).resolve().parents[1] / "examples" / "flatsat"


def _two_copies(tmp_path: Path) -> tuple[Path, Path]:
    """W204 in a project folder, and the copy that the cable maker sent back with a new part
    number on SCOE_J1 and no sidecar."""
    mine = tmp_path / "project"
    shutil.copytree(FLATSAT, mine, ignore=shutil.ignore_patterns("inputs", "logo"))
    back = tmp_path / "returned"
    back.mkdir()
    data = yaml.safe_load((mine / "W204.yml").read_text(encoding="utf-8"))
    data["connectors"]["SCOE_J1"]["pn"] = "FS-CHANGED"
    (back / "W204.yml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    shutil.copy(mine / "W204.meta.yaml", back / "W204.meta.yaml")
    return mine / "W204.yml", back / "W204.yml"


def test_file_menu_compares_the_open_harness_with_another_file(
    window: MainWindow, tmp_path: Path, monkeypatch: object
) -> None:
    mine, other = _two_copies(tmp_path)
    assert window.open_file(mine)
    action = window.actions_["compare_file"]
    assert action.isEnabled() and action.text() == "Compare with file…"
    # the File menu holds it (after Changes in the project since…)
    file_menu = window.menuBar().actions()[0].menu()
    assert file_menu is not None and action in file_menu.actions()
    # the person chooses the returned copy in the file dialog
    monkeypatch.setattr(compare_dialog, "ask_compare_file", lambda *_: other)  # type: ignore[attr-defined]
    action.trigger()
    QApplication.processEvents()
    dialog = window.dialogs["compare_file"]
    assert isinstance(dialog, CompareDialog) and dialog.result is not None
    rows = [dialog.tree.topLevelItem(i) for i in range(dialog.tree.topLevelItemCount())]
    texts = [(r.text(0), r.text(1), r.text(2)) for r in rows if r is not None]
    assert ("connector", "SCOE_J1", "changed") in texts
    summary = S.COMPARE_DIFFERENT.format(name="W204.yml", **dialog.result.counts())
    assert dialog.summary.text() == summary
    # the report is the one of the command
    want = diff_views(load_file(mine), load_file(other), "W204.yml", str(other)).to_text()
    assert dialog.copy() == want == QApplication.clipboard().text()
    # Show selects the connector on the canvas
    j = next(i for i, t in enumerate(texts) if t[:2] == ("connector", "SCOE_J1"))
    dialog.tree.setCurrentItem(rows[j])
    assert dialog.show_button.isEnabled()
    assert dialog.show_selected() == [conn_id("SCOE_J1")]
    # nothing was written
    assert other.read_text(encoding="utf-8").count("FS-CHANGED") == 1


def test_an_unsaved_edit_is_compared_and_marks_the_list_old(
    window: MainWindow, tmp_path: Path
) -> None:
    mine, other = _two_copies(tmp_path)
    assert window.open_file(mine)
    window.store.apply("pn", lambda d: d.set_connector("SCOE_J1", pn="FS-CHANGED"))
    dialog = window.compare_file(other)
    assert isinstance(dialog, CompareDialog)
    # the open harness with its unsaved edit now has the part number of the returned copy
    assert all(c.id != "SCOE_J1" or c.kind != "connector" for c in dialog.result.changes)
    window.store.apply("pn", lambda d: d.set_connector("SCOE_J1", pn="FS-OTHER"))
    assert dialog.stale and not dialog.copy_button.isEnabled()
    result = dialog.run()
    assert any(c.kind == "connector" and c.id == "SCOE_J1" for c in result.changes)


def test_the_same_file_is_equal_and_a_broken_file_says_why(
    window: MainWindow, tmp_path: Path
) -> None:
    mine, _other = _two_copies(tmp_path)
    assert window.open_file(mine)
    dialog = window.compare_file(mine)
    assert isinstance(dialog, CompareDialog) and dialog.result.equal
    assert dialog.summary.text() == S.COMPARE_EQUAL.format(name="W204.yml")
    broken = tmp_path / "broken.yml"
    broken.write_text("connectors: [\n", encoding="utf-8")
    assert dialog.run(broken) is None
    assert dialog.summary.text().startswith(S.COMPARE_CANNOT_RUN.split("{")[0])
    assert not dialog.copy_button.isEnabled()
