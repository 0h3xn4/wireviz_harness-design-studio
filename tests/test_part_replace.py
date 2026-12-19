# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Roadmap R99: replace a generic part number by the actual part in every harness of a project.
The change list comes first and writes nothing; then each harness is written once with its
`.bak`, a file that cannot be written is not touched and is named. `parts replace OLD NEW
--project DIR [--manufacturer M] [--pn P] [--dry-run]` does it on the command line. The rule
`part-generic` names a generic part in use (a warning); it blocks a release only when the team
lists it in `plan.json` `release_blockers`. Every part here is EXAMPLE data."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from hds import part_replace
from hds.adapter import load_harness
from hds.cli import main
from hds.config import ConfigError, load_config, plan_edits, release_blockers
from hds.drc import run_drc
from hds.drc.parts import import_parts
from hds.drc.release import release_check
from hds.drc.review_rules import REVIEW_RULES
from hds.part_replace import ReplaceError, Replacement, plan_replace, write_replace
from hds.yaml_writer import HarnessDoc

PARTS_CSV = (
    "Part,Category,Manufacturer,Part number,Description,Generic\n"
    "GEN-MD09-F,connector,,,Micro-D 9 socket generic (EXAMPLE),yes\n"
    "GEN-W24,wire,,,Wire AWG24 generic (EXAMPLE),yes\n"
    "EX-MD09-F,connector,EXAMPLE Co,EX-MD9S-01,Micro-D 9 socket (EXAMPLE),no\n"
)


def _harness(folder: Path, name: str, j1: str, j2: str, meta: str = "") -> Path:
    text = (
        "connectors:\n"
        f"  J1:\n    type: Micro-D 9\n    {j1}\n    pins: [1, 2]\n"
        f"  J2:\n    type: Micro-D 9\n    {j2}\n    pins: [1, 2]\n"
        "cables:\n  W1:\n    wirecount: 2\n    length: 1\n"
        "connections:\n  - - J1: [1, 2]\n    - W1: [1, 2]\n    - J2: [1, 2]\n"
    )
    path = folder / f"{name}.yml"
    path.write_text(text, encoding="utf-8")
    if meta:
        path.with_name(f"{name}.meta.yaml").write_text(meta, encoding="utf-8")
    return path


def project(tmp_path: Path) -> Path:
    """A: J1 and J2 generic by pn; B: J1 generic by its sidecar part ID, J2 an actual mpn, the
    wires of W1 generic by their sidecar part ID; C uses no generic part."""
    folder = tmp_path / "proj"
    (folder / "config").mkdir(parents=True)
    src = tmp_path / "parts.csv"
    src.write_text(PARTS_CSV, encoding="utf-8")
    assert import_parts(src, folder / "config").ok
    _harness(folder, "A", "pn: GEN-MD09-F", "pn: GEN-MD09-F")
    _harness(
        folder,
        "B",
        "subtype: female",
        "mpn: EX-OTHER-9",
        "connectors:\n  J1:\n    part_id: GEN-MD09-F\n"
        "wires:\n  W1:\n    '1':\n      part_id: GEN-W24\n    '2':\n      part_id: GEN-W24\n",
    )
    _harness(folder, "C", "mpn: EX-OTHER-9", "mpn: EX-OTHER-9")
    return folder


