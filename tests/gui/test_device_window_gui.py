# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Edit > Devices… (`hds.gui.device_window`): the devices of the connector library, their
connectors with tick boxes (the connectors that `exclude` of `config/library.json` names start
unticked), "Add to harness" as ONE undo step, a device made by hand ("New device…") and the
import of a device table. A clash, a bad row or a device of the same name changes nothing unless
the person says so. Each file written parses with upstream WireViz (rule 3).

The device `OBC` and all its values are EXAMPLE data, not a real design."""

from __future__ import annotations

import copy
import io
import json
from contextlib import redirect_stdout
from pathlib import Path

import pytest
import yaml
from PySide6.QtWidgets import QApplication

from hds.gui import strings as S
from hds.gui.commands import conn_id
from hds.gui.device_window import DeviceWindow
from hds.gui.main_window import MainWindow
from hds.gui.new_device_dialog import NewDeviceDialog
from hds.library import NO_SIGNAL_COLUMN, import_device
from wireviz import wireviz

TABLE = Path(__file__).resolve().parents[1] / "fixtures" / "devices" / "obc_example.csv"


def _upstream(path: Path) -> set[str]:
    """The connectors of `path` as upstream WireViz reads them (no hds code)."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    with redirect_stdout(io.StringIO()):
        harness = wireviz.parse(copy.deepcopy(data), return_types="harness")
    return set(harness.connectors)


@pytest.fixture
def lib(tmp_path: Path) -> Path:
    folder = tmp_path / "lib"
    import_device(TABLE, folder, "OBC")
    return folder


@pytest.fixture
def devices(window: MainWindow, lib: Path, tmp_path: Path) -> DeviceWindow:
    """The window, with a config folder that names the library and excludes J1."""
    config = tmp_path / "config"
    config.mkdir()
    (config / "library.json").write_text(
        json.dumps({"folder": "../lib", "exclude": ["J1"]}), encoding="utf-8"
    )
    window.set_config_dir(config)
    window.actions_["devices"].trigger()
    dialog = window.dialogs["devices"]
    assert isinstance(dialog, DeviceWindow)
    QApplication.processEvents()
    return dialog


def _rows(tree: object) -> list[list[str]]:
    t = tree  # a QTreeWidget
    return [
        [t.topLevelItem(i).text(c) for c in range(t.columnCount())]  # type: ignore[attr-defined]
        for i in range(t.topLevelItemCount())  # type: ignore[attr-defined]
    ]


def test_the_window_lists_the_devices_and_ticks_all_but_the_excluded(
    window: MainWindow, devices: DeviceWindow
) -> None:
    assert devices.isVisible() and not devices.isModal() and window.isEnabled()
    assert _rows(devices.device_list) == [["OBC", "3"]]
    assert devices.outcome.text() == S.ONE_DEVICE
    assert _rows(devices.connectors) == [
        ["J1", "Interdeck (EXAMPLE)", "Board-to-board (EXAMPLE)", "", S.EXCLUDED_NOTE],
        ["J101", "UART1 (EXAMPLE)", "D-sub 9 female (EXAMPLE)", "", ""],
        ["J102", "CAN (EXAMPLE)", "D-sub 9 male (EXAMPLE)", "", ""],
    ]
    assert devices.ticked() == ["J101", "J102"]
    item = devices.connector_item("J101")
    assert item is not None
    devices.connectors.setCurrentItem(item)
    assert _rows(devices.pins) == [
        ["1", "", "UART1_TX", "out", "3V3", "", "", "Transmit (EXAMPLE)"],
        ["2", "", "UART1_RX", "in", "3V3", "", "", "Receive (EXAMPLE)"],
        ["5", "", "GND", "", "0V", "", "", "Signal ground (EXAMPLE)"],
    ]


