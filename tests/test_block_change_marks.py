# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The changes since a Git revision marked on a picture of the block diagram for a review board
(`blocks export --mark-changes REV`, roadmap R73): a dashed outline in the accent colour around
each added or changed block and frame, a pale band under each changed line, and a legend line
under the title that names what was removed. Off by default. The devices are EXAMPLE data."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from hds import cli
from hds.block_changes import change_marks, changed_keys, read_changes, removed_words
from hds.block_outputs import (
    MARK,
    MARK_BAND,
    ChangeMarks,
    drawing,
    mark_legend_text,
    pdf,
    png,
    svg,
)
from hds.blocks import FILE_NAME, load_blocks
from hds.git_show import git_tags

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="Git is not installed")

PLAN = """\
format: 1
title: Marks test (EXAMPLE)
subsystems:
  Avionics: {}
  AOCS: {}
blocks:
  OBC: {type: flight, models: [FM], subsystem: Avionics}
  PCDU: {type: flight, models: [FM]}
  STR: {type: flight, models: [FM], subsystem: AOCS}
  RW: {type: flight, models: [FM], subsystem: AOCS}
interfaces:
- {id: IF-1, from: PCDU, to: OBC, name: 28 V power, type: power}
- {id: IF-2, from: OBC, to: STR, name: RS422 star tracker, type: data}
- {id: IF-3, from: OBC, to: RW, name: RS422 wheel, type: data}
"""
NOW = (
    PLAN.replace("name: RS422 star tracker,", "name: RS422 star tracker nominal,")
    .replace("- {id: IF-3, from: OBC, to: RW, name: RS422 wheel, type: data}\n", "")
    .replace("PCDU: {type: flight, models: [FM]}", "PCDU: {type: flight, models: [FM, EM]}")
)


def git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=EXAMPLE", "-c", "user.email=example@example.invalid", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "project"
    folder.mkdir()
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    git(folder, "init", "-q")
    git(folder, "add", ".")
    git(folder, "commit", "-q", "-m", "baseline")
    git(folder, "tag", "v1")
    (folder / FILE_NAME).write_text(NOW, encoding="utf-8")
    return folder


def _marks(folder: Path, rev: str = "v1") -> ChangeMarks:
    return change_marks(read_changes(folder, rev))


# ---- R-VIEW-14: the marks on the drawing --------------------------------------------------------
@needs_git
def test_the_changes_become_marks(project: Path) -> None:
    changes = read_changes(project, "v1")
    assert changed_keys(changes) == {"block:PCDU", "interface:IF-2"}
    assert removed_words(changes) == ("IF-3 (OBC - RW)",)
    marks = change_marks(changes)
    assert marks == ChangeMarks("v1", frozenset(changed_keys(changes)), ("IF-3 (OBC - RW)",))


@needs_git
def test_marks_outline_blocks_band_lines_and_add_a_legend(project: Path) -> None:
    d = load_blocks(project / FILE_NAME)
    marks = _marks(project)
    text = svg(d, marks=marks)
    # the outline of PCDU (dashed, accent) and the band under IF-2
    assert text.count(f'stroke="{MARK}"') == 2  # PCDU and the legend sample
    assert f'stroke="{MARK_BAND[0]}"' in text
    assert "Outlined: added or changed since v1 (1 block, 1 link)" in text
    assert "removed: IF-3 (OBC - RW)" in text
    shapes = drawing(d, marks=marks).shapes
    outlined = {s.key for s in shapes if getattr(s, "colour", "") == MARK and s.key}
    assert outlined == {"block:PCDU"}
    banded = {s.key for s in shapes if getattr(s, "colour", "") == MARK_BAND[0] and s.key}
    assert banded == {"interface:IF-2"}


@needs_git
def test_without_marks_the_pictures_are_as_before(project: Path) -> None:
    d = load_blocks(project / FILE_NAME)
    assert svg(d) == svg(d, marks=None)
    assert png(d) == png(d, marks=None)
    assert "Outlined" not in svg(d)
    assert png(d) != png(d, marks=_marks(project))
    plain, marked = pdf(d, heading="Project x"), pdf(d, heading="Project x", marks=_marks(project))
    assert plain.startswith(b"%PDF") and marked.startswith(b"%PDF") and plain != marked


