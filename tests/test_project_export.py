# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""`export --project DIR` (roadmap R88, `hds.project_export`): every harness of a folder exported
through the same code as one export, the current ones skipped and named, outputs changed by hand
and filled-in plans not replaced without `--force` (HF3-01, HF4-01), one line per harness and a
summary."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from test_plan_results import edit_test_sheet
from test_release_check import CLOSED

from hds.cli import main
from hds.export import export_harness
from hds.ods import written_results
from hds.project_export import (
    CANNOT_READ,
    CURRENT,
    MISSING,
    MODIFIED,
    NOT_EXPORTED,
    STALE,
    export_item,
    list_project,
)

needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")

# Two outputs that drive one wire: the rule wire-direction gives an open error.
DRIVEN_TWICE = """\
connectors:
  J1: {pins: [1, 2], pinlabels: [TX, B]}
  J2: {pins: [1, 2], pinlabels: [TX, B]}
cables:
  W1: {wirecount: 2, length: 1}
connections:
  - - J1: [1, 2]
    - W1: [1, 2]
    - J2: [1, 2]
"""
DRIVEN_TWICE_META = 'pins:\n  J1:\n    "1": {direction: out}\n  J2:\n    "1": {direction: out}\n'


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    root.mkdir()
    for name in ("W101", "W102", "W103"):
        (root / f"{name}.yml").write_text(CLOSED, encoding="utf-8")
    return root


