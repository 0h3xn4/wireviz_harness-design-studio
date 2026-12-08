# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""`harness-design-studio diff` (REQ-CC-03): two harnesses and their sidecars, read through the
adapter, give the added, removed and changed objects. A baseline can be a file of a Git
revision. Exit codes: 0 equal, 1 different, 2 wrong use or a file that cannot be read."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

from hds import git_show as git_show_module
from hds.adapter import view_of
from hds.cli import main
from hds.diff import diff_views, flatten, split_rev
from hds.meta import Meta

FIX = Path(__file__).parent / "fixtures"
needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="Git is not installed")


def bench() -> dict[str, Any]:
    data = yaml.safe_load((FIX / "bench.yml").read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def bench_meta() -> dict[str, Any]:
    data = yaml.safe_load((FIX / "bench.meta.yaml").read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def write(folder: Path, data: dict[str, Any], meta: dict[str, Any] | None = None) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    yml = folder / "harness.yml"
    yml.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    if meta is not None:
        (folder / "harness.meta.yaml").write_text(yaml.safe_dump(meta), encoding="utf-8")
    return yml


def changes(
    old: dict[str, Any],
    new: dict[str, Any],
    old_meta: Meta | None = None,
    new_meta: Meta | None = None,
) -> dict[tuple[str, str], Any]:
    result = diff_views(view_of(old, old_meta), view_of(new, new_meta), "a", "b")
    return {(c.kind, c.id): c for c in result.changes}


def fields(change: Any) -> dict[str, tuple[Any, Any]]:
    return {f.name: (f.old, f.new) for f in change.fields}


# ---- the comparison -----------------------------------------------------------------------------
def test_the_same_harness_has_no_change() -> None:
    assert changes(bench(), bench()) == {}


def test_connectors_added_removed_and_changed() -> None:
    new = bench()
    del new["connectors"]["S1"]
    new["connections"] = [c for c in new["connections"] if "S1" not in str(c)]
    new["connectors"]["J3"] = {"type": "D-sub", "pins": [1, 2]}  # WireViz keeps a used one
    new["connections"].append([{"J3": [1]}, {"W3": [1]}, {"J2": [5]}])
    new["connectors"]["J1"]["subtype"] = "male"
    new["connectors"]["J1"]["manufacturer"] = "EXAMPLE"
    got = changes(bench(), new)
    assert got[("connector", "S1")].change == "removed"
    assert got[("connector", "J3")].change == "added"
    assert got[("pin", "J3:1")].change == "added"
    assert fields(got[("connector", "J1")]) == {
        "subtype": ("female", "male"),
        "manufacturer": (None, "EXAMPLE"),
    }


def test_pins_and_pin_labels() -> None:
    new = bench()
    j1 = new["connectors"]["J1"]
    j1["pins"] = [1, 2, 3, 4, 5]
    j1["pinlabels"] = ["+28V", "GND", "CAN_H", "CAN_L", "SPARE"]
    got = changes(bench(), new)
    assert fields(got[("pin", "J1:2")]) == {"label": ("RTN", "GND")}
    assert got[("pin", "J1:5")].change == "added"
    assert fields(got[("pin", "J1:5")]) == {"label": (None, "SPARE")}


def test_cables_and_wires_colour_gauge_length() -> None:
    new = bench()
    c1 = new["cables"]["C1"]
    c1.update(wirecount=3, colors=["WH", "BU", "YE"], gauge="0.35 mm2", length=2)
    del new["cables"]["W2"]
    new["connections"] = [c for c in new["connections"] if "W2" not in str(c)]
    got = changes(bench(), new)
    cable = fields(got[("cable", "C1")])
    assert cable["gauge"] == ("0.25 mm²", "0.35 mm²")
    assert cable["length"] == ("1.2 m", "2 m")
    assert cable["wirecount"] == (2, 3)
    assert fields(got[("wire", "C1:2")]) == {"colour": ("GN", "BU")}
    assert got[("wire", "C1:3")].change == "added"
    assert got[("cable", "W2")].change == "removed"
    assert got[("wire", "W2:1")].change == "removed"
    assert got[("connection", "W2:1")].change == "removed"


def test_connections_changed() -> None:
    new = bench()
    new["connections"][0] = [{"J1": [1]}, {"W1": [1]}, {"J2": [2]}]
    got = changes(bench(), new)
    assert fields(got[("connection", "W1:1")]) == {"ends": (["J1:1 -> J2:1"], ["J1:1 -> J2:2"])}


def test_metadata_is_compared() -> None:
    new = bench()
    new["metadata"]["title"] = "Bench lead B (EXAMPLE)"
    got = changes(bench(), new)
    assert fields(got[("harness", "metadata")]) == {
        "title": ("Bench lead (EXAMPLE)", "Bench lead B (EXAMPLE)")
    }


def test_sidecar_fields() -> None:
    old_meta = Meta.from_dict(bench_meta())
    raw = bench_meta()
    raw["connectors"]["J1"]["icd_version"] = "2"
    raw["pins"]["J1"]["3"] = {"direction": "bidir"}
    del raw["wires"]["W1"]
    raw["waivers"] = []
    got = changes(bench(), bench(), old_meta, Meta.from_dict(raw))
    assert fields(got[("sidecar connector", "J1")]) == {"icd_version": ("1", "2")}
    assert got[("sidecar pin", "J1:3")].change == "added"
    assert got[("sidecar wire", "W1:1")].change == "removed"
    assert got[("waiver", "wire-direction @ C1:1")].change == "removed"
    assert not any(k[0] in ("connector", "pin", "cable", "wire") for k in got)


def test_an_empty_value_equals_a_missing_one() -> None:
    assert flatten(view_of(bench())) == flatten(view_of({**bench(), "options": {}}))


# ---- the command --------------------------------------------------------------------------------
def test_cli_equal_is_0(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    a = write(tmp_path / "a", bench(), bench_meta())
    b = write(tmp_path / "b", bench(), bench_meta())
    assert main(["diff", str(a), str(b)]) == 0
    assert "The harnesses are equal." in capsys.readouterr().out


def test_cli_text_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    new, meta = bench(), bench_meta()
    new["cables"]["W1"]["colors"] = ["OG"]
    meta["connectors"]["J1"]["icd_version"] = "2"
    a = write(tmp_path / "a", bench(), bench_meta())
    b = write(tmp_path / "b", new, meta)
    assert main(["diff", str(a), str(b)]) == 1
    out = capsys.readouterr().out
    assert "0 added, 0 removed, 2 changed" in out
    assert "colour: RD -> OG" in out
    assert "icd_version: 1 -> 2" in out


def test_cli_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    new = bench()
    new["connectors"]["J2"]["type"] = "Circular"
    a = write(tmp_path / "a", bench())
    b = write(tmp_path / "b", new)
    assert main(["diff", str(a), str(b), "--format", "json"]) == 1
    rep = json.loads(capsys.readouterr().out)
    assert rep["equal"] is False
    assert rep["counts"] == {"added": 0, "removed": 0, "changed": 1}
    assert rep["changes"] == [
        {
            "kind": "connector",
            "id": "J2",
            "change": "changed",
            "fields": [{"name": "type", "old": "D-sub", "new": "Circular"}],
        }
    ]


@pytest.mark.parametrize(
    "argv",
    [
        ["diff"],
        ["diff", "a.yml"],
        ["diff", "--rev", "HEAD", "a.yml", "b.yml"],
        ["diff", "a.yml", "b.yml", "--format", "xml"],
    ],
)
def test_cli_wrong_use_is_2(argv: list[str]) -> None:
    assert main(argv) == 2


def test_cli_a_file_that_cannot_be_read_is_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    a = write(tmp_path / "a", bench())
    bad = tmp_path / "bad.yml"
    bad.write_text("connections:\n  - - J9: [1]\n    - W9: [1]\n", encoding="utf-8")
    assert main(["diff", str(a), str(tmp_path / "none.yml")]) == 2
    assert "There is no file" in capsys.readouterr().err
    assert main(["diff", str(a), str(bad)]) == 2


def test_split_rev() -> None:
    assert split_rev("HEAD~1:harness.yml") == ("HEAD~1", "harness.yml")
    assert split_rev("v6.1.0:sub/h.yml") == ("v6.1.0", "sub/h.yml")
    assert split_rev("harness.yml") is None
    assert split_rev("C:\\work\\harness.yml") is None
    assert split_rev("C:/work/harness.yml") is None


# ---- Git revisions ------------------------------------------------------------------------------
def git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=EXAMPLE", "-c", "user.email=example@example.invalid",
         "-c", "commit.gpgsign=false", "-C", str(repo), *args],
        check=True,
        capture_output=True,
    )  # fmt: skip


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A Git repository with one commit of sub/harness.yml and its sidecar, then a change of
    both in the working folder."""
    root = tmp_path / "repo"
    yml = write(root / "sub", bench(), bench_meta())
    git(root, "init", "-q")
    git(root, "add", ".")
    git(root, "commit", "-q", "-m", "baseline")
    new, meta = bench(), bench_meta()
    new["cables"]["W1"]["gauge"] = "0.75 mm2"
    meta["pins"]["J1"]["1"]["current_a"] = 2.0
    write(root / "sub", new, meta)
    return yml


@needs_git
def test_rev_option_reads_the_file_and_sidecar_of_a_revision(
    repo: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(repo.parent.parent)
    assert main(["diff", "--rev", "HEAD", str(repo)]) == 1
    out = capsys.readouterr().out
    assert f"HEAD:{repo} -> {repo}" in out
    assert "gauge: 0.5 mm² -> 0.75 mm²" in out
    assert "current_a: 1 -> 2" in out
    assert "0 added, 0 removed, 2 changed" in out


@needs_git
def test_rev_path_argument(
    repo: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(repo.parent.parent)
    assert main(["diff", "HEAD:sub/harness.yml", "sub/harness.yml", "--format", "json"]) == 1
    rep = json.loads(capsys.readouterr().out)
    assert {(c["kind"], c["id"]) for c in rep["changes"]} == {
        ("cable", "W1"),
        ("sidecar pin", "J1:1"),
    }
    assert main(["diff", "HEAD:sub/harness.yml", "HEAD:sub/harness.yml"]) == 0


@needs_git
def test_a_bad_revision_or_path_is_2(
    repo: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(repo.parent.parent)
    assert main(["diff", "--rev", "no-such-rev", str(repo)]) == 2
    assert "not a Git revision" in capsys.readouterr().err
    assert main(["diff", "HEAD:sub/other.yml", str(repo)]) == 2
    assert "has no file sub/other.yml" in capsys.readouterr().err
    assert main(["diff", "--rev", "--output=x", str(repo)]) == 2


def test_without_git_the_code_is_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    yml = write(tmp_path, bench())
    monkeypatch.setattr(git_show_module.shutil, "which", lambda name: None)
    assert main(["diff", "--rev", "HEAD", str(yml)]) == 2
    assert "Git is not installed" in capsys.readouterr().err


def test_the_git_call_is_local(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The command line of the Git call: every transport off, no lazy fetch, no shell."""
    seen: list[tuple[list[str], dict[str, Any]]] = []

    def run(argv: list[str], **kw: Any) -> subprocess.CompletedProcess[bytes]:
        seen.append((argv, kw))
        return subprocess.CompletedProcess(argv, 0, b"abc\n", b"")

    monkeypatch.setattr(git_show_module.shutil, "which", lambda name: "/usr/bin/git")
    monkeypatch.setattr(git_show_module.subprocess, "run", run)
    assert git_show_module.git_show("HEAD", "./h.yml", tmp_path) == "abc\n"
    for argv, kw in seen:
        assert argv[:5] == ["/usr/bin/git", "-c", "protocol.allow=never", "-C", str(tmp_path)]
        assert kw["env"]["GIT_NO_LAZY_FETCH"] == "1"
        assert "shell" not in kw
    assert [a[5] for a, _ in seen] == ["rev-parse", "show"]
