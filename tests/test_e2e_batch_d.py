# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Fix batch D of the end-to-end test of 6.43.1 (renames, types and team standards):

- E2E-H-08: a renamed pin termination takes its reference in `config/workmanship.json` along.
- E2E-H-09: applying a team standard names the names of `types.json` that the project still
  uses and that the standard's file does not have.
- E2E-S-05: a block rename says that the ICD check records of its connectors go stale.
- E2E-S-07 and E2E-S-11 are tested in `test_signal_rename.py` and `test_block_verify.py`."""

from __future__ import annotations

import io
import json
import shutil
from contextlib import redirect_stdout
from pathlib import Path

import pytest

from hds import project_rename
from hds import standards as st
from hds import types_edit as te
from hds.adapter import load_harness
from hds.cli import main
from hds.workmanship import processes, reference, workmanship

FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def fs(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    return folder


def run(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with redirect_stdout(out):
        code = main(list(argv))
    return code, out.getvalue()


# ---- E2E-H-08 ----------------------------------------------------------------------------------
def test_a_renamed_termination_takes_its_workmanship_reference_along(fs: Path) -> None:
    config = fs / "config"
    before = json.loads((config / "workmanship.json").read_text(encoding="utf-8"))
    plan = te.plan_rename(fs, config, "terminations", "crimp", "crimp_tool")
    assert "config/workmanship.json: reference of crimp -> crimp_tool" in plan.lines
    te.apply(plan)
    after = json.loads((config / "workmanship.json").read_text(encoding="utf-8"))
    assert "crimp" not in after["references"]
    assert after["references"]["crimp_tool"] == before["references"]["crimp"]
    # the key keeps its place, and its source follows it
    assert list(after["references"]).index("crimp_tool") == list(before["references"]).index(
        "crimp"
    )
    assert after["_sources"]["references.crimp_tool"] == before["_sources"]["references.crimp"]
    assert "references.crimp" not in after["_sources"]
    assert (config / "workmanship.json.bak").is_file()
    # the Workmanship sheet finds the reference under the new name (it showed "to fill in")
    view = load_harness(fs / "W101.yml", config_dir=config)
    refs = workmanship(view.config)
    assert refs is not None
    names = [p for p, _item in processes(view, refs.references)]
    assert "crimp_tool" in names
    assert reference(refs.references, "crimp_tool") == before["references"]["crimp"]


def test_a_termination_merged_into_another_keeps_the_reference_of_the_other(fs: Path) -> None:
    config = fs / "config"
    plan = te.plan_rename(fs, config, "terminations", "crimp", "solder")
    line = next(x for x in plan.lines if x.startswith("config/workmanship.json"))
    assert line.startswith("config/workmanship.json: reference of crimp dropped, solder keeps")
    text, what = te.rereference_text(
        (config / "workmanship.json").read_text(encoding="utf-8"), "crimp", "solder"
    )
    assert text is not None and what in line
    data = json.loads(text)
    assert "crimp" not in data["references"] and "references.crimp" not in data["_sources"]
    assert data["references"]["solder"].startswith("NASA-STD-8739.4A with Change 2, 13.3")


def test_the_reference_of_a_kind_folder_follows_too_and_a_broken_file_is_named(fs: Path) -> None:
    config = fs / "config"
    kind = config / "kinds" / "Bench"
    kind.mkdir(parents=True, exist_ok=True)
    (kind / "workmanship.json").write_text(
        json.dumps({"placeholder": False, "references": {"crimp": "WI-01"}}), encoding="utf-8"
    )
    plan = te.plan_rename(fs, config, "terminations", "crimp", "crimp_tool")
    assert "config/kinds/Bench/workmanship.json: reference of crimp -> crimp_tool" in plan.lines
    (kind / "workmanship.json").write_text("{", encoding="utf-8")
    plan = te.plan_rename(fs, config, "terminations", "crimp", "crimp_tool")
    assert (
        "config/kinds/Bench/workmanship.json: not read, left as it is (change the reference of "
        "crimp there by hand)"
    ) in plan.lines
    assert kind / "workmanship.json" not in plan.writes


def test_the_command_lists_the_workmanship_file_in_a_dry_run(fs: Path) -> None:
    code, out = run("types", "rename", "terminations", "crimp", "crimp_tool", str(fs), "--dry-run")
    assert code == 0, out
    assert "config/workmanship.json: reference of crimp -> crimp_tool" in out


# ---- E2E-H-09 ----------------------------------------------------------------------------------
def _standard_without_the_project_names(fs: Path, tmp_path: Path) -> Path:
    """A standard saved from the flatsat config whose types.json has none of the own names of
    the flatsat (Bench, Flatsat, ferrule, IDC ...)."""
    team = tmp_path / "team-config"
    shutil.copytree(fs / "config", team)
    shutil.rmtree(team / "kinds")  # its kind folders name kinds that the file no longer has
    (team / "types.json").write_text("{}\n", encoding="utf-8")
    standards = tmp_path / "standards"
    st.apply(st.save_plan(team, standards, "ACME"))
    return standards


def test_a_standard_names_the_names_still_used_before_and_at_the_replace(
    fs: Path, tmp_path: Path
) -> None:
    standards = _standard_without_the_project_names(fs, tmp_path)
    config = fs / "config"
    plan = st.apply_plan(standards, "ACME", config)
    assert "types.json" in plan.kept
    dropped = [x for x in plan.lines if "the standard's file has no" in x]
    assert (
        "types.json: the standard's file has no harness kind Bench (7 sidecars), still used; "
        "replacing the file makes them unknown to Check (rename them first in Design > Types)"
    ) in dropped
    assert (
        "types.json: the standard's file has no termination ferrule (5 pins in 2 sidecars), IDC "
        "(9 pins in 1 sidecar), still used; replacing"
    ) in " ".join(dropped)
    blocks = next(x for x in dropped if " block type " in x)
    assert blocks.count(" (1 block)") == 6 and " and 3 more, still used" in blocks
    plan = st.apply_plan(standards, "ACME", config, replace=True)
    assert config / "types.json" in plan.writes
    assert (
        "types.json: the standard's file has no harness kind Bench (7 sidecars), still used; now "
        "unknown to Check (rename them in Design > Types, or put the entries back)"
    ) in plan.lines


def test_a_standard_that_knows_every_name_says_nothing_more(fs: Path, tmp_path: Path) -> None:
    team = tmp_path / "team-config"
    shutil.copytree(fs / "config", team)
    types = json.loads((team / "types.json").read_text(encoding="utf-8"))
    types["terminations"]["extra"] = {"name": "an extra termination"}
    (team / "types.json").write_text(json.dumps(types), encoding="utf-8")
    standards = tmp_path / "standards"
    st.apply(st.save_plan(team, standards, "ACME"))
    plan = st.apply_plan(standards, "ACME", fs / "config", replace=True)
    assert fs / "config" / "types.json" in plan.writes
    assert not [x for x in plan.lines if "the standard's file has no" in x]


def test_dropped_names_counts_where_each_name_is_used(fs: Path) -> None:
    before = te.load_types(fs / "config")
    gone = te.dropped_names(fs, before, te.load_types(None))
    found = {(what, name): where for what, name, where in gone}
    assert found[("harness kind", "Bench")] == "7 sidecars"
    assert found[("termination", "IDC")] == "9 pins in 1 sidecar"
    assert found[("interface type", "can")] == "2 interfaces"
    # a shipped name stays known: the shipped termination crimp, the shipped model Flatsat
    assert ("termination", "crimp") not in found and ("harness kind", "Flatsat") not in found


# ---- E2E-S-05 ----------------------------------------------------------------------------------
def test_a_block_rename_says_the_check_records_of_its_connectors_go_stale(fs: Path) -> None:
    plan = project_rename.plan_device(fs, "OBC", "OBC-A")
    (note,) = plan.notes
    assert note.startswith("Note: 6 connectors have an ICD check record (checked_by) that goes ")
    assert "(W101 OBC_J1, W104 OBC_J2, W105 OBC_J3, W107 OBC_J4, W205 OBC_J5, W206 OBC_DBG)" in (
        note
    )
    assert note.endswith("(connector-check-stale).")
    assert plan.lines[-1] == note  # the Workbench question and the command show it last
    code, out = run("blocks", "rename", "OBC", "OBC-A", str(fs), "--dry-run")
    assert code == 0 and note in out


def test_a_block_whose_connectors_have_no_check_record_gets_no_note(fs: Path) -> None:
    plan = project_rename.plan_device(fs, "RW1", "RW 1")
    assert plan.notes == [
        "Note: 2 connectors have an ICD check record (checked_by) that goes stale with the new "
        "name (W102 RW1_J1, W106 RW1_J2): check them against the ICD again before a release "
        "(connector-check-stale)."
    ]
    for path in fs.glob("*.meta.yaml"):  # no check record anywhere: nothing goes stale
        lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
        path.write_text("".join(x for x in lines if "checked_" not in x), encoding="utf-8")
    plan = project_rename.plan_device(fs, "RW1", "RW 1")
    assert plan.changes and plan.notes == []
