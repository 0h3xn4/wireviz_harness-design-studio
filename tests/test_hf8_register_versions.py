# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The versions of the change register move forward, and the command `changes` speaks plainly
(HF8-02, HF8-25, HF8-26; R-HFF-42 to R-HFF-44), on a copy of the flatsat example (W201 has the
register SV001, SV002 and the WireViz revision A) and on invented EXAMPLE data.

- HF8-02 (decision D2): versions are compared without case (`sv002` is `SV002`); `changes --add`
  refuses (code 1) a version whose number is not above the highest one of the register and
  names the next version (`version_order_note`, which the Change register window can call for
  a note); the export warns when the latest row of the register is not newer than the version
  exported, or does not follow the pattern, until a newer row is added.
- HF8-25: `changes --suggest` outside Git says so in the words of the window, not Git's own.
- HF8-26: `changes --add` writes the latest WireViz revision of the harness unless `--revision`
  is given (as the window prefills it), and notes a revision or a sheet the harness and its
  plan do not have, as the export warns."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from hds import cli
from hds.change_register import (
    NOT_IN_GIT,
    changes_of_rows,
    latest_revision,
    next_version,
    version_order_note,
)
from hds.export import ExportResult, export_harness
from hds.meta import Change, MetaError, load_meta, read_changes, version_number

needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")
needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="needs Git")
FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"
LENGTH = "    length: 2.5\n"
NOT_NEWER = "W201 changed since SV002 was exported, but the latest row of the change register"


@pytest.fixture
def work(tmp_path: Path) -> Path:
    root = tmp_path / "fs"
    shutil.copytree(FLATSAT, root)
    return root


def _export(work: Path) -> ExportResult:
    return export_harness(work / "W201.yml", work / "out", config_dir=work / "config")


