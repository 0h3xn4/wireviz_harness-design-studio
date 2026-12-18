# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The functions behind the Workbench editing fixes of human factors audit 2 (batch F2): the
part data that grouping wires carries (HF2-14), the merge of a device (HF2-03), the harnesses
that use a device (HF2-11) and the carry-through of a renamed requirement ID (HF2-15). Every
`.yml` written still parses with upstream WireViz (rule 3).

The values are EXAMPLE data, not a real design."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

from hds import project_rename
from hds.adapter import parse_harness
from hds.library import (
    DeviceConnector,
    harnesses_using_device,
    merged_device,
    read_device,
)
from hds.yaml_writer import HarnessDoc, grouped_part_data, rename_reqs

FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def fs(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    return folder


def test_group_of_bundle_wires_keeps_the_bundle_and_the_wire_parts(
    fs: Path, tmp_path: Path
) -> None:
    doc = HarnessDoc.load(fs / "W101.yml")
    doc.cables["W2"]["length"] = 0.6  # one cable has one length
    cable = doc.group_wires([("W1", 1), ("W2", 2)])
    attrs = doc.cables[cable]
    assert attrs["category"] == "bundle"
    assert attrs["pn"] == ["FS-W22", "FS-W22"]
    assert attrs["manufacturer"] == ["EXAMPLE", "EXAMPLE"]
    out = tmp_path / "grouped.yml"
    doc.save(out)
    parse_harness(out)  # upstream WireViz takes it


def test_group_into_a_cable_keeps_shared_values_and_drops_the_rest(fs: Path) -> None:
    doc = HarnessDoc.load(fs / "W101.yml")
    for name in ("W1", "W2"):
        doc.cables[name].pop("category")
        doc.cables[name]["type"] = "EXAMPLE cable"
        doc.cables[name]["pn"] = "FS-C22"
        doc.cables[name]["manufacturer"] = "EXAMPLE"
    doc.cables["W2"]["mpn"] = "EX-C22-B"
    doc.cables["W1"]["mpn"] = "EX-C22-A"
    doc.cables["W2"]["length"] = 0.6
    part = grouped_part_data(doc, [("W1", 1), ("W2", 1)])
    assert not part.bundle
    assert part.attrs == {"type": "EXAMPLE cable", "pn": "FS-C22", "manufacturer": "EXAMPLE"}
    assert part.dropped == ("mpn",)
    cable = doc.group_wires([("W1", 1), ("W2", 1)])
    assert doc.cables[cable]["pn"] == "FS-C22" and "mpn" not in doc.cables[cable]
    assert "category" not in doc.cables[cable]


def test_a_part_that_only_some_wires_have_is_dropped(fs: Path) -> None:
    doc = HarnessDoc.load(fs / "W101.yml")
    doc.cables["W2"]["pn"] = ["FS-W22", ""]
    part = grouped_part_data(doc, [("W1", 1), ("W2", 2)])
    assert part.bundle and "pn" in part.dropped and "pn" not in part.attrs


def test_merged_device_updates_by_name_and_keeps_the_rest() -> None:
    old = [DeviceConnector("J1"), DeviceConnector("J2"), DeviceConnector("J3")]
    new = [DeviceConnector("J2", interface="EXAMPLE"), DeviceConnector("J9")]
    merged = merged_device(old, new)
    assert [c.id for c in merged] == ["J1", "J2", "J3", "J9"]
    assert merged[1].interface == "EXAMPLE"


def test_harnesses_using_a_device(fs: Path) -> None:
    users = harnesses_using_device(fs, "OBC")
    assert "W101" in users and "W104" in users
    assert harnesses_using_device(fs, "NO_SUCH_EXAMPLE") == []
    assert read_device(fs / "library", "NO_SUCH_EXAMPLE") == []
    assert [c.id for c in read_device(fs / "library", "OBC")][:1] == ["J1"]


def test_plan_requirement_renames_every_list_and_keeps_the_layout(fs: Path) -> None:
    users = project_rename.requirement_users(fs, "REQ-FS-010")
    assert users[:3] == ["W101", "W102", "W103"] and "block PCDU" in users
    plan = project_rename.plan_requirement(fs, "REQ-FS-010", "REQ-FS-012")
    assert "W101.meta.yaml" in plan.files and "system.blocks.yaml" in plan.files
    assert all(c.key == "reqs" for c in plan.changes)
    assert any("block PCDU" in line for line in plan.lines)
    before = (fs / "W101.meta.yaml").read_text(encoding="utf-8")
    project_rename.apply(plan)
    after = (fs / "W101.meta.yaml").read_text(encoding="utf-8")
    assert after == before.replace("REQ-FS-010", "REQ-FS-012")
    assert project_rename.requirement_users(fs, "REQ-FS-010") == []
    done, left = project_rename.undo(plan)
    assert not left and (fs / "W101.meta.yaml").read_text(encoding="utf-8") == before


def test_plan_requirement_leaves_a_list_that_has_the_new_id(fs: Path) -> None:
    plan = project_rename.plan_requirement(fs, "REQ-FS-010", "REQ-FS-011")
    assert "W101.meta.yaml" not in plan.files
    assert any("W101.meta.yaml" in line and "left as it is" in line for line in plan.lines)
    with pytest.raises(project_rename.ProjectRenameError):
        project_rename.plan_requirement(fs, "REQ-FS-010", "A, B")


def test_rename_reqs_of_an_open_document(fs: Path) -> None:
    doc = HarnessDoc.load(fs / "W104.yml")
    assert rename_reqs(doc, {"REQ-FS-021": "REQ-FS-029", "REQ-FS-020": "REQ-FS-028"})
    assert doc.meta.harness.reqs == ("REQ-FS-028",)
    text = yaml.safe_dump([str(r.reqs) for w in doc.meta.wires.values() for r in w.values()])
    assert "REQ-FS-021" not in text
    assert not rename_reqs(doc, {"REQ-NONE": "REQ-X"})