def test_add_to_harness_is_one_undo_step(
    window: MainWindow, devices: DeviceWindow, tmp_path: Path
) -> None:
    store = window.store
    assert devices.add_selected() == ["OBC_J101", "OBC_J102"]
    assert store.undo_stack.count() == 1
    assert store.undo_stack.undoText() == S.UNDO_ADD_DEVICE.format(n=2, device="OBC")
    assert store.selection == [conn_id("OBC_J101"), conn_id("OBC_J102")]
    meta = store.doc.meta.connector("OBC_J101")
    assert (meta.mates_device, meta.mates_connector, meta.interface) == (
        "OBC",
        "J101",
        "UART1 (EXAMPLE)",
    )
    assert store.doc.meta.pin("OBC_J101", "1").description == "Transmit (EXAMPLE)"
    assert {"OBC_J101", "OBC_J102"} <= set(store.doc.meta.layout)  # placed on the canvas
    assert "OBC_J1" not in store.doc.connectors  # excluded
    store.undo_stack.undo()
    assert not store.doc.connectors
    store.undo_stack.redo()
    assert set(store.doc.connectors) == {"OBC_J101", "OBC_J102"}
    store.apply("wire", lambda d: d.add_wire(("OBC_J101", "1"), ("OBC_J102", "2")))
    path = tmp_path / "h.yml"
    store.save(path)
    assert _upstream(path) == {"OBC_J101", "OBC_J102"}


def test_an_excluded_connector_is_added_when_ticked(
    window: MainWindow, devices: DeviceWindow
) -> None:
    assert devices.tick("J1") and devices.tick("J102", False)
    assert devices.add_selected() == ["OBC_J1", "OBC_J101"]
    assert window.store.undo_stack.count() == 1


def test_a_clash_or_no_tick_changes_nothing(window: MainWindow, devices: DeviceWindow) -> None:
    store = window.store
    store.apply("set-up", lambda d: d.add_connector("OBC_J102", "1-2"))
    before = (store.doc.to_yaml(), store.doc.to_meta(), store.undo_stack.count())
    assert devices.add_selected() is None
    assert "OBC_J102 is taken" in devices.outcome.text()
    assert devices.outcome.text().startswith(S.CANNOT_ADD_DEVICE.format(error=""))
    assert (store.doc.to_yaml(), store.doc.to_meta(), store.undo_stack.count()) == before
    for c in ("J101", "J102"):
        devices.tick(c, False)
    assert not devices.add_button.isEnabled()
    assert devices.add_selected() is None
    assert devices.outcome.text() == S.TICK_A_CONNECTOR
    assert store.undo_stack.count() == before[2]


def test_a_device_made_by_hand(devices: DeviceWindow, lib: Path) -> None:
    new = devices.new_device()
    assert isinstance(new, NewDeviceDialog) and new.isVisible() and not new.isModal()
    new.name.setText("PSU")
    assert not new.edit_connector(0, 1, "x")  # a new row needs its name first
    assert new.outcome.text() == S.NOT_CHANGED_NOTHING.format(error=S.CONNECTOR_FIRST)
    assert new.paste_connectors(0, 0, [["P1", "PWR (EXAMPLE)", "EXAMPLE plug"], ["P2"]])
    new.select_connector(0)
    assert new.pins_label.text() == S.PINS_OF.format(cid="P1")
    assert new.paste_pins(
        0, 0, [["1", "", "VOUT", "out", "28V", "", "", "EX"], ["2", "", "RTN", "", "", "", "", ""]]
    )
    assert not new.edit_pin(2, 1, "x")  # a new pin row needs its pin first
    new.select_connector(1)
    assert new.edit_pin(0, 0, "A")
    assert new.edit_pin(0, 3, "bidir")
    blank = [""] * len(S.NEW_PIN_COLUMNS)
    assert new.pin_table.cells.rows == [["A", "", "", "bidir", *blank[4:]], blank]
    path = new.save()
    assert path is not None and path.resolve() == (lib / "PSU.yml").resolve()
    assert new.outcome.text().startswith("Saved the device PSU")
    assert _upstream(path) == {"P1", "P2"}
    side = yaml.safe_load((lib / "PSU.meta.yaml").read_text(encoding="utf-8"))
    assert side["connectors"]["P1"] == {"interface": "PWR (EXAMPLE)"}
    assert side["pins"]["P1"]["1"] == {
        "function": "VOUT",
        "direction": "out",
        "level": "28V",
        "description": "EX",
    }
    sel = devices.selected_device()  # the window lists and selects the new device
    assert sel is not None and sel.name == "PSU" and devices.ticked() == ["P1", "P2"]