def _edit(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def _add_row(work: Path, version: str) -> None:
    """A row written into the sidecar by hand (an old register pasted at the end)."""
    row = f"- version: {version}\n  text: EXAMPLE row\n"
    _edit(work / "W201.meta.yaml", "layout:\n", f"{row}layout:\n")


def _run(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[int, str, str]:
    code = cli.main(["changes", *args])
    got = capsys.readouterr()
    return code, got.out, got.err


# ---- R-HFF-42: versions move forward (HF8-02) ---------------------------------------------------
def test_a_version_is_compared_without_case() -> None:
    assert version_number("SV003", "SV{n:03}") == 3
    assert version_number("sv003", "SV{n:03}") == 3
    assert version_number("SV3", "SV{n:03}") == 3
    assert version_number("Rev-A", "SV{n:03}") is None
    with pytest.raises(MetaError, match="sv002 is in the list twice"):
        read_changes([{"version": "SV002"}, {"version": "sv002"}])
    with pytest.raises(MetaError, match="twice"):
        changes_of_rows([["SV001"], ["sv001"]])
    assert next_version([Change("sv005")]) == "SV006"


def test_the_order_note_names_the_highest_and_the_next_version() -> None:
    rows = [Change("SV001"), Change("SV002")]
    assert version_order_note(rows, "SV003") == ""
    assert version_order_note(rows, "SV010") == ""
    assert version_order_note(rows, "Rev-B") == ""  # another form: the pattern note says it
    assert version_order_note([], "SV000") == ""
    note = version_order_note(rows, "SV000")
    assert note.startswith("SV000 is not newer than SV002, the highest version of the register")
    assert note.endswith("The next version is SV003.")
    assert "SV002" in version_order_note(rows, "sv002")
    assert version_order_note([Change("C-4")], "C-2", "C-{n}").endswith("is C-5.")


def test_add_refuses_a_version_that_does_not_move_forward(
    work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    yml = str(work / "W201.yml")
    before = (work / "W201.meta.yaml").read_bytes()
    code, _out, err = _run(capsys, yml, "--add", "sv002", "--text", "old bench row")
    assert code == cli.FAIL
    assert "sv002 is in the change register of W201.yml already as SV002 (row 2)" in err
    assert "SV003" in err
    code, _out, err = _run(capsys, yml, "--add", "SV000", "--text", "pre-issue bench test")
    assert code == cli.FAIL
    assert "SV000 is not newer than SV002" in err
    assert "The next version is SV003." in err
    assert (work / "W201.meta.yaml").read_bytes() == before
    code, out, _err = _run(capsys, yml, "--add", "SV004", "--text", "EXAMPLE")
    assert (code, out.split()[:2]) == (cli.OK, ["added", "SV004"])


@needs_dot
def test_the_export_warns_when_the_latest_row_is_older(work: Path) -> None:
    assert _export(work).register_note == ""
    _edit(work / "W201.yml", LENGTH, "    length: 3.5\n")
    _add_row(work, "SV000")
    result = _export(work)
    assert result.register_note.startswith(NOT_NEWER)
    assert "SV000, is not newer than SV002" in result.register_note
    assert "Design > Change register…" in result.register_note
    assert result.register_note in result.warnings
    # it stays at the next export, until a newer row is added; that export recorded SV000, so
    # the note does not say that W201 changed since SV000 was exported (HF9-17)
    again = _export(work).register_note
    assert again.startswith("W201: the latest row of the change register, SV000, is not newer")
    assert "changed since SV000" not in again and "(the highest version" in again
    _add_row(work, "SV003")
    assert _export(work).register_note == ""


@needs_dot
def test_the_export_warns_when_the_latest_row_is_off_the_pattern(
    work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _export(work).register_note == ""
    _edit(work / "W201.yml", LENGTH, "    length: 3.5\n")
    code, _out, err = _run(capsys, str(work / "W201.yml"), "--add", "sv004", "--text", "EXAMPLE")
    assert code == cli.OK
    assert "sv004 does not follow the pattern SV{n:03}" in err
    result = _export(work)
    assert result.register_note.startswith(NOT_NEWER)
    assert "sv004, does not follow the pattern SV{n:03}" in result.register_note
    # without a change of the harness the register alone is no warning
    again = work / "again"
    shutil.copytree(FLATSAT, again)
    assert export_harness(again / "W201.yml", again / "out").register_note == ""
    _add_row(again, "Rev-B")
    assert export_harness(again / "W201.yml", again / "out").register_note == ""


# ---- R-HFF-43: --suggest outside Git (HF8-25) ---------------------------------------------------
@needs_git
def test_suggest_outside_git_says_so_plainly(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "copy"
    shutil.copytree(FLATSAT, folder)
    code, out, err = _run(capsys, str(folder / "W201.yml"), "--suggest", "delivered-1")
    assert (code, out) == (cli.FAIL, "")
    assert "This folder is not in a Git repository" in err
    assert "fatal" not in err
    assert "--add" in err  # what to do instead


def test_the_window_and_the_command_share_the_words() -> None:
    from hds.gui import strings as S

    assert S.CHG_NOT_IN_GIT.startswith(NOT_IN_GIT)


# ---- R-HFF-44: --add takes the revision of the harness (HF8-26) ----------------------------------
def test_add_writes_the_latest_revision_unless_one_is_given(
    work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    yml = str(work / "W201.yml")
    code, _out, err = _run(capsys, yml, "--add", "--text", "EXAMPLE scripted row")
    assert code == cli.OK
    assert "note:" not in err
    code, out, _err = _run(capsys, yml, "--json")
    assert json.loads(out)["changes"][-1]["revision"] == "A"
    code, _out, _err = _run(capsys, yml, "--add", "--text", "EXAMPLE", "--revision", "")
    assert code == cli.OK
    assert load_meta(work / "W201.meta.yaml").changes[-1].revision is None
    assert latest_revision({"metadata": {"revisions": {"A": {}, "B": {}}}}) == "B"
    assert latest_revision({"metadata": {}}) == ""


def test_add_notes_a_revision_and_a_sheet_the_harness_lacks(
    work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    yml = str(work / "W201.yml")
    args = ["--add", "--text", "late", "--revision", "B", "--sheets", "7, Test"]
    code, out, err = _run(capsys, yml, *args)
    assert code == cli.OK
    assert out.startswith("added SV003")
    assert "note: SV003: revision B is not a revision of the harness (A)" in err
    assert "note: SV003: 7 is not a sheet of this plan" in err
    assert "Test is not a sheet" not in err
    code, _out, err = _run(capsys, yml, "--add", "--text", "x", "--sheets", "Cover")
    assert code == cli.OK
    assert "note:" not in err
