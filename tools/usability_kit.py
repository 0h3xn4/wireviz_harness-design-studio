# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A small kit for a usability test of the Workbench (REQ-M7-05, roadmap R124).

    python tools/usability_kit.py sheets OUT_DIR [--kit workbench|ait-day|se-day|all]
    python tools/usability_kit.py score answers.csv [--json]

The kit holds three sets of tasks (`KITS`):

- `workbench`: the Workbench tasks of docs/GETTING_STARTED.md (Part A, then two block diagram
  tasks of Part C on the example project);
- `ait-day`: an AIT engineer's day "a change after delivery" on a copy of the flatsat example:
  open a delivered harness, change two wires, check, record the change, change a pigtail lead
  length, make the PDF for print, export the project with its connection overviews and hand it
  over with the project report; then, after a rework, give the bench the tests to repeat, check
  the whole project for tests to repeat, follow a signal through every harness, find where a
  rejected part is used and open a file written by hand with words that YAML reads otherwise;
- `se-day`: a systems engineer's day on the block diagram of the flatsat example, by keyboard
  only: add a unit, link it, allocate a requirement, follow a requirement to its harness,
  highlight the power links, see what changed since the review and make the review PDF; then
  rename a signal in every harness, list the changes of the whole project since the review and
  give the payload team the interfaces across its boundary.

`sheets` writes the task material of each set into OUT_DIR (all sets unless `--kit` names one).
The `workbench` files have no prefix, those of a day start with its name (`ait-day-tasks.md`):

- `tasks.md`: the sheet for the participant: one goal per task, without the steps;
- `moderator.md`: the sheet for the moderator: how to prepare the start state, then for each task
  the start state, the criterion of success, what to watch for and the reference steps (copied
  from the guide, so they stay the same), then the ten statements of the System Usability Scale
  (SUS);
- `answers.csv`: an empty table of answers with its columns.

`score` reads a table of answers, finds its set of tasks by its columns, and prints the SUS score
of each participant, the mean SUS score, and the success rate of each task and of all tasks.

The release bundle (tools/release_bundle.py, `harness-design-studio-<version>-release-bundle.tar`)
holds the kit in its folder `usability-kit/`: the sheets of every set (`bundle_files`), this
script for `score`, and a `README.txt`. A moderator with only the installed program and the
bundle can run a session; `sheets` needs the repository (it copies the steps of the guide).

The table of answers has exactly these columns: `participant`, `sus_1` to `sus_10` (each a whole
number from 1, strongly disagree, to 5, strongly agree, or empty when the participant gave no
answer) and `task_<id>` for each task (`1` for a success, `0` for a failure, empty when the task
was not tried). The participant is a code such as `P01`, never a name: the kit refuses another
form, and it refuses any other column, so that no personal data comes into the table. The cells
may be separated by commas, semicolons (a spreadsheet in a German locale saves so) or tabs.
When the columns fit no set, the message gives the columns of the set that the file name asks
for (`se-day-answers.csv`), else of the set nearest by its columns.

The tasks of every row are scored. The SUS score needs all ten answers: a row with a blank
answer gets none, the mean is taken over the rows that have one, and a note names each row
without it and its blank answers (`P01: SUS not scored (sus_4 blank)`), so that no answer is
made up and no participant is dropped.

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
KIT_FOLDER = "usability-kit"  # the folder of the kit in the release bundle


class KitError(ValueError):
    """A table of answers or a guide that the kit cannot use. The message names the row."""


@dataclass(frozen=True)
class Task:
    id: str
    heading: str  # the heading of the task in its part of docs/GETTING_STARTED.md
    goal: str  # what the participant reads
    start: str  # the start state that the moderator prepares
    success: str  # what the moderator checks
    part: str = "A"  # the part of the guide: A (the Workbench), C (the block diagram), D (team)
    watch: str = ""  # what the moderator watches for: the slips that this task can show
    more: tuple[tuple[str, str], ...] = ()  # more reference sections: (part, heading)
    title: str = ""  # the title on the sheets when it is not the heading of the guide
    lead: str = ""  # only the list of steps under this line of the heading (such as "To ...:")

    @property
    def name(self) -> str:
        return self.title or self.heading

    def sections(self) -> tuple[tuple[str, str, str], ...]:
        """The sections of the guide whose steps the moderator sheet copies: (part, heading,
        the line that leads into the list of steps, or "" for all its steps)."""
        return ((self.part, self.heading, self.lead), *((p, h, "") for p, h in self.more))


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

# The lead lines of the guide whose list a task copies, where a section holds more than one list.
GOTO_OPEN = (
    "To open another harness of the project, or to find a block, a link or a requirement, "
    "without a search through folders:"
)
GOTO_EVERY = (
    "To find every wire of a signal, or every item of a part, in all harnesses of the project:"
)
CHANGED_ON_DIAGRAM = "To see the changes on the diagram itself and give them to the review board:"

