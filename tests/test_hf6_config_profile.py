# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""HF6-13 (D9): `config --apply-profile` on a reviewed file says that the file is a placeholder
again, so that the rules do not quietly stop using a reviewed parts list."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hds.cli import main
from hds.config import reviewed_files, unreviewed_again, write_profile

PROFILE = "mil-dtl-83513"
REVIEWED = {"placeholder": False, "parts": {"EX-PART-1": {"approved": True}}}


def _folder(tmp_path: Path) -> Path:
    d = tmp_path / "config"
    d.mkdir()
    (d / "parts.json").write_text(json.dumps(REVIEWED), encoding="utf-8")
    return d


def test_a_reviewed_parts_file_made_a_placeholder_is_named(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    d = _folder(tmp_path)
    assert main(["config", str(d), "--apply-profile", PROFILE]) == 0
    out = capsys.readouterr().out
    assert json.loads((d / "parts.json").read_text(encoding="utf-8"))["placeholder"] is True
    line = next(x for x in out.splitlines() if x.startswith("parts.json was reviewed"))
    assert "is now a placeholder again" in line and "the rules do not use it" in line
    assert f"--apply-profile {PROFILE} --reviewed" in line
    assert out.index(f"wrote {d / 'parts.json'}") < out.index(line)  # after the wrote line


def test_the_named_command_marks_it_reviewed_again(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    d = _folder(tmp_path)
    assert main(["config", str(d), "--apply-profile", PROFILE]) == 0
    assert main(["config", str(d), "--apply-profile", PROFILE, "--reviewed"]) == 0
    assert json.loads((d / "parts.json").read_text(encoding="utf-8"))["placeholder"] is False
    assert "placeholder again" not in capsys.readouterr().out.split("--reviewed")[-1]


def test_a_file_that_was_a_placeholder_already_gets_no_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    d = tmp_path / "config"
    assert main(["config", str(d), "--apply-profile", PROFILE]) == 0
    assert "placeholder again" not in capsys.readouterr().out


def test_the_helpers(tmp_path: Path) -> None:
    d = _folder(tmp_path)
    before = reviewed_files(d, PROFILE)
    assert before == {"parts"}
    written = write_profile(d, PROFILE)
    assert unreviewed_again(before, written) == ["parts.json"]
    assert unreviewed_again(set(), written) == []
    assert reviewed_files(d, PROFILE) == set()
