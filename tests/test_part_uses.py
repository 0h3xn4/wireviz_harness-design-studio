# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Where a part is used in the whole project (roadmap R182): one row per item of every harness of
a folder that holds a part, found by its part numbers (`mpn`, `pn`, `spn`, the sidecar
`part_id`), case ignored, with `*` and `?`; `parts used PATTERN --project DIR`, TSV and JSON. All
values are EXAMPLE data."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import yaml

from hds import cli
from hds.connection_list import load_views
from hds.part_uses import (
    ACCESSORY,
    BUNDLE,
    CABLE,
    COLUMNS,
    CONNECTOR,
    HARNESS_PART,
    NOT_NAMED,
    WIRE,
    PartUse,
    find_part,
    part_json,
    part_matches,
    part_summary,
    part_text,
    part_uses,
)

FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


def _files(folder: Path) -> dict[str, bytes]:
    return {
        p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()
    }


def _rows(folder: Path = FLATSAT) -> list[PartUse]:
    return part_uses(load_views(folder))


def _harness(connector: str, fields: dict[str, object]) -> dict[str, object]:
    """A harness of one connector with a cable on two of its pins (WireViz draws only what a
    connection names)."""
    return {
        "connectors": {connector: {"pincount": 3, **fields}},
        "cables": {"C9": {"wirecount": 2, "length": 1}},
        "connections": [[{connector: [1, 2]}, {"C9": [1, 2]}]],
    }


def _write(folder: Path, name: str, data: dict[str, object], meta: str = "") -> None:
    (folder / name).write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    if meta:
        (folder / name.replace(".yml", ".meta.yaml")).write_text(meta, encoding="utf-8")


# ---- R-PARTUSE-01: one row per harness and item, from WireViz's BOM rows ---------------------
def test_each_connector_of_a_bom_row_is_a_row_of_its_own() -> None:
    rows = find_part(_rows(), "EX-DS09S-BS")
    assert [(r.harness, r.item) for r in rows] == [
        ("W101.yml", "OBC_J1"),
        ("W101.yml", "TRX_J1"),
        ("W102.yml", "ADCS_J1"),
        ("W102.yml", "RW1_J1"),
        ("W103.yml", "CAMERA_J1"),
        ("W103.yml", "PCDU_J4"),
    ]
    row = rows[0]
    assert row.what == CONNECTOR and row.select == ("conn:OBC_J1",)
    assert row.text() == "EX-DS09S-BS · W101 (Flatsat) OBC_J1 (connector) · also FS-DS09-F"
    assert row.cells()[:5] == ("EX-DS09S-BS", "W101.yml", "Flatsat", "OBC_J1", "connector")
    assert len(row.cells()) == len(COLUMNS)


def test_cables_bundles_accessories_and_unnamed_items_are_listed() -> None:
    rows = _rows()
    whats = {r.what for r in rows}
    assert {CONNECTOR, CABLE, BUNDLE, ACCESSORY, NOT_NAMED} <= whats
    cable = next(r for r in rows if (r.harness, r.item, r.what) == ("W104.yml", "C1", CABLE))
    assert cable.select == ("cable:C1",) and cable.part == "EX-M-CBL-STP24-3"
    # the two colours of a bundle are two BOM rows: one row per bundle and part
    bundle = [r for r in rows if r.harness == "W101.yml" and r.what == BUNDLE]
    assert [(r.item, r.part) for r in bundle] == [("W1", "EX-W22"), ("W2", "EX-W22")]
    splice = next(r for r in rows if r.what == NOT_NAMED)
    assert (splice.harness, splice.item, splice.select) == ("W206.yml", "", ())
    assert splice.item_text() == "(not named in the drawing)"


