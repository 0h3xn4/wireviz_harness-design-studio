# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Import list (roadmap R62): a list of Export list (.ods or .csv) changed in a spreadsheet is
read back into system.blocks.yaml. The changes come first; a row adds or changes, a rename
needs the ID of the row, what the file does not list stays unless removal is chosen, unknown
types and fields are reported, not added. The names are EXAMPLE data."""

from __future__ import annotations

import csv
import io
import shutil
from pathlib import Path

import pytest

from hds.block_edit import placed
from hds.block_import import ListImportError, import_list, plan_import, read_list
from hds.block_outputs import LIST_COLUMNS, list_csv, list_rows, write_list
from hds.blocks import FILE_NAME, Diagram, find_blocks, load_blocks, project_types
from hds.cli import main
from hds.odf_read import ods_rows, sheet_names
from hds.ods import table_sheet, tables_ods

EXAMPLES = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples"
FLATSAT = EXAMPLES / "flatsat"

SMALL = """\
format: 1
title: Import (EXAMPLE)
subsystems:
  Avionics: {x: 0, y: 0, width: 420, height: 200}
blocks:
  OBC: {type: flight, models: [FM, EM], subsystem: Avionics, x: 30, y: 60, width: 150, height: 60}
  PCDU: {type: flight, models: [FM], x: 600, y: 60, width: 150, height: 60}
  SCOE: {type: egse, x: 600, y: 300, width: 150, height: 60}
  SPARE: {type: egse, reqs: [REQ-9], x: 900, y: 300, width: 150, height: 60}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}
