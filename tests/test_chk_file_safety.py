# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R161 check pass, batch G4 (file safety), on copies of the examples.

- CHK-B01: a write-protected file (chmod 444, the read-only attribute of Windows) is never
  replaced; Linux let `os.replace` through a writable folder do it without a word.
- CHK-B02: `blocks rename` and `blocks import-list --carry-renames` write the diagram and the
  sidecars as one step: all of them or, after a failure, none, and the output says which.
- CHK-B04: a write of `system.blocks.yaml` keeps the comment lines at its top.
- CHK-B09: `export` into a folder that takes no file names the folder or the output, never a
  hidden temporary file, and does not call it a fault of WireViz.
- CHK-B10: a save of a sidecar whose data did not change (only its layout) writes nothing.

The mode bits are tested as well as `os.access`, so these tests hold as root too."""

from __future__ import annotations

import errno
import os
import shutil
import stat
from pathlib import Path

import pytest

from hds import files
from hds.blocks import FILE_NAME, blocks_text, load_blocks, save_blocks
from hds.cli import main
from hds.files import (
    PairError,
    WriteProtectedError,
    atomic_write,
    backup_path,
    can_write,
    disk_message,
    output_message,
    write_files,
    write_pair,
    write_protected,
)
from hds.yaml_writer import HarnessDoc, same_data_text

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
FIX = ROOT / "tests" / "fixtures"


def _protect(path: Path) -> None:
    os.chmod(path, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)  # 444


def _free(path: Path) -> None:
    os.chmod(path, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH)


@pytest.fixture
def fs(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    return folder


# ---- CHK-B01 -------------------------------------------------------------------------------------
def test_a_write_protected_file_is_not_replaced(tmp_path: Path) -> None:
    f = tmp_path / "h.yml"
    f.write_text("one\n")
    _protect(f)
    assert write_protected(f) and not can_write(f)
    with pytest.raises(WriteProtectedError) as info:
        atomic_write(f, "two\n")
    assert f.read_text() == "one\n" and not backup_path(f).exists()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["h.yml"]  # no temporary file left
    words = disk_message(info.value, f)
    assert words.startswith("h.yml is write-protected, so it was not changed.")
    assert str(info.value) == words  # the command line prints the same words
    assert not atomic_write(f, "one\n")  # the same text: nothing to write, no error
    _free(f)
    assert atomic_write(f, "two\n") and f.read_text() == "two\n"


def test_a_write_protected_sidecar_stops_the_pair(tmp_path: Path) -> None:
    yml, meta = tmp_path / "h.yml", tmp_path / "h.meta.yaml"
    yml.write_text("a: 1\n")
    meta.write_text("b: 1\n")
    _protect(meta)
    with pytest.raises(PairError) as info:
        write_pair(yml, "a: 2\n", meta, "b: 2\n")
    assert info.value.restored is None and info.value.path == meta
    assert yml.read_text() == "a: 1\n" and meta.read_text() == "b: 1\n"
    assert "h.meta.yaml is write-protected" in disk_message(info.value, meta)


def test_a_missing_file_is_not_write_protected(tmp_path: Path) -> None:
    assert not write_protected(tmp_path / "none.yml") and not write_protected(tmp_path)


def test_library_update_refuses_a_write_protected_harness(
    fs: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    w101 = fs / "W101.yml"
    meta = fs / "W101.meta.yaml"
    doc = HarnessDoc.load(w101)
    doc.set_connector("OBC_J1", subtype="EXAMPLE changed here")
    doc.save(w101)  # the connector differs from the library now
    before = (w101.read_bytes(), meta.read_bytes())
    _protect(w101)
    code = main(
        ["library", "update", str(w101), "OBC_J1", "--force", "--config", str(fs / "config")]
    )
    err = capsys.readouterr().err
    assert code == 1 and "W101.yml is write-protected" in err
    assert (w101.read_bytes(), meta.read_bytes()) == before


# ---- CHK-B02 -------------------------------------------------------------------------------------
def test_write_files_is_all_or_nothing(tmp_path: Path) -> None:
    a, b, c = (tmp_path / n for n in ("a.yaml", "b.yaml", "c.yaml"))
    for f in (a, b, c):
        f.write_text(f"{f.stem}: 1\n")
    _protect(c)
    with pytest.raises(PairError) as info:
        write_files({a: "a: 2\n", b: "b: 2\n", c: "c: 2\n"})
    assert info.value.path == c and info.value.restored is None
    assert [f.read_text() for f in (a, b, c)] == ["a: 1\n", "b: 1\n", "c: 1\n"]
    assert files.files_message(info.value).endswith("Nothing was changed.")
    _free(c)
    assert write_files({a: "a: 2\n", b: "b: 1\n", c: "c: 2\n"}) == [a, c]  # b holds it already


def test_a_failed_replace_puts_the_files_before_back(tmp_path: Path) -> None:
    a, b = tmp_path / "a.yaml", tmp_path / "b.yaml"
    a.write_text("a: 1\n")
    b.write_text("b: 1\n")
    backup_path(b).mkdir()  # the .bak of b cannot be written: its replace fails
    with pytest.raises(PairError) as info:
        write_files({a: "a: 2\n", b: "b: 2\n"})
    assert info.value.path == b and info.value.restored is True
    assert a.read_text() == "a: 1\n" and b.read_text() == "b: 1\n"


def test_blocks_rename_refuses_and_changes_nothing(
    fs: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    names = [FILE_NAME, *(p.name for p in fs.glob("*.meta.yaml"))]
    before = {n: (fs / n).read_bytes() for n in names}
    _protect(fs / "W206.meta.yaml")  # one of the sidecars that name OBC
    code = main(["blocks", "rename", "OBC", "OBC-A", str(fs)])
    out, err = capsys.readouterr()
    assert code == 1
    assert "W206.meta.yaml is write-protected" in err and "Nothing was changed." in err
    assert "wrote" not in out  # the plan lines are listed; nothing says it was written
    assert {n: (fs / n).read_bytes() for n in names} == before
    _free(fs / "W206.meta.yaml")
    assert main(["blocks", "rename", "OBC", "OBC-A", str(fs)]) == 0
    out = capsys.readouterr().out
    assert f"wrote {fs / FILE_NAME}" in out and f"wrote {fs / 'W206.meta.yaml'}" in out
    assert load_blocks(fs / FILE_NAME).block("OBC-A") is not None
    assert "OBC-A" in (fs / "W206.meta.yaml").read_text()


# ---- CHK-B04 -------------------------------------------------------------------------------------
def test_a_write_of_the_diagram_keeps_the_comments_at_its_top(fs: Path) -> None:
    path = fs / FILE_NAME
    head = "".join(line + "\n" for line in path.read_text().splitlines()[:4])
    assert head.startswith("# EXAMPLE") and head.count("#") >= 4
    diagram = load_blocks(path)
    after = diagram.rename("OBC", "OBC-A")
    assert save_blocks(path, after)
    text = path.read_text()
    assert text.startswith(head) and load_blocks(path).block("OBC-A") is not None
    assert blocks_text(after, path) == text  # the next write keeps them again
    assert main(["blocks", "rename", "OBC-A", "OBC", str(fs)]) == 0
    assert path.read_text().startswith(head)


# ---- CHK-B09 -------------------------------------------------------------------------------------
def test_an_output_error_names_the_folder_or_the_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp = PermissionError(errno.EACCES, "Permission denied", ".W101.ods.106f8ea5.tmp")
    words = output_message(tmp, tmp_path)
    assert words.startswith("You have no permission to write W101.ods.")  # not the temp file
    monkeypatch.setattr(files.os, "access", lambda *a, **k: False)  # the folder takes no file
    words = output_message(tmp, tmp_path)
    assert words.startswith(f"You have no permission to write in the folder {tmp_path}.")
    assert "Errno" not in words and ".tmp" not in words
    assert output_message(OSError("disk full"), tmp_path) == "disk full"  # names no file


@pytest.mark.skipif(shutil.which("dot") is None, reason="needs Graphviz dot")
def test_export_into_a_closed_folder_says_so(
    fs: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hds import export as ex

    out = tmp_path / "out"
    out.mkdir()

    def refuse(path: Path, data: bytes) -> Path:
        tmp = path.with_name(f".{path.name}.deadbeef.tmp")
        raise PermissionError(errno.EACCES, "Permission denied", str(tmp))

    monkeypatch.setattr(files, "_temporary", refuse)
    monkeypatch.setattr(files.os, "access", lambda *a, **k: False)
    result = ex.export_harness(fs / "W101.yml", out)
    assert result.failed
    assert all("You have no permission to write in the folder" in f for f in result.failed)
    assert not any(".tmp" in f or "WireViz cannot render" in f for f in result.failed)


# ---- CHK-B10 -------------------------------------------------------------------------------------
def test_a_save_without_a_data_change_keeps_the_sidecar(fs: Path) -> None:
    w002 = fs / "W002.yml"
    shutil.copy(FIX / "bench.yml", w002)
    meta = fs / "W002.meta.yaml"
    shutil.copy(FIX / "bench.meta.yaml", meta)  # flow style, as written by hand
    before = meta.read_bytes()
    doc = HarnessDoc.load(w002)
    doc.set_connector("J1", subtype="male")  # a change of the .yml only
    doc.save(w002)
    assert meta.read_bytes() == before and not backup_path(meta).exists()
    assert backup_path(w002).exists()  # the .yml changed and was written
    doc.set_wire("W1", 1, label="W1-EXAMPLE")  # now the sidecar data changes
    doc.save(w002)
    assert meta.read_bytes() != before and backup_path(meta).read_bytes() == before


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("k: 1\n", "k: true\n"),  # Python finds 1 == True
        ("k: 1\n", "k: 1.0\n"),  # and 1 == 1.0
        ("k: 0\n", "k: false\n"),
        ("k: [0, 1]\n", "k: [0.0, 1]\n"),  # also inside a list
        ("a: 1\nb: 2\n", "b: 2\na: 1\n"),  # the same keys in another order
        ("x:\n  a: 1\n  b: 2\n", "x: {b: 2, a: 1}\n"),  # also in another layout
        ("{1: a}\n", "{true: a}\n"),  # a key of another type
    ],
)
def test_a_save_of_another_type_or_key_order_writes_the_file(
    tmp_path: Path, old: str, new: str
) -> None:
    """WA-03: the compare that keeps a file whose data did not change (CHK-B10) found these equal,
    so the save kept the old file and the edit was lost. The order of the keys is data too: the
    connectors are drawn in the order of the file."""
    path = tmp_path / "W001.yml"
    path.write_text(old, encoding="utf-8")
    assert same_data_text(path, new) == new


def test_the_same_data_in_another_layout_keeps_the_file(tmp_path: Path) -> None:
    """WA-03 keeps CHK-B10: flow or block style and quotes are layout, not data."""
    path = tmp_path / "W001.yml"
    old = "x: {a: 1, b: [true, 1.5, '2']}\n"
    path.write_text(old, encoding="utf-8")
    assert same_data_text(path, 'x:\n  a: 1\n  b:\n  - true\n  - 1.5\n  - "2"\n') == old


def test_a_sidecar_keeps_its_file_for_key_order_and_number_form(tmp_path: Path) -> None:
    """WA-03: the writer of a sidecar sorts its keys and writes `1.0` as `1`, so those are no edit
    there and a sidecar written by hand stays (CHK-B10); `true` for `1` is written."""
    path = tmp_path / "W001.meta.yaml"
    old = "pins:\n  J1: {'2': {current_a: 1.0}, '1': {current_a: 1}}\n"
    path.write_text(old, encoding="utf-8")
    same = "pins:\n  J1:\n    '1':\n      current_a: 1\n    '2':\n      current_a: 1\n"
    assert same_data_text(path, same, exact=False) == old
    other = same.replace("current_a: 1\n", "current_a: true\n", 1)
    assert same_data_text(path, other, exact=False) == other


def test_a_save_of_connectors_in_another_order_writes_the_harness(fs: Path) -> None:
    """WA-03: the connectors of a harness in another order are another drawing; a save wrote
    nothing and the new order was lost."""
    w002 = fs / "W002.yml"
    shutil.copy(FIX / "bench.yml", w002)
    doc = HarnessDoc.load(w002)
    connectors = doc.data["connectors"]
    connectors["J1"] = connectors.pop("J1")  # J1 last
    doc.save(w002)
    assert list(HarnessDoc.load(w002).data["connectors"]) == ["J2", "S1", "J1"]


def test_a_file_with_windows_line_ends_is_not_rewritten_for_them(tmp_path: Path) -> None:
    """CHK-B10 on Windows: a file that holds the text with `\\r\\n` line ends (written there, or
    checked out by Git there) is not rewritten only for its line ends."""
    a, b = tmp_path / "a.yml", tmp_path / "a.meta.yaml"
    a.write_bytes(b"x: 1\r\ny: 2\r\n")
    b.write_bytes(b"z: 3\r\n")
    assert not atomic_write(a, "x: 1\ny: 2\n")
    assert not files.write_pair(a, "x: 1\ny: 2\n", b, "z: 3\n")
    assert write_files({a: "x: 1\ny: 2\n", b: "z: 4\n"}) == [b]
    assert a.read_bytes() == b"x: 1\r\ny: 2\r\n" and not backup_path(a).exists()
    assert atomic_write(a, "x: 2\n") and a.read_bytes() == b"x: 2\n"
