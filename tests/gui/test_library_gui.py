# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The connector library window (REQ-LIB-06): non-modal, with a search box, a preview of the pins,
"Add to harness" as one undo step with the next free name, and "Save selection" of a connector
of the harness to the library."""

from __future__ import annotations

import io
import json
import shutil
from contextlib import redirect_stdout
from pathlib import Path

from PySide6.QtWidgets import QApplication

from hds.gui.commands import conn_id, pin_id
from hds.gui.library_window import LibraryWindow
from hds.gui.main_window import MainWindow
from hds.library import load_library
from wireviz import wireviz

EXAMPLE_LIBRARY = Path(__file__).resolve().parents[1] / "fixtures" / "library"


def _open(window: MainWindow, folder: Path) -> LibraryWindow:
    window.actions_["library"].trigger()
    dialog = window.dialogs["library"]
    assert isinstance(dialog, LibraryWindow)
    dialog.folder.edit.setText(str(folder))
    QApplication.processEvents()
    return dialog


def _rows(dialog: LibraryWindow) -> list[list[str]]:
    tree = dialog.preview
    return [
        [tree.topLevelItem(i).text(c) for c in range(tree.columnCount())]  # type: ignore[union-attr]
        for i in range(tree.topLevelItemCount())
    ]


def test_the_window_is_non_modal_and_lists_the_entries(window: MainWindow) -> None:
    dialog = _open(window, EXAMPLE_LIBRARY)
    assert dialog.isVisible() and not dialog.isModal()
    assert window.isEnabled()
    assert dialog.entries.topLevelItemCount() == 4  # 3 connectors; terminal_pair is a device
    assert dialog.outcome.text() == "3 entries."
    entry = dialog.selected_entry()
    assert entry is not None and entry.name == "dsub9_female"
    rows = _rows(dialog)
    assert len(rows) == 9
    assert rows[0] == ["1", "PWR", "direction: out, role: power, function: Power out (EXAMPLE)"]
    assert rows[2] == ["3", "CAN_H", ""]
    assert not dialog.save_button.isEnabled()  # nothing of the harness is selected


def test_the_search_box_filters_the_entries(window: MainWindow) -> None:
    dialog = _open(window, EXAMPLE_LIBRARY)
    dialog.search.setText("test point")
    assert dialog.entries.topLevelItemCount() == 2  # the device and its connector TP
    assert dialog.select_entry("terminal_pair:TP")
    assert _rows(dialog) == [["1", "", ""]]
    dialog.search.setText("no such entry")
    assert dialog.entries.topLevelItemCount() == 0
    assert dialog.preview.topLevelItemCount() == 0
    assert not dialog.add_button.isEnabled()
    dialog.search.clear()
    assert dialog.entries.topLevelItemCount() == 4


def test_add_to_harness_is_one_undo_step_with_the_next_free_name(window: MainWindow) -> None:
    store = window.store
    dialog = _open(window, EXAMPLE_LIBRARY)
    assert dialog.add_selected() == "J1"
    assert store.undo_stack.count() == 1
    assert store.selection == [conn_id("J1")]
    assert store.doc.meta.pin("J1", "1").function == "Power out (EXAMPLE)"
    # a connector of a device file: its device name and mates, once (HF4-05)
    assert dialog.select_entry("terminal_pair:X1")
    assert dialog.add_selected() == "terminal_pair_X1"
    meta = store.doc.meta.connector("terminal_pair_X1")
    assert (meta.mates_device, meta.mates_connector) == ("terminal_pair", "X1")
    assert dialog.add_selected() is None  # the name is taken: nothing added
    assert store.undo_stack.count() == 2
    window.actions_["undo"].trigger()
    assert set(store.doc.connectors) == {"J1"}
    store.undo_stack.undo()
    assert store.is_empty and not store.doc.meta.pins


def test_save_selection_writes_a_pure_wireviz_entry(
    window: MainWindow, bench_yml: Path, tmp_path: Path
) -> None:
    for name in ("bench.yml", "bench.meta.yaml"):
        shutil.copy(bench_yml.parent / name, tmp_path / name)
    assert window.open_file(tmp_path / "bench.yml")
    lib = tmp_path / "lib"
    lib.mkdir()
    dialog = _open(window, lib)
    assert dialog.outcome.text() == "0 entries."
    window.store.select([pin_id("J2", "3")])
    assert dialog.save_button.isEnabled()
    dialog.save_name.setText("dsub5")
    path = dialog.save_selection()
    assert path == lib / "dsub5.yml"
    with redirect_stdout(io.StringIO()):
        harness = wireviz.parse(path, return_types="harness")
    assert set(harness.connectors) == {"J2"}
    assert load_library(lib).names() == ["dsub5"]
    entry = dialog.selected_entry()
    assert entry is not None and entry.name == "dsub5"
    assert dialog.save_selection() == lib / "J2.yml"  # no name: the connector name
    assert load_library(lib).names() == ["dsub5", "J2"]  # sorted without case
    dialog.save_name.setText("dsub5")
    assert dialog.save_selection() is None
    assert "has an entry dsub5" in dialog.outcome.text()
    assert window.store.is_saved  # a save to the library does not change the harness


def test_the_folder_comes_from_the_config_folder(window: MainWindow, tmp_path: Path) -> None:
    (tmp_path / "library.json").write_text(
        json.dumps({"folder": str(EXAMPLE_LIBRARY)}), encoding="utf-8"
    )
    window.set_config_dir(tmp_path)
    dialog = window.show_library()
    assert dialog.folder.folder() == EXAMPLE_LIBRARY
    assert dialog.entries.topLevelItemCount() == 4


def test_a_missing_folder_is_a_message(window: MainWindow, tmp_path: Path) -> None:
    dialog = _open(window, tmp_path / "missing")
    assert "There is no folder" in dialog.outcome.text()
    assert dialog.entries.topLevelItemCount() == 0
    assert dialog.add_selected() is None


def test_the_window_reads_the_folder_again_when_it_opens(
    window: MainWindow, tmp_path: Path
) -> None:
    dialog = _open(window, tmp_path)
    assert dialog.entries.topLevelItemCount() == 0
    shutil.copy(EXAMPLE_LIBRARY / "dsub9_female.yml", tmp_path / "dsub9_female.yml")
    dialog.close()
    window.show_library()
    assert dialog.entries.topLevelItemCount() == 1
