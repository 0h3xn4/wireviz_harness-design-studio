# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""File safety: atomic saves with one backup, lock files, the check of the sidecar keys, and
the file, line and column of every error in a damaged file."""

from __future__ import annotations

import errno
import os
import shutil
from pathlib import Path

import pytest

from hds import files
from hds.adapter import HarnessError, load_harness
from hds.cli import main
from hds.config import ConfigError, load_config
from hds.files import (
    FileLock,
    atomic_write,
    autosave_paths,
    backup_path,
    disk_message,
    disk_state,
    lock_path,
    read_lock,
    remove_autosave,
    write_autosave,
)
from hds.meta import Meta, MetaError, Point, load_meta
from hds.yaml_writer import DocError, HarnessDoc, leading_comments

FIX = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture
def bench(tmp_path: Path) -> Path:
    shutil.copy(FIX / "bench.yml", tmp_path / "bench.yml")
    shutil.copy(FIX / "bench.meta.yaml", tmp_path / "bench.meta.yaml")
    return tmp_path / "bench.yml"


def _leftovers(folder: Path) -> list[str]:
    return sorted(p.name for p in folder.iterdir() if p.name.endswith(".tmp"))


# ---- ATOMIC-01: temporary file, one replace, one backup ----------------------------------------
def test_atomic_write_keeps_one_backup(tmp_path: Path) -> None:
    f = tmp_path / "h.yml"
    assert atomic_write(f, "one\n")
    assert f.read_text() == "one\n" and not backup_path(f).exists()
    assert atomic_write(f, "two\n")
    assert backup_path(f).read_text() == "one\n"
    assert atomic_write(f, "three\n")
    assert backup_path(f).read_text() == "two\n"  # one backup: the file before the last save
    assert not atomic_write(f, "three\n")  # the same text: nothing is written
    assert backup_path(f).read_text() == "two\n"
    assert _leftovers(tmp_path) == []


def test_a_failed_replace_leaves_the_old_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    f = tmp_path / "h.yml"
    f.write_text("old\n")

    def full(*_a: object) -> None:
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(os, "replace", full)
    with pytest.raises(OSError):
        atomic_write(f, "new\n")
    assert f.read_text() == "old\n"
    assert _leftovers(tmp_path) == []


def test_save_writes_backups_and_keeps_the_mode(bench: Path) -> None:
    doc = HarnessDoc.load(bench)
    os.chmod(bench, 0o640)
    before_yml = bench.read_text()
    before_meta = bench.with_name("bench.meta.yaml").read_text()
    doc.set_wire("W1", 1, label="W1-EXAMPLE")
    doc.set_connector("J1", subtype="male")  # a change of the .yml too
    doc.save(bench)
    assert backup_path(bench).read_text() == before_yml
    assert backup_path(bench.with_name("bench.meta.yaml")).read_text() == before_meta
    if os.name == "posix":
        assert bench.stat().st_mode & 0o777 == 0o640
    assert _leftovers(bench.parent) == []


def test_an_empty_sidecar_goes_to_the_backup(bench: Path) -> None:
    doc = HarnessDoc.load(bench)
    sidecar = bench.with_name("bench.meta.yaml")
    text = sidecar.read_text()
    doc.meta = Meta()
    assert doc.save(bench)[1] is None
    assert not sidecar.exists() and backup_path(sidecar).read_text() == text


def test_a_disk_error_on_save_is_plain_words(bench: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    doc = HarnessDoc.load(bench)
    doc.set_wire("W1", 1, label="W1-EXAMPLE")
    doc.set_connector("J1", subtype="male")
    before = bench.read_bytes()

    def refuse(*_a: object, **_k: object) -> Path:
        raise PermissionError(errno.EACCES, "Permission denied")

    monkeypatch.setattr(files, "_temporary", refuse)
    with pytest.raises(DocError, match="You have no permission to write bench.yml"):
        doc.save(bench)
    assert bench.read_bytes() == before


@pytest.mark.parametrize(
    "exc, words",
    [
        (PermissionError(errno.EACCES, "x"), "no permission to write"),
        (FileNotFoundError(errno.ENOENT, "x"), "folder of h.yml does not exist"),
        (IsADirectoryError(errno.EISDIR, "x"), "is a folder"),
        (OSError(errno.ENOSPC, "x"), "The disk is full"),
        (OSError(errno.EROFS, "x"), "read-only"),
        (OSError(errno.EIO, "Input/output error"), "cannot write h.yml: Input/output error"),
    ],
)
def test_disk_messages(exc: OSError, words: str) -> None:
    assert words in disk_message(exc, Path("/x/h.yml"))
    assert "[Errno" not in disk_message(exc, Path("/x/h.yml"))


def test_disk_state_sees_a_change(tmp_path: Path) -> None:
    f = tmp_path / "h.yml"
    f.write_text("a\n")
    first = disk_state([f, tmp_path / "none"])
    assert first[1] is None and disk_state([f, tmp_path / "none"]) == first
    f.write_text("b\n")
    assert disk_state([f, tmp_path / "none"]) != first


# ---- LOCK-01 (the lock file; the Workbench part is in tests/gui) --------------------------------
def test_lock_file(tmp_path: Path) -> None:
    f = tmp_path / "h.yml"
    a, b = FileLock(f), FileLock(f)
    assert a.holder() is None and a.acquire()
    assert lock_path(f).name == ".h.yml.lock"
    held = b.holder()
    assert held is not None and held.pid == os.getpid() and "process" in held.describe()
    b.release()  # not the lock of b: it stays
    assert lock_path(f).exists()
    a.release()
    assert not lock_path(f).exists() and b.holder() is None


def test_a_stale_lock_is_free(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    f = tmp_path / "h.yml"
    FileLock(f).acquire()
    monkeypatch.setattr(files, "_alive", lambda pid: False)
    assert FileLock(f).holder() is None  # the process ended without removing its lock
    lock_path(f).write_text("not a lock\n")
    assert read_lock(f) is None and FileLock(f).holder() is None


def test_a_lock_of_another_computer_is_held(tmp_path: Path) -> None:
    f = tmp_path / "h.yml"
    lock_path(f).write_text("pid=1\nhost=EXAMPLE-OTHER-HOST\nsince=2026-01-01 08:00 UTC\ntoken=x\n")
    info = FileLock(f).holder()
    assert info is not None and info.host == "EXAMPLE-OTHER-HOST"


def test_a_folder_without_write_access_gets_no_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_a: object, **_k: object) -> int:
        raise PermissionError(errno.EACCES, "x")

    monkeypatch.setattr(files.os, "open", refuse)
    assert not FileLock(tmp_path / "h.yml").acquire()


def test_the_alive_check() -> None:
    assert files._alive(os.getpid())
    assert not files._alive(0)


# ---- JOURNAL-01 (the copies; the Workbench part is in tests/gui) -------------------------------
def test_autosave_copies(tmp_path: Path) -> None:
    yml, meta = tmp_path / "h.yml", tmp_path / "h.meta.yaml"
    a_yml, a_meta = autosave_paths(yml, meta)
    assert (a_yml.name, a_meta.name) == ("h.yml.autosave", "h.meta.yaml.autosave")
    write_autosave(yml, meta, "connectors: {}\n", "layout: {}\n")
    assert a_yml.is_file() and a_meta.is_file()
    write_autosave(yml, meta, "connectors: {}\n", None)
    assert a_yml.is_file() and not a_meta.exists()
    remove_autosave(yml, meta)
    assert not a_yml.exists()
    assert not backup_path(a_yml).exists()  # a copy has no backup of its own


# ---- INTEGRITY-01: every sidecar key names an object of the .yml --------------------------------
@pytest.mark.parametrize(
    "sidecar, key, where",
    [
        ("connectors:\n  J9: {part_id: P-EXAMPLE}\n", "connectors.J9", "line 2, column 3"),
        ("pins:\n  J1:\n    '7': {direction: in}\n", "pins.J1.7", "line 3, column 5"),
        ("pins:\n  J9:\n    '1': {direction: in}\n", "pins.J9", "line 2, column 3"),
        ("wires:\n  W9:\n    '1': {label: X}\n", "wires.W9", "line 2, column 3"),
        ("wires:\n  W1:\n    '2': {label: X}\n", "wires.W1.2", "line 3, column 5"),
        ("layout:\n  J1: {x: 0, y: 0}\n  J9: {x: 1, y: 0}\n", "layout.J9", "line 3, column 3"),
    ],
)
def test_a_dangling_sidecar_key_is_an_error(
    bench: Path, sidecar: str, key: str, where: str
) -> None:
    bench.with_name("bench.meta.yaml").write_text(sidecar)
    for load in (load_harness, HarnessDoc.load):
        with pytest.raises(MetaError) as err:
            load(bench)
        text = str(err.value)
        assert text.startswith(f"bench.meta.yaml, {where}: {key}: ")
        assert "bench.yml" in text and "Remove the key" in text


def test_the_sidecar_keys_of_the_bench_are_whole(bench: Path) -> None:
    view = load_harness(bench)
    assert not view.meta.dangling(
        {c.id: set(c.pins) for c in view.connectors()},
        {c.id: {str(n) for n in range(1, c.wirecount + 1)} for c in view.cables()},
    )


def test_a_shield_and_an_unused_connector_are_objects(tmp_path: Path) -> None:
    (tmp_path / "s.yml").write_text(
        "connectors:\n  X1: {pincount: 2}\n  X2: {pincount: 2}\n  X3: {pincount: 1}\n"
        "cables:\n  C1: {wirecount: 1, shield: true}\n"
        "connections:\n  - [X1: [1], C1: [1], X2: [1]]\n  - [X1: [2], C1: [s]]\n"
    )
    (tmp_path / "s.meta.yaml").write_text(
        "wires:\n  C1:\n    s: {label: SH}\nlayout:\n  X3: {x: 0, y: 0}\n"
    )
    load_harness(tmp_path / "s.yml")
    doc = HarnessDoc.load(tmp_path / "s.yml")
    assert "X3" in doc.connectors  # no wire yet, but kept
    doc.check()


def test_save_refuses_a_dangling_key(tmp_path: Path) -> None:
    doc = HarnessDoc()
    doc.add_connector("J1", "2")
    doc.meta.layout["J7"] = Point(0, 0)
    with pytest.raises(MetaError, match="layout.J7: there is no connector J7"):
        doc.save(tmp_path / "h.yml")
    assert not (tmp_path / "h.yml").exists()


def test_more_dangling_keys_are_counted() -> None:
    m = Meta.from_dict({"layout": {"A": {"x": 0, "y": 0}, "B": {"x": 0, "y": 0}}})
    assert [k for k, _ in m.dangling({}, {})] == ["layout.A", "layout.B"]
    with pytest.raises(MetaError, match="1 more key also names nothing"):
        HarnessDoc(meta=m).check()


@pytest.mark.parametrize("name", ["bench.yml", "bench.meta.yaml"])
def test_a_key_written_twice_is_an_error(bench: Path, name: str) -> None:
    f = bench.with_name(name)
    lines = f.read_text().splitlines()
    first = next(i for i, line in enumerate(lines) if line.startswith("  J1:"))
    end = next(i for i in range(first + 1, len(lines)) if not lines[i].startswith("    "))
    f.write_text("\n".join(lines[:end] + lines[first:end] + lines[end:]) + "\n")
    with pytest.raises((HarnessError, MetaError)) as err:
        load_harness(bench)
    assert str(err.value) == (
        f"{name}, line {end + 1}, column 3: not valid YAML: the key J1 is written twice "
        f"(first on line {first + 1})"
    )


def test_render_refuses_a_key_written_twice(
    bench: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`render` gives WireViz the file itself; it reads it strictly first, as the others do."""
    lines = bench.read_text().splitlines()
    first = next(i for i, line in enumerate(lines) if line.startswith("  J1:"))
    bench.write_text("\n".join(lines[: first + 1] + lines[first:]) + "\n")
    assert main(["render", str(bench), "-o", str(bench.parent / "out")]) == 1
    err = capsys.readouterr().err
    assert f"line {first + 2}, column 3: not valid YAML: the key J1 is written twice" in err
    assert not (bench.parent / "out").exists()


