# SPDX-FileCopyrightText: 2027 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The quick validation checks of docs/VALIDATION.md (tools/validation/quick.py): HDS against
ngspice, the MIL colour tables and upstream WireViz 0.4.1. A check whose reference tool is not
installed is skipped here; the workflow `validation` installs them all and runs every check."""

from __future__ import annotations

import importlib.util
import os
import shutil
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "validation" / "quick.py"


def _quick() -> ModuleType:
    spec = importlib.util.spec_from_file_location("validation_quick", TOOL)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_the_reference_tables_are_whole_and_self_consistent() -> None:
    q = _quick()
    table = q._reference_table_1()
    assert len(table) == 139  # every row of MIL-STD-681F Table I
    assert table[:3] == ["BK", "BN", "RD"] and table[10] == "WHBK"  # 90 follows 9
    note5 = q._reference_note_5()
    assert len(note5) == 100 and note5[10] == "BK" and note5[76] == "BU"


def test_the_pigtail_codes_agree_with_the_mil_tables(tmp_path: Path) -> None:
    total, bad = _quick().check_pigtail(tmp_path)
    assert total >= 200 and bad == 0, (tmp_path / "results.csv").read_text(encoding="utf-8")


@pytest.mark.skipif(shutil.which("ngspice") is None, reason="ngspice is not installed")
def test_voltage_drop_agrees_with_ngspice(tmp_path: Path) -> None:
    total, bad = _quick().check_voltage_drop(tmp_path, cases=10)
    assert total == 10 and bad == 0, (tmp_path / "results.csv").read_text(encoding="utf-8")


@pytest.mark.skipif(
    not os.environ.get("HDS_UPSTREAM_WIREVIZ"),
    reason="HDS_UPSTREAM_WIREVIZ (the wireviz command of upstream WireViz 0.4.1) is not set",
)
def test_the_bom_equals_upstream_wireviz(tmp_path: Path) -> None:
    total, bad = _quick().check_upstream_bom(tmp_path, os.environ["HDS_UPSTREAM_WIREVIZ"])
    assert total >= 20 and bad == 0, (tmp_path / "results.csv").read_text(encoding="utf-8")


@pytest.mark.skipif(
    not os.environ.get("HDS_UPSTREAM_WIREVIZ"),
    reason="HDS_UPSTREAM_WIREVIZ (the wireviz command of upstream WireViz 0.4.1) is not set",
)
def test_a_relative_output_folder_works(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Upstream WireViz runs in the folder of each harness: the output folder must be absolute."""
    monkeypatch.chdir(tmp_path)
    q = _quick()
    assert q.main(["upstream-bom", "rel", "--wireviz", os.environ["HDS_UPSTREAM_WIREVIZ"]]) == 0


def test_a_missing_reference_is_named_and_gives_exit_code_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    q = _quick()
    assert q.main(["upstream-bom", str(tmp_path), "--wireviz", "no-such-wireviz-here"]) == 2
    assert "reference missing" in capsys.readouterr().out