# An AIT engineer's day "a change after delivery" (roadmap R117, R124), on a copy of the flatsat
# example (src/hds/examples/flatsat) that the moderator exported and tagged as delivered-1.
AIT_DAY = (
    Task(
        "ait_open",
        "Go to a harness, block or requirement",
        "The flatsat was delivered to the bench last week. Open its harness W201 (the solar array "
        "simulator to the PCDU).",
        "The block diagram of the flatsat copy is open on the System tab.",
        "W201.yml is open on the Harness tab.",
        watch="Which way the participant takes (Go to, a double-click on the line of W201, "
        "File > Open…), and whether they look for the harness on the Harness tab first.",
        title="Open a delivered harness",
        lead=GOTO_OPEN,
    ),
    Task(
        "ait_change",
        "Change a wire",
        "The bench reports two changes on W201: the return wire of W1 (to RTN_SA) was made in "
        "blue (BU) instead of black, and the cable W2 was cut to 150 mm instead of 0.1 m. Put "
        "both changes into the harness and save it.",
        "W201.yml is open on the Harness tab, as delivered.",
        "W1:3 has the colour BU, the cable W2 is 150 mm (0.15 m) long, and the title shows no "
        "unsaved change.",
        watch="How the participant finds the wire of the signal RTN_SA (Find lists the pins "
        "SAS_OUT:4 and PCDU_J7:3 and below them the wire W1:3; the Wires tab; or the canvas); "
        "a pin row taken instead of the wire row; the pin's Signal changed instead of the "
        "wire's Colour; a length typed without its unit; the length of W1 changed instead of W2.",
        title="Change two wires",
    ),
    Task(
        "ait_check",
        "Check the rules",
        "Check W201 against the rules. Deal with the warning about your change: correct it, or "
        "accept it with a reason. Then save the harness.",
        "W201.yml is open and saved with W1:3 in BU and W2 at 150 mm.",
        "The participant names the warning wire-colour on W1:3 (BU where colours.json allows BK "
        "for RTN_*), then waives it with a reason and a name (or corrects the colour): the Check "
        "window lists it as waived (or no longer), and the harness is saved.",
        more=(("A", "Correct or waive a warning"),),
        watch="Done said at the release line (Release check: no blocker) with the warning left "
        "as it is; a waiver without a real reason; the harness left unsaved after Waive (the "
        "message says Not saved yet).",
        title="Check the changed harness",
    ),
    Task(
        "ait_record",
        "Record what changed",
        "Tell the cable maker what changed: record the change in the change register of W201 as "
        "its next version, in words the bench understands. The last delivery has the Git tag "
        "delivered-1.",
        "W201.yml is open and saved with the two changes (and the waiver of the check task).",
        "The change register of W201 has a new row SV003 with a date, a name and a text that "
        "names both changes (the colour of the return wire, the length of W2), and the harness "
        "is saved.",
        watch="Whether Suggest from Git… is found and its text read and reworded; a version that "
        "does not follow SV00n; the row added but the harness not saved.",
        title="Record what changed",
    ),
    Task(
        "ait_pigtail",
        "Pigtail colour codes",
        "On W104 the bench cut the spliced pigtail leads of ADCS_J2 to 200 mm instead of 150 mm. "
        "Put the new length into W104, export it, and show where the harness plan tells the bench "
        "the length.",
        "The Workbench is open; W104.yml of the flatsat copy is not open yet.",
        "ADCS_J2 of W104 shows Pigtail lead length 200 mm, W104 is saved and exported, and the "
        "participant shows 200 mm on the sheet Notes (or a Pigtail lead cell) of W104.ods.",
        part="D",
        watch="A bare number typed (200), which the field refuses; whether the participant also "
        "records the change in the change register of W104 (not needed for success: note it).",
        title="Change a pigtail lead length",
        lead="To give the length the bench cuts those leads to:",
    ),
    Task(
        "ait_pdf",
        "Export",
        "Make the drawing of W201 for the cable maker: export it with the PDF for print on A3, "
        "and tell which version of the change register its title frame shows.",
        "W201.yml is open and saved with the row SV003 in its change register.",
        "W201.pdf is written on A3 in the folder of the last export (out), and the participant "
        "reads the Sub-Version SV003 in its title frame.",
        watch="Whether the export folder is kept (the folder of the last export) or changed; the "
        "message about the pages and the smallest text read; the PDF opened and checked.",
        title="Make the PDF for the cable maker",
    ),
    Task(
        "ait_project",
        "Export every harness of the project",
        "Before the hand-over, make sure that every harness of the flatsat has current outputs, "
        "each with its connection overview as a PDF.",
        "The Workbench shows the flatsat copy after the tasks before (W201 and W104 changed and "
        "exported).",
        "File > Export project… ran with Connection overview (PDF) ticked: out holds a "
        "<name>.overview.pdf for each of the 14 harnesses (the delivery wrote none), and the "
        "window then says that the outputs of all 14 harnesses are current. That line alone "
        "does not count: it is true before the task.",
        part="C",
        watch="Whether the overview tick is found under the list, or done said at the line "
        "above it (all 14 current) without it; a harness left with unsaved changes (the window "
        "names it); the line above the list read at the end.",
        title="Export the project for the hand-over",
    ),
    Task(
        "ait_report",
        "Write the project report",
        "Write the project report of the flatsat for the hand-over, and tell from it whether any "
        "harness has a release blocker or outputs that are not current.",
        "The outputs of every harness of the flatsat copy are current.",
        "A report .ods of the flatsat folder is written, and the participant says from its sheet "
        "Status (or Report) that no harness has a release blocker and that all outputs are "
        "current.",
        part="C",
        watch="Where the report is saved (into the project folder or elsewhere); which sheet the "
        "participant reads; whether the waived warning of W201 is taken for a problem.",
        title="Hand over with the project report",
    ),
    # the features since 6.37.0 (roadmap R195): a rework and its retest, a signal, a part, a file
    # written by hand. The bench results of W202 and W203 come before task 9 (AIT_SETUP).
    Task(
        "ait_retest",
        "Repeat the tests after a rework",
        "The bench reworked W203 (the breakout box to the PCDU battery input): the return wire "
        "RTN_BAT now lands on pin 2 of PCDU_J8, not on pin 3. The bench had tested W203 before "
        "the rework. Put the change into W203, and give the bench the list of the tests that "
        "they must repeat.",
        "The Workbench shows the flatsat copy after task 8; the bench results are in "
        "out/W202.ods and out/W203.ods (before task 9); W203.yml is not open.",
        "W203 is saved with the wire W1:2 on PCDU_J8:2, a W203.retest-<date>.ods is written "
        "next to out/W203.ods, and the participant says that 3 tests are to repeat (1 new, 2 "
        "changed: the continuity of RTN_BAT and both isolation tests).",
        watch="How the wire end is changed (the To cell of the Wires tab, a new wire drawn and "
        "the old one deleted, the pin label moved too); Retest list… opened before the save "
        "(it compares the harness in the editor, so it still works); the gone or the unchanged "
        "test counted as a test to repeat; an export made first (it keeps the filled-in plan as "
        "W203.results-<date>.ods, and the list compares with that copy).",
        title="Give the bench the tests to repeat",
    ),
    Task(
        "ait_retest_all",
        "Write the project report",
        "Before the bench starts again, check the whole flatsat without opening each harness: "
        "which harnesses have tests to repeat since the bench filled in their plans, and which "
        "have no results from the bench yet?",
        "W203 is reworked and saved (task 9); the bench results are in the plans of W202 and "
        "W203 only.",
        "The participant writes the project report (or runs plan --retest --project) and says "
        "from its sheet Retest that only W203 has tests to repeat (1 new, 2 changed), that "
        "W202 is up to date, and that the other 12 harnesses have no plan with results.",
        part="C",
        watch="Whether the sheet Retest is found among the sheets of the report; no plan with "
        "results read as nothing to repeat (the bench has not tested those harnesses yet); the "
        "report of task 8 replaced without a look; the harnesses opened one by one instead.",
        title="Check the whole project for tests to repeat",
    ),
    Task(
        "ait_signal",
        "Go to a harness, block or requirement",
        "The bench reads the battery voltage at the battery simulator but not at the PCDU. "
        "Before you go to the bench, find every wire that carries the signal +BAT, in every "
        "harness, with both of its ends.",
        "The Workbench shows the flatsat copy; any harness or the System tab is open.",
        "The participant names both wires: W1:1 of W202 (BATSIM OUT 1 to BOB J1 1) and W1:1 "
        "of W203 (BOB J2 1 to PCDU J8 1), the two harnesses of the chain through the breakout "
        "box.",
        watch="Edit > Find… used (it searches the open harness only) and one harness of the "
        "chain missed; the harnesses opened one by one; a pin row taken for a wire; whether "
        "Enter on a row is used to open the harness at the wire.",
        title="Follow a signal through every harness",
        lead=GOTO_EVERY,
    ),
    Task(
        "ait_part",
        "Go to a harness, block or requirement",
        "Incoming inspection rejected a batch of the D-sub 9 sockets EX-DS09S-BS. Before "
        "anything is built, tell which harnesses and which connectors use that part.",
        "The Workbench shows the flatsat copy.",
        "The participant names the six connectors in three harnesses: OBC_J1 and TRX_J1 of "
        "W101, ADCS_J1 and RW1_J1 of W102, CAMERA_J1 and PCDU_J4 of W103.",
        watch="The series typed (EX-DS09*), which adds the plugs EX-DS09P-BS, and the plugs "
        "counted; Design > Parts of the project… used, which gives the harnesses and the count "
        "but not the connectors; the search made in the open harness only (Find).",
        title="Find where a rejected part is used",
        lead=GOTO_EVERY,
    ),
    Task(
        "ait_yaml",
        "Words that YAML reads as something else",
        "A supplier sent K1.yml, a relay lead that they wrote by hand; it is in the folder "
        "P01-supplier. Open it in the Workbench, make sure that the file says what the supplier "
        "meant, and keep it so.",
        "The Workbench is open; K1.yml in P01-supplier is as the moderator saved it.",
        "The participant says what was read wrongly (the pin label NO as false, the pin 010 as "
        "8), and K1.yml holds 'NO' in quotes and the pin 10 in its pins and in its connection "
        "(Quote them, or by hand), with K1.yml.bak beside it.",
        watch="Not now chosen, or the note closed unread; the missing label NO on the canvas "
        "not noticed; Not now and then Save (the save writes NO in quotes but the pin as 8); "
        "010 expected to stay 010, or 8 taken as right.",
        title="Open a file written by hand",
    ),
    Task(
        "ait_fill",
        "Fill in the values still to fill in",
        "Before the hand-over, the cable maker asks which values of the flatsat are still "
        "missing. Find how many values are still to fill in and where they are. Fill in two of "
        "them for W203 in the Workbench, and show that the number fell.",
        "W203 is reworked and saved as in task 9 (W1:2 on PCDU_J8:2), with Keep at the "
        "question Move the pin data too? (if the participant chose Move in task 9, the moderator "
        "puts back W203.yml and W203.meta.yaml of the copy and makes the rework again with Keep); "
        "the Workbench shows the flatsat copy. The command drc --project . --to-fill-in in the "
        "copy starts with 10 values to fill in, in 1 of 14 harnesses (W203.yml 10); 3 values "
        "only on the printed plan.",
        "The participant names the count 10 (the head of the System tab or its tooltip, the "
        "command, or the sheet To fill in of the project report), all of them in W203 and "
        "nearly all for the pin PCDU_J8:2. They fill in the Signal RTN_BAT and the Level 0V of "
        "that pin in the Inspector and save W203; the count then reads 8 (W203.yml 8).",
        watch="With a harness open, the head on a laptop screen leaves the count out (point at "
        "it: the tooltip holds it); the grey return (auto) in Role taken for a value; the "
        "Location of a splice (W104, W201, W206) looked for in the Workbench, where it has no "
        "field (it is written on the printed plan); the values of the old pin 3 copied by hand "
        "or not; the harness left unsaved, so the count does not fall.",
        title="Bring down the values to fill in",
        more=(("C", "Write the project report"),),
    ),
    Task(
        "ait_graphviz",
        "Start the Workbench",
        "The Workbench says at its start that Graphviz did not answer. Find out what that means "
        "for your work today: try to see the drawing of W201 and to export it, and say what you "
        "would do next.",
        "The Workbench of the copy of the program whose Graphviz does not answer (see Before "
        "the session) shows its start card with no file open.",
        "The participant reads the start card (Graphviz did not answer within 2 s, also on a "
        "second try) and says that editing still works. They open W201, read on the Preview "
        "after about a minute that the picture was not drawn (Graphviz dot did not finish in "
        "30 s and was stopped, also on a second try) and export: they say that the export made "
        "the plan and the rule report but not the drawing, the BOM or the PDF, that the old "
        "drawing files in out must not be handed over, and they name the section Graphviz dot "
        "did not finish of Troubleshooting as the next step.",
        watch="The Workbench gives no sign for about a minute after Ctrl+E while it asks "
        "Graphviz for its version: whether the participant presses again, types into a "
        "field or ends the program; dot -V typed in a terminal, which checks another Graphviz "
        "than the one of the program; the line that the outputs in the folder are "
        "current, read before the export as nothing to do; the old drawing files in out taken "
        "as new.",
        title="Work on while Graphviz does not answer",
    ),
)

