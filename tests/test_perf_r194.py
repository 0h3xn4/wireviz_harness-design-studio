# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The speed fixes of roadmap R194 for the findings PERF-01 to PERF-03 of R190: the values to fill
in are read from the cells of the plans without their paper layout, the project report runs the
rules of each harness once and says how far it is, and the project diff reads a revision with a
fixed few calls of Git and does not read a harness twice whose files did not change. Each gives
the same output as before. All values are EXAMPLE data."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

from hds.adapter import load_harness, snapshot, tool_format_error
from hds.meta import load_yaml
from hds.ods.plan import workbook

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "src" / "hds" / "examples"
FLATSAT = EXAMPLES / "flatsat"
PROJECT = EXAMPLES / "project"

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="Git is not installed")


def _generated(folder: Path) -> Path:
    import sys

    sys.path.insert(0, str(ROOT / "tests"))
    import project_generator as gen

    gen.write(folder, gen.Size(blocks=6, subsystems=2, harnesses=7, pairs=2, open=1))
    return folder


def _laid_out_values(view: Any) -> list[tuple[str, str, str, str]]:
    """`plan_values` as R157 made it: from the sheets with their paper layout."""
    front, middle, own = workbook._work_sheets(snapshot(view))
    out = [(*v, "") for _, opened in front for v in opened]
    return out + workbook.open_items([m for m in middle if m[0].name in own])


def _views(folder: Path) -> list[Any]:
    config = folder / "config" if (folder / "config").is_dir() else None
    return [load_harness(p, None, config) for p in sorted(folder.glob("*.yml"))]


# ---- PERF-03: the values to fill in without the paper layout -------------------------------------


def test_the_values_to_fill_in_are_those_of_the_laid_out_plan(tmp_path: Path) -> None:
    """R-PERF-25 (PERF-03): `plan_values` builds the sheets without column widths, page breaks
    and row heights, and finds exactly the cells of the plan with its layout, on the flatsat, the
    example project and a generated project."""
    views = _views(FLATSAT) + _views(PROJECT) + _views(_generated(tmp_path))
    assert len(views) > 10
    total = 0
    for view in views:
        values = workbook.plan_values(view)
        assert values == _laid_out_values(view), view.name
        total += len(values)
    assert total > 359  # the example project alone holds 359


def test_a_sheet_without_layout_holds_the_same_cells(tmp_path: Path) -> None:
    """R-PERF-25: a work sheet and a 5.3 sheet without layout hold the same rows, only the print
    set-up differs; the plan that is written keeps its layout."""
    view = snapshot(max(_views(_generated(tmp_path)), key=lambda v: len(v.wires())))
    front, middle, _ = workbook._work_sheets(view)
    bare_front, bare_middle, _ = workbook._work_sheets(view, layout=False)
    for (laid, opened), (bare, bare_opened) in zip(front, bare_front, strict=True):
        assert laid.rows == bare.rows and opened == bare_opened
    harness = bare_front[2][0]  # the harness sheet, the long one of the 5.3 layout
    assert harness.name == front[2][0].name and not harness.breaks and not harness.heights
    assert front[2][0].heights
    for (laid, head), (bare, bare_head) in zip(middle, bare_middle, strict=True):
        assert laid.rows == bare.rows and head == bare_head
        assert not bare.breaks and not bare.heights
    assert any(sheet.breaks for sheet, _ in middle)  # the plan itself is laid out
    assert any(sheet.heights for sheet, _ in middle)


# ---- PERF-01: the project report runs the rules once and says how far it is -----------------


