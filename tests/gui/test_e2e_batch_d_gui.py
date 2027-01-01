# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Fix batch D of the end-to-end test of 6.43.1, the Workbench part.

- E2E-S-09: a requirement renamed in Design > Requirements… keeps the undo history of the System
  tab: its diagram and each of its undo steps take the new ID, and Ctrl+Z there still takes back
  the person's own drawing steps. Only when the diagram file changed in more is it read again,
  and then the status bar says that its undo history starts again.

The flatsat devices, harnesses and requirement IDs are EXAMPLE data, not a real design."""

from __future__ import annotations

import shutil
from dataclasses import replace
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from hds.blocks import FILE_NAME, Diagram
from hds.gui import strings as S
from hds.gui.block_file_commands import renamed_reqs
from hds.gui.main_window import MainWindow
from hds.gui.requirements_dialog import RequirementsDialog

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def fs(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    return folder


def _noted(editor, block: str, text: str) -> bool:  # type: ignore[no-untyped-def]
    def edit(d: Diagram) -> Diagram:
        blocks = tuple(replace(b, notes=text) if b.name == block else b for b in d.blocks)
        return replace(d, blocks=blocks)

    return bool(editor.apply(edit, f"note of {block}"))


def _project(window: MainWindow, fs: Path):  # type: ignore[no-untyped-def]
    assert window.open_project(fs)
    editor = window.system.editor
    assert editor is not None
    window.tabs.setCurrentWidget(window.system)
    QApplication.processEvents()
    return editor


def _rename(window: MainWindow, old: str, new: str) -> RequirementsDialog:
    dialog = window.show_requirements()
    assert isinstance(dialog, RequirementsDialog)
    dialog.ask_carry = lambda *_a: True  # type: ignore[method-assign]
    row = [r[0] for r in dialog.rows].index(old)
    assert dialog.edit(row, 0, new)
    QApplication.processEvents()
    return dialog


def test_a_requirement_rename_keeps_the_undo_steps_of_the_system_tab(
    window: MainWindow, fs: Path
) -> None:
    editor = _project(window, fs)
    assert _noted(editor, "OBC", "EXAMPLE first")
    assert _noted(editor, "SAS", "EXAMPLE second")
    assert editor.undo_stack.count() == 2
    dialog = _rename(window, "REQ-FS-010", "REQ-FS-010A")
    # the file and the editor both have the new ID; the two drawing steps are still there
    assert "REQ-FS-010A" in (fs / FILE_NAME).read_text(encoding="utf-8")
    assert editor.diagram.block("PCDU").reqs == ("REQ-FS-010A",)
    assert editor.undo_stack.count() == 2
    assert not editor.changed_on_disk()
    assert S.REQS_SYSTEM_UNDO_CLEARED not in editor.last_message
    # Ctrl+Z in the Requirements window takes the rename back, and the steps still stay
    assert dialog.undo()
    QApplication.processEvents()
    assert editor.diagram.block("PCDU").reqs == ("REQ-FS-010",)
    assert editor.undo_stack.count() == 2
    assert dialog.redo()
    QApplication.processEvents()
    assert editor.diagram.block("PCDU").reqs == ("REQ-FS-010A",)
    # Ctrl+Z on the System tab takes back the drawing steps, not the rename
    editor.undo_stack.undo()
    QApplication.processEvents()
    assert editor.diagram.block("SAS").notes != "EXAMPLE second"
    assert editor.diagram.block("PCDU").reqs == ("REQ-FS-010A",)
    editor.undo_stack.undo()
    QApplication.processEvents()
    assert editor.diagram.block("OBC").notes != "EXAMPLE first"
    assert editor.diagram.block("PCDU").reqs == ("REQ-FS-010A",)
    assert "REQ-FS-010A" in (fs / FILE_NAME).read_text(encoding="utf-8")
    editor.undo_stack.redo()
    QApplication.processEvents()
    assert editor.diagram.block("OBC").notes == "EXAMPLE first"
    assert editor.diagram.block("PCDU").reqs == ("REQ-FS-010A",)


def test_a_diagram_changed_in_more_is_read_again_and_the_status_bar_says_so(
    window: MainWindow, fs: Path
) -> None:
    editor = _project(window, fs)
    assert _noted(editor, "OBC", "EXAMPLE first")
    path = fs / FILE_NAME
    text = path.read_text(encoding="utf-8")
    # another program changed the file too (a note of SAS) before the rename
    path.write_text(text.replace("Solar array simulator (EXAMPLE)", "SAS (EXAMPLE)"), "utf-8")
    messages: list[str] = []
    window.show_message = messages.append  # type: ignore[method-assign]
    _rename(window, "REQ-FS-010", "REQ-FS-010A")
    assert editor.undo_stack.count() == 0
    assert editor.diagram.block("SAS").notes == "SAS (EXAMPLE)"
    assert editor.diagram.block("PCDU").reqs == ("REQ-FS-010A",)
    assert any(S.REQS_SYSTEM_UNDO_CLEARED in m for m in messages)


def test_renamed_reqs_leaves_a_list_that_holds_the_new_id() -> None:
    d = Diagram.from_dict(
        {
            "format": 1,
            "blocks": {
                "A": {"type": "obc", "reqs": ["R-1", "R-2"]},
                "B": {"type": "obc", "reqs": ["R-1"]},
            },
            "interfaces": [
                {"id": "IF-1", "from": "A", "to": "B", "name": "L", "type": "data", "reqs": ["R-1"]}
            ],
        }
    )
    after = renamed_reqs(d, {"R-1": "R-2"})
    assert after.block("A").reqs == ("R-1", "R-2")  # holds R-2 already: left as it is
    assert after.block("B").reqs == ("R-2",)
    assert after.interfaces[0].reqs == ("R-2",)