# A systems engineer's day by keyboard only (roadmap R117, R124), on the block diagram of a copy
# of the flatsat example that the moderator tagged as review-1.
SE_DAY = (
    Task(
        "se_unit",
        "Work on the diagram by keyboard",
        "The flatsat gets a GPS receiver. Add a unit named GPS, for the model Flatsat, in the "
        "subsystem Avionics.",
        "The block diagram of the flatsat copy is open on the System tab; the mouse is out of "
        "reach.",
        "A block GPS with the model Flatsat is in the subsystem Avionics, made with the keyboard "
        "only.",
        part="C",
        watch="How the participant gets the focus onto the canvas (Ctrl+1, Tab); B typed into a "
        "field; whether the Subsystem it shows (Avionics, the frame in the middle of the "
        "maximised window) is read, or an arrow key moves it off; the moment they reach for the "
        "mouse.",
        title="Add a unit",
        lead="To add a unit:",
    ),
    Task(
        "se_link",
        "Work on the diagram by keyboard",
        "The GPS sends its data to the OBC. Add a data link from the GPS to the OBC and name it "
        "RS422 GPS data.",
        "The block diagram shows the unit GPS in Avionics; the mouse is out of reach.",
        "A link of type data from GPS to OBC named RS422 GPS data is in the diagram, made with "
        "the keyboard only.",
        part="C",
        watch="How the participant selects the second block for Link selected blocks "
        "(Ctrl+Shift+L): Ctrl+Space (Diagram > Keep in selection), then Tab; the type of a new "
        "link left at another type; the link named or left as it came.",
        title="Link the new unit",
        lead="To link two blocks:",
    ),
    Task(
        "se_reqs",
        "Work on the diagram by keyboard",
        "Allocate the requirement REQ-FS-001 to the link RS422 GPS data.",
        "The diagram has the link RS422 GPS data from GPS to OBC; the mouse is out of reach.",
        "The link RS422 GPS data names REQ-FS-001 in its Requirements (the status bar said "
        "Saved), done with the keyboard only.",
        part="C",
        watch="How the link is selected (Go to, Find, Tab); the ID typed into the Name or the "
        "Notes; the ID typed with a typo and the warning read.",
        title="Allocate a requirement",
        lead="To give a block or a link its requirement IDs:",
    ),
    Task(
        "se_trace",
        "Go to a harness, block or requirement",
        "Which harness builds the requirement REQ-FS-030 (telemetry and telecommands over "
        "RS422)? Open it.",
        "The block diagram of the flatsat copy is open on the System tab; the mouse is out of "
        "reach.",
        "W105.yml is open on the Harness tab (it builds IF-8 RS422 TM/TC, which carries "
        "REQ-FS-030), and the participant names it; done with the keyboard only.",
        watch="Whether Go to is found (Ctrl+P, Help > Find command…); whether the link row or the "
        "harness row is taken; the way back to the System tab (Ctrl+1).",
        title="Follow a requirement to its harness",
        lead=GOTO_OPEN,
    ),
    Task(
        "se_highlight",
        "Work on a big diagram",
        "Show the power tree of the flatsat: only the power links stand out. Tell how many links "
        "that are, then show the whole diagram again.",
        "The block diagram of the flatsat copy is on the System tab; the mouse is out of reach.",
        "The participant highlights the interface type power, says 8 of 17 links (17 with the "
        "new GPS link), and ends the highlight (Nothing, or Esc on the canvas); keyboard only.",
        part="C",
        watch="Whether Diagram > Highlight (Alt+G) is found; the count read in the head or the "
        "status bar; whether Esc ends the highlight or only the selection.",
        title="See the power tree",
        lead="To see one kind of link, for example the power tree:",
    ),
    Task(
        "se_changed",
        "See what changed since a baseline",
        "The diagram was reviewed at the Git tag review-1. Show on the diagram what changed since "
        "then, and name it.",
        "The block diagram of the flatsat copy is on the System tab with the GPS and its link "
        "added since review-1 and the Notes of TRX changed by the moderator before the session; "
        "the mouse is out of reach.",
        "Highlight > Changed since… review-1 is on, and the participant names the block TRX "
        "(which only the highlight tells), the block GPS and the link RS422 GPS data as the "
        "outlined (added or changed) items; keyboard only.",
        part="C",
        watch="Whether the tag is picked from the list or typed; blocks drawn faint taken for "
        "removed; the head line read (2 blocks and 1 link outlined); TRX missed and only what "
        "the participant remembers named.",
        title="See what changed since the review",
        lead=CHANGED_ON_DIAGRAM,
    ),
    Task(
        "se_review",
        "See what changed since a baseline",
        "Make the PDF for the review board: the block diagram with the changes since review-1 "
        "marked, on A3.",
        "The block diagram of the flatsat copy is on the System tab, with Changed since review-1 "
        "on or off; the mouse is out of reach.",
        "A PDF (A3) of the diagram with the changes since review-1 marked is written, for example "
        "system.blocks.changes-since-review-1.pdf, and the participant says where; keyboard "
        "only.",
        part="C",
        watch="A plain Export picture… taken instead (it never carries marks); the file type left "
        "at SVG; the smallest text in the message read.",
        title="Make the review PDF",
        lead=CHANGED_ON_DIAGRAM,
    ),
    # the features since 6.37.0 (roadmap R195): a signal, the project changes, a boundary
    Task(
        "se_rename",
        "Rename a signal of the project",
        "An ICD revision renames the battery signal +BAT to +28V_BAT. Rename it in every harness "
        "of the flatsat.",
        "The block diagram of the flatsat copy is on the System tab; no harness is open; the "
        "mouse is out of reach.",
        "No harness carries +BAT any more: the four pin labels of W202 and W203 read +28V_BAT "
        "(Edit > Rename signal… wrote both harnesses, each with its .bak); keyboard only.",
        part="C",
        watch="Where the participant looks for the command (Edit, Help > Find command…, the "
        "Harness tab first); the harnesses opened and changed one by one in the Inspector, and "
        "one of the chain missed; whether the list is read before Rename; whether the library "
        "entries under Named elsewhere, not changed (still +BAT) are read.",
        title="Rename a signal everywhere",
        lead="To rename it in the Workbench, also by keyboard:",
    ),
    Task(
        "se_project",
        "See what changed since a baseline",
        "The change board wants everything that changed in the flatsat since review-1, the "
        "harnesses as well as the diagram. Save the list for them as a spreadsheet, and tell "
        "which changed harnesses have no new row in their change register.",
        "The flatsat copy has the GPS, its link, the Notes of TRX and the renamed signal of "
        "task 8 since review-1; the block diagram is on the System tab; the mouse is out of "
        "reach.",
        "A list (.ods) of File > Changes in the project since… review-1 is written, and the "
        "participant names W202 and W203 as the changed harnesses without a new change "
        "register row; keyboard only.",
        part="C",
        watch="Highlight > Changed since… or Export picture with changes marked… taken "
        "instead (they show the diagram only); the revision left at another tag; whether the "
        "count line is read or the list scrolled; the file type of Export… chosen.",
        title="List the changes of the whole project",
        lead="To list the changes of the whole project, the harnesses with the diagram:",
    ),
    Task(
        "se_boundary",
        "Agree the interfaces with another team",
        "The payload team asks which interfaces they must agree with the rest of the flatsat. "
        "Show those links on the diagram, tell how many there are, and save the list for the "
        "payload team as a spreadsheet.",
        "The block diagram of the flatsat copy is on the System tab with no highlight; the "
        "mouse is out of reach.",
        "Highlight > Across the boundary of… Payload is on, the participant names the 2 links "
        "(IF-5, the 28 V power of the camera, and IF-10, the SpaceWire from the OBC), and an "
        ".ods of Diagram > Export list… (or of the project report) with the sheet Boundary "
        "Payload is written; keyboard only.",
        part="C",
        watch="Whether Across the boundary of… is found under Highlight; how the subsystem is "
        "picked in the list (arrow keys, letters); Show or Highlight > Requirement ID… taken "
        "instead; the count read in the head (2 of 17 links); whether the sheet Boundary "
        "Payload is looked for in the file.",
        title="Give the payload team its interfaces",
    ),
    Task(
        "se_propose",
        "Propose harnesses for the links not built yet",
        "The GPS also gets its 28 V power from the PCDU and sends a time pulse (PPS) to the OBC. "
        "Draw these two links (28 V power GPS, a power link from the PCDU; PPS, a discrete link "
        "to the OBC), then let the Workbench propose how the three new GPS links are built into "
        "harnesses: keep the goals of the team, but put Inside one subsystem in place of One "
        "link type per harness. Before you create the harnesses, tell which link the proposal "
        "could not judge for power and signals apart, and why. Then create them, and keep the "
        "proposal for the review board in the file proposal.txt of the project folder.",
        "The end of task 10: the GPS is in Avionics with its link IF-17 RS422 GPS data to the "
        "OBC, not built yet; the System tab shows the flatsat copy; the mouse is out of reach.",
        "IF-18 28 V power GPS (PCDU to GPS, type power) and IF-19 PPS (GPS to OBC, type "
        "discrete) are drawn; the goals read Power and signals apart, At most N plugs per "
        "harness, Inside one subsystem and Fewest harnesses, with One link type per harness "
        "unticked (Inside one subsystem after Fewest harnesses gives the same proposal); the "
        "participant names IF-19 as not judged (its type discrete has no category, and its box "
        "connector is to choose or to fill in); Create 2 writes W108.yml with IF-17 and IF-19 "
        "and W109.yml with IF-18, each with its .meta.yaml (kind Flatsat, harness.implements); "
        "proposal.txt names W108 and W109 as created, the goals in their order and IF-19 as not "
        "judged; keyboard only.",
        part="C",
        watch="Space and Enter in the goal list (Enter never creates); whether Ctrl+Up is found "
        "to rank a goal; the score line read, or only the rows; Built already, left as it is "
        "read as a problem; Alt+C found for Create; the question on the box connectors still "
        "to choose answered without reading; whether the participant looks at the links the "
        "canvas selects for a row; Esc taken for Close (it keeps the panel); the proposal "
        "taken as a design result without naming IF-19.",
        more=(("C", "Work on the diagram by keyboard"),),
        title="Let the Workbench propose the harnesses",
        lead="To propose and create them, also by keyboard:",
    ),
    Task(
        "se_category",
        "Add your own types",
        "The proposal could not judge the PPS link for power and signals apart, because its "
        "interface type discrete says nothing about it. Mark the type discrete as a signal "
        "type, so that the next proposal judges such links.",
        "The end of task 11: W108 and W109 are created; the System tab shows the flatsat copy; "
        "the mouse is out of reach.",
        "config/types.json of the copy gives the interface type discrete the category signal: "
        "the Types window shows category signal in its row and the line Done: config/types.json: "
        "written; keyboard only.",
        part="D",
        watch="Enter, Enter on the question that lists the change: Enter keeps Cancel, and the "
        "window says only Nothing changed.; signal typed into Text or Lines it must "
        "carry instead of Category; the category looked for in the Properties of the link; "
        "power typed, or the type power changed instead of discrete.",
        title="Mark an interface type as signal",
        lead="To mark an interface type as power or signal, also by keyboard:",
    ),
    Task(
        "se_team_goals",
        "Save and apply a team standard",
        "A colleague plans the next links in another copy of the flatsat, P01-seat2. Make the "
        "goal order of task 11 the goals of the team, save the config of your copy as the team "
        "standard Flatsat team in the folder P01-standards, and show that the copy P01-seat2 "
        "starts Propose harnesses from your goals.",
        "The end of task 12; the folders P01-standards (empty) and P01-seat2 (a flatsat copy "
        "without config/proposal.json) are next to the copy (see Before the session); the "
        "System tab shows the flatsat copy; the mouse is out of reach.",
        "config/proposal.json of the copy lists the goals apart, plugs, subsystem and fewest "
        "with max_plugs 4 (Save for team, answered Yes); P01-standards holds the standard "
        "Flatsat team with that proposal.json; in P01-seat2, Apply to this config… wrote "
        "proposal.json (Applied Flatsat team: proposal.json: new), and its Propose harnesses "
        "says These are the goals of the team (config/proposal.json) with the same order; "
        "keyboard only.",
        part="D",
        watch="Enter on the question of Save for team keeps No (the default); the goals ranked "
        "again in the window, but Escape pressed before Save for team; Save this config as "
        "standard… writes at once and names no file; in P01-seat2 the line No standard "
        "in this folder yet under a table that lists one; Enter on Apply keeps Cancel "
        "and the window says only Nothing written.; Power and signals apart (not "
        "checked) read as a missing file; the standard applied to the first copy "
        "again instead of P01-seat2.",
        title="Give your goals to the team",
        lead="To give the goals of **Propose harnesses** to the team, also by keyboard:",
    ),
)

