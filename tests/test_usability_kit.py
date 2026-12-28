# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""REQ-M7-05: the usability kit (`tools/usability_kit.py`) computes the SUS score and the task
success rate correctly and writes the task material for the Workbench tasks of the guide. All
answers here are EXAMPLE data, made up for the test; they hold no personal data."""

from __future__ import annotations

import importlib
import json
import re
import sys
from fractions import Fraction
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest import mock

import pytest
import yaml
from test_plan_results import edit_test_sheet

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
        "ait_retest",
        "ait_retest_all",
        "ait_signal",
        "ait_part",
        "ait_yaml",
        "ait_fill",
        "ait_graphviz",
    ]
    assert [t.id for t in k.SE_KIT.tasks] == [
        "se_unit",
        "se_link",
        "se_reqs",
        "se_trace",
        "se_highlight",
        "se_changed",
        "se_review",
        "se_rename",
        "se_project",
        "se_boundary",
        "se_propose",
        "se_category",
        "se_team_goals",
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
    assert "export --project . --pdf -o out" in moderator  # no overview yet (HF8-15)
    assert "`python usability_kit.py score ait-day-answers.csv`" in moderator  # bundle or tools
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
        head
        + "\nP01,4,2,4,2,4,2,4,2,4,2,1,0,1,1,1,1,1,1,1,0,,,"
        + "\nP02,3,3,3,3,3,3,3,3,3,3,1,0,1,1,1,0,,,,,,,\n",
        encoding="utf-8",
    )
    assert k.main(["score", str(answers), "--json"]) == 0
    s = json.loads(capsys.readouterr().out)
    assert s["kit"] == "se-day" and s["sus_mean"] == 62.5
    assert s["tasks"]["se_link"] == {"tried": 2, "success": 0, "rate": 0}
    assert s["tasks"]["se_review"] == {"tried": 1, "success": 1, "rate": 1}
    assert s["tasks"]["se_boundary"] == {"tried": 1, "success": 0, "rate": 0}
    assert s["success_rate"] == 12 / 16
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
    assert blocks["blocks"]["TRX"]["notes"]  # the moderator changes them (se_changed)
    links = blocks["interfaces"]
    assert sum(1 for i in links if i["type"] == "power") == 8 and len(links) == 16
    if8 = next(i for i in links if i["id"] == "IF-8")
    assert if8["reqs"] == ["REQ-FS-030"] and if8["name"] == "RS422 TM/TC"
    builders = [p.name for p in FLATSAT.glob("W*.meta.yaml") if "IF-8" in p.read_text("utf-8")]
    assert builders == ["W105.meta.yaml"]
    reqs = (FLATSAT / "config" / "requirements.csv").read_text(encoding="utf-8")
    assert "\nREQ-FS-001," in reqs and "\nREQ-FS-030," in reqs


# ---- human factors audit 8, batch N4: the tasks discriminate, the guide's keyboard steps -------


def _steps_of(task: Any) -> list[str]:
    k = kit()
    guide = (ROOT / "docs" / "GETTING_STARTED.md").read_text(encoding="utf-8")
    return [s for p, h, lead in task.sections() for s in k.guide_steps(guide, h, p, lead)]


def test_no_reference_step_of_the_se_day_needs_the_mouse() -> None:
    """HF8-04: the SE day is by keyboard only, so no reference step asks for a Ctrl+click or a
    drag, and a step that names a click names a key too. To link two blocks: Tab, Ctrl+Space
    keeps the first in the selection, Tab to the second, Ctrl+Shift+L (the keys of
    block_editor_actions)."""
    k = kit()
    for t in k.SE_KIT.tasks:
        for step in _steps_of(t):
            assert not re.search(r"(Ctrl|Shift)\+click|\bdrag", step), (t.id, step)
            if "click" in step:
                assert re.search(r"Enter|Tab|Ctrl\+|`[A-Z]`", step), (t.id, step)
    link = next(t for t in k.SE_KIT.tasks if t.id == "se_link")
    text = "\n".join(_steps_of(link))
    assert "Ctrl+Space" in text and "Keep in selection" in text and "Tab" in text
    assert text.index("Ctrl+Space") < text.index("Ctrl+Shift+L")
    assert "2 selected" in text


def test_the_trace_task_names_the_harness_row() -> None:
    """HF8-17: on the System tab Go to lists the link of a requirement before its harness, so the
    reference steps of the trace task say to press Down to the harness row before Enter."""
    k = kit()
    trace = next(t for t in k.SE_KIT.tasks if t.id == "se_trace")
    text = "\n".join(_steps_of(trace))
    assert "Down" in text and "harness W105" in text


def test_the_criteria_are_not_true_at_the_start() -> None:
    """HF8-15, HF8-33, HF8-34: what the moderator checks can only come from the participant's
    work. The AIT delivery writes no connection overview (task 7 asks for one); the check task
    does not count the release line, which says no blocker before the waiver; the SE review task
    asks for a change the moderator made after the tag, which only the highlight shows."""
    k = kit()
    tasks = {t.id: t for x in k.KITS for t in x.tasks}
    setup = "\n".join(k.AIT_SETUP)
    assert "overview.pdf" in tasks["ait_project"].success
    assert "--overview-pdf" not in setup and "--pdf" in setup
    assert "no blocker" not in tasks["ait_check"].success
    assert (
        "warning" in tasks["ait_check"].goal and "ready for release" not in tasks["ait_check"].goal
    )
    se_setup = "\n".join(k.SE_SETUP)
    assert se_setup.index("git tag review-1") < se_setup.index("TRX")
    changed = tasks["se_changed"]
    assert "TRX" in changed.success and "TRX" in changed.start and "TRX" not in changed.goal
    assert "outlined (added or changed)" in changed.success and "as added" not in changed.success


def test_the_unit_task_says_where_the_subsystem_comes_from() -> None:
    """HF8-35: a new unit is put in the frame at the middle of the view, so the Subsystem already
    shows that frame; the step says so and that the arrow keys change it, and the moderator
    maximises the window so that every session starts alike."""
    k = kit()
    unit = next(t for t in k.SE_KIT.tasks if t.id == "se_unit")
    text = "\n".join(_steps_of(unit))
    assert "shows the frame" in text and "arrow keys change it" in text
    assert "aximise" in "\n".join(k.SE_SETUP)
    assert "left empty" not in unit.watch


def test_change_a_wire_promises_what_find_and_the_inspector_do() -> None:
    """HF8-16: the wire Inspector has no Signal field, and Find finds a wire by its name or
    colour; a signal finds the pins at its ends and, since N12 (D5), the wire between them."""
    k = kit()
    change = next(t for t in k.AIT_KIT.tasks if t.id == "ait_change")
    steps = [s for s in _steps_of(change) if s[0].isdigit()]
    assert "**Signal**" not in steps[1] and "**Colour**" in steps[1]
    assert "`W1:3`" in steps[0] and "finds it by its signal" not in steps[0]
    assert "pins at its ends" in steps[0]
    assert "`Wire W1:3  RTN_SA  SAS_OUT:4 - PCDU_J7:3`" in steps[0]  # the row Find lists (N12)
    assert "below them the wire W1:3" in change.watch


def _se_table(*rows: str, sep: str = ",") -> str:
    """A table of answers of the SE day; a row that stops after the first tasks gets blank cells
    (not tried) for the tasks after them."""
    columns = kit().columns(kit().SE_KIT.tasks)
    head = sep.join(columns)
    full = [r + "," * (len(columns) - 1 - r.count(",")) for r in rows]
    return head + "\r\n" + "".join(r.replace(",", sep) + "\r\n" for r in full)


def test_a_semicolon_table_is_scored(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """HF8-36: a spreadsheet in a German locale saves the table with semicolons (and a BOM and
    CRLF); it is scored as the same table with commas."""
    k = kit()
    answers = tmp_path / "se-day-answers.csv"
    answers.write_bytes(
        b"\xef\xbb\xbf" + _se_table("P02,4,2,4,2,4,2,4,2,4,2,1,1,1,1,1,1,1", sep=";").encode()
    )
    assert k.main(["score", str(answers), "--json"]) == 0
    s = json.loads(capsys.readouterr().out)
    assert s["kit"] == "se-day" and s["sus"] == {"P02": 75} and s["success_rate"] == 1


def test_wrong_columns_name_the_kit_of_the_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """HF8-36: when the columns match no kit, the message names the columns of the kit that the
    file name asks for (se-day-answers.csv), else of the kit nearest by its columns; a heading
    that shares no column with any kit names all three answer files."""
    k = kit()
    answers = tmp_path / "se-day-answers.csv"
    answers.write_text("participant;sus_1;task_x\nP01;3;1\n", encoding="utf-8")
    assert k.main(["score", str(answers)]) == 2
    err = capsys.readouterr().err
    assert "task_se_review" in err and "se-day-answers.csv" in err
    assert "task_add_connectors" not in err
    other = tmp_path / "mine.csv"
    other.write_text("who,what\nP01,1\n", encoding="utf-8")
    assert k.main(["score", str(other)]) == 2
    err = capsys.readouterr().err
    assert "answers.csv" in err and "ait-day-answers.csv" in err and "se-day-answers.csv" in err


def test_a_blank_sus_answer_leaves_the_tasks_scored(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """HF8-37 (D8): the tasks of every row are scored; the SUS only of the rows with all ten
    answers, and a note names each row without a SUS score and its blank answers. A wrong
    answer is still refused."""
    k = kit()
    text = _se_table(
        "P01,,,,,,,,,,,1,0,1,,,,",  # left before the questionnaire
        "P02,4,2,4,2,4,2,4,2,4,2,1,1,1,1,1,1,1",
        "P03,4,2,4,,4,2,4,2,4,2,0,1,,,,,",  # skipped one statement
    )
    res = k.read_answers(text, k.SE_KIT.tasks)
    s = k.summary(res, k.SE_KIT.tasks)
    assert s["sus"] == {"P02": 75} and s["sus_mean"] == 75
    assert s["sus_not_scored"] == {"P01": "sus_1 to sus_10 blank", "P03": "sus_4 blank"}
    assert s["tasks"]["se_unit"] == {"tried": 3, "success": 2, "rate": 2 / 3}
    assert s["tasks"]["se_link"] == {"tried": 3, "success": 2, "rate": 2 / 3}
    out = k.summary_text(s)
    assert "Mean SUS score: 75 (1 of 3 participants gave all ten answers)" in out
    assert "P03: SUS not scored (sus_4 blank)" in out
    rows = k.read_answers(_se_table("P01,,,,,,,,,,,1,,,,,,"), k.SE_KIT.tasks)
    none = k.summary(rows, k.SE_KIT.tasks)
    assert none["sus_mean"] is None and "Mean SUS score: none" in k.summary_text(none)
    with pytest.raises(k.KitError, match="row 2, sus_4: give a whole number from 1 to 5"):
        k.read_answers(_se_table("P01,4,2,4,6,4,2,4,2,4,2,1,,,,,,"), k.SE_KIT.tasks)
    answers = tmp_path / "se-day-answers.csv"
    answers.write_text(text, encoding="utf-8")
    assert k.main(["score", str(answers)]) == 0
    assert "P01: SUS not scored" in capsys.readouterr().out


def test_the_moderator_sheet_says_the_sus_needs_all_ten_answers(tmp_path: Path) -> None:
    """HF8-37: the sheet says that a SUS score needs all ten answers and that a missing answer
    is left blank, never made up."""
    k = kit()
    moderator = k.moderator_sheet(
        (ROOT / "docs" / "GETTING_STARTED.md").read_text(encoding="utf-8"), k.SE_KIT
    )
    assert (
        "needs all ten answers" in moderator and "never" in moderator.split("System Usability")[1]
    )


def test_the_moderator_sheet_needs_no_repository(tmp_path: Path) -> None:
    """R-USE-08: the moderator sheet scores with the script beside it (the usability-kit folder
    of the release bundle, or tools of the repository) and names the guide as the Workbench and
    the PDFs show it, not as a file of the repository (FU-04)."""
    k = kit()
    guide = (ROOT / "docs" / "GETTING_STARTED.md").read_text(encoding="utf-8")
    for one in k.KITS:
        moderator = k.moderator_sheet(guide, one)
        flat = " ".join(moderator.split())
        assert "python tools/usability_kit.py" not in flat
        assert f"`python usability_kit.py score {one.file('answers.csv')}`" in flat
        assert "`usability-kit` of the release bundle, or `tools` of the repository" in flat
        assert "Help > User manual" in flat
        assert "docs/GETTING_STARTED.md" not in moderator
        assert "Reference steps (Getting started, Part " in moderator


def test_the_kit_of_the_bundle_holds_every_sheet_and_says_how_to_score() -> None:
    """R-USE-07: bundle_files gives the three files of every set, the same text as `sheets`
    writes; the README of the folder names each file and the score line."""
    k = kit()
    guide = (ROOT / "docs" / "GETTING_STARTED.md").read_text(encoding="utf-8")
    files = k.bundle_files(guide)
    assert len(files) == 9
    for one in k.KITS:
        for name, body in k.sheet_files(guide, one).items():
            assert files[name] == body
    readme = k.bundle_readme("6.99.0")
    assert readme.startswith("Harness Design Studio 6.99.0: usability kit\n")
    for name in [*files, "usability_kit.py"]:
        assert name in readme, name
    assert "python usability_kit.py score ait-day-answers.csv" in readme
    assert "never names" in readme


def test_sheets_without_the_guide_says_why(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-USE-08: `sheets` from the script of the bundle (no guide beside it) stops with code 2
    and says that the sheets of the bundle are written already."""
    k = kit()
    monkeypatch.setattr(k, "GUIDE", tmp_path / "docs" / "GETTING_STARTED.md")
    monkeypatch.setattr(k.write_sheets, "__defaults__", (k.GUIDE, k.WORKBENCH))
    assert k.main(["sheets", str(tmp_path / "out")]) == 2
    err = capsys.readouterr().err
    assert "is not here" in err and "written already" in err and "usability-kit" in err
    assert not (tmp_path / "out").exists()


