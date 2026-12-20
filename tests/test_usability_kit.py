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
from typing import Any

import pytest
import yaml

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


# ---- the AIT day and the SE day (roadmap R124) --------------------------------------------------

FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


def test_the_days_hold_the_tasks_of_the_audit_days() -> None:
    """R-USE-02: the kit has three sets of tasks; the two days follow the AIT day "a change after
    delivery" and the SE keyboard day of the human-factors audit, each task with a start state,
    a criterion of success, what to watch for and reference steps from the guide."""
    k = kit()
    assert [x.key for x in k.KITS] == ["workbench", "ait-day", "se-day"]
    assert k.WORKBENCH.tasks == k.TASKS
    assert [t.id for t in k.AIT_KIT.tasks] == [
        "ait_open",
        "ait_change",
        "ait_check",
        "ait_record",
        "ait_pigtail",
        "ait_pdf",
        "ait_project",
        "ait_report",
    ]
    assert [t.id for t in k.SE_KIT.tasks] == [
        "se_unit",
        "se_link",
        "se_reqs",
        "se_trace",
        "se_highlight",
        "se_changed",
        "se_review",
    ]
    ids = [t.id for x in k.KITS for t in x.tasks]
    assert len(ids) == len(set(ids))  # a table of answers names its set by its columns
    guide = (ROOT / "docs" / "GETTING_STARTED.md").read_text(encoding="utf-8")
    for t in (*k.AIT_KIT.tasks, *k.SE_KIT.tasks):
        assert t.title and t.goal and t.start and t.success and t.watch, t.id
        for part, heading, lead in t.sections():
            steps = k.guide_steps(guide, heading, part, lead)
            assert any(s.startswith("1. ") for s in steps), (t.id, heading)
            if lead:
                assert steps[0] == lead and all(s[0].isdigit() for s in steps[1:]), t.id


def test_the_day_sheets_are_written_with_their_prefix(tmp_path: Path) -> None:
    """R-USE-03: `sheets` writes the task sheet, the moderator sheet and the table of answers of
    each day with its own prefix; the participant reads goals only, the moderator the setup of
    the flatsat copy, the criteria, what to watch for and the steps of the guide."""
    k = kit()
    files = k.write_sheets(tmp_path, kit=k.AIT_KIT)
    assert [f.name for f in files] == [
        "ait-day-tasks.md",
        "ait-day-moderator.md",
        "ait-day-answers.csv",
    ]
    tasks, moderator, answers = (f.read_text(encoding="utf-8") for f in files)
    assert tasks.startswith("# Usability test of the Workbench, an AIT day")
    assert "## Task 1: Open a delivered harness\n" in tasks
    assert "Ctrl+P" not in tasks and "Suggest from Git" not in tasks  # no solutions
    assert "## Before the session" in moderator and "git tag delivered-1" in moderator
    assert "export --project . --pdf --overview-pdf -o out" in moderator
    assert "`python tools/usability_kit.py score ait-day-answers.csv`" in moderator
    for n, t in enumerate(k.AIT_KIT.tasks, start=1):
        assert f"## Task {n}: {t.title}\n\n{t.goal}\n" in tasks
        assert f"## Task {n}: {t.title} (`task_{t.id}`)" in moderator
        assert f"- Watch for: {t.watch}" in moderator
    assert "1. Select **Edit > Go to…** (`Ctrl+P`)." in moderator
    assert "Part A, *Correct or waive a warning*" in moderator  # a second section of a task
    assert "To give the length the bench cuts those leads to:" in moderator
    assert "Apply pigtail colours" not in moderator  # only the list under the lead line
    assert "asks when:" not in moderator  # a line that leads into bullets is no step
    assert answers == ",".join(k.columns(k.AIT_KIT.tasks)) + "\n"

    se = k.write_sheets(tmp_path, kit=k.SE_KIT)
    tasks, moderator = (f.read_text(encoding="utf-8") for f in se[:2])
    assert "Work with the keyboard only" in tasks and "say *mouse*" in tasks
    assert "git tag review-1" in moderator and "with the keyboard alone" in moderator
    assert "Press `Ctrl+Shift+L`" in moderator and "1. Press `Ctrl+1`" in moderator


def test_the_command_writes_every_set_or_one(tmp_path: Path) -> None:
    k = kit()
    assert k.main(["sheets", str(tmp_path / "all")]) == 0
    names = sorted(p.name for p in (tmp_path / "all").iterdir())
    assert len(names) == 9 and "tasks.md" in names and "se-day-answers.csv" in names
    assert k.main(["sheets", str(tmp_path / "se"), "--kit", "se-day"]) == 0
    assert sorted(p.name for p in (tmp_path / "se").iterdir()) == [
        "se-day-answers.csv",
        "se-day-moderator.md",
        "se-day-tasks.md",
    ]


