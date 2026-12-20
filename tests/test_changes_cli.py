# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""`harness-design-studio changes`: the change register of a harness from the command line
(roadmap R122, `hds.cli.changes_commands`, `hds.change_register.add_change`).

The command lists the rows (text or JSON, with the next version of the team pattern), adds one
at the end (the next version of `plan.json` `change_version` when none is given; no day and no
name filled in that were not given; only the sidecar written, its `.bak` kept, the `.yml` byte
for byte as it was), refuses a version already in the register or a wrong day and writes
nothing then, and prints the text of Suggest from Git… without writing. Each test fails on
6.35.0 (no command `changes`). All values are EXAMPLE data."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from hds import cli
from hds.diff import diff_views, load_file
from hds.files import FileLock
from hds.meta import Change, load_meta

# a hand-written .yml: its comment and its flow style would not survive a dump of the document
YML = """\
# EXAMPLE harness, written by hand
metadata:
  title: Change register from the command line (EXAMPLE)
connectors:
  J1: {pincount: 2}
  J2: {pincount: 2}
cables:
  W1: {wirecount: 1}
connections:
  - [{J1: [1]}, {W1: [1]}, {J2: [1]}]
"""
REGISTER = """\
connectors:
  J1: {label: EXAMPLE-J1}
changes:
  - {version: SV001, date: 2026-12-01, by: EXAMPLE, text: First issue, revision: A,
     sheets: all}
  - {version: SV002, text: Pin 2 added}
"""


@pytest.fixture
def harness(tmp_path: Path) -> Path:
    yml = tmp_path / "W1.yml"
    yml.write_text(YML, encoding="utf-8")
    (tmp_path / "W1.meta.yaml").write_text(REGISTER, encoding="utf-8")
    return yml