# ---- R195: tasks for the features since 6.37.0 ----------------------------------------------


def _sheet(one: Any) -> str:
    return kit().moderator_sheet((ROOT / "docs" / "GETTING_STARTED.md").read_text("utf-8"), one)


def test_the_days_hold_the_tasks_of_the_features_since_6_37() -> None:
    """R-USE-10: the AIT day gets the retest after a rework, the project retest, a signal in every
    harness, where a part is used and a file with words that YAML reads otherwise; the SE day
    (keyboard only) the rename of a signal, the changes of the whole project and the boundary of
    a subsystem. Each copies its own list of steps of the guide: a section with two lists gives
    each task only the list under its lead line."""
    k = kit()
    tasks = {t.id: t for x in k.KITS for t in x.tasks}
    assert tasks["ait_retest"].heading == "Repeat the tests after a rework"
    assert tasks["ait_retest_all"].heading == "Write the project report"
    assert tasks["ait_signal"].lead == tasks["ait_part"].lead == k.GOTO_EVERY
    assert tasks["ait_open"].lead == tasks["se_trace"].lead == k.GOTO_OPEN
    assert tasks["se_changed"].lead == tasks["se_review"].lead == k.CHANGED_ON_DIAGRAM
    assert tasks["se_project"].lead.startswith("To list the changes of the whole project")
    assert tasks["se_rename"].lead == "To rename it in the Workbench, also by keyboard:"
    open_steps = "\n".join(_steps_of(tasks["ait_open"]))
    assert "+BAT" not in open_steps and "harness W105" in open_steps
    signal = "\n".join(_steps_of(tasks["ait_signal"]))
    assert "`Signal +BAT · W202 (Bench) W1:1 · BATSIM OUT 1 → BOB J1 1`" in signal
    assert "`Part EX-DS09S-BS · W101 (Flatsat) OBC_J1 (connector)`" in signal
    assert "Changes in the project since" not in "\n".join(_steps_of(tasks["se_changed"]))
    project = "\n".join(_steps_of(tasks["se_project"]))
    assert "Changes in the project since" in project and "Highlight" not in project
    retest = "\n".join(_steps_of(tasks["ait_retest"]))
    assert "`Against W203.ods: 1 new, 2 changed, 1 gone, 1 unchanged tests.`" in retest
    assert "**From** or **To** on the **Wires** tab" in retest
    ait, se = _sheet(k.AIT_KIT), _sheet(k.SE_KIT)
    assert "## Task 13: Open a file written by hand (`task_ait_yaml`)" in ait
    assert "## Task 10: Give the payload team its interfaces (`task_se_boundary`)" in se
    assert "On the command line:" not in se  # no line that leads into no list