- {id: IF-2, from: SCOE, to: OBC, name: TM/TC, type: data, route: [[700, 200]]}
"""


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    out = tmp_path / "project"
    out.mkdir()
    (out / FILE_NAME).write_text(SMALL, encoding="utf-8")
    return out


def _diagram(folder: Path) -> Diagram:
    return load_blocks(folder / FILE_NAME)


def _rows(d: Diagram) -> list[list[str]]:
    return [list(r) for r in list_rows(d)]


def _csv(path: Path, rows: list[list[str]], head: tuple[str, ...] = LIST_COLUMNS) -> Path:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(head)
    w.writerows(rows)
    path.write_text(buf.getvalue(), encoding="utf-8")
    return path


def _row(**cells: str) -> list[str]:
    names = {
        "id": "ID", "a": "From", "a_type": "From type", "a_sub": "From subsystem", "b": "To",
        "b_type": "To type", "b_sub": "To subsystem", "name": "Interface",
        "kind": "Interface type", "models": "Harness per model", "reqs": "Requirements",
        "notes": "Notes",
    }  # fmt: skip
    got = {names[k]: v for k, v in cells.items()}
    return [got.get(c, "") for c in LIST_COLUMNS]


def test_a_list_read_back_unchanged_changes_nothing(tmp_path: Path) -> None:
    d = find_blocks(FLATSAT, project_types(FLATSAT / "config"))
    assert d is not None
    for name in ("list.ods", "list.csv"):
        path = write_list(d, tmp_path / name)
        for remove in (False, True):
            result = import_list(d, path, FLATSAT, remove=remove)
            assert not result.changed and not result.notes and not result.kept
            assert result.lines() == ["Nothing in the diagram changes."]


def test_new_rows_add_blocks_in_their_frame_and_interfaces(folder: Path) -> None:
    d = _diagram(folder)
    rows = _rows(d)
    rows.append(
        _row(a="OBC", a_type="flight unit", a_sub="Avionics", b="STR", b_type="flight unit",
             b_sub="Avionics", name="RS422 attitude", kind="data", reqs="REQ-1", notes="new")
    )  # fmt: skip
    rows.append(_row(a="SCOE", b="BENCH-PS", b_type="EGSE", b_sub="Bench > Supplies", kind="power"))
    result = import_list(d, _csv(folder / "l.csv", rows), folder)
    after = result.after
    assert result.added == ("STR", "BENCH-PS")
    str_ = after.block("STR")
    assert str_ is not None and str_.type == "flight" and str_.subsystem == "Avionics"
    ps = after.block("BENCH-PS")
    assert ps is not None and ps.type == "egse" and ps.subsystem == "Supplies"
    assert after.path("BENCH-PS") == ("Bench", "Supplies")  # the subsystems of the path are added
    new = [i for i in after.interfaces if i.id not in ("IF-1", "IF-2")]
    assert [(i.id, i.from_block, i.to_block, i.type) for i in new] == [
        ("IF-3", "OBC", "STR", "data"),
        ("IF-4", "SCOE", "BENCH-PS", "power"),
    ]
    assert new[0].name == "RS422 attitude" and new[0].reqs == ("REQ-1",) and new[0].notes == "new"
    # a free place in the frame of the block: on no other block, and the frame holds it
    boxes = {b.name: b.box for b in after.blocks}
    assert all(b is not None for b in boxes.values())
    box, frame = boxes["STR"], after.subsystem("Avionics")
    assert box is not None and frame is not None and frame.box is not None
    assert frame.box.x <= box.x and box.x + box.width <= frame.box.x + frame.box.width
    for name, other in boxes.items():
        if name != "STR" and other is not None:
            apart = (
                box.x + box.width <= other.x
                or other.x + other.width <= box.x
                or box.y + box.height <= other.y
                or other.y + other.height <= box.y
            )
            assert apart, name
    assert "models to fill in on the System tab: STR" in result.lines()
    assert "added: STR: type flight; subsystem Avionics" in result.lines()


def test_changed_cells_change_the_blocks_and_the_interfaces(folder: Path) -> None:
    d = _diagram(folder)
    rows = _rows(d)
    rows[0][7], rows[0][11] = "28 V power main", "checked"  # IF-1 name and notes
    rows[1][8], rows[1][10] = "rf", "REQ-2, REQ-3"  # IF-2 type and requirements
    rows[1][1], rows[1][2] = "SCOE", "EGSE"
    rows[0][4], rows[0][6] = "PCDU", "Avionics"  # PCDU into the frame
    spare = next(r for r in rows if r[1] == "SPARE")
    spare[10] = ""  # the requirement IDs of a block without an interface
    result = import_list(d, _csv(folder / "l.csv", rows), folder)
    a = result.after
    i1, i2 = a.interface("IF-1"), a.interface("IF-2")
    assert i1 is not None and i1.name == "28 V power main" and i1.notes == "checked"
    assert i2 is not None and i2.type == "rf" and i2.reqs == ("REQ-2", "REQ-3")
    assert i2.route == ((700.0, 200.0),)  # the same ends keep their bend points
    pcdu, spare_b = a.block("PCDU"), a.block("SPARE")
    assert pcdu is not None and pcdu.subsystem == "Avionics"
    assert spare_b is not None and spare_b.reqs == ()
    text = result.text()
    assert "changed: IF-1" in text and "name: 28 V power -> 28 V power main" in text
    assert "4 changed" in result.counts()


def test_an_empty_type_or_subsystem_cell_of_a_known_block_changes_nothing(folder: Path) -> None:
    d = _diagram(folder)
    rows = [*_rows(d), _row(a="OBC", b="SCOE", name="debug", kind="data")]
    result = import_list(d, _csv(folder / "l.csv", rows), folder)
    obc = result.after.block("OBC")
    assert obc is not None and obc.subsystem == "Avionics" and obc.type == "flight"
    assert [c.name for c in result.changes] == ["IF-3"]


def test_what_the_file_does_not_list_stays_unless_removal_is_chosen(folder: Path) -> None:
    d = _diagram(folder)
    rows = [r for r in _rows(d) if r[0] != "IF-2" and r[1] != "SPARE"]
    path = _csv(folder / "l.csv", rows)
    kept = import_list(d, path, folder)
    assert not kept.changed and kept.kept == ("SCOE", "SPARE", "IF-2")
    assert "stays, not in the file (3): SCOE, SPARE, IF-2" in kept.lines()
    gone = import_list(d, path, folder, remove=True)
    assert gone.after.interface("IF-2") is None and gone.after.block("SPARE") is None
    assert gone.after.block("SCOE") is None  # only IF-2 named it
    assert gone.after.block("OBC") is not None
    assert {(c.change, c.name) for c in gone.changes} >= {("removed", "IF-2"), ("removed", "SPARE")}
    assert gone.after.subsystems == d.subsystems  # subsystems are never removed


def test_a_rename_needs_the_id_of_the_row(folder: Path) -> None:
    d = _diagram(folder)
    rows = _rows(d)
    for r in rows:
        for k in (1, 4):
            if r[k] == "OBC":
                r[k] = "OBC-A"
    result = import_list(d, _csv(folder / "l.csv", rows), folder)
    assert result.renames == (("OBC", "OBC-A"),)
    a = result.after
    assert a.block("OBC") is None and a.block("OBC-A") is not None
    obc = a.block("OBC-A")
    assert obc is not None and obc.models == ("FM", "EM")  # the block keeps all it had
    assert "renamed: block OBC -> OBC-A" in result.lines()
    assert not result.changes  # a rename is not a removed and an added block
    # without the IDs, a new name is a new block and the old one stays
    for r in rows:
        r[0] = ""
    plain = import_list(d, _csv(folder / "m.csv", rows), folder)
    assert plain.renames == () and plain.after.block("OBC") is not None
    assert "OBC" in plain.kept and plain.after.block("OBC-A") is not None


def test_a_rename_that_sidecars_follow_is_held_back(folder: Path) -> None:
    (folder / "W1.meta.yaml").write_text(
        "connectors:\n  J1:\n    mates_device: OBC\n", encoding="utf-8"
    )
    d = _diagram(folder)
    rows = _rows(d)
    for r in rows:
        for k in (1, 4):
            if r[k] == "OBC":
                r[k] = "OBC-A"
    result = import_list(d, _csv(folder / "l.csv", rows), folder)
    assert result.renames == () and result.after.block("OBC-A") is None
    assert result.after == d  # the rows of the new name change nothing
    # offered, not made: with carry it changes the sidecar too (HF6-11)
    assert result.held == (("OBC", "OBC-A", ("W1.meta.yaml",)),)
    assert any("rename offered: block OBC -> OBC-A; W1.meta.yaml" in x for x in result.lines())


def test_rows_that_disagree_change_nothing_and_say_so(folder: Path) -> None:
    d = _diagram(folder)
    rows = _rows(d)
    rows[0][4 + 1] = "EGSE"  # PCDU: egse in this row
    rows.append(_row(a="PCDU", a_type="GSE", b="SCOE", kind="data"))  # and gse in this one
    result = import_list(d, _csv(folder / "l.csv", rows), folder)
    pcdu = result.after.block("PCDU")
    assert pcdu is not None and pcdu.type == "flight"
    assert any(n.startswith("PCDU type: the rows give different values") for n in result.notes)


def test_unknown_types_fields_and_columns_are_reported_not_added(folder: Path) -> None:
    d = _diagram(folder)
    head = (*LIST_COLUMNS, "Colour")
    rows = [[*r, ""] for r in _rows(d)]
    rows.append([*_row(a="OBC", b="NEW", b_type="spaceship", kind="data"), ""])
    rows.append([*_row(a="OBC", b="PCDU", kind="telepathy"), "red"])
    result = import_list(d, _csv(folder / "l.csv", rows, head), folder)
    assert result.after == d
    notes = "\n".join(result.notes)
    assert "spaceship is not a block type of the project" in notes
    assert "telepathy is not an interface type of the project" in notes
    assert "the column Colour is neither a column of Export list nor a field" in notes
    assert "Not read (" in result.text()


def test_a_changed_harness_per_model_cell_is_reported(folder: Path) -> None:
    d = _diagram(folder)
    rows = _rows(d)
    rows[0][9] = "FM, EM"  # worked out: FM only
    result = import_list(d, _csv(folder / "l.csv", rows), folder)
    assert not result.changed
    assert any("Harness per model is worked out" in n for n in result.notes)


def test_the_field_sheets_of_the_ods_are_read(tmp_path: Path) -> None:
    project = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, project)
    d = find_blocks(project, project_types(project / "config"))
    assert d is not None
    path = write_list(d, tmp_path / "list.ods")
    assert sheet_names(path)[:2] == ["Interfaces", "Block fields"]
    sheets = {}
    for n in ("Interfaces", "Block fields"):
        got = [r for _n, r in ods_rows(path, n)]
        sheets[n] = [[*r, *[""] * (len(got[0]) - len(r))] for r in got]
    block_rows = sheets["Block fields"]
    head = block_rows[0]
    k = head.index("Power [W]")
    pcdu = next(r for r in block_rows if r[0] == "PCDU")
    pcdu[k] = "7,5 W"  # a decimal comma and the unit are read
    first = table_sheet("t", "Interfaces", sheets["Interfaces"][0], sheets["Interfaces"][1:],
                        (20.0,) * len(sheets["Interfaces"][0]))  # fmt: skip
    second = table_sheet("t", "Block fields", head, block_rows[1:], (20.0,) * len(head))
    (tmp_path / "edited.ods").write_bytes(tables_ods("t", [first, second]))
    result = import_list(d, tmp_path / "edited.ods", project)
    b = result.after.block("PCDU")
    assert b is not None and dict(b.fields)["Power"] == 7.5
    assert [c.name for c in result.changes] == ["PCDU"] and not result.notes


def test_a_file_that_is_no_list_is_refused(tmp_path: Path) -> None:
    (tmp_path / "x.txt").write_text("hello", encoding="utf-8")
    with pytest.raises(ListImportError, match="give an .ods or .csv"):
        read_list(tmp_path / "x.txt")
    (tmp_path / "x.csv").write_text("Name,Value\nA,1\n", encoding="utf-8")
    with pytest.raises(ListImportError, match="has no row with the columns ID, From, To"):
        read_list(tmp_path / "x.csv")
    (tmp_path / "x.ods").write_bytes(b"not a zip")
    with pytest.raises(ListImportError, match="not an .ods file"):
        read_list(tmp_path / "x.ods")


def test_the_flatsat_list_adds_a_second_wheel_and_takes_nothing_away() -> None:
    d = find_blocks(FLATSAT, project_types(FLATSAT / "config"))
    assert d is not None
    result = import_list(d, FLATSAT / "inputs" / "blocks-list.csv", FLATSAT)
    assert result.added == ("RW2",) and not result.notes
    assert len(result.after.interfaces) == len(d.interfaces) + 2
    assert {b.name for b in d.blocks} <= {b.name for b in result.after.blocks}
    rw2 = result.after.block("RW2")
    assert rw2 is not None and rw2.type == "wheel" and rw2.subsystem == "AOCS"


def test_the_command_shows_the_changes_first_and_writes_with_a_backup(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    d = _diagram(folder)
    rows = [*_rows(d), _row(a="OBC", b="SCOE", name="debug", kind="data")]
    path = _csv(folder / "l.csv", rows)
    before = (folder / FILE_NAME).read_text(encoding="utf-8")
    assert main(["blocks", "import-list", str(path), str(folder), "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "added: IF-3 (OBC - SCOE: debug)" in out and "dry run: nothing written" in out
    assert (folder / FILE_NAME).read_text(encoding="utf-8") == before
    assert main(["blocks", "import-list", str(path), str(folder)]) == 0
    assert (folder / f"{FILE_NAME}.bak").read_text(encoding="utf-8") == before
    assert _diagram(folder).interface("IF-3") is not None
    # a row that is not read: exit code 3, the rest is written
    rows.append(_row(a="OBC", b="PCDU", kind="telepathy"))
    assert main(["blocks", "import-list", str(_csv(path, rows)), str(folder)]) == 3
    assert "telepathy is not an interface type" in capsys.readouterr().out
    # --remove
    keep = [r for r in _rows(_diagram(folder)) if r[1] != "SPARE"]
    assert main(["blocks", "import-list", str(_csv(path, keep)), str(folder), "--remove"]) == 0
    assert _diagram(folder).block("SPARE") is None
    # not a list: wrong use
    (folder / "x.csv").write_text("a,b\n", encoding="utf-8")
    assert main(["blocks", "import-list", str(folder / "x.csv"), str(folder)]) == 2


def test_an_unplaced_diagram_stays_unplaced(tmp_path: Path) -> None:
    folder = tmp_path / "p"
    folder.mkdir()
    (folder / FILE_NAME).write_text(
        "format: 1\nblocks:\n  A: {type: egse}\n  B: {type: egse}\ninterfaces:\n"
        "- {id: IF-1, from: A, to: B, type: data}\n",
        encoding="utf-8",
    )
    d = _diagram(folder)
    rows = [*_rows(d), _row(a="A", b="C", b_type="EGSE", kind="data")]
    result = import_list(d, _csv(folder / "l.csv", rows), folder)
    c = result.after.block("C")
    assert c is not None and c.box is None  # the automatic layout places it
    assert placed(result.after).has_layout()
    assert list_csv(result.after).count("\n") == 3


def test_plan_import_without_a_folder_renames(folder: Path) -> None:
    (folder / "W1.meta.yaml").write_text("connectors:\n  J1:\n    mates_device: OBC\n")
    d = _diagram(folder)
    rows = _rows(d)
    rows[0][1] = rows[1][4] = "OBC-B"
    result = plan_import(d, read_list(_csv(folder / "l.csv", rows)))
    assert result.renames == (("OBC", "OBC-B"),)