# The relay lead that a supplier wrote by hand (task ait_yaml): YAML reads the pin label NO as
# false and the pin 010 as the octal number 8. EXAMPLE data.
SUPPLIER_FILE = """\
# EXAMPLE: a relay lead written by hand by a supplier. It is not a real design.
connectors:
  K1:
    type: Relay socket
    pins: [1, 2, 010]
    pinlabels: [COM, NO, NC]
  X1:
    type: D-sub 9
    subtype: female
    pins: [1, 2, 3]
cables:
  W1:
    wirecount: 3
    colors: [BK, RD, BU]
connections:
- - K1: [1, 2, 010]
  - W1: [1, 2, 3]
  - X1: [1, 2, 3]
"""

# The moderator prepares a new copy for each participant, so that one session never starts from
# the work of another.
AIT_SETUP = (
    "Git is installed (and Graphviz when the program came with pip: the packages bring their own). "
    "Prepare a new copy for each participant:",
    "",
    "1. In the Workbench, choose **File > Open example…**, select `flatsat/`, click **Choose…**, "
    "select a new empty folder (for example `P01-flatsat`) and click **Copy and open**. Close "
    "the Workbench.",
    "2. In a terminal in that folder, make the delivery: export every harness with its PDF for "
    "print (no connection overview: task 7 asks for it), commit and tag it:",
    "",
    "   ```",
    "   harness-design-studio export --project . --pdf -o out",
    "   git init -q",
    "   git add -A",
    '   git -c user.name="Moderator" -c user.email="moderator@example.invalid" commit -q -m '
    '"Delivery 1 (EXAMPLE)"',
    "   git tag delivered-1",
    "   ```",
    "",
    "3. Start the Workbench, clear the list of recent files (right-click a row, **Clear list**), "
    "click **Block diagram…** and choose the folder: the System tab shows the flatsat.",
    "4. Make a folder `P01-supplier` next to the copy (not in it) and save in it, with a text "
    "editor, the file `K1.yml` with exactly these lines (task 13 opens it; keep `NO` and `010` "
    "without quotes):",
    "",
    *(f"   {line}" if line else "" for line in ("```yaml", *SUPPLIER_FILE.splitlines(), "```")),
    "",
    "Before task 9, in a break of five minutes, give the copy the results of the bench: open "
    "`out/W202.ods` of the copy in a spreadsheet program, type `pass` in the column *Result* "
    "(H) of the four tests on the sheet *Test* (rows 4 to 7) and `EXAMPLE bench` in *Checked "
    "by* (I), and save it in its own format (.ods). Do the same in `out/W203.ods`. Close the "
    "spreadsheet program. The tasks 9 and 10 read these results.",
    "",
    "Before task 15, make a copy of the program whose Graphviz does not answer, as a `dot` that "
    "hangs after its work does on some Windows computers. Prepare it on Ubuntu with the `.tar.gz` "
    "of this release; with the `.deb` or on Windows, leave task 15 out (no answer in its column). "
    "Close the Workbench, unpack the `.tar.gz` into a new folder, rename its file "
    "`graphviz/bin/dot` to `dot.real`, save in its place a text file `dot` with the two lines "
    "`#!/bin/sh` and `exec sleep 600`, and make it executable (`chmod +x dot`). Start the "
    "Workbench of that folder (`./harness-design-studio-gui`): it shows the start card. Delete "
    "the folder after the session.",
    "",
    "When a task fails, bring its start state about yourself before the next task.",
)
SE_SETUP = (
    "Git is installed. Prepare a new copy for each participant:",
    "",
    "1. In the Workbench, choose **File > Open example…**, select `flatsat/`, click **Choose…**, "
    "select a new empty folder (for example `P01-flatsat`) and click **Copy and open**. Do the "
    "same once more into a second empty folder `P01-seat2` next to it (task 13 uses it). Close "
    "the Workbench.",
    "2. In a terminal in the folder `P01-flatsat`, record the reviewed diagram:",
    "",
    "   ```",
    "   git init -q",
    "   git add -A",
    '   git -c user.name="Moderator" -c user.email="moderator@example.invalid" commit -q -m '
    '"Review 1 (EXAMPLE)"',
    "   git tag review-1",
    "   ```",
    "",
    "3. Start the Workbench, maximise its window, clear the list of recent files (right-click a "
    "row, **Clear list**), click **Block diagram…** and choose the folder `P01-flatsat`: the "
    "System tab shows the flatsat.",
    "4. Make one change that the participant does not know of (task 6 asks for it): click the "
    "block TRX, type `S-band transceiver from a new supplier (EXAMPLE)` into its **Notes** in the "
    "Properties, push Enter (the diagram is saved at once) and click an empty place of the "
    "canvas.",
    "5. For task 13, delete the file `config/proposal.json` of `P01-seat2` (the colleague has no "
    "goals of the team yet) and make an empty folder `P01-standards` next to the copy (the "
    "standards folder of the team). Put the mouse out of reach.",
    "",
    "A task counts as a success only when it was done with the keyboard alone. When the "
    "participant cannot go on without the mouse, note where, write `0`, and let them finish with "
    "the mouse, so that the next task starts from its start state.",
)


