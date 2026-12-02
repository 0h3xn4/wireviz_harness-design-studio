# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A fill from a standard profile reads as the progress it is (5.3.0, fast and easy, audit
finding 4.2, top 10 number 9).

- The single bundle factor (`derating.bundle_derating`) is not listed as missing while the table
  of bundle factors by wire count (`bundle_factor_by_count`) is set: wire sizing uses the table
  instead, so the checklist no longer asks for a value nobody needs.
- `config --apply-profile NAME` exits 0 when the fill worked and no value is invalid; what is
  still missing stays listed. `config` without options still exits 1 while values are missing.
- `config` names the standard profiles while values are missing.

The profiles fill values from standards the owner supplied; no number here is invented."""

from __future__ import annotations

from pathlib import Path

import pytest

from harness_design_studio.cli.main import main
from harness_design_studio.core import configcheck, standard_profiles, templates
from harness_design_studio.core.io.loader import load_project


def _project(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    templates.create_project(folder, "first-steps")
    return folder


def test_a_table_of_bundle_factors_replaces_the_single_factor(tmp_path: Path) -> None:
    folder = _project(tmp_path)
    project = load_project(folder).project
    assert "bundle_derating" in {n.key for n in configcheck.missing(project)}
    assert (
        main(["settings", str(folder), "--set", 'derating.bundle_factor_by_count={"1": 1.0}']) == 0
    )  # EXAMPLE
    project = load_project(folder).project
    assert "bundle_derating" not in {n.key for n in configcheck.missing(project)}


def test_a_profile_fill_exits_0_and_lists_what_is_still_missing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = _project(tmp_path)
    assert main(["config", str(folder)]) == 1
    out = capsys.readouterr().out
    names = " | ".join(sorted(standard_profiles.PROFILES))
    assert f"--apply-profile {names}." in out
    name = sorted(standard_profiles.PROFILES)[-1]
    assert main(["config", str(folder), "--apply-profile", name]) == 0
    out = capsys.readouterr().out
    assert "- MISSING" in out and "--apply-profile ecss" not in out.split("value(s) set")[-1]
    assert main(["config", str(folder)]) == 1  # without options: still 1 while values are missing
