# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""HF5 batch J8 (newcomer paths and change marks), the parts without a window:

- HF5-17: a link of two flight blocks with no model ticked says so in Check and in New
  harnesses… ("OBC and PL have no models yet: tick them in the Properties"), not "no model in
  common"; the Quick start says to tick the models;
- HF5-19: the Quick start "Build a harness" says to choose Show first;
- HF5-27: `--mark-changes REV` on a folder that had no block diagram at REV says why every item
  is outlined, in the command output and in the legend.

The devices are EXAMPLE data."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from hds import cli
from hds.block_changes import change_marks, read_changes
from hds.block_harness import batch_rows
from hds.block_outputs import ChangeMarks, mark_legend_text
from hds.blocks import FILE_NAME, Diagram, blocks_from_text

ROOT = Path(__file__).resolve().parents[1]
QUICK = ROOT / "docs" / "QUICK_START.md"
needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="Git is not installed")

PLAN = """\
format: 1
title: Newcomer (EXAMPLE)
blocks:
  OBC: {type: flight}
  PL: {type: flight}
  PCDU: {type: flight, models: [FM]}
  STR: {type: flight, models: [EM]}
interfaces:
- {id: IF-1, from: OBC, to: PL, name: RS422 data, type: data}
- {id: IF-2, from: PCDU, to: OBC, name: 28 V power, type: power}
- {id: IF-3, from: PCDU, to: STR, name: 28 V power, type: power}
"""


def _diagram() -> Diagram:
    return blocks_from_text(Path(FILE_NAME), PLAN)


# ---- HF5-17 -------------------------------------------------------------------------------------
def test_check_says_which_blocks_have_no_models_yet() -> None:
    found = {p.target: p.message for p in _diagram().check() if p.code == "no-common-model"}
    assert found["IF-1"] == "OBC and PL have no models yet: tick them in the Properties."
    assert found["IF-2"] == "OBC has no models yet: tick them in the Properties."
    assert found["IF-3"] == (
        "the two flight blocks have no model in common, so no harness can implement the interface."
    )


def test_new_harnesses_gives_the_same_note() -> None:
    rows = {r.interface: r for r in batch_rows(_diagram(), None, {}, set(), ["IF-1"])}
    assert rows["IF-1"].note == "OBC and PL have no models yet: tick them in the Properties"
    assert not rows["IF-1"].tick


def test_the_quick_start_says_to_tick_the_models_and_choose_show() -> None:
    page = QUICK.read_text(encoding="utf-8")
    plan = page.split("## Plan the system", 1)[1].split("## Build a harness", 1)[0]
    assert "tick its models" in plan
    build = page.split("## Build a harness", 1)[1]
    assert "Choose the model you build in **Show**" in build
    assert "*New harness (FM)…*" in build
    assert "next free number" in build


# ---- HF5-27 -------------------------------------------------------------------------------------
def test_the_legend_says_why_every_item_is_outlined() -> None:
    text = mark_legend_text(ChangeMarks("v1", all_new=True), (6, 9, 13))
    assert text == (
        "v1 has no block diagram in this folder: every item is new "
        "(9 blocks, 13 links, 6 subsystems)"
    )
    plain = mark_legend_text(ChangeMarks("v1"), (0, 1, 0))
    assert plain.startswith("Outlined: added or changed since v1")


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=EXAMPLE", "-c", "user.email=example@example.invalid", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


@needs_git
def test_mark_changes_on_a_folder_with_no_diagram_at_the_revision(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "README.txt").write_text("EXAMPLE\n", encoding="utf-8")
    _git(repo, "init", "-q")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "baseline")
    _git(repo, "tag", "v1")
    folder = repo / "moved"
    folder.mkdir()
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    marks = change_marks(read_changes(folder, "v1"))
    assert marks.all_new and len(marks.keys) == 7
    code = cli.main(["blocks", "export", str(folder), "--svg", "--mark-changes", "v1"])
    out = capsys.readouterr().out
    assert code == 0
    assert "v1 has no block diagram in this folder: every item is new." in out
    svg = (folder / "system.blocks.changes-since-v1.svg").read_text(encoding="utf-8")
    assert "v1 has no block diagram in this folder: every item is new" in svg