def _run(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[int, str, str]:
    code = main(["export", *args])
    got = capsys.readouterr()
    return code, got.out, got.err


# ---- R-PEXP-01: every harness, one line each, the same files as one export -----------------------
@needs_dot
def test_every_harness_is_exported_with_one_line_each(
    project: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out, _ = _run(capsys, "--project", str(project), "-o", str(project / "out"))
    assert code == 0
    for name in ("W101", "W102", "W103"):
        assert f"{name}.yml: wrote 7 files in out/" in out
        assert (project / "out" / f"{name}.provenance.json").is_file()
    assert "Exported 3 of 3 harnesses." in out
    assert "config folder: none" in out
    # the same files as one export of the harness
    one = export_harness(project / "W101.yml", tmp_path / "one")
    names = sorted(p.name for p in (project / "out").iterdir() if p.name.startswith("W101."))
    assert names == sorted(p.name for p in (tmp_path / "one").iterdir())
    for p in one.files:
        if p.suffix in (".svg", ".tsv"):
            assert (project / "out" / p.name).read_bytes() == p.read_bytes()


def test_the_folder_must_hold_harnesses(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, _, err = _run(capsys, "--project", str(tmp_path))
    assert code == 2 and "There is no .yml file" in err
    code, _, err = _run(capsys, "--project", str(tmp_path / "gone"))
    assert code == 2 and "There is no folder" in err


def test_the_options_that_do_not_go_together(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    yml = str(project / "W101.yml")
    assert _run(capsys, yml, "--project", str(project))[0] == 2
    assert _run(capsys, "--project", str(project), "--meta", "x.meta.yaml")[0] == 2
    assert _run(capsys, yml, "--all")[0] == 2
    assert _run(capsys, "--project", str(project), "--check", "--all")[0] == 2
    assert _run(capsys)[0] == 2


# ---- R-PEXP-02: current harnesses are skipped and named; --all exports them ----------------------
@needs_dot
def test_current_harnesses_are_skipped_and_named(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(capsys, "--project", str(project))[0] == 0
    stamp = (project / "W102.svg").stat().st_mtime_ns
    code, out, _ = _run(capsys, "--project", str(project))
    assert code == 0
    assert out.count(": current, skipped") == 3
    assert "Exported 0 of 3 harnesses; 3 current, skipped." in out
    assert (project / "W102.svg").stat().st_mtime_ns == stamp
    code, out, _ = _run(capsys, "--project", str(project), "--all")
    assert code == 0 and "Exported 3 of 3 harnesses." in out


# ---- R-PEXP-03: the list starts from the provenance check ----------------------------------------
@needs_dot
def test_the_list_comes_from_the_provenance_check(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    listing = list_project(project)
    assert [i.state for i in listing.items] == [NOT_EXPORTED] * 3
    assert all(i.needed for i in listing.items)
    assert _run(capsys, "--project", str(project))[0] == 0
    (project / "W102.yml").write_text(CLOSED + "# changed\n", encoding="utf-8")
    (project / "W103.svg").unlink()
    listing = list_project(project)
    assert [i.state for i in listing.items] == [CURRENT, STALE, MISSING]
    assert "W102.yml: changed since the export" in listing.items[1].notes
    code, out, _ = _run(capsys, "--project", str(project), "--check")
    assert code == 1
    assert "W101.yml: current" in out and "W102.yml: stale" in out
    assert "2 of 3 harness(es) need an export: W102.yml, W103.yml." in out
    code, out, _ = _run(capsys, "--project", str(project))
    assert code == 0
    assert "W101.yml: current, skipped" in out
    assert "W102.yml: wrote 7 files" in out and "W103.yml: wrote 7 files" in out
    assert _run(capsys, "--project", str(project), "--check")[0] == 0


# ---- R-PEXP-04: filled-in plans and outputs changed by hand are protected ------------------------
@needs_dot
def test_a_filled_in_plan_alone_keeps_the_harness_current(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(capsys, "--project", str(project))[0] == 0
    edit_test_sheet(project / "W101.ods", ["PASS", "PASS"])
    before = (project / "W101.ods").read_bytes()
    item = list_project(project).items[0]
    # an export keeps the plan of a harness that did not change (HF6-03): no --force (HF7-04)
    assert item.state == CURRENT and item.filled == 2 and not item.guarded and item.carried == 2
    code, out, _ = _run(capsys, "--project", str(project))
    assert code == 0
    assert "W101.yml: current, skipped (its plan holds 2 written test results" in out
    assert (project / "W101.ods").read_bytes() == before


@needs_dot
def test_a_filled_in_plan_of_a_changed_harness_needs_force(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(capsys, "--project", str(project))[0] == 0
    edit_test_sheet(project / "W101.ods", ["PASS"])
    before = (project / "W101.ods").read_bytes()
    for name in ("W101", "W102"):
        (project / f"{name}.yml").write_text(CLOSED + "# rev B\n", encoding="utf-8")
    code, out, err = _run(capsys, "--project", str(project))
    assert code == 1
    assert "W101.yml: nothing written: W101.ods holds 1 written test result" in err
    assert "W102.yml: wrote 7 files" in out  # the others are still exported
    assert "1 failed: W101.yml" in out
    assert "--force" in err and "<stem>.results-<date>.ods" in err
    assert (project / "W101.ods").read_bytes() == before
    code, out, _ = _run(capsys, "--project", str(project), "--force")
    assert code == 0
    copies = list(project.glob("W101.results-*.ods"))
    assert len(copies) == 1 and copies[0].read_bytes() == before
    assert f"W101.yml: wrote 7 files; kept the old plan as {copies[0].name}" in out
    assert written_results(project / "W101.ods") == 0


@needs_dot
def test_an_output_changed_by_hand_is_not_replaced(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(capsys, "--project", str(project))[0] == 0
    (project / "W103.svg").write_text("<svg/>", encoding="utf-8")
    item = list_project(project).items[2]
    assert item.state == MODIFIED and item.needed and item.changed == ("W103.svg",)
    code, _, err = _run(capsys, "--project", str(project))
    assert code == 1 and "W103.svg was changed after the last export" in err
    assert (project / "W103.svg").read_text(encoding="utf-8") == "<svg/>"


# ---- R-PEXP-05: one failure does not stop the others; folders; --strict --------------------------
@needs_dot
def test_a_harness_that_cannot_be_read_does_not_stop_the_others(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (project / "W102.yml").write_text("connectors: [\n", encoding="utf-8")
    listing = list_project(project)
    assert listing.items[1].state == CANNOT_READ and not listing.items[1].needed
    code, out, err = _run(capsys, "--project", str(project))
    assert code == 1
    assert "W102.yml: cannot be read:" in err
    assert "W101.yml: wrote" in out and "W103.yml: wrote" in out
    assert "Exported 2 of 3 harnesses; 1 failed: W102.yml." in out


@needs_dot
def test_the_outputs_follow_the_last_export(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(capsys, "--project", str(project), "-o", str(project / "out"))[0] == 0
    (project / "W104.yml").write_text(CLOSED, encoding="utf-8")  # never exported
    listing = list_project(project)
    assert {i.out_dir for i in listing.items} == {project / "out"}
    code, out, _ = _run(capsys, "--project", str(project))
    assert code == 0
    assert "W104.yml: wrote 7 files in out/" in out
    assert out.count(".yml: current, skipped") == 3
    assert not (project / "W104.svg").exists()


@needs_dot
def test_strict_and_release_cover_skipped_harnesses_too(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (project / "W103.yml").write_text(DRIVEN_TWICE, encoding="utf-8")
    (project / "W103.meta.yaml").write_text(DRIVEN_TWICE_META, encoding="utf-8")
    code, out, _ = _run(capsys, "--project", str(project))
    assert code == 0  # open errors alone: the export goes on, as for one file
    assert "W103.yml: wrote 7 files, 1 open error" in out
    assert "1 open rule error." in out
    code, out, err = _run(capsys, "--project", str(project), "--strict")
    assert code == 1 and "W103.yml: current, skipped, 1 open error" in out
    assert "--strict: code 1" in err
    code, _, err = _run(capsys, "--project", str(project), "--release")
    assert code == 1 and "release check: W103.yml:" in err


@needs_dot
def test_export_item_never_raises(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import hds.project_export as pe

    def boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("disk full")

    monkeypatch.setattr(pe, "export_harness", boom)
    listing = list_project(project)
    done = export_item(listing.items[0], config=listing.config)
    assert done.failed and done.line(project) == "W101.yml: failed: disk full"
    assert "1 failed: W101.yml" in listing.summary([done])
    assert "2 not chosen: W102.yml, W103.yml" in listing.summary([done])
    counts = listing.summary([done], names=False)  # the window lists the names (VIS3-05)
    assert "1 failed;" in counts and "2 not chosen." in counts and "W10" not in counts
