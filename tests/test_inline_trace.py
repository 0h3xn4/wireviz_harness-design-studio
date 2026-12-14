# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""An interface traced through inline connectors (roadmap R31, for AIT and systems engineers).

A panel break splits the link OBC J2 - Payload J1 into two harnesses: W010.yml (OBC J2 to the
panel connector P5) and W011.yml (the panel connector J5 to Payload J1). Each sidecar names the
other half (`mates_harness`, `mates_connector`). The project views follow a pin through the
pair, by pin name, to the far box: `wires --project` (Connections, Interfaces, Devices, JSON),
`--since`, `blocks verify` and the rule `interface-tie`. A pair that does not match is the
warning `inline-pair` of `drc --project`, not a release blocker. EXAMPLE data only."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

from hds import cli, schema
from hds.adapter import load_harness
from hds.block_verify import verify
from hds.blocks import load_blocks
from hds.connection_list import load_views, read_project
from hds.drc import connector_hash, run_drc
from hds.inline import CODE, End, inline_pairs
from hds.interface_changes import read_changes
from hds.interfaces import INLINE, box_links, read_interfaces
from hds.meta import Meta, MetaError
from hds.ods.plan import connector_heading, connector_label
from hds.project_status import read_status

FIX = Path(__file__).parent / "fixtures" / "inline"

# A third harness for two breaks: the payload half is split again at a bulkhead (W012.yml).
W011_TO_BULKHEAD = """\
connectors:
  J5: {pins: [1, 2, 3]}
  X7: {pins: [1, 2, 3]}
cables:
  W2: {wirecount: 3, colors: [WH, BU, BK]}
connections:
  - - J5: [1, 2, 3]
    - W2: [1, 2, 3]
    - X7: [1, 2, 3]
"""
W011_TO_BULKHEAD_META = """\
harness: {kind: FM, implements: [IF-1]}
connectors:
  J5: {mates_harness: W010, mates_connector: P5}
  X7: {mates_harness: W012, mates_connector: X8}
"""
W012 = """\
connectors:
  X8: {pins: [1, 2, 3]}
  J1: {pins: [1, 2, 3]}
cables:
  W3: {wirecount: 3, colors: [WH, BU, BK]}
connections:
  - - X8: [1, 2, 3]
    - W3: [1, 2, 3]
    - J1: [1, 2, 3]
"""
W012_META = """\
harness: {kind: FM, implements: [IF-1]}
connectors:
  X8: {mates_harness: W011, mates_connector: X7}
  J1: {mates_device: Payload, mates_connector: J1, interface: RS422 data}
"""


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "harnesses"
    shutil.copytree(FIX, folder)
    return folder


def set_meta(folder: Path, harness: str, connector: str, fields: dict[str, Any] | None) -> None:
    """Replace the sidecar record of one connector (None: remove it)."""
    path = folder / f"{harness}.meta.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if fields is None:
        data["connectors"].pop(connector)
    else:
        data["connectors"][connector] = fields
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def two_breaks(folder: Path) -> None:
    (folder / "W011.yml").write_text(W011_TO_BULKHEAD, encoding="utf-8")
    (folder / "W011.meta.yaml").write_text(W011_TO_BULKHEAD_META, encoding="utf-8")
    (folder / "W012.yml").write_text(W012, encoding="utf-8")
    (folder / "W012.meta.yaml").write_text(W012_META, encoding="utf-8")


def interface_cells(folder: Path) -> list[tuple[str, ...]]:
    return [r.cells() for r in read_interfaces(folder).interfaces]


# ---- R-PRJ-30: the sidecar field -----------------------------------------------------------------
def test_the_sidecar_takes_mates_harness_with_mates_connector() -> None:
    raw = {"connectors": {"P5": {"mates_harness": "W011", "mates_connector": "J5"}}}
    meta = Meta.from_dict(raw)
    assert meta.connector("P5").mates_harness == "W011"
    assert meta.to_dict() == raw  # written back as read


