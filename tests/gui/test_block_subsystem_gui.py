# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Export subsystem picture… in the block diagram editor (roadmap R29): File menu, the menu of a
frame and the menu of the Export button write the picture of one subsystem with its partners,
the same as `blocks export --subsystem`; nothing is stored in the file."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QInputDialog, QToolButton

from hds.block_outputs import png, svg
from hds.blocks import FILE_NAME, load_blocks
from hds.gui.block_window import BlockWindow

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "src" / "hds" / "examples" / FILE_NAME


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    out = tmp_path / "project"
    out.mkdir()
    (out / FILE_NAME).write_text(EXAMPLE.read_text(encoding="utf-8"), encoding="utf-8")
    return out


def _open(folder: Path, qtbot: object) -> BlockWindow:
    window = BlockWindow(folder, lock_files=False)
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    window.ask_unsaved = lambda: "discard"  # type: ignore[method-assign]
    window.load()
    window.show()
    QApplication.processEvents()
    return window


def test_export_subsystem_picture_matches_the_command(folder: Path, qtbot: object) -> None:
    window = _open(folder, qtbot)
    before = (folder / FILE_NAME).read_bytes()
    out = window.export_subsystem_picture("Power", folder / "power.svg")
    assert out == folder / "power.svg"
    assert out.read_text(encoding="utf-8") == svg(window.diagram, subsystem="Power")
    shot = window.export_subsystem_picture("Power", folder / "power.png")
    assert shot is not None and shot.read_bytes() == png(window.diagram, subsystem="Power")
    assert (folder / FILE_NAME).read_bytes() == before  # nothing is stored
    assert not window.undo_stack.count()
    # the diagram of the file draws the same picture as the window
    assert svg(load_blocks(folder / FILE_NAME), subsystem="Power") == out.read_text(
        encoding="utf-8"
    )


def test_the_selected_frame_is_the_subsystem(folder: Path, qtbot: object) -> None:
    window = _open(folder, qtbot)
    window.canvas.select(["subsystem:Avionics"])
    assert window.selected_subsystem() == "Avionics"
    out = window.export_subsystem_picture(path=folder / "x.svg")
    assert out is not None
    assert out.read_text(encoding="utf-8") == svg(window.diagram, subsystem="Avionics")
    window.canvas.select(["block:OBC"])
    assert window.selected_subsystem() is None


def test_without_a_selected_frame_the_user_picks_one(
    folder: Path, qtbot: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = _open(folder, qtbot)
    asked: list[list[str]] = []

    def pick(*args: object) -> tuple[str, bool]:
        asked.append(list(args[3]))  # type: ignore[call-overload]
        return "TVAC test setup", True

    monkeypatch.setattr(QInputDialog, "getItem", staticmethod(pick))
    out = window.export_subsystem_picture(path=folder / "tvac.svg")
    assert asked == [["Spacecraft", "Avionics", "Power", "Payload module", "TVAC test setup"]]
    assert out is not None and "TVAC test setup and its partners" in out.read_text("utf-8")
    monkeypatch.setattr(QInputDialog, "getItem", staticmethod(lambda *a: ("", False)))
    assert window.export_subsystem_picture(path=folder / "none.svg") is None
    assert not (folder / "none.svg").exists()


def test_the_entries_are_in_the_file_menu_the_frame_menu_and_the_export_button(
    folder: Path, qtbot: object
) -> None:
    window = _open(folder, qtbot)
    act = window.actions_["export_subsystem"]
    assert act.text() == "Export subsystem picture…"
    file_menu = window.menuBar().actions()[0].menu()
    assert act in file_menu.actions()  # type: ignore[union-attr]
    assert window.canvas.frame_actions == [act]
    assert act not in window.canvas.item_actions  # a block's menu does not offer it
    button = window.toolbar.widgetForAction(window.actions_["export"])
    assert isinstance(button, QToolButton)
    assert button.popupMode() == QToolButton.ToolButtonPopupMode.MenuButtonPopup
    assert button.menu() is not None and act in button.menu().actions()


def test_no_subsystem_or_an_error_writes_nothing(tmp_path: Path, qtbot: object) -> None:
    (tmp_path / FILE_NAME).write_text(
        "format: 1\nblocks:\n  OBC: {type: flight, models: [FM]}\n", encoding="utf-8"
    )
    window = _open(tmp_path, qtbot)
    assert window.export_subsystem_picture(path=tmp_path / "a.svg") is None
    assert "no subsystem" in window.statusBar().currentMessage()
    (tmp_path / FILE_NAME).write_text(
        "format: 1\nsubsystems:\n  P: {}\nblocks:\n  OBC: {type: flight, models: [FM], "
        "subsystem: P}\ninterfaces:\n- {id: IF-1, from: OBC, to: Nowhere, type: data}\n",
        encoding="utf-8",
    )
    window.load()
    assert window.export_subsystem_picture("P", tmp_path / "b.svg") is None
    assert not list(tmp_path.glob("*.svg"))