def test_the_new_keyboard_steps_name_their_keys() -> None:
    """R-USE-11: the reference steps of the new SE tasks say which keys do it (the menus by
    Alt+E, Alt+F; Tab to a field or a button, Enter to list, Space to press a button), as the
    keyboard probe of R195 did them in the Workbench."""
    k = kit()
    tasks = {t.id: t for t in k.SE_KIT.tasks}
    rename = "\n".join(_steps_of(tasks["se_rename"]))
    assert "`Alt+E` opens **Edit**" in rename and "press Tab" in rename
    assert (
        "push Enter (**List places**)" in rename and "Tab to **Rename** and press Space" in rename
    )
    project = "\n".join(_steps_of(tasks["se_project"]))
    assert "`Alt+F` opens **File**" in project and "Press Tab twice to **Since**" in project
    assert "push Enter (**List changes**)" in project
    assert "Tab to **Export…** and press Space" in project
    boundary = _steps_of(tasks["se_boundary"])
    assert "Across the boundary of…" in boundary[0] and "push Enter" in boundary[0]


def test_the_new_tasks_fit_the_flatsat_example() -> None:
    """R-USE-12: what the new tasks and criteria name is in the flatsat example: +BAT on the
    wires W1:1 of W202 and W203 only, the sockets EX-DS09S-BS on six connectors of W101 to
    W103, the free pin 2 of PCDU_J8 in W203, the camera alone in the subsystem Payload with the
    links IF-5 and IF-10 across its edge, and the rename of +BAT: 4 labels in 2 harnesses."""
    from hds.signal_rename import plan_rename

    k = kit()

    def load(name: str) -> Any:
        return yaml.safe_load((FLATSAT / name).read_text(encoding="utf-8"))

    harnesses = {p.stem: load(p.name) for p in sorted(FLATSAT.glob("W*.yml"))}
    with_bat = {
        name: [c for c, d in h["connectors"].items() if "+BAT" in d.get("pinlabels", [])]
        for name, h in harnesses.items()
    }
    assert {n: c for n, c in with_bat.items() if c} == {
        "W202": ["BATSIM_OUT", "BOB_J1"],
        "W203": ["BOB_J2", "PCDU_J8"],
    }
    w203 = harnesses["W203"]
    assert w203["connectors"]["PCDU_J8"]["pinlabels"] == ["+BAT", "", "RTN_BAT"]  # pin 2 free
    assert w203["connections"] == [
        [{"BOB_J2": [1, 3]}, {"W1": [1, 2]}, {"PCDU_J8": [1, 3]}]
    ]  # RTN_BAT is W1:2 to PCDU_J8:3 (ait_retest moves it to pin 2)
    sockets = sorted(
        (name, c)
        for name, h in harnesses.items()
        for c, d in h["connectors"].items()
        if d.get("mpn") == "EX-DS09S-BS"
    )
    assert sockets == [
        ("W101", "OBC_J1"),
        ("W101", "TRX_J1"),
        ("W102", "ADCS_J1"),
        ("W102", "RW1_J1"),
        ("W103", "CAMERA_J1"),
        ("W103", "PCDU_J4"),
    ]
    part = next(t for t in k.AIT_KIT.tasks if t.id == "ait_part")
    assert all(c in part.success for _, c in sockets) and "EX-DS09S-BS" in part.goal

    blocks = load("system.blocks.yaml")
    inside = {n for n, b in blocks["blocks"].items() if b.get("subsystem") == "Payload"}
    assert inside == {"CAMERA"} and not any(
        s.get("parent") == "Payload" for s in blocks["subsystems"].values() if s
    )
    across = [i["id"] for i in blocks["interfaces"] if (i["from"] in inside) != (i["to"] in inside)]
    assert across == ["IF-5", "IF-10"]  # se_boundary: 2 of 17 links with the GPS link
    assert "2 of 17 links" in next(t for t in k.SE_KIT.tasks if t.id == "se_boundary").watch
    plan = plan_rename(FLATSAT, "+BAT", "+28V_BAT")
    assert plan.summary() == "+BAT -> +28V_BAT: 4 labels in 2 harnesses"
    assert [c.harness for c in plan.changes] == ["W202", "W203"]


