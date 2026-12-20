# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""REQ-GUI-19: the reviewed `role_map` of `config/naming.json` (signal-name pattern -> pin role)
and the role it gives a signal name. There is no built-in mapping: without the file, with a
placeholder file or with patterns that disagree, no role is given. EXAMPLE data only."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hds import config, schema
from hds.config import ConfigError, load_config, plan_edits, role_map
from hds.gui.inspector_fields import set_pin_meta
from hds.gui.lookup import auto_role, name_role
from hds.yaml_writer import HarnessDoc

TABLE = {"*_RTN": "return", "GND*": "return", "PWR_*": "power"}


def _naming(folder: Path, data: dict[str, object]) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "naming.json").write_text(json.dumps(data), encoding="utf-8")
    return folder


def test_no_file_and_a_placeholder_give_no_role_map(tmp_path: Path) -> None:
    assert role_map(load_config(None)) == {}
    assert role_map(load_config(tmp_path)) == {}
    folder = _naming(tmp_path / "c", {"placeholder": True, "role_map": TABLE})
    assert role_map(load_config(folder)) == {}


def test_a_reviewed_role_map_is_read(tmp_path: Path) -> None:
    folder = _naming(tmp_path, {"placeholder": False, "role_map": TABLE})
    assert role_map(load_config(folder)) == TABLE


@pytest.mark.parametrize("bad", [{"*_RTN": " return"}, {" X": "power"}, {"X": ""}, ["X"]])
def test_a_wrong_role_map_is_an_error(tmp_path: Path, bad: object) -> None:
    folder = _naming(tmp_path, {"placeholder": False, "role_map": bad})
    with pytest.raises(ConfigError, match="role_map"):
        load_config(folder)


def test_the_schema_refuses_what_the_code_refuses() -> None:
    check = config.CHECKS[("naming", "role_map")]
    assert check.check(TABLE) and not check.check({"A": " B"})
    assert "role_map" in schema.config_schema("naming")["properties"]


def test_config_set_writes_the_role_map(tmp_path: Path) -> None:
    changes = [("naming.role_map", json.dumps(TABLE))]
    assert plan_edits(tmp_path, changes).write() == [tmp_path / "naming.json"]
    assert role_map(load_config(tmp_path)) == {}  # a new file is a placeholder
    assert plan_edits(tmp_path, [("naming.placeholder", "false")]).write()
    assert role_map(load_config(tmp_path)) == TABLE


@pytest.mark.parametrize(
    ("signal", "role"),
    [
        ("CAN_RTN", "return"),
        ("PWR_28V", "power"),
        ("GND_RTN", "return"),  # two patterns, one role
        ("pwr_28v", ""),  # case matters
        ("UART_TX", ""),
        (None, ""),
    ],
)
def test_the_role_of_a_signal_name(signal: str | None, role: str) -> None:
    assert name_role(TABLE, signal) == role


def test_patterns_that_disagree_give_no_role() -> None:
    assert name_role({"PWR_*": "power", "*_RTN": "return"}, "PWR_RTN") == ""


def test_a_stated_role_wins_and_nothing_is_written() -> None:
    doc = HarnessDoc()
    doc.add_connector("J1", "2")
    doc.set_signal("J1", "1", "CAN_RTN")
    doc.set_signal("J1", "2", "CAN_RTN")
    assert auto_role(doc, "J1", "1", TABLE) == "return"
    assert auto_role(doc, "J1", "1", {}) == ""
    assert doc.meta.pin("J1", "1").role is None
    set_pin_meta(doc, "J1", "2", "role", "shield")
    assert auto_role(doc, "J1", "2", TABLE) == ""
