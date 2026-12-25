# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The free pins of each box connector of a project (roadmap R154).

For each box connector whose pin list the library gives, the pins that no wire of any harness of
the folder reaches are free (`OBC J4: 9 of 37 pins free`), as runs of the pin list (`3 to 9,
14`), with the harness connectors that reach it. A pin wired as a spare counts as free and is
named so; a pin the board does not connect keeps that note; a box connector whose pins are not
known says so and why (rule 5). Shown as the sheet *Free pins* of the project `.ods` and of the
project report, as `free_pins` in the `hds-interfaces` JSON, and on the side panel of a block.
All values are EXAMPLE data."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import jsonschema
import pytest

from hds import cli, schema
from hds.connection_list import ProjectNets, connection_list, load_views
from hds.example_copy import EXAMPLES
from hds.free_pins import (
    FREE_COLUMNS,
    FREE_PINS,
    NOT_CONNECTED,
    FreePins,
    block_names,
    free_pins,
    free_pins_of,
    free_pins_summary,
    pin_runs,
    read_free_pins,
)
from hds.interfaces import read_interfaces, write_project
from hds.mate_sheet import PINS_NOT_KNOWN, box_pin_lists
from hds.odf_read import ods_rows
from hds.project_report import read_report, write_report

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


def _one(folder: Path, device: str, connector: str) -> FreePins:
    found = [
        f for f in read_free_pins(folder) if (f.device, f.box_connector) == (device, connector)
    ]
    assert len(found) == 1, (device, connector)
    return found[0]


def _files(folder: Path) -> dict[str, bytes]:
    return {
        p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()
    }


# ---- the core ----------------------------------------------------------------------------------
def test_pin_runs_follow_the_order_of_the_pin_list() -> None:
    pins = tuple(str(n) for n in range(1, 16))
    assert pin_runs(pins, {"2", "4", "6", "8", "9", "10", "15"}) == "2, 4, 6, 8 to 10, 15"
    assert pin_runs(("A1", "A2", "B1", "SH"), {"A2", "B1", "SH"}) == "A2 to SH"
    assert pin_runs(pins, ()) == ""


def test_each_box_connector_counts_the_pins_no_harness_reaches() -> None:
    j2 = _one(FLATSAT, "PCDU", "J2")
    assert (len(j2.pins), j2.wired) == (15, ("1", "3", "5", "7"))
    assert j2.count_text() == "11 of 15 pins free"
    assert j2.runs() == "2, 4, 6, 8 to 15"
    assert j2.harnesses == ("W101.yml PCDU_J2 (Flatsat)",)  # who reaches it, with its kind
    assert j2.cells() == (
        "PCDU", "J2", "15", "4", "11", "2, 4, 6, 8 to 15", "", "W101.yml PCDU_J2 (Flatsat)", "",
    )  # fmt: skip
    full = _one(FLATSAT, "OBC", "J4")
    assert (full.count_text(), full.runs(), full.free) == ("0 of 9 pins free", "", ())


def test_the_summary_counts_the_free_pins_of_the_project() -> None:
    rows = read_free_pins(FLATSAT)
    assert free_pins_summary(rows) == "Free pins: 151 of 266 pins free at 30 box connectors."
    assert [f.box_connector for f in free_pins_of(rows, "SAS")] == ["OUT"]


def test_a_pin_taken_by_any_harness_of_any_kind_is_not_free(flatsat: Path) -> None:
    """Human factors (R154): a pin that another harness already uses is never offered as free,
    and the harnesses on the connector are named, so a claim is seen."""
    shutil.copy(flatsat / "W103.yml", flatsat / "W199.yml")
    shutil.copy(flatsat / "W103.meta.yaml", flatsat / "W199.meta.yaml")
    _edit(flatsat / "W199.meta.yaml", "kind: Flatsat", "kind: Bench")
    j4 = _one(flatsat, "PCDU", "J4")
    assert j4.harnesses == ("W103.yml PCDU_J4 (Flatsat)", "W199.yml PCDU_J4 (Bench)")
    assert j4.wired == ("1", "3") and j4.count_text() == "7 of 9 pins free"


def test_a_block_that_no_harness_reaches_has_all_its_pins_free(flatsat: Path) -> None:
    for name in ("W107.yml", "W107.meta.yaml"):
        (flatsat / name).unlink()
    j4 = _one(flatsat, "OBC", "J4")
    assert (j4.count_text(), j4.runs(), j4.harnesses) == ("9 of 9 pins free", "1 to 9", ())
    # a library device that is neither a block nor named by a harness is not listed
    for name in ("library/JTAG-PROBE.yml",):
        shutil.copy(flatsat / name, flatsat / "library" / "SPARE-UNIT.yml")
    assert not [f for f in read_free_pins(flatsat) if f.device == "SPARE-UNIT"]


