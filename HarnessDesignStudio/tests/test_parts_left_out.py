# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A real parts export (InvenTree) holds more than harness parts (5.3.0, fast and easy, audit
findings 3.1 and 3.2).

- A row whose category is none of the harness categories (a resistor, a screw, a circuit board) is
  left out and listed by category, not counted as an error: the harness rows are imported.
- A part that is already in the library keeps its category: a non-harness category for it stays
  an error.
- A category path is read by its deepest harness step: `Connectors/Contacts` is a contact.
- An error in a harness row still stops the import, unless `--skip-bad-rows`.
- The import wizard shows a left-out row as *Left out*, and a row that stops an all-or-nothing
  import as *Must be fixed*, never as *Skipped*.

Every part number here is EXAMPLE data."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from harness_design_studio.cli.main import main
from harness_design_studio.core.commands import Put
from harness_design_studio.core.imports import read_table
from harness_design_studio.core.io.loader import load_project
from harness_design_studio.core.io.saver import save_project
from harness_design_studio.core.library_import import (
    _category_word,
    guess_mapping,
    plan_parts_import,
)
from harness_design_studio.core.model import Part, Project
from harness_design_studio.gui import import_kinds, strings

EXPORT = """IPN,Name,Category,MPN,Weight
EX-RES-10K,Resistor 10k,Electronics/Passives/Resistors,EX-R10K,0.1
EX-CAP-100N,Capacitor 100n,Electronics/Passives/Capacitors,EX-C100N,0.1
EX-SCREW-M3,Screw M3x8,Mechanical/Fasteners,EX-M3X8,1.2
EX-DSUB-9P,D-Sub 9 plug,Electronics/Connectors/D-Sub,EX-DE9P,12.5
EX-CNT-22D,Crimp contact 22D,Electronics/Connectors/Contacts,EX-CNT22,0.2
EX-WIRE-22,Wire 22 AWG,Wires,EX-W22,
EX-PCB-OBC,Computer board,Electronics/PCBs,EX-PCB1,40
"""


def _table(tmp_path: Path, text: str = EXPORT) -> list[list[str]]:
    f = tmp_path / "parts.csv"
    f.write_text(text, encoding="utf-8")
    return read_table(f)


def _parts(plan) -> dict[str, Part]:  # type: ignore[no-untyped-def]
    return {
        op.obj.id: op.obj for op in plan.ops if isinstance(op, Put) and isinstance(op.obj, Part)
    }


def test_a_category_path_is_read_by_its_deepest_harness_step() -> None:
    assert _category_word("Electronics/Connectors/Contacts") == "contact"
    assert _category_word("Connectors/Backshells") == "backshell"
    assert _category_word("Connectors/Accessories/Labels") == "label"
    assert _category_word("Connectors/D-Sub") == "connector"  # D-Sub is no category: the parent
    assert _category_word("Electronics/Passives/Resistors") == "electronics/passives/resistors"


def test_rows_outside_the_harness_categories_are_left_out_not_refused(tmp_path: Path) -> None:
    t = _table(tmp_path)
    plan = plan_parts_import(Project(), t, guess_mapping(t[0]), approved=[])
    assert plan.problems == []
    assert sorted(r.part_id for r in plan.left_out) == [
        "EX-CAP-100N", "EX-PCB-OBC", "EX-RES-10K", "EX-SCREW-M3",
    ]  # fmt: skip
    assert plan.ok_count == 3
    parts = _parts(plan)
    assert set(parts) == {"EX-DSUB-9P", "EX-CNT-22D", "EX-WIRE-22"}
    assert parts["EX-CNT-22D"].category == "contact"  # not a connector (finding 3.2)
    assert plan.left_out_text() == (
        "4 rows left out: not a harness category (Capacitors 1, Fasteners 1, PCBs 1, Resistors 1)."
    )


def test_a_library_part_with_a_non_harness_category_is_still_an_error(tmp_path: Path) -> None:
    project = Project()
    project.parts["EX-RES-10K"] = Part(id="EX-RES-10K", category="connector")
    t = _table(tmp_path)
    plan = plan_parts_import(project, t, guess_mapping(t[0]), approved=[])
    assert [r.part_id for r in plan.problems] == ["EX-RES-10K"]
    assert "is not one of" in plan.problems[0].message


def test_an_empty_category_is_still_an_error(tmp_path: Path) -> None:
    t = _table(tmp_path, "IPN,Name,Category\nEX-ODD-1,Something,\n")
    plan = plan_parts_import(Project(), t, guess_mapping(t[0]), approved=[])
    assert len(plan.problems) == 1 and plan.left_out == []


def _project(tmp_path: Path) -> Path:
    folder = tmp_path / "p"
    save_project(Project(), folder)
    return folder