def _yml(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def test_a_replacement_needs_two_different_part_numbers() -> None:
    with pytest.raises(ReplaceError):
        Replacement("", "X")
    with pytest.raises(ReplaceError):
        Replacement("X", "X")


def test_the_plan_lists_the_changes_and_writes_nothing(tmp_path: Path) -> None:
    folder = project(tmp_path)
    before = {p.name: p.read_bytes() for p in folder.iterdir() if p.is_file()}
    plan = plan_replace(folder, Replacement("GEN-MD09-F", "EX-MD09-F"))
    assert [c.harness for c in plan.changes] == ["A", "B"]
    assert plan.unused == 1 and plan.problems == []
    assert plan.new_is_part == ["A", "B", "C"]
    assert "connector J1: pn GEN-MD09-F -> EX-MD09-F" in plan.changes[0].lines
    assert "connector J1: sidecar part_id GEN-MD09-F -> EX-MD09-F" in plan.changes[1].lines
    assert plan.summary() == "GEN-MD09-F -> EX-MD09-F: 3 items in 2 harness(es)"
    assert {p.name: p.read_bytes() for p in folder.iterdir() if p.is_file()} == before


def test_a_part_of_the_parts_list_writes_its_fields(tmp_path: Path) -> None:
    folder = project(tmp_path)
    result = write_replace(plan_replace(folder, Replacement("GEN-MD09-F", "EX-MD09-F")))
    assert [h for h, _ in result.written] == ["A", "B"] and result.left == []
    a = _yml(folder / "A.yml")["connectors"]
    want = {"pn": "EX-MD09-F", "manufacturer": "EXAMPLE Co", "mpn": "EX-MD9S-01"}
    assert {k: a["J1"][k] for k in want} == want == {k: a["J2"][k] for k in want}
    assert (folder / "A.yml.bak").is_file()
    view = load_harness(folder / "B.yml")
    assert view.meta.connector("J1").part_id == "EX-MD09-F"
    assert _yml(folder / "B.yml")["connectors"]["J1"]["mpn"] == "EX-MD9S-01"
    assert plan_replace(folder, Replacement("GEN-MD09-F", "EX-MD09-F")).changes == []


def test_a_typed_part_number_writes_the_mpn_and_drops_the_old_id(tmp_path: Path) -> None:
    folder = project(tmp_path)
    rep = Replacement("GEN-MD09-F", "EX-NEW-9", manufacturer="EXAMPLE Maker")
    assert plan_replace(folder, rep).new_is_part == []
    write_replace(plan_replace(folder, rep))
    j1 = _yml(folder / "A.yml")["connectors"]["J1"]
    assert j1["mpn"] == "EX-NEW-9" and j1["manufacturer"] == "EXAMPLE Maker"
    assert "pn" not in j1  # the pn named the old part
    assert load_harness(folder / "B.yml").meta.connector("J1").part_id is None


def test_wires_change_by_their_sidecar_part_id(tmp_path: Path) -> None:
    folder = project(tmp_path)
    plan = plan_replace(folder, Replacement("GEN-W24", "EX-W24-01"))
    assert [c.harness for c in plan.changes] == ["B"]
    # W1 has two wires and one WireViz mpn: the wire parts are kept, never dropped (TPL-10)
    assert plan.changes[0].lines == []
    assert [r.split(" kept:")[0] for r in plan.changes[0].refused] == [
        "wire W1:1: part_id GEN-W24",
        "wire W1:2: part_id GEN-W24",
    ]
    assert write_replace(plan).written == []


def test_a_bundle_changes_only_the_elements_that_are_the_old_part() -> None:
    doc = HarnessDoc(
        {
            "connectors": {"J1": {"pins": [1, 2]}, "J2": {"pins": [1, 2]}},
            "cables": {
                "B1": {
                    "category": "bundle",
                    "wirecount": 2,
                    "length": 1,
                    "mpn": ["GEN-W24", "EX-W26"],
                }
            },
            "connections": [[{"J1": [1, 2]}, {"B1": [1, 2]}, {"J2": [1, 2]}]],
        }
    )
    lines = part_replace.apply_replace(doc, Replacement("GEN-W24", "EX-W24-01"), {})
    assert doc.cables["B1"]["mpn"] == ["EX-W24-01", "EX-W26"]
    assert lines == ["cable B1: mpn GEN-W24, EX-W26 -> EX-W24-01, EX-W26"]


def test_a_file_that_cannot_be_written_is_not_touched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = project(tmp_path)
    locked = folder / "A.yml"
    before = locked.read_bytes()
    monkeypatch.setattr(part_replace, "can_write", lambda path, *others: path != locked)
    plan = plan_replace(folder, Replacement("GEN-MD09-F", "EX-MD09-F"))
    assert [(c.harness, c.writable) for c in plan.changes] == [("A", False), ("B", True)]
    result = write_replace(plan)
    assert [h for h, _ in result.written] == ["B"]
    assert result.left == [("A", "the file or its folder cannot be written")]
    assert locked.read_bytes() == before and not (folder / "A.yml.bak").exists()


def test_the_open_harness_is_read_from_its_document_and_can_be_skipped(tmp_path: Path) -> None:
    folder = project(tmp_path)
    doc = HarnessDoc.load(folder / "C.yml")
    doc.set_connector("J1", pn="GEN-MD09-F")  # unsaved in the editor
    plan = plan_replace(folder, Replacement("GEN-MD09-F", "EX-MD09-F"), {"C": doc})
    assert [c.harness for c in plan.changes] == ["A", "B", "C"]
    assert doc.connectors["J1"]["pn"] == "GEN-MD09-F"  # the plan changed a copy
    result = write_replace(plan, skip={"C": "open in the Workbench"})
    assert ("C", "open in the Workbench") in result.left
    assert "pn" not in _yml(folder / "C.yml")["connectors"]["J1"]


def test_the_command_lists_then_writes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    folder = project(tmp_path)
    before = (folder / "A.yml").read_bytes()
    args = ["parts", "replace", "GEN-MD09-F", "EX-MD09-F", "--project", str(folder)]
    assert main([*args, "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "connector J1: pn GEN-MD09-F -> EX-MD09-F" in out and "nothing written" in out
    assert (folder / "A.yml").read_bytes() == before
    assert main(args) == 0
    out = capsys.readouterr().out
    assert "wrote A.yml" in out and "wrote B.yml" in out
    assert _yml(folder / "A.yml")["connectors"]["J1"]["pn"] == "EX-MD09-F"


def test_the_command_refuses_a_replacement_of_itself(tmp_path: Path) -> None:
    folder = project(tmp_path)
    assert main(["parts", "replace", "X", "X", "--project", str(folder)]) == 2


def test_the_command_fails_when_a_harness_is_left(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = project(tmp_path)
    monkeypatch.setattr(part_replace, "can_write", lambda path, *others: path.stem != "A")
    assert main(["parts", "replace", "GEN-MD09-F", "EX-MD09-F", "--project", str(folder)]) == 1
    assert "A" in capsys.readouterr().err


# ---- the rule part-generic and the release blockers of the team ---------------------------------


def test_part_generic_names_each_generic_part_in_use(tmp_path: Path) -> None:
    folder = project(tmp_path)
    assert "part-generic" in [r.id for r in REVIEW_RULES]
    found = {
        name: sorted(
            f.target
            for f in run_drc(
                load_harness(folder / f"{name}.yml", config_dir=folder / "config")
            ).findings
            if f.rule_id == "part-generic"
        )
        for name in "ABC"
    }
    assert found["A"] == ["J1", "J2"]
    assert found["B"][0] == "J1" and len(found["B"]) == 2  # J1 and the wires of W1
    assert found["C"] == []
    finding = next(
        f
        for f in run_drc(load_harness(folder / "A.yml", config_dir=folder / "config")).findings
        if f.rule_id == "part-generic"
    )
    assert finding.severity == "warning"


def test_part_generic_is_not_checked_without_a_parts_list(tmp_path: Path) -> None:
    folder = project(tmp_path)
    report = run_drc(load_harness(folder / "A.yml"))
    assert "part-generic" in {n.rule_id for n in report.not_checked}


def test_a_generic_part_blocks_a_release_only_when_the_team_says_so(tmp_path: Path) -> None:
    folder = project(tmp_path)
    config = folder / "config"

    def blocking() -> list[str]:
        view = load_harness(folder / "A.yml", config_dir=config)
        return [b.rule_id for b in release_check(view, run_drc(view)).blockers]

    assert "part-generic" not in blocking()
    edits = [("plan.release_blockers", '["part-generic"]'), ("plan.placeholder", "false")]
    plan_edits(config, edits).write()
    assert release_blockers(load_config(config)) == ("part-generic",)
    assert blocking().count("part-generic") == 2


def test_release_blockers_are_rule_ids(tmp_path: Path) -> None:
    config = tmp_path / "config"
    config.mkdir()
    (config / "plan.json").write_text(
        json.dumps({"placeholder": False, "release_blockers": ["Not A Rule"]}), encoding="utf-8"
    )
    with pytest.raises(ConfigError):
        load_config(config)


# ---- R104 TPL-10: a wire part replaced by a part number that is not in parts.json --------------


def _wire_project(tmp_path: Path) -> Path:
    """D: two one-wire cables W1, W2 whose wires have the generic part by their sidecar part ID,
    a two-wire cable W3 (one cable part in WireViz) and a bundle B1, both with the generic part on
    wire 1 only. Every part here is EXAMPLE data."""
    folder = tmp_path / "wproj"
    (folder / "config").mkdir(parents=True)
    src = tmp_path / "parts.csv"
    src.write_text(PARTS_CSV, encoding="utf-8")
    assert import_parts(src, folder / "config").ok
    text = (
        "connectors:\n"
        "  J1:\n    pins: [1, 2, 3, 4, 5, 6]\n"
        "  J2:\n    pins: [1, 2, 3, 4, 5, 6]\n"
        "cables:\n"
        "  W1:\n    wirecount: 1\n"
        "  W2:\n    wirecount: 1\n"
        "  W3:\n    wirecount: 2\n"
        "  B1:\n    category: bundle\n    wirecount: 2\n"
        "connections:\n"
        "  - - J1: [1]\n    - W1: [1]\n    - J2: [1]\n"
        "  - - J1: [2]\n    - W2: [1]\n    - J2: [2]\n"
        "  - - J1: [3, 4]\n    - W3: [1, 2]\n    - J2: [3, 4]\n"
        "  - - J1: [5, 6]\n    - B1: [1, 2]\n    - J2: [5, 6]\n"
    )
    (folder / "D.yml").write_text(text, encoding="utf-8")
    side = "".join(
        f"  {c}:\n    '1':\n      part_id: GEN-W24\n" for c in ("W1", "W2", "W3", "B1")
    )
    (folder / "D.meta.yaml").write_text(f"wires:\n{side}", encoding="utf-8")
    return folder


def test_a_typed_wire_part_is_written_as_the_mpn_never_dropped(tmp_path: Path) -> None:
    """TPL-10: NEW is no part ID of parts.json. Before the fix the wires lost their part and the
    harness named NEW nowhere. Now each one-wire cable and the bundle element carry NEW as the
    mpn; the two-wire cable is left as it was, with the reason, and is not counted."""
    folder = _wire_project(tmp_path)
    plan = plan_replace(folder, Replacement("GEN-W24", "EX-W24-RD"))
    assert plan.new_is_part == []
    (change,) = plan.changes
    assert "cable W1: mpn (not given) -> EX-W24-RD" in change.lines
    assert "wire W1:1: sidecar part_id GEN-W24 -> (removed)" in change.lines
    assert "cable B1: mpn (not given) -> EX-W24-RD, (not given)" in change.lines
    assert not [ln for ln in change.lines if "W3" in ln]
    (why,) = change.refused
    assert why.startswith("wire W3:1: part_id GEN-W24 kept:") and "parts.json" in why
    assert plan.summary() == "GEN-W24 -> EX-W24-RD: 3 items in 1 harness(es); 1 item(s) left"
    write_replace(plan)
    data = _yml(folder / "D.yml")["cables"]
    assert data["W1"]["mpn"] == "EX-W24-RD" and data["W2"]["mpn"] == "EX-W24-RD"
    assert data["B1"]["mpn"] == ["EX-W24-RD", ""]
    assert "mpn" not in data["W3"]
    view = load_harness(folder / "D.yml")
    assert view.meta.wire("W1", 1).part_id is None
    assert view.meta.wire("W3", 1).part_id == "GEN-W24"  # kept, not dropped
    mpns = [_text for e in view.harness.bom() if (_text := e.get("mpn"))]
    assert mpns.count("EX-W24-RD") >= 2


def test_a_one_wire_cable_with_another_mpn_is_left_with_the_reason(tmp_path: Path) -> None:
    folder = _wire_project(tmp_path)
    doc = HarnessDoc.load(folder / "D.yml")
    doc.set_cable("W2", mpn="EX-OTHER-W")
    refused: list[str] = []
    lines = part_replace.apply_replace(doc, Replacement("GEN-W24", "EX-W24-RD"), {}, refused)
    assert doc.cables["W2"]["mpn"] == "EX-OTHER-W"
    assert doc.meta.wire("W2", 1).part_id == "GEN-W24"
    assert any(r.startswith("wire W2:1:") and "EX-OTHER-W" in r for r in refused)
    assert "cable W1: mpn (not given) -> EX-W24-RD" in lines


def test_a_wire_part_of_parts_json_keeps_writing_the_part_id(tmp_path: Path) -> None:
    folder = _wire_project(tmp_path)
    plan = plan_replace(folder, Replacement("GEN-W24", "EX-MD09-F"))
    (change,) = plan.changes
    assert change.refused == []
    assert "wire W3:1: sidecar part_id GEN-W24 -> EX-MD09-F" in change.lines


def test_the_command_prints_the_mpn_lines_and_the_items_left(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = _wire_project(tmp_path)
    args = ["parts", "replace", "GEN-W24", "EX-W24-RD", "--project", str(folder)]
    assert main(args) == 1  # an item keeps the old part: the script must notice
    captured = capsys.readouterr()
    out = captured.out
    assert "keep the old part" in captured.err
    assert "  cable W2: mpn (not given) -> EX-W24-RD" in out
    assert "  left: wire W3:1: part_id GEN-W24 kept:" in out
    assert "3 items in 1 harness(es); 1 item(s) left" in out