def test_a_save_keeps_the_comments_at_the_top(bench: Path) -> None:
    """The comment lines at the top of the .yml and of the sidecar stay after a save (an undo
    copy keeps them too); the rest of the file is written in the normal form."""
    head_yml = "# EXAMPLE: a fictitious harness.\n#\n# second line\n"
    head_meta = "# EXAMPLE data only.\n"
    bench.write_text(head_yml + "\n" + bench.read_text())
    mp = bench.with_name("bench.meta.yaml")
    mp.write_text(head_meta + "connectors:\n  J1: {mates_device: Unit (EXAMPLE)}\n")
    doc = HarnessDoc.load(bench).copy()
    doc.set_connector("J1", subtype="male")  # a change: the file is written (CHK-B10)
    doc.set_connector_notes("J1", "EXAMPLE note")
    doc.save(bench)
    text = bench.read_text()
    assert text.startswith(head_yml) and not text[len(head_yml) :].startswith(("#", "\n"))
    assert mp.read_text().startswith(head_meta + "connectors:")
    assert HarnessDoc.load(bench).to_yaml() == bench.read_text()
    assert leading_comments("a: 1\n# not at the top\n") == ""


def test_cli_reports_a_dangling_key(bench: Path, capsys: pytest.CaptureFixture[str]) -> None:
    bench.with_name("bench.meta.yaml").write_text("pins:\n  J1:\n    '7': {direction: in}\n")
    assert main(["drc", str(bench)]) == 1
    err = capsys.readouterr().err
    assert "bench.meta.yaml, line 3, column 5: pins.J1.7: connector J1 has no pin 7" in err
    assert "Traceback" not in err


