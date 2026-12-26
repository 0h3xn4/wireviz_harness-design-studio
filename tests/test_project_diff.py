# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""What changed in a project since a Git revision (`diff --project DIR --rev REV`, roadmap R181):
a review board or the bench asks "what changed since tag CDR?". A fixture repository holds two
harnesses of the example project and the example block diagram, committed and tagged `v1`; the
tests change the working tree (and commit a second time where a test needs it). EXAMPLE data
only."""

from __future__ import annotations

import csv
import io
import json
import shutil
import subprocess
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

import pytest
import yaml

from hds import cli
from hds.blocks import FILE_NAME
from hds.git_show import GitError
from hds.project_diff import (
    ADDED,
    CHANGED,
    CSV_COLUMNS,
    FORMAT,
    REMOVED,
    RENAMED,
    SHEETS,
    ProjectDiffError,
    default_name,
    read_project_diff,
    write_project_diff,
)

EXAMPLES = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples"
TABLE = "urn:oasis:names:tc:opendocument:xmlns:table:1.0"

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="Git is not installed")
pytestmark = needs_git


def git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=EXAMPLE", "-c", "user.email=example@example.invalid", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


def read_yaml(path: Path) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def write_yaml(path: Path, data: dict[str, Any]) -> None:
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """W001 and W002 of the example project and the example block diagram in `repo/harnesses`,
    committed and tagged `v1`."""
    repo = tmp_path / "repo"
    folder = repo / "harnesses"
    folder.mkdir(parents=True)
    for name in ("W001.yml", "W001.meta.yaml", "W002.yml", "W002.meta.yaml"):
        shutil.copyfile(EXAMPLES / "project" / name, folder / name)
    shutil.copyfile(EXAMPLES / FILE_NAME, folder / FILE_NAME)
    git(repo, "init", "-q")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "v1")
    git(repo, "tag", "v1")
    return folder


def _set_mpn(folder: Path, name: str, connector: str, mpn: str) -> None:
    data = read_yaml(folder / name)
    data["connectors"][connector]["mpn"] = mpn
    write_yaml(folder / name, data)


def _add_change(folder: Path, name: str, version: str, text: str) -> None:
    path = folder / name.replace(".yml", ".meta.yaml")
    data = read_yaml(path)
    data.setdefault("changes", []).append({"version": version, "text": text})
    write_yaml(path, data)


# ---- R-PRJDIFF-01: the harnesses -----------------------------------------------------------------
def test_nothing_changed_gives_no_change(project: Path) -> None:
    result = read_project_diff(project, "v1")
    assert not result.changed
    assert result.unchanged == ("W001.yml", "W002.yml")
    text = result.text()
    assert text.startswith("Project changes in harnesses since v1\n")
    assert "Nothing changed since v1." in text
    assert "0 added, 0 removed, 0 renamed, 0 changed, 2 unchanged" in text


def test_added_removed_and_changed_harnesses_carry_the_harness_diff(project: Path) -> None:
    _set_mpn(project, "W001.yml", "P1", "EX-DS09P")
    (project / "W002.yml").unlink()
    (project / "W002.meta.yaml").unlink()
    shutil.copyfile(EXAMPLES / "signal_pair.yml", project / "W003.yml")
    result = read_project_diff(project, "v1")
    assert result.changed
    assert [(h.change, h.name) for h in result.harnesses] == [
        (ADDED, "W003.yml"),
        (REMOVED, "W002.yml"),
        (CHANGED, "W001.yml"),
    ]
    changed = result.of(CHANGED)[0]
    assert [(c.kind, c.id, c.change) for c in changed.diff.changes] == [
        ("connector", "P1", "changed")
    ]
    assert changed.diff.changes[0].fields[0].new == "EX-DS09P"
    text = result.text()
    assert "1 added, 1 removed, 0 renamed, 1 changed, 0 unchanged" in text
    assert "  added: W003.yml" in text and "  removed: W002.yml" in text
    assert "  changed: W001.yml: 0 added, 0 removed, 1 changed" in text
    assert "mpn: (none) -> EX-DS09P" in text


def test_a_sidecar_change_alone_changes_the_harness(project: Path) -> None:
    data = read_yaml(project / "W002.meta.yaml")
    data["harness"]["kind"] = "QM"
    write_yaml(project / "W002.meta.yaml", data)
    result = read_project_diff(project, "v1")
    assert [(h.change, h.name) for h in result.harnesses] == [(CHANGED, "W002.yml")]
    assert result.harnesses[0].diff.changes[0].kind == "sidecar harness"


# ---- R-PRJDIFF-02: renamed harnesses, nothing guessed -------------------------------------------
def test_a_harness_moved_to_a_new_name_is_one_renamed_harness(project: Path) -> None:
    repo = project.parent
    git(repo, "mv", "harnesses/W002.yml", "harnesses/W012.yml")
    git(repo, "mv", "harnesses/W002.meta.yaml", "harnesses/W012.meta.yaml")
    _set_mpn(project, "W012.yml", "P1", "EX-DS09P")
    result = read_project_diff(project, "v1")
    assert [(h.change, h.name, h.was) for h in result.harnesses] == [
        (RENAMED, "W012.yml", "W002.yml")
    ]
    assert "renamed: W002.yml -> W012.yml (0 added, 0 removed, 1 changed)" in result.text()


def test_two_twins_stay_removed_and_added(project: Path) -> None:
    """Two new harnesses that both fit a removed one: no rename is guessed (rule 5)."""
    for new in ("W012.yml", "W022.yml"):
        shutil.copyfile(project / "W002.yml", project / new)
    (project / "W002.yml").unlink()
    result = read_project_diff(project, "v1")
    assert sorted((h.change, h.name) for h in result.harnesses) == [
        (ADDED, "W012.yml"),
        (ADDED, "W022.yml"),
        (REMOVED, "W002.yml"),
    ]


def test_a_new_harness_that_shares_little_is_not_a_rename(project: Path) -> None:
    (project / "W002.yml").unlink()
    (project / "W002.meta.yaml").unlink()
    shutil.copyfile(EXAMPLES / "power_lead.yml", project / "W009.yml")
    result = read_project_diff(project, "v1")
    assert sorted(h.change for h in result.harnesses) == [ADDED, REMOVED]


# ---- R-PRJDIFF-03: the block diagram -------------------------------------------------------------
def test_the_block_diagram_changes_are_in_the_list(project: Path) -> None:
    data = read_yaml(project / FILE_NAME)
    data["blocks"]["Antenna"]["notes"] = "EXAMPLE note"
    write_yaml(project / FILE_NAME, data)
    result = read_project_diff(project, "v1")
    assert result.changed and not result.harnesses
    assert result.blocks is not None and result.blocks.changed
    text = result.text()
    assert "Block diagram: 1 item (1 changed)" in text
    assert "changed: Antenna" in text and "notes: (none) -> EXAMPLE note" in text


def test_a_folder_without_a_block_diagram_says_so(project: Path) -> None:
    repo = project.parent
    git(repo, "rm", "-q", f"harnesses/{FILE_NAME}")
    git(repo, "commit", "-q", "-m", "no diagram")
    git(repo, "tag", "v2")
    result = read_project_diff(project, "v2")
    assert result.blocks is None and not result.changed
    assert f"there is no {FILE_NAME} in the folder, now or then" in result.text()


# ---- R-PRJDIFF-04: the change register ----------------------------------------------------------
def test_the_register_rows_added_and_the_harnesses_without_one(project: Path) -> None:
    _set_mpn(project, "W001.yml", "P1", "EX-DS09P")
    _set_mpn(project, "W002.yml", "P1", "EX-DS09P")
    _add_change(project, "W001.yml", "SV001", "P1 part number given")
    result = read_project_diff(project, "v1")
    assert [(n, c.version) for n, c in result.register] == [("W001.yml", "SV001")]
    assert result.without_register_row == ("W002.yml",)
    text = result.text()
    assert "Change register rows added since v1: 1" in text
    assert "W001.yml  SV001  (no date)  (no name)  P1 part number given" in text
    assert "Changed without a new change register row: W002.yml" in text


def test_a_change_of_places_only_needs_no_register_row(project: Path) -> None:
    data = read_yaml(project / "W001.meta.yaml")
    data["layout"] = {"P1": {"x": 10, "y": 20}}
    write_yaml(project / "W001.meta.yaml", data)
    result = read_project_diff(project, "v1")
    assert [h.name for h in result.harnesses] == ["W001.yml"]
    assert result.without_register_row == ()
    assert "Changed without a new change register row" not in result.text()


# ---- R-PRJDIFF-05: JSON ------------------------------------------------------------------------
def test_the_json_names_its_format_and_every_part(project: Path) -> None:
    _set_mpn(project, "W001.yml", "P1", "EX-DS09P")
    _add_change(project, "W002.yml", "SV001", "EXAMPLE")
    data = json.loads(read_project_diff(project, "v1").json())
    assert data["format"] == FORMAT == "hds-project-diff" and data["version"] == 1
    assert data["rev"] == "v1" and data["changed"] is True
    keys = {"notes", "harnesses", "unchanged", "block_diagram", "change_register"}
    assert keys | {"without_register_row"} <= set(data)
    by_name = {h["name"]: h for h in data["harnesses"]}
    assert by_name["W001.yml"]["changes"][0]["kind"] == "connector"
    assert by_name["W002.yml"]["register"][0]["version"] == "SV001"
    assert data["change_register"] == [
        {
            "harness": "W002.yml",
            "version": "SV001",
            "date": None,
            "by": None,
            "text": "EXAMPLE",
            "revision": None,
            "sheets": None,
        }
    ]
    assert data["without_register_row"] == ["W001.yml"]
    assert data["block_diagram"] == {"note": None, "changes": []}


# ---- R-PRJDIFF-06: the export ------------------------------------------------------------------
def _sheets(path: Path) -> dict[str, list[list[str]]]:
    with zipfile.ZipFile(path) as z:
        root = ElementTree.fromstring(z.read("content.xml"))
    out: dict[str, list[list[str]]] = {}
    for t in root.iter(f"{{{TABLE}}}table"):
        rows = []
        for r in t.iter(f"{{{TABLE}}}table-row"):
            rows.append(["".join(c.itertext()) for c in r.iter(f"{{{TABLE}}}table-cell")])
        out[t.get(f"{{{TABLE}}}name") or ""] = rows
    return out


def test_the_export_writes_ods_csv_and_txt_and_nothing_next_to_the_harnesses(
    project: Path, tmp_path: Path
) -> None:
    _set_mpn(project, "W001.yml", "P1", "EX-DS09P")
    _add_change(project, "W001.yml", "SV001", "EXAMPLE")
    before = sorted(p.name for p in project.iterdir())
    result = read_project_diff(project, "v1")
    ods = write_project_diff(result, tmp_path / "out" / "changes.ods")
    sheets = _sheets(ods)
    assert tuple(sheets) == SHEETS
    flat = [" ".join(r) for rows in sheets.values() for r in rows]
    assert any("W001.yml changed" in r and "SV001" in r for r in flat)
    assert any("connector P1 mpn" in r and "EX-DS09P" in r for r in flat)
    assert write_project_diff(result, tmp_path / "again.ods").read_bytes() == ods.read_bytes()
    written = write_project_diff(result, tmp_path / "c.csv").read_text(encoding="utf-8")
    table = list(csv.reader(io.StringIO(written)))
    assert tuple(table[0]) == CSV_COLUMNS
    assert {r[0] for r in table[1:]} == {"harness", "harness change", "change register"}
    txt = write_project_diff(result, tmp_path / "c.txt").read_text(encoding="utf-8")
    assert txt == result.text()
    with pytest.raises(ProjectDiffError, match="ods, .csv or .txt"):
        write_project_diff(result, tmp_path / "c.pdf")
    assert sorted(p.name for p in project.iterdir()) == before
    assert default_name(project, "release/CDR") == "harnesses-changes-since-release-CDR.ods"


# ---- R-PRJDIFF-07: the command line ------------------------------------------------------------
def test_the_command_gives_0_1_and_2(
    project: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["diff", "--project", str(project), "--rev", "v1"]) == 0
    assert "Nothing changed since v1." in capsys.readouterr().out
    _set_mpn(project, "W001.yml", "P1", "EX-DS09P")
    out = tmp_path / "c.ods"
    args = ["diff", "--project", str(project), "--rev", "v1", "--export", str(out)]
    assert cli.main(args) == 1
    printed = capsys.readouterr().out
    assert f"wrote {out}" in printed and "changed: W001.yml" in printed and out.is_file()
    assert cli.main([*args[:5], "--format", "json", "--export", str(out)]) == 1
    captured = capsys.readouterr()
    assert json.loads(captured.out)["format"] == FORMAT and "wrote" in captured.err
    assert cli.main(["diff", "--project", str(project), "--rev", "nope"]) == 2
    assert "nope" in capsys.readouterr().err


def test_wrong_use_and_a_folder_outside_git_give_2(
    project: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["diff", "--project", str(project)]) == 2
    assert "--project needs --rev" in capsys.readouterr().err
    assert cli.main(["diff", "W001.yml", "--project", str(project), "--rev", "v1"]) == 2
    capsys.readouterr()
    assert cli.main(["diff", "--project", str(project), "--rev", "v1", "--export", "x.pdf"]) == 2
    assert ".ods, .csv or .txt" in capsys.readouterr().err
    assert cli.main(["diff", str(project / "W001.yml"), "--export", "x.ods"]) == 2
    assert "--export goes with --project" in capsys.readouterr().err
    outside = tmp_path / "outside"
    outside.mkdir()
    shutil.copyfile(EXAMPLES / "signal_pair.yml", outside / "W1.yml")
    assert cli.main(["diff", "--project", str(outside), "--rev", "v1"]) == 2
    assert "is not in a Git repository" in capsys.readouterr().err
    with pytest.raises(ProjectDiffError, match="There is no folder"):
        read_project_diff(tmp_path / "missing", "v1")
    with pytest.raises(GitError):
        read_project_diff(project, "no-such-tag")


def test_a_harness_that_cannot_be_read_now_names_the_file(project: Path) -> None:
    """One row that says why; the other harnesses are still listed (CHKG-09)."""
    (project / "W002.yml").write_text("connectors: [\n", encoding="utf-8")
    result = read_project_diff(project, "v1")
    (row,) = result.harnesses
    assert (row.name, row.change) == ("W002.yml", "cannot be read")
    assert row.note.startswith("now: ") and not result.complete and result.changed
    assert result.unchanged == ("W001.yml",)


def test_a_revision_before_the_folder_existed_has_every_harness_added(project: Path) -> None:
    repo = project.parent

    def out(*args: str) -> str:
        env = ["-c", "user.name=EXAMPLE", "-c", "user.email=example@example.invalid"]
        done = subprocess.run(
            ["git", *env, *args], cwd=repo, check=True, capture_output=True, text=True
        )
        return done.stdout.strip()

    empty = out("hash-object", "-t", "tree", "--stdin")  # the tree of no file
    git(repo, "tag", "v0", out("commit-tree", empty, "-m", "empty"))
    result = read_project_diff(project, "v0")
    assert [h.change for h in result.harnesses] == [ADDED, ADDED]
    assert "v0 has no .yml file in this folder: every harness is added." in result.text()