def test_frames_folded_boxes_and_the_legend_words() -> None:
    d = load_blocks_text(PLAN)
    marks = ChangeMarks("v2", frozenset({"subsystem:Avionics", "block:STR"}))
    shapes = drawing(d, marks=marks).shapes
    assert {s.key for s in shapes if getattr(s, "colour", "") == MARK and s.key} == {
        "subsystem:Avionics",
        "block:STR",
    }
    # AOCS folded: its box is outlined, as it holds STR
    folded = load_blocks_text(PLAN.replace("  AOCS: {}", "  AOCS: {folded: true}"))
    shapes = drawing(folded, marks=marks).shapes
    keys = {s.key for s in shapes if getattr(s, "colour", "") == MARK and s.key}
    assert keys == {"subsystem:Avionics", "block:AOCS"}
    assert "2 subsystems" in svg(folded, marks=marks)
    # the legend: removed items counted after five, the title, nothing drawn
    many = ChangeMarks("v2", frozenset(), tuple(f"IF-{n}" for n in range(1, 9)), title=True)
    words = mark_legend_text(many, (0, 0, 0))
    assert words.startswith("Nothing drawn here was added or changed since v2")
    assert "removed: IF-1, IF-2, IF-3, IF-4, IF-5 and 3 more" in words
    assert words.endswith("title changed")


def test_a_subsystem_picture_counts_only_what_it_draws() -> None:
    d = load_blocks_text(PLAN)
    marks = ChangeMarks("v2", frozenset({"block:PCDU", "interface:IF-2"}))
    text = svg(d, subsystem="AOCS", marks=marks)
    assert "(1 link)" in text  # IF-2 to STR is drawn; PCDU is not a partner of AOCS


def load_blocks_text(text: str):
    from hds.block_changes import parse_blocks

    return parse_blocks(text, FILE_NAME)


# ---- the command --------------------------------------------------------------------------------
@needs_git
def test_blocks_export_mark_changes(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = project / "out"
    code = cli.main(["blocks", "export", str(project), "-o", str(out), "--mark-changes", "v1"])
    assert code == 0
    said = capsys.readouterr().out
    assert "marking the changes since v1: 2 items added or changed, 1 removed" in said
    text = (out / "system.blocks.changes-since-v1.svg").read_text(encoding="utf-8")
    assert "Outlined: added or changed since v1" in text
    assert (out / "system.blocks.changes-since-v1.png").read_bytes().startswith(b"\x89PNG")
    assert not (out / "system.blocks.svg").exists()  # DOCS-06: the plain picture stays
    code = cli.main(
        ["blocks", "export", str(project), "-o", str(out), "--pdf", "--mark-changes", "v1"]
    )
    pdf = out / "system.blocks.changes-since-v1.pdf"
    assert code == 0 and pdf.read_bytes().startswith(b"%PDF")
    # off by default: the plain export is the plain drawing
    plain = project / "plain"
    assert cli.main(["blocks", "export", str(project), "-o", str(plain), "--svg"]) == 0
    d = load_blocks(project / FILE_NAME)
    assert (plain / "system.blocks.svg").read_text(encoding="utf-8") == svg(d)


@needs_git
def test_a_wrong_revision_writes_nothing(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = project / "none"
    code = cli.main(["blocks", "export", str(project), "-o", str(out), "--mark-changes", "nope"])
    assert code == 1
    err = capsys.readouterr().err
    assert "--mark-changes" in err and "Nothing was written" in err
    assert not out.exists()


def test_outside_git_it_says_so(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    folder = tmp_path / "loose"
    folder.mkdir()
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    assert git_tags(folder) == []
    code = cli.main(["blocks", "export", str(folder), "--mark-changes", "v1"])
    assert code == 1
    assert "Nothing was written" in capsys.readouterr().err
    assert not (folder / "system.blocks.svg").exists()


@needs_git
def test_the_tags_newest_first(project: Path) -> None:
    git(project, "commit", "-q", "-a", "-m", "revision B")
    git(project, "tag", "v2")
    assert git_tags(project) == ["v2", "v1"]
