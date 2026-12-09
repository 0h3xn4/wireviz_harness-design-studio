# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Cables and devices in the connector library window (`hds.gui.library_window`): the column
Kind (device, connector, cable), the search by name or part number (`search_library`), the
preview of the wires of a cable, "Add to harness" for a cable (`add_cable`, one undo step, the
next free name W<n>), "Save selection" of a cable, and a device that opens Edit > Devices… with
it selected. Each file written parses with upstream WireViz (rule 3). EXAMPLE data only."""

from __future__ import annotations

import copy
import io
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any

import pytest
import yaml
from PySide6.QtWidgets import QApplication

from hds.gui import strings as S
from hds.gui.commands import cable_id, conn_id, wire_id
from hds.gui.device_window import DeviceWindow
from hds.gui.library_window import LibraryWindow
from hds.gui.main_window import MainWindow
from hds.library import import_device
from wireviz import wireviz

FIX = Path(__file__).resolve().parents[1] / "fixtures"
CABLE: dict[str, Any] = {
    "cables": {
        "W1": {
            "type": "Twisted pair (EXAMPLE)",
            "wirecount": 2,
            "colors": ["WH", "BU"],
            "gauge": "0.25 mm2",
            "pn": "CBL-EX-01",
        },
    },
    "connections": [[{"W1": [1]}], [{"W1": [2]}]],
}
CABLE_META = {"wires": {"W1": {"1": {"part_id": "WIRE-EX-07"}, "2": {"part_id": "WIRE-EX-07"}}}}


@pytest.fixture
def lib(tmp_path: Path) -> Path:
    folder = tmp_path / "lib"
    folder.mkdir()
    (folder / "tp025.yml").write_text(yaml.safe_dump(CABLE, sort_keys=False), encoding="utf-8")
    (folder / "tp025.meta.yaml").write_text(yaml.safe_dump(CABLE_META), encoding="utf-8")
    import_device(FIX / "devices" / "obc_example.csv", folder, "OBC")
    return folder


def _open(window: MainWindow, folder: Path) -> LibraryWindow:
    dialog = window.show_library()
    dialog.folder.edit.setText(str(folder))
    QApplication.processEvents()
    return dialog


def _rows(tree: Any) -> list[list[str]]:
    return [
        [tree.topLevelItem(i).text(c) for c in range(tree.columnCount())]
        for i in range(tree.topLevelItemCount())
    ]


def _upstream(path: Path) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    with redirect_stdout(io.StringIO()):
        harness = wireviz.parse(copy.deepcopy(data), return_types="harness")
    return {"connectors": set(harness.connectors), "cables": set(harness.cables)}


def test_the_list_shows_the_kind_of_each_item(window: MainWindow, lib: Path) -> None:
    dialog = _open(window, lib)
    assert [dialog.entries.headerItem().text(c) for c in range(4)] == list(S.ENTRY_COLUMNS)
    assert [r[:2] for r in _rows(dialog.entries)] == [
        ["OBC", "device"],
        ["OBC:J1", "connector"],
        ["OBC:J101", "connector"],
        ["OBC:J102", "connector"],
        ["tp025", "cable"],
    ]
    assert dialog.outcome.text() == "4 entries."
    assert dialog.select_entry("tp025", "cable")
    assert _rows(dialog.entries)[-1] == [
        "tp025",
        "cable",
        "Twisted pair (EXAMPLE), 0.25 mm2",
        S.N_WIRES_SIZE.format(n=2),
    ]
    header = dialog.preview.headerItem()
    assert [header.text(c) for c in range(3)] == list(S.WIRE_COLUMNS)
    assert _rows(dialog.preview) == [
        ["1", "WH", "part_id: WIRE-EX-07"],
        ["2", "BU", "part_id: WIRE-EX-07"],
    ]
    assert dialog.selected_entry() is None  # not a connector


def test_the_search_finds_a_name_or_a_part_number(window: MainWindow, lib: Path) -> None:
    dialog = _open(window, lib)
    dialog.search.setText("CBL-EX-01")  # the WireViz pn of the cable
    assert [r[0] for r in _rows(dialog.entries)] == ["tp025"]
    dialog.search.setText("wire-ex-07")  # the sidecar part_id of its wires, any case
    assert [r[0] for r in _rows(dialog.entries)] == ["tp025"]
    dialog.search.setText("J101")
    assert [r[0] for r in _rows(dialog.entries)] == ["OBC", "OBC:J101"]
    dialog.search.setText("no such part")
    assert dialog.entries.topLevelItemCount() == 0 and not dialog.add_button.isEnabled()


def test_add_a_cable_is_one_undo_step(window: MainWindow, lib: Path, tmp_path: Path) -> None:
    store = window.store

    def edit(d: Any) -> None:
        d.add_connector("J1", "1-2")
        d.add_connector("J2", "1-2")

    store.apply("set-up", edit)
    store.undo_stack.clear()
    dialog = _open(window, lib)
    assert dialog.select_entry("tp025")
    assert dialog.add_selected() == "W1"
    assert store.undo_stack.count() == 1
    assert store.undo_stack.undoText() == S.UNDO_ADD_CABLE.format(entry="tp025")
    assert store.selection == [cable_id("W1")]
    assert store.doc.cables["W1"]["pn"] == "CBL-EX-01"
    assert store.doc.meta.wire("W1", "1").part_id == "WIRE-EX-07"
    assert dialog.add_selected() == "W2"  # the next free name
    store.undo_stack.undo()
    assert set(store.doc.cables) == {"W1"}
    store.apply("wire", lambda d: d.add_wire(("J1", "1"), ("J2", "1"), cable="W1"))
    path = tmp_path / "h.yml"
    store.save(path)
    assert _upstream(path) == {"connectors": {"J1", "J2"}, "cables": {"W1"}}


def test_save_selection_saves_a_cable(window: MainWindow, lib: Path) -> None:
    store = window.store

    def edit(d: Any) -> None:
        d.add_connector("J1", "1-2")
        d.add_connector("J2", "1-2")
        d.add_wire(("J1", "1"), ("J2", "1"), cable="C9", colour="RD")
        d.add_wire(("J1", "2"), ("J2", "2"), cable="C9", colour="BK")

    store.apply("set-up", edit)
    dialog = _open(window, lib)
    store.select([wire_id("C9", 1), wire_id("C9", 2)])
    assert dialog.save_button.isEnabled()
    dialog.save_name.setText("pair_ex")
    path = dialog.save_selection()
    assert path is not None and path.name == "pair_ex.yml"
    assert _upstream(path)["cables"] == {"C9"}
    item = dialog.selected_item()
    assert item is not None and (item.kind, item.name) == ("cable", "pair_ex")
    store.select([wire_id("C9", 1), conn_id("J1")])
    assert dialog.selected_cable() is None


def test_a_device_opens_the_devices_window(window: MainWindow, lib: Path) -> None:
    dialog = _open(window, lib)
    assert dialog.select_entry("OBC", "device")
    header = dialog.preview.headerItem()
    assert [header.text(c) for c in range(3)] == list(S.DEVICE_PREVIEW_COLUMNS)
    assert [r[0] for r in _rows(dialog.preview)] == ["J1", "J101", "J102"]
    assert dialog.add_selected() is None
    assert dialog.outcome.text() == S.DEVICE_IN_DEVICES.format(name="OBC")
    devices = window.dialogs["devices"]
    assert isinstance(devices, DeviceWindow) and devices.isVisible()
    assert devices.folder.folder() == lib
    sel = devices.selected_device()
    assert sel is not None and sel.name == "OBC"
    assert window.store.undo_stack.count() == 0
