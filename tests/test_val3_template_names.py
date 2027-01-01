# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Validation finding VAL3-14: drc named the parts that WireViz makes from a template `__F_1`,
the Check window of the Workbench `F1`, and nothing said they are the same part. drc keeps the
WireViz name (the one the sidecar of the file and its waivers use: `pins.F1` is refused until a
save in the Workbench writes the normal names) and now gives the Workbench name beside it: one
line in the text report, and `template_names` in --json."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from hds.cli import main

ROOT = Path(__file__).resolve().parents[1]


def _drc(tmp_path: Path, name: str, capsys: pytest.CaptureFixture[str], *args: str) -> str:
    shutil.copy(ROOT / "examples" / f"{name}.yml", tmp_path / f"{name}.yml")
    capsys.readouterr()
    main(["drc", *args, str(tmp_path / f"{name}.yml")])
    return capsys.readouterr().out


def test_drc_gives_the_workbench_name_of_a_template_part(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    text = _drc(tmp_path, "ex04", capsys)
    assert "in the Workbench __F_1 is F1, __F_2 is F2, __F_3 is F3 and 9 more" in text
    data = json.loads(_drc(tmp_path, "ex04", capsys, "--json"))
    assert data["template_names"]["__F_1"] == "F1"
    assert data["template_names"]["__F_12"] == "F12"
    # the target stays the name of the file: a waiver or a sidecar key of the file uses it
    assert any(f["target"] == "__F_1" for f in data["findings"])


def test_a_harness_without_templates_is_reported_as_before(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert "in the Workbench" not in _drc(tmp_path, "ex01", capsys)
    assert "template_names" not in json.loads(_drc(tmp_path, "ex01", capsys, "--json"))