def test_the_rework_of_w203_gives_the_tests_that_the_task_names(tmp_path: Path) -> None:
    """R-USE-13: the bench results go where the moderator sheet says (sheet Test, rows 4 to 7,
    columns H and I of the plan of W203), and the rework of the task (W1:2 from PCDU_J8:3 to
    PCDU_J8:2) gives the counts of its criterion: 1 new, 2 changed, 1 gone, 1 unchanged, so 3
    tests to repeat."""
    import shutil

    from hds.adapter import load_harness
    from hds.odf_read import ods_rows
    from hds.ods import read_retest, write_plan

    k = kit()
    folder = tmp_path / "P01-flatsat"
    shutil.copytree(FLATSAT, folder)
    plan = folder / "out" / "W203.ods"
    plan.parent.mkdir()
    write_plan(load_harness(folder / "W203.yml"), plan)
    rows = dict(ods_rows(plan, "Test"))
    assert rows[3][7:9] == ["Result", "Checked by"]  # H and I
    assert [rows[n][6] for n in (4, 5, 6, 7)] == ["continuity"] * 2 + ["isolation"] * 2
    assert 8 not in rows or not any(rows[8])
    setup = " ".join(k.AIT_SETUP)
    assert "*Result* (H) of the four tests on the sheet *Test* (rows 4 to 7)" in setup
    assert "*Checked by* (I)" in setup and "`out/W203.ods`" in setup
    edit_test_sheet(plan, ["pass"] * 4)
    text = (folder / "W203.yml").read_text(encoding="utf-8")
    (folder / "W203.yml").write_text(
        text.replace("  - PCDU_J8: [1, 3]", "  - PCDU_J8: [1, 2]"), encoding="utf-8"
    )
    found = read_retest(load_harness(folder / "W203.yml"), plan)
    assert found.counts_text() == "1 new, 2 changed, 1 gone, 1 unchanged tests"
    assert found.to_repeat == 3
    task = next(t for t in k.AIT_KIT.tasks if t.id == "ait_retest")
    assert "3 tests are to repeat (1 new, 2 changed" in task.success


