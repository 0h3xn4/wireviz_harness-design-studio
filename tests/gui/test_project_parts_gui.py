# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Design > Parts of the project… (roadmap R99): the part numbers in use in the harnesses of the
project, the generic ones first, and their replacement in all of them. The change list comes
first; the open harness changes in one undo step, the other files once each with their `.bak`;
a file that cannot be written is named and not touched. Every part here is EXAMPLE data."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from PySide6.QtWidgets import QApplication

from hds import part_replace
from hds.drc.parts import import_parts
from hds.gui import strings as S
from hds.gui.main_window import MainWindow
from hds.gui.project_parts_dialog import ProjectPartsDialog

PARTS_CSV = (
    "Part,Category,Manufacturer,Part number,Description,Generic\n"
    "GEN-MD09-F,connector,,,Micro-D 9 socket generic (EXAMPLE),yes\n"
    "EX-MD09-F,connector,EXAMPLE Co,EX-MD9S-01,Micro-D 9 socket (EXAMPLE),no\n"
    "EX-W24,wire,EXAMPLE Co,EX-W24-01,Wire AWG24 (EXAMPLE),no\n"
)


def _harness(folder: Path, name: str, j1: str, j2: str) -> Path:
    path = folder / f"{name}.yml"
    path.write_text(
        "connectors:\n"
        f"  J1:\n    type: Micro-D 9\n    {j1}\n    pins: [1, 2]\n"
        f"  J2:\n    type: Micro-D 9\n    {j2}\n    pins: [1, 2]\n"
        "cables:\n  W1:\n    wirecount: 2\n    length: 1\n"
        "connections:\n  - - J1: [1, 2]\n    - W1: [1, 2]\n    - J2: [1, 2]\n",
        encoding="utf-8",
    )
    return path


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    root = tmp_path / "proj"
    (root / "config").mkdir(parents=True)
    src = tmp_path / "parts.csv"
    src.write_text(PARTS_CSV, encoding="utf-8")
    assert import_parts(src, root / "config").ok
    _harness(root, "A", "pn: GEN-MD09-F", "pn: GEN-MD09-F")
    _harness(root, "B", "pn: GEN-MD09-F", "mpn: EX-OTHER-9")
    _harness(root, "C", "mpn: EX-OTHER-9", "mpn: EX-OTHER-9")
    return root


def _open(window: MainWindow, path: Path | None) -> ProjectPartsDialog:
    if path is not None:
        window.open_file(path)
    window.actions_["project_parts"].trigger()
    QApplication.processEvents()
    dialog = window.dialogs["project_parts"]
    assert isinstance(dialog, ProjectPartsDialog) and dialog.isVisible() and not dialog.isModal()
    return dialog


def _cells(dialog: ProjectPartsDialog, row: int) -> list[str]:
    return [dialog.table.item(row, c).text() for c in range(dialog.table.columnCount())]


def test_the_window_lists_the_parts_generic_first(window: MainWindow, folder: Path) -> None:
    dialog = _open(window, folder / "A.yml")
    assert [dialog.table.horizontalHeaderItem(c).text() for c in range(6)] == list(S.PPARTS_COLUMNS)
    first = _cells(dialog, 0)
    assert first[0] == "GEN-MD09-F" and first[3] == "3" and first[4] == "A, B"
    assert first[5] == S.YES
    assert "1 generic" in dialog.file_label.text()
    assert dialog.select_part("GEN-MD09-F")
    # the actual parts of the kind of the row are offered, never a generic one
    offered = [dialog.new.itemText(i) for i in range(dialog.new.count())]
    assert offered == ["EX-MD09-F"]


def test_replace_shows_the_change_list_then_writes(window: MainWindow, folder: Path) -> None:
    dialog = _open(window, folder / "C.yml")
    asked: list[str] = []
    dialog.ask = lambda text: asked.append(text) or False  # type: ignore[method-assign]
    dialog.select_part("GEN-MD09-F")
    dialog.new.setEditText("EX-MD09-F")
    assert "EXAMPLE Co" in dialog.details.text()
    before = (folder / "A.yml").read_bytes()
    dialog.replace()
    assert len(asked) == 1 and "A:" in asked[0] and "B:" in asked[0]
    assert "connector J1: pn GEN-MD09-F -> EX-MD09-F" in asked[0]
    assert (folder / "A.yml").read_bytes() == before  # No: nothing written
    dialog.ask = lambda text: True  # type: ignore[method-assign]
    dialog.replace()
    assert yaml.safe_load((folder / "A.yml").read_text())["connectors"]["J2"]["mpn"] == (
        "EX-MD9S-01"
    )
    assert (folder / "B.yml.bak").is_file()
    assert dialog.outcome.text().startswith(
        S.PPARTS_DONE.format(old="GEN-MD09-F", new="EX-MD09-F", names="A, B")
    )
    assert _cells(dialog, 0)[5] == ""  # no generic part left


