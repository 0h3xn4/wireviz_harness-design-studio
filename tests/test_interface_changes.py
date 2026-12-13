# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The interface changes of a project since a Git revision (`wires --project DIR --since REV`,
roadmap R19, for change requests; REQ-CC-04 in intent). Systems engineers read the interface
level ("RS422 data between the OBC and the payload moved to W005.yml"), AIT reads the box pins
of each device. The example project of R16 is committed and tagged in a new repository, then
changed in the working tree."""

from __future__ import annotations

import io
import shutil
import subprocess
import zipfile
from pathlib import Path
from xml.etree import ElementTree

import pytest

from hds import cli
from hds.connection_list import ProjectError
from hds.git_show import GitError
from hds.interface_changes import (
    ADDED,
    CHANGED,
    INTERFACE_CHANGE_COLUMNS,
    PIN_CHANGE_COLUMNS,
    REMOVED,
    read_changes,
    revision_views,
    write_changes,
)

FIX = Path(__file__).parent / "fixtures" / "project"
TABLE = "urn:oasis:names:tc:opendocument:xmlns:table:1.0"
TEXT = "urn:oasis:names:tc:opendocument:xmlns:text:1.0"

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="Git is not installed")
pytestmark = needs_git

NEW_HARNESS = """\
# A new harness: SpaceWire from the OBC to the payload. Fictitious.
connectors:
  X1: {pins: [1, 2], pinlabels: [SPW_D, SPW_S]}
  X2: {pins: [1, 2], pinlabels: [SPW_D, SPW_S]}
cables:
  W9: {wirecount: 2, colors: [WH, BU]}
connections:
  - - X1: [1, 2]
    - W9: [1, 2]
    - X2: [1, 2]
"""
NEW_META = """\
connectors:
  X1: {mates_device: OBC, mates_connector: J9, interface: SpaceWire}
  X2: {mates_device: Payload, mates_connector: J3, interface: SpaceWire}
