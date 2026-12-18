# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Add connector offers the connector library (AIT feedback 2026-12-18: "how do I add connectors
from the library? Add connector only gives me the option to make a new one"): the field From
library lists the connectors of the library folder, an entry fills the pins, type and subtype
from the library, "Add" adds it with its pin labels and part data in one undo step, and
"Library…" opens Insert > Connector library…."""

from __future__ import annotations

import io
import json
import shutil
from contextlib import redirect_stdout
from pathlib import Path

import yaml
from PySide6.QtWidgets import QApplication

from hds.gui import strings as S
from hds.gui.add_connector_dialog import AddConnectorDialog
from hds.gui.commands import conn_id
from hds.gui.library_window import LibraryWindow
from hds.gui.main_window import MainWindow
from wireviz import wireviz

EXAMPLE_LIBRARY = Path(__file__).resolve().parents[1] / "fixtures" / "library"


def _config(tmp_path: Path, folder: Path) -> Path:
    config = tmp_path / "config"
    config.mkdir()
    (config / "library.json").write_text(json.dumps({"folder": str(folder)}), encoding="utf-8")
    return config


def _dialog(
    window: MainWindow, tmp_path: Path, folder: Path = EXAMPLE_LIBRARY
) -> AddConnectorDialog:
    window.set_config_dir(_config(tmp_path, folder))
    window.actions_["add_connector"].trigger()  # the toolbar button and Ctrl+K
    dialog = window.dialogs["add_connector"]
    assert isinstance(dialog, AddConnectorDialog)
    return dialog


def _names(dialog: AddConnectorDialog) -> list[str]:
    return [str(dialog.source.itemData(i)) for i in range(dialog.source.count())]


def test_add_connector_lists_the_connectors_of_the_library(
    window: MainWindow, tmp_path: Path
) -> None:
    dialog = _dialog(window, tmp_path)
    # the first row: a new connector, then each connector of the library (a device's too)
    assert _names(dialog) == ["", "dsub9_female", "terminal_pair:X1", "terminal_pair:TP"]
    assert dialog.source.isEnabled() and dialog.entry() is None
    assert not dialog.form.isRowVisible(dialog.library_note)
    assert dialog.pins.isEnabled()  # a new connector: type its pins
    text = dialog.source.itemText(1)
    assert text.startswith("dsub9_female: ") and "9 pins" in text


def test_a_library_entry_fills_the_fields_and_follows_the_name(
    window: MainWindow, tmp_path: Path
) -> None:
    dialog = _dialog(window, tmp_path)
    dialog.source.setCurrentIndex(dialog.source.findData("dsub9_female"))
    entry = dialog.entry()
    assert entry is not None
    assert dialog.pins.text() == ", ".join(entry.pins) and not dialog.pins.isEnabled()
    assert not dialog.type.isEnabled() and not dialog.subtype.isEnabled()
    assert dialog.name.text() == "J1"
    assert "dsub9_female.yml" in dialog.part_note.text() and "PWR" in dialog.part_note.text()
    dialog.source.setCurrentIndex(dialog.source.findData("terminal_pair:TP"))
    assert dialog.name.text() == "terminal_pair_TP"  # the name follows the pick (a device's)
    dialog.name.setText("PWR_IN")
    dialog.source.setCurrentIndex(dialog.source.findData("dsub9_female"))
    assert dialog.name.text() == "PWR_IN"  # a typed name stays
    dialog.source.setCurrentIndex(0)
    assert dialog.pins.isEnabled() and dialog.pins.text() == ""  # library values do not stay
    assert dialog.part_note.isHidden()


def test_add_takes_the_library_connector_in_one_undo_step(
    window: MainWindow, tmp_path: Path
) -> None:
    store = window.store
    dialog = _dialog(window, tmp_path)
    dialog.source.setCurrentIndex(dialog.source.findData("dsub9_female"))
    assert dialog.submit() == "J1"
    assert store.undo_stack.count() == 1
    assert store.undo_stack.undoText() == S.UNDO_ADD_ENTRY.format(entry="dsub9_female")
    assert store.selection == [conn_id("J1")]
    meta = store.doc.meta.connector("J1")
    assert meta.library == "dsub9_female" and meta.library_hash  # library-drift can compare
    assert store.doc.meta.pin("J1", "1").function == "Power out (EXAMPLE)"
    # the pick stays for the next one; the name moves on
    assert dialog.entry() is not None and dialog.name.text() == "J2"
    dialog.name.setText("J1")
    assert dialog.submit() is None and "J1" in dialog.note.text()  # taken: nothing added
    assert store.undo_stack.count() == 1
    assert dialog.name.text() == "J1"  # the typed name stays for a correction
    store.undo_stack.undo()
    assert store.is_empty


def test_the_harness_with_a_library_connector_is_pure_wireviz(
    window: MainWindow, bench_yml: Path, tmp_path: Path
) -> None:
    for name in ("bench.yml", "bench.meta.yaml"):
        shutil.copy(bench_yml.parent / name, tmp_path / name)
    assert window.open_file(tmp_path / "bench.yml")
    dialog = _dialog(window, tmp_path)
    dialog.source.setCurrentIndex(dialog.source.findData("dsub9_female"))
    cid = dialog.submit()
    assert cid is not None and window.store.save()
    with redirect_stdout(io.StringIO()):  # standard WireViz reads it
        wireviz.parse(tmp_path / "bench.yml", return_types="harness")
    data = yaml.safe_load((tmp_path / "bench.yml").read_text(encoding="utf-8"))
    assert data["connectors"][cid]["pinlabels"][0] == "PWR"  # the pin labels of the library


def test_a_typed_text_that_names_no_entry_adds_nothing(window: MainWindow, tmp_path: Path) -> None:
    dialog = _dialog(window, tmp_path)
    line = dialog.source.lineEdit()
    assert line is not None
    line.setText("no such connector")
    assert dialog.submit() is None
    assert "no such connector" in dialog.note.text()
    assert window.store.is_empty
    line.setText(dialog.source.itemText(1))  # the full text of an item picks it
    assert dialog.submit() == "J1"
    assert window.store.doc.meta.connector("J1").library == "dsub9_female"


def test_the_search_finds_a_part_of_the_text(window: MainWindow, tmp_path: Path) -> None:
    dialog = _dialog(window, tmp_path)
    completer = dialog.source.completer()
    assert completer is not None
    completer.setCompletionPrefix("terminal block")  # not the start of the text, other case
    assert completer.completionCount() == 1
    assert completer.currentCompletion() == dialog.source.itemText(2)


def test_without_a_library_the_dialog_says_where_to_set_it(window: MainWindow) -> None:
    dialog = window.add_connector()
    assert _names(dialog) == [""] and not dialog.source.isEnabled()
    assert dialog.form.isRowVisible(dialog.library_note)
    assert dialog.library_note.text() == S.NO_LIBRARY_SET
    assert dialog.browse.isEnabled()
    dialog.pins.setText("1-3")
    assert dialog.submit() == "J1"  # a new connector as before
    assert window.store.doc.meta.connector("J1").library is None


def test_library_button_opens_the_library_window_and_its_folder_counts(
    window: MainWindow, tmp_path: Path
) -> None:
    dialog = window.add_connector()
    dialog.browse.click()
    library = window.dialogs.get("library")
    assert isinstance(library, LibraryWindow) and library.isVisible()
    library.folder.edit.setText(str(EXAMPLE_LIBRARY))  # chosen there: Add connector lists it
    QApplication.processEvents()
    assert "dsub9_female" in _names(dialog)
    assert not dialog.form.isRowVisible(dialog.library_note)


def test_an_entry_saved_later_shows_when_the_dialog_is_used_again(
    window: MainWindow, tmp_path: Path
) -> None:
    lib = tmp_path / "lib"
    lib.mkdir()
    dialog = _dialog(window, tmp_path, lib)
    assert _names(dialog) == [""]
    assert dialog.library_note.text() == S.LIBRARY_EMPTY.format(folder=lib)
    shutil.copy(EXAMPLE_LIBRARY / "dsub9_female.yml", lib / "dsub9_female.yml")
    dialog.close()
    window.add_connector()
    assert _names(dialog) == ["", "dsub9_female"]
    read = window.connector_library()
    assert read is window.connector_library()  # read again only when a file changed