def test_a_pin_wired_as_a_spare_is_a_spare_wire_not_a_free_pin(flatsat: Path) -> None:
    """Human factors (CHK-03): a pin wired as a spare carries a contact and a wire to another
    unit. It is not free (safe-to-mate, labels); it is counted apart with its far end, the room a
    late signal has only by re-using that wire."""
    _edit(
        flatsat / "W107.meta.yaml",
        "    '7': {direction: in, level: LVDS, current_a: 0.004, role: signal,",
        "    '7': {direction: in, level: LVDS, current_a: 0.004, role: spare,",
    )
    j4 = _one(flatsat, "OBC", "J4")
    assert j4.free == () and j4.spare == () and j4.spare_wired == ("7",)
    assert j4.spare_far == ("7 → CAMERA_J2:4 (CAMERA J2)",)
    assert j4.count_text() == "0 of 9 pins free, 1 spare wire"
    cells = j4.cells()
    assert cells[2:7] == ("9", "8", "0", "", "7 → CAMERA_J2:4 (CAMERA J2)") and cells[-1] == ""
    assert j4.data()["spare_wired"] == ["7"] and j4.data()["free"] == []
    camera = _one(flatsat, "CAMERA", "J2")  # the other end of the wire is wired there
    assert "4" in camera.wired
    summary = free_pins_summary(read_free_pins(flatsat))
    assert summary.startswith("Free pins: 151 of 266 pins free at 30 box connectors, ")
    assert "1 spare wire apart." in summary


def test_a_name_that_differs_only_in_case_is_not_counted_as_free(flatsat: Path) -> None:
    """Human factors (CHK-04): `mates_device: obc` must not make all of OBC J4 read as free while
    W107 wires its nine pins; both rows say what was meant."""
    _edit(flatsat / "W107.meta.yaml", "mates_device: OBC\n", "mates_device: obc\n")
    j4 = _one(flatsat, "OBC", "J4")
    text = "W107.yml OBC_J4 names obc (did you mean OBC?)"
    assert j4.near == (text,) and j4.near_pins == j4.pins
    assert j4.free == () and j4.count_text() == "0 of 9 pins free"
    assert j4.notes() == [f"not counted: {text}"]
    written = _one(flatsat, "obc", "J4")
    assert not written.known and f"not counted: {text}" in written.notes()
    assert written.data()["case_only"] == [text]
    summary = free_pins_summary(read_free_pins(flatsat))
    assert "1 harness connector names a device or connector that differs only in case" in summary


def test_a_connector_that_differs_only_in_case_is_not_counted_as_free(flatsat: Path) -> None:
    _edit(flatsat / "W107.meta.yaml", "mates_connector: J4\n", "mates_connector: j4\n")
    j4 = _one(flatsat, "OBC", "J4")
    assert j4.near == ("W107.yml OBC_J4 names j4 (did you mean J4?)",) and j4.free == ()


def test_the_library_role_spare_counts_only_while_no_harness_uses_the_pin(flatsat: Path) -> None:
    meta = flatsat / "library" / "CAMERA.meta.yaml"
    _edit(meta, "    '1': {direction: in, level: 28V, role: power,", "    '1': {role: spare,")
    _edit(
        meta,
        "    '3': {direction: out, level: 0V, role: return, function: 28 V return}\n",
        "    '3': {direction: out, level: 0V, role: return, function: 28 V return}\n"
        "    '4': {role: spare}\n",
    )
    j1 = _one(flatsat, "CAMERA", "J1")
    assert j1.spare == ("4",)  # pin 1 is wired for power by W103: taken, whatever the library says
    assert "1" in j1.wired


def test_a_pin_the_board_does_not_connect_keeps_that_note(flatsat: Path) -> None:
    _edit(
        flatsat / "library" / "CAMERA.meta.yaml",
        "    '3': {direction: out, level: 0V, role: return, function: 28 V return}\n",
        "    '3': {direction: out, level: 0V, role: return, function: 28 V return}\n"
        f"    '8': {{description: {NOT_CONNECTED}}}\n"
        f"    '9': {{description: 'J9; {NOT_CONNECTED}'}}\n",
    )
    j1 = _one(flatsat, "CAMERA", "J1")
    assert j1.not_connected == ("8", "9")
    assert j1.cells()[-1] == f"{NOT_CONNECTED}: 8 to 9"


CAMERA_PINS = (
    "    pins: [1, 2, 3, 4, 5, 6, 7, 8, 9]\n"
    "    pinlabels: [+28V_CAM, '', RTN_CAM, '', '', '', '', '', '']\n"
)
CAMERA_RETURN = (
    "    '3': {direction: in, level: 0V, role: return, function: Return of the camera}\n"
)
CAMERA_ROWS = "    rows: '1:5 / 6:9'\n"


