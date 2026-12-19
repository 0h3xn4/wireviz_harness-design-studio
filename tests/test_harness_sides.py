# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The near and the far end of a harness (R104 finding TPL-01, R-TPLFIX-01 to R-TPLFIX-05).

One statement (`hds.harness_sides`) for the 5.3 harness sheet of the plan, the connection
overview and the rule plan-ends; the independent plan check (`hds.ods.verify53`) states it again
and must agree. The connectors on the inputs of a solder joint are near, on its outputs far; a
splice takes its direction from its wires; the sidecar `plan_side` decides over the wiring; a
split that cannot be made is a plan-ends warning and a row on *Start here*.

Every harness here is an invented EXAMPLE of the shape of a team template (three EGSE plugs on
the inputs of a many-to-many joint, two controller plugs on the inputs of 14-in joints), not a
real design."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from test_plan53 import cells_of, text

from hds.adapter import HarnessView, load_harness, view_of
from hds.drc import run_drc
from hds.harness_sides import harness_sides
from hds.meta import ConnectorMeta, Meta, MetaError
from hds.ods import plan_sides, used_connectors, verify_plan
from hds.ods.plan import plan_bytes, start_body
from hds.ods.verify53.ends_and_labels import _two_ends
from hds.overview import overview, sides
from hds.yaml_writer import HarnessDoc


def _view(doc: HarnessDoc, name: str = "EX_H1") -> HarnessView:
    return view_of(doc.data, doc.meta, None, Path(f"{name}.yml"))


def _three_plugs_on_one_joint() -> HarnessDoc:
    """Three EGSE plugs on the inputs of SJ1, the unit on its outputs, and sense lines from
    one plug straight to the unit (the shape that gave an odd ring before)."""
    d = HarnessDoc()
    for cid in ("EX_EGSE_P", "EX_EGSE_S", "EX_OFF", "EX_UNIT"):
        d.add_connector(cid, "9")
    d.add_solder_joint(6, 2, "SJ1")
    ins = [("EX_EGSE_P", "1"), ("EX_EGSE_P", "2"), ("EX_EGSE_S", "1"), ("EX_EGSE_S", "2")]
    ins += [("EX_OFF", "1"), ("EX_OFF", "2")]
    for n, end in enumerate(ins, 1):
        d.add_wire(end, ("SJ1", f"IN{n}"))
    d.add_wire(("SJ1", "OUT1"), ("EX_UNIT", "1"))
    d.add_wire(("SJ1", "OUT2"), ("EX_UNIT", "2"))
    for pin in ("5", "6", "7"):  # sense lines, written from the unit to the plug
        d.add_wire(("EX_UNIT", pin), ("EX_EGSE_P", pin))
    return d


def test_the_plugs_on_the_inputs_of_a_joint_are_near() -> None:
    view = _view(_three_plugs_on_one_joint())
    found = harness_sides(view)
    assert found.near == ("EX_EGSE_P", "EX_EGSE_S", "EX_OFF") and found.far == ("EX_UNIT",)
    assert not found.conflicts
    # the plan, the overview and the independent check: the same split
    split = plan_sides(view)
    assert [c.id for c in split.near] == list(found.near)
    assert sides(view) == (list(found.near), list(found.far))
    near, far = _two_ends(view)
    assert [c.id for c in near] == list(found.near) and [c.id for c in far] == list(found.far)
    assert {n.id: n.side for n in overview(view).nodes}["EX_UNIT"] == "far"


def _saved(doc: HarnessDoc, folder: Path, name: str = "EX_H1") -> HarnessView:
    doc.save(folder / f"{name}.yml")
    return load_harness(folder / f"{name}.yml")


def test_the_harness_sheet_names_the_joint_and_the_real_far_end(tmp_path: Path) -> None:
    view = _saved(_three_plugs_on_one_joint(), tmp_path)
    data = plan_bytes(view)
    path = tmp_path / "EX_H1.ods"
    path.write_bytes(data)
    assert verify_plan(path, view) == []  # the independent check agrees with the writer
    c = cells_of(data, "EX_H1")
    assert text(c, "H8").endswith("EX_EGSE_P + EX_EGSE_S + EX_OFF <–> EX_UNIT")


