# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R175 batch K5: the R174 check pass findings CHKF-11 and CHKF-12 in the core and on the
command line (R-CHKF-11, R-CHKF-12).

CHKF-11: a save of the System tab wrote the whole diagram over a file that another Workbench
(after Edit anyway) or `blocks rename` had changed, and their blocks were gone. `merged` puts a
change made here on the file as it is on the disk now, key by key, and names a key that both
changed. CHKF-12: `blocks rename` wrote with no word while a Workbench held the diagram open.
EXAMPLE data only."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

from hds.block_edit import MergeConflict, merged
from hds.blocks import blocks_path
from hds.cli import main
from hds.files import FileLock

BASE = """\
format: 1
title: Plan (EXAMPLE)
blocks:
  OBC: {type: flight, notes: computer}
  PCDU: {type: flight}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, type: power}
"""
EXAMPLES = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples"


def _with(text: str, old: str, new: str) -> str:
    assert old in text
    return text.replace(old, new)


def test_two_new_blocks_are_both_kept() -> None:
    pcdu = "  PCDU: {type: flight}\n"
    mine = _with(BASE, pcdu, pcdu + "  EGSE: {type: egse}\n")
    theirs = _with(BASE, pcdu, pcdu + "  Unit: {type: flight}\n")
    data = merged(BASE, mine, theirs)
    assert list(data["blocks"]) == ["OBC", "PCDU", "Unit", "EGSE"]


def test_a_rename_there_and_a_new_block_here_both_stay() -> None:
    theirs = BASE.replace("PCDU", "PCDU2")
    mine = _with(BASE, "  PCDU: {type: flight}\n", "  PCDU: {type: flight}\n  EGSE: {type: egse}\n")
    data = merged(BASE, mine, theirs)
    assert list(data["blocks"]) == ["OBC", "PCDU2", "EGSE"]
    assert data["interfaces"] == [{"id": "IF-1", "from": "OBC", "to": "PCDU2", "type": "power"}]


def test_fields_of_one_block_and_links_by_id_merge() -> None:
    mine = _with(BASE, "notes: computer", "notes: computer, x: 40")
    theirs = BASE + "- {id: IF-2, from: PCDU, to: OBC, type: data}\n"
    theirs = _with(theirs, "OBC: {type: flight,", "OBC: {type: flight, models: [FM],")
    data = merged(BASE, mine, theirs)
    obc = {"type": "flight", "models": ["FM"], "notes": "computer", "x": 40}
    assert data["blocks"]["OBC"] == obc
    assert [i["id"] for i in data["interfaces"]] == ["IF-1", "IF-2"]


def test_a_deletion_there_stays_deleted() -> None:
    theirs = _with(BASE, "  PCDU: {type: flight}\n", "").replace(
        "- {id: IF-1, from: OBC, to: PCDU, type: power}\n", ""
    )
    mine = _with(BASE, "title: Plan (EXAMPLE)", "title: Plan B (EXAMPLE)")
    data = merged(BASE, mine, theirs)
    assert list(data["blocks"]) == ["OBC"] and data["title"] == "Plan B (EXAMPLE)"
    assert yaml.safe_load(yaml.safe_dump(data))  # plain data


def test_the_same_item_changed_both_ways_is_a_conflict() -> None:
    mine = _with(BASE, "notes: computer", "notes: on-board computer")
    theirs = _with(BASE, "notes: computer", "notes: OBC")
    with pytest.raises(MergeConflict, match=r"blocks\.OBC\.notes"):
        merged(BASE, mine, theirs)
    same = merged(BASE, mine, mine)  # the same change on both sides is no conflict
    assert same["blocks"]["OBC"]["notes"] == "on-board computer"


def test_blocks_rename_names_the_workbench_that_holds_the_diagram(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "fs"
    shutil.copytree(EXAMPLES / "flatsat", folder)
    lock = FileLock(blocks_path(folder))
    assert lock.acquire()
    try:
        assert main(["blocks", "rename", "TRX", "TRX2", str(folder)]) == 0
    finally:
        lock.release()
    err = capsys.readouterr().err
    assert "note: system.blocks.yaml is open in a Workbench (" in err
    assert "a change saved there is put on the new file" in err
    assert main(["blocks", "rename", "TRX2", "TRX", str(folder)]) == 0
    assert "note:" not in capsys.readouterr().err  # no Workbench: no note
