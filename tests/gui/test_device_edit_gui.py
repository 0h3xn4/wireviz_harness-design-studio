# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A whole library device in the Workbench (example gap G4): New device takes the box connector,
the part, the ICD, the pin signal, role and current; Edit device… changes a device and keeps
what it holds beyond the columns; Insert > Save as device… writes the connectors selected in the
harness as one device. Each file written parses with upstream WireViz (rule 3).

The flatsat devices and all values here are EXAMPLE data, not a real design."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import yaml
from PySide6.QtWidgets import QApplication

from hds.gui import strings as S
from hds.gui.commands import conn_id
from hds.gui.device_window import DeviceWindow
from hds.gui.device_window_base import CONNECTOR_KEYS, PIN_KEYS
from hds.gui.main_window import MainWindow
from hds.gui.new_device_dialog import NewDeviceDialog
from hds.library import add_device, find_device, load_library

FLATSAT_LIB = (
    Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat" / "library"
)


@pytest.fixture
def lib(tmp_path: Path) -> Path:
    folder = tmp_path / "lib"
    shutil.copytree(FLATSAT_LIB, folder)
    return folder


@pytest.fixture
def devices(window: MainWindow, lib: Path, tmp_path: Path) -> DeviceWindow:
    config = tmp_path / "config"
    config.mkdir()
    (config / "library.json").write_text(json.dumps({"folder": "../lib"}), encoding="utf-8")
    window.set_config_dir(config)
    dialog = window.show_devices()
    QApplication.processEvents()
    return dialog


def _data(folder: Path, name: str) -> list[tuple[object, ...]]:
    d = find_device(load_library(folder), name)
    return [(e.connector, e.attrs, e.connector_meta, e.pin_meta) for e in d.entries]


def test_the_columns_name_every_field_and_the_tables_scroll(devices: DeviceWindow) -> None:
    new = devices.new_device()
    assert len(S.NEW_CONNECTOR_COLUMNS) == len(CONNECTOR_KEYS)
    assert len(S.NEW_PIN_COLUMNS) == len(PIN_KEYS)
    for key in ("box_type", "box_gender", "icd_doc", "icd_version", "icd_link", "part_id"):
        assert key in CONNECTOR_KEYS
    for key in ("signal", "role", "current_a"):
        assert key in PIN_KEYS
    model = new.connector_table.cells
    assert model.tips[CONNECTOR_KEYS.index("box_type")]
    chars = new.connector_table.fontMetrics().averageCharWidth()
    assert new.connector_table.sizeHint().width() <= chars * 70  # fits the screen at 200 %
    assert new.width() < 1366


def test_a_whole_device_typed_and_pasted(devices: DeviceWindow, lib: Path) -> None:
    new = devices.new_device()
    new.name.setText("PSU")
    values = {
        "id": "J1",
        "interface": "28 V power (EXAMPLE)",
        "type": "D-sub 9",
        "subtype": "female",
        "box_type": "D-sub 9",
        "box_gender": "male",
        "pn": "PN-1",
        "manufacturer": "EXAMPLE",
        "mpn": "MPN-1",
        "part_id": "FS-DS09-F",
        "icd_doc": "ICD-PSU (EXAMPLE)",
        "icd_version": "2",
        "icd_link": "icd/ICD-PSU.pdf",
        "depth_mm": "9.5",
        "length_to": "rear",
        "max_mating_cycles": "500",
        "rows": "1:5 / 6:9",
        "pigtail": "MIL-STD-681",  # REC-16: the column Pigtail code
    }
    assert new.paste_connectors(0, 0, [[values[k] for k in CONNECTOR_KEYS]])
    new.select_connector(0)
    pin = {"pin": "1", "signal": "+28V", "function": "28 V out", "direction": "out"}
    pin |= {"level": "28V", "role": "power", "current_a": "2.5"}
    assert new.paste_pins(0, 0, [[pin.get(k, "") for k in PIN_KEYS]])
    for n in range(2, 10):
        assert new.edit_pin(n - 1, 0, str(n))
    path = new.save()
    assert path is not None, new.outcome.text()
    side = yaml.safe_load((lib / "PSU.meta.yaml").read_text(encoding="utf-8"))
    j1 = side["connectors"]["J1"]
    assert j1["box_type"] == "D-sub 9" and j1["icd_doc"] == "ICD-PSU (EXAMPLE)"
    assert j1["depth_mm"] == 9.5 and j1["max_mating_cycles"] == 500
    assert j1["manufacturer"] == "EXAMPLE" and j1["rows"] == "1:5 / 6:9"
    assert j1["pigtail"] == "MIL-STD-681"
    assert side["pins"]["J1"]["1"] == {
        "direction": "out",
        "level": "28V",
        "current_a": 2.5,
        "role": "power",
        "function": "28 V out",
    }
    data = yaml.safe_load(path.read_text(encoding="utf-8"))["connectors"]["J1"]
    assert data["pinlabels"][0] == "+28V" and data["manufacturer"] == "EXAMPLE"
    assert data["subtype"] == "female" and data["mpn"] == "MPN-1"
    # a value the sidecar refuses: nothing written, the window says which
    assert new.edit_connector(0, CONNECTOR_KEYS.index("depth_mm"), "deep")
    new.name.setText("PSU2")
    assert new.save() is None and "depth_mm" in new.outcome.text()
    assert not (lib / "PSU2.yml").exists()


