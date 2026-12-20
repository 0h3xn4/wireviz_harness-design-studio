# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Typed work kept on close after the human factors audit HF4 (batch H4):
- HF4-07: a value typed in the System tab Properties (no Enter, no Tab) is taken when the
  Workbench closes or another project opens; a refused value keeps the window open and says why.
- HF4-08: Edit device… with changed tables asks Save to library / Discard / Cancel on Close, Esc
  and when the Workbench closes; New device… keeps its tables while hidden, but the Workbench
  close asks about them.
Each test fails on 6.31.0. All values are EXAMPLE data."""

from __future__ import annotations

import json
import shutil
import warnings
from pathlib import Path

import pytest
from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit
from shiboken6 import isValid

from hds.blocks import FILE_NAME
from hds.gui import strings as S
from hds.gui.device_window import DeviceWindow
from hds.gui.main_window import MainWindow
from hds.gui.new_device_dialog import NewDeviceDialog
from hds.library import find_device, load_library

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def fs(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    return folder


def _type(field: QLineEdit, text: str) -> None:
    """Type `text` into `field` with no Enter and no Tab, and leave it being typed.

    On Windows a parallel test process may take the foreground in an event loop turn after the
    keys: the focus out of the field then ends the typing (`editingFinished`, as a Tab does), and
    nothing is left for the close or the open to take (2026-12-19, once on master). So type
    again until the value is still being typed after the turn; the caller closes or opens with
    no `processEvents` between. A field of a window that is not active has no focus to lose, so
    its value stays typed. (No wait for the activation here: the test holds the clipboard lock of
    all processes from `open_project` on, and a wait of each test starved the other processes.)"""
    for _ in range(5):
        field.window().activateWindow()
        field.setFocus()
        QApplication.processEvents()
        field.selectAll()
        QTest.keyClicks(field, text)
        QApplication.processEvents()
        if field.isModified() and field.text() == text:
            return
    pytest.fail(f"another program ended the typing in {field!r} five times")


def _type_reqs(window: MainWindow, fs: Path, text: str) -> None:
    assert window.open_project(fs)
    editor = window.system.editor
    assert editor is not None
    editor.canvas.select(["interface:IF-5"])
    QApplication.processEvents()
    field = editor.properties.if_reqs
    assert field.isVisibleTo(window)
    _type(field, text)
    assert field.isModified()  # typed, no Enter yet


# ---- HF4-07 ------------------------------------------------------------------------------------
@pytest.mark.parametrize("how", ["close", "open"])
def test_a_value_typed_on_the_system_tab_is_kept(
    window: MainWindow, fs: Path, tmp_path: Path, how: str
) -> None:
    """Fails on 6.31.0: the typed requirement ID was dropped with the editor."""
    _type_reqs(window, fs, "REQ-FS-010, REQ-NEW-1")
    if how == "close":
        window.close()
        QApplication.processEvents()
    else:
        other = tmp_path / "other"
        shutil.copytree(FLATSAT, other)
        assert window.open_project(other)
    assert "REQ-NEW-1" in (fs / FILE_NAME).read_text(encoding="utf-8")


def test_a_refused_value_keeps_the_window_and_says_why(
    window: MainWindow, fs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _type_reqs(window, fs, "REQ-A, REQ-A")
    errors: list[str] = []
    monkeypatch.setattr(window, "show_error", errors.append)
    window.close()
    QApplication.processEvents()
    assert window.isVisible()  # not closed
    assert window.tabs.currentWidget() is window.system
    assert len(errors) == 1 and "twice" in errors[0]
    assert errors[0].startswith(S.NOT_CLOSED_SYSTEM_EDIT.split("{")[0])
    assert window.system.folder == fs.resolve()  # the project stays open too
    other = fs.parent / "other"
    shutil.copytree(FLATSAT, other)
    _type(window.system.editor.properties.if_reqs, "REQ-A, REQ-A")  # type: ignore[union-attr]
    assert not window.open_project(other)
    assert window.system.folder == fs.resolve()


def _another_program_takes_the_foreground() -> None:
    with warnings.catch_warnings():  # deprecated for programs; here it stands in another program
        warnings.simplefilter("ignore", DeprecationWarning)
        QApplication.setActiveWindow(None)


def test_a_value_is_typed_again_when_another_program_took_the_foreground_after_the_keys(
    window: MainWindow, fs: Path
) -> None:
    """As on Windows CI: another process takes the foreground in the event loop turn after the
    keys, the focus out ends the typing (refused, the field shows the IDs of the diagram again).
    `_type` types again, so the open still finds the value being typed and refuses it."""
    assert window.open_project(fs)
    editor = window.system.editor
    assert editor is not None
    editor.canvas.select(["interface:IF-5"])
    QApplication.processEvents()
    field = editor.properties.if_reqs
    taken: list[bool] = []

    def take_once() -> None:
        if not taken:
            taken.append(True)
            QTimer.singleShot(0, _another_program_takes_the_foreground)

    field.textEdited.connect(take_once)
    _type(field, "REQ-A, REQ-A")
    assert taken and field.isModified()  # taken away once, typed again
    other = fs.parent / "other"
    shutil.copytree(FLATSAT, other)
    assert not window.open_project(other)
    assert window.system.folder == fs.resolve()


# ---- HF4-08 ------------------------------------------------------------------------------------
@pytest.fixture
def devices(window: MainWindow, fs: Path) -> DeviceWindow:
    config = fs / "config"
    data = json.loads((config / "library.json").read_text(encoding="utf-8"))
    assert data["folder"]
    window.set_config_dir(config)
    dialog = window.show_devices()
    QApplication.processEvents()
    assert isinstance(dialog, DeviceWindow)
    return dialog


def _edited(devices: DeviceWindow) -> NewDeviceDialog:
    dialog = devices.edit_device("OBC")
    assert dialog is not None and dialog.isVisible() and not dialog.unsaved
    column = 1  # the signal of the first pin
    assert dialog.edit_pin(0, column, "TYPED_LABEL")
    assert dialog.unsaved
    return dialog


def _gone(dialog: NewDeviceDialog) -> bool:
    return not isValid(dialog) or not dialog.isVisible()


def _labels(fs: Path) -> str:
    return (fs / "library" / "OBC.yml").read_text(encoding="utf-8")


@pytest.mark.parametrize("how", ["close", "escape"])
def test_closing_edit_device_asks_about_the_typed_tables(
    devices: DeviceWindow, fs: Path, how: str
) -> None:
    """Fails on 6.31.0: Close and Esc threw the typed pin rows away without a question."""
    dialog = _edited(devices)
    answers = ["cancel", "discard"]
    asked: list[str] = []

    def ask() -> str:
        asked.append("asked")
        return answers.pop(0)

    dialog.ask_unsaved = ask  # type: ignore[method-assign]

    def close() -> None:
        if how == "close":
            dialog.close()
        else:
            QTest.keyClick(dialog, Qt.Key.Key_Escape)
        QApplication.processEvents()

    close()
    assert asked == ["asked"] and dialog.isVisible()  # Cancel: the window and its tables stay
    assert dialog.unsaved
    close()
    assert asked == ["asked", "asked"] and _gone(dialog)  # Discard
    assert "TYPED_LABEL" not in _labels(fs)


def test_save_from_the_question_writes_the_device(devices: DeviceWindow, fs: Path) -> None:
    dialog = _edited(devices)
    dialog.ask_unsaved = lambda: "save"  # type: ignore[method-assign]
    dialog.close()
    QApplication.processEvents()
    assert _gone(dialog)
    pins = [e.pin_meta for e in find_device(load_library(fs / "library"), "OBC").entries]
    assert "TYPED_LABEL" in repr(pins) or "TYPED_LABEL" in _labels(fs)


def test_an_unchanged_or_saved_window_closes_without_a_question(devices: DeviceWindow) -> None:
    dialog = devices.edit_device("OBC")
    assert dialog is not None
    dialog.ask_unsaved = lambda: pytest.fail("asked")  # type: ignore[method-assign]
    dialog.close()
    QApplication.processEvents()
    assert _gone(dialog)
    dialog = _edited(devices)
    dialog.ask_unsaved = lambda: pytest.fail("asked")  # type: ignore[method-assign]
    assert dialog.save() is not None
    dialog.close()
    QApplication.processEvents()
    assert _gone(dialog)


def test_the_workbench_close_asks_each_device_window(
    window: MainWindow, devices: DeviceWindow
) -> None:
    """Fails on 6.31.0: closing the Workbench closed the device windows without a question."""
    draft = _edited(devices)
    new = devices.new_device()
    new.name.setText("NEWBOX")
    new.ask_unsaved = lambda: pytest.fail("asked")  # type: ignore[method-assign]
    new.close()  # New device keeps what was typed while hidden: no question
    QApplication.processEvents()
    assert not new.isVisible() and new.unsaved
    asked: list[str] = []
    draft.ask_unsaved = lambda: asked.append("draft") or "cancel"  # type: ignore[method-assign]
    window.close()
    QApplication.processEvents()
    assert asked == ["draft"] and window.isVisible() and draft.isVisible()
    draft.ask_unsaved = lambda: asked.append("draft") or "discard"  # type: ignore[method-assign]
    new.ask_unsaved = lambda: asked.append("new") or "cancel"  # type: ignore[method-assign]
    window.close()
    QApplication.processEvents()
    assert asked == ["draft", "draft", "new"] and window.isVisible()
    new.ask_unsaved = lambda: asked.append("new") or "discard"  # type: ignore[method-assign]
    window.close()
    QApplication.processEvents()
    assert not window.isVisible()