def test_the_supplier_file_holds_the_words_of_the_task() -> None:
    """R-USE-14: the hand-written relay lead of the setup holds exactly the words of the task
    (the pin label NO read as false, the pin 010 read as 8 in the pins and in the connection),
    Quote them makes 'NO' and 10 of them, and both files parse with upstream WireViz."""
    from hds.adapter import load_harness_text
    from hds.yaml_words import harness_words, quote_conflicts, quoted

    k = kit()
    text = k.SUPPLIER_FILE
    words = harness_words(text, "K1.yml")
    assert sorted((w.written, w.read) for w in words) == [
        ("010", "8"),
        ("010", "8"),
        ("NO", "false"),
    ]
    assert quote_conflicts(text, words) == ()
    fixed = quoted(text, words)
    assert "pinlabels: [COM, 'NO', NC]" in fixed and fixed.count("[1, 2, 10]") == 2
    load_harness_text(text, label="K1.yml")
    load_harness_text(fixed, label="K1.yml")
    setup = "\n".join(k.AIT_SETUP)
    assert all(f"   {line}" in setup for line in text.splitlines() if line)
    yaml_task = next(t for t in k.AIT_KIT.tasks if t.id == "ait_yaml")
    assert "'NO' in quotes and the pin 10" in yaml_task.success and "K1.yml" in yaml_task.goal