def test_a_row_can_be_removed_and_a_problem_is_shown(devices: DeviceWindow, lib: Path) -> None:
    new = devices.new_device()
    new.name.setText("BAD")
    assert new.paste_connectors(0, 0, [["P1"], ["P2"]])
    new.select_connector(1)
    assert new.edit_pin(0, 0, "1")
    assert new.edit_connector(0, 0, "")  # clear the first cell: P1 goes, P2 keeps its pins
    width = len(S.NEW_PIN_COLUMNS)
    assert new.connector_rows == [["P2", *[""] * (len(S.NEW_CONNECTOR_COLUMNS) - 1)]]
    assert new.pin_rows == [[["1", *[""] * (width - 1)]]]
    assert not new.paste_pins(0, width - 3, [["in", "5V", "EX", "more"]])  # too wide
    assert "room for 3" in new.outcome.text()
    new.select_connector(0)
    assert new.edit_pin(0, 3, "sideways")
    assert new.save() is None
    assert new.outcome.text().startswith(S.CANNOT_SAVE_DEVICE.format(error=""))
    assert "direction" in new.outcome.text()
    assert not (lib / "BAD.yml").exists()
    new.name.setText("")
    assert new.save() is None and new.outcome.text() == S.GIVE_DEVICE_NAME


def test_a_device_of_the_same_name_is_replaced_only_when_confirmed(
    devices: DeviceWindow, lib: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = (lib / "OBC.yml").read_bytes()
    asked: list[str] = []
    monkeypatch.setattr(devices, "ask_replace", lambda name: asked.append(name) or False)
    new = devices.new_device()
    new.name.setText("OBC")
    assert new.paste_connectors(0, 0, [["P1"]])
    new.select_connector(0)
    assert new.edit_pin(0, 0, "1")
    # OBC has connectors that the new device has not: the question names them and offers to
    # update P1 in OBC (HF2-03); Cancel keeps the device
    new.ask_update = lambda name, _new, _gone: asked.append(name) or None  # type: ignore[method-assign]
    assert new.save() is None
    assert asked == ["OBC"] and new.outcome.text() == S.NOT_REPLACED.format(name="OBC")
    assert (lib / "OBC.yml").read_bytes() == before
    devices.import_name.setText("OBC")
    assert devices.import_table(TABLE) is None  # the import asks the replace question
    assert asked == ["OBC", "OBC"]
    new.ask_update = lambda *_a: "replace"  # type: ignore[method-assign]
    assert new.save() is not None
    assert _upstream(lib / "OBC.yml") == {"P1"}


def test_import_table(devices: DeviceWindow, lib: Path, tmp_path: Path) -> None:
    devices.import_name.setText("OBC2")
    path = devices.import_table(TABLE)
    assert path is not None and path.resolve() == (lib / "OBC2.yml").resolve()
    # the table gives its signals under function, as the example of 6.37.0: a note (WALKWIN-02)
    note = S.IMPORT_TABLE_NOTE.format(note=NO_SIGNAL_COLUMN)
    assert devices.outcome.text() == (
        f"{S.IMPORTED_DEVICE.format(name='OBC2', file='OBC2.yml')} {note}"
    )
    assert _rows(devices.device_list) == [["OBC", "3"], ["OBC2", "3"]]
    sel = devices.selected_device()
    assert sel is not None and sel.name == "OBC2" and devices.import_name.text() == ""
    assert _upstream(path) == {"J1", "J101", "J102"}
    bad = tmp_path / "PSU.csv"
    bad.write_text("connector,pin,direction\nP1,1,out\nP1,2,sideways\n", encoding="utf-8")
    assert devices.import_table(bad) is None
    assert devices.outcome.text().startswith(S.CANNOT_IMPORT.format(error=""))
    assert "PSU.csv, row 3: direction" in devices.outcome.text()
    assert not (lib / "PSU.yml").exists()


def test_the_window_without_a_library(window: MainWindow) -> None:
    dialog = window.show_devices()
    assert dialog.outcome.text() == S.CHOOSE_LIBRARY
    assert dialog.device_list.topLevelItemCount() == 0
    assert dialog.add_selected() is None and dialog.outcome.text() == S.SELECT_DEVICE
    assert dialog.import_table(TABLE) is None and dialog.outcome.text() == S.CHOOSE_LIBRARY
    assert window.store.undo_stack.count() == 0
    assert dialog.connectors.topLevelItem(0) is None
