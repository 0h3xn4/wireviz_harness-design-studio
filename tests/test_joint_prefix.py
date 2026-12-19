# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The joint name prefix (R104 finding TPL-21, R-TPLFIX-50 to R-TPLFIX-52).

A team names its solder joints `SJ<n>`; the Workbench named every new joint `S<n>`. The prefix
is `joint_prefix` of `config/types.json`: the shipped `S` keeps the names of before, the Types
window and `types joint-prefix` set it, and Insert > Add solder joint names the next joint with
it. The joints of a file keep their names. All names here are invented EXAMPLE names."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hds import types_edit
from hds.cli import main
from hds.schema import schemas
from hds.vocabulary import (
    SHIPPED,
    TypesError,
    dump_types,
    from_dict,
    load_types,
    own_entries,
    with_joint_prefix,
)
from hds.yaml_writer import HarnessDoc


def test_the_shipped_prefix_names_joints_as_before() -> None:
    assert SHIPPED.joint_prefix == "S"
    assert "joint_prefix" not in own_entries(SHIPPED)  # nothing changes without config
    d = HarnessDoc()
    assert d.add_solder_joint(2, 1) == "S1"


def test_a_new_joint_takes_the_prefix_of_the_project() -> None:
    """Fails before R104 TPL-21: every new joint was S<n>."""
    d = HarnessDoc()
    d.add_solder_joint(2, 1, "S1")  # a joint of before keeps its name
    assert d.add_solder_joint(2, 1, prefix="SJ") == "SJ1"
    assert d.add_solder_joint(2, 1, prefix="SJ") == "SJ2"
    assert set(d.connectors) == {"S1", "SJ1", "SJ2"}


def test_the_prefix_is_read_written_and_checked() -> None:
    t = from_dict({"joint_prefix": "SJ"})
    assert t.joint_prefix == "SJ"
    assert json.loads(dump_types(t)) == {"joint_prefix": "SJ"}
    assert from_dict(json.loads(dump_types(t))) == t
    for bad in ("", "1S", "SJ1", "S J", 5, None):
        with pytest.raises(TypesError, match="joint_prefix"):
            from_dict({"joint_prefix": bad})
    with pytest.raises(TypesError):
        with_joint_prefix(SHIPPED, "J 1")
    schema = schemas()["hds-config-types.schema.json"]
    assert schema["properties"]["joint_prefix"]["type"] == "string"


def test_the_types_command_sets_the_prefix(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "config").mkdir()
    assert main(["types", "joint-prefix", "SJ", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "New solder joints are named SJ1, SJ2" in out
    assert load_types(tmp_path / "config").joint_prefix == "SJ"
    assert main(["types", "list", str(tmp_path)]) == 0
    assert "Joint name prefix: SJ" in capsys.readouterr().out
    assert main(["types", "list", "--json", str(tmp_path)]) == 0
    assert json.loads(capsys.readouterr().out)["joint_prefix"] == "SJ"
    assert main(["types", "joint-prefix", "SJ9", str(tmp_path)]) == 2  # a digit at the end
    assert main(["types", "joint-prefix", "S", str(tmp_path)]) == 0  # back to the shipped one
    assert "joint_prefix" not in json.loads((tmp_path / "config" / "types.json").read_text())


def test_a_change_of_the_prefix_says_what_it_does(tmp_path: Path) -> None:
    plan = types_edit.plan_change(tmp_path, with_joint_prefix(SHIPPED, "SJ"))
    lines = list(types_edit.lines_of(plan))
    assert any("SJ1, SJ2" in line and "keep their names" in line for line in lines)
