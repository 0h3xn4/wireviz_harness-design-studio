# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R161 check pass, batch G7: the small fixes of the Workbench (CHK-B06, B12, B13, C06, C08)."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QApplication
from test_block_ports_gui import _editor, project  # noqa: F401  (the fixture of the ports)
from test_main_window import _two_connectors

from hds.gui import dialogs, untitled
from hds.gui.main_window import MainWindow
from hds.gui.metadata import set_value


# ---- CHK-B06: Ctrl+Y redoes, also where the platform gives Ctrl+Shift+Z only (xcb) -------------
def test_redo_has_ctrl_y_where_the_platform_leaves_it_out(monkeypatch: pytest.MonkeyPatch) -> None:
    class XcbKeys:  # QKeySequence as xcb gives it: Redo is Ctrl+Shift+Z only
        StandardKey = QKeySequence.StandardKey

        def __new__(cls, text: str) -> QKeySequence:  # type: ignore[misc]
            return QKeySequence(text)

        @staticmethod
        def keyBindings(key: QKeySequence.StandardKey) -> list[QKeySequence]:
            return [QKeySequence("Ctrl+Shift+Z")]

    monkeypatch.setattr(dialogs, "QKeySequence", XcbKeys)
    keys = [k.toString() for k in dialogs.redo_keys()]
    assert keys == ["Ctrl+Shift+Z", "Ctrl+Y"]


def test_the_redo_action_and_the_windows_take_ctrl_y(window: MainWindow) -> None:
    keys = [k.toString() for k in window.actions_["redo"].shortcuts()]
    assert "Ctrl+Y" in keys and len(keys) == len(set(keys))
    assert keys[0] == QKeySequence(QKeySequence.StandardKey.Redo).toString()  # shown in the menu


# ---- CHK-B12: a port link to a block without a port says so -----------------------------------
def test_a_port_link_to_a_block_without_a_port_names_it(
    window: MainWindow,
    project: Path,  # noqa: F811
) -> None:
    blocks = _editor(window, project)
    assert blocks.port_link("OBC", "Payload", "J102", "J102", kind="data")
    assert "Both ports with this interface name fit it" in blocks.last_message
    assert blocks.port_link("OBC", "PCDU", "J1", None, kind="power")
    assert "Both ports" not in blocks.last_message
    assert "PCDU has no port for it yet (Diagram > Port > Add port…)" in blocks.last_message


# ---- CHK-B13: a new harness with only a title gets its autosave copy --------------------------
def test_a_title_alone_gets_an_autosave_copy(window: MainWindow) -> None:
    assert window.store.is_empty and not window.autosave_timer.isActive()
    window.store.apply("Title", lambda d: set_value(d, ("title",), "CRASH-EDIT (EXAMPLE)") or True)
    assert window.store.is_empty  # no connector, no cable: the work is the title
    assert window.autosave_timer.isActive()
    assert window.autosave_now()
    window.untitled.release()  # as after a crash
    kept = untitled.kept_copies()
    assert len(kept) == 1
    assert kept[0].load().data["metadata"]["title"] == "CRASH-EDIT (EXAMPLE)"
    window.store.undo_stack.undo()  # back to the new document: no copy is needed
    assert not window.store.has_work


# ---- CHK-C06: Tab reaches the head of the System tab; its description is not the head again ----
def test_tab_reaches_the_system_head_without_hearing_it_twice(
    window: MainWindow,
    project: Path,  # noqa: F811
) -> None:
    blocks = _editor(window, project)
    head = blocks.counts
    assert head.focusPolicy() & Qt.FocusPolicy.TabFocus
    assert head.text().startswith("Saved")
    assert head.text() not in head.accessibleDescription()
    assert head.accessibleDescription() and head.accessibleDescription() in head.toolTip()
    head.setFocus(Qt.FocusReason.TabFocusReason)
    QApplication.processEvents()


# ---- CHK-C08: a plan filled in after the export is not "out of date" --------------------------
def test_a_filled_plan_is_named_as_filled_in(window: MainWindow, tmp_path: Path) -> None:
    _two_connectors(window.store)
    dialog = window.show_export()
    out = tmp_path / "out"
    dialog.folder.edit.setText(str(out))
    assert dialog.export(wait=True) is not None
    plan = out / "harness.ods"
    plan.write_bytes(plan.read_bytes() + b"\n")  # as the bench saves it with its results
    text = dialog.check_folder()
    assert text.startswith("harness.ods was filled in after the export. An export keeps what")
    assert "out of date" not in text and "((" not in text and ")" not in text
