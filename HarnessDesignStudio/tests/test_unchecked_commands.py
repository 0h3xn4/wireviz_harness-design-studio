# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The notes of the checks that did not run name the command that sets their values (5.3.0, fast
and easy, audit finding 5.1, top 10 number 8).

Before, every `unchecked-config` note had the one fix "Fill in the missing value (see
docs/PLACEHOLDERS.md)". Now `drc` prints, after its report and on screen only, one line for each
such note that settings close: `settings DIR --set KEY=VALUE` for each key that has no value, with
the choices of a choice setting. No value is suggested. The written report (`drc_report.md`), the
`--json` document and the findings are unchanged.

Every device and number here is EXAMPLE data from the examples."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from harness_design_studio.cli.main import main
from harness_design_studio.core import templates
from harness_design_studio.core.drc.rules import UNCHECKED_KEYS, unset_keys
from harness_design_studio.core.io.loader import load_project
from harness_design_studio.core.settings import setting

HEAD = "To run the checks that did not run, set these values (no value is suggested):"


def _generated(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Path:
    folder = tmp_path / "fs"
    templates.create_project(folder, "first-steps")
    assert main(["generate", str(folder)]) == 0
    capsys.readouterr()
    return folder


def test_every_key_is_a_setting_of_the_registry() -> None:
    for keys in UNCHECKED_KEYS.values():
        for full in keys:
            assert setting(*full.split(".", 1)) is not None, full


def test_drc_names_the_command_for_each_note(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = _generated(tmp_path, capsys)
    main(["drc", str(folder)])
    out = capsys.readouterr().out
    assert HEAD in out
    assert (
        "- unchecked-config.grounding: harness-design-studio settings DIR "
        "--set generation.shield_end_a=VALUE --set generation.shield_end_b=VALUE "
        "(shield_end_a: one of backshell_360, pigtail, floating; shield_end_b: one of "
        "backshell_360, pigtail, floating)"
    ) in out
    assert "--set emc.conflicting_class_pairs=VALUE" in out
    main(["drc", str(folder), "--json"])
    json.loads(capsys.readouterr().out)  # the document stays one JSON document


def test_a_value_that_is_set_leaves_the_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = _generated(tmp_path, capsys)
    args = ["--set", "generation.shield_end_a=backshell_360", "--set", "generation.shield_end_b=pigtail"]  # fmt: skip
    assert main(["settings", str(folder), *args]) == 0  # the command as printed, with values
    assert unset_keys(load_project(folder).project, "grounding") == []
    capsys.readouterr()
    main(["drc", str(folder)])
    assert "unchecked-config.grounding:" not in capsys.readouterr().out