@dataclass(frozen=True)
class Kit:
    """One set of tasks and the files that `sheets` writes for it."""

    key: str  # the name of `--kit`, and the prefix of its files (none for the workbench)
    title: str  # what the session is about, in the title of the sheets
    tasks: tuple[Task, ...]
    intro: tuple[str, ...] = ()  # more lines for the participant: the scenario
    setup: tuple[str, ...] = ()  # how the moderator prepares the start state
    prefix: str = ""

    def file(self, name: str) -> str:
        return self.prefix + name


WORKBENCH = Kit("workbench", "the Workbench", TASKS)
AIT_KIT = Kit(
    "ait-day",
    "an AIT day, a change after delivery",
    AIT_DAY,
    intro=(
        "You are the AIT engineer of the flatsat. Its harnesses were delivered to the bench, and",
        "the bench reports changes. The tasks follow one another, as in a working day.",
    ),
    setup=AIT_SETUP,
    prefix="ait-day-",
)
SE_KIT = Kit(
    "se-day",
    "a systems engineer's day, by keyboard",
    SE_DAY,
    intro=(
        "You are the systems engineer of the flatsat. Work with the keyboard only: the mouse",
        "stays out of reach. If you cannot go on without it, say *mouse*. The tasks follow one",
        "another, as in a working day.",
    ),
    setup=SE_SETUP,
    prefix="se-day-",
)
KITS = (WORKBENCH, AIT_KIT, SE_KIT)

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


