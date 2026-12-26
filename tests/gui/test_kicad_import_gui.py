# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The import of a device from a KiCad netlist or an `.ods` table in Edit > Devices…
(`hds.gui.device_window`). "Import table…" takes `.csv`, `.ods` and `.net`. A netlist opens ONE
window: the device name, the candidate connectors with a tick box each (the first ticks from
`config/library.json`; an unticked one tells why) and the pins of the selected connector. Import
writes only the ticked connectors with `hds.library.import_kicad`; a problem changes nothing.
Each file written parses with upstream WireViz (rule 3).

The netlists of tests/fixtures/kicad and all their values are EXAMPLE data, not a real design."""

from __future__ import annotations

import copy
import csv
import io
import json
from contextlib import redirect_stdout
from pathlib import Path

import pytest
import yaml
from PySide6.QtWidgets import QApplication, QFileDialog

from hds.gui import strings as S
from hds.gui.device_window import DeviceWindow
from hds.gui.device_window_base import valid_name
from hds.gui.kicad_import_dialog import KicadImportDialog
from hds.gui.main_window import MainWindow
from hds.library import import_device
from hds.ods.odf import Cell, Sheet, Workbook, write_ods
from wireviz import wireviz

FIX = Path(__file__).resolve().parents[1] / "fixtures"
TABLE = FIX / "devices" / "obc_example.csv"
NETLIST = FIX / "kicad" / "example_obc_v6.net"
NETLIST_V5 = FIX / "kicad" / "example_obc_v5.net"
KICAD = {
    "select_field": "Offboard",
    "exclude_footprints": ["EXAMPLE:TestPoint_*"],
    "interface_field": "Interface",
    "pn_field": "PN",
}


def _upstream(path: Path) -> dict[str, dict[str, object]]:
    """The connectors of `path` as upstream WireViz reads them (no hds code)."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    with redirect_stdout(io.StringIO()):
        wireviz.parse(copy.deepcopy(data), return_types="harness")
    return dict(data["connectors"])


def _rows(tree: object) -> list[list[str]]:
    t = tree  # a QTreeWidget
    return [
        [t.topLevelItem(i).text(c) for c in range(t.columnCount())]  # type: ignore[attr-defined]
        for i in range(t.topLevelItemCount())  # type: ignore[attr-defined]
    ]


@pytest.fixture
def lib(tmp_path: Path) -> Path:
    folder = tmp_path / "lib"
    import_device(TABLE, folder, "OBC")
    return folder


@pytest.fixture
def config(tmp_path: Path) -> Path:
    folder = tmp_path / "config"
    folder.mkdir()
    return folder


def _library_json(config: Path, **data: object) -> None:
    text = json.dumps({"folder": "../lib", **data})
    (config / "library.json").write_text(text, encoding="utf-8")


@pytest.fixture
def devices(window: MainWindow, lib: Path, config: Path) -> DeviceWindow:
    """The window, with a config folder that names the library, excludes the interdeck
    connectors and sets the KiCad import."""
    _library_json(config, exclude=["J1", "J2"], kicad=KICAD)
    window.set_config_dir(config)
    window.actions_["devices"].trigger()
    dialog = window.dialogs["devices"]
    assert isinstance(dialog, DeviceWindow)
    QApplication.processEvents()
    return dialog


def _open(devices: DeviceWindow, path: Path = NETLIST) -> KicadImportDialog:
    assert devices.import_table(path) is None  # nothing is written yet
    dialog = devices.kicad_dialog
    assert isinstance(dialog, KicadImportDialog) and dialog.isVisible()
    return dialog


