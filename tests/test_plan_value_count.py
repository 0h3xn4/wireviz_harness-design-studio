# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The count of the values to fill in without the whole plan (roadmap R231, LAG2-08): the head
of the System tab and the harness list count `to fill in` cells of each harness in the
background, 30 to 45 s after a project of 400 harnesses opened. `count_values` now makes only
the sheets whose cells count, the harness sheet without what only the plan file needs, and
names no item; the count stays the number of `plan_values` for every harness."""

from __future__ import annotations

from pathlib import Path

import pytest
from project_generator import Size, write

from hds.adapter import HarnessView, load_harness
from hds.ods.plan import plan_value_count, plan_values
from hds.open_values import count_values

ROOT = Path(__file__).resolve().parents[1]
SOURCES = (ROOT / "tests" / "fixtures", ROOT / "src" / "hds" / "examples")


def _config(yml: Path) -> Path | None:
    """The `config/` folder of the project of `yml`, if any (the nearest one above it)."""
    return next((p / "config" for p in (yml.parent, *yml.parents) if (p / "config").is_dir()), None)


def _views(folders: tuple[Path, ...]) -> list[tuple[Path, HarnessView]]:
    out = []
    for folder in folders:
        for yml in sorted(folder.rglob("*.yml")):
            try:
                out.append((yml, load_harness(yml, config_dir=_config(yml))))
            except Exception:  # not a harness of HDS (a broken input of a rule test)
                continue
    return out


def test_the_count_is_the_number_of_plan_values_of_every_test_harness() -> None:
    """R-PERF-85: the fixtures and the examples (pigtail leads, workmanship references, boxes,
    the 5.3 layout): the same count as the values of the plan, for each harness."""
    views = _views(SOURCES)
    assert len(views) > 40
    differ = [
        (yml.relative_to(ROOT).as_posix(), len(plan_values(view)), plan_value_count(view))
        for yml, view in views
        if plan_value_count(view) != len(plan_values(view))
    ]
    assert differ == []
    assert sum(count_values(view) for _, view in views) > 0


@pytest.mark.parametrize(
    "size",
    [Size(blocks=6, subsystems=2, harnesses=9, pairs=2, open=1), Size()],
    ids=["small", "default"],
)
def test_the_count_is_the_number_of_plan_values_in_generated_projects(
    tmp_path: Path, size: Size
) -> None:
    """R-PERF-85: the harnesses of a generated project (inline pairs, open links, plans): the
    same counts."""
    write(tmp_path, size)
    for yml in sorted(tmp_path.glob("*.yml")):
        view = load_harness(yml, config_dir=tmp_path / "config")
        assert count_values(view) == len(plan_values(view)), yml.name