def _two_controllers() -> HarnessDoc:
    """Two controller plugs (near) whose returns meet in a 14-in joint, five devices far."""
    d = HarnessDoc()
    for cid in ("EX_CTRL_A", "EX_CTRL_B"):
        d.add_connector(cid, "20")
    for cid in ("EX_DEV_1", "EX_DEV_2", "EX_DEV_3", "EX_TS_1", "EX_TS_2"):
        d.add_connector(cid, "9")
    d.add_solder_joint(14, 2, "SJ3")
    for n in range(1, 15):
        d.add_wire(("EX_CTRL_A" if n <= 7 else "EX_CTRL_B", str(n)), ("SJ3", f"IN{n}"))
    d.add_wire(("SJ3", "OUT1"), ("EX_DEV_1", "9"))
    d.add_wire(("SJ3", "OUT2"), ("EX_DEV_2", "9"))
    d.add_wire(("EX_CTRL_A", "15"), ("EX_DEV_3", "1"))
    d.add_wire(("EX_CTRL_B", "15"), ("EX_TS_1", "1"))
    d.add_wire(("EX_CTRL_A", "16"), ("EX_TS_2", "1"))
    return d


def test_the_end_with_fewer_connectors_is_near_when_the_joints_say_so() -> None:
    found = harness_sides(_view(_two_controllers()))
    assert found.near == ("EX_CTRL_A", "EX_CTRL_B")
    assert found.far == ("EX_DEV_1", "EX_DEV_2", "EX_DEV_3", "EX_TS_1", "EX_TS_2")


def test_a_chain_of_joints_keeps_the_direction() -> None:
    d = HarnessDoc()
    for cid in ("EX_A", "EX_B", "EX_C"):
        d.add_connector(cid, "2")
    d.add_solder_joint(2, 1, "SJ1")
    d.add_solder_joint(2, 1, "SJ2")
    d.add_wire(("EX_A", "1"), ("SJ1", "IN1"))
    d.add_wire(("EX_B", "1"), ("SJ1", "IN2"))
    d.add_wire(("SJ1", "OUT"), ("SJ2", "IN1"))
    d.add_wire(("EX_B", "2"), ("SJ2", "IN2"))
    d.add_wire(("SJ2", "OUT"), ("EX_C", "1"))
    found = harness_sides(_view(d))
    assert (found.near, found.far, found.conflicts) == (("EX_A", "EX_B"), ("EX_C",), ())


def test_a_splice_takes_its_direction_from_its_wires() -> None:
    data = {
        "connectors": {
            "J1": {"pins": [1]},
            "J2": {"pins": [1]},
            "J3": {"pins": [1]},
            "S1": {"style": "simple", "type": "Splice"},
        },
        "cables": {"W1": {"wirecount": 3}},
        "connections": [
            [{"J1": [1]}, {"W1": [1]}, "S1"],
            ["S1", {"W1": [2]}, {"J2": [1]}],
            ["S1", {"W1": [3]}, {"J3": [1]}],
        ],
    }
    found = harness_sides(view_of(data))
    # J1 apart from J2 and J3, no warning; a splice names no near end: the end with more
    # connectors is near, as before
    assert (found.near, found.far, found.conflicts) == (("J2", "J3"), ("J1",), ())


def _odd_ring(meta: Meta | None = None) -> HarnessView:
    """Three plugs whose wires all end at one splice: no direction, no clear split."""
    data = {
        "connectors": {
            "EX_A": {"pins": [1]},
            "EX_B": {"pins": [1]},
            "EX_C": {"pins": [1]},
            "S9": {"style": "simple", "type": "Splice"},
        },
        "cables": {"W1": {"wirecount": 3}},
        "connections": [[{f"EX_{k}": [1]}, {"W1": [n]}, "S9"] for n, k in enumerate("ABC", 1)],
    }
    return view_of(data, meta)


def test_a_split_that_cannot_be_made_is_a_warning_and_a_start_here_row() -> None:
    view = _odd_ring()
    found = harness_sides(view)
    assert [c.place for c in found.conflicts] == ["S9"]
    assert found.conflicts[0].connectors == ("EX_A", "EX_B", "EX_C")
    report = run_drc(view)
    hits = [f for f in report.findings if f.rule_id == "plan-ends"]
    assert [f.target for f in hits] == ["S9"] and hits[0].severity == "warning"
    assert "Set Plan side" in hits[0].message
    rows = [[cell.value for cell in row] for row in start_body(view, report, [])]
    assert ["Near and far ends not clear", 1] == rows[1][:2]
    assert "S9" in str(rows[1][2])


