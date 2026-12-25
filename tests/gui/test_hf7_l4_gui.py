# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 7, batch L4 (R-HFF-29, R-HFF-30): typed text and Cut on the overview.

A prefix typed in the Types window that Design > Types… opens from the Harness tab is asked
about when the Workbench closes, and the window stays when its close is refused (HF7-07). A
cancelled or refused Set prefix keeps the typed text (HF7-16). Edit > Cut and Paste change
nothing on the connection overview and say so, as Delete does (HF7-08). A refused Inspector value
names the field, not the file path (HF7-18). Each test fails before the fix. All values are
EXAMPLE data (a copy of the flatsat example, or invented connectors)."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtWidgets import QApplication

from hds.gui import strings as S
from hds.gui.commands import conn_id, wire_id
from hds.gui.main_window import MainWindow
from hds.gui.types_dialog import TypesDialog
from hds.meta import Point
from hds.vocabulary import load_types
from hds.yaml_writer import HarnessDoc

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    root = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, root, ignore=shutil.ignore_patterns("inputs"))
    return root


def _harness_types(window: MainWindow, yml: Path) -> TypesDialog:
    """Design > Types… from the Harness tab of the open harness `yml`."""
    assert window.open_file(yml)
    window.tabs.setCurrentWidget(window.harness_page)
    dialog = window.show_types()
    QApplication.processEvents()
    assert isinstance(dialog, TypesDialog) and dialog.isVisible()
    assert window.dialogs["types"] is dialog
    return dialog


# ---- HF7-07: Types… from the Harness tab ---------------------------------------------------------
def test_closing_the_workbench_asks_about_a_prefix_typed_in_harness_types(
    window: MainWindow, flatsat: Path
) -> None:
    """Fails before: the Types window of the Harness tab was not asked; the Workbench closed and
    the typed prefix was lost."""
    types = _harness_types(window, flatsat / "W201.yml")
    before = load_types(types.config_dir).joint_prefix
    asked: list[str] = []
    answer = ["cancel"]
    types.ask_typed = lambda items: asked.append(items) or answer[0]  # type: ignore[method-assign]
    types.joint_prefix.setText("SJX")
    assert not window.close()
    assert window.isVisible() and types.isVisible() and types.joint_prefix.text() == "SJX"
    assert len(asked) == 1 and "'SJX'" in asked[0]
    answer[0] = "discard"
    assert window.close()
    assert len(asked) == 2  # one question per close, never a second one for the same window
    assert not window.isVisible()
    assert load_types(types.config_dir).joint_prefix == before


def test_another_folder_keeps_the_types_window_whose_close_was_refused(
    window: MainWindow, flatsat: Path, tmp_path: Path
) -> None:
    """Fails before: Types… for another project dropped the old window from the Workbench even
    when its close was cancelled, so closing the Workbench never asked about its typed prefix."""
    types = _harness_types(window, flatsat / "W201.yml")
    types.ask_typed = lambda items: "cancel"  # type: ignore[method-assign]
    types.splice_prefix.setText("SPX")
    other = tmp_path / "other"
    other.mkdir()
    shutil.copy(flatsat / "W201.yml", other / "W201.yml")
    assert window.open_file(other / "W201.yml")
    assert window.show_types() is types  # the typed prefix stays with its window
    assert window.dialogs["types"] is types and types.splice_prefix.text() == "SPX"
    assert not window.confirm_drafts()
    types.ask_typed = lambda items: "discard"  # type: ignore[method-assign]
    assert window.confirm_drafts()


# ---- HF7-16: a cancelled Set prefix keeps the typed text -----------------------------------------
@pytest.fixture
def types(qtbot: Any, tmp_path: Path) -> TypesDialog:
    cfg = tmp_path / "config"
    cfg.mkdir()
    dialog = TypesDialog(tmp_path, cfg)
    qtbot.addWidget(dialog)
    dialog.present()
    return dialog


@pytest.mark.parametrize("which", ["joint", "splice"])
def test_cancel_in_the_change_preview_keeps_the_typed_prefix(
    types: TypesDialog, which: str
) -> None:
    """Fails before: Cancel in "Change the project" put the file value back over the typed
    prefix, so Esc and close no longer asked about it."""
    edit = types.joint_prefix if which == "joint" else types.splice_prefix
    set_prefix = types.set_joint_prefix if which == "joint" else types.set_splice_prefix
    file_value = edit.text()
    types.confirm = lambda lines: False  # type: ignore[method-assign]  # Cancel
    edit.setText("QX")
    assert not set_prefix()
    assert edit.text() == "QX" and types.outcome.text() == S.TYPES_CANCELLED
    assert [e for e, _set in types.typed_prefixes()] == [edit]
    asked: list[str] = []
    types.ask_typed = lambda items: asked.append(items) or "discard"  # type: ignore[method-assign]
    assert types.close()  # still asked, and Discard shows the file value again
    assert len(asked) == 1 and edit.text() == file_value


