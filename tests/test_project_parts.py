# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Roadmap R99 (takes over R89): the parts list of a project. The WireViz BOM rows of all
harnesses of a folder, added up per part number and unit, with the harnesses, the harness kinds,
`at least` for a cable whose length is missing and the column Generic (R98). No spare factor.
`wires --project DIR --parts FILE` writes it as `.ods`, `.csv` or `.json`; the project report has
it as the sheet Parts. Every part here is EXAMPLE data."""

from __future__ import annotations

import csv
import io
import json
import zipfile
from pathlib import Path

import pytest

from hds.cli import main
from hds.drc.parts import import_parts
from hds.project_parts import COLUMNS, PartsError, read_parts, write_parts

PARTS_CSV = (
    "Part,Category,Manufacturer,Part number,Description,Generic\n"
    "GEN-MD09-F,connector,,,Micro-D 9 socket generic (EXAMPLE),yes\n"
    "EX-MD09-F,connector,EXAMPLE Co,EX-MD9S-01,Micro-D 9 socket (EXAMPLE),no\n"
    "EX-W24,wire,EXAMPLE Co,EX-W24-01,Wire AWG24 (EXAMPLE),no\n"
)


def _connector(name: str, field: str, value: str) -> str:
    return f"  {name}:\n    type: Micro-D 9\n    {field}: {value}\n    pins: [1, 2]\n"


def harness(
    folder: Path, name: str, connectors: str, length: str = "1", kind: str | None = None
) -> Path:
    """A harness of two connectors J1 and J2 and one cable W1 of two wires."""
    text = (
        "connectors:\n"
        + connectors
        + "cables:\n  W1:\n    wirecount: 2\n"
        + (f"    length: {length}\n" if length else "")
        + "    pn: EX-W24\n"
        "connections:\n  - - J1: [1, 2]\n    - W1: [1, 2]\n    - J2: [1, 2]\n"
    )
    path = folder / f"{name}.yml"
    path.write_text(text, encoding="utf-8")
    if kind is not None:
        path.with_name(f"{name}.meta.yaml").write_text(
            f"harness:\n  kind: {kind}\n", encoding="utf-8"
        )
    return path


def project(tmp_path: Path) -> Path:
    """Two harnesses: A with two generic sockets (by pn), B with one generic and one actual."""
    folder = tmp_path / "proj"
    (folder / "config").mkdir(parents=True)
    src = tmp_path / "parts.csv"
    src.write_text(PARTS_CSV, encoding="utf-8")
    assert import_parts(src, folder / "config").ok
    harness(
        folder, "A", _connector("J1", "pn", "GEN-MD09-F") + _connector("J2", "pn", "GEN-MD09-F")
    )
    harness(
        folder,
        "B",
        _connector("J1", "pn", "GEN-MD09-F") + _connector("J2", "mpn", "EX-MD9S-01"),
        length="",
        kind="EM",
    )
    return folder


def test_rows_are_added_up_per_part_number_and_generic_first(tmp_path: Path) -> None:
    parts = read_parts(project(tmp_path))
    first = parts.rows[0]
    assert (first.part, first.generic, first.qty, first.unit) == ("GEN-MD09-F", True, 3.0, "")
    assert first.by_harness == {"A": 2.0, "B": 1.0}
    assert first.harness_kinds == ["no kind", "EM"]
    by_part = {r.part: r for r in parts.rows}
    assert not by_part["EX-MD9S-01"].generic and by_part["EX-MD9S-01"].qty == 1.0
    assert parts.harnesses == ["A", "B"]
    assert parts.summary().startswith("3 part numbers in 2 harnesses; 1 generic")


def test_a_cable_without_length_reads_at_least(tmp_path: Path) -> None:
    rows = [r for r in read_parts(project(tmp_path)).rows if r.part == "EX-W24"]
    assert len(rows) == 1
    row = rows[0]
    assert row.length_missing == ["B"]
    assert row.qty_text() == "at least 1"  # A has 1 m, B adds nothing: too little to order
    assert row.cells()[COLUMNS.index("Length missing")] == "B"


def test_model_counts_its_harnesses_and_those_without_a_kind(tmp_path: Path) -> None:
    parts = read_parts(project(tmp_path), model="FM")
    assert parts.harnesses == ["A"]  # B is EM
    parts = read_parts(project(tmp_path / "x"), model="EM")
    assert parts.harnesses == ["A", "B"]


def test_no_parts_json_means_no_generic_row(tmp_path: Path) -> None:
    folder = project(tmp_path)
    (folder / "config" / "parts.json").unlink()
    assert not any(r.generic for r in read_parts(folder).rows)


@pytest.mark.parametrize("suffix", [".ods", ".csv", ".json"])
def test_the_list_is_written_by_its_suffix(tmp_path: Path, suffix: str) -> None:
    parts = read_parts(project(tmp_path))
    out = write_parts(parts, tmp_path / f"out/parts{suffix}")
    if suffix == ".csv":
        rows = list(csv.reader(io.StringIO(out.read_text(encoding="utf-8"))))
        assert tuple(rows[0]) == COLUMNS and rows[1][0] == "GEN-MD09-F" and rows[1][-1] == "yes"
    elif suffix == ".json":
        data = json.loads(out.read_text(encoding="utf-8"))
        assert data["parts"][0]["generic"] is True and data["parts"][0]["qty"] == 3.0
    else:
        with zipfile.ZipFile(out) as z:
            assert "Parts" in z.read("content.xml").decode("utf-8")
    with pytest.raises(PartsError):
        write_parts(parts, tmp_path / "parts.xlsx")


def test_the_command_writes_the_list(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    folder = project(tmp_path)
    out = tmp_path / "parts.csv"
    assert main(["wires", "--project", str(folder), "--parts", str(out)]) == 0
    printed = capsys.readouterr().out
    assert "1 generic" in printed and out.is_file()
    assert main(["wires", "--project", str(folder), "--parts", str(out), "--model", "FM"]) == 0
    assert "B" not in out.read_text(encoding="utf-8").split("\n", 2)[1]


def test_the_command_refuses_options_that_do_not_fit(tmp_path: Path) -> None:
    folder = project(tmp_path)
    assert main(["wires", "--project", str(folder), "--parts", "p.txt"]) == 2
    assert main(["wires", "--project", str(folder), "--parts", "p.csv", "--trace", "t.csv"]) == 2
    assert main(["wires", str(folder / "A.yml"), "--parts", "p.csv"]) == 2


# ---- R104 TPL-11: wire part IDs and joints -------------------------------------------------------


def test_wires_count_by_their_part_id_and_joints_by_their_sleeve(tmp_path: Path) -> None:
    """A one-wire cable whose wire has a sidecar part ID is listed (and marked generic) by that
    part, not by the WireViz description; a joint without a sleeve part is left out with a note,
    never listed as an n-pin connector; a joint with a sleeve part is listed by it."""
    from dataclasses import replace

    from hds.yaml_writer import HarnessDoc

    folder = tmp_path / "proj"
    (folder / "config").mkdir(parents=True)
    src = tmp_path / "parts.csv"
    src.write_text(
        PARTS_CSV
        + "GEN-W26,wire,,,Wire AWG26 generic (EXAMPLE),yes\n"
        + "EX-SLEEVE,joint,EXAMPLE Co,EX-SL-1,Solder sleeve (EXAMPLE),no\n",
        encoding="utf-8",
    )
    assert import_parts(src, folder / "config").ok
    doc = HarnessDoc()
    for cid in ("J1", "J2"):
        doc.add_connector(cid, "1-3")
        doc.set_connector(cid, mpn="EX-MD9S-01")
    s1 = doc.add_solder_joint()
    s2 = doc.add_solder_joint()
    doc.meta.connectors[s2] = replace(doc.meta.connector(s2), part_id="EX-SLEEVE")
    for pin in ("1", "2"):
        cable, wire = doc.add_wire(("J1", pin), (s1, f"IN{pin}"))
        doc.set_wire(cable, wire, part_id="GEN-W26", length="0.5 m")
    cable, wire = doc.add_wire((s1, "OUT"), ("J2", "1"))
    doc.set_wire(cable, wire, part_id="GEN-W26", length="0.5 m")
    cable, wire = doc.add_wire(("J1", "3"), (s2, "IN1"))
    doc.set_wire(cable, wire, length="0.5 m")
    doc.save(folder / "H.yml")
    parts = read_parts(folder)
    rows = {r.part: r for r in parts.rows}
    assert "GEN-W26" in rows and rows["GEN-W26"].generic and rows["GEN-W26"].qty == 1.5
    assert not [r for r in parts.rows if "Solder joint" in r.description and r.part != "EX-SLEEVE"]
    assert "EX-SLEEVE" in rows and rows["EX-SLEEVE"].qty == 1
    assert any(s1 in n and "sleeve" in n for n in parts.notes)
    assert "1 generic" in parts.summary() or "generic" in parts.summary()
