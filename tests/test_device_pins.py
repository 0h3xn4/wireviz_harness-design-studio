# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Every pin of a device and where it goes (roadmap R155, `hds.device_pins`).

One row per pin of each box connector of a device, in the order of its library pin list: a wired
pin names its harness, harness connector, wires and far ends (through splices, joints and matched
inline pairs, with the harnesses passed); a pin no wire reaches reads `free` or `spare`; a box
connector whose pins are not known says so and why (rule 5); a harness connector without
`mates_connector` is listed apart as `not counted`. Read only. All values are EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from hds.device_pins import (
    COLUMNS,
    FREE,
    SPARE_WIRE,
    WIRED,
    DevicePin,
    ProjectPinsCache,
    device_pins_summary,
    pin_rows_of,
    read_project_pins,
)
from hds.example_copy import EXAMPLES
from hds.free_pins import NOT_COUNTED, SPARE
from hds.library import NOT_CONNECTED
from hds.mate_sheet import PINS_NOT_KNOWN

FLATSAT = EXAMPLES / "flatsat"
PROJECT = Path(__file__).parent / "fixtures" / "project"


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


def _edit(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, old
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def _files(folder: Path) -> dict[str, bytes]:
    return {
        p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()
    }


def _pins(folder: Path, device: str) -> list[DevicePin]:
    return read_project_pins(folder).of(device)


def test_every_pin_of_each_connector_is_listed_in_the_order_of_the_library() -> None:
    rows = _pins(FLATSAT, "PCDU")
    j2 = [r for r in rows if r.box_connector == "J2"]
    assert [r.pin for r in j2] == [str(n) for n in range(1, 16)]  # all 15, library order
    first = j2[0]
    assert first.cells() == (
        "J2", "1", "+28V_OBC", "W101.yml PCDU_J2 (Flatsat)", "W1:1", "OBC_J1:1 (OBC J1)", "",
    )  # fmt: skip
    assert (first.state, first.wired, first.harness, first.connector) == (
        WIRED, True, "W101.yml", "PCDU_J2",
    )  # fmt: skip
    assert j2[1].cells() == ("J2", "2", "", "", "", "", FREE)
    assert len(COLUMNS) == len(first.cells())
    # the connectors come in the order of the free pins (natural order)
    assert list(dict.fromkeys(r.box_connector for r in rows))[:3] == ["J2", "J3", "J4"]


def test_a_far_end_through_an_inline_pair_names_the_harness_passed() -> None:
    """Human factors (R155): at the bench a far end through an inline pair must not be missed;
    the row names every harness passed."""
    row = pin_rows_of(_pins(FLATSAT, "SCOE"), "J1", "1")[0]
    assert row.far_ends == ("OBC_J5:1 (OBC J5) via W205.yml",)
    assert row.harness_text() == "W204.yml SCOE_J1 (Bench)"
    assert row.sentence() == (
        "J1 pin 1, UMB_TM_IN+: W204.yml SCOE_J1 (Bench), wire C1:1, "
        "far end OBC_J5:1 (OBC J5) via W205.yml."
    )


def test_a_far_end_through_a_splice_names_the_splice() -> None:
    row = pin_rows_of(_pins(FLATSAT, "OBC"), "DBG", "8")[0]
    assert len(row.far_ends) == 3 and all(f.endswith("via SP1") for f in row.far_ends)
    assert "far ends JTAG-PROBE_J1:3 (JTAG-PROBE J1) via SP1" in row.sentence()


def test_a_pin_on_two_harnesses_gives_one_row_per_harness(flatsat: Path) -> None:
    """Human factors (R155): the wrong harness opened at the bench. A pin that two harnesses
    reach (an FM and a Bench harness) gives a row for each, and each says the other."""
    shutil.copy(flatsat / "W103.yml", flatsat / "W199.yml")
    shutil.copy(flatsat / "W103.meta.yaml", flatsat / "W199.meta.yaml")
    _edit(flatsat / "W199.meta.yaml", "kind: Flatsat", "kind: Bench")
    rows = pin_rows_of(_pins(flatsat, "PCDU"), "J4", "1")
    assert [r.harness_text() for r in rows] == [
        "W103.yml PCDU_J4 (Flatsat)",
        "W199.yml PCDU_J4 (Bench)",
    ]
    assert all(r.state == WIRED for r in rows)


def test_free_pins_show_the_library_signal_and_the_board_note(flatsat: Path) -> None:
    _edit(
        flatsat / "library" / "CAMERA.meta.yaml",
        "    '3': {direction: out, level: 0V, role: return, function: 28 V return}\n",
        "    '3': {direction: out, level: 0V, role: return, function: 28 V return}\n"
        f"    '8': {{description: {NOT_CONNECTED}}}\n"
        "    '4': {role: spare}\n",
    )
    rows = _pins(flatsat, "CAMERA")
    eight = pin_rows_of(rows, "J1", "8")[0]
    assert (eight.state, eight.notes, eight.wired) == (FREE, (NOT_CONNECTED,), False)
    assert eight.notes_text() == f"{FREE}; {NOT_CONNECTED}"
    four = pin_rows_of(rows, "J1", "4")[0]
    assert four.state == SPARE and four.sentence() == "J1 pin 4: spare."
    assert four.items() == ()  # nothing to open


def test_a_pin_wired_as_a_spare_reads_spare_wire_and_is_not_free(flatsat: Path) -> None:
    _edit(
        flatsat / "W107.meta.yaml",
        "    '7': {direction: in, level: LVDS, current_a: 0.004, role: signal,",
        "    '7': {direction: in, level: LVDS, current_a: 0.004, role: spare,",
    )
    rows = _pins(flatsat, "OBC")
    row = pin_rows_of(rows, "J4", "7")[0]
    assert row.state == SPARE_WIRE and row.wired and row.harness == "W107.yml"
    assert row.cells()[-1] == SPARE_WIRE
    assert device_pins_summary("OBC", rows) == (
        "OBC: 6 connectors, 66 pins: 32 wired, 33 free, 1 spare wire."
    )


def test_a_device_named_only_by_case_reads_not_counted(flatsat: Path) -> None:
    """CHK-04: the pins W107 wires under `obc` are not free in Pins of OBC…, and say why."""
    _edit(flatsat / "W107.meta.yaml", "mates_device: OBC\n", "mates_device: obc\n")
    rows = _pins(flatsat, "OBC")
    nine = pin_rows_of(rows, "J4", "9")[0]
    text = "W107.yml OBC_J4 names obc (did you mean OBC?)"
    assert (nine.state, nine.harness, nine.notes) == (NOT_COUNTED, "W107.yml", (text,))
    assert not [r for r in rows if r.box_connector == "J4" and r.state == FREE]
    summary = device_pins_summary("OBC", rows)
    assert summary.startswith("OBC: 6 connectors, 66 pins: 24 wired, 33 free.")
    assert summary.endswith(f"{NOT_COUNTED}: {text}.")


def test_a_pin_list_that_is_not_known_is_said_and_the_wired_pins_still_listed(
    flatsat: Path,
) -> None:
    _edit(flatsat / "W103.meta.yaml", "mates_connector: J4", "mates_connector: J9")
    rows = [r for r in _pins(flatsat, "PCDU") if r.box_connector == "J9"]
    why, *wired = rows
    assert (why.pin, why.state) == ("", PINS_NOT_KNOWN)
    assert why.notes == ("no library device PCDU with the connector J9 gives its pins",)
    assert [r.pin for r in wired] == ["1", "3"]  # the wired pins only; nothing guessed
    assert all(r.state == PINS_NOT_KNOWN and r.wired for r in wired)
    assert "J9: pins not known." in device_pins_summary("PCDU", rows)


def test_a_project_without_a_library_lists_only_the_wired_pins() -> None:
    pins = read_project_pins(PROJECT)
    for device in pins.devices():
        rows = pins.of(device)
        assert rows and all(r.state == PINS_NOT_KNOWN for r in rows)
        assert not [r for r in rows if r.pin and not r.wired]


def test_a_harness_connector_without_mates_connector_is_listed_apart(flatsat: Path) -> None:
    _edit(flatsat / "W103.meta.yaml", "    mates_connector: J4\n", "")
    rows = _pins(flatsat, "PCDU")
    blind = [r for r in rows if r.state == NOT_COUNTED]
    assert [r.pin for r in blind] == ["1", "3"] and all(r.box_connector == "" for r in blind)
    assert blind[0].notes == (f"{NOT_COUNTED}: the sidecar names PCDU but no mates_connector",)
    assert blind[0].sentence().startswith("PCDU, connector not known, +28V_CAM: W103.yml")
    assert device_pins_summary("PCDU", rows).endswith(
        f"{NOT_COUNTED}: W103.yml PCDU_J4 (Flatsat) (no mates_connector)."
    )


def test_the_summary_counts_the_pins_of_the_device() -> None:
    assert device_pins_summary("OBC", _pins(FLATSAT, "OBC")) == (
        "OBC: 6 connectors, 66 pins: 33 wired, 33 free."
    )
    assert device_pins_summary("NOPE", []).startswith("NOPE: no connector known.")


def test_opening_a_row_selects_its_wires_else_its_connector() -> None:
    row = pin_rows_of(_pins(FLATSAT, "PCDU"), "J2", "1")[0]
    assert row.items() == ("wire:W1:1",)
    assert row.place == "J2 1"
    no_wire = DevicePin("X", "J1", "1", WIRED, harness="W1.yml", connector="P1")
    assert no_wire.items() == ("conn:P1",)
    assert "pcdu" in row.words() and "+28v_obc" in row.words()


def test_the_devices_of_a_project_and_the_cache(flatsat: Path) -> None:
    pins = read_project_pins(flatsat)
    assert {"OBC", "PCDU", "SCOE"} <= set(pins.devices())
    from hds.connection_list import load_views

    views = load_views(flatsat)
    cache = ProjectPinsCache()
    a = cache.of(flatsat, views, ["OBC"], "k1")
    assert cache.of(flatsat, views, ["OBC"], "k1") is a  # nothing changed: not made again
    assert cache.of(flatsat, views, ["OBC"], "k2") is not a  # a harness changed


def test_the_pins_are_read_only(flatsat: Path) -> None:
    before = _files(flatsat)
    pins = read_project_pins(flatsat)
    for device in pins.devices():
        pins.of(device)
    assert _files(flatsat) == before