def test_the_file_filter_lists_tables_and_netlists(
    devices: DeviceWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[str] = []

    def chosen(*args: object) -> tuple[str, str]:
        seen.append(str(args[3]))
        return "", ""

    monkeypatch.setattr(QFileDialog, "getOpenFileName", chosen)
    assert devices.import_table() is None
    assert seen == [S.TABLE_FILTER]
    first = S.TABLE_FILTER.split(";;")[0]
    assert all(f"*.{s}" in first for s in ("csv", "ods", "net"))
    assert devices.kicad_dialog is None


def test_an_ods_table_goes_to_import_device(
    devices: DeviceWindow, lib: Path, tmp_path: Path
) -> None:
    with TABLE.open(encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f))
    sheet = Sheet("Pins", tuple(tuple(Cell(v) for v in r) for r in rows))
    ods = tmp_path / "PSU.ods"
    ods.write_bytes(write_ods(Workbook("Device table (EXAMPLE)", (sheet,))))
    path = devices.import_table(ods)
    assert path is not None and path.resolve() == (lib / "PSU.yml").resolve()
    assert devices.outcome.text().startswith(  # and the note of WALKWIN-02 after it
        S.IMPORTED_DEVICE.format(name="PSU", file="PSU.yml")
    )
    sel = devices.selected_device()
    assert sel is not None and sel.name == "PSU" and devices.kicad_dialog is None
    assert set(_upstream(path)) == {"J1", "J101", "J102"}


def test_a_netlist_opens_one_window_with_the_first_ticks(devices: DeviceWindow) -> None:
    dialog = _open(devices)
    assert not dialog.isModal()
    assert dialog.name.text() == "EXAMPLE_OBC"  # the board title
    assert _rows(dialog.connectors) == [
        ["J1", "Interdeck (EXAMPLE)", "Interdeck 2x02 (EXAMPLE)", "4", S.EXCLUDED_NOTE],
        ["J2", "Interdeck (EXAMPLE)", "Interdeck 2x02 (EXAMPLE)", "4", S.EXCLUDED_NOTE],
        ["J101", "CAN and UART (EXAMPLE)", "D-sub 9 female (EXAMPLE)", "10", ""],
        ["J102", 'Debug "UART" (EXAMPLE)', "Header 1x04 (EXAMPLE)", "5", S.FOOTPRINT_EXCLUDED_NOTE],
    ]
    assert dialog.ticked() == ["J101"] and dialog.import_button.isEnabled()
    assert dialog.outcome.text() == S.KICAD_READ.format(file=NETLIST.name, n=4, ticked=1)
    item = dialog.connector_item("J101")
    assert item is not None
    dialog.connectors.setCurrentItem(item)
    pins = _rows(dialog.pins)
    assert [p[0] for p in pins] == ["1", "2", "3", "4", "5", "6", "7", "8", "9", "10"]
    assert pins[1] == ["2", "UART_RX", "in", S.TO_FILL_IN, "RXD"]
    assert pins[6] == ["7", "CAN_H", "bidir", S.TO_FILL_IN, "CANH"]
    assert pins[3][1:3] == ["", ""] and "not connected" in pins[3][4]
    assert {p[3] for p in pins} == {S.TO_FILL_IN}  # a netlist has no level
    assert not (devices.folder.folder() or Path()).joinpath("EXAMPLE_OBC.yml").exists()


def test_a_symbol_field_sets_the_first_ticks(devices: DeviceWindow, config: Path) -> None:
    _library_json(config, kicad={"select_field": "Offboard"})
    dialog = _open(devices)
    note = S.NO_FIELD_NOTE.format(field="Offboard")
    assert [r[4] for r in _rows(dialog.connectors)] == [note, note, "", note]
    assert dialog.ticked() == ["J101"]
    _library_json(config)  # no kicad key: the defaults tick every candidate
    dialog = _open(devices, NETLIST_V5)
    assert dialog.name.text() == "EXAMPLE_OBC_V5" and dialog.ticked() == ["J1", "J101"]


def test_import_writes_only_the_ticked_connectors(devices: DeviceWindow, lib: Path) -> None:
    dialog = _open(devices)
    assert dialog.tick("J102") and not dialog.tick("R1")  # R1 is no candidate
    path = dialog.do_import()
    assert path is not None and path.resolve() == (lib / "EXAMPLE_OBC.yml").resolve()
    assert not dialog.isVisible()
    assert devices.outcome.text() == S.IMPORTED_DEVICE.format(
        name="EXAMPLE_OBC", file="EXAMPLE_OBC.yml"
    )
    sel = devices.selected_device()
    assert sel is not None and sel.name == "EXAMPLE_OBC"
    assert [r[0] for r in _rows(devices.connectors)] == ["J101", "J102"]
    connectors = _upstream(path)
    assert set(connectors) == {"J101", "J102"}
    assert connectors["J101"].get("pn") == "EX-DSUB9-F"
    side = yaml.safe_load((lib / "EXAMPLE_OBC.meta.yaml").read_text(encoding="utf-8"))
    assert "level" not in side["pins"]["J101"]["2"]  # nothing invented