def _run(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[int, str, str]:
    code = cli.main(["changes", *args])
    got = capsys.readouterr()
    return code, got.out, got.err


def _meta(yml: Path) -> Path:
    return yml.with_name(f"{yml.stem}.meta.yaml")


# ---- the list ---------------------------------------------------------------------------------
def test_the_list_shows_each_row_and_the_next_version(
    harness: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out, _err = _run(capsys, str(harness))
    assert code == cli.OK
    lines = out.splitlines()
    assert lines[0] == "W1.yml: change register, 2 rows (latest SV002, next version SV003)"
    assert lines[1] == "SV001  2026-12-01  EXAMPLE  First issue  [revision A; sheets all]"
    assert lines[2] == "SV002  to fill in  to fill in  Pin 2 added"
    # where the pattern of the next version comes from (HF7-06)
    assert lines[3] == (
        "New versions: SV{n:03} (the default; plan.json change_version of the config folder "
        "gives another)."
    )


def test_the_list_as_json_names_every_field_and_the_pattern(
    harness: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out, _err = _run(capsys, str(harness), "--json")
    assert code == cli.OK
    data = json.loads(out)
    assert data["harness"] == "W1.yml"
    assert (data["pattern"], data["next_version"]) == ("SV{n:03}", "SV003")
    assert data["changes"][1] == {
        "version": "SV002",
        "date": None,
        "by": None,
        "text": "Pin 2 added",
        "revision": None,
        "sheets": None,
    }


def test_an_empty_register_says_how_to_add_a_row(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    yml = tmp_path / "W2.yml"
    yml.write_text(YML, encoding="utf-8")
    code, out, _err = _run(capsys, str(yml))
    assert code == cli.OK
    assert "the change register is empty (next version SV001)" in out
    assert "--add --text TEXT" in out
    assert not _meta(yml).exists()  # a list writes nothing


# ---- --add --------------------------------------------------------------------------------------
def test_add_writes_the_next_version_and_only_what_was_given(
    harness: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = _meta(harness).read_bytes()
    code, out, _err = _run(capsys, str(harness), "--add", "--text", "Wire W1:1 longer")
    assert code == cli.OK
    assert out.splitlines()[0] == "added SV003  to fill in  to fill in  Wire W1:1 longer"
    assert "W1.meta.yaml (the old file kept as .bak; W1.yml unchanged)" in out
    changes = load_meta(_meta(harness)).changes
    assert changes[-1] == Change("SV003", text="Wire W1:1 longer")  # no day, no name made up
    assert changes[:2] == [
        Change("SV001", "2026-12-01", "EXAMPLE", "First issue", "A", "all"),
        Change("SV002", text="Pin 2 added"),
    ]
    assert load_meta(_meta(harness)).connectors["J1"].label == "EXAMPLE-J1"
    assert harness.with_name("W1.meta.yaml.bak").read_bytes() == before


def test_add_leaves_the_wireviz_file_byte_for_byte(
    harness: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, _out, _err = _run(capsys, str(harness), "--add", "--text", "EXAMPLE change")
    assert code == cli.OK
    assert harness.read_text(encoding="utf-8") == YML
    assert not harness.with_name("W1.yml.bak").exists()


def test_add_takes_a_version_and_every_field(
    harness: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = ["--add", "SV010", "--text", "Shield", "--by", "EXAMPLE AIT", "--date", "2026-12-19"]
    code, out, _err = _run(capsys, str(harness), *args, "--revision", "B", "--sheets", "2")
    assert code == cli.OK
    assert "added SV010  2026-12-19  EXAMPLE AIT  Shield  [revision B; sheets 2]" in out
    assert load_meta(_meta(harness)).changes[-1] == Change(
        "SV010", "2026-12-19", "EXAMPLE AIT", "Shield", "B", "2"
    )


def test_add_follows_the_team_pattern_of_plan_json(
    harness: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = harness.parent / "config"
    config.mkdir()
    plan = {"placeholder": False, "change_version": "C-{n}"}
    (config / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    code, out, _err = _run(capsys, str(harness), "--json")
    assert json.loads(out)["next_version"] == "C-1"
    code, out, _err = _run(capsys, str(harness), "--add", "--text", "EXAMPLE")
    assert code == cli.OK
    assert out.startswith("added C-1  ")
    code, out, _err = _run(capsys, str(harness), "--add", "--text", "EXAMPLE", "--config", "none")
    assert out.startswith("added SV003  ")  # no config folder: the default pattern


def test_a_version_already_in_the_register_is_refused_and_nothing_written(
    harness: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = _meta(harness).read_bytes()
    code, _out, err = _run(capsys, str(harness), "--add", "SV002", "--text", "Twice")
    assert code == cli.FAIL
    assert "SV002 is in the change register of W1.yml already (row 2)" in err
    assert "the next one, SV003" in err
    assert _meta(harness).read_bytes() == before
    assert not harness.with_name("W1.meta.yaml.bak").exists()


def test_a_wrong_day_is_refused_with_its_option(
    harness: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = _meta(harness).read_bytes()
    code, _out, err = _run(capsys, str(harness), "--add", "--text", "X", "--date", "19.12.2026")
    assert code == cli.FAIL
    assert "--date: give a day in the form 2026-12-31." in err
    assert _meta(harness).read_bytes() == before


@pytest.mark.parametrize(
    "args",
    [
        ["--by", "EXAMPLE"],  # a field without --add
        ["--add"],  # no text
        ["--add", "--text", "  "],
        ["--add", "--text", "X", "--json"],
        ["--add", "--suggest", "v1"],
        ["--suggest", ""],
    ],
)
def test_wrong_use_gives_code_2_and_writes_nothing(
    harness: Path, capsys: pytest.CaptureFixture[str], args: list[str]
) -> None:
    before = _meta(harness).read_bytes()
    code, _out, _err = _run(capsys, str(harness), *args)
    assert code == cli.USAGE
    assert _meta(harness).read_bytes() == before


def test_add_notes_a_workbench_that_has_the_harness_open(
    harness: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    lock = FileLock(harness)
    assert lock.acquire()
    try:
        code, _out, err = _run(capsys, str(harness), "--add", "--text", "EXAMPLE")
    finally:
        lock.release()
    assert code == cli.OK
    assert "W1.yml is open in a Workbench" in err
    assert "it keeps the new row when it saves" in err  # since HF8-07 (N1)


def test_diff_shows_the_added_row_as_a_change_of_the_register(
    harness: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    old = harness.parent / "old"
    old.mkdir()
    shutil.copy(harness, old / harness.name)
    shutil.copy(_meta(harness), old / "W1.meta.yaml")
    _run(capsys, str(harness), "--add", "--text", "EXAMPLE")
    diff = diff_views(load_file(old / harness.name), load_file(harness), "old", "new")
    found = [(c.kind, c.id, c.change) for c in diff.changes]
    assert found == [("change", "SV003", "added")]


# ---- --suggest ----------------------------------------------------------------------------------
def _git(folder: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=EXAMPLE", "-c", "user.email=ex@example.org", *args],
        cwd=folder,
        check=True,
        capture_output=True,
    )


@pytest.mark.skipif(shutil.which("git") is None, reason="needs Git")
def test_suggest_prints_the_text_of_the_window_and_writes_nothing(
    harness: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = harness.parent
    _git(folder, "init", "-q")
    _git(folder, "add", ".")
    _git(folder, "commit", "-q", "-m", "first")
    _git(folder, "tag", "v1")
    code, out, err = _run(capsys, str(harness), "--suggest", "v1")
    assert (code, out) == (cli.OK, "")
    assert "nothing changed since v1" in err
    harness.write_text(YML.replace("J2: {pincount: 2}", "J2: {pincount: 3}"), encoding="utf-8")
    before = _meta(harness).read_bytes()
    code, out, _err = _run(capsys, str(harness), "--suggest", "v1")
    assert code == cli.OK
    assert out == "Since v1: added pin J2:3; changed connector J2 (pin count).\n"
    assert _meta(harness).read_bytes() == before
    code, _out, err = _run(capsys, str(harness), "--suggest", "no-such-tag")
    assert code == cli.FAIL
    assert "no-such-tag" in err
