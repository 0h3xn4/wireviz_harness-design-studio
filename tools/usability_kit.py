# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A small kit for a usability test of the Workbench (REQ-M7-05).

    python tools/usability_kit.py sheets OUT_DIR
    python tools/usability_kit.py score answers.csv [--json]

`sheets` writes the task material into OUT_DIR:

- `tasks.md`: the sheet for the participant: one goal per Workbench task of
  docs/GETTING_STARTED.md (Part A, then two block diagram tasks of Part C on the example project),
  without the steps;
- `moderator.md`: the sheet for the moderator: for each task the start state, the criterion of
  success and the reference steps (copied from the guide, so they stay the same), then the ten
  statements of the System Usability Scale (SUS);
- `answers.csv`: an empty table of answers with its columns.

`score` reads a table of answers and prints the SUS score of each participant, the mean SUS
score, and the success rate of each task and of all tasks.

The table of answers has exactly these columns: `participant`, `sus_1` to `sus_10` (each a whole
number from 1, strongly disagree, to 5, strongly agree) and `task_<id>` for each task (`1` for a
success, `0` for a failure, empty when the task was not tried). The participant is a code such
as `P01`, never a name: the kit refuses another form, and it refuses any other column, so that
no personal data comes into the table.

The SUS score is the standard formula (Brooke, 1996): an odd statement gives the answer less 1,
an even statement gives 5 less the answer; the sum times 2.5 gives 0 to 100. The arithmetic is
exact (fractions). The success rate of a task is its successes divided by the participants who
tried it.

This is a tool for a test session, not a part of the product. Standard library only; no network.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "docs" / "GETTING_STARTED.md"
PARTICIPANT = re.compile(r"P\d{1,4}")
SUS_ITEMS = 10


class KitError(ValueError):
    """A table of answers or a guide that the kit cannot use. The message names the row."""


@dataclass(frozen=True)
class Task:
    id: str
    heading: str  # the heading of the task in its part of docs/GETTING_STARTED.md
    goal: str  # what the participant reads
    start: str  # the start state that the moderator prepares
    success: str  # what the moderator checks
    part: str = "A"  # the part of the guide: A (the Workbench) or C (the block diagram)


# The Workbench tasks of docs/GETTING_STARTED.md, Part A, then two block diagram tasks of Part C.
# The goals use the EXAMPLE harness of the guide and the example project (src/hds/examples/project).
TASKS = (
    Task(
        "add_connectors",
        "Add two connectors",
        "Add two D-sub connectors J1 (female) and J2 (male) with the pins 1 to 3.",
        "The Workbench is open with an empty harness.",
        "J1 and J2 are on the canvas, each with the pins 1, 2 and 3 and the type and subtype.",
    ),
    Task(
        "signals",
        "Give the pins their signals",
        "Give the pins the signals TX+, TX- and GND on J1 and RX+, RX- and GND on J2.",
        "The harness has J1 and J2 with the pins 1 to 3.",
        "Each of the six pins shows its signal.",
    ),
    Task(
        "wires",
        "Add the wires",
        "Connect pin 1, 2 and 3 of J1 to the same pins of J2.",
        "The harness has J1 and J2 with their signals.",
        "Three wires join J1 and J2, pin to pin.",
    ),
    Task(
        "save",
        "Save the harness",
        "Save the harness as demo.yml in the folder demo.",
        "The harness has J1, J2 and three wires; the folder demo is empty.",
        "demo.yml is in the folder demo and the title shows no unsaved change.",
    ),
    Task(
        "check",
        "Check the rules",
        "Check the harness against the rules and tell how many warnings it has.",
        "demo.yml is open.",
        "The participant names the one warning pair-untwisted on W1:1+W1:2.",
    ),
    Task(
        "waive",
        "Correct or waive a warning",
        "Correct the warning, or accept it with a written reason.",
        "demo.yml is open with the warning pair-untwisted.",
        "The warning is gone (twisted group) or waived with a reason, and the harness is saved.",
    ),
    Task(
        "export",
        "Export",
        "Export all the outputs of the harness into the folder demo/out.",
        "demo.yml is open and saved.",
        "demo/out holds the diagram, the BOM, the harness plan and the rule report.",
    ),
    Task(
        "open_project",
        "Open the example project",
        "Copy the example project into the folder project, open its block diagram and tell which "
        "link has a problem.",
        "The Workbench is open with an empty harness; the folder project is empty.",
        "The block diagram of the copy is open and the participant names the 28 V power link "
        "between the PCDU and the OBC (IF-4, drawn red).",
        "C",
    ),
    Task(
        "new_harness",
        "Build the harnesses from the diagram (AIT)",
        "Find a link that the FM still needs and start its harness from the block diagram.",
        "The block diagram of the example project in the folder project is open.",
        "A new FM harness is open that implements IF-2 or IF-3 (harness.implements), with an end "
        "connector for each of its two blocks.",
        "C",
    ),
)

