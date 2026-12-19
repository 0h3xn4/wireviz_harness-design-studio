# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 5, batch J2 (HF5-05): `drc --project` and `export --project` give one
output state (one function): a filled plan alone is `current` with a note on its written
results, `stale` (an input changed) is shown before `modified`, and the written results of a
plan say "(harness changed since this plan)" when the harness changed after the export that
wrote the plan, in the status table and in the trace matrix. EXAMPLE data only."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from test_plan_results import edit_test_sheet

from hds.export import export_harness
from hds.project_export import list_project
from hds.project_status import CURRENT, MODIFIED, STALE, output_state, read_status

FIXTURES = Path(__file__).resolve().parent / "fixtures"
pytestmark = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")
CHANGED = "harness changed since this plan"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """bench.yml exported into its folder, with two written results in its plan."""
    folder = tmp_path / "project"
    folder.mkdir()
    for name in ("bench.yml", "bench.meta.yaml"):
        shutil.copy(FIXTURES / name, folder / name)
    export_harness(folder / "bench.yml", folder)
    edit_test_sheet(folder / "bench.ods", ["PASS", "PASS"])
    return folder


def _row(folder: Path):  # type: ignore[no-untyped-def]
    return next(h for h in read_status(folder).rows if h.file == "bench.yml")


def _item(folder: Path):  # type: ignore[no-untyped-def]
    return next(i for i in list_project(folder).items if i.file == "bench.yml")


def test_a_filled_plan_alone_is_current_in_both_commands(project: Path) -> None:
    row, item = _row(project), _item(project)
    assert row.outputs == CURRENT and item.state == CURRENT
    assert any("plan holds 2 written test result" in n for n in row.notes)
    assert row.tests is not None and CHANGED not in row.tests.text()


def test_stale_is_shown_before_modified_and_the_results_say_the_harness_changed(
    project: Path,
) -> None:
    yml = project / "bench.yml"
    yml.write_text(yml.read_text(encoding="utf-8") + "# a later change\n", encoding="utf-8")
    svg = project / "bench.svg"
    svg.write_text(svg.read_text(encoding="utf-8") + "<!-- by hand -->", encoding="utf-8")
    row, item = _row(project), _item(project)
    assert row.outputs == STALE and item.state == STALE
    assert any("bench.svg" in n for n in row.notes)  # the change by hand is still named
    assert row.tests is not None and row.tests.text().endswith(f"({CHANGED})")
    assert row.tests.to_dict()["harness_changed"] is True


def test_one_function_gives_the_state(project: Path) -> None:
    from hds.adapter import load_harness

    svg = project / "bench.svg"
    svg.write_text(svg.read_text(encoding="utf-8") + "<!-- by hand -->", encoding="utf-8")
    state = output_state(load_harness(project / "bench.yml"), project)
    assert state.state == MODIFIED and state.filled == 2
    assert "bench.ods" in state.changed and "bench.svg" in state.changed