@pytest.mark.parametrize(
    ("edits", "why"),
    [
        (
            [("W103.meta.yaml", "mates_connector: J4", "mates_connector: J9")],
            "no library device PCDU with the connector J9 gives its pins",
        ),
        (
            [
                (
                    "library/PCDU.yml",
                    CAMERA_PINS,
                    "    pins: [1, 2]\n    pinlabels: [+28V_CAM, '']\n",
                ),
                ("library/PCDU.meta.yaml", CAMERA_RETURN, ""),
                ("library/PCDU.meta.yaml", CAMERA_ROWS, ""),
            ],
            "J4 of the library device PCDU has no pin 3, which a harness of the folder wires",
        ),
    ],
)
def test_a_pin_list_that_is_not_known_is_said_and_never_guessed(
    flatsat: Path, edits: list[tuple[str, str, str]], why: str
) -> None:
    for file, old, new in edits:
        _edit(flatsat / file, old, new)
    connector = "J9" if "J9" in why else "J4"
    f = _one(flatsat, "PCDU", connector)
    assert not f.known and f.not_known == why
    assert (f.pins, f.free, f.count_text(), f.runs()) == ((), (), PINS_NOT_KNOWN, "")
    cells = f.cells()
    assert cells[2:6] == ("", "", PINS_NOT_KNOWN, "") and cells[-1] == why
    assert f.data()["pins"] is None and f.data()["free"] is None


def test_a_project_without_a_library_lists_its_box_connectors_as_not_known() -> None:
    rows = read_free_pins(PROJECT)
    assert rows and all(not f.known for f in rows)
    assert all(f.not_known.startswith("the project has no connector library") for f in rows)
    assert free_pins_summary(rows).startswith("Free pins: 0 of 0 pins free at 0 box connectors.")


def test_a_harness_connector_without_mates_connector_is_named_as_not_counted(
    flatsat: Path,
) -> None:
    """Human factors (R154): the pins of a harness connector that names the device but not its
    connector may be taken: each box connector of that device says it, so none reads as surely
    free."""
    _edit(flatsat / "W103.meta.yaml", "    mates_connector: J4\n", "")
    rows = [f for f in read_free_pins(flatsat) if f.device == "PCDU"]
    assert rows and all(f.not_counted == ("W103.yml PCDU_J4",) for f in rows)
    j4 = next(f for f in rows if f.box_connector == "J4")
    assert j4.count_text() == "9 of 9 pins free"  # the count cannot see W103
    assert "not counted: the pins of W103.yml PCDU_J4" in j4.cells()[-1]
    assert free_pins_summary(rows).endswith(
        "1 harness connector names a device but no mates_connector: not counted."
    )


def test_the_core_works_without_a_block_diagram(flatsat: Path) -> None:
    (flatsat / "system.blocks.yaml").unlink()
    assert block_names(flatsat) is None
    views = load_views(flatsat)
    project = ProjectNets(views)
    rows = free_pins(
        connection_list(flatsat, views, project), box_pin_lists(flatsat), None, project
    )
    assert ("PCDU", "J2") in {(f.device, f.box_connector) for f in rows}  # named by a harness


# ---- the outputs -------------------------------------------------------------------------------
def test_the_project_ods_has_the_sheet_free_pins(flatsat: Path, tmp_path: Path) -> None:
    before = _files(flatsat)
    out = write_project(read_interfaces(flatsat), tmp_path / "project.ods")
    assert _files(flatsat) == before  # nothing is written next to the harnesses
    rows = [cells for _, cells in ods_rows(out, FREE_PINS)]
    head = next(n for n, r in enumerate(rows) if r[:2] == list(FREE_COLUMNS[:2]))
    assert rows[head][: len(FREE_COLUMNS)] == list(FREE_COLUMNS)
    body = [r for r in rows[head + 1 :] if r and r[0]]
    obc_j4 = next(r for r in body if r[:2] == ["OBC", "J4"])
    assert obc_j4[2:5] == ["9", "9", "0"]


def test_the_json_holds_free_pins_and_matches_the_schema() -> None:
    data = read_interfaces(FLATSAT).data()
    jsonschema.validate(data, schema.interfaces_schema())
    j2 = next(x for x in data["free_pins"] if (x["device"], x["box_connector"]) == ("PCDU", "J2"))
    assert j2["free"] == ["2", "4", "6", *map(str, range(8, 16))]
    assert j2["harnesses"] == ["W101.yml PCDU_J2 (Flatsat)"] and j2["not_known"] is None
    assert data["version"] == 1  # the key is new; the document keeps its version


def test_the_json_of_a_project_without_a_library_matches_the_schema() -> None:
    data = read_interfaces(PROJECT).data()
    jsonschema.validate(data, schema.interfaces_schema())
    assert all(x["pins"] is None for x in data["free_pins"])


def test_the_command_line_names_the_free_pins_after_the_bench_sheets(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "project.ods"
    cli.main(["wires", "--project", str(FLATSAT), "--export", str(out)])
    text = capsys.readouterr().out
    assert "Free pins: 151 of 266 pins free at 30 box connectors." in text
    js = tmp_path / "p.json"
    cli.main(["wires", "--project", str(FLATSAT), "--export", str(js)])
    assert json.loads(js.read_text(encoding="utf-8"))["free_pins"]


def test_the_project_report_has_the_sheet_and_a_line(tmp_path: Path) -> None:
    report = read_report(FLATSAT)
    assert "Free pins" in report.sheet_names()
    assert ("Free pins", "151 of 266 pins free at 30 box connectors.") in report.lines()
    out = write_report(report, tmp_path / "r.ods")
    about = [r for _, r in ods_rows(out, "Report") if r and r[0] == "Sheet Free pins"]
    assert about and "no wire of any harness reaches" in about[0][1]