# ---- LOC-01: file, line and column; no value of the file in the message ------------------------
SECRET = "SECRET-VALUE-EXAMPLE"


@pytest.mark.parametrize(
    "sidecar, where, key",
    [
        (f"connectors:\n  J1: {{depth_mm: {SECRET}}}\n", "line 2, column 18", "connectors.J1"),
        (f"pins:\n  J1:\n    '1':\n      direction: {SECRET}\n", "line 4, column 18", "pins.J1"),
        (f"wires:\n  W1:\n    '1': {{strip_a_mm: [{SECRET}]}}\n", "line 3, column 23", "wires"),
        (f"pins:\n  J1:\n    '1': {{max_current: {SECRET}}}\n", "line 3, column 11", "pins.J1"),
        (f"layout:\n  J1: {{x: 0, y: {SECRET}}}\n", "line 2, column 17", "layout.J1.y"),
        (f"waivers:\n  - {{rule_id: r, target: J1, reason: ''}}\n  - {SECRET}\n", "line 2", "w"),
        (f"colour: {SECRET}\n", "line 1, column 1", "colour"),
    ],
)
def test_a_sidecar_schema_error_gives_line_and_column(
    tmp_path: Path, sidecar: str, where: str, key: str
) -> None:
    f = tmp_path / "h.meta.yaml"
    f.write_text(sidecar)
    with pytest.raises(MetaError) as err:
        load_meta(f)
    text = str(err.value)
    assert text.startswith(f"h.meta.yaml, {where}"), text
    assert f": {key}" in text
    assert SECRET not in text


