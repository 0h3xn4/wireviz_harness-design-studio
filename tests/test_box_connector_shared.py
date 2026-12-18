# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A box connector taken twice (roadmap R85): two harnesses of one kind whose sidecars name the
same box connector (`mates_device` and `mates_connector`) give the warning
`box-connector-shared` in the rule report of each of them (so in the Workbench Check of a
harness, `drc FILE` and the warnings column of `drc --project`), in `blocks verify` and in the
System tab Check. A box connector takes one plug: only one of them can be mated.

Only harnesses of the same kind count, and only kinds that are models (an FM and an EM harness
on PCDU J3 are for two units; a test harness of a kind that is no model, such as TVAC, replaces
the flight harness on the bench). A box connector of a block without models (EGSE, GSE,
facility) is not counted. No pin, wire or value is judged.

The devices and connectors are EXAMPLE data (tests/fixtures/project), not a real design."""

from __future__ import annotations

import json
import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from hds.adapter import load_harness
from hds.block_verify import verify
from hds.blocks import FILE_NAME, load_blocks
from hds.cli import main
from hds.connection_list import load_views
from hds.drc import RULES, run_drc
from hds.project_status import read_status

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "tests" / "fixtures" / "project"
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
CODE = "box-connector-shared"

PLAN = """\
format: 1
title: Box connectors (EXAMPLE)
blocks:
  OBC: {type: flight, models: [FM, EM]}
  PCDU: {type: flight, models: [FM, EM]}
  Payload: {type: flight, models: [FM]}
  EGSE: {type: egse}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}
