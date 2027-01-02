# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Filled test plans across an update of HDS, and Compare with file / `diff` (batch F8 of the
6.45.0 check: V645-U-01, V645-R-04, V645-R-05).

- V645-U-01 (R-V645U-01): a plan that another version of HDS wrote and people filled in keeps
  its results when the next export writes it again, if the harness and its tests are the same:
  only the version changed (or the version and the change register). A result goes only to the
  test with the same tool cells. When something else changed, the status and the export give
  the real reason, and a plan without results names the kept copy of the earlier one.
- V645-R-05 (R-V645R-05): the list form of the part number of a bundle of one wire that HDS 6.43
  wrote (`pn: [FS-W26]`) is no change against `pn: FS-W26`.
- V645-R-04 (R-V645R-04): a sidecar, the block diagram or another YAML file is no harness to
  compare with: it is refused with a plain sentence, not compared as an empty harness.

The other version is played by this one with its version texts set to 6.43.1 (the version
line of the Cover, the provenance, the plan check); a text that the rules of that version
wrote differently is typed into the Review sheet."""

from __future__ import annotations

import json
import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
import yaml
from test_hf8_register_plan import needs_dot, set_cells
from test_plan_results import edit_test_sheet

import hds
import hds.ods.layout53.cover_notes as cover_notes
import hds.ods.odf as odf
import hds.ods.verify.checking as checking
import hds.ods.verify.other_sheets as other_sheets
from hds.adapter import load_harness
from hds.cli import main
from hds.diff import diff_views, load_file
from hds.export import ExportResult, export_harness
from hds.odf_read import ods_rows
from hds.ods import carries_plan, plan_results
from hds.ods.results import test_carry as carried_tests

FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"
OLD = "6.43.1"
OLD_NAME = f"Harness Design Studio {OLD}"
SV003 = "- version: SV003\n  date: '2027-01-02'\n  by: EXAMPLE\n  text: EXAMPLE change three\n"


@pytest.fixture
def work(tmp_path: Path) -> Iterator[Path]:
    root = tmp_path / "fs"
    shutil.copytree(FLATSAT, root, ignore=shutil.ignore_patterns("inputs", "logo"))
    yield root


def _export(work: Path, **kw: object) -> ExportResult:
    return export_harness(work / "W201.yml", work / "out", config_dir=work / "config", **kw)  # type: ignore[arg-type]


def _old_export(work: Path) -> Path:
    """Export W201 as HDS 6.43.1 did; the plan."""
    with pytest.MonkeyPatch.context() as mp:
        for module, name in (
            (hds, "__version__"),
            (odf, "__version__"),
            (cover_notes, "__version__"),
            (checking, "HDS_VERSION"),
            (other_sheets, "HDS_VERSION"),
        ):
            mp.setattr(module, name, OLD)
        result = _export(work)
    assert result.ok, result.failed or result.plan_problems
    prov = json.loads((work / "out" / "W201.provenance.json").read_text(encoding="utf-8"))
    assert prov["tool_version"] == OLD
    plan = work / "out" / "W201.ods"
    assert any(OLD_NAME in c for _, cells in ods_rows(plan, "Cover") for c in cells)
    return plan


def _view(work: Path):  # type: ignore[no-untyped-def]
    return load_harness(work / "W201.yml", None, work / "config")


def _edit(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def _review_cells(plan: Path) -> tuple[int, int, int]:
    """The row of the headings of Review, the first row under them, and the column after the
    last heading (from 1)."""
    rows = list(ods_rows(plan, "Review"))
    head = next(n for n, cells in rows if cells[:1] == ["Kind"])
    first = next(n for n, cells in rows if n > head and any(cells))
    width = len([c for c in dict(rows)[head] if c])
    return head, first, width + 1


# ---- R-V645U-01: results are carried across an update of HDS -----------------------------------
@needs_dot
def test_an_update_alone_carries_the_results_over(
    work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    plan = _old_export(work)
    edit_test_sheet(plan, ["PASS", "FAIL"], reverse=True)  # the rows sorted the other way
    written = carried_tests(_view(work), plan)
    assert written is not None and sorted(r for r, _ in written.values() if r) == ["FAIL", "PASS"]
    capsys.readouterr()
    args = ["export", str(work / "W201.yml"), "-o", str(work / "out")]
    assert main([*args, "--config", str(work / "config")]) == 0
    out = capsys.readouterr()
    assert f"the filled plan was written by {OLD_NAME}" in out.out
    assert "2 written results carried over" in out.out
    assert "not carried" not in out.err and "nothing written" not in out.err
    # each result is at the test it was written for, and the old plan is kept
    assert carried_tests(_view(work), plan) == written
    assert list((work / "out").glob("W201.results-*.ods"))
    got = plan_results(_view(work), work / "out")
    assert got.state == "written" and got.written == 2 and not got.harness_changed


@needs_dot
def test_an_update_and_a_register_row_carry_the_results_over(work: Path) -> None:
    plan = _old_export(work)
    edit_test_sheet(plan, ["PASS", "PASS"])
    _edit(work / "W201.meta.yaml", "layout:\n", f"{SV003}layout:\n")
    view = _view(work)
    got = plan_results(view, work / "out")
    assert got.state == "written" and got.written == 2 and not got.harness_changed
    assert "harness changed" not in got.text()
    assert f"written by {OLD_NAME}; the harness and its tests are the same" in got.note
    assert "the next export carries the results over" in got.note
    result = _export(work)
    assert result.refused == [] and result.carried == 2 and result.carried_from == OLD_NAME
    assert result.plan_problems == [] and result.not_carried == ""
    assert "SV003" in [c for _, cells in ods_rows(plan, "Cover") for c in cells]
    assert plan_results(_view(work), work / "out").written == 2


@needs_dot
def test_texts_of_the_old_version_are_not_taken_for_typed_cells(work: Path) -> None:
    plan = _old_export(work)
    edit_test_sheet(plan, ["PASS"])
    head, first, added = _review_cells(plan)
    # the rule of the old version wrote another text; the person added a column of notes
    set_cells(plan, "Review", {(first, 5): "a text of the rule of HDS 6.43.1"})
    set_cells(plan, "Review", {(head, added): "Note", (first, added): "asked the supplier"})
    carry = carries_plan(work / "out", _view(work))
    assert carry is not None and carry.written == 1 and carry.old_version == OLD_NAME
    col = "ABCDEFGHIJ"[added - 1]
    # the added column is named (its heading row is not compared), the Cover line is not
    assert carry.left_text() == f"Review {col}{first}"
    result = _export(work)
    assert result.carried == 1 and result.not_carried_count == 1
    [note] = [w for w in result.warnings if "not carried" in w]
    assert f"typed in, or written by {OLD_NAME} other than this version writes it" in note
    assert "W201.results-" in note


@needs_dot
def test_a_result_never_goes_to_a_test_that_is_not_the_same(work: Path) -> None:
    plan = _old_export(work)
    edit_test_sheet(plan, ["PASS", "FAIL"])
    rows = list(ods_rows(plan, "Test"))
    head = next(n for n, cells in rows if cells[:1] == ["Test"])
    first = next(n for n, cells in rows if n > head and "continuity" in cells)
    # the old version named the far end of the first test otherwise: not the same test
    set_cells(plan, "Test", {(first, 5): "PCDU_J9.9"})
    view = _view(work)
    assert carries_plan(work / "out", view) is None
    assert plan_results(view, work / "out").state == "plan changed since export"
    result = _export(work)
    assert result.refused == ["W201.ods"]


@needs_dot
def test_a_design_change_after_an_update_still_says_the_harness_changed(
    work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    plan = _old_export(work)
    edit_test_sheet(plan, ["PASS"])
    _edit(work / "W201.yml", "    length: 2.5\n", "    length: 3.5\n")
    got = plan_results(_view(work), work / "out")
    assert got.harness_changed and "written for the harness as it was" in got.note
    assert f"written by {OLD_NAME}; the harness changed after the export" in got.note
    capsys.readouterr()
    args = ["export", str(work / "W201.yml"), "-o", str(work / "out")]
    assert main([*args, "--config", str(work / "config")]) == 1
    err = capsys.readouterr().err
    assert "holds 1 written test result." in err
    assert (
        f"its results are not carried over: written by {OLD_NAME}; the harness changed after "
        "the export that wrote this plan." in err
    )


@needs_dot
def test_a_changed_config_file_is_named_not_the_harness(work: Path) -> None:
    plan = _export(work).outputs[0].parent / "W201.ods"
    edit_test_sheet(plan, ["PASS"])
    derating = work / "config" / "derating.json"
    derating.write_text(derating.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    got = plan_results(_view(work), work / "out")
    assert not got.harness_changed and "harness changed" not in got.text()
    assert (
        "W201.ods: the next export does not carry the results over: config/derating.json "
        "changed after the export that wrote this plan; with --force it keeps this plan as "
        "W201.results-<date>.ods"
    ) in got.note
    assert _export(work).refused == ["W201.ods"]


@needs_dot
def test_an_empty_plan_names_the_kept_copy_with_the_results(work: Path) -> None:
    plan = _old_export(work)
    edit_test_sheet(plan, ["PASS"])
    _edit(work / "W201.yml", "    length: 2.5\n", "    length: 3.5\n")
    result = _export(work, force=True)
    assert result.kept is not None and result.kept_written == 1
    got = plan_results(_view(work), work / "out")
    assert got.written == 0
    assert f"earlier results are in the kept copy {result.kept.name}" in got.note


@needs_dot
def test_a_typed_cell_that_cannot_be_matched_gives_the_reason(work: Path) -> None:
    plan = _old_export(work)
    edit_test_sheet(plan, ["pass"])
    # a copy of the check row 18 typed into row 30, ticked: rows 18 and 30 fit, neither is sure
    row18 = [c for n, c in ods_rows(plan, "Workmanship") if n == 18][0]
    set_cells(plan, "Workmanship", {(30, 1): row18[0], (30, 2): row18[1], (30, 5): "done"})
    set_cells(plan, "Workmanship", {(18, 5): "done 2"})
    got = plan_results(_view(work), work / "out")
    assert (
        f"the next export does not carry the results over: written by {OLD_NAME}; a typed cell "
        "cannot be matched with a row of the new plan"
    ) in got.note
    assert _export(work).refused == ["W201.ods"]


# ---- R-V645R-05: a list of one part number is its value ----------------------------------------
def _one_wire_bundle(folder: Path, pn: object) -> Path:
    folder.mkdir(exist_ok=True)
    data = {
        "connectors": {"X1": {"pincount": 1}, "X2": {"pincount": 1}},
        "cables": {
            "W1": {
                "category": "bundle",
                "wirecount": 1,
                "pn": pn,
                "manufacturer": pn if isinstance(pn, str) else ["EXAMPLE"],
                "mpn": "EX-26" if isinstance(pn, str) else ["EX-26"],
            }
        },
        "connections": [[{"X1": [1]}, {"W1": [1]}, {"X2": [1]}]],
    }
    if isinstance(pn, str):
        data["cables"]["W1"]["manufacturer"] = "EXAMPLE"
    path = folder / "W26.yml"
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return path


def test_the_list_form_of_a_one_wire_bundle_is_no_change(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    old = _one_wire_bundle(tmp_path / "old", ["FS-W26"])
    new = _one_wire_bundle(tmp_path / "new", "FS-W26")
    assert diff_views(load_file(old), load_file(new), "old", "new").equal
    assert main(["diff", str(old), str(new)]) == 0
    assert "The harnesses are equal." in capsys.readouterr().out
    other = _one_wire_bundle(tmp_path / "other", "FS-W28")
    result = diff_views(load_file(old), load_file(other), "old", "other")
    [change] = result.changes
    assert change.id == "W1" and [(f.name, f.old, f.new) for f in change.fields] == [
        ("pn", "FS-W26", "FS-W28")
    ]


# ---- R-V645R-04: a file that holds no harness is refused --------------------------------------
@pytest.mark.parametrize(
    ("name", "why"),
    [
        ("W101.meta.yaml", "W101.meta.yaml is the sidecar of a harness"),
        ("system.blocks.yaml", "system.blocks.yaml is the block diagram of the project"),
    ],
)
def test_a_sidecar_or_the_block_diagram_is_no_harness(work: Path, name: str, why: str) -> None:
    with pytest.raises(ValueError, match=why + ": choose the .yml file of a harness"):
        load_file(work / name)


def test_other_yaml_is_no_harness_but_an_empty_harness_is(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    notes = tmp_path / "notes.yaml"
    notes.write_text("title: bench notes\nitems: [1, 2]\n", encoding="utf-8")
    with pytest.raises(ValueError, match="holds no connectors, cables or connections"):
        load_file(notes)
    empty = tmp_path / "empty.yml"
    empty.write_text("metadata:\n  title: new\nconnectors: {}\n", encoding="utf-8")
    assert load_file(empty).connectors() == []
    harness = _one_wire_bundle(tmp_path / "h", "FS-W26")
    assert main(["diff", str(harness), str(notes)]) == 2
    assert "notes.yaml holds no connectors, cables or connections" in capsys.readouterr().err


def test_compare_with_file_offers_only_yml_files() -> None:
    from hds.gui import strings as S

    assert S.COMPARE_FILTER == "WireViz harness (*.yml)"
