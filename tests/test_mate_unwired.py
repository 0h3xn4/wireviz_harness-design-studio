# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The pins without a wire on the sheet *Mate* (HF4-20, roadmap R144).

Under the wired rows of each mating the sheet lists each pin of the box connector that no wire of
that harness connector reaches, marked `not wired`, so that a stray voltage on an unused pin is
measured before the first mating too. The pin list comes from the library device of the block.
When it is not known, the mating gets one `pins not known` row that says only the wired pins are
listed. The summary counts the two apart."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from hds import cli
from hds.connection_list import ProjectNets, connection_list, load_views
from hds.example_copy import EXAMPLES
from hds.interfaces import read_interfaces, write_project
from hds.mate_sheet import (
    MATE_COLUMNS,
    NOT_WIRED,
    PINS_NOT_KNOWN,
    MateRow,
    bench_records,
    box_pin_lists,
    mate_rows,
    mate_summary,
)
from hds.odf_read import ods_rows
from hds.ods import TO_FILL
from hds.project_report import read_report, write_report

FLATSAT = EXAMPLES / "flatsat"
PROJECT = Path(__file__).parent / "fixtures" / "project"
WIRE = MATE_COLUMNS.index("Wire")
FAR = MATE_COLUMNS.index("Far end")
ALSO = MATE_COLUMNS.index("Also on this box connector")
EXPECTED = MATE_COLUMNS.index("Expected")


def _rows(folder: Path, device: str | None = None, model: str | None = None) -> list[MateRow]:
    views = load_views(folder)
    project = ProjectNets(views)
    result = connection_list(folder, views, project)
    return mate_rows(result, project, device, model, box_pin_lists(folder))


def _cells(folder: Path, device: str | None = None) -> list[list[str]]:
    return [list(m.cells()) for m in _rows(folder, device)]