@pytest.mark.parametrize(
    ("fields", "says"),
    [
        ({"mates_harness": "W011", "mates_device": "OBC"}, "not both"),
        ({"mates_harness": "W011.yml"}, "without .yml"),
        ({"mates_harness": "../W011"}, "not a path"),
        ({"mates_harness": ["W011"]}, "give a text"),
    ],
)
def test_a_wrong_mates_harness_is_refused(fields: dict[str, Any], says: str) -> None:
    with pytest.raises(MetaError, match=says):
        Meta.from_dict({"connectors": {"P5": fields}})


def test_the_schema_has_the_field() -> None:
    props = schema.meta_schema()["properties"]["connectors"]["additionalProperties"]["properties"]
    assert "mates_harness" in props


def test_the_check_hash_of_a_connector_without_the_field_is_unchanged(project: Path) -> None:
    view = load_harness(project / "W010.yml")
    before = connector_hash(view, "J2")
    set_meta(project, "W010", "P5", {"mates_connector": "J5"})
    plain = connector_hash(load_harness(project / "W010.yml"), "P5")
    set_meta(project, "W010", "P5", {"mates_harness": "W011", "mates_connector": "J5"})
    after = load_harness(project / "W010.yml")
    assert connector_hash(after, "J2") == before
    assert connector_hash(after, "P5") != plain  # where the connector plugs in is covered


# ---- R-PRJ-31: the pairs -------------------------------------------------------------------------
def test_both_halves_naming_each_other_are_a_matched_pair(project: Path) -> None:
    pairs = inline_pairs(load_views(project))
    assert pairs.partner("W010.yml", "P5") == End("W011.yml", "J5")
    assert pairs.partner("W011.yml", "J5") == End("W010.yml", "P5")
    assert pairs.findings == ()
    assert pairs.chain("W010.yml") == ("W010.yml", "W011.yml")


@pytest.mark.parametrize(
    ("harness", "connector", "fields", "says"),
    [
        ("W010", "P5", {"mates_harness": "W011"}, "no mates_connector"),
        ("W010", "P5", {"mates_harness": "W099", "mates_connector": "J5"}, "not in the folder"),
        ("W010", "P5", {"mates_harness": "W011", "mates_connector": "J9"}, "has no connector J9"),
        ("W011", "J5", None, "does not name it back"),
        ("W011", "J5", {"mates_harness": "W010", "mates_connector": "J2"}, "not into P5"),
        ("W011", "J5", {"mates_device": "Payload", "mates_connector": "J9"}, "the device Payload"),
    ],
)
def test_a_pair_that_does_not_match_is_a_finding_and_not_traced(
    project: Path, harness: str, connector: str, fields: dict[str, Any] | None, says: str
) -> None:
    set_meta(project, harness, connector, fields)
    pairs = inline_pairs(load_views(project))
    assert pairs.partner("W010.yml", "P5") is None
    first = pairs.findings[0]
    assert (first.code, first.harness, first.connector) == (CODE, "W010.yml", "P5")
    assert says in first.message
    cells = interface_cells(project)
    assert ("OBC", "J2", INLINE, "P5", "RS422 data", "W010.yml", "1") in cells


def test_different_pins_are_one_finding_on_the_first_connector(project: Path) -> None:
    yml = (project / "W011.yml").read_text(encoding="utf-8")
    yml = yml.replace(
        "J5: {type: Panel connector, subtype: female, pins: [1, 2, 3]}", "J5: {pins: [1, 2, 3, 4]}"
    )
    (project / "W011.yml").write_text(yml, encoding="utf-8")
    pairs = inline_pairs(load_views(project))
    assert [(f.harness, f.connector) for f in pairs.findings] == [("W010.yml", "P5")]
    assert "only in P5: none; only in J5: 4" in pairs.findings[0].message
    assert pairs.partner("W010.yml", "P5") is None


# ---- R-PRJ-32: wires --project -------------------------------------------------------------------
def test_the_interface_is_one_link_over_both_harnesses(project: Path) -> None:
    assert interface_cells(project) == [
        ("OBC", "J2", "Payload", "J1", "RS422 data", "W010.yml, W011.yml", "1")
    ]