# ---- R238: tasks for the features of 6.39 to 6.41 (human factors audit HF10) ------------------


def test_the_days_hold_the_tasks_of_the_features_since_6_38() -> None:
    """R-USE-16: the AIT day gets the values still to fill in and Graphviz that does not answer;
    the SE day (keyboard only) Propose harnesses, the category of an interface type and the goals
    of the team. Each copies its own steps of the guide, and the keyboard steps name their keys
    as the walk of HF10 did them in the Workbench."""
    k = kit()
    tasks = {t.id: t for x in k.KITS for t in x.tasks}
    assert tasks["ait_fill"].heading == "Fill in the values still to fill in"
    assert tasks["ait_graphviz"].heading == "Start the Workbench"
    assert tasks["se_propose"].heading == "Propose harnesses for the links not built yet"
    assert tasks["se_category"].lead == (
        "To mark an interface type as power or signal, also by keyboard:"
    )
    assert tasks["se_team_goals"].lead.startswith("To give the goals of **Propose harnesses**")
    fill = "\n".join(_steps_of(tasks["ait_fill"]))
    assert "drc --project . --to-fill-in" in fill and "*To fill in*" in fill
    assert "by hand on the printed plan" in fill and "`8 values to fill in`" in fill
    start = "\n".join(_steps_of(tasks["ait_graphviz"]))
    assert "*Graphviz did not answer within 2 s, also on a second try*" in start
    propose = "\n".join(_steps_of(tasks["se_propose"]))
    assert "`Alt+G`" in propose and "type `propose`" in propose and "`Ctrl+Up`" in propose
    assert "not judged: IF-19 (discrete)" in propose
    assert "Press `Alt+C` (**Create n**" in propose and "`Alt+X` (**Export…**)" in propose
    category = "\n".join(_steps_of(tasks["se_category"]))
    assert "four times" in category and "type `I`" in category
    assert "push Enter (**Change**, the default here" in category
    team = "\n".join(_steps_of(tasks["se_team_goals"]))
    assert "`Alt+T`" in team and "`Alt+Y`" in team and "push Enter (**Write**, the default" in team
    ait, se = _sheet(k.AIT_KIT), _sheet(k.SE_KIT)
    assert "## Task 14: Bring down the values to fill in (`task_ait_fill`)" in ait
    assert "## Task 15: Work on while Graphviz does not answer (`task_ait_graphviz`)" in ait
    assert "## Task 11: Let the Workbench propose the harnesses (`task_se_propose`)" in se
    assert "## Task 13: Give your goals to the team (`task_se_team_goals`)" in se
    assert "Part C, *Write the project report*" in ait  # the second section of ait_fill
    assert "Part C, *Work on the diagram by keyboard*" in se  # the links of se_propose


