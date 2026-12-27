# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A rename carries through the project (roadmap R43): a block, a connector or a harness that
gets a new name in one place takes the `mates_device`, `mates_harness` and `mates_connector`
values of the other sidecars with it, after the list is shown (`hds.project_rename`, the
commands `blocks rename` and `rename-connector`)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

from hds import project_rename
from hds.adapter import load_harness
from hds.block_verify import same_name, verify
from hds.blocks import blocks_path, load_blocks
from hds.cli import main
from hds.connection_list import load_views
from hds.inline import inline_pairs
from hds.meta import load_meta
from hds.project_rename import (
    ProjectRenameError,
    follow,
    plan_connector,
    plan_device,
    plan_harness,
)

FIX = Path(__file__).parent / "fixtures" / "inline"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """The inline project (W010 OBC half, W011 Payload half) with comments in a sidecar."""
    folder = tmp_path / "project"
    shutil.copytree(FIX, folder)
    side = folder / "W011.meta.yaml"
    side.write_text(
        "# the Payload half (EXAMPLE)\n" + side.read_text(encoding="utf-8"), encoding="utf-8"
    )
    return folder


def _findings(folder: Path) -> list[str]:
    views = load_views(folder)
    diagram = load_blocks(blocks_path(folder))
    return [f.code for f in verify(diagram, views).findings]


def _inline_findings(folder: Path) -> list[str]:
    return [f.code for f in inline_pairs(load_views(folder), []).findings]


# ---- a block ----------------------------------------------------------------------------------
def test_a_block_renamed_only_in_the_diagram_leaves_the_harnesses_behind(project: Path) -> None:
    """The gap of R43: the diagram rename alone makes the built harnesses `not-in-diagram`."""
    assert "not-in-diagram" not in _findings(project)
    assert main(["blocks", "rename", "OBC", "OBC-A", str(project), "--only-here"]) == 0
    assert "not-in-diagram" in _findings(project)