# The ten statements of the System Usability Scale (Brooke, 1996).
SUS_STATEMENTS = (
    "I think that I would like to use this system frequently.",
    "I found the system unnecessarily complex.",
    "I thought the system was easy to use.",
    "I think that I would need the support of a technical person to be able to use this system.",
    "I found the various functions in this system were well integrated.",
    "I thought there was too much inconsistency in this system.",
    "I would imagine that most people would learn to use this system very quickly.",
    "I found the system very cumbersome to use.",
    "I felt very confident using the system.",
    "I needed to learn a lot of things before I could get going with this system.",
)


def columns(tasks: Sequence[Task] = TASKS) -> list[str]:
    """The columns of the table of answers, in order."""
    return [
        "participant",
        *(f"sus_{n}" for n in range(1, SUS_ITEMS + 1)),
        *(f"task_{t.id}" for t in tasks),
    ]


# ---- the scores ---------------------------------------------------------------------------------


def sus_score(answers: Sequence[int]) -> Fraction:
    """The SUS score (0 to 100) of the ten answers (each 1 to 5) of one participant."""
    if len(answers) != SUS_ITEMS:
        raise KitError(f"give {SUS_ITEMS} answers, not {len(answers)}")
    total = 0
    for n, a in enumerate(answers, start=1):
        if isinstance(a, bool) or not isinstance(a, int) or not 1 <= a <= 5:
            raise KitError(f"sus_{n}: give a whole number from 1 to 5")
        total += a - 1 if n % 2 else 5 - a
    return Fraction(total) * Fraction(5, 2)


@dataclass(frozen=True)
class Result:
    participant: str
    sus: Fraction
    tasks: dict[str, bool | None]  # task id -> success, failure or not tried


def _answer(row: int, name: str, text: str) -> int:
    if not re.fullmatch(r"[1-5]", text.strip()):
        raise KitError(f"row {row}, {name}: give a whole number from 1 to 5")
    return int(text)


def _outcome(row: int, name: str, text: str) -> bool | None:
    value = text.strip()
    if value not in ("", "0", "1"):
        raise KitError(f"row {row}, {name}: give 1 (success), 0 (failure) or nothing")
    return None if value == "" else value == "1"


def read_answers(text: str, tasks: Sequence[Task] = TASKS) -> list[Result]:
    """The results of each row of a table of answers (CSV text with a heading row)."""
    reader = csv.DictReader(io.StringIO(text))
    want = columns(tasks)
    if reader.fieldnames is None or list(reader.fieldnames) != want:
        got = ", ".join(reader.fieldnames or []) or "none"
        raise KitError(f"the columns are {got}; give exactly {', '.join(want)}")
    results: list[Result] = []
    seen: set[str] = set()
    for row, rec in enumerate(reader, start=2):
        if None in rec or any(v is None for v in rec.values()):
            raise KitError(f"row {row}: give exactly {len(want)} cells")
        who = rec["participant"].strip()
        if not PARTICIPANT.fullmatch(who):
            raise KitError(f"row {row}: give the participant as a code such as P01, not a name")
        if who in seen:
            raise KitError(f"row {row}: the participant {who} is in two rows")
        seen.add(who)
        sus = [_answer(row, f"sus_{n}", rec[f"sus_{n}"]) for n in range(1, SUS_ITEMS + 1)]
        done = {t.id: _outcome(row, f"task_{t.id}", rec[f"task_{t.id}"]) for t in tasks}
        results.append(Result(who, sus_score(sus), done))
    if not results:
        raise KitError("the table holds no answers")
    return results


def _number(v: Fraction) -> int | float:
    return int(v) if v.denominator == 1 else float(v)


def summary(results: Sequence[Result], tasks: Sequence[Task] = TASKS) -> dict[str, Any]:
    """The SUS score of each participant and their mean; the success rate of each task (None
    when nobody tried it) and of all tasks together."""
    mean = sum((r.sus for r in results), Fraction(0)) / len(results)
    per_task: dict[str, Any] = {}
    tried_all = done_all = 0
    for t in tasks:
        outcomes = [r.tasks[t.id] for r in results if r.tasks[t.id] is not None]
        done = sum(1 for o in outcomes if o)
        tried_all += len(outcomes)
        done_all += done
        rate = _number(Fraction(done, len(outcomes))) if outcomes else None
        per_task[t.id] = {"tried": len(outcomes), "success": done, "rate": rate}
    return {
        "participants": len(results),
        "sus": {r.participant: _number(r.sus) for r in results},
        "sus_mean": _number(mean),
        "tasks": per_task,
        "success_rate": _number(Fraction(done_all, tried_all)) if tried_all else None,
    }


def _percent(rate: float | None) -> str:
    return "not tried" if rate is None else f"{rate * 100:.1f} %"


