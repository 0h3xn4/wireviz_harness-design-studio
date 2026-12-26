# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R191 upgrade check, the message parts of UPG-05 and UPG-06.

UPG-05 (R-UPG-06): the pin keys `01` and `"1"` of one connector are one pin written twice; the
message named `1` and `"1"`, so the person searched for a `1:` that the file does not have. It
now quotes both keys as the file writes them, with the line of the first.

UPG-06 (R-UPG-07): after an update, every output is stale; `export --project` and its `--check`
stopped at a filled-in plan and named only `--force`, which hands out blank plans. They now
name `plan --retest --project DIR`, which lists the tests to repeat (none after an update
alone)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from test_plan_results import edit_test_sheet
from test_release_check import CLOSED

from hds.cli import main
from hds.meta import MetaError
from hds.meta.loading import meta_from_text

needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")


# ---- UPG-05 ------------------------------------------------------------------------------------
def test_upg05_the_message_quotes_the_keys_as_written() -> None:
    text = 'pins:\n  J2:\n    01:\n      level: 28V\n    "1":\n      role: power\n'
    with pytest.raises(MetaError) as exc:
        meta_from_text(Path("h.meta.yaml"), text)
    assert str(exc.value) == (
        "h.meta.yaml, line 5, column 5: pins.J2.1: the pin 1 is written twice in pins.J2 (as 01 "
        'on line 3 and as "1"; the keys are text, so both name the pin 1). Keep one of the two '
        "keys and put all fields of the pin under it."
    )


def test_upg05_the_text_key_first_is_named_as_written_too() -> None:
    text = "pins:\n  J2:\n    '1':\n      level: 28V\n    01:\n      role: power\n"
    with pytest.raises(MetaError, match=r"\(as '1' on line 3 and as 01; the keys are text"):
        meta_from_text(Path("h.meta.yaml"), text)


@pytest.mark.parametrize("keys", [("'01'", "01"), ("'01'", "1"), ("A", "'B'")])
def test_upg05_keys_that_are_other_pins_still_read(keys: tuple[str, str]) -> None:
    """`'01'` is the text 01, not the pin 1: no new refusal."""
    a, b = keys
    meta = meta_from_text(
        Path("h.meta.yaml"), f"pins:\n  J1:\n    {a}: {{level: 28V}}\n    {b}: {{role: power}}\n"
    )
    assert len(meta.pins["J1"]) == 2


# ---- UPG-06 ------------------------------------------------------------------------------------
@pytest.fixture
def project(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Path:
    root = tmp_path / "project"
    root.mkdir()
    (root / "W101.yml").write_text(CLOSED, encoding="utf-8")
    assert main(["config", str(root / "config")]) == 0
    assert main(["export", "--project", str(root)]) == 0
    edit_test_sheet(root / "W101.ods", ["PASS", "PASS"])
    (root / "W101.yml").write_text(CLOSED + "# rev B\n", encoding="utf-8")
    capsys.readouterr()
    return root


@needs_dot
def test_upg06_export_project_names_the_retest(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["export", "--project", str(project)]) == 1
    err = capsys.readouterr().err
    assert "export again with --force" in err
    assert f"plan --retest --project {project}` lists the tests to repeat" in err


@needs_dot
def test_upg06_the_check_names_the_retest(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["export", "--project", str(project), "--check"]) == 1
    out = capsys.readouterr().out
    assert "needs --force" in out
    last = out.strip().splitlines()[-1]
    assert last.endswith(
        "(new, changed and gone), before or after the export; after an update of the program "
        "alone it lists none."
    )
    assert f"plan --retest --project {project}`" in last


@needs_dot
def test_upg06_the_hint_names_a_command_that_runs(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["plan", "--retest", "--project", str(project)]) in (0, 1)
    assert "W101" in capsys.readouterr().out


@needs_dot
def test_upg06_no_hint_without_a_filled_plan(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "p"
    root.mkdir()
    (root / "W101.yml").write_text(CLOSED, encoding="utf-8")
    assert main(["export", "--project", str(root), "--check"]) == 1
    assert "--retest" not in capsys.readouterr().out