def test_the_far_ends_name_the_far_box_and_the_harnesses_passed(project: Path) -> None:
    result = read_interfaces(project)
    far = {(p.device, p.pin): [f.text() for f in p.far_ends] for p in result.pins}
    assert far[("OBC", "1")] == ["Payload : J1 : 1 via W011.yml"]
    assert far[("Payload", "3")] == ["OBC : J2 : 3 via W010.yml"]
    connections = {(r.device, r.pin): r.far_ends for r in read_project(project).rows}
    assert connections[("OBC", "2")] == ("J1:2 (Payload J1) via W011.yml",)
    links = box_links(result.pins)
    assert len(links) == 3 and {k.harness for k in links} == {"W010.yml, W011.yml"}


def test_the_json_names_the_harnesses_passed_and_follows_the_schema(project: Path) -> None:
    data = read_interfaces(project).data()
    end = data["pins"][0]["far_ends"][0]
    assert end["via"] == ["W011.yml"] and end["traced"] is True
    assert data["interfaces"][0]["harnesses"] == ["W010.yml", "W011.yml"]
    jsonschema = pytest.importorskip("jsonschema")
    jsonschema.validate(data, schema.interfaces_schema())


def test_a_far_end_in_the_same_harness_has_no_via_key(project: Path) -> None:
    set_meta(project, "W011", "J5", None)  # no pair: the far end stays in W010.yml
    end = read_interfaces(project).data()["pins"][0]["far_ends"][0]
    assert "via" not in end and end["traced"] is False


def test_the_trace_follows_two_breaks(project: Path) -> None:
    two_breaks(project)
    assert interface_cells(project) == [
        ("OBC", "J2", "Payload", "J1", "RS422 data", "W010.yml, W011.yml, W012.yml", "1")
    ]
    far = {(p.device, p.pin): [f.text() for f in p.far_ends] for p in read_interfaces(project).pins}
    assert far[("OBC", "3")] == ["Payload : J1 : 3 via W011.yml, W012.yml"]
    assert far[("Payload", "1")] == ["OBC : J2 : 1 via W011.yml, W010.yml"]


def test_a_pin_without_a_wire_beyond_the_pair_stays_not_traced(project: Path) -> None:
    yml = (project / "W011.yml").read_text(encoding="utf-8")
    yml = yml.replace("- J5: [1, 2, 3]\n    - W2: [1, 2, 3]\n    - J1: [1, 2, 3]",
                      "- J5: [1, 2]\n    - W2: [1, 2]\n    - J1: [1, 2]")  # fmt: skip
    yml = yml.replace("wirecount: 3, colors: [WH, BU, BK]", "wirecount: 2, colors: [WH, BU]")
    (project / "W011.yml").write_text(yml, encoding="utf-8")
    far = {(p.device, p.pin): [f.text() for f in p.far_ends] for p in read_interfaces(project).pins}
    assert far[("OBC", "1")] == ["Payload : J1 : 1 via W011.yml"]
    assert far[("OBC", "3")] == [f"P5:3 ({INLINE})"]