def test_the_open_harness_changes_in_one_undo_step(window: MainWindow, folder: Path) -> None:
    dialog = _open(window, folder / "A.yml")
    dialog.ask = lambda text: True  # type: ignore[method-assign]
    dialog.select_part("GEN-MD09-F")
    dialog.new.setEditText("EX-MD09-F")
    steps = window.store.undo_stack.count()
    dialog.replace()
    assert window.store.undo_stack.count() == steps + 1
    assert window.store.doc.connectors["J1"]["pn"] == "EX-MD09-F"
    assert window.store.is_saved  # it was saved before: saved again
    assert S.PPARTS_OPEN_SAVED.format(name="A") in dialog.outcome.text()
    window.store.undo_stack.undo()
    assert window.store.doc.connectors["J1"]["pn"] == "GEN-MD09-F"


def test_unsaved_work_of_the_open_harness_stays_unsaved(window: MainWindow, folder: Path) -> None:
    window.open_file(folder / "C.yml")
    window.store.apply("edit", lambda d: d.set_connector("J1", mpn=None, pn="GEN-MD09-F"))
    dialog = _open(window, None)
    assert _cells(dialog, 0)[4] == "A, B, C"  # the open harness as it is now
    dialog.ask = lambda text: True  # type: ignore[method-assign]
    dialog.select_part("GEN-MD09-F")
    dialog.new.setEditText("EX-MD09-F")
    dialog.replace()
    assert not window.store.is_saved
    assert S.PPARTS_OPEN_UNSAVED.format(name="C") in dialog.outcome.text()
    assert "pn" not in yaml.safe_load((folder / "C.yml").read_text())["connectors"]["J1"]


def test_a_file_that_cannot_be_written_is_named(
    window: MainWindow, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dialog = _open(window, folder / "C.yml")
    locked = folder / "B.yml"
    before = locked.read_bytes()
    monkeypatch.setattr(part_replace, "can_write", lambda path, *others: path != locked)
    asked: list[str] = []
    dialog.ask = lambda text: asked.append(text) or True  # type: ignore[method-assign]
    dialog.select_part("GEN-MD09-F")
    dialog.new.setEditText("EX-MD09-F")
    dialog.replace()
    assert S.PPARTS_HARNESS_LEFT.format(name="B") in asked[0]
    assert locked.read_bytes() == before
    assert "B (the file or its folder cannot be written)" in dialog.outcome.text()


def test_replace_says_what_is_missing(window: MainWindow, folder: Path) -> None:
    dialog = _open(window, folder / "C.yml")
    dialog.replace()
    assert dialog.outcome.text() == S.PPARTS_CHOOSE
    dialog.select_part("GEN-MD09-F")
    dialog.new.setEditText("GEN-MD09-F")
    dialog.replace()
    assert "replace itself" in dialog.outcome.text()
    dialog.new.setEditText("EX-TYPED-1")
    assert dialog.details.text() == S.PPARTS_NOT_A_PART.format(new="EX-TYPED-1")


def test_the_question_names_the_wires_left_with_their_reason(tmp_path: Path) -> None:
    """R104 TPL-10: a wire part that cannot be written as an mpn is shown as left, not as done."""
    from hds.gui.project_parts_dialog import change_text

    plan = part_replace.ReplacePlan(tmp_path, part_replace.Replacement("GEN-W", "EX-W"))
    plan.changes.append(
        part_replace.HarnessChange(
            "A",
            tmp_path / "A.yml",
            ["cable W1: mpn (not given) -> EX-W"],
            True,
            ["wire W2:1: part_id GEN-W kept: W2 is a 2-wire cable"],
        )  # fmt: skip
    )
    text = change_text(plan)
    assert "cable W1: mpn (not given) -> EX-W" in text
    assert S.PPARTS_KEPT.format(line="wire W2:1: part_id GEN-W kept: W2 is a 2-wire cable") in text
    assert plan.summary().endswith("1 item(s) left")