def test_no_tick_disables_import(devices: DeviceWindow, lib: Path) -> None:
    dialog = _open(devices)
    assert dialog.tick("J101", False)
    assert not dialog.ticked() and not dialog.import_button.isEnabled()
    assert dialog.do_import() is None and dialog.outcome.text() == S.TICK_A_CONNECTOR
    assert dialog.tick("J1")  # an excluded connector is imported when ticked
    assert dialog.import_button.isEnabled()
    assert dialog.do_import() is not None
    assert set(_upstream(lib / "EXAMPLE_OBC.yml")) == {"J1"}


def test_a_device_of_the_same_name_is_replaced_only_when_confirmed(
    devices: DeviceWindow, lib: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = (lib / "OBC.yml").read_bytes()
    asked: list[str] = []
    monkeypatch.setattr(devices, "ask_replace", lambda name: asked.append(name) or False)
    devices.import_name.setText("OBC")  # the name field of the window gives the name
    dialog = _open(devices)
    assert dialog.name.text() == "OBC"
    assert dialog.do_import() is None
    assert asked == ["OBC"] and dialog.outcome.text() == S.NOT_REPLACED.format(name="OBC")
    assert (lib / "OBC.yml").read_bytes() == before and dialog.isVisible()
    monkeypatch.setattr(devices, "ask_replace", lambda name: True)
    assert dialog.do_import() is not None
    assert set(_upstream(lib / "OBC.yml")) == {"J101"}
    assert devices.import_name.text() == ""


def test_a_problem_shows_its_reason_and_writes_nothing(
    devices: DeviceWindow, lib: Path, tmp_path: Path
) -> None:
    files = sorted(p.name for p in lib.iterdir())
    bad = tmp_path / "board.net"
    bad.write_text("(kicad_sch (version 20231120))", encoding="utf-8")
    assert devices.import_table(bad) is None and devices.kicad_dialog is None
    assert devices.outcome.text().startswith(S.CANNOT_IMPORT.format(error=""))
    assert "File > Export > Netlist" in devices.outcome.text()
    dialog = _open(devices)
    dialog.name.setText("A/B")
    assert dialog.do_import() is None
    assert dialog.outcome.text().startswith(S.CANNOT_IMPORT.format(error=""))
    dialog.name.setText("")
    assert dialog.do_import() is None and dialog.outcome.text() == S.GIVE_DEVICE_NAME
    netlist = tmp_path / "copy.net"
    netlist.write_bytes(NETLIST.read_bytes())
    dialog = _open(devices, netlist)
    netlist.write_text("(export (version", encoding="utf-8")  # changed on disk
    assert dialog.do_import() is None
    assert dialog.outcome.text().startswith(S.CANNOT_IMPORT.format(error=""))
    assert "copy.net" in dialog.outcome.text() and dialog.isVisible()
    assert sorted(p.name for p in lib.iterdir()) == files


def test_a_netlist_without_connectors(devices: DeviceWindow, config: Path) -> None:
    _library_json(config, kicad={"references": ["CN*"]})
    dialog = _open(devices)
    assert dialog.connectors.topLevelItemCount() == 0 and dialog.pins.topLevelItemCount() == 0
    assert dialog.outcome.text() == S.KICAD_NO_CONNECTORS.format(file=NETLIST.name, patterns="CN*")
    assert not dialog.import_button.isEnabled()


def test_a_bad_config_opens_no_window(devices: DeviceWindow, config: Path) -> None:
    _library_json(config, kicad={"references": "J*"})
    assert devices.import_table(NETLIST) is None and devices.kicad_dialog is None
    assert devices.outcome.text().startswith(S.CANNOT_IMPORT.format(error=""))
    assert "kicad" in devices.outcome.text()


def test_the_default_name_is_a_valid_device_name() -> None:
    assert valid_name("OBC board (EXAMPLE)", "x") == "OBC_board_EXAMPLE"
    assert valid_name(None, "obc-v6") == "obc-v6"
    assert valid_name("  ", "..") == ""
    assert valid_name("board.meta", "obc") == "obc"