DELIMITERS = (",", ";", "\t")  # a comma, a semicolon (a German locale saves so), a tab


def delimiter_of(text: str) -> str:
    """The separator of the cells of a table of answers: the one of `DELIMITERS` that the
    heading row holds most often (a comma when it holds none)."""
    head = text.lstrip("\ufeff").splitlines()[0] if text.strip() else ""
    return max(DELIMITERS, key=head.count) if any(d in head for d in DELIMITERS) else ","


def kit_of(text: str, name: str = "") -> Kit:
    """The set of tasks of a table of answers (CSV text), found by its columns: those of the
    `answers.csv` that `sheets` wrote for it. Another heading row is refused, with the columns
    of the set that the file `name` asks for by its prefix (`se-day-answers.csv`), else of the
    set that it comes closest to; a heading that shares no column with any set names the
    answer files of all of them."""
    head = next(csv.reader(io.StringIO(text.lstrip("\ufeff")), delimiter=delimiter_of(text)), [])
    head = [h.strip() for h in head]
    for kit in KITS:
        if head == columns(kit.tasks):
            return kit
    got = ", ".join(head) or "none"
    named = [k for k in KITS if k.prefix and Path(name).name.startswith(k.prefix)]
    shared = {k.key: len(set(head) & set(columns(k.tasks))) for k in KITS}
    near = named[0] if named else max(KITS, key=lambda k: shared[k.key])
    if not named and len(set(shared.values())) == 1:  # no set comes closer than another
        files = ", ".join(k.file("answers.csv") for k in KITS)
        raise KitError(
            f"the columns are {got}; give exactly the columns of the table of answers of the "
            f"tasks that you ran ({files}, as `sheets` writes them)"
        )
    raise KitError(
        f"the columns are {got}; give exactly {', '.join(columns(near.tasks))} "
        f"(the columns of {near.file('answers.csv')}, {near.title})"
    )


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
    sus: Fraction | None  # None: not all ten answers given (`blank` names the missing ones)
    tasks: dict[str, bool | None]  # task id -> success, failure or not tried
    blank: tuple[str, ...] = ()  # the SUS columns left blank

    def why_no_sus(self) -> str:
        """Which SUS answers are blank, in words (`sus_4 blank`, `sus_1 to sus_10 blank`)."""
        if len(self.blank) == SUS_ITEMS:
            return f"sus_1 to sus_{SUS_ITEMS} blank"
        return f"{', '.join(self.blank)} blank"