def summary_text(s: dict[str, Any]) -> str:
    lines = [f"Participants: {s['participants']}", f"Mean SUS score: {s['sus_mean']:g}"]
    lines += [f"  {who}: SUS {score:g}" for who, score in s["sus"].items()]
    lines.append(f"Success rate of all tasks: {_percent(s['success_rate'])}")
    for tid, t in s["tasks"].items():
        lines.append(f"  {tid}: {t['success']} of {t['tried']} ({_percent(t['rate'])})")
    return "\n".join(lines) + "\n"


# ---- the task sheets ----------------------------------------------------------------------------


def guide_part(text: str, part: str = "A") -> str:
    """The text of `## Part <part>` of the guide, up to the next `## ` heading."""
    m = re.search(rf"^## Part {re.escape(part)}\b.*?(?=^## |\Z)", text, re.M | re.S)
    return m.group(0) if m else ""


def guide_steps(text: str, heading: str, part: str = "A") -> list[str]:
    """The numbered steps under `### heading` of Part `part` of the guide, as written there, with
    the line that leads into each list of steps (such as "To draw a wire:")."""
    body = guide_part(text, part)
    m = re.search(rf"^### {re.escape(heading)}\n(.*?)(?=^##)", body + "\n##", re.M | re.S)
    if m is None:
        raise KitError(f"{GUIDE.name} has no task heading '### {heading}' in Part {part}")
    lines = [x for x in m.group(1).splitlines() if re.match(r"\d+\. |[A-Z].*:$", x)]
    if not any(re.match(r"\d+\. ", x) for x in lines):
        raise KitError(f"{GUIDE.name}, '### {heading}': no numbered steps")
    return lines


def _steps(lines: Sequence[str]) -> list[str]:
    """The steps as Markdown: an empty line around each line that leads into a list."""
    out: list[str] = []
    for x in lines:
        if re.match(r"\d+\. ", x):
            out.append(x)
        else:
            out += [*([""] if out else []), x, ""]
    return out


def tasks_sheet(tasks: Sequence[Task] = TASKS) -> str:
    out = [
        "# Usability test of the Workbench: your tasks",
        "",
        "Do each task in the Workbench. Think aloud while you work. Say *done* when you think",
        "that the task is complete, or *stop* when you want to stop it. There is no wrong answer:",
        "the test checks the Workbench, not you. All data is fictitious (EXAMPLE).",
        "",
    ]
    for n, t in enumerate(tasks, start=1):
        out += [f"## Task {n}: {t.heading}", "", t.goal, ""]
    return "\n".join(out)


def moderator_sheet(guide: str, tasks: Sequence[Task] = TASKS) -> str:
    out = [
        "# Usability test of the Workbench: the moderator sheet",
        "",
        "Record each participant as a code (P01, P02, ...), never with a name. Write the",
        "answers into `answers.csv`: `1` for a success, `0` for a failure, nothing when the",
        "participant did not try the task. Then type",
        "`python tools/usability_kit.py score answers.csv`.",
        "",
    ]
    for n, t in enumerate(tasks, start=1):
        out += [
            f"## Task {n}: {t.heading} (`task_{t.id}`)",
            "",
            f"- Goal: {t.goal}",
            f"- Start: {t.start}",
            f"- Success: {t.success}",
            "",
            f"Reference steps (docs/GETTING_STARTED.md, Part {t.part}, *{t.heading}*):",
            "",
            *_steps(guide_steps(guide, t.heading, t.part)),
            "",
        ]
    out += [
        "## After the tasks: the System Usability Scale",
        "",
        "Read each statement. The participant answers from 1 (strongly disagree) to 5",
        "(strongly agree). Write the answer into the column `sus_<n>`.",
        "",
        *(f"{n}. {s}" for n, s in enumerate(SUS_STATEMENTS, start=1)),
        "",
    ]
    return "\n".join(out)


def write_sheets(out: Path, guide: Path = GUIDE) -> list[Path]:
    """Write tasks.md, moderator.md and answers.csv into `out` and return them."""
    text = guide.read_text(encoding="utf-8")
    out.mkdir(parents=True, exist_ok=True)
    files = {
        "tasks.md": tasks_sheet(),
        "moderator.md": moderator_sheet(text),
        "answers.csv": ",".join(columns()) + "\n",
    }
    written = []
    for name, body in files.items():
        path = out / name
        path.write_text(body, encoding="utf-8", newline="\n")
        written.append(path)
    return written


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("sheets", help="write the task sheets and an empty table of answers")
    s.add_argument("out", type=Path)
    c = sub.add_parser("score", help="the SUS score and the success rate of a table of answers")
    c.add_argument("answers", type=Path)
    c.add_argument("--json", action="store_true", help="print JSON")
    args = p.parse_args(argv)
    try:
        if args.command == "sheets":
            for path in write_sheets(args.out):
                print(path)
            return 0
        result = summary(read_answers(args.answers.read_text(encoding="utf-8-sig")))
    except (KitError, OSError, UnicodeDecodeError) as exc:
        print(f"usability_kit: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print(summary_text(result), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