def _edit(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, old
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


def test_each_pin_without_a_wire_gets_a_row_under_the_wired_rows() -> None:
    j2 = [r for r in _cells(FLATSAT, "PCDU") if r[:2] == ["PCDU", "J2"]]
    assert [r[5] for r in j2] == ["1", "3", "5", "7", "2", "4", "6", *map(str, range(8, 16))]
    for r in j2[4:]:
        assert r[WIRE] == NOT_WIRED
        assert r[FAR] == ""
        assert r[EXPECTED] == TO_FILL  # the bench writes the expected value (rule 5)
        assert r[-3:] == ["", "", ""]
    assert all(r[WIRE] != NOT_WIRED for r in j2[:4])


def test_a_pin_without_a_wire_keeps_its_hints_and_names_a_second_harness(flatsat: Path) -> None:
    lib = flatsat / "library" / "PCDU.yml"
    _edit(lib, "[+28V_OBC, '', RTN_OBC,", "[+28V_OBC, SPARE_2, RTN_OBC,")
    rows = _cells(flatsat, "PCDU")
    pin2 = next(r for r in rows if r[:2] == ["PCDU", "J2"] and r[5] == "2")
    assert pin2[MATE_COLUMNS.index("Signal")] == "SPARE_2"  # the label of the library device
    # a second harness of the same kind on the same box connector, which wires pin 2
    shutil.copy(flatsat / "W101.yml", flatsat / "W199.yml")
    shutil.copy(flatsat / "W101.meta.yaml", flatsat / "W199.meta.yaml")
    rows = _cells(flatsat, "PCDU")
    w101 = [r for r in rows if r[:3] == ["PCDU", "J2", "W101.yml"] and r[WIRE] == NOT_WIRED]
    assert w101 and all(r[ALSO] == "W199.yml PCDU_J2" for r in w101)  # it wires none of them


def test_the_summary_counts_the_pins_without_a_wire_apart() -> None:
    rows = _rows(FLATSAT, "PCDU")
    assert mate_summary(rows) == (
        "Mate: 21 wired pins, 48 not wired, at 7 matings of a harness connector to a box "
        "connector; Expected is to fill in."
    )


def test_a_project_without_a_library_says_that_only_wired_pins_are_listed() -> None:
    rows = _rows(PROJECT, "OBC")
    loose = [m for m in rows if not m.wired]
    matings = {(m.box_connector, m.harness, m.connector) for m in rows}
    assert len(loose) == len(matings)  # one row for each mating, no invented pins
    for m in loose:
        cells = m.cells()
        assert cells[WIRE] == PINS_NOT_KNOWN and cells[5] == ""
        assert cells[FAR].startswith("only the wired pins are listed: the project has no")
        assert cells[EXPECTED] == ""  # nothing to measure on this row
    # each one comes after the wired rows of its mating
    for n, m in enumerate(rows):
        if not m.wired:
            assert n + 1 == len(rows) or rows[n + 1].connector != m.connector
    assert mate_summary(rows).endswith(
        "The pins without a wire of 5 matings are not listed: the pin list of the box connector "
        "is not known (pins not known)."
    )


CAMERA_PINS = (
    "    pins: [1, 2, 3, 4, 5, 6, 7, 8, 9]\n"
    "    pinlabels: [+28V_CAM, '', RTN_CAM, '', '', '', '', '', '']\n"
)
CAMERA_PART = (
    "    type: D-sub 9\n    subtype: female\n    pn: FS-DS09-F\n    manufacturer: EXAMPLE\n"
)
CAMERA_PART += "    mpn: EX-DS09S-BS\n"
CAMERA_RETURN = (
    "    '3': {direction: in, level: 0V, role: return, function: Return of the camera}\n"
)
CAMERA_ROWS = "    rows: '1:5 / 6:9'\n"  # the pin rows of J4 (the first connector with them)


@pytest.mark.parametrize(
    ("edits", "why"),
    [
        (
            [("W103.meta.yaml", "mates_connector: J4", "mates_connector: J9")],
            "no library device PCDU with the connector J9 gives its pins",
        ),
        (
            [("W103.meta.yaml", "    mates_connector: J4\n", "")],
            "the sidecar gives no mates_connector",
        ),
        (
            [
                ("library/PCDU.yml", CAMERA_PART + CAMERA_PINS, "    pins: [1]\n"),
                ("library/PCDU.meta.yaml", CAMERA_RETURN, ""),
                ("library/PCDU.meta.yaml", CAMERA_ROWS, ""),
            ],
            "J4 of the library device PCDU has only the placeholder pin 1 of a port made on a "
            "block",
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
            "J4 of the library device PCDU has no pin 3, which this harness connector wires",
        ),
        (
            [
                (
                    "library/PCDU.yml",
                    CAMERA_PINS,
                    "    pins: [1, 2]\n    pinlabels: [+28V_CAM, '']\n",
                )
            ],
            "the library device PCDU cannot be read: PCDU.meta.yaml, line 107",  # pin 3 is gone
        ),
    ],
)
def test_a_pin_list_that_is_not_known_gives_one_row_with_the_reason(
    flatsat: Path, edits: list[tuple[str, str, str]], why: str
) -> None:
    for file, old, new in edits:
        _edit(flatsat / file, old, new)
    rows = [m for m in _rows(flatsat, "PCDU") if m.harness == "W103.yml"]
    loose = [m for m in rows if not m.wired]
    assert len(loose) == 1
    assert loose[0].state == PINS_NOT_KNOWN
    assert loose[0].far_ends[0].startswith(f"only the wired pins are listed: {why}")
    assert [m.pin for m in rows if m.wired] == ["1", "3"]


def test_the_pin_list_comes_from_the_library_device_of_the_block(flatsat: Path) -> None:
    lib = flatsat / "library"
    (lib / "PCDU.yml").rename(lib / "PCDU-EM.yml")
    (lib / "PCDU.meta.yaml").rename(lib / "PCDU-EM.meta.yaml")
    _edit(
        flatsat / "system.blocks.yaml",
        "subsystem: Power, library: PCDU,",
        "subsystem: Power, library: PCDU-EM,",
    )
    pins = box_pin_lists(flatsat)
    assert pins[("PCDU", "J2")].pins == tuple(map(str, range(1, 16)))  # the block's device
    assert ("PCDU-EM", "J2") in pins  # and each device under its own name
    assert not box_pin_lists(PROJECT)  # no library: nothing is known


def test_with_a_model_only_the_matings_of_that_kind_get_unwired_rows() -> None:
    bench = _rows(FLATSAT, "PCDU", "Bench")
    assert {m.kind for m in bench} <= {"Bench", None}
    assert {m.box_connector for m in bench if m.state == NOT_WIRED} == {"J7", "J8"}


def test_the_project_ods_and_report_hold_the_same_rows_as_mate_for_one_device(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = write_project(read_interfaces(FLATSAT), tmp_path / "p.ods")
    sheet = [cells for _, cells in ods_rows(out, "Mate")][1:]
    one = tmp_path / "pcdu.ods"
    assert (
        cli.main(["wires", "--project", str(FLATSAT), "--mate", "PCDU", "--export", str(one)]) == 0
    )
    assert "21 wired pins, 48 not wired" in capsys.readouterr().out
    pcdu = [cells for _, cells in ods_rows(one, "Mate")][1:]
    assert [r for r in sheet if r[0] == "PCDU"] == pcdu
    assert sum(r[WIRE] == NOT_WIRED for r in pcdu) == 48
    report = write_report(read_report(FLATSAT), tmp_path / "report.ods")
    assert [cells for _, cells in ods_rows(report, "Mate")][1:] == sheet
    # a fresh sheet holds no filled-in bench row: the new rows are not taken for records
    assert bench_records(out) == bench_records(one) == bench_records(report) == 0


def test_a_filled_in_row_without_a_wire_is_kept_like_any_other(tmp_path: Path) -> None:
    one = tmp_path / "pcdu.tsv"
    assert (
        cli.main(["wires", "--project", str(FLATSAT), "--mate", "PCDU", "--export", str(one)]) == 0
    )
    lines = one.read_text(encoding="utf-8").splitlines()
    n = next(k for k, line in enumerate(lines) if f"\t{NOT_WIRED}\t" in line)
    cells = lines[n].split("\t")
    cells[MATE_COLUMNS.index("Measured")] = "0.0 V"
    lines[n] = "\t".join(cells)
    one.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert bench_records(one) == 1
    assert (
        cli.main(["wires", "--project", str(FLATSAT), "--mate", "PCDU", "--export", str(one)]) == 1
    )