"""


def git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=EXAMPLE", "-c", "user.email=example@example.invalid", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """The example project in `repo/harnesses`, committed and tagged `v1`."""
    repo = tmp_path / "repo"
    folder = repo / "harnesses"
    shutil.copytree(FIX, folder)
    git(repo, "init", "-q")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "baseline")
    git(repo, "tag", "v1")
    return folder


def edit(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, old
    path.write_text(text.replace(old, new), encoding="utf-8")


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = cli.main(list(argv))
    out = capsys.readouterr()
    return code, out.out, out.err


def ods_rows(data: bytes, sheet: str) -> list[list[str]]:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        root = ElementTree.fromstring(z.read("content.xml"))
    for t in root.iter(f"{{{TABLE}}}table"):
        if t.get(f"{{{TABLE}}}name") != sheet:
            continue
        rows = []
        for r in t.iter(f"{{{TABLE}}}table-row"):
            cells = [
                "".join("".join(p.itertext()) for p in c.iter(f"{{{TEXT}}}p"))
                for c in r.iter(f"{{{TABLE}}}table-cell")
            ]
            rows.append(cells)
        return rows
    raise AssertionError(f"no sheet {sheet}")


# ---- R-PRJ-18: reading the revision -------------------------------------------------------------
def test_the_revision_is_read_through_git(project: Path) -> None:
    (project / "W002.yml").unlink()
    names = [n for n, _ in revision_views(project, "v1")]
    assert names == ["W001.yml", "W002.yml", "W003.yml", "W004.yml"]


def test_no_change_gives_no_change(project: Path) -> None:
    result = read_changes(project, "v1")
    assert not result.changed
    assert result.interfaces == () and result.pins == ()
    assert "No interface or box pin changed since v1." in result.text()


def test_a_revision_without_the_folder_has_every_interface_added(project: Path) -> None:
    repo = project.parent
    git(repo, "checkout", "-q", "--orphan", "other")
    git(repo, "rm", "-rq", "--cached", ".")
    git(repo, "commit", "-q", "--allow-empty", "-m", "empty")
    git(repo, "tag", "empty")
    git(repo, "checkout", "-q", "-f", "v1")
    result = read_changes(project, "empty")
    assert result.changed
    assert {c.change for c in result.interfaces} == {ADDED}
    assert {c.change for c in result.pins} == {ADDED}
    assert "empty has no .yml file in this folder" in result.text()


# ---- R-PRJ-19: the interface level --------------------------------------------------------------
def test_an_interface_that_moved_to_another_harness_is_changed(project: Path) -> None:
    git(project.parent, "mv", "harnesses/W003.yml", "harnesses/W005.yml")
    git(project.parent, "mv", "harnesses/W003.meta.yaml", "harnesses/W005.meta.yaml")
    result = read_changes(project, "v1")
    assert result.harnesses_added == ("W005.yml",)
    assert result.harnesses_removed == ("W003.yml",)
    rs422 = [c for c in result.interfaces if c.row.interface == "RS422 data"]
    assert [c.change for c in rs422] == [CHANGED]
    assert rs422[0].fields == (("Harnesses", "W003.yml", "W005.yml"),)
    text = result.text()
    assert "changed: OBC J7 - Payload J1: RS422 data" in text
    assert "    Harnesses: W003.yml -> W005.yml" in text


def test_added_and_removed_interfaces(project: Path) -> None:
    (project / "W002.yml").unlink()
    (project / "W002.meta.yaml").unlink()
    (project / "W005.yml").write_text(NEW_HARNESS, encoding="utf-8")
    (project / "W005.meta.yaml").write_text(NEW_META, encoding="utf-8")
    result = read_changes(project, "v1")
    got = {(c.change, c.row.device_a, c.row.device_b, c.row.interface) for c in result.interfaces}
    assert got == {
        (ADDED, "OBC", "Payload", "SpaceWire"),
        (REMOVED, "OBC", None, "HK_UART"),
    }
    text = result.text()
    assert "Interfaces: 1 added, 1 removed, 0 changed" in text
    assert "added: OBC J9 - Payload J3: SpaceWire (W005.yml)" in text
    assert "removed: OBC J6 - inline, not traced X4: HK_UART (W002.yml)" in text


def test_a_renamed_interface_is_removed_and_added(project: Path) -> None:
    edit(project / "W003.meta.yaml", "interface: RS422 data}", "interface: RS422 TM}")  # both
    result = read_changes(project, "v1")
    got = {(c.change, c.row.interface) for c in result.interfaces}
    assert got == {(ADDED, "RS422 TM"), (REMOVED, "RS422 data")}


def test_a_pin_label_change_is_no_interface_change(project: Path) -> None:
    edit(project / "W003.yml", "pinlabels: [TX+, TX-]", "pinlabels: [TXD+, TX-]")
    result = read_changes(project, "v1")
    assert result.interfaces == ()
    assert result.changed


# ---- R-PRJ-20: the box pin level ----------------------------------------------------------------
def test_a_changed_pin_lists_each_field_that_differs(project: Path) -> None:
    edit(project / "W003.yml", "pinlabels: [TX+, TX-]", "pinlabels: [TXD+, TX-]")
    result = read_changes(project, "v1")
    changed = [(p.device, p.box_connector, p.pin, p.fields) for p in result.pins]
    assert changed == [("OBC", "J7", "1", (("Signal", "TX+", "TXD+"),))]
    text = result.text()
    assert "Box pins: 0 added, 0 removed, 1 changed" in text
    assert "  OBC\n    changed: J7:1\n      Signal: TX+ -> TXD+" in text


def test_pins_are_added_and_removed_grouped_by_device(project: Path) -> None:
    (project / "W002.yml").unlink()
    (project / "W002.meta.yaml").unlink()
    (project / "W005.yml").write_text(NEW_HARNESS, encoding="utf-8")
    (project / "W005.meta.yaml").write_text(NEW_META, encoding="utf-8")
    result = read_changes(project, "v1")
    added = [(p.device, p.box_connector, p.pin) for p in result.pins if p.change == ADDED]
    assert added == [
        ("OBC", "J9", "1"),
        ("OBC", "J9", "2"),
        ("Payload", "J3", "1"),
        ("Payload", "J3", "2"),
    ]
    removed = {p.device for p in result.pins if p.change == REMOVED}
    assert removed == {"OBC"}
    first = next(p for p in result.pins if p.change == ADDED)
    fields = dict((w, a) for w, _, a in first.fields)
    assert fields["Signal"] == "SPW_D"
    assert fields["Harness"] == "W005.yml"
    assert fields["Far end"] == "Payload : J3 : 1"
    assert "Direction" not in fields  # not given: no value to list
    devices = [
        line.strip() for line in result.text().splitlines() if line in ("  OBC", "  Payload")
    ]
    assert devices == ["OBC", "Payload"]


def test_a_far_end_that_moved_is_a_changed_pin(project: Path) -> None:
    edit(
        project / "W003.meta.yaml",
        "mates_device: Payload, mates_connector: J1",
        "mates_device: Payload, mates_connector: J4",
    )
    result = read_changes(project, "v1")
    obc = [p for p in result.pins if p.device == "OBC" and p.change == CHANGED]
    assert [p.fields for p in obc][0] == (("Far end", "Payload : J1 : 1", "Payload : J4 : 1"),)
    payload = {(p.change, p.box_connector) for p in result.pins if p.device == "Payload"}
    assert payload == {(ADDED, "J4"), (REMOVED, "J1")}
    iface = [c for c in result.interfaces if c.row.interface == "RS422 data"]
    assert iface[0].fields == (("Connectors of B", "J1", "J4"),)


# ---- R-PRJ-20: the .ods -------------------------------------------------------------------------
def test_the_ods_has_both_sheets_the_same_each_time(project: Path, tmp_path: Path) -> None:
    edit(project / "W003.yml", "pinlabels: [TX+, TX-]", "pinlabels: [TXD+, TX-]")
    git(project.parent, "mv", "harnesses/W004.yml", "harnesses/W006.yml")
    git(project.parent, "mv", "harnesses/W004.meta.yaml", "harnesses/W006.meta.yaml")
    result = read_changes(project, "v1")
    one = write_changes(result, tmp_path / "out" / "changes.ods").read_bytes()
    two = write_changes(read_changes(project, "v1"), tmp_path / "again.ods").read_bytes()
    assert one == two
    interfaces = ods_rows(one, "Interface changes")
    assert interfaces[0] == list(INTERFACE_CHANGE_COLUMNS)
    assert [
        "changed",
        "EGSE",
        "P1",
        "OBC",
        "J8",
        "Test UART",
        "W006.yml",
        "1",
        "Harnesses: W004.yml -> W006.yml",
    ] in interfaces
    pins = ods_rows(one, "Pin changes")
    assert pins[0] == list(PIN_CHANGE_COLUMNS)
    assert ["changed", "OBC", "J7", "1", "Signal", "TX+", "TXD+"] in pins


def test_the_txt_export_is_the_text(project: Path, tmp_path: Path) -> None:
    result = read_changes(project, "v1")
    out = write_changes(result, tmp_path / "changes.txt")
    assert out.read_text(encoding="utf-8") == result.text()
    with pytest.raises(ProjectError, match=r"\.ods or \.txt"):
        write_changes(result, tmp_path / "changes.tsv")


# ---- R-PRJ-21: the command ----------------------------------------------------------------------
def test_the_command_gives_0_without_a_change(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out, _ = run(capsys, "wires", "--project", str(project), "--since", "v1")
    assert code == 0
    assert "No interface or box pin changed since v1." in out


def test_the_command_gives_1_for_a_change(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    edit(project / "W003.yml", "pinlabels: [TX+, TX-]", "pinlabels: [TXD+, TX-]")
    code, out, _ = run(capsys, "wires", "--project", str(project), "--since", "v1")
    assert code == 1
    assert "Signal: TX+ -> TXD+" in out


def test_the_command_writes_the_ods_and_nothing_next_to_the_harnesses(
    project: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    edit(project / "W003.yml", "pinlabels: [TX+, TX-]", "pinlabels: [TXD+, TX-]")
    before = sorted(p.name for p in project.iterdir())
    out_file = tmp_path / "changes.ods"
    code, out, _ = run(
        capsys, "wires", "--project", str(project), "--since", "v1", "--export", str(out_file)
    )
    assert code == 1
    assert f"wrote {out_file}" in out
    assert "Interfaces: 0 added, 0 removed, 0 changed" in out
    assert out_file.is_file()
    assert sorted(p.name for p in project.iterdir()) == before


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        (["--format", "json"], "--since"),
        (["--export", "x.tsv"], ".ods or .txt"),
    ],
)
def test_wrong_use_of_since_gives_2(
    project: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    extra: list[str],
    message: str,
) -> None:
    argv = ["wires", "--project", str(project), "--since", "v1"]
    argv += [str(tmp_path / e) if e.startswith("x.") else e for e in extra]
    code, _, err = run(capsys, *argv)
    assert code == 2
    assert message in err
    assert not (tmp_path / "x.tsv").exists()


def test_since_without_project_gives_2(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, _, err = run(capsys, "wires", str(project / "W001.yml"), "--since", "v1")
    assert code == 2
    assert "--since goes with --project" in err


def test_a_wrong_revision_gives_2(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, _, err = run(capsys, "wires", "--project", str(project), "--since", "nosuchtag")
    assert code == 2
    assert "nosuchtag" in err or "revision" in err
    with pytest.raises(GitError):
        read_changes(project, "nosuchtag")


def test_a_folder_outside_a_repository_gives_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "plain"
    shutil.copytree(FIX, folder)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    code, _, err = run(capsys, "wires", "--project", str(folder), "--since", "v1")
    assert code == 2
    assert err


def test_a_harness_of_the_revision_that_cannot_be_read_gives_2(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (project / "W001.yml").write_text("connectors: [\n", encoding="utf-8")
    git(project.parent, "commit", "-qam", "broken")
    git(project.parent, "tag", "broken")
    git(project.parent, "checkout", "-q", "v1", "--", ".")
    code, _, err = run(capsys, "wires", "--project", str(project), "--since", "broken")
    assert code == 2
    assert "broken:W001.yml" in err
