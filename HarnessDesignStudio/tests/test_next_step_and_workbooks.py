# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""5.3.0: `new` names the step that gives a first result, and `export` says where the build
workbooks are (the friction audit, item 10)."""

from __future__ import annotations

from pathlib import Path

import pytest

from harness_design_studio.cli.main import build_workbook_line, main


def said(capsys: pytest.CaptureFixture[str], *argv: str, rc: int = 0) -> tuple[str, str]:
    assert main(list(argv)) == rc
    got = capsys.readouterr()
    return got.out, got.err


def test_new_points_to_generate_and_export(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out, _ = said(capsys, "new", str(tmp_path / "p"), "--template", "first-steps")
    assert f"Next: harness-design-studio generate {tmp_path / 'p'}, then " in out
    assert "validate" not in out


def test_new_points_to_export_when_the_example_has_harnesses(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out, _ = said(capsys, "new", str(tmp_path / "p"), "--template", "splice-by-hand")
    assert f"Next: harness-design-studio export {tmp_path / 'p'}   or open it" in out


def test_new_blank_points_to_the_app(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out, _ = said(capsys, "new", str(tmp_path / "p"), "--template", "blank")
    assert "Next: open it in the app (File > Open project) and add the devices" in out


def test_export_names_the_build_workbooks(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "p"
    said(capsys, "new", str(folder), "--template", "first-steps")
    said(capsys, "generate", str(folder))
    out, _ = said(capsys, "export", str(folder))
    first = folder / "outputs" / "harnesses" / "W001" / "W001_build.xlsx"
    assert f"Build workbooks: {first}, " in out
    assert first.is_file()


def test_a_blank_project_is_not_sent_to_generate(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "p"
    said(capsys, "new", str(folder), "--template", "blank")
    _, err = said(capsys, "export", str(folder), rc=1)
    assert "nothing to export: the project has no interfaces or connections yet" in err
    assert "run `harness-design-studio generate` first" not in err


def test_with_interfaces_the_refusal_names_export_generate(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "p"
    said(capsys, "new", str(folder), "--template", "first-steps")
    _, err = said(capsys, "export", str(folder), rc=1)
    assert "there are no harnesses to export" in err and "export --generate" in err


def test_the_workbook_line_is_short_on_a_big_project() -> None:
    files = [f"harnesses/W{i:03}/W{i:03}_build.xlsx" for i in range(1, 9)] + ["manifest.json"]
    line = build_workbook_line(Path("o"), files)
    assert line.endswith("W003_build.xlsx and 5 more.") and "W004" not in line
    assert build_workbook_line(Path("o"), files[:1]).startswith("Build workbook: ")
    assert build_workbook_line(Path("o"), ["manifest.json"]) == ""
