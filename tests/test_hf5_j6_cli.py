# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""HF5 batch J6, the command line part:

- HF5-10: `drc FILE`, `plan FILE`, `export FILE` and `export FILE --check` in a project folder
  read the folder `config` next to the harness, as the Workbench, `drc --project` and `export
  --project` do, and name it first; `--config none` reads none (the old way);
- HF5-18: `export --project DIR --check` names the harnesses that cannot be read apart from
  those that need an export, says how many are current, and says that a plan with written test
  results needs `--force`.

The harnesses are EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from test_plan_results import edit_test_sheet
from test_release_check import CLOSED

from hds.cli import main

needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")


@pytest.fixture
def project(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Path:
    """A project folder: W101.yml and a config folder (`hds config`) next to it."""
    root = tmp_path / "project"
    root.mkdir()
    (root / "W101.yml").write_text(CLOSED, encoding="utf-8")
    assert main(["config", str(root / "config")]) == 0
    capsys.readouterr()
    return root


def _run(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[int, str, str]:
    code = main(list(args))
    got = capsys.readouterr()
    return code, got.out, got.err


# ---- HF5-10 ---------------------------------------------------------------------------------------
def test_drc_reads_the_config_folder_next_to_the_harness(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    yml = str(project / "W101.yml")
    _, given, _ = _run(capsys, "drc", yml, "--config", str(project / "config"))
    _, default, err = _run(capsys, "drc", yml)
    assert default == given  # the same report as with --config config
    assert "does not exist" not in default  # no existing file is called missing
    assert "Config files" in default or "placeholder" in default
    assert f"config folder: {project / 'config'} (next to the harness" in err
    assert "--config none for none" in err
    # --config none: the old way, and no line about a folder
    _, none, err = _run(capsys, "drc", yml, "--config", "none")
    assert "config/" in none and "does not exist" in none
    assert "config folder" not in err


def test_json_stays_pure(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    import json

    _, out, err = _run(capsys, "drc", str(project / "W101.yml"), "--json")
    assert json.loads(out)["config"] is not None  # read with the config folder
    assert "config folder" in err


def test_without_a_config_folder_nothing_changes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "W1.yml").write_text(CLOSED, encoding="utf-8")
    _, plain, err = _run(capsys, "drc", str(tmp_path / "W1.yml"))
    _, none, _ = _run(capsys, "drc", str(tmp_path / "W1.yml"), "--config", "none")
    assert plain == none and "config folder" not in err


def test_a_config_folder_that_is_not_there_still_stops(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, _, err = _run(capsys, "drc", str(project / "W101.yml"), "--config", "nowhere")
    assert code == 1 and "There is no config folder nowhere" in err


def test_plan_names_the_config_folder(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = _run(capsys, "plan", str(project / "W101.yml"))
    assert f"config folder: {project / 'config'} (next to the harness" in out
    assert "Config files" in out


@needs_dot
def test_export_and_its_check_read_the_same_config_folder(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    yml = str(project / "W101.yml")
    code, out, _ = _run(capsys, "export", yml)
    assert code == 0 and "config folder:" in out
    report = (project / "W101.drc.txt").read_text(encoding="utf-8")
    assert "does not exist" not in report
    # export --check without --config: the inputs are the same, so the outputs are current
    code, out, _ = _run(capsys, "export", yml, "--check")
    assert code == 0, out
    # and the project check agrees (it always took config/ of the folder)
    code, out, _ = _run(capsys, "export", "--project", str(project), "--check")
    assert code == 0 and "All 1 harness(es) are current." in out


# ---- HF5-18 ---------------------------------------------------------------------------------------
@needs_dot
def test_project_check_names_unreadable_files_apart(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    for name in ("W102", "W103"):
        (project / f"{name}.yml").write_text(CLOSED, encoding="utf-8")
    assert _run(capsys, "export", "--project", str(project))[0] == 0
    (project / "W199.yml").write_text("connectors: [not, a, harness\n", encoding="utf-8")
    (project / "W102.yml").write_text(CLOSED + "# rev B\n", encoding="utf-8")
    code, out, _ = _run(capsys, "export", "--project", str(project), "--check")
    assert code == 1
    last = out.strip().splitlines()[-1]
    assert last == (
        "1 of 4 harness(es) need an export: W102.yml; 1 cannot be read: W199.yml. "
        "2 of 4 are current."
    )


@needs_dot
def test_project_check_says_a_filled_plan_needs_force(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(capsys, "export", "--project", str(project))[0] == 0
    edit_test_sheet(project / "W101.ods", ["PASS", "PASS"])
    (project / "W101.yml").write_text(CLOSED + "# rev B\n", encoding="utf-8")
    code, out, _ = _run(capsys, "export", "--project", str(project), "--check")
    assert code == 1
    line = next(x for x in out.splitlines() if x.startswith("W101.yml:"))
    assert line.startswith("W101.yml: stale")
    assert "plan holds 2 written test results: needs --force" in line
