# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Diagram > New harnesses… (roadmap R70): one window lists the links (the selected ones, else
every link for the model) with a tick, the harness name, the kind and the harness that builds
it already; Create writes one harness file pair per ticked link at once and the System tab shows
them built. A name of a file of the folder is refused in the window. EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from hds.gui.a11y import unnamed
from hds.gui.block_editor import BlockEditor
from hds.gui.block_harness_commands import ManyHarnessDialog
from hds.gui.main_window import MainWindow
from hds.yaml_writer import HarnessDoc

ROOT = Path(__file__).resolve().parents[2]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    for suffix in (".yml", ".meta.yaml"):
        (folder / f"W101{suffix}").unlink()
    return folder


def _editor(window: MainWindow, folder: Path) -> BlockEditor:
    blocks = window.show_block_diagram(folder)
    assert blocks is not None
    QApplication.processEvents()
    return blocks


def test_the_window_lists_links_and_refuses_a_taken_name(qtbot: object, flatsat: Path) -> None:
    blocks = BlockEditor(flatsat, lock_files=False)
    qtbot.addWidget(blocks)  # type: ignore[attr-defined]
    blocks.load()
    blocks.read_harnesses()
    dialog = ManyHarnessDialog(
        flatsat,
        lambda m: blocks.batch_rows_for(None, m),
        blocks.built_text,
        list(blocks.types.offered_kinds()),
        "Flatsat",
    )
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    assert not unnamed(dialog)
    assert dialog.table.rowCount() == 16
    # every row is as high as its Kind combo, which was cut and overlapped the next row (VIS2-06)
    combo = dialog.table.cellWidget(0, dialog.COL_KIND)
    assert combo is not None
    for n in range(dialog.table.rowCount()):
        assert dialog.table.rowHeight(n) >= combo.sizeHint().height()
    rows = dialog.rows()
    assert [r.interface for r in rows if r.tick] == ["IF-1", "IF-2"]
    assert dialog.ok is not None and dialog.ok.text() == "Create 2"
    assert dialog.table.item(2, dialog.COL_BUILT).text() == "built by W102"  # type: ignore[union-attr]
    # untick one: the button counts
    dialog.table.item(1, dialog.COL_LINK).setCheckState(Qt.CheckState.Unchecked)  # type: ignore[union-attr]
    assert dialog.ok.text() == "Create 1"
    # a name that the folder has: refused in the window, the window stays
    dialog.table.item(0, dialog.COL_NAME).setText("W102")  # type: ignore[union-attr]
    dialog.accept()
    assert dialog.error.isVisibleTo(dialog) and "W102 already" in dialog.error.text()
    assert dialog.result() != dialog.DialogCode.Accepted
    # another kind for a row: the Built cell follows
    kind = dialog.table.cellWidget(2, dialog.COL_KIND)
    kind.setCurrentIndex(kind.findData("Bench"))  # type: ignore[attr-defined]
    assert dialog.table.item(2, dialog.COL_BUILT).text() == "not needed for Bench"  # type: ignore[union-attr]
    # For model: another model fills the rows again (Bench: the EGSE links, all built)
    dialog.model_box.setCurrentIndex(dialog.model_box.findData("Bench"))
    assert dialog.table.rowCount() == 6 and not any(r.tick for r in dialog.rows())
    assert dialog.ok.text() == "Create 0" and not dialog.ok.isEnabled()


def test_new_harnesses_writes_the_files_and_shows_them_built(
    window: MainWindow, flatsat: Path
) -> None:
    blocks = _editor(window, flatsat)
    act = blocks.actions_["new_harnesses"]
    assert act.isEnabled() and act.text() == "New harnesses…"
    assert "new_harnesses" in blocks.MENU  # the Diagram menu
    asked: list[tuple[list[str] | None, str | None]] = []

    def answer(ids: list[str] | None, model: str | None) -> list[object]:
        asked.append((ids, model))
        rows = blocks.batch_rows_for(ids, model or "Flatsat")
        return rows  # type: ignore[return-value]

    blocks.ask_new_harnesses = answer  # type: ignore[method-assign,assignment]
    blocks.canvas.select(["interface:IF-1", "interface:IF-2", "interface:IF-3"])
    act.trigger()
    assert asked[0][0] == ["IF-1", "IF-2", "IF-3"]
    assert (flatsat / "W108.yml").is_file() and (flatsat / "W109.yml").is_file()
    assert not (flatsat / "W110.yml").exists()  # IF-3 is built by W102: not ticked
    assert HarnessDoc.load(flatsat / "W109.yml").meta.harness.implements == ("IF-2",)
    assert "W108, W109" in blocks.last_message
    assert blocks.harnesses_of("IF-1") == ["W108.yml"]
    # nothing selected: every link; all built now, nothing ticked, nothing written
    blocks.canvas.select([])
    before = sorted(p.name for p in flatsat.iterdir())
    assert blocks.new_harnesses(rows=blocks.batch_rows_for(None, "Flatsat")) == []
    assert sorted(p.name for p in flatsat.iterdir()) == before