def test_every_bom_row_of_every_harness_is_covered() -> None:
    """Human factors (R182): every BOM row of the folder is found (no harness is left out)."""
    views = load_views(FLATSAT)
    rows = _rows()
    for name, view in views:
        for entry in view.harness.bom():
            part = entry.get("mpn") or entry.get("pn")
            assert any(r.harness == name and r.mpn == (entry.get("mpn") or "") for r in rows), (
                name,
                part,
            )


# ---- R-PARTUSE-02: the sidecar parts ---------------------------------------------------------
def test_a_sidecar_part_id_is_a_number_of_its_row() -> None:
    rows = _rows()
    acc = next(r for r in rows if r.what == ACCESSORY)
    assert (acc.harness, acc.item, acc.part_id) == ("W207.yml", "C1", "FS-HS-MARK")
    assert find_part(rows, "FS-HS-MARK") == [acc]  # the accessory's sidecar part (R146)
    # a cable whose wires all have one sidecar part
    assert next(r for r in rows if r.harness == "W104.yml" and r.item == "C1").part_id
    assert all(r.harness != "W101.yml" for r in find_part(rows, "FS-STP24"))


def test_a_wire_with_another_sidecar_part_is_a_row_of_its_own(tmp_path: Path) -> None:
    folder = tmp_path / "p"
    folder.mkdir()
    _write(
        folder,
        "W1.yml",
        {
            "connectors": {"X1": {"pincount": 2, "mpn": "EX-CON"}},
            "cables": {"C1": {"wirecount": 2, "length": 1, "mpn": "EX-CBL"}},
            "connections": [[{"X1": [1, 2]}, {"C1": [1, 2]}]],
            "additional_bom_items": [{"description": "Label", "mpn": "EX-LBL", "qty": 2}],
        },
        "wires:\n  C1:\n    '2': {part_id: EX-WIRE-RD}\n",
    )
    rows = _rows(folder)
    wire = find_part(rows, "ex-wire-rd")
    assert [(r.item, r.what, r.select) for r in wire] == [("C1:2", WIRE, ("wire:C1:2",))]
    label = find_part(rows, "EX-LBL")
    assert [(r.item, r.what, r.select) for r in label] == [("", NOT_NAMED, ())]
    (folder / "W1.meta.yaml").unlink()
    data = _harness("X1", {"mpn": "EX-CON"})
    data["additional_bom_items"] = [
        {"description": "Label", "mpn": "EX-LBL", "qty": 1, "designators": ["L1"]}
    ]
    _write(folder, "W1.yml", data)
    label = find_part(_rows(folder), "EX-LBL")
    assert [(r.item, r.what, r.select) for r in label] == [("L1", HARNESS_PART, ())]


def test_a_part_typed_as_a_bare_mpn_is_found_beside_a_picked_one(tmp_path: Path) -> None:
    """Human factors (R182): a connector typed by hand (no library pick, no part ID) holds the
    part as surely as one picked from the library; both harnesses are found."""
    folder = tmp_path / "p"
    folder.mkdir()
    _write(folder, "W1.yml", _harness("J1", {"mpn": "EX-SUSPECT-9S"}))
    _write(
        folder,
        "W2.yml",
        _harness("J7", {"pn": "PART-9S"}),
        "connectors:\n  J7: {part_id: PART-9S}\n",
    )
    _write(folder, "W3.yml", _harness("P1", {"mpn": "ex-suspect-9s"}))
    rows = _rows(folder)
    assert [(r.harness, r.item) for r in find_part(rows, "EX-SUSPECT-9S")] == [
        ("W1.yml", "J1"),
        ("W3.yml", "P1"),
    ]
    assert [(r.harness, r.item) for r in find_part(rows, "part-9s")] == [("W2.yml", "J7")]