def test_a_block_rename_carries_through_the_sidecars(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = (project / "W011.meta.yaml").read_text(encoding="utf-8")
    assert main(["blocks", "rename", "OBC", "OBC-A", str(project)]) == 0
    out = capsys.readouterr().out
    assert "system.blocks.yaml: block OBC -> OBC-A" in out
    assert "W010.meta.yaml: J2 mates_device OBC -> OBC-A" in out
    assert load_meta(project / "W010.meta.yaml").connectors["J2"].mates_device == "OBC-A"
    assert load_blocks(blocks_path(project)).block("OBC-A") is not None
    assert "not-in-diagram" not in _findings(project)
    # a sidecar that does not name the block is not written
    assert (project / "W011.meta.yaml").read_text(encoding="utf-8") == before
    assert not (project / "W011.meta.yaml.bak").exists()
    assert (project / "W010.meta.yaml.bak").is_file()


def test_the_dry_run_writes_nothing(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    files = {p.name: p.read_bytes() for p in project.iterdir()}
    assert main(["blocks", "rename", "OBC", "OBC-A", str(project), "--dry-run"]) == 0
    assert "dry run: nothing written" in capsys.readouterr().out
    assert {p.name: p.read_bytes() for p in project.iterdir()} == files


def test_the_plan_lists_every_value_before_anything_changes(project: Path) -> None:
    files = {p.name: p.read_bytes() for p in project.iterdir()}
    plan = plan_device(project, "OBC", "OBC-A")
    assert plan.lines == ["W010.meta.yaml: J2 mates_device OBC -> OBC-A"]
    assert plan.files == ["W010.meta.yaml"]
    assert {p.name: p.read_bytes() for p in project.iterdir()} == files  # planning reads only
    assert plan_device(project, "OBC", "OBC").empty
    assert plan_device(project, "Nobody", "X").empty


def test_only_the_values_change_and_comments_stay(project: Path) -> None:
    side = project / "W010.meta.yaml"
    side.write_text(
        "# OBC half (EXAMPLE)\nharness: {kind: FM, implements: [IF-1]}\nconnectors:\n"
        "  J2: {mates_device: OBC, mates_connector: J2, interface: RS422 data}  # box J2\n"
        "  P5:\n    mates_harness: W011   # the panel break\n    mates_connector: J5\n",
        encoding="utf-8",
    )
    project_rename.apply(plan_device(project, "OBC", "On-board computer #2"))
    text = side.read_text(encoding="utf-8")
    assert text == (
        "# OBC half (EXAMPLE)\nharness: {kind: FM, implements: [IF-1]}\nconnectors:\n"
        '  J2: {mates_device: "On-board computer #2", mates_connector: J2, interface: RS422 '
        "data}  # box J2\n"
        "  P5:\n    mates_harness: W011   # the panel break\n    mates_connector: J5\n"
    )
    assert load_meta(side).connectors["J2"].mates_device == "On-board computer #2"


def test_a_sidecar_that_cannot_be_read_is_listed_and_left_alone(project: Path) -> None:
    bad = project / "W099.meta.yaml"
    bad.write_text("connectors: {J1: [unclosed\n", encoding="utf-8")
    plan = plan_device(project, "OBC", "OBC-A")
    assert plan.lines[-1] == "W099.meta.yaml: not valid YAML (not read, left as it is)"
    project_rename.apply(plan)
    assert bad.read_text(encoding="utf-8") == "connectors: {J1: [unclosed\n"


def test_a_block_rename_that_the_diagram_refuses_writes_nothing(project: Path) -> None:
    files = {p.name: p.read_bytes() for p in project.iterdir()}
    assert main(["blocks", "rename", "OBC", "Payload", str(project)]) != 0
    assert main(["blocks", "rename", "Nobody", "X", str(project)]) != 0
    assert {p.name: p.read_bytes() for p in project.iterdir()} == files


# ---- a connector ------------------------------------------------------------------------------
def test_a_connector_renamed_only_here_breaks_the_inline_pair(project: Path) -> None:
    assert _inline_findings(project) == []
    w010 = str(project / "W010.yml")
    assert main(["rename-connector", w010, "P5", "P6", "--only-here"]) == 0
    assert "inline-pair" in _inline_findings(project)


def test_a_connector_rename_carries_through_the_partner(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["rename-connector", str(project / "W010.yml"), "P5", "P6"]) == 0
    out = capsys.readouterr().out
    assert "W010.yml: connector P5 -> P6" in out
    assert "W011.meta.yaml: J5 mates_connector P5 -> P6" in out
    assert load_meta(project / "W011.meta.yaml").connectors["J5"].mates_connector == "P6"
    assert "P6" in load_harness(project / "W010.yml").harness.connectors
    assert _inline_findings(project) == []
    # the comment of the partner sidecar stays
    assert (project / "W011.meta.yaml").read_text(encoding="utf-8").startswith("# the Payload")


def test_a_connector_that_no_partner_names_changes_only_its_harness(project: Path) -> None:
    plan = plan_connector(project, "W010", "J2", "J9")
    assert plan.empty and plan.lines == []
    # a connector of another harness with the same name is not touched
    assert plan_connector(project, "W012", "P5", "P6").empty


def test_rename_connector_refuses_an_unknown_connector(project: Path) -> None:
    assert main(["rename-connector", str(project / "W010.yml"), "X1", "X2"]) == 2


# ---- a harness --------------------------------------------------------------------------------
def test_a_harness_saved_under_a_new_name_takes_its_partners_with_it(project: Path) -> None:
    (project / "W010.yml").rename(project / "W020.yml")
    (project / "W010.meta.yaml").rename(project / "W020.meta.yaml")
    assert "inline-pair" in _inline_findings(project)
    plan = plan_harness(project, "W010", "W020")
    assert plan.lines == ["W011.meta.yaml: J5 mates_harness W010 -> W020"]
    project_rename.apply(plan)
    assert _inline_findings(project) == []


def test_a_harness_rename_carries_its_connector_renames_too(project: Path) -> None:
    plan = plan_harness(project, "W010", "W020", {"P5": "P6", "J2": "J3"})
    assert plan.lines == [
        "W011.meta.yaml: J5 mates_harness W010 -> W020",
        "W011.meta.yaml: J5 mates_connector P5 -> P6",
    ]
    project_rename.apply(plan)
    j5 = yaml.safe_load((project / "W011.meta.yaml").read_text(encoding="utf-8"))["connectors"]
    assert j5["J5"] == {"mates_harness": "W020", "mates_connector": "P6"}


def test_the_sidecar_of_the_renamed_harness_itself_is_left_out(project: Path) -> None:
    side = project / "W010.meta.yaml"
    side.write_text(side.read_text(encoding="utf-8") + "  P7: {mates_harness: W010}\n")
    assert plan_harness(project, "W010", "W020").files == ["W011.meta.yaml"]


def test_a_harness_name_with_a_path_is_refused(project: Path) -> None:
    with pytest.raises(ProjectRenameError, match="not a path"):
        plan_harness(project, "W010", "sub/W020")
    with pytest.raises(ProjectRenameError, match="without .yml"):
        plan_harness(project, "W010", "W020.yml")


# ---- undo and chains --------------------------------------------------------------------------
def test_undo_writes_back_only_what_was_not_changed_since(project: Path) -> None:
    w010 = (project / "W010.meta.yaml").read_text(encoding="utf-8")
    plan = plan_device(project, "OBC", "OBC-A")
    project_rename.apply(plan)
    back, left = project_rename.undo(plan)
    assert back == [project / "W010.meta.yaml"] and left == []
    assert (project / "W010.meta.yaml").read_text(encoding="utf-8") == w010
    project_rename.apply(plan)
    (project / "W010.meta.yaml").write_text("harness: {kind: EM}\n", encoding="utf-8")
    back, left = project_rename.undo(plan)
    assert back == [] and left == [project / "W010.meta.yaml"]
    assert (project / "W010.meta.yaml").read_text(encoding="utf-8") == "harness: {kind: EM}\n"


def test_follow_keeps_a_chain_of_renames_as_one() -> None:
    assert follow({}, "J1", "J2") == {"J1": "J2"}
    assert follow({"J1": "J2"}, "J2", "J3") == {"J1": "J3"}
    assert follow({"J1": "J2"}, "J2", "J1") == {}
    assert follow({"J1": "J2"}, "P1", "P2") == {"J1": "J2", "P1": "P2"}


def test_redo_writes_again_only_where_the_text_of_before_is(project: Path) -> None:
    plan = plan_device(project, "OBC", "OBC-A")
    project_rename.apply(plan)
    project_rename.undo(plan)
    done, left = project_rename.redo(plan)
    assert done == [project / "W010.meta.yaml"] and left == []
    assert load_meta(project / "W010.meta.yaml").connectors["J2"].mates_device == "OBC-A"
    # a second redo finds the value of after already there: nothing to write, nothing left
    assert project_rename.redo(plan) == ([], [])
    assert load_meta(project / "W010.meta.yaml").connectors["J2"].mates_device == "OBC-A"


# ---- HF2-08, HF2-10, HF2-22 -------------------------------------------------------------------
def test_a_port_rename_plans_mates_connector_and_library_of_its_blocks(tmp_path: Path) -> None:
    (tmp_path / "W1.meta.yaml").write_text(
        "connectors:\n"
        "  P1: {mates_device: PCDU, mates_connector: J2, library: 'PCDU:J2'}\n"
        "  P2: {mates_device: OBC, mates_connector: J2, library: 'OBC:J2'}\n"
        "  P3: {mates_device: PCDU-R, mates_connector: J2}\n",
        encoding="utf-8",
    )
    plan = project_rename.plan_port(tmp_path, ["PCDU", "PCDU-R"], "PCDU", "J2", "J2A")
    assert plan.lines == [
        "W1.meta.yaml: P1 mates_connector J2 -> J2A",
        "W1.meta.yaml: P1 library PCDU:J2 -> PCDU:J2A",
        "W1.meta.yaml: P3 mates_connector J2 -> J2A",
    ]
    project_rename.apply(plan)
    meta = load_meta(tmp_path / "W1.meta.yaml").connectors
    assert (meta["P1"].mates_connector, meta["P1"].library) == ("J2A", "PCDU:J2A")
    assert (meta["P2"].mates_connector, meta["P2"].library) == ("J2", "OBC:J2")
    assert project_rename.plan_port(tmp_path, ["PCDU"], "PCDU", "J2", "J2").empty


def test_a_link_rename_plans_the_interface_of_the_tied_harnesses_at_its_ends(
    tmp_path: Path,
) -> None:
    text = (
        "connectors:\n"
        "  A: {mates_device: OBC, interface: CAN_bus}\n"
        "  B: {mates_device: ADCS, interface: CAN bus}\n"
        "  C: {mates_device: PCDU, interface: Power}\n"
    )
    (tmp_path / "W1.meta.yaml").write_text(text, encoding="utf-8")
    (tmp_path / "W2.meta.yaml").write_text(text, encoding="utf-8")
    plan = project_rename.plan_interface(
        tmp_path, ["W1"], "CAN bus", "CAN nominal", ["OBC", "PCDU"], same_name
    )
    assert plan.lines == ["W1.meta.yaml: A interface CAN_bus -> CAN nominal"]
    assert project_rename.plan_interface(tmp_path, ["W1"], "CAN bus", "", None, same_name).empty
    assert (
        len(
            project_rename.plan_interface(tmp_path, ["W1"], "CAN bus", "X", None, same_name).changes
        )
        == 2
    )


def test_undo_goes_back_value_by_value_after_an_edit_elsewhere(project: Path) -> None:
    plan = plan_device(project, "OBC", "OBC-A")
    project_rename.apply(plan)
    path = project / "W010.meta.yaml"
    path.write_text("# a comment of a later save\n" + path.read_text(encoding="utf-8"), "utf-8")
    back, left = project_rename.undo(plan)
    assert back == [path] and left == []
    assert load_meta(path).connectors["J2"].mates_device == "OBC"
    assert path.read_text(encoding="utf-8").startswith("# a comment of a later save\n")


def test_a_connector_rename_parses_only_the_sidecars_that_can_name_the_harness(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-80: the plan of a connector rename (each Enter in the Name field of the Inspector)
    parses only the sidecars whose text can hold the name of the harness: the others cannot
    have its `mates_harness` (LAG2-03: every sidecar of the folder was parsed). A sidecar with
    a backslash (an escape could spell the name) is still parsed. The plan is the same."""
    for n in (12, 13, 14):  # sidecars of other harnesses that do not name W010
        (project / f"W0{n}.meta.yaml").write_text(
            f"connectors:\n  J1: {{mates_harness: W011, mates_connector: J{n}}}\n",
            encoding="utf-8",
        )
    full = plan_connector(project, "W010", "P5", "P6")
    parsed: list[str] = []
    real = project_rename.mates_nodes

    def counted(text: str) -> object:
        parsed.append(text)
        return real(text)

    monkeypatch.setattr(project_rename, "mates_nodes", counted)
    plan = plan_connector(project, "W010", "P5", "P6")
    assert plan.lines == full.lines == ["W011.meta.yaml: J5 mates_connector P5 -> P6"]
    assert plan.writes == full.writes
    assert len(parsed) == 1 and "mates_harness: W010" in parsed[0]  # the sidecar of W011 alone
    escaped = project / "W099.meta.yaml"
    escaped.write_text('connectors:\n  J1:\n    mates_harness: "W\\x30\\x310"\n', encoding="utf-8")
    parsed.clear()
    plan_connector(project, "W010", "P5", "P6")
    assert len(parsed) == 2  # the sidecar with an escape too