def test_the_project_report_runs_the_rules_of_each_harness_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-26 (PERF-01): the status table hands its rule reports to the values to fill in,
    so the rules run once per harness for one report, and the report is the same."""
    import hds.open_values as ov
    import hds.project_status as ps
    from hds.project_report import read_report

    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    before = read_report(folder).ods()
    calls: list[str] = []
    real = ps.run_drc

    def counted(view: Any, *args: Any, **kwargs: Any) -> Any:
        calls.append(view.name)
        return real(view, *args, **kwargs)

    monkeypatch.setattr(ps, "run_drc", counted)
    monkeypatch.setattr(ov, "run_drc", counted)
    report = read_report(folder)
    assert sorted(calls) == sorted(p.stem for p in folder.glob("*.yml"))
    assert report.ods() == before
    assert report.open_values is not None and report.open_values.values == 359


def test_the_project_report_says_each_part_and_harness_it_reads(tmp_path: Path) -> None:
    """R-PERF-27 (PERF-01): `read_report(step=...)` says each part of `STEPS` in order, the
    status table and the values to fill in harness by harness (k of n)."""
    from hds.project_report import STEPS, read_report

    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    n = len(list(folder.glob("*.yml")))
    said: list[tuple[str, int, int]] = []
    read_report(folder, lambda part, k, total: said.append((part, k, total)))
    parts = list(dict.fromkeys(p for p, _, _ in said))
    assert parts == list(STEPS)
    assert [(k, t) for p, k, t in said if p == "status"] == [(k, n) for k in range(1, n + 1)]
    assert [(k, t) for p, k, t in said if p == "to fill in"] == [(k, n) for k in range(1, n + 1)]


def test_the_project_report_of_a_folder_with_an_unreadable_harness_says_its_steps(
    tmp_path: Path,
) -> None:
    """R-PERF-27: with a harness that cannot be read the report still says its parts, and the
    rules of the readable harnesses run once."""
    from hds.project_report import read_report

    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    (folder / "W002.yml").write_text("connectors: [x\n", encoding="utf-8")
    said: list[str] = []
    report = read_report(folder, lambda part, k, total: said.append(part))
    assert "status" in said and "to fill in" in said and said[-1] == "retest"
    assert report.open_values is not None and report.open_values.unread


def test_a_harness_read_by_yaml_is_not_read_a_second_time_for_the_tool_format(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """R-PERF-26: when YAML read a harness, an alias without its anchor cannot be in it, so the
    check for the tool format looks only at its connectors and does not parse the text again;
    without the data it still finds the aliases and the pin keys."""
    path = next(PROJECT.glob("*.yml"))
    text = path.read_text(encoding="utf-8")
    data = load_yaml(text)
    passes: list[str] = []
    real = yaml.parse
    monkeypatch.setattr(yaml, "parse", lambda *a, **k: passes.append("parse") or real(*a, **k))
    assert tool_format_error(path, text, data) is None
    assert passes == []
    tool = "connectors:\n  X1:\n    pinlabels: *missing\n"
    found = tool_format_error(path, tool)
    assert found is not None and passes == ["parse"]
    keyed = {"connectors": {"X1": {"pinlevel": [1]}}}
    from hds.adapter import TOOL_PIN_KEYS

    if "pinlevel" in TOOL_PIN_KEYS:
        assert tool_format_error(path, "connectors: {}\n", keyed) is not None


# ---- PERF-02: the project diff reads Git a fixed few times ------------------------------------


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=EXAMPLE", "-c", "user.email=example@example.invalid", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """The generated project in a Git repository, tagged `v1`, then one harness changed, one
    removed, one added and a sidecar changed (not committed: the folder now)."""
    root = tmp_path / "repo"
    folder = root / "harnesses"
    folder.mkdir(parents=True)
    _generated(folder)
    _git(root, "init", "-q")
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", "v1 (EXAMPLE)")
    _git(root, "tag", "v1")
    ymls = sorted(folder.glob("*.yml"))
    text = ymls[0].read_text(encoding="utf-8")
    ymls[0].write_text(text.replace("EX-CIRC-", "EX-CIRC-B-", 1), encoding="utf-8")
    shutil.move(ymls[1], folder / "H901.yml")  # removed, and added under another name
    side = ymls[2].with_name(f"{ymls[2].stem}.meta.yaml")
    if side.is_file():
        side.write_text(side.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    return folder


def _one_by_one(folder: Path, rev: str) -> dict[str, Any]:
    """The views of the revision as R181 read them: `git show` twice per harness."""
    from hds.diff import load_revision
    from hds.git_show import git_show

    listing = git_show(rev, "./", folder) or ""
    names = sorted(n for n in listing.splitlines()[2:] if n.endswith(".yml") and "/" not in n)
    return {n: snapshot(load_revision(rev, f"./{n}", folder, folder)) for n in names}


@needs_git
def test_the_project_diff_calls_git_a_fixed_few_times(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-28 (PERF-02): the project diff reads the revision with one `git ls-tree` and one
    `git cat-file --batch`, whatever the number of harnesses, and lists the same changes as
    the harnesses read one by one with `git show`."""
    import hds.git_show as gs
    from hds.project_diff import _now_views, compare_views, read_project_diff

    calls: list[str] = []
    real = gs._run

    def counted(exe: str, cwd: Path, *args: str, **kwargs: Any) -> Any:
        calls.append(args[0])
        return real(exe, cwd, *args, **kwargs)

    monkeypatch.setattr(gs, "_run", counted)
    found = read_project_diff(repo, "v1")
    harness_calls = [c for c in calls if c in ("ls-tree", "cat-file")]
    assert harness_calls == ["ls-tree", "cat-file"], calls
    assert calls.count("show") <= 2  # the block diagram of the revision, not the harnesses
    assert len(calls) <= 8, calls
    monkeypatch.setattr(gs, "_run", real)
    bad: dict[str, str] = {}
    old = _one_by_one(repo, "v1")
    new = _now_views(repo, bad, lambda k, n: None)
    blocks = found.blocks
    want = compare_views(repo, "v1", old, new, blocks, found.notes, (), found.blocks_error)
    assert found.to_dict() == want.to_dict()
    assert found.ods() == want.ods()
    assert found.changed and len(found.unchanged) >= 3


