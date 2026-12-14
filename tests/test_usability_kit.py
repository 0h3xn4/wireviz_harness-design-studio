# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""REQ-M7-05: the usability kit (`tools/usability_kit.py`) computes the SUS score and the task
success rate correctly and writes the task material for the Workbench tasks of the guide. All
answers here are EXAMPLE data, made up for the test; they hold no personal data."""

from __future__ import annotations

import importlib
import json
import sys
from fractions import Fraction
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"


def kit() -> ModuleType:
    if str(TOOLS) not in sys.path:
        sys.path.insert(0, str(TOOLS))
    return importlib.import_module("usability_kit")


@pytest.mark.parametrize(
    "answers, score",
    [
        ([5, 1] * 5, 100),  # the best answer to each statement
        ([1, 5] * 5, 0),  # the worst
        ([3] * 10, 50),  # neutral
        ([4, 2] * 5, 75),
        ([4, 1, 5, 2, 4, 2, 5, 1, 4, 3], Fraction(165, 2)),  # 33 * 2.5 = 82.5
    ],
)
def test_the_sus_score_is_the_standard_formula(answers: list[int], score: Fraction) -> None:
    assert kit().sus_score(answers) == score


@pytest.mark.parametrize("answers", [[3] * 9, [3] * 9 + [6], [3] * 9 + [0], [3] * 9 + [True]])
def test_a_wrong_sus_answer_is_refused(answers: list[int]) -> None:
    k = kit()
    with pytest.raises(k.KitError):
        k.sus_score(answers)


def table(*rows: str) -> str:
    """A table of answers (EXAMPLE) with the columns of the kit."""
    return ",".join(kit().columns()) + "\n" + "".join(r + "\n" for r in rows)


# Nine tasks: add_connectors, signals, wires, save, check, waive, export, then the block diagram
# tasks open_project and new_harness.
EXAMPLE = table(
    "P01,5,1,5,1,5,1,5,1,5,1,1,1,1,1,1,1,1,,",
    "P02,3,3,3,3,3,3,3,3,3,3,1,1,0,1,1,0,,,",
    "P03,4,2,4,2,4,2,4,2,4,2,1,0,1,1,0,,,,",
)


def test_the_summary_of_example_answers() -> None:
    k = kit()
    s = k.summary(k.read_answers(EXAMPLE))
    assert s["participants"] == 3
    assert s["sus"] == {"P01": 100, "P02": 50, "P03": 75}
    assert s["sus_mean"] == 75
    assert s["tasks"]["add_connectors"] == {"tried": 3, "success": 3, "rate": 1}
    assert s["tasks"]["signals"] == {"tried": 3, "success": 2, "rate": 2 / 3}
    assert s["tasks"]["waive"] == {"tried": 2, "success": 1, "rate": 0.5}
    assert s["tasks"]["export"] == {"tried": 1, "success": 1, "rate": 1}
    assert s["success_rate"] == 7 / 9  # 14 successes in 18 tries
    text = k.summary_text(s)
    assert "Mean SUS score: 75" in text and "signals: 2 of 3 (66.7 %)" in text


def test_a_task_that_nobody_tried_has_no_rate() -> None:
    k = kit()
    s = k.summary(k.read_answers(table("P01,3,3,3,3,3,3,3,3,3,3,1,,,,,,,,")))
    assert s["tasks"]["signals"] == {"tried": 0, "success": 0, "rate": None}
    assert s["success_rate"] == 1
    assert "signals: 0 of 0 (not tried)" in k.summary_text(s)


@pytest.mark.parametrize(
    "text, message",
    [
        (table("Jane Doe,3,3,3,3,3,3,3,3,3,3,1,1,1,1,1,1,1,1,1"), "a code such as P01, not a name"),
        (table("P01,3,3,3,3,3,3,3,3,3,7,1,1,1,1,1,1,1,1,1"), "row 2, sus_10: give a whole number"),
        (table("P01,3,3,3,3,3,3,3,3,3,3,2,1,1,1,1,1,1,1,1"), "row 2, task_add_connectors: give 1"),
        (table("P01,3,3,3,3,3,3,3,3,3,3,1,1,1,1,1,1,1,1,2"), "row 2, task_new_harness: give 1"),
        (table("P01,3,3,3,3,3,3,3,3,3,3,1,1,1,1,1,1,1,1"), "row 2: give exactly 20 cells"),
        (
            table(
                "P01,3,3,3,3,3,3,3,3,3,3,1,1,1,1,1,1,1,1,1",
                "P01,3,3,3,3,3,3,3,3,3,3,1,1,1,1,1,1,1,1,1",
            ),
            "the participant P01 is in two rows",
        ),
        ("participant,email\nP01,x\n", "give exactly participant, sus_1"),
        (table(), "the table holds no answers"),
    ],
)
def test_a_wrong_table_is_refused_with_its_row(text: str, message: str) -> None:
    k = kit()
    with pytest.raises(k.KitError, match=message):
        k.read_answers(text)


def test_the_command_scores_a_table(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    k = kit()
    answers = tmp_path / "answers.csv"
    answers.write_text(EXAMPLE, encoding="utf-8")
    assert k.main(["score", str(answers), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["sus_mean"] == 75
    answers.write_text(table("Jane,3,3,3,3,3,3,3,3,3,3,1,1,1,1,1,1,1,1,1"), encoding="utf-8")
    assert k.main(["score", str(answers)]) == 2
    assert "not a name" in capsys.readouterr().err


def test_the_sheets_follow_the_workbench_tasks_of_the_guide(tmp_path: Path) -> None:
    k = kit()
    files = k.write_sheets(tmp_path / "kit")
    assert [f.name for f in files] == ["tasks.md", "moderator.md", "answers.csv"]
    tasks = files[0].read_text(encoding="utf-8")
    moderator = files[1].read_text(encoding="utf-8")
    guide = (ROOT / "docs" / "GETTING_STARTED.md").read_text(encoding="utf-8")
    assert [t.part for t in k.TASKS] == ["A"] * 7 + ["C"] * 2
    for n, t in enumerate(k.TASKS, start=1):
        part = k.guide_part(guide, t.part)
        assert part.startswith(f"## Part {t.part}:")
        assert f"\n### {t.heading}\n" in part, t.heading  # a task of its part of the guide
        assert f"## Task {n}: {t.heading}\n\n{t.goal}\n" in tasks
        assert f"## Task {n}: {t.heading} (`task_{t.id}`)" in moderator
        assert t.success in moderator
    assert "Click **Wire** (W)." in moderator and "Click **Wire**" not in tasks  # no solutions
    assert "1. Click **Export** (Ctrl+E)." in moderator
    assert "2. Select `project/`." in moderator  # the block diagram tasks of Part C
    assert "Part C, *Build the harnesses from the diagram (AIT)*" in moderator
    for statement in k.SUS_STATEMENTS:
        assert statement in moderator
    assert files[2].read_text(encoding="utf-8") == ",".join(k.columns()) + "\n"
    with pytest.raises(k.KitError):  # an empty table: nothing to score
        k.read_answers(files[2].read_text(encoding="utf-8"))


def test_a_task_heading_missing_from_the_guide_is_found() -> None:
    k = kit()
    with pytest.raises(k.KitError, match="no task heading '### Fly to the moon'"):
        k.guide_steps("## Part A\n\n### Start\n\n1. Go.\n", "Fly to the moon")
