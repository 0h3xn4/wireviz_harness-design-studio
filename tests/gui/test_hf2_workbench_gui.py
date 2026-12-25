# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Workbench editing safety (human factors audit 2, batch F2): an edit acts on what the person
sees, and a library or requirement change that loses data can be taken back or says what it
does.

- HF2-02: on the filtered Wires tab, Select all, Delete and Ctrl+G act on the shown rows only.
- HF2-13: Ctrl+G, Ungroup and Delete do nothing to the harness while the System, Pin matrix or
  Preview tab shows.
- HF2-14: Ctrl+G keeps the part data that the grouped wires share, and names what it drops.
- HF2-03: Save as device… under the name of a device with more connectors updates them in it
  by default instead of cutting the device down.
- HF2-11: Edit device… has Ctrl+Z, names a removed connector and the harnesses that use it.
- HF2-12: Edit device… does not overwrite a change of the device made since it opened.
- HF2-04, HF2-15: Design > Requirements… has Ctrl+Z, names the users of a removed ID and carries
  a renamed ID through the harnesses and the block diagram.

The flatsat devices, harnesses and requirement IDs are EXAMPLE data, not a real design."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
import yaml
from conftest import make_active  # the conftest of tests/gui (its folder is on sys.path)
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from hds.gui import strings as S
from hds.gui.commands import cable_id, conn_id, wire_id
from hds.gui.main_window import MainWindow
from hds.gui.new_device_dialog import NewDeviceDialog
from hds.gui.requirements_dialog import RequirementsDialog
from hds.library import add_device_port, find_device, load_library
from hds.reqs import load_requirements

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def fs(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    return folder


def _open(window: MainWindow, path: Path) -> None:
    window.open_file(path)
    window.activateWindow()
    QApplication.processEvents()


def _wires(window: MainWindow) -> list[tuple[str, int]]:
    return [(w.cable, w.wire) for w in window.store.wires()]


def _connectors(folder: Path, name: str) -> list[str]:
    return [e.connector for e in find_device(load_library(folder), name).entries]


# ---- HF2-02: the filtered Wires tab -----------------------------------------------------------
def test_select_all_on_the_filtered_wires_tab_selects_the_shown_rows(
    window: MainWindow, fs: Path
) -> None:
    _open(window, fs / "W101.yml")
    assert len(_wires(window)) == 4
    window.tabs.setCurrentWidget(window.wires)
    window.wires.set_filter("OBC")
    QApplication.processEvents()
    shown = list(window.wires.model.ids)
    assert 0 < len(shown) < 4
    window.wires.view.setFocus()
    # the actions of the keys (a key press reaches a window shortcut only in an active window,
    # which a virtual X server does not always give)
    window.actions_["select_all"].trigger()
    QApplication.processEvents()
    assert window.store.selection == [wire_id(c, n) for c, n in shown]  # no connector either
    window.actions_["delete"].trigger()
    QApplication.processEvents()
    assert sorted(_wires(window)) == sorted(set(_wires_before(fs)) - set(shown))
    assert set(window.store.doc.connectors) == {"PCDU_J2", "OBC_J1", "TRX_J1"}


def _wires_before(fs: Path) -> list[tuple[str, int]]:
    from hds.yaml_writer import HarnessDoc

    return [(w.cable, w.wire) for w in HarnessDoc.load(fs / "W101.yml").wires()]


def test_delete_on_the_wires_tab_leaves_selected_wires_the_filter_hides(
    window: MainWindow, fs: Path
) -> None:
    _open(window, fs / "W101.yml")
    window.store.select([wire_id("W1", 1), wire_id("W2", 1), conn_id("OBC_J1")])
    window.tabs.setCurrentWidget(window.wires)
    window.wires.set_filter("OBC")
    QApplication.processEvents()
    assert ("W2", 1) not in window.wires.model.ids
    assert window.delete_selection()
    left = _wires(window)
    assert ("W2", 1) in left and ("W1", 1) not in left
    assert "OBC_J1" in window.store.doc.connectors  # the table shows no connector
    message = window.statusBar().currentMessage()
    assert S.HIDDEN_LEFT.format(wires=S.N_WIRE) in message


def test_group_on_the_wires_tab_takes_the_shown_wires_only(window: MainWindow, fs: Path) -> None:
    _open(window, fs / "W101.yml")
    window.store.select([wire_id("W1", 1), wire_id("W1", 2), wire_id("W2", 1)])
    window.tabs.setCurrentWidget(window.wires)
    window.wires.set_filter("OBC")
    QApplication.processEvents()
    assert window._selected_wires() == [("W1", 1), ("W1", 2)]


# ---- HF2-13: harness edits only where the harness shows ----------------------------------------
@pytest.mark.parametrize("tab", ["system", "pin_matrix", "preview"])
def test_group_and_delete_change_nothing_on_the_other_tabs(
    window: MainWindow, fs: Path, tab: str
) -> None:
    _open(window, fs / "W101.yml")
    before = _wires(window)
    window.store.select([wire_id("W1", 1), wire_id("W1", 2)])
    window.tabs.setCurrentWidget(getattr(window, tab))
    QApplication.processEvents()
    assert window.group_wires() is None
    assert S.HARNESS_TABS_ONLY.format(what=S.GROUP_WHAT) == window.statusBar().currentMessage()
    assert window.ungroup_cable() is None
    if tab != "system":  # Delete on the System tab is the delete of the diagram
        assert not window.delete_selection()
    assert _wires(window) == before
    assert window.store.is_saved


# ---- HF2-14: Ctrl+G keeps the shared part data -------------------------------------------------
def test_group_keeps_the_bundle_and_its_wire_parts(window: MainWindow, fs: Path) -> None:
    _open(window, fs / "W101.yml")
    window.store.select([wire_id("W1", 1), wire_id("W1", 2)])
    window.tabs.setCurrentWidget(window.harness_page)
    cable = window.group_wires()
    assert cable is not None
    attrs = window.store.doc.cables[cable]
    assert attrs["category"] == "bundle"
    assert attrs["pn"] == ["FS-W22", "FS-W22"]
    assert attrs["mpn"] == ["EX-W22", "EX-W22"]
    assert attrs["type"] == "Wire bundle"
    assert window.statusBar().currentMessage() == S.GROUPED_BUNDLE.format(n=2, cable=cable)


def test_group_names_the_part_data_it_drops(window: MainWindow, fs: Path) -> None:
    _open(window, fs / "W101.yml")

    def edit(doc):  # type: ignore[no-untyped-def]
        del doc.cables["W2"]["pn"]  # the wires of W2 have no part number
        doc.cables["W2"]["length"] = 0.6  # one cable has one length

    window.store.apply("parts", edit)
    window.store.select([wire_id("W1", 1), wire_id("W2", 1)])
    window.tabs.setCurrentWidget(window.harness_page)
    cable = window.group_wires()
    assert cable is not None
    assert "pn" not in window.store.doc.cables[cable]
    message = window.statusBar().currentMessage()
    assert S.PART_FIELD_NAMES["pn"] in message and cable in message
    assert window.store.selection == [cable_id(cable)]


# ---- HF2-03: Save as device… updates the connectors in an existing device ----------------------
def test_save_as_device_updates_the_connector_and_keeps_the_others(
    window: MainWindow, fs: Path
) -> None:
    lib = fs / "library"
    before = _connectors(lib, "OBC")
    assert len(before) > 1 and "J1" in before
    _open(window, fs / "W101.yml")
    window.store.select([conn_id("OBC_J1")])
    dialog = window.save_as_device()
    assert isinstance(dialog, NewDeviceDialog) and dialog.name.text() == "OBC"
    asked: list[tuple[str, list[str], list[str]]] = []

    def ask(name: str, new: list[str], dropped: list[str]) -> str:
        asked.append((name, new, dropped))
        return "update"

    dialog.ask_update = ask  # type: ignore[method-assign]
    dialog.confirm_replace = lambda _n: pytest.fail("asked the plain question")  # type: ignore[assignment]
    assert dialog.save() is not None
    assert asked == [("OBC", ["J1"], [c for c in before if c != "J1"])]
    assert _connectors(lib, "OBC") == before
    assert dialog.outcome.text().startswith(
        S.DEVICE_UPDATED.format(new="J1", name="OBC", file="OBC.yml")
    )


def test_save_as_device_replace_and_cancel_are_still_there(window: MainWindow, fs: Path) -> None:
    lib = fs / "library"
    _open(window, fs / "W101.yml")
    window.store.select([conn_id("OBC_J1")])
    dialog = window.save_as_device()
    assert dialog is not None
    dialog.ask_update = lambda *_a: None  # type: ignore[method-assign]
    assert dialog.save() is None
    assert len(_connectors(lib, "OBC")) > 1
    assert dialog.outcome.text() == S.NOT_REPLACED.format(name="OBC")
    dialog.ask_update = lambda *_a: "replace"  # type: ignore[method-assign]
    assert dialog.save() is not None
    assert _connectors(lib, "OBC") == ["J1"]


# ---- HF2-11, HF2-12: Edit device… --------------------------------------------------------------
def _edit_obc(window: MainWindow, fs: Path) -> NewDeviceDialog:
    _open(window, fs / "W101.yml")
    devices = window.show_devices()
    QApplication.processEvents()
    dialog = devices.edit_device("OBC")
    assert dialog is not None
    return dialog


def test_edit_device_undoes_a_removed_connector_and_names_it(
    window: MainWindow, fs: Path, qtbot: Any
) -> None:
    dialog = _edit_obc(window, fs)
    rows = [r[0] for r in dialog.connector_rows]
    pins = len(dialog.pin_rows[0])
    assert dialog.edit_connector(0, 0, "")  # Delete on the ID: the connector and its pins go
    assert [r[0] for r in dialog.connector_rows] == rows[1:]
    gone = S.DEVICE_CONNECTOR_GONE.format(cid=rows[0], pins=S.N_PINS.format(n=pins))
    assert dialog.outcome.text() == S.CONNECTORS_REMOVED.format(what=gone)
    make_active(qtbot, dialog)  # the key reaches the shortcut of the active window only
    QTest.keyClick(dialog.connector_table, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    QApplication.processEvents()
    assert [r[0] for r in dialog.connector_rows] == rows, (
        f"Ctrl+Z did not undo: {dialog.outcome.text()!r}, active {QApplication.activeWindow()!r}"
    )
    assert len(dialog.pin_rows[0]) == pins
    assert dialog.redo() and [r[0] for r in dialog.connector_rows] == rows[1:]
    assert dialog.undo() and dialog.edit_pin(0, 1, "SIG_EX")
    assert dialog.undo() and dialog.pin_rows[0][0][1] != "SIG_EX"


def test_edit_device_save_names_the_harnesses_that_use_it(window: MainWindow, fs: Path) -> None:
    dialog = _edit_obc(window, fs)
    assert dialog.edit_connector(0, 1, "28 V power (EXAMPLE, edited)")
    assert dialog.save() is not None
    text = dialog.outcome.text()
    # only the harnesses whose connector now differs from the library (CHK-A04): W101 uses
    # the edited J1; W104 uses J2, which did not change
    assert "W101" in text and "W104" not in text
    assert S.DEVICE_USED_BY.split("}")[1].split(":")[0] in text


def test_edit_device_does_not_overwrite_a_later_change(window: MainWindow, fs: Path) -> None:
    lib = fs / "library"
    dialog = _edit_obc(window, fs)
    add_device_port(lib, "OBC", "J9")  # the System tab adds a port meanwhile
    asked: list[str] = []
    dialog.ask_changed = lambda name, _c=(): asked.append(name) or None  # type: ignore[method-assign]
    assert dialog.save() is None
    assert asked == ["OBC"] and "J9" in _connectors(lib, "OBC")
    dialog.ask_changed = lambda *_a: "reload"  # type: ignore[method-assign]
    assert dialog.save() is None
    assert "J9" in [r[0] for r in dialog.connector_rows]
    assert dialog.outcome.text().startswith(S.DEVICE_RELOADED.format(name="OBC"))
    dialog.ask_changed = lambda *_a: pytest.fail("asked again")  # type: ignore[method-assign]
    assert dialog.save() is not None  # read again: nothing changed since
    assert "J9" in _connectors(lib, "OBC")


def test_replace_anyway_saves_the_window(window: MainWindow, fs: Path) -> None:
    lib = fs / "library"
    dialog = _edit_obc(window, fs)
    add_device_port(lib, "OBC", "J9")
    dialog.ask_changed = lambda *_a: "replace"  # type: ignore[method-assign]
    assert dialog.save() is not None
    assert "J9" not in _connectors(lib, "OBC")


# ---- HF2-04, HF2-15: Design > Requirements… ----------------------------------------------------
def _reqs(window: MainWindow, fs: Path) -> RequirementsDialog:
    _open(window, fs / "W102.yml")
    dialog = window.show_requirements()
    assert isinstance(dialog, RequirementsDialog)
    QApplication.processEvents()
    return dialog


def _row(dialog: RequirementsDialog, rid: str) -> int:
    return [r[0] for r in dialog.rows].index(rid)


def test_a_removed_requirement_comes_back_with_ctrl_z(
    window: MainWindow, fs: Path, qtbot: Any
) -> None:
    dialog = _reqs(window, fs)
    config = fs / "config"
    title = dialog.rows[_row(dialog, "REQ-FS-010")][1]
    assert dialog.edit(_row(dialog, "REQ-FS-010"), 0, "")
    known = load_requirements(config)
    assert known is not None and "REQ-FS-010" not in known.ids
    text = dialog.outcome.text()
    assert "REQ-FS-010" in text and "W101" in text and "block PCDU" in text
    assert S.REQS_UNDO_HINT in text
    make_active(qtbot, dialog)  # the key reaches the shortcut of the active window only
    QTest.keyClick(dialog.table, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    QApplication.processEvents()
    known = load_requirements(config)
    assert known is not None and known.title("REQ-FS-010") == title
    assert dialog.outcome.text() == S.REQS_UNDONE
    assert dialog.redo()
    known = load_requirements(config)
    assert known is not None and "REQ-FS-010" not in known.ids


def test_a_renamed_requirement_follows_into_the_harnesses_and_blocks(
    window: MainWindow, fs: Path
) -> None:
    dialog = _reqs(window, fs)
    asked: list[tuple[str, str, list[str]]] = []

    def ask(plan, old, new):  # type: ignore[no-untyped-def]
        asked.append((old, new, plan.files))
        return True

    dialog.ask_carry = ask  # type: ignore[method-assign]
    assert dialog.edit(_row(dialog, "REQ-FS-010"), 0, "REQ-FS-012")
    assert asked and asked[0][:2] == ("REQ-FS-010", "REQ-FS-012")
    assert {"W101.meta.yaml", "system.blocks.yaml"} <= set(asked[0][2])
    w101 = yaml.safe_load((fs / "W101.meta.yaml").read_text(encoding="utf-8"))
    assert w101["harness"]["reqs"] == ["REQ-FS-012", "REQ-FS-011"]
    assert "REQ-FS-010" not in (fs / "system.blocks.yaml").read_text(encoding="utf-8")
    # the open harness (W102, saved) was read again with the new ID
    assert window.store.doc.meta.harness.reqs == ("REQ-FS-012", "REQ-FS-011")
    assert window.store.is_saved
    assert dialog.undo()
    w101 = yaml.safe_load((fs / "W101.meta.yaml").read_text(encoding="utf-8"))
    assert w101["harness"]["reqs"] == ["REQ-FS-010", "REQ-FS-011"]
    assert window.store.doc.meta.harness.reqs == ("REQ-FS-010", "REQ-FS-011")


def test_only_here_names_the_users_of_the_old_id(window: MainWindow, fs: Path) -> None:
    dialog = _reqs(window, fs)
    dialog.ask_carry = lambda *_a: False  # type: ignore[method-assign]
    assert dialog.edit(_row(dialog, "REQ-FS-010"), 0, "REQ-FS-012")
    assert "REQ-FS-010" in (fs / "W101.meta.yaml").read_text(encoding="utf-8")
    assert S.REQS_STILL_NAMED.split("{")[0] in dialog.outcome.text()
    assert "W101" in dialog.outcome.text()


def test_a_rename_reaches_unsaved_work(window: MainWindow, fs: Path) -> None:
    dialog = _reqs(window, fs)
    window.store.apply("dirty", lambda d: d.cables["W1"].update(notes="EXAMPLE note"))
    assert not window.store.is_saved
    dialog.ask_carry = lambda *_a: True  # type: ignore[method-assign]
    assert dialog.edit(_row(dialog, "REQ-FS-010"), 0, "REQ-FS-012")
    assert window.store.doc.meta.harness.reqs == ("REQ-FS-012", "REQ-FS-011")
    assert window.store.doc.cables["W1"]["notes"] == "EXAMPLE note"  # the work stays
