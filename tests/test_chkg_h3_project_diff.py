# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Batch H3 of the R184 check pass (R185) for `diff --project DIR --rev REV`: a harness renamed
and changed is named as possibly renamed and flagged for the change register (CHKG-08), and one
harness or the block diagram that cannot be read on one side no longer stops the whole list
(CHKG-09). EXAMPLE data only."""

from __future__ import annotations

import csv
import io
import json
import shutil
from pathlib import Path

import pytest
from test_project_diff import EXAMPLES, _sheets, git, project, read_yaml, write_yaml

from hds import cli
from hds.blocks import FILE_NAME
from hds.project_diff import ADDED, REMOVED, UNREADABLE, read_project_diff, write_project_diff

__all__ = ["project"]  # the fixture of test_project_diff


def _rework(folder: Path) -> None:
    """W002 renamed to W009 with its far connector renamed (P2 to J9) and the cable changed,
    so that less than half of its objects stay the same (the CHKG-08 case)."""
    text = (folder / "W002.yml").read_text(encoding="utf-8")
    text = text.replace("  P2:", "  J9:").replace("- P2:", "- J9:")
    (folder / "W009.yml").write_text(text, encoding="utf-8")
    data = read_yaml(folder / "W009.yml")
    data["cables"]["W1"].update({"gauge": "22 AWG", "length": 2.0})
    write_yaml(folder / "W009.yml", data)
    (folder / "W002.yml").unlink()
    meta = (folder / "W002.meta.yaml").read_text(encoding="utf-8").replace("  P2:", "  J9:")
    (folder / "W009.meta.yaml").write_text(meta, encoding="utf-8")
    (folder / "W002.meta.yaml").unlink()


# ---- CHKG-08 ------------------------------------------------------------------------------------
def test_a_renamed_and_reworked_harness_is_named_and_flagged(project: Path) -> None:
    _rework(project)
    result = read_project_diff(project, "v1")
    added, removed = result.of(ADDED)[0], result.of(REMOVED)[0]
    assert (added.name, added.maybe, removed.name, removed.maybe) == (
        "W009.yml",
        "W002.yml",
        "W002.yml",
        "W009.yml",
    )
    assert 0 < added.share < 0.5 and added.share == removed.share
    assert result.without_register_row == ("W009.yml", "W002.yml")
    text = result.text()
    pct = round(added.share * 100)
    assert f"  added: W009.yml (possibly W002.yml renamed, {pct} % the same)" in text
    assert f"  removed: W002.yml (possibly renamed to W009.yml, {pct} % the same)" in text
    assert "    if W002.yml was renamed to W009.yml, this changed:" in text
    assert "gauge: 20 AWG -> 22 AWG" in text
    assert (
        "Removed or new without a change register row: W009.yml (new, possibly W002.yml "
        "renamed), W002.yml (removed) (check that the change board saw them)"
    ) in text
    data = json.loads(result.json())
    by = {h["name"]: h for h in data["harnesses"]}
    assert by["W009.yml"]["possibly"]["name"] == "W002.yml"
    assert data["without_register_row"] == ["W009.yml", "W002.yml"]


def test_a_register_row_clears_the_flag_of_the_new_harness(project: Path) -> None:
    _rework(project)
    meta = read_yaml(project / "W009.meta.yaml")
    meta.setdefault("changes", []).append({"version": "SV009", "text": "EXAMPLE: W002 -> W009"})
    write_yaml(project / "W009.meta.yaml", meta)
    result = read_project_diff(project, "v1")
    assert result.without_register_row == ("W002.yml",)  # a removed harness is always named


def test_a_new_harness_with_no_counterpart_is_not_flagged(project: Path) -> None:
    shutil.copyfile(EXAMPLES / "signal_pair.yml", project / "W003.yml")
    result = read_project_diff(project, "v1")
    (h,) = result.harnesses
    assert h.change == ADDED and not h.maybe and result.without_register_row == ()


# ---- CHKG-09 ------------------------------------------------------------------------------------
def _commit_broken(project: Path, name: str, text: str, tag: str) -> str:
    good = (project / name).read_text(encoding="utf-8")
    (project / name).write_text(text, encoding="utf-8")
    repo = project.parent
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "broken")
    git(repo, "tag", tag)
    (project / name).write_text(good, encoding="utf-8")
    return good


def test_a_harness_that_cannot_be_read_at_the_revision_is_one_row(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _commit_broken(project, "W002.yml", "connectors: [\n", "v2")
    data = read_yaml(project / "W001.yml")
    data["connectors"]["P1"]["mpn"] = "EX-DS09P"
    write_yaml(project / "W001.yml", data)
    result = read_project_diff(project, "v2")
    assert [(h.change, h.name) for h in result.harnesses] == [
        ("changed", "W001.yml"),
        (UNREADABLE, "W002.yml"),
    ]
    row = result.harnesses[1]
    assert row.note.startswith("at v2: ") and "v2:" not in row.note[len("at v2: ") :][:4]
    assert not result.complete
    text = result.text()
    assert f"  {UNREADABLE}: W002.yml: at v2: " in text
    assert "1 changed, 0 unchanged, 1 cannot be read" in text
    assert cli.main(["diff", "--project", str(project), "--rev", "v2"]) == 1
    assert "cannot be read: W002.yml" in capsys.readouterr().out
    out = project.parent / "list.csv"
    write_project_diff(result, out)
    rows = list(csv.reader(io.StringIO(out.read_text(encoding="utf-8"))))
    assert ["harness", "W002.yml", UNREADABLE, "", "", "note", "", row.note] in rows
    ods = project.parent / "list.ods"
    write_project_diff(result, ods)
    cells = [r for r in _sheets(ods)["Harnesses"] if r and r[0] == "W002.yml"]
    assert cells[0][1] == UNREADABLE and cells[0][-1] == row.note
    assert json.loads(result.json())["complete"] is False


def test_nothing_changed_is_not_said_when_a_harness_cannot_be_read(project: Path) -> None:
    (project / "W002.yml").write_text("connectors: [\n", encoding="utf-8")
    text = read_project_diff(project, "v1").text()
    assert "Nothing changed" not in text and "now: " in text


def test_a_block_diagram_that_cannot_be_read_is_named(project: Path) -> None:
    (project / FILE_NAME).write_text("blocks: [\n", encoding="utf-8")
    result = read_project_diff(project, "v1")
    assert result.blocks_error and result.changed and not result.complete
    assert "Block diagram: cannot be read: " in result.text()
    assert result.unchanged == ("W001.yml", "W002.yml")


def test_the_blocks_command_still_stops_on_an_unreadable_revision(project: Path) -> None:
    """`revision_views` without the dict still raises (interface changes need every harness)."""
    from hds.connection_list import ProjectError
    from hds.interface_changes import revision_views

    _commit_broken(project, "W002.yml", "connectors: [\n", "v2")
    with pytest.raises(ProjectError, match="the revision cannot be compared"):
        revision_views(project, "v2")
    bad: dict[str, str] = {}
    assert [n for n, _ in revision_views(project, "v2", bad)] == ["W001.yml"]
    assert list(bad) == ["W002.yml"]
