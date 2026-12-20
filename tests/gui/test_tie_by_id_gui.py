# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Tie by id in the Workbench (roadmap R54, HF2-10, HF2-21):

- The System tab Check window says which harnesses are tied to their links by interface name
  only and offers **Tie by id…**: after the list of sidecars it writes `harness.implements` as
  one undo step (Undo and Redo write a sidecar back only while it holds what the step left).
  The open harness follows: unsaved work gets the ids as an undo step, so its save keeps them.
- Insert > Devices… has **Remove device…** (asks first, names the harnesses of the folder that
  use it, the files keep their `.bak`): the one place where a device goes, now that the last
  port of a block leaves its device with no ports.

EXAMPLE data only (a copy of the flatsat example)."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from hds.gui.block_editor import BlockEditor
from hds.gui.commands import DocStore
from hds.gui.device_window import DeviceWindow
from hds.gui.inspector_fields import set_harness_meta
from hds.gui.main_window import MainWindow
from hds.library import add_device_port, remove_device_port
from hds.meta import load_meta

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def untied(tmp_path: Path) -> Path:
    """The flatsat with no `implements` (as harnesses imported from a tool are)."""
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    for f in folder.glob("*.meta.yaml"):
        f.write_text(re.sub(r"\n  implements: \[[^\]]*\]", "", f.read_text("utf-8")), "utf-8")
    return folder


def _editor(folder: Path, qtbot: object) -> tuple[BlockEditor, list[str]]:
    editor = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(editor)  # type: ignore[attr-defined]
    editor.load()
    warned: list[str] = []
    editor.warn_files = warned.append  # type: ignore[method-assign]
    return editor, warned


def _ids(folder: Path, harness: str) -> tuple[str, ...]:
    return load_meta(folder / f"{harness}.meta.yaml").harness.implements


def test_check_offers_tie_by_id_and_it_is_one_undo_step(untied: Path, qtbot: object) -> None:
    editor, warned = _editor(untied, qtbot)
    dialog = editor.show_check()
    text = dialog.text.text()
    assert "Tied by interface name only (14): W101.yml, W102.yml" in text
    assert editor.tie_button is not None and not editor.tie_button.isHidden()
    asked: list[list[str]] = []
    editor.ask_tie = lambda offer: asked.append(offer.lines) or True  # type: ignore[method-assign]
    assert editor.tie_by_id()
    assert asked[0][0] == "W101.meta.yaml: harness.implements [IF-1, IF-2]"
    assert _ids(untied, "W104") == ("IF-6", "IF-7")
    assert "Tied 14 harness sidecars by id" in editor.last_message
    assert (untied / "W104.meta.yaml.bak").is_file()
    assert editor.tie_button.isHidden()  # nothing left to tie
    assert "Tied by interface name only" not in dialog.text.text()
    assert editor.undo_stack.undoText() == "Tie by id"
    editor.undo_stack.undo()
    assert _ids(untied, "W104") == () and "tied by name again" in editor.last_message
    editor.undo_stack.redo()
    assert _ids(untied, "W104") == ("IF-6", "IF-7") and warned == []


def test_cancel_writes_nothing_and_undo_leaves_a_sidecar_saved_since(
    untied: Path, qtbot: object
) -> None:
    editor, warned = _editor(untied, qtbot)
    editor.show_check()
    editor.ask_tie = lambda _offer: False  # type: ignore[method-assign]
    assert not editor.tie_by_id()
    assert _ids(untied, "W101") == () and "Nothing was tied" in editor.last_message
    editor.ask_tie = lambda _offer: True  # type: ignore[method-assign]
    assert editor.tie_by_id()
    side = untied / "W101.meta.yaml"
    saved = side.read_text(encoding="utf-8") + "# saved since\n"
    side.write_text(saved, encoding="utf-8")
    editor.undo_stack.undo()
    assert side.read_text(encoding="utf-8") == saved  # left as it is, and said so
    assert warned and "W101.meta.yaml" in warned[-1]
    assert _ids(untied, "W102") == ()


def test_nothing_to_tie_hides_the_button(tmp_path: Path, qtbot: object) -> None:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)  # every harness is tied by id already
    editor, _warned = _editor(folder, qtbot)
    editor.show_check()
    assert editor.tie_button is not None and editor.tie_button.isHidden()
    assert not editor.tie_by_id() and "nothing to tie" in editor.last_message


def test_the_open_harness_with_unsaved_work_takes_the_tie(window: MainWindow, untied: Path) -> None:
    assert window.open_file(untied / "W104.yml")
    window.store.apply("unsaved", lambda d: set_harness_meta(d, "label", "W104 (EDITED)"))
    assert not window.store.is_saved
    editor = window.show_block_diagram(untied)
    assert editor is not None
    QApplication.processEvents()
    editor.show_check()
    editor.ask_tie = lambda _offer: True  # type: ignore[method-assign]
    assert editor.tie_by_id()
    assert window.store.doc.meta.harness.implements == ("IF-6", "IF-7")
    assert window.store.doc.meta.harness.label == "W104 (EDITED)"  # the unsaved work stays
    assert window.save()
    assert _ids(untied, "W104") == ("IF-6", "IF-7")


def test_devices_remove_device_asks_names_the_harnesses_and_keeps_a_bak(
    untied: Path, qtbot: object
) -> None:
    library = untied / "library"
    add_device_port(library, "SPARE", "J1", "Power")
    remove_device_port(library, "SPARE", "J1")  # a device with no ports (HF2-21)
    store = DocStore()
    window = DeviceWindow(store)
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    window.folder.edit.setText(str(library))
    assert "SPARE" in [d.name for d in window.devices]
    assert window.select_device("SPARE") and window.remove_button.isEnabled()
    asked: list[tuple[str, list[str]]] = []
    window.ask_remove_device = lambda n, u: asked.append((n, u)) or False  # type: ignore[method-assign]
    assert not window.remove_device("SPARE")
    assert (library / "SPARE.yml").is_file() and "unchanged" in window.outcome.text()
    window.ask_remove_device = lambda n, u: asked.append((n, u)) or True  # type: ignore[method-assign]
    assert window.remove_device("SPARE")
    assert not (library / "SPARE.yml").exists() and (library / "SPARE.yml.bak").is_file()
    assert "SPARE" not in [d.name for d in window.devices]
    assert "Removed the device SPARE" in window.outcome.text()
    store.open(untied / "W101.yml")  # an open harness: its folder's users are named
    window.remove_device("OBC")
    assert asked[-1][0] == "OBC" and "W101" in asked[-1][1]
