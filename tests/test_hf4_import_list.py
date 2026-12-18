# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""HF4 batch H2: Import list does not clear values for a missing column (HF4-06), refuses
`1,200 W` (HF4-15), names the harnesses of a moved or removed link and warns about a near-twin
block name (HF4-17), adds no second set of links for cleared or re-cased IDs (HF4-18), says
plainly that a CSV is not UTF-8 (HF4-22), and does not report an unchanged `Harness per model`
cell (HF4-23).

All values are EXAMPLE data (the flatsat example), not a real design."""

from __future__ import annotations

import csv
import io
import shutil
from pathlib import Path

import pytest

from hds.block_import import ListImportError
from hds.block_import import import_list as _import_list
from hds.block_outputs import write_list
from hds.block_verify import built_by
from hds.blocks import Diagram, find_blocks, project_types
from hds.cli import main
from hds.connection_list import load_views
from hds.example_copy import EXAMPLES

FLATSAT = EXAMPLES / "flatsat"


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    root = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, root)
    return root


def import_list(d: Diagram, path: Path, folder: Path, remove: bool = False):  # type: ignore[no-untyped-def]
    """The import as the command line runs it: the harnesses of the folder name the links that
    they build."""
    views = load_views(folder)
    return _import_list(d, path, folder, remove, lambda b, ids: built_by(b, views, ids))


def _diagram(folder: Path) -> Diagram:
    d = find_blocks(folder, project_types(folder / "config"))
    assert d is not None
    return d


def _table(d: Diagram, tmp_path: Path) -> tuple[list[str], list[list[str]]]:
    path = write_list(d, tmp_path / "export.csv")
    rows = list(csv.reader(io.StringIO(path.read_text(encoding="utf-8"))))
    return rows[0], rows[1:]


def _write(path: Path, head: list[str], rows: list[list[str]], encoding: str = "utf-8") -> Path:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(head)
    w.writerows(rows)
    path.write_text(buf.getvalue(), encoding=encoding)
    return path


def _row(head: list[str], rows: list[list[str]], iid: str) -> list[str]:
    return next(r for r in rows if r[head.index("ID")] == iid)


# ---- HF4-06 -------------------------------------------------------------------------------------
def test_a_renamed_or_deleted_column_clears_nothing(flatsat: Path, tmp_path: Path) -> None:
    d = _diagram(flatsat)
    head, rows = _table(d, tmp_path)
    head[head.index("Requirements")] = "Requirement IDs"
    notes_at = head.index("Notes")
    head.pop(notes_at)
    rows = [r[:notes_at] + r[notes_at + 1 :] for r in rows]
    result = import_list(d, _write(tmp_path / "l.csv", head, rows), flatsat)
    assert not result.changed
    notes = "\n".join(result.notes)
    assert "the file has no column Requirements: the requirement IDs of the interfaces" in notes
    assert "the file has no column Notes: the notes of the interfaces stay" in notes
    assert "the column Requirement IDs is neither a column of Export list" in notes


def test_empty_cells_of_a_present_column_clear_in_their_own_group(
    flatsat: Path, tmp_path: Path
) -> None:
    d = _diagram(flatsat)
    head, rows = _table(d, tmp_path)
    _row(head, rows, "IF-1")[head.index("Requirements")] = ""
    result = import_list(d, _write(tmp_path / "l.csv", head, rows), flatsat)
    assert result.after.interface("IF-1").reqs == ()  # type: ignore[union-attr]
    lines = result.lines()
    assert lines[0] == "cleared (1): an empty cell of the file takes the value away"
    assert lines[1].startswith("  IF-1 ") and "reqs REQ-FS-010" in lines[1]


# ---- HF4-15 -------------------------------------------------------------------------------------
def test_a_thousands_grouped_number_is_refused(flatsat: Path, tmp_path: Path) -> None:
    d = _diagram(flatsat)
    head, rows = _table(d, tmp_path)
    _row(head, rows, "IF-2")[head.index("Power [W]")] = "1,200 W"
    _row(head, rows, "IF-3")[head.index("Power [W]")] = "6,5"
    result = import_list(d, _write(tmp_path / "l.csv", head, rows), flatsat)
    assert dict(result.after.interface("IF-2").fields)["Power"] == 12  # type: ignore[union-attr]
    assert dict(result.after.interface("IF-3").fields)["Power"] == 6.5  # type: ignore[union-attr]
    notes = "\n".join(result.notes)
    assert "Power [W]: 1,200 W: is it 1.2 or 1200? Write 1.2 or 1200; not read" in notes


# ---- HF4-17 -------------------------------------------------------------------------------------
def test_a_moved_link_names_its_harness_and_a_case_typo_is_flagged(
    flatsat: Path, tmp_path: Path
) -> None:
    d = _diagram(flatsat)
    head, rows = _table(d, tmp_path)
    _row(head, rows, "IF-8")[head.index("To")] = "Trx"
    result = import_list(d, _write(tmp_path / "l.csv", head, rows), flatsat)
    text = "\n".join(result.lines())
    assert "built by W105.yml: the harness no longer matches the plan" in text
    assert "check: Trx is added, but the diagram has TRX: only the case or spaces differ" in text


def test_remove_names_the_harness_of_a_removed_link(flatsat: Path, tmp_path: Path) -> None:
    d = _diagram(flatsat)
    head, rows = _table(d, tmp_path)
    rows = [r for r in rows if r[0] != "IF-5"]
    result = import_list(d, _write(tmp_path / "l.csv", head, rows), flatsat, remove=True)
    text = "\n".join(result.lines())
    assert "removed: IF-5" in text
    assert "built by W103.yml" in text


# ---- HF4-18 -------------------------------------------------------------------------------------
def test_cleared_ids_add_no_second_set_of_links(flatsat: Path, tmp_path: Path) -> None:
    d = _diagram(flatsat)
    head, rows = _table(d, tmp_path)
    for r in rows:
        r[0] = ""
    path = _write(tmp_path / "l.csv", head, rows)
    for remove in (False, True):
        result = import_list(d, path, flatsat, remove=remove)
        assert len(result.after.interfaces) == len(d.interfaces)
        assert result.after == d, result.text()
        notes = "\n".join(result.notes)
        assert "same as IF-1 (PCDU - OBC: 28 V power OBC); not added" in notes
        assert "Harness per model" not in notes  # HF4-23: the cells equal the links' models


def test_ids_are_compared_without_case(flatsat: Path, tmp_path: Path) -> None:
    d = _diagram(flatsat)
    head, rows = _table(d, tmp_path)
    row = _row(head, rows, "IF-3")
    row[0] = "if-3"
    row[head.index("Notes")] = "checked"
    result = import_list(d, _write(tmp_path / "l.csv", head, rows), flatsat)
    assert len(result.after.interfaces) == len(d.interfaces)
    assert result.after.interface("IF-3").notes == "checked"  # type: ignore[union-attr]
    assert result.after.interface("if-3") is None
    assert any("if-3 is read as IF-3" in n for n in result.notes)
    assert not result.kept


# ---- HF4-22 -------------------------------------------------------------------------------------
def test_a_cp1252_csv_says_save_as_utf8(
    flatsat: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    d = _diagram(flatsat)
    head, rows = _table(d, tmp_path)
    _row(head, rows, "IF-1")[head.index("Notes")] = "geprüft"
    path = _write(tmp_path / "l.csv", head, rows, encoding="cp1252")
    with pytest.raises(ListImportError, match="not a UTF-8 text.*CSV UTF-8"):
        import_list(d, path, flatsat)
    assert main(["blocks", "import-list", str(path), str(flatsat)]) == 2
    assert "CSV UTF-8" in capsys.readouterr().err


def test_the_cli_says_when_the_earlier_bak_is_replaced(
    flatsat: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    d = _diagram(flatsat)
    head, rows = _table(d, tmp_path)
    _row(head, rows, "IF-1")[head.index("Notes")] = "one"
    first = _write(tmp_path / "a.csv", head, rows)
    assert main(["blocks", "import-list", str(first), str(flatsat)]) == 0
    assert "replaced" not in capsys.readouterr().out
    _row(head, rows, "IF-1")[head.index("Notes")] = "two"
    second = _write(tmp_path / "b.csv", head, rows)
    assert main(["blocks", "import-list", str(second), str(flatsat)]) == 0
    out = capsys.readouterr().out
    assert "the .bak of the change before was replaced" in out


# ---- HF4-23 -------------------------------------------------------------------------------------
def test_a_new_row_with_the_worked_out_models_is_no_note(flatsat: Path, tmp_path: Path) -> None:
    d = _diagram(flatsat)
    head, rows = _table(d, tmp_path)
    new = list(_row(head, rows, "IF-8"))
    new[0] = ""
    new[head.index("Interface")] = "RS422 spare (EXAMPLE)"
    rows.append(new)
    result = import_list(d, _write(tmp_path / "l.csv", head, rows), flatsat)
    assert len(result.after.interfaces) == len(d.interfaces) + 1
    assert not any("Harness per model" in n for n in result.notes), result.notes