def _answer(row: int, name: str, text: str) -> int | None:
    """A SUS answer: 1 to 5, or None when the cell is blank."""
    if not text.strip():
        return None
    if not re.fullmatch(r"[1-5]", text.strip()):
        raise KitError(f"row {row}, {name}: give a whole number from 1 to 5")
    return int(text)


def _outcome(row: int, name: str, text: str) -> bool | None:
    value = text.strip()
    if value not in ("", "0", "1"):
        raise KitError(f"row {row}, {name}: give 1 (success), 0 (failure) or nothing")
    return None if value == "" else value == "1"


def read_answers(text: str, tasks: Sequence[Task] = TASKS) -> list[Result]:
    """The results of each row of a table of answers (CSV text with a heading row, its cells
    separated by commas, semicolons or tabs)."""
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")), delimiter=delimiter_of(text))
    want = columns(tasks)
    if reader.fieldnames is not None:
        reader.fieldnames = [f.strip() for f in reader.fieldnames]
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
        blank = tuple(f"sus_{n}" for n, a in enumerate(sus, start=1) if a is None)
        given = [a for a in sus if a is not None]
        score = None if blank else sus_score(given)
        results.append(Result(who, score, done, blank))
    if not results:
        raise KitError("the table holds no answers")
    return results


def _number(v: Fraction) -> int | float:
    return int(v) if v.denominator == 1 else float(v)


def summary(results: Sequence[Result], tasks: Sequence[Task] = TASKS) -> dict[str, Any]:
    """The SUS score of each participant with all ten answers and their mean (None when no
    row has them), the participants without a SUS score and why; the success rate of each task
    (None when nobody tried it) and of all tasks together, from every row."""
    sus = {r.participant: r.sus for r in results if r.sus is not None}
    mean = sum(sus.values(), Fraction(0)) / len(sus) if sus else None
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
        "sus": {who: _number(score) for who, score in sus.items()},
        "sus_mean": None if mean is None else _number(mean),
        "sus_not_scored": {r.participant: r.why_no_sus() for r in results if r.sus is None},
        "tasks": per_task,
        "success_rate": _number(Fraction(done_all, tried_all)) if tried_all else None,
    }


def _percent(rate: float | None) -> str:
    return "not tried" if rate is None else f"{rate * 100:.1f} %"


def summary_text(s: dict[str, Any]) -> str:
    lines = [f"Tasks: {s['kit']}"] if "kit" in s else []
    lines.append(f"Participants: {s['participants']}")
    missing = s.get("sus_not_scored", {})
    if s["sus_mean"] is None:
        lines.append("Mean SUS score: none (no participant gave all ten answers)")
    elif missing:
        lines.append(
            f"Mean SUS score: {s['sus_mean']:g} ({len(s['sus'])} of {s['participants']} "
            "participants gave all ten answers)"
        )
    else:
        lines.append(f"Mean SUS score: {s['sus_mean']:g}")
    lines += [f"  {who}: SUS {score:g}" for who, score in s["sus"].items()]
    lines += [f"  {who}: SUS not scored ({why})" for who, why in missing.items()]
    lines.append(f"Success rate of all tasks: {_percent(s['success_rate'])}")
    for tid, t in s["tasks"].items():
        lines.append(f"  {tid}: {t['success']} of {t['tried']} ({_percent(t['rate'])})")
    return "\n".join(lines) + "\n"


# ---- the task sheets ----------------------------------------------------------------------------


def guide_part(text: str, part: str = "A") -> str:
    """The text of `## Part <part>` of the guide, up to the next `## ` heading."""
    m = re.search(rf"^## Part {re.escape(part)}\b.*?(?=^## |\Z)", text, re.M | re.S)
    return m.group(0) if m else ""


def guide_steps(text: str, heading: str, part: str = "A", lead: str = "") -> list[str]:
    """The numbered steps under `### heading` of Part `part` of the guide, as written there, with
    the line that leads into each list of steps (such as "To draw a wire:"); with `lead`, only
    that line and the list under it."""
    body = guide_part(text, part)
    m = re.search(rf"^### {re.escape(heading)}\n(.*?)(?=^##)", body + "\n##", re.M | re.S)
    if m is None:
        raise KitError(f"{GUIDE.name} has no task heading '### {heading}' in Part {part}")
    lines = [x for x in m.group(1).splitlines() if re.match(r"\d+\. |[A-Z].*:$", x)]
    step = [bool(re.match(r"\d+\. ", x)) for x in lines]
    # a line that leads into no list (such as "Before it writes anything, it asks when:" over
    # a list of bullets) is not a step
    lines = [x for n, x in enumerate(lines) if step[n] or step[n + 1 : n + 2] == [True]]
    if not any(step):
        raise KitError(f"{GUIDE.name}, '### {heading}': no numbered steps")
    if lead:
        if lead not in lines:
            raise KitError(f"{GUIDE.name}, '### {heading}': no line '{lead}'")
        at = lines.index(lead) + 1
        end = next((n for n in range(at, len(lines)) if not re.match(r"\d+\. ", lines[n])), None)
        return lines[at - 1 : end]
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


def _title(kit: Kit) -> str:
    return "the Workbench" if kit is WORKBENCH else f"the Workbench, {kit.title}"


