# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The changes of the block diagram since a Git revision (`blocks diff DIR --since REV`, roadmap
R28): a change request or a review board asks "what changed in the plan since baseline v1". The
example block diagram is committed and tagged in a new repository, then changed in the working
tree."""

from __future__ import annotations

import io
import shutil
import subprocess
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

import pytest
import yaml

from hds import cli
from hds.block_changes import (
    ADDED,
    BLOCK,
    CHANGE_COLUMNS,
    CHANGED,
    INTERFACE,
    REMOVED,
    RENAMED,
    SUBSYSTEM,
    TITLE,
    BlockChangesError,
    ItemChange,
    read_changes,
    revision_blocks,
    write_changes,
)
from hds.blocks import FILE_NAME, BlocksError, load_blocks
from hds.git_show import GitError

EXAMPLE = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / FILE_NAME
TABLE = "urn:oasis:names:tc:opendocument:xmlns:table:1.0"
TEXT = "urn:oasis:names:tc:opendocument:xmlns:text:1.0"

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="Git is not installed")
pytestmark = needs_git


def git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=EXAMPLE", "-c", "user.email=example@example.invalid", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


def read(folder: Path) -> dict[str, Any]:
    data = yaml.safe_load((folder / FILE_NAME).read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def write(folder: Path, data: dict[str, Any]) -> None:
    (folder / FILE_NAME).write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def interface(data: dict[str, Any], iid: str) -> dict[str, Any]:
    return next(i for i in data["interfaces"] if i["id"] == iid)


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """The example block diagram in `repo/harnesses`, committed and tagged `v1`."""
    repo = tmp_path / "repo"
    folder = repo / "harnesses"
    folder.mkdir(parents=True)
    shutil.copyfile(EXAMPLE, folder / FILE_NAME)
    git(repo, "init", "-q")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "baseline")
    git(repo, "tag", "v1")
    return folder


def run(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[int, str, str]:
    code = cli.main(["blocks", "diff", *args])
    out, err = capsys.readouterr()
    return code, out, err


def find(changes: tuple[ItemChange, ...], kind: str, name: str) -> ItemChange:
    return next(c for c in changes if c.kind == kind and c.name == name)


def test_the_revision_is_read_through_git(project: Path) -> None:
    old = revision_blocks(project, "v1")
    assert old == load_blocks(project / FILE_NAME)
    with pytest.raises(GitError):
        revision_blocks(project, "no-such-tag")
    (project / FILE_NAME).unlink()
    git(project.parent, "commit", "-q", "-a", "-m", "no diagram")
    assert revision_blocks(project, "HEAD") is None


def test_no_change_gives_no_change(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    result = read_changes(project, "v1")
    assert not result.changed and result.items == ()
    code, out, _ = run(capsys, str(project), "--since", "v1")
    assert code == cli.OK
    assert "No subsystem, block or interface changed since v1." in out


def test_moving_boxes_and_lines_is_not_a_change(project: Path) -> None:
    data = read(project)
    for k, section in (("subsystems", data["subsystems"]), ("blocks", data["blocks"])):
        for i, entry in enumerate(section.values()):
            entry.update(x=10 * i, y=20 if k == "blocks" else 0, width=120, height=60)
    interface(data, "IF-1")["route"] = [[5, 5], [50, 5]]
    write(project, data)
    assert load_blocks(project / FILE_NAME).has_layout()
    assert not read_changes(project, "v1").changed


def test_each_change_of_the_plan_is_listed_field_by_field(project: Path) -> None:
    data = read(project)
    data["title"] = "Small satellite, baseline v2 (EXAMPLE)"
    data["subsystems"]["Thermal"] = {"parent": "Spacecraft"}
    del data["subsystems"]["Payload module"]
    data["blocks"]["Payload"].pop("subsystem")
    data["blocks"]["OBC"]["models"] = ["FM", "EM", "QM", "Flatsat"]
    data["blocks"]["Battery"]["notes"] = "Li-ion (EXAMPLE)"
    data["blocks"]["Heater"] = {"type": "flight", "models": ["FM"], "subsystem": "Thermal"}
    data["blocks"]["Antenna"]["subsystem"] = "Spacecraft"
    data["interfaces"] = [i for i in data["interfaces"] if i["id"] != "IF-8"]
    del data["blocks"]["Antenna"]
    interface(data, "IF-2").update(type="discrete", to="PCDU")
    data["interfaces"].append(
        {"id": "IF-17", "from": "PCDU", "to": "Heater", "name": "Heater power", "type": "power"}
    )
    write(project, data)

    result = read_changes(project, "v1")
    items = result.items
    assert result.changed
    title = find(items, TITLE, "")
    assert title.fields == (
        ("title", "Small satellite with its TVAC setup (EXAMPLE)", data["title"]),
    )
    assert find(items, SUBSYSTEM, "Thermal").change == ADDED
    assert find(items, SUBSYSTEM, "Thermal").fields == (("parent", "", "Spacecraft"),)
    assert find(items, SUBSYSTEM, "Payload module").change == REMOVED
    assert find(items, BLOCK, "Payload").fields == (("subsystem", "Payload module", ""),)
    obc = find(items, BLOCK, "OBC")
    assert obc.change == CHANGED
    assert obc.fields == (("models", "FM, EM, Flatsat", "FM, EM, QM, Flatsat"),)
    assert find(items, BLOCK, "Battery").fields == (("notes", "", "Li-ion (EXAMPLE)"),)
    heater = find(items, BLOCK, "Heater")
    assert heater.change == ADDED
    assert heater.fields == (
        ("type", "", "flight"),
        ("models", "", "FM"),
        ("subsystem", "", "Thermal"),
    )
    antenna = find(items, BLOCK, "Antenna")
    assert antenna.change == REMOVED
    assert ("subsystem", "Avionics", "") in antenna.fields
    removed = find(items, INTERFACE, "IF-8")
    assert removed.change == REMOVED and removed.about == "Transceiver - Antenna: S-band"
    if2 = find(items, INTERFACE, "IF-2")
    assert if2.change == CHANGED
    assert if2.fields == (("to", "Payload", "PCDU"), ("type", "data", "discrete"))
    assert if2.about == "OBC - PCDU: RS422 data redundant"
    assert find(items, INTERFACE, "IF-17").change == ADDED
    # nothing else: IF-1 and the other blocks are the same
    assert len(items) == 11
    # the order: the title, then subsystems, blocks and interfaces, each by name or id
    kinds = [c.kind for c in items]
    assert kinds == sorted(kinds, key=[TITLE, SUBSYSTEM, BLOCK, INTERFACE].index)
    ids = [c.name for c in items if c.kind == INTERFACE]
    assert ids == ["IF-2", "IF-8", "IF-17"]  # natural order: IF-2 before IF-17

    text = result.text()
    assert text.startswith("Block diagram changes in harnesses since v1\n")
    assert "Title: Small satellite with its TVAC setup (EXAMPLE) -> Small satellite" in text
    assert "Subsystems: 1 added, 1 removed, 0 changed" in text
    assert "Blocks: 1 added, 1 removed, 3 changed" in text
    assert "Interfaces: 1 added, 1 removed, 1 changed" in text
    assert "  changed: OBC\n      models: FM, EM, Flatsat -> FM, EM, QM, Flatsat" in text
    assert "  changed: Payload\n      subsystem: Payload module -> (none)" in text
    assert "  added: Heater: type flight; models FM; subsystem Thermal" in text
    assert "  removed: IF-8 (Transceiver - Antenna: S-band): from Transceiver; to Antenna" in text
    assert "  changed: IF-2 (OBC - PCDU: RS422 data redundant)\n      to: Payload -> PCDU" in text


def test_a_renamed_block_is_one_rename(project: Path) -> None:
    """A rename is one change "renamed: OBC -> On-board computer" (HF7-26, D12), no longer one
    removed and one added block; its interfaces change their `from` or `to`."""
    data = read(project)
    data["blocks"]["On-board computer"] = data["blocks"].pop("OBC")
    for i in data["interfaces"]:
        for end in ("from", "to"):
            if i[end] == "OBC":
                i[end] = "On-board computer"
    write(project, data)
    items = read_changes(project, "v1").items
    assert not [c for c in items if c.kind == BLOCK and c.name == "OBC"]
    renamed = find(items, BLOCK, "On-board computer")
    assert renamed.change == RENAMED and renamed.old_name == "OBC"
    assert renamed.fields == (("name", "OBC", "On-board computer"),)
    assert renamed.text() == "renamed: OBC -> On-board computer"
    if1 = find(items, INTERFACE, "IF-1")
    assert if1.fields == (("from", "OBC", "On-board computer"),)
    assert {c.kind for c in items} == {BLOCK, INTERFACE}


def test_a_revision_without_the_file_has_every_item_added(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = project.parent
    shutil.copyfile(EXAMPLE, repo / "other.txt")
    git(repo, "rm", "-q", "--cached", f"harnesses/{FILE_NAME}")
    git(repo, "add", "other.txt")
    git(repo, "commit", "-q", "-m", "no diagram yet")
    result = read_changes(project, "HEAD")
    diagram = load_blocks(project / FILE_NAME)
    assert result.note == f"HEAD has no {FILE_NAME} in this folder: every item is added."
    assert {c.change for c in result.items} == {ADDED}
    assert len(result.items) == (
        1 + len(diagram.subsystems) + len(diagram.blocks) + len(diagram.interfaces)
    )
    code, out, _ = run(capsys, str(project), "--since", "HEAD")
    assert code == cli.FAIL and result.note in out


def test_a_diagram_that_is_gone_has_every_item_removed(project: Path) -> None:
    (project / FILE_NAME).unlink()
    result = read_changes(project, "v1")
    assert result.note == f"There is no {FILE_NAME} in this folder now: every item is removed."
    assert {c.change for c in result.items} == {REMOVED}


def test_errors_give_code_2(
    project: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # a revision that is not one
    code, _, err = run(capsys, str(project), "--since", "no-such-tag")
    assert code == cli.USAGE and "blocks" in err
    # a folder outside a repository
    alone = tmp_path / "alone"
    alone.mkdir()
    shutil.copyfile(EXAMPLE, alone / FILE_NAME)
    code, _, err = run(capsys, str(alone), "--since", "HEAD")
    assert code == cli.USAGE
    # a folder that does not exist
    code, _, err = run(capsys, str(tmp_path / "missing"), "--since", "v1")
    assert code == cli.USAGE and "There is no folder" in err
    # no diagram now and none at the revision
    empty = project.parent / "empty"
    empty.mkdir()
    with pytest.raises(BlockChangesError, match="neither now nor at v1"):
        read_changes(empty, "v1")
    code, _, err = run(capsys, str(empty), "--since", "v1")
    assert code == cli.USAGE and "neither now nor at v1" in err
    # --since is required, and the export is .ods or .txt
    code, _, _ = run(capsys, str(project))
    assert code == cli.USAGE
    code, _, err = run(capsys, str(project), "--since", "v1", "--export", "x.csv")
    assert code == cli.USAGE and ".ods or .txt" in err


def test_a_diagram_that_cannot_be_read_names_its_side(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = project.parent
    (project / FILE_NAME).write_text("format: 1\nblocks:\n  OBC: {type: [rocket]}\n")
    git(repo, "commit", "-q", "-a", "-m", "broken")
    git(repo, "tag", "broken")
    with pytest.raises(BlocksError, match=rf"^broken:{FILE_NAME}, line 3, column \d+: "):
        revision_blocks(project, "broken")
    shutil.copyfile(EXAMPLE, project / FILE_NAME)
    code, _, err = run(capsys, str(project), "--since", "broken")
    assert code == cli.USAGE and f"broken:{FILE_NAME}, line 3" in err and "rocket" not in err
    # the diagram of now cannot be read
    (project / FILE_NAME).write_text("format: 1\nshapes: []\n")
    code, _, err = run(capsys, str(project), "--since", "v1")
    assert code == cli.USAGE and f"{FILE_NAME}, line 2" in err


def _ods_rows(data: bytes) -> list[list[str]]:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        root = ElementTree.fromstring(z.read("content.xml"))
    sheets = root.findall(f".//{{{TABLE}}}table")
    assert [s.get(f"{{{TABLE}}}name") for s in sheets] == ["Block diagram changes"]
    rows = []
    for row in sheets[0].findall(f".//{{{TABLE}}}table-row"):
        cells = row.findall(f"{{{TABLE}}}table-cell")
        rows.append(["".join(p.text or "" for p in c.iter(f"{{{TEXT}}}p")) for c in cells])
    return rows


def test_the_export_writes_ods_or_text_and_nothing_else(
    project: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = read(project)
    data["blocks"]["OBC"]["models"] = ["FM"]
    interface(data, "IF-3")["name"] = "28 V power main"
    write(project, data)
    before = {p.name: p.read_bytes() for p in project.iterdir()}

    out_ods = tmp_path / "out" / "changes.ods"
    code, out, _ = run(capsys, str(project), "--since", "v1", "--export", str(out_ods))
    assert code == cli.FAIL
    assert out.startswith(f"wrote {out_ods}\nBlock diagram changes in harnesses since v1\n")
    rows = _ods_rows(out_ods.read_bytes())
    header = [r for r in rows if r and r[0] == "Change"]
    assert header and header[0][: len(CHANGE_COLUMNS)] == list(CHANGE_COLUMNS)
    body = [r[: len(CHANGE_COLUMNS)] for r in rows if r and r[0] in (ADDED, REMOVED, CHANGED)]
    assert body == [
        [CHANGED, BLOCK, "OBC", "", "models", "FM, EM, Flatsat", "FM"],
        [
            CHANGED,
            INTERFACE,
            "IF-3",
            "PCDU - Payload: 28 V power main",
            "name",
            "28 V power",
            "28 V power main",
        ],
    ]
    result = read_changes(project, "v1")
    assert result.ods() == result.ods()  # the same changes give the same bytes

    out_txt = tmp_path / "changes.txt"
    write_changes(result, out_txt)
    assert out_txt.read_text(encoding="utf-8") == result.text()
    with pytest.raises(BlockChangesError):
        write_changes(result, tmp_path / "changes.csv")
    # the folder is unchanged: diff only reads
    assert {p.name: p.read_bytes() for p in project.iterdir()} == before


def test_the_cli_doc_shows_the_diff(project: Path) -> None:
    doc = (Path(__file__).resolve().parents[1] / "docs" / "CLI.md").read_text(encoding="utf-8")
    assert "harness-design-studio blocks diff [DIR] --since REV" in doc
    blocks_doc = Path(__file__).resolve().parents[1] / "docs" / "BLOCKS_FORMAT.md"
    assert "## Changes since a revision" in blocks_doc.read_text(encoding="utf-8")