def test_a_refused_prefix_keeps_the_typed_text_and_a_done_set_shows_the_file(
    types: TypesDialog,
) -> None:
    types.confirm = lambda lines: True  # type: ignore[method-assign]
    types.joint_prefix.setText("S J")  # a space: refused
    assert not types.set_joint_prefix()
    assert types.joint_prefix.text() == "S J"
    types.joint_prefix.setText(" BJ ")
    assert types.set_joint_prefix()
    assert types.joint_prefix.text() == "BJ" and types.typed_prefixes() == []


# ---- HF7-08: Cut and Paste on the connection overview --------------------------------------------
def _harness(doc: HarnessDoc) -> bool:
    doc.add_connector("J1", "1-4", type="EXAMPLE plug")
    doc.add_connector("J2", "1-4")
    doc.add_wire(("J1", "1"), ("J2", "1"))
    doc.add_wire(("J1", "2"), ("J2", "2"))
    doc.meta.layout["J1"] = Point(0, 0)
    doc.meta.layout["J2"] = Point(400, 0)
    return True


def _overview(window: MainWindow, qtbot: Any) -> MainWindow:
    assert window.store.apply("set-up", _harness)
    window.store.undo_stack.clear()
    window.tabs.setCurrentWidget(window.harness_page)
    window.show_overview(True)
    assert window.harness_page.currentWidget() is window.overview
    qtbot.waitUntil(lambda: window.overview.lay is not None)
    window.overview.choose("node:J2")
    assert window.store.selection == [conn_id("J2")]
    return window


def test_cut_on_the_connection_overview_cuts_nothing(window: MainWindow, qtbot: Any) -> None:
    """Fails before: Edit > Cut took J2 and its wires out of the harness from the overview."""
    store = _overview(window, qtbot).store
    assert window.actions_["cut"].isEnabled()  # as Delete: the key and the menu say why
    window.actions_["cut"].trigger()
    assert "J2" in store.doc.connectors and len(store.doc.wires()) == 2
    assert store.undo_stack.count() == 0 and store.is_saved
    assert window.statusBar().currentMessage() == S.OVERVIEW_CUT
    assert window.harness_page.currentWidget() is window.overview
    window.show_overview(False)  # on the wire drawing it cuts as before
    assert window.cut()
    assert "J2" not in store.doc.connectors


def test_the_edit_keys_reach_the_connection_overview(window: MainWindow, qtbot: Any) -> None:
    """Fails before: Ctrl+X on the overview did nothing and said nothing (the keys acted on the
    wire drawing only), while the menu cut."""
    _overview(window, qtbot)
    for key in ("copy", "cut", "paste"):
        assert window.actions_[key] in window.overview.actions()


def test_paste_on_the_connection_overview_changes_nothing(window: MainWindow, qtbot: Any) -> None:
    store = _overview(window, qtbot).store
    assert window.copy() is not None  # Copy reads the harness: it stays
    assert window.statusBar().currentMessage().startswith(S.COPIED_ITEMS.split("{")[0])
    assert window.paste() is None
    assert sorted(store.doc.connectors) == ["J1", "J2"] and store.undo_stack.count() == 0
    assert window.statusBar().currentMessage() == S.OVERVIEW_PASTE
    window.show_overview(False)
    assert window.paste()  # on the wire drawing the copy comes in as before
    assert len(store.doc.connectors) == 3


# ---- HF7-18: the Inspector names the field, not the file path ------------------------------------
def test_a_refused_value_names_the_field_not_the_file_path(window: MainWindow) -> None:
    """Fails before: "Set pigtail lead length: connectors.J1.pigtail_length: give the length
    …"."""
    assert window.store.apply("set-up", _harness)
    window.tabs.setCurrentWidget(window.harness_page)
    window.store.select([conn_id("J1")])
    QApplication.processEvents()
    assert not window.inspector.set_value("pigtail_length", "150")
    message = window.statusBar().currentMessage()
    assert message.startswith(
        S.UNDO_SET_FIELD.format(label=S.FIELD_LABELS["pigtail_length"].lower())
    )
    assert "connectors." not in message and "pigtail_length" not in message
    # no value quoted, as every sidecar message (META_FORMAT.md, DOCS-52)
    assert "150 mm" in message and "'150'" not in message
    assert "J1" not in window.store.doc.meta.connectors


def test_a_refused_wire_value_names_the_field_not_the_file_path(window: MainWindow) -> None:
    """Fails before: "Set strip b (mm): wires.W1.1.strip_b_mm: give a number of 0 or more …"."""
    assert window.store.apply("set-up", _harness)
    window.tabs.setCurrentWidget(window.harness_page)
    cable = window.store.doc.wires()[0].cable
    window.store.select([wire_id(cable, 1)])
    QApplication.processEvents()
    assert not window.inspector.set_value("strip_b_mm", "-3")
    message = window.statusBar().currentMessage()
    assert "wires." not in message and "strip_b_mm" not in message
    assert "give a number of 0 or more" in message