@needs_git
def test_a_harness_with_the_same_files_then_and_now_is_not_read_again(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-28: a harness whose `.yml` and sidecar hold the same text at the revision and now
    is the view read now (not parsed again); a changed one is read from the revision."""
    import hds.diff as diff
    from hds.interface_changes import revision_views
    from hds.project_diff import _now_views

    now = _now_views(repo, {}, lambda k, n: None)
    parsed: list[str] = []
    real = diff.revision_view
    monkeypatch.setattr(
        diff, "revision_view", lambda rev, path, *a: parsed.append(path) or real(rev, path, *a)
    )
    old = dict(revision_views(repo, "v1", {}, now=now))
    ymls = sorted(old)
    changed = {ymls[0], ymls[1], ymls[2]}
    assert {p[2:] for p in parsed} <= changed
    assert ymls[0] in {p[2:] for p in parsed} and ymls[1] in {p[2:] for p in parsed}
    for name in set(old) - changed:
        assert old[name] is now[name]
    assert all(old[n] is not now.get(n) for n in {p[2:] for p in parsed})


@needs_git
def test_line_ends_alone_do_not_make_a_harness_read_again(repo: Path) -> None:
    """R-PERF-28: a harness written with `\\r\\n` line ends now holds the same text as the
    revision (`hds.files.same_text`) and is not read again."""
    from hds.interface_changes import revision_views
    from hds.project_diff import _now_views

    yml = sorted(repo.glob("*.yml"))[3]
    yml.write_bytes(yml.read_bytes().replace(b"\n", b"\r\n"))
    now = _now_views(repo, {}, lambda k, n: None)
    old = dict(revision_views(repo, "v1", {}, now=now))
    assert old[yml.name] is now[yml.name]


@needs_git
def test_the_folder_of_a_revision_is_read_with_its_files(tmp_path: Path) -> None:
    """R-PERF-28: `git_folder` gives the files of the folder of a revision with the suffixes
    asked, two files of the same text each with it, not those of a subfolder; None for a
    folder that the revision does not have."""
    from hds.git_show import GitError, git_folder

    root = tmp_path / "repo"
    folder = root / "h"
    (folder / "sub").mkdir(parents=True)
    (folder / "A.yml").write_text("connectors: {}\n", encoding="utf-8")
    (folder / "B.yml").write_text("connectors: {}\n", encoding="utf-8")  # the same object
    (folder / "A.meta.yaml").write_text("harness: {}\n", encoding="utf-8")
    (folder / "notes.txt").write_text("EXAMPLE\n", encoding="utf-8")
    (folder / "sub" / "C.yml").write_text("connectors: {}\n", encoding="utf-8")
    (folder / "D.yml").write_bytes("cables: {W1: {notes: 'é'}}\n".encode())
    _git(root, "init", "-q")
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", "EXAMPLE")
    found = git_folder("HEAD", folder, (".yml", ".meta.yaml"))
    assert found == {
        "A.meta.yaml": b"harness: {}\n",
        "A.yml": b"connectors: {}\n",
        "B.yml": b"connectors: {}\n",
        "D.yml": "cables: {W1: {notes: 'é'}}\n".encode(),
    }
    (root / "other").mkdir()
    assert git_folder("HEAD", root / "other", (".yml",)) is None
    with pytest.raises(GitError):
        git_folder("no-such-tag", folder, (".yml",))
    with pytest.raises(GitError):
        git_folder("-x", folder, (".yml",))


@needs_git
def test_the_project_diff_says_each_part_it_reads(repo: Path) -> None:
    """R-PERF-29 (PERF-02): `read_project_diff(step=...)` says the harnesses read now one by
    one, then the revision and the comparison (the window shows them)."""
    from hds.project_diff import STEPS, read_project_diff

    said: list[tuple[str, int, int]] = []
    read_project_diff(repo, "v1", lambda part, k, n: said.append((part, k, n)))
    n = len(list(repo.glob("*.yml")))
    assert list(dict.fromkeys(p for p, _, _ in said)) == list(STEPS)
    assert [(k, t) for p, k, t in said if p == "now"] == [(k, n) for k in range(1, n + 1)]