@pytest.mark.parametrize(
    "text, where",
    [
        ("connectors:\n  J1: [\n", "line 3, column 1"),
        ("connectors:\n\tJ1: {}\n", "line 2, column 1"),
        ("connectors:\n  J1: {pins: [1]}\n  J2: \x00\n", "line 3, column 7"),
    ],
)
def test_a_syntax_error_gives_line_and_column(tmp_path: Path, text: str, where: str) -> None:
    f = tmp_path / "h.yml"
    f.write_text(text)
    with pytest.raises(HarnessError, match=f"^h.yml, {where}: not valid YAML"):
        load_harness(f)
    with pytest.raises(DocError, match=f"^h.yml, {where}: not valid YAML"):
        HarnessDoc.load(f)


def test_a_file_that_is_not_utf8_gives_line_and_column(tmp_path: Path) -> None:
    f = tmp_path / "h.yml"
    f.write_bytes(b"connectors:\n  J\xe91: {pins: [1]}\n")
    with pytest.raises(HarnessError, match=r"^h.yml, line 2, column 4: the file is not UTF-8"):
        load_harness(f)
    m = tmp_path / "h.meta.yaml"
    m.write_bytes(b"\xff\n")
    with pytest.raises(MetaError, match=r"^h.meta.yaml, line 1, column 1: the file is not UTF-8"):
        load_meta(m)


def test_a_wireviz_error_gives_the_line_of_the_object(tmp_path: Path) -> None:
    f = tmp_path / "h.yml"
    f.write_text(
        "connectors:\n  X1: {pincount: 2}\n  X2: {pincount: 2}\n"
        "cables:\n  W1: {wirecount: 1}\n"
        "connections:\n  - [X1: [1], W1: [1], X2: [9]]\n"
    )
    with pytest.raises(HarnessError, match=r"^h.yml, line 3, column 3: X2:9 not found"):
        load_harness(f)
    with pytest.raises(HarnessError, match=r"^h.yml, line 3, column 3: X2:9 not found"):
        HarnessDoc.load(f)


def test_a_config_json_error_gives_line_and_column(tmp_path: Path) -> None:
    (tmp_path / "emc.json").write_text('{\n  "placeholder": true,\n  "x": \n}\n')
    with pytest.raises(ConfigError, match=r"^emc.json, line 4, column 1: not valid JSON"):
        load_config(tmp_path)