# ---- R-PARTUSE-03: the pattern ---------------------------------------------------------------
def test_a_pattern_ignores_case_and_takes_star_and_question_mark() -> None:
    rows = _rows()
    assert {r.part for r in find_part(rows, "ex-ds09?-bs")} == {"EX-DS09S-BS", "EX-DS09P-BS"}
    assert len(find_part(rows, "EX-DS09*")) == len(find_part(rows, "ex-ds09s-bs")) + len(
        find_part(rows, "EX-DS09P-BS")
    )
    assert find_part(rows, "DS09") == []  # without a sign the whole number must match
    row = rows[0]
    assert not part_matches(row, "") and not part_matches(row, "   ")


def test_a_bracket_is_a_letter_and_a_description_is_never_matched() -> None:
    row = PartUse("A[1]", "W1.yml", None, "J1", CONNECTOR, mpn="A[1]", description="Connector")
    assert part_matches(row, "a[1]") and not part_matches(row, "a1")
    assert not part_matches(row, "Connector")


# ---- R-PARTUSE-04: the command ---------------------------------------------------------------
def test_parts_used_prints_the_rows_and_the_summary(
    flatsat: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = _files(flatsat)
    code = cli.main(["parts", "used", "ex-ds09s*", "--project", str(flatsat)])
    out, err = capsys.readouterr()
    assert code == 0
    lines = out.splitlines()
    assert lines[0].split("\t") == list(COLUMNS) and len(lines) == 7
    assert lines[1].startswith("EX-DS09S-BS\tW101.yml\tFlatsat\tOBC_J1\tconnector\t")
    assert err.strip() == "ex-ds09s*: 6 items in 3 harnesses (W101, W102, W103)."
    assert _files(flatsat) == before  # it only reads


def test_parts_used_json(flatsat: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = cli.main(["parts", "used", "FS-HS-MARK", "--project", str(flatsat), "--format", "json"])
    out, _err = capsys.readouterr()
    assert code == 0
    data = json.loads(out)
    assert data["part"] == "FS-HS-MARK"
    assert data["uses"] == [
        {
            "part": "EX-M-HS-MARK",
            "harness": "W207.yml",
            "kind": "Bench",
            "item": "C1",
            "what": "accessory",
            "mpn": "EX-M-HS-MARK",
            "pn": "EX-HS-MARK",
            "spn": None,
            "part_id": "FS-HS-MARK",
            "manufacturer": "EXAMPLE",
            "description": "Heat-shrink marker sleeve",
        }
    ]
    assert json.loads(part_json("x", [])) == {"part": "x", "uses": []}


def test_parts_used_names_what_was_near_when_nothing_matches(
    flatsat: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = cli.main(["parts", "used", "DS09", "--project", str(flatsat)])
    out, err = capsys.readouterr()
    assert code == 1 and out == ""  # no heading row without a row
    assert "4 numbers contain it (EX-DS09P-BS, EX-DS09S-BS, FS-DS09-F, FS-DS09-M)" in err
    assert "try '*DS09*'" in err  # it matches each of them (CHKG-11)
    assert "Only part numbers are searched; Go to also finds descriptions." in err  # CHKG-12
    code = cli.main(["parts", "used", "NOPE", "--project", str(flatsat)])
    _out, err = capsys.readouterr()
    assert code == 1 and "no item of the harnesses of the folder holds" in err


def test_parts_used_refuses_wrong_use(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["parts", "used", "X", "--project", str(tmp_path / "none")]) == 2
    assert cli.main(["parts", "used", " ", "--project", str(FLATSAT)]) == 2
    _out, err = capsys.readouterr()
    assert "There is no project folder" in err and "needs a part number" in err


def test_the_text_and_the_summary_forms() -> None:
    rows = find_part(_rows(), "EX-W22")
    assert part_text(rows).splitlines()[0] == "\t".join(COLUMNS)
    assert part_text(rows, ",").splitlines()[0] == ",".join(COLUMNS)
    assert part_summary("EX-W22", rows) == "EX-W22: 5 items in 3 harnesses (W101, W102, W103)."
    one = rows[:1]
    assert part_summary("EX-W22", one) == "EX-W22: 1 item in 1 harness (W101)."