def test_edit_device_changes_one_value_and_keeps_the_rest(
    devices: DeviceWindow, lib: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = _data(lib, "OBC")
    monkeypatch.setattr(devices, "ask_replace", lambda name: pytest.fail("asked"))
    assert devices.select_device("OBC")
    dialog = devices.edit_device()
    assert isinstance(dialog, NewDeviceDialog) and dialog.isVisible()
    assert dialog.windowTitle() == S.EDIT_DEVICE_TITLE.format(name="OBC")
    assert dialog.name.text() == "OBC" and dialog.note.isVisible()
    assert [r[0] for r in dialog.connector_rows] == [c for c, *_ in before]
    row = dialog.connector_rows[0]
    assert row[CONNECTOR_KEYS.index("box_type")] == "D-sub 9"
    assert row[CONNECTOR_KEYS.index("depth_mm")] == "9.5"
    assert devices.edit_device("OBC") is dialog  # one window for one device
    assert dialog.save() is not None  # saved as it was: nothing changes
    assert _data(lib, "OBC") == before
    column = CONNECTOR_KEYS.index("icd_version")
    assert dialog.edit_connector(0, column, "4")
    assert dialog.save() is not None  # the device it edits: no question
    after = _data(lib, "OBC")
    assert after[1:] == before[1:]
    assert after[0][2].icd_version == "4"  # type: ignore[attr-defined]
    assert after[0][1] == before[0][1] and after[0][3] == before[0][3]
    sel = devices.selected_device()
    assert sel is not None and sel.name == "OBC"


def test_save_as_device_takes_the_selected_connectors(
    window: MainWindow, devices: DeviceWindow, lib: Path
) -> None:
    window.statusBar().clearMessage()
    assert window.save_as_device() is None  # nothing selected
    assert window.statusBar().currentMessage() == " ".join(S.SAVE_AS_DEVICE_NONE.split())
    obc = find_device(load_library(lib), "OBC")
    window.store.apply("add", lambda doc: add_device(doc, obc, ["J1", "J3"]))
    window.store.select([conn_id("OBC_J1"), conn_id("OBC_J3")])
    assert window.actions_["save_device"] in window.canvas.block_actions
    window.actions_["save_device"].trigger()
    QApplication.processEvents()
    [dialog] = devices.drafts
    assert dialog.windowTitle() == S.SAVE_AS_DEVICE_TITLE and dialog.isVisible()
    assert dialog.name.text() == "OBC" and [r[0] for r in dialog.connector_rows] == ["J1", "J3"]
    dialog.name.setText("OBC-COPY")
    path = dialog.save()
    assert path is not None, dialog.outcome.text()
    copy = {c: rest for c, *rest in _data(lib, "OBC-COPY")}
    for c, *rest in _data(lib, "OBC"):
        if c in ("J1", "J3"):
            assert copy[c] == rest, c
    assert window.store.undo_stack.count() == 1  # the harness did not change