def test_the_setup_prepares_the_new_tasks() -> None:
    """R-USE-17: the moderator makes the program whose Graphviz does not answer (task 15 of the
    AIT day: the dot of the .tar.gz, where the frozen program starts it) and, for the SE day,
    the second seat without the goals of the team and the empty standards folder (task 13)."""
    import importlib.util

    k = kit()
    ait = " ".join(k.AIT_SETUP)
    assert "Before task 15" in ait and "`graphviz/bin/dot` to `dot.real`" in ait
    assert "`exec sleep 600`" in ait and "leave task 15 out" in ait
    spec = importlib.util.spec_from_file_location(
        "frozen_entry", ROOT / "packaging" / "frozen_entry.py"
    )
    assert spec is not None and spec.loader is not None
    entry = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(entry)
    home = Path("/opt/harness-design-studio")
    if sys.platform != "win32":  # the program starts exactly the file that the setup replaces
        with mock.patch("os.path.isfile", return_value=True):
            assert entry.bundled_dot(str(home)) == str(home / "graphviz" / "bin" / "dot")
    se = " ".join(k.SE_SETUP)
    assert "`P01-seat2`" in se and "`config/proposal.json` of `P01-seat2`" in se
    assert "`P01-standards`" in se
    assert json.loads((FLATSAT / "config" / "proposal.json").read_text("utf-8"))["goals"] == [
        "apart",
        "one-type",
        "plugs",
        "fewest",
    ]  # the goals of the team that se_propose changes and se_team_goals saves