def test_the_person_decides_with_plan_side() -> None:
    meta = Meta(
        connectors={
            "EX_A": ConnectorMeta(plan_side="near"),
            "EX_B": ConnectorMeta(plan_side="far"),
            "EX_C": ConnectorMeta(plan_side="far"),
        }
    )
    view = _odd_ring(meta)
    found = harness_sides(view)
    assert (found.near, found.far) == (("EX_A",), ("EX_B", "EX_C"))
    assert not found.conflicts  # every connector there has a plan_side: decided
    report = run_drc(view)
    assert not [f for f in report.findings if f.rule_id == "plan-ends"]
    assert "Near and far ends not clear" not in [r[0].value for r in start_body(view, report, [])]
    near, far = _two_ends(view)
    assert [c.id for c in near] == ["EX_A"] and [c.id for c in far] == ["EX_B", "EX_C"]


def test_a_plan_side_against_the_wiring_is_named() -> None:
    d = _three_plugs_on_one_joint()
    d.meta.connectors["EX_OFF"] = ConnectorMeta(plan_side="far")
    view = _view(d)
    found = harness_sides(view)
    assert "EX_OFF" in found.far  # the person's choice wins
    assert [c.place for c in found.conflicts] == ["SJ1"]
    assert "EX_OFF" not in found.conflicts[0].open  # the others are asked for
    near, far = _two_ends(view)
    assert [c.id for c in far] == list(found.far) and [c.id for c in near] == list(found.near)


def test_plan_side_takes_only_near_or_far() -> None:
    with pytest.raises(MetaError, match="plan_side"):
        Meta.from_dict({"connectors": {"J1": {"plan_side": "left"}}})


@pytest.mark.parametrize(
    "make", [_three_plugs_on_one_joint, _two_controllers], ids=["three-plugs", "controllers"]
)
def test_the_writer_and_the_independent_check_agree(make: object, tmp_path: Path) -> None:
    view = _saved(make(), tmp_path)  # type: ignore[operator]
    path = tmp_path / "EX_H1.ods"
    path.write_bytes(plan_bytes(view))
    assert verify_plan(path, view) == []


def test_the_plan_check_agrees_on_a_split_that_cannot_be_made(tmp_path: Path) -> None:
    view = _odd_ring()
    path = tmp_path / "harness.ods"
    path.write_bytes(plan_bytes(view))
    assert verify_plan(path, view) == []


# ---- used Connectors (TPL-16, R-TPLFIX-11) -------------------------------------------------------


def test_used_connectors_leaves_out_joints_without_a_part_and_gives_the_description(
    tmp_path: Path,
) -> None:
    d = _three_plugs_on_one_joint()
    for cid in ("EX_EGSE_P", "EX_EGSE_S"):
        d.meta.connectors[cid] = ConnectorMeta(part_id="EX-CONN-9S")
    yml = tmp_path / "EX_H2.yml"
    d.save(yml)
    config = tmp_path / "config"
    config.mkdir()
    parts = {"parts": {"EX-CONN-9S": {"description": "EX CONN MICRO-D RCPT 9POS"}}}
    (config / "parts.json").write_text(json.dumps(parts), encoding="utf-8")
    view = load_harness(yml, None, config)
    rows = used_connectors(view)
    assert all("SJ1" not in ids for _, ids in rows)  # a joint is no connector to order
    assert rows[0] == ("EX-CONN-9S", ("EX_EGSE_P", "EX_EGSE_S"))
    data = plan_bytes(view)
    c = cells_of(data, "EX_H2")
    assert (text(c, "P11"), text(c, "Q11")) == ("Remark", "Connectors")
    assert (text(c, "P12"), text(c, "Q12")) == ("EX CONN MICRO-D RCPT 9POS", "EX_EGSE_P, EX_EGSE_S")
    path = tmp_path / "EX_H2.ods"
    path.write_bytes(data)
    assert verify_plan(path, view) == []