def test_the_command_writes_the_traced_link(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["wires", "--project", str(project), "--format", "json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["interfaces"][0]["device_b"] == "Payload"


# ---- R-PRJ-33: blocks verify and interface-tie ---------------------------------------------------
def test_blocks_verify_counts_the_chain_for_the_interface(project: Path) -> None:
    result = verify(load_blocks(project / "system.blocks.yaml"), load_views(project))
    (planned,) = result.planned
    (state,) = planned.states
    assert (state.model, state.state, state.harnesses) == ("FM", "done", ("W010.yml", "W011.yml"))
    assert state.connectors == (("J2",), ("J1",))
    assert result.findings == ()


def test_blocks_verify_by_name_without_implements(project: Path) -> None:
    for h in ("W010", "W011"):
        path = project / f"{h}.meta.yaml"
        path.write_text(path.read_text(encoding="utf-8").replace(", implements: [IF-1]", ""))
    result = verify(load_blocks(project / "system.blocks.yaml"), load_views(project))
    assert result.planned[0].states[0].state == "done"
    assert result.findings == ()


def test_the_rule_interface_tie_is_met_by_the_chain(project: Path) -> None:
    for h in ("W010", "W011"):
        report = run_drc(load_harness(project / f"{h}.yml"))
        assert [f for f in report.findings if f.rule_id == "interface-tie"] == []


def test_without_the_pair_each_half_does_not_join_both_blocks(project: Path) -> None:
    set_meta(project, "W011", "J5", None)
    report = run_drc(load_harness(project / "W010.yml"))
    texts = [f.message for f in report.findings if f.rule_id == "interface-tie"]
    assert any("no connector of it mates Payload" in t for t in texts)
    assert any("both implement IF-1" in t for t in texts)
    assert cli.main(["blocks", "verify", str(project)]) == 1


def test_the_rule_follows_two_breaks(project: Path) -> None:
    two_breaks(project)
    report = run_drc(load_harness(project / "W012.yml"))
    assert [f for f in report.findings if f.rule_id == "interface-tie"] == []


# ---- R-PRJ-34: drc --project ---------------------------------------------------------------------
def test_drc_project_has_no_inline_warning_for_a_matched_pair(project: Path) -> None:
    status = read_status(project)
    assert status.inline == ()
    assert "inline_pairs" not in status.to_dict()
    assert "inline pair" not in status.summary()


def test_drc_project_warns_about_a_pair_that_does_not_match(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = {r.file: r for r in read_status(project).rows}
    set_meta(project, "W010", "P5", {"mates_harness": "W011", "mates_connector": "J9"})
    status = read_status(project)
    rows = {r.file: r for r in status.rows}
    assert rows["W010.yml"].warnings == before["W010.yml"].warnings + 1
    assert rows["W011.yml"].warnings == before["W011.yml"].warnings + 1  # J5: not named back
    text = status.to_text()
    assert "Inline pairs (warnings):" in text
    assert "W010.yml P5: P5 plugs into J9 of W011.yml, which has no connector J9" in text
    assert "2 inline pairs do not match." in status.summary()
    assert [f["code"] for f in status.to_dict()["inline_pairs"]] == [CODE, CODE]
    # a warning, not a release blocker: each harness has only its errors as blockers
    assert all(b.rule_id != CODE for r in status.rows for b in r.blockers)
    cli.main(["drc", "--project", str(project)])
    assert "(inline-pair)" in capsys.readouterr().out


def test_a_partner_that_cannot_be_read_is_named(project: Path) -> None:
    (project / "W011.yml").write_text("connectors: [\n", encoding="utf-8")
    status = read_status(project)
    assert any("cannot be read" in f.message for f in status.inline)


# ---- R-PRJ-35: --since ---------------------------------------------------------------------------
@pytest.mark.skipif(shutil.which("git") is None, reason="Git is not installed")
def test_since_shows_the_inline_link_traced_now(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    folder = repo / "harnesses"
    shutil.copytree(FIX, folder)
    set_meta(folder, "W011", "J5", None)  # at the revision: the pair was not given
    env = ["-c", "user.name=EXAMPLE", "-c", "user.email=example@example.invalid"]
    for args in (["init", "-q"], ["add", "."], ["commit", "-q", "-m", "half"], ["tag", "v1"]):
        subprocess.run(["git", *env, *args], cwd=repo, check=True, capture_output=True)
    set_meta(folder, "W011", "J5", {"mates_harness": "W010", "mates_connector": "P5"})
    changes = read_changes(folder, "v1")
    lines = [c.text() for c in changes.interfaces]
    assert "added: OBC J2 - Payload J1: RS422 data (W010.yml, W011.yml)" in lines
    assert f"removed: OBC J2 - {INLINE} P5: RS422 data (W010.yml)" in lines


# ---- R-PRJ-36: the plan --------------------------------------------------------------------------
def test_the_plan_names_the_harness_an_inline_connector_plugs_into(project: Path) -> None:
    config = project / "config"
    config.mkdir()
    (config / "plan.json").write_text(
        json.dumps({"placeholder": False, "label_format": "harness_device_connector"}),
        encoding="utf-8",
    )
    view = load_harness(project / "W010.yml", None, config)
    p5 = view.connector("P5")
    assert p5 is not None
    assert connector_label(view, p5) == "W010:W011:J5"
    assert "mates: harness W011 / J5" in connector_heading(view, p5)
    j2 = view.connector("J2")
    assert j2 is not None and "mates: OBC / J2" in connector_heading(view, j2)