def test_the_values_to_fill_in_fall_as_the_task_says(tmp_path: Path) -> None:
    """R-USE-18: the flatsat holds 0 values to fill in and 3 only on the printed plan (counted
    apart, HF10-03); the rework of task 9 with Keep (W1:2 of W203 to PCDU_J8:2, the pin data left
    on pin 3) makes 10, all in W203; the Signal RTN_BAT and the Level 0V of PCDU_J8:2 bring them
    to 8 (W203.yml 8), as the criterion of ait_fill says."""
    import shutil

    from hds.open_values import read_open_values

    k = kit()
    folder = tmp_path / "P01-flatsat"
    shutil.copytree(FLATSAT, folder)
    assert (
        read_open_values(folder)
        .summary()
        .startswith("0 values to fill in; 3 values only on the printed plan")
    )
    yml, meta = folder / "W203.yml", folder / "W203.meta.yaml"
    text = yml.read_text(encoding="utf-8")
    assert text.count("  - PCDU_J8: [1, 3]") == 1
    yml.write_text(text.replace("  - PCDU_J8: [1, 3]", "  - PCDU_J8: [1, 2]"), encoding="utf-8")
    assert (
        read_open_values(folder)
        .summary()
        .startswith(
            "10 values to fill in, in 1 of 14 harnesses (W203.yml 10); 3 values only on the "
            "printed plan (W104.yml 1, W201.yml 1, W206.yml 1)"
        )
    )
    harness = yaml.safe_load(yml.read_text(encoding="utf-8"))
    harness["connectors"]["PCDU_J8"]["pinlabels"][1] = "RTN_BAT"
    yml.write_text(yaml.safe_dump(harness, sort_keys=False), encoding="utf-8")
    side = yaml.safe_load(meta.read_text(encoding="utf-8"))
    side["pins"]["PCDU_J8"]["2"] = {"level": "0V"}
    meta.write_text(yaml.safe_dump(side, sort_keys=False), encoding="utf-8")
    assert (
        read_open_values(folder)
        .summary()
        .startswith(
            "8 values to fill in, in 1 of 14 harnesses (W203.yml 8); 3 values only on the "
            "printed plan"
        )
    )
    task = next(t for t in k.AIT_KIT.tasks if t.id == "ait_fill")
    assert "count 10" in task.success and "reads 8 (W203.yml 8)" in task.success
    assert "10 values to fill in, in 1 of 14 harnesses (W203.yml 10)" in task.start
    assert "with Keep at the question Move the pin data too?" in task.start


def _gps_links(folder: Path) -> None:
    """The GPS of tasks 1 and 2 of the SE day and the two links that se_propose draws."""
    path = folder / "system.blocks.yaml"
    blocks = yaml.safe_load(path.read_text(encoding="utf-8"))
    blocks["blocks"]["GPS"] = {
        "type": "flight",
        "models": ["Flatsat"],
        "subsystem": "Avionics",
        "x": 540,
        "y": 480,
        "width": 160,
        "height": 56,
    }
    blocks["interfaces"] += [
        {"id": "IF-17", "from": "GPS", "to": "OBC", "name": "RS422 GPS data", "type": "data"},
        {"id": "IF-18", "from": "PCDU", "to": "GPS", "name": "28 V power GPS", "type": "power"},
        {"id": "IF-19", "from": "GPS", "to": "OBC", "name": "PPS", "type": "discrete"},
    ]
    path.write_text(yaml.safe_dump(blocks, sort_keys=False), encoding="utf-8")


def test_the_proposal_of_the_gps_links_is_the_one_the_task_names(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """R-USE-19: with the goals of the team the three GPS links give three harnesses; with Inside
    one subsystem in place of One link type (before or after Fewest harnesses) they give W108
    (IF-17, IF-19) and W109 (IF-18), and the score names IF-19 as not judged: the type discrete
    has no category in the flatsat, while data and power have one."""
    import shutil

    from hds.cli import main

    folder = tmp_path / "P01-flatsat"
    shutil.copytree(FLATSAT, folder)
    _gps_links(folder)
    types = json.loads((folder / "config" / "types.json").read_text("utf-8"))["interface_types"]
    assert types["data"]["category"] == "signal" and types["power"]["category"] == "power"
    assert "category" not in types.get("discrete", {})

    def propose(*goals: str) -> dict[str, Any]:
        args = ["blocks", "propose", str(folder), "--json"]
        if goals:
            args += ["--goals", ",".join(goals), "--max-plugs", "4"]
        capsys.readouterr()
        assert main(args) == 0
        return json.loads(capsys.readouterr().out)  # type: ignore[no-any-return]

    team = propose()
    assert [h["links"] for h in team["harnesses"]] == [["IF-17"], ["IF-18"], ["IF-19"]]
    for order in (("apart", "plugs", "subsystem", "fewest"), ("apart", "plugs", "fewest")):
        got = propose(*order, *(() if "subsystem" in order else ("subsystem",)))
        assert [(h["name"], h["links"]) for h in got["harnesses"]] == [
            ("W108", ["IF-17", "IF-19"]),
            ("W109", ["IF-18"]),
        ]
        apart = next(s["text"] for s in got["score"] if s["goal"] == "apart")
        assert "not judged: IF-19 (discrete): no category" in apart
    task = next(t for t in kit().SE_KIT.tasks if t.id == "se_propose")
    assert "W108.yml with IF-17 and IF-19" in task.success and "W109.yml with IF-18" in task.success
    assert "proposal.txt names W108 and W109 as created" in task.success  # HF10-20