- {id: IF-2, from: OBC, to: PCDU, name: CAN bus, type: data}
- {id: IF-3, from: OBC, to: Payload, name: RS422 data, type: data}
- {id: IF-4, from: Payload, to: PCDU, name: 28V power, type: power}
- {id: IF-5, from: EGSE, to: OBC, name: Test UART, type: data}
"""


def _head(folder: Path, name: str, head: str) -> None:
    meta = folder / f"{name}.meta.yaml"
    meta.write_text(head + "\n" + meta.read_text(encoding="utf-8"), "utf-8")


def _edit(folder: Path, name: str, old: str, new: str) -> None:
    path = folder / name
    text = path.read_text(encoding="utf-8")
    assert old in text, f"{old!r} is not in {name}"
    path.write_text(text.replace(old, new), "utf-8")


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """W001 (FM) mates PCDU J3 with X6; W003 (FM) mates PCDU J3 too, with X9 (was J2)."""
    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    _head(folder, "W001", "harness: {kind: FM}")
    _head(folder, "W002", "harness: {kind: EM}")
    _head(folder, "W003", "harness: {kind: FM}")
    _head(folder, "W004", "harness: {kind: EM}")
    _edit(
        folder,
        "W003.meta.yaml",
        "mates_device: PCDU, mates_connector: J2",
        "mates_device: PCDU, mates_connector: J3",
    )
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    return folder


def _shared(folder: Path) -> list[tuple[str, str]]:
    d = load_blocks(folder / FILE_NAME)
    result = verify(d, load_views(folder))
    return [(f.target, f.message) for f in result.findings if f.code == CODE]


def _hits(path: Path) -> list[tuple[str, str, str]]:
    report = run_drc(load_harness(path))
    return [(f.severity, f.target, f.message) for f in report.findings if f.rule_id == CODE]


MESSAGE = (
    "PCDU J3 takes W001 and W003, both FM: a box connector takes one plug, so only one of them "
    "can be mated."
)


# ---- blocks verify and the System tab Check -----------------------------------------------------
def test_verify_warns_when_two_harnesses_of_one_kind_take_one_box_connector(project: Path) -> None:
    assert _shared(project) == [("PCDU J3", MESSAGE)]
    d = load_blocks(project / FILE_NAME)
    result = verify(d, load_views(project))
    f = next(f for f in result.findings if f.code == CODE)
    assert f.severity == "warning"
    assert not [e for e in result.errors if e.code == CODE]


def test_three_harnesses_are_named_together(project: Path) -> None:
    _edit(project, "W002.meta.yaml", "harness: {kind: EM}", "harness: {kind: FM}")
    _edit(
        project,
        "W002.meta.yaml",
        "mates_device: OBC, mates_connector: J6",
        "mates_device: PCDU, mates_connector: J3",
    )
    assert _shared(project) == [
        (
            "PCDU J3",
            "PCDU J3 takes W001, W002 and W003, all FM: a box connector takes one plug, so only "
            "one of them can be mated.",
        )
    ]


def test_harnesses_of_two_kinds_are_two_units(project: Path) -> None:
    _edit(project, "W003.meta.yaml", "harness: {kind: FM}", "harness: {kind: EM}")
    assert _shared(project) == []
    assert _hits(project / "W003.yml") == []


def test_a_kind_that_is_no_model_never_counts(project: Path) -> None:
    """A test harness (TVAC) replaces the flight harness on the bench: not counted, also when
    two TVAC harnesses name the same box connector."""
    _edit(project, "W001.meta.yaml", "harness: {kind: FM}", "harness: {kind: TVAC}")
    _edit(project, "W003.meta.yaml", "harness: {kind: FM}", "harness: {kind: TVAC}")
    assert _shared(project) == []
    report = run_drc(load_harness(project / "W003.yml"))
    assert not [f for f in report.findings if f.rule_id == CODE]
    assert not [n for n in report.not_checked if n.rule_id == CODE]  # passes: nothing missing


def test_a_box_connector_of_a_block_without_models_is_not_counted(project: Path) -> None:
    """W002 (now FM) mates the EGSE P1 that W004 (now FM) mates too: an EGSE connector."""
    _edit(project, "W002.meta.yaml", "harness: {kind: EM}", "harness: {kind: FM}")
    _edit(project, "W004.meta.yaml", "harness: {kind: EM}", "harness: {kind: FM}")
    _edit(
        project,
        "W002.meta.yaml",
        "mates_device: OBC, mates_connector: J6",
        "mates_device: EGSE, mates_connector: P1",
    )
    assert _shared(project) == [("PCDU J3", MESSAGE)]  # only the flight box connector
    assert _hits(project / "W002.yml") == []


def test_a_stale_sidecar_entry_without_its_connector_does_not_count(project: Path) -> None:
    """The sidecar of W004 keeps an entry X99 for a connector that its .yml no longer has: W004
    cannot be read (its own check says so), and the rule of W001 does not count X99."""
    _edit(
        project,
        "W003.meta.yaml",
        "mates_device: PCDU, mates_connector: J3",
        "mates_device: PCDU, mates_connector: J2",
    )
    _edit(project, "W004.meta.yaml", "harness: {kind: EM}", "harness: {kind: FM}")
    meta = project / "W004.meta.yaml"
    meta.write_text(
        meta.read_text(encoding="utf-8").replace(
            "connectors:\n", "connectors:\n  X99: {mates_device: PCDU, mates_connector: J3}\n", 1
        ),
        "utf-8",
    )
    assert _hits(project / "W001.yml") == []


# ---- the rule report of each harness (Workbench Check, drc FILE) --------------------------------
def test_the_rule_report_of_each_harness_names_the_other(project: Path) -> None:
    assert _hits(project / "W003.yml") == [
        (
            "warning",
            "X9",
            "PCDU J3 takes X9 of this harness and W001 X6, both FM: a box connector takes one "
            "plug, so only one of them can be mated.",
        )
    ]
    assert _hits(project / "W001.yml") == [
        (
            "warning",
            "X6",
            "PCDU J3 takes X6 of this harness and W003 X9, both FM: a box connector takes one "
            "plug, so only one of them can be mated.",
        )
    ]
    rule = next(r for r in RULES if r.id == CODE)
    assert rule.severity == "warning" and rule.requirements == ()


def test_a_waiver_accepts_it(project: Path) -> None:
    meta = project / "W003.meta.yaml"
    meta.write_text(
        meta.read_text(encoding="utf-8")
        + f"waivers:\n  - {{rule_id: {CODE}, target: X9, reason: 'spare, one at a time'}}\n",
        "utf-8",
    )
    report = run_drc(load_harness(project / "W003.yml"))
    assert not [f for f in report.findings if f.rule_id == CODE and not f.waived]


def test_not_checked_without_kind_or_box_connector_or_folder(project: Path, tmp_path: Path) -> None:
    _edit(project, "W003.meta.yaml", "harness: {kind: FM}\n", "")
    report = run_drc(load_harness(project / "W003.yml"))
    assert [n.reason for n in report.not_checked if n.rule_id == CODE][0].startswith(
        "The harness has no kind"
    )
    # W002 FM: its connector X3 names OBC J6, which no other FM harness takes: passes
    _edit(project, "W002.meta.yaml", "harness: {kind: EM}", "harness: {kind: FM}")
    report = run_drc(load_harness(project / "W002.yml"))
    assert not [n for n in report.not_checked if n.rule_id == CODE]
    assert _hits(project / "W002.yml") == []


def test_unsaved_edits_of_the_open_harness_count(project: Path) -> None:
    """The open harness is read from its view (the Workbench edits), the others from their files."""
    _edit(
        project,
        "W003.meta.yaml",
        "mates_device: PCDU, mates_connector: J3",
        "mates_device: PCDU, mates_connector: J2",
    )
    view = load_harness(project / "W003.yml")
    assert not [f for f in run_drc(view).findings if f.rule_id == CODE]
    x9 = view.meta.connectors["X9"]
    view.meta.connectors["X9"] = replace(x9, mates_connector="J3")  # as the Inspector sets it
    assert [f.target for f in run_drc(view).findings if f.rule_id == CODE] == ["X9"]


# ---- drc --project and blocks verify on the command line ----------------------------------------
def test_drc_project_counts_it_with_the_other_warnings(project: Path) -> None:
    def warnings() -> dict[str, int | None]:
        return {r.file: r.warnings for r in read_status(project).rows}

    shared = warnings()
    _edit(
        project,
        "W003.meta.yaml",
        "mates_device: PCDU, mates_connector: J3",
        "mates_device: PCDU, mates_connector: J2",
    )
    apart = warnings()
    assert shared["W001.yml"] == apart["W001.yml"] + 1  # type: ignore[operator]
    assert shared["W003.yml"] == apart["W003.yml"] + 1  # type: ignore[operator]
    assert shared["W002.yml"] == apart["W002.yml"]


def test_blocks_verify_lists_it_in_text_and_json(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["blocks", "verify", str(project)]) == 0
    out = capsys.readouterr().out
    assert f"WARNING {CODE} PCDU J3: {MESSAGE}" in out
    assert main(["blocks", "verify", str(project), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert {"severity": "warning", "code": CODE, "target": "PCDU J3", "message": MESSAGE} in data[
        "findings"
    ]


def test_the_flatsat_example_stays_clean() -> None:
    d = load_blocks(FLATSAT / FILE_NAME)
    views = load_views(FLATSAT)
    assert not [f for f in verify(d, views).findings if f.code == CODE]
    for name, view in views:
        assert not [f for f in run_drc(view).findings if f.rule_id == CODE], name