def test_the_command_imports_the_harness_rows_and_lists_the_rest(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = _project(tmp_path)
    f = tmp_path / "parts.csv"
    f.write_text(EXPORT, encoding="utf-8")
    assert main(["import-parts", str(folder), str(f)]) == 0
    out = capsys.readouterr().out
    assert "4 rows left out: not a harness category" in out
    assert "ERROR" not in out
    assert set(load_project(folder).project.parts) == {"EX-DSUB-9P", "EX-CNT-22D", "EX-WIRE-22"}
    assert main(["import-parts", str(folder), str(f), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["left_out"] == 4 and data["problems"] == 0


def test_skip_bad_rows_imports_the_good_rows(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = _project(tmp_path)
    f = tmp_path / "parts.csv"
    f.write_text(EXPORT + "bad id!,Odd,Connectors,X,1\n", encoding="utf-8")
    assert main(["import-parts", str(folder), str(f)]) == 1
    out = capsys.readouterr().out
    assert "--skip-bad-rows" in out and "Nothing was changed" in out
    assert load_project(folder).project.parts == {}
    assert main(["import-parts", str(folder), str(f), "--skip-bad-rows"]) == 0
    assert set(load_project(folder).project.parts) == {"EX-DSUB-9P", "EX-CNT-22D", "EX-WIRE-22"}


def test_the_wizard_shows_left_out_and_must_be_fixed(tmp_path: Path) -> None:
    t = _table(tmp_path)
    source = import_kinds.Source("parts", tmp_path / "parts.csv", t)
    view = import_kinds.plan_import(Project(), source, import_kinds.Options(mapping=guess_mapping(t[0])))  # fmt: skip
    left = [r for r in view.rows if r.result == strings.IMP_LEFT_OUT]
    assert len(left) == 4 and all(r.state == "warning" for r in left)
    assert view.bad_count == 0 and view.importable
    assert any("left out: not a harness category" in n for n in view.notes)

    project = Project()
    project.parts["EX-RES-10K"] = Part(id="EX-RES-10K", category="connector")
    view = import_kinds.plan_import(project, source, import_kinds.Options(mapping=guess_mapping(t[0])))  # fmt: skip
    bad = [r for r in view.rows if r.state == "fail"]
    assert [r.result for r in bad] == [strings.IMP_MUST_FIX]  # all or nothing: not "Skipped"
    assert not view.importable


def test_a_partial_import_still_says_skipped(tmp_path: Path) -> None:
    t = _table(tmp_path, "ID,Type,From,To\nIF-1,Nonsense,A,B\n")
    source = import_kinds.Source("interfaces", tmp_path / "parts.csv", t)
    view = import_kinds.plan_import(Project(), source, import_kinds.Options())
    assert view.partial
    assert [r.result for r in view.rows if r.state == "fail"] == [strings.IMP_SKIPPED]


# ---- the approval values (audit findings 3.3 and 3.5) -------------------------------------------

STATUS = """IPN,Name,Category,Status
EX-DSUB-9P,D-Sub 9 plug,Connectors,Approved
EX-DSUB-15P,D-Sub 15 plug,Connectors,approved
EX-CNT-22D,Contact,Contacts,Review
EX-WIRE-22,Wire,Wires,Rejected
"""


def test_unknown_approval_values_are_named_once_with_the_flags(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = _project(tmp_path)
    f = tmp_path / "parts.csv"
    f.write_text(STATUS, encoding="utf-8")
    assert main(["import-parts", str(folder), str(f)]) == 1
    out = capsys.readouterr().out
    assert (
        "The column Status has values that you have not given a meaning: Approved (2), "
        "Review (1), Rejected (1). Say what each means with --approved VALUE, --pending VALUE "
        "or --rejected VALUE"
    ) in out
    assert "ERROR Approval status" not in out  # one line, not one per row
    assert main(["import-parts", str(folder), str(f), "--json"]) == 1
    rows = json.loads(capsys.readouterr().out)["rows"]
    assert sum("Approval status" in r["message"] for r in rows) == 4  # the rows still say it
    args = ["--approved", "Approved", "--pending", "Review", "--rejected", "Rejected"]
    assert main(["import-parts", str(folder), str(f), *args]) == 0
    parts = load_project(folder).project.parts
    assert parts["EX-DSUB-15P"].approval == "approved"
    assert parts["EX-WIRE-22"].approval == "not_approved"


def test_a_file_without_an_approval_column_says_the_new_parts_are_pending(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = _project(tmp_path)
    f = tmp_path / "parts.csv"
    f.write_text(EXPORT, encoding="utf-8")
    assert main(["import-parts", str(folder), str(f)]) == 0
    assert (
        "The file has no approval column, so the 3 new parts are pending (not approved)."
        in capsys.readouterr().out
    )
    assert main(["import-parts", str(folder), str(f)]) == 0  # nothing new: nothing to say
    assert "no approval column" not in capsys.readouterr().out


def test_the_wizard_notes_name_the_approval_values(tmp_path: Path) -> None:
    t = _table(tmp_path, STATUS)
    source = import_kinds.Source("parts", tmp_path / "parts.csv", t)
    view = import_kinds.plan_import(Project(), source, import_kinds.Options(mapping=guess_mapping(t[0])))  # fmt: skip
    assert any("Approved (2), Review (1), Rejected (1)" in n for n in view.notes)