def test_a_table_of_answers_is_scored_by_its_own_set(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """R-USE-04: `score` finds the set of tasks of a table by its columns, and refuses another
    heading row with the columns of the set that it comes closest to."""
    k = kit()
    head = ",".join(k.columns(k.SE_KIT.tasks))
    answers = tmp_path / "se-day-answers.csv"
    answers.write_text(
        head + "\nP01,4,2,4,2,4,2,4,2,4,2,1,0,1,1,1,1,1\nP02,3,3,3,3,3,3,3,3,3,3,1,0,1,1,1,0,\n",
        encoding="utf-8",
    )
    assert k.main(["score", str(answers), "--json"]) == 0
    s = json.loads(capsys.readouterr().out)
    assert s["kit"] == "se-day" and s["sus_mean"] == 62.5
    assert s["tasks"]["se_link"] == {"tried": 2, "success": 0, "rate": 0}
    assert s["tasks"]["se_review"] == {"tried": 1, "success": 1, "rate": 1}
    assert s["success_rate"] == 10 / 13
    assert k.main(["score", str(answers)]) == 0
    assert capsys.readouterr().out.startswith("Tasks: se-day\nParticipants: 2\n")
    answers.write_text(head.replace("task_se_review", "task_se_pdf") + "\n", encoding="utf-8")
    assert k.main(["score", str(answers)]) == 2
    err = capsys.readouterr().err
    assert "give exactly participant, sus_1" in err and "task_se_review" in err
    assert "se-day-answers.csv" in err


def test_a_lead_line_takes_only_its_list() -> None:
    k = kit()
    guide = (
        "## Part A\n\n### Do it\n\nTo start:\n\n1. Go.\n2. Stop.\n\nTo end:\n\n1. Sleep.\n\n"
        "It asks when:\n\n- a thing\n"
    )
    assert k.guide_steps(guide, "Do it") == [
        "To start:",
        "1. Go.",
        "2. Stop.",
        "To end:",
        "1. Sleep.",
    ]
    assert k.guide_steps(guide, "Do it", lead="To end:") == ["To end:", "1. Sleep."]
    with pytest.raises(k.KitError, match="no line 'To fly:'"):
        k.guide_steps(guide, "Do it", lead="To fly:")


def test_the_days_fit_the_flatsat_example() -> None:
    """R-USE-05: the days use only the flatsat example, and what their tasks and criteria name
    is there: a change of the example that breaks a task fails here first."""
    k = kit()
    for x in (k.AIT_KIT, k.SE_KIT):
        assert "select `flatsat/`" in "\n".join(x.setup)

    def load(name: str) -> Any:
        return yaml.safe_load((FLATSAT / name).read_text(encoding="utf-8"))

    w201, meta201 = load("W201.yml"), load("W201.meta.yaml")
    w1, w2 = w201["cables"]["W1"], w201["cables"]["W2"]
    assert w1["colors"][2] == "BK" and [w2["length"], w2["length_unit"]] == [0.1, "m"]
    assert {"SAS_OUT": [4]} in w201["connections"][1] and {"W1": [3]} in w201["connections"][1]
    assert w201["connectors"]["SAS_OUT"]["pinlabels"][3] == "RTN_SA"
    colours = json.loads((FLATSAT / "config" / "colours.json").read_text(encoding="utf-8"))
    assert colours["signal_colours"]["RTN_*"] == ["BK"]  # BU gives wire-colour (ait_check)
    assert [c["version"] for c in meta201["changes"]] == ["SV001", "SV002"]  # next: SV003
    plan = json.loads((FLATSAT / "config" / "plan.json").read_text(encoding="utf-8"))
    assert plan["change_version"] == "SV{n:03}"
    assert load("W104.meta.yaml")["connectors"]["ADCS_J2"]["pigtail_length"] == "150 mm"
    assert len(list(FLATSAT.glob("W*.yml"))) == 14  # ait_project: all 14 harnesses current

    blocks = load("system.blocks.yaml")
    assert "Avionics" in blocks["subsystems"] and "GPS" not in blocks["blocks"]
    assert "OBC" in blocks["blocks"]
    links = blocks["interfaces"]
    assert sum(1 for i in links if i["type"] == "power") == 8 and len(links) == 16
    if8 = next(i for i in links if i["id"] == "IF-8")
    assert if8["reqs"] == ["REQ-FS-030"] and if8["name"] == "RS422 TM/TC"
    builders = [p.name for p in FLATSAT.glob("W*.meta.yaml") if "IF-8" in p.read_text("utf-8")]
    assert builders == ["W105.meta.yaml"]
    reqs = (FLATSAT / "config" / "requirements.csv").read_text(encoding="utf-8")
    assert "\nREQ-FS-001," in reqs and "\nREQ-FS-030," in reqs
