# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Requirements and device windows (human factors audit 3, batch G4): an undo says what it could
not take back, a rename from another window is not taken back by Ctrl+Z in the main window, and
Read again in Edit device… keeps the typing as an undo step and says what changed on disk.

- HF3-11: Ctrl+Z in Design > Requirements… names each project file that changed since the
  carried rename and still names the other ID, in the outcome line and a message box.
- HF3-12: a requirement rename carried into an open harness with unsaved work goes under the
  unsaved steps: Ctrl+Z in the main window takes back the person's own last edit, not the rename.
- HF3-13: Edit device…: "Read again" is an undo step of the window, and the question lists what
  differs on disk (connector, field, old -> new); Replace anyway names the .bak copy.

The flatsat devices, harnesses and requirement IDs are EXAMPLE data, not a real design."""

from __future__ import annotations

import shutil
from dataclasses import replace
from pathlib import Path

import pytest
import yaml
from PySide6.QtWidgets import QApplication

from hds.gui import strings as S
from hds.gui.main_window import MainWindow
from hds.gui.new_device_dialog import NewDeviceDialog, device_changes
from hds.gui.requirements_dialog import RequirementsDialog
from hds.library import DeviceConnector, add_device_port, read_device, save_device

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


def _reqs(window: MainWindow, fs: Path) -> RequirementsDialog:
    _open(window, fs / "W102.yml")
    dialog = window.show_requirements()
    assert isinstance(dialog, RequirementsDialog)
    QApplication.processEvents()
    dialog.ask_carry = lambda *_a: True  # type: ignore[method-assign]
    return dialog


def _row(dialog: RequirementsDialog, rid: str) -> int:
    return [r[0] for r in dialog.rows].index(rid)


def _harness_reqs(path: Path) -> list[str]:
    return list(yaml.safe_load(path.read_text(encoding="utf-8"))["harness"]["reqs"])


# ---- HF3-11 ------------------------------------------------------------------------------------
def test_undo_of_a_rename_names_the_files_it_left(window: MainWindow, fs: Path) -> None:
    dialog = _reqs(window, fs)
    warned: list[str] = []
    dialog.warn_files = warned.append  # type: ignore[method-assign]
    assert dialog.edit(_row(dialog, "REQ-FS-010"), 0, "REQ-FS-010A")
    w101 = fs / "W101.meta.yaml"
    assert "REQ-FS-010A" in _harness_reqs(w101)
    # a colleague adds an ID right next to it in W101 and saves: the value no longer matches
    text = w101.read_text(encoding="utf-8")
    w101.write_text(text.replace("REQ-FS-010A", "REQ-FS-010B", 1), encoding="utf-8")
    assert dialog.undo()
    out = dialog.outcome.text()
    assert out != S.REQS_UNDONE
    assert "W101.meta.yaml" in out and "REQ-FS-010A" in out
    assert warned and "W101.meta.yaml" in warned[0]
    # the other files were taken back
    assert "REQ-FS-010A" not in (fs / "system.blocks.yaml").read_text(encoding="utf-8")


def test_undo_with_nothing_left_says_undone_only(window: MainWindow, fs: Path) -> None:
    dialog = _reqs(window, fs)
    dialog.warn_files = lambda _t: pytest.fail("warned")  # type: ignore[method-assign]
    assert dialog.edit(_row(dialog, "REQ-FS-010"), 0, "REQ-FS-010A")
    assert dialog.undo()
    assert dialog.outcome.text() == S.REQS_UNDONE


def test_redo_names_the_files_it_left(window: MainWindow, fs: Path) -> None:
    dialog = _reqs(window, fs)
    warned: list[str] = []
    dialog.warn_files = warned.append  # type: ignore[method-assign]
    assert dialog.edit(_row(dialog, "REQ-FS-010"), 0, "REQ-FS-010A")
    assert dialog.undo()
    w101 = fs / "W101.meta.yaml"
    text = w101.read_text(encoding="utf-8")
    w101.write_text(text.replace("REQ-FS-010", "REQ-FS-010C", 1), encoding="utf-8")
    assert dialog.redo()
    assert "W101.meta.yaml" in dialog.outcome.text()
    assert warned and "REQ-FS-010" in warned[0]


# ---- HF3-12 ------------------------------------------------------------------------------------
def test_ctrl_z_in_the_main_window_keeps_a_carried_rename(window: MainWindow, fs: Path) -> None:
    dialog = _reqs(window, fs)
    store = window.store
    store.apply("dirty", lambda d: d.cables["W1"].update(notes="EXAMPLE note"))
    steps = store.undo_stack.count()
    assert dialog.edit(_row(dialog, "REQ-FS-010"), 0, "REQ-FS-010A")
    assert store.doc.meta.harness.reqs == ("REQ-FS-010A", "REQ-FS-011")
    assert store.doc.cables["W1"]["notes"] == "EXAMPLE note"
    assert store.undo_stack.count() == steps  # no step of its own on top of the person's work
    assert "REQ-FS-010A" in window.statusBar().currentMessage()
    assert S.REQS_UNDO_THERE in window.statusBar().currentMessage()
    window.undo()  # meant for the note
    QApplication.processEvents()
    assert "notes" not in store.doc.cables["W1"]
    assert store.doc.meta.harness.reqs == ("REQ-FS-010A", "REQ-FS-011")
    assert store.is_saved  # the file on disk has the rename: nothing is left to save
    window.redo()
    assert store.doc.cables["W1"]["notes"] == "EXAMPLE note"
    assert store.doc.meta.harness.reqs == ("REQ-FS-010A", "REQ-FS-011")
    window.save()
    assert _harness_reqs(fs / "W102.meta.yaml")[0] == "REQ-FS-010A"


def test_undo_in_the_requirements_window_reaches_unsaved_work(window: MainWindow, fs: Path) -> None:
    dialog = _reqs(window, fs)
    store = window.store
    store.apply("dirty", lambda d: d.cables["W1"].update(notes="EXAMPLE note"))
    assert dialog.edit(_row(dialog, "REQ-FS-010"), 0, "REQ-FS-010A")
    assert dialog.undo()
    assert store.doc.meta.harness.reqs == ("REQ-FS-010", "REQ-FS-011")
    assert store.doc.cables["W1"]["notes"] == "EXAMPLE note"  # the work stays
    window.undo()
    assert store.doc.meta.harness.reqs == ("REQ-FS-010", "REQ-FS-011")
    assert store.is_saved


# ---- HF3-13 ------------------------------------------------------------------------------------
def _edit_obc(window: MainWindow, fs: Path) -> NewDeviceDialog:
    _open(window, fs / "W101.yml")
    devices = window.show_devices()
    QApplication.processEvents()
    dialog = devices.edit_device("OBC")
    assert dialog is not None
    return dialog


def _change_pn_on_disk(lib: Path, value: str) -> str:
    connectors = read_device(lib, "OBC")
    first = connectors[0]
    save_device(lib, "OBC", [replace(first, pn=value), *connectors[1:]], replace_device=True)
    return first.id


def test_the_device_question_lists_what_changed_on_disk(window: MainWindow, fs: Path) -> None:
    lib = fs / "library"
    dialog = _edit_obc(window, fs)
    cid = _change_pn_on_disk(lib, "EX-PN-NEW")
    add_device_port(lib, "OBC", "J9")
    asked: list[tuple[str, list[str]]] = []

    def ask(name: str, changes: list[str]) -> None:
        asked.append((name, changes))

    dialog.ask_changed = ask  # type: ignore[method-assign]
    assert dialog.save() is None
    assert asked and asked[0][0] == "OBC"
    changes = asked[0][1]
    assert any(cid in c and "pn" in c and "EX-PN-NEW" in c for c in changes)
    assert any("J9" in c for c in changes)


def test_read_again_can_be_undone(window: MainWindow, fs: Path) -> None:
    lib = fs / "library"
    dialog = _edit_obc(window, fs)
    mpn = list(dialog.connector_rows[0])
    column = 8  # mpn
    assert dialog.edit_connector(0, column, "EX-MPN-TYPED")
    add_device_port(lib, "OBC", "J9")
    dialog.ask_changed = lambda *_a: "reload"  # type: ignore[method-assign]
    assert dialog.save() is None
    assert "J9" in [r[0] for r in dialog.connector_rows]
    assert dialog.connector_rows[0][column] == mpn[column]
    assert S.DEVICE_RELOAD_UNDO in dialog.outcome.text()
    assert dialog.undo()
    assert dialog.connector_rows[0][column] == "EX-MPN-TYPED"
    assert "J9" not in [r[0] for r in dialog.connector_rows]
    assert dialog.undo()  # the typing itself is still a step
    assert dialog.connector_rows[0][column] == mpn[column]


def test_replace_anyway_names_the_copy_of_the_other_change(window: MainWindow, fs: Path) -> None:
    lib = fs / "library"
    dialog = _edit_obc(window, fs)
    add_device_port(lib, "OBC", "J9")
    dialog.ask_changed = lambda *_a: "replace"  # type: ignore[method-assign]
    assert dialog.save() is not None
    assert "OBC.yml.bak" in dialog.outcome.text()


def test_device_changes_words() -> None:
    old = [DeviceConnector("J1", pn="A"), DeviceConnector("J2", interface="RS-422")]
    new = [DeviceConnector("J1", pn="B"), DeviceConnector("J3")]
    out = device_changes(old, new)
    assert "J1: pn A → B" in out
    assert any("J2" in line for line in out) and any("J3" in line for line in out)
    assert device_changes(old, old) == []