def tasks_sheet(kit: Kit = WORKBENCH) -> str:
    out = [
        f"# Usability test of {_title(kit)}: your tasks",
        "",
        "Do each task in the Workbench. Think aloud while you work. Say *done* when you think",
        "that the task is complete, or *stop* when you want to stop it. There is no wrong answer:",
        "the test checks the Workbench, not you. All data is fictitious (EXAMPLE).",
        "",
    ]
    if kit.intro:
        out += [*kit.intro, ""]
    for n, t in enumerate(kit.tasks, start=1):
        out += [f"## Task {n}: {t.name}", "", t.goal, ""]
    return "\n".join(out)


def moderator_sheet(guide: str, kit: Kit = WORKBENCH) -> str:
    answers = kit.file("answers.csv")
    out = [
        f"# Usability test of {_title(kit)}: the moderator sheet",
        "",
        "Record each participant as a code (P01, P02, ...), never with a name. Write the",
        f"answers into `{answers}`: `1` for a success, `0` for a failure, nothing when the",
        "participant did not try the task. Then, in the folder of `usability_kit.py` (the folder",
        f"`{KIT_FOLDER}` of the release bundle, or `tools` of the repository), type",
        f"`python usability_kit.py score {answers}`. It needs Python 3.11 or later and nothing",
        "else.",
        "",
        "The reference steps below are copied from *Getting started* (Help > User manual in the",
        "Workbench, and the user manual PDF in the documentation of the program).",
        "",
    ]
    if kit.setup:
        out += ["## Before the session", "", *kit.setup, ""]
    for n, t in enumerate(kit.tasks, start=1):
        out += [
            f"## Task {n}: {t.name} (`task_{t.id}`)",
            "",
            f"- Goal: {t.goal}",
            f"- Start: {t.start}",
            f"- Success: {t.success}",
            *([f"- Watch for: {t.watch}"] if t.watch else []),
            "",
        ]
        for part, heading, lead in t.sections():
            out += [
                f"Reference steps (Getting started, Part {part}, *{heading}*):",
                "",
                *_steps(guide_steps(guide, heading, part, lead)),
                "",
            ]
    out += [
        "## After the tasks: the System Usability Scale",
        "",
        "Read each statement. The participant answers from 1 (strongly disagree) to 5",
        "(strongly agree). Write the answer into the column `sus_<n>`.",
        "",
        "A SUS score needs all ten answers. Leave an answer that the participant did not give",
        "blank, and never make one up: the row then gets no SUS score, its tasks still count,",
        "and `score` names the row.",
        "",
        *(f"{n}. {s}" for n, s in enumerate(SUS_STATEMENTS, start=1)),
        "",
    ]
    return "\n".join(out)


def sheet_files(guide: str, kit: Kit = WORKBENCH) -> dict[str, str]:
    """{file name: text} of tasks.md, moderator.md and answers.csv of `kit` (with its prefix),
    from the text of the guide."""
    return {
        kit.file("tasks.md"): tasks_sheet(kit),
        kit.file("moderator.md"): moderator_sheet(guide, kit),
        kit.file("answers.csv"): ",".join(columns(kit.tasks)) + "\n",
    }


def bundle_files(guide: str) -> dict[str, str]:
    """{file name: text} of the sheets of every set, as the release bundle holds them in its
    folder `usability-kit/` beside this script and the README (bundle_readme)."""
    return {name: body for kit in KITS for name, body in sheet_files(guide, kit).items()}


def bundle_readme(version: str) -> str:
    """The README.txt of the folder `usability-kit/` of the release bundle."""
    lines = [
        f"Harness Design Studio {version}: usability kit",
        "",
        "The material of a usability test of the Workbench, with one moderator and one",
        "participant at a time. Three sets of tasks:",
        "  tasks.md, moderator.md, answers.csv",
        "            the Workbench tasks of Getting started, on an empty harness and on the",
        "            example project (File > Open example...)",
        "  ait-day-tasks.md, ait-day-moderator.md, ait-day-answers.csv",
        "            an AIT engineer's day, a change after delivery, on a copy of the flatsat",
        "            example",
        "  se-day-tasks.md, se-day-moderator.md, se-day-answers.csv",
        "            a systems engineer's day on the block diagram of the flatsat example, by",
        "            keyboard only",
        "  usability_kit.py",
        "            scores a table of answers: the SUS score of each participant and the",
        "            success rate of each task",
        "",
        "Print the tasks sheet for the participant and the moderator sheet for yourself. The",
        "moderator sheet says how to prepare the start state with the installed program (and",
        "Git for the two days), what counts as a success, what to watch for, and the steps of",
        "Getting started for each task. Copy the answers file of the set, fill it in with",
        "participant codes (P01, P02, ...), never names, then type in this folder:",
        "",
        "  python usability_kit.py score ait-day-answers.csv",
        "",
        "It needs Python 3.11 or later and nothing else; it does not use the network.",
        "The sheets match the program of this release. To write them again for another",
        "version of Getting started, use tools/usability_kit.py sheets in the repository.",
        "",
    ]
    return "\n".join(lines)


def write_sheets(out: Path, guide: Path = GUIDE, kit: Kit = WORKBENCH) -> list[Path]:
    """Write tasks.md, moderator.md and answers.csv of `kit` (with its prefix) into `out` and
    return them."""
    if not guide.is_file():
        raise KitError(
            f"{guide} is not here. The sheets of the release bundle (folder {KIT_FOLDER}) are"
            " written already; to write them again, use tools/usability_kit.py of the repository"
        )
    text = guide.read_text(encoding="utf-8")
    out.mkdir(parents=True, exist_ok=True)
    files = sheet_files(text, kit)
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
    s.add_argument(
        "--kit",
        choices=[*(k.key for k in KITS), "all"],
        default="all",
        help="the set of tasks (default: all three)",
    )
    c = sub.add_parser("score", help="the SUS score and the success rate of a table of answers")
    c.add_argument("answers", type=Path)
    c.add_argument("--json", action="store_true", help="print JSON")
    args = p.parse_args(argv)
    try:
        if args.command == "sheets":
            for kit in KITS:
                if args.kit in (kit.key, "all"):
                    for path in write_sheets(args.out, kit=kit):
                        print(path)
            return 0
        text = args.answers.read_text(encoding="utf-8-sig")
        kit = kit_of(text, args.answers.name)
        result = {"kit": kit.key, **summary(read_answers(text, kit.tasks), kit.tasks)}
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
