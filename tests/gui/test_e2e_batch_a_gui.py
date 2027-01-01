# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Batch A of the end-to-end test of 6.43.1 (the safety of unsaved harness work): E2E-H-01
(a kept crash copy is not deleted), E2E-H-02 (a crash copy older than the file says so),
E2E-H-03 (a rename in Design > Types keeps unsaved edits), E2E-H-05 (Undo of a carried rename),
E2E-H-06 (the config of a first save), E2E-H-07 (a read-only file gets a copy), E2E-H-10 (pins
with a colon), E2E-H-11 (a failed reload still asks), E2E-H-12 (no step for no change),
E2E-H-13 (the same file by another spelling) and E2E-H-18 (Save As names)."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

import pytest
from PySide6.QtWidgets import QMessageBox

from hds import types_edit
from hds.files import (
    autosave_base_path,
    autosave_paths,
    disk_state,
    read_autosave_base,
    write_autosave,
)
from hds.gui import commands, window_base
from hds.gui.commands import pin_id, split_id
from hds.gui.inspector_fields import set_pin_meta
from hds.gui.main_window import MainWindow
from hds.yaml_writer import HarnessDoc

FIX = Path(__file__).resolve().parents[1] / "fixtures"
EXAMPLES = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples"


@pytest.fixture
def bench(tmp_path: Path) -> Path:
    shutil.copy(FIX / "bench.yml", tmp_path / "bench.yml")
    shutil.copy(FIX / "bench.meta.yaml", tmp_path / "bench.meta.yaml")
    return tmp_path / "bench.yml"


def _copy(path: Path) -> Path:
    return autosave_paths(path, path.with_name(f"{path.stem}.meta.yaml"))[0]


def _crash_copy(bench: Path) -> None:
    """The copy that a Workbench of 6.43 left at a crash (J1 renamed J10, no record)."""
    doc = HarnessDoc.load(bench)
    doc.rename_connector("J1", "J10")
    write_autosave(bench, bench.with_name("bench.meta.yaml"), doc.to_yaml(), doc.to_meta())


def _crash(bench: Path) -> None:
    """The copy that a Workbench of this version left at a crash (J1 renamed J10), with the
    record of the file state it was made from."""
    meta = bench.with_name("bench.meta.yaml")
    doc = HarnessDoc.load(bench)
    doc.rename_connector("J1", "J10")
    write_autosave(bench, meta, doc.to_yaml(), doc.to_meta(), disk_state([bench, meta]))


# ---- E2E-H-01: a copy answered "Not now" stays -------------------------------------------------
@pytest.mark.parametrize("step", ["open", "new", "close", "quit", "autosave", "save"])
def test_a_kept_copy_is_not_deleted_by_the_next_step(
    window: MainWindow, bench: Path, tmp_path: Path, step: str
) -> None:
    _crash_copy(bench)
    window.ask_restore = lambda path, when: "keep"  # type: ignore[method-assign]
    assert window.open_file(bench)
    assert "Kept the autosave copy of bench.yml" in window.statusBar().currentMessage()
    other = tmp_path / "other.yml"
    shutil.copy(FIX / "bench.yml", other)
    window.ask_unsaved = lambda: "discard"  # type: ignore[method-assign]
    if step == "open":
        assert window.open_file(other)
    elif step == "new":
        assert window.new_file()
    elif step == "close":
        assert window.close_harness()
    elif step == "quit":
        assert window.close()
    elif step == "autosave":  # an edit, its copy, then the edit taken back
        window.store.apply("Rename", lambda d: d.rename_connector("J2", "J20"))
        assert window.autosave_now()  # into the settings folder: the kept copy is not its own
        assert "J10" in _copy(bench).read_text() and "J20" not in _copy(bench).read_text()
        assert window.untitled.yml.with_name(window.untitled.yml.name + ".autosave").is_file()
        window.store.undo_stack.undo()
        window.autosave_now()
    elif step == "save":
        window.store.apply("Rename", lambda d: d.rename_connector("J2", "J20"))
        assert window.save()
    assert _copy(bench).is_file() and "J10" in _copy(bench).read_text()


def test_the_kept_copy_is_offered_again_and_can_be_deleted(window: MainWindow, bench: Path) -> None:
    _crash_copy(bench)
    answers = ["keep", "delete"]
    window.ask_restore = lambda path, when: answers.pop(0)  # type: ignore[method-assign]
    assert window.open_file(bench)
    assert window.close_harness()
    assert window.open_file(bench)  # offered again
    assert not answers and not _copy(bench).exists()


def test_an_unreadable_copy_is_kept_too(window: MainWindow, bench: Path, tmp_path: Path) -> None:
    _copy(bench).write_text("connectors: [\n")
    assert window.open_file(bench)
    assert "cannot be read" in window.statusBar().currentMessage()
    window.ask_unsaved = lambda: "discard"  # type: ignore[method-assign]
    assert window.new_file()
    assert _copy(bench).is_file()


def test_a_restored_copy_is_the_copy_of_the_work(window: MainWindow, bench: Path) -> None:
    _crash_copy(bench)
    window.ask_restore = lambda path, when: "restore"  # type: ignore[method-assign]
    assert window.open_file(bench)
    assert window.save()
    assert not _copy(bench).exists() and not autosave_base_path(bench).exists()


# ---- E2E-H-02: a copy older than the file --------------------------------------------------------
def test_a_copy_records_the_file_state_it_was_made_from(window: MainWindow, bench: Path) -> None:
    assert window.open_file(bench)
    window.store.apply("Rename", lambda d: d.rename_connector("J1", "J10"))
    assert window.store.write_autosave()
    import hashlib

    yml = hashlib.sha256(bench.read_bytes()).hexdigest()
    meta = hashlib.sha256(bench.with_name("bench.meta.yaml").read_bytes()).hexdigest()
    assert read_autosave_base(bench) == (yml, meta)
    window.store.undo_stack.undo()
    window.store.write_autosave()  # all saved: the copy and its record go
    assert not _copy(bench).exists() and not autosave_base_path(bench).exists()


def _changed_on_disk(bench: Path) -> None:
    """A colleague's change after the crash: a new title."""
    text = bench.read_text().replace("Bench lead (EXAMPLE)", "Bench lead, rev B")
    bench.write_text(text)


def test_a_copy_older_than_the_file_says_so_and_save_asks(window: MainWindow, bench: Path) -> None:
    _crash(bench)
    _changed_on_disk(bench)
    asked: list[str] = []

    def restore(path: Path, when: str, newer: str = "") -> str:
        asked.append(newer)
        return "restore"

    window.ask_restore = restore  # type: ignore[method-assign]
    assert window.open_file(bench)
    assert asked and asked[0], "the question names the later change"
    assert "older than the file on disk" in window.statusBar().currentMessage()
    overwrite: list[Path] = []

    def refuse(path: Path) -> bool:
        overwrite.append(path)
        return False

    window.ask_overwrite = refuse  # type: ignore[method-assign]
    assert not window.save()
    assert overwrite == [bench] and "rev B" in bench.read_text()
    window.ask_overwrite = lambda path: True  # type: ignore[method-assign]
    assert window.save()
    assert "J10" in bench.read_text()


def test_a_copy_of_the_same_file_state_asks_plainly(window: MainWindow, bench: Path) -> None:
    _crash(bench)
    asked: list[str] = []
    window.ask_restore = lambda path, when: asked.append(when) or "restore"  # type: ignore[method-assign]
    window.ask_overwrite = lambda path: pytest.fail("asked")  # type: ignore[method-assign]
    assert window.open_file(bench)
    assert asked and window.save()


def test_an_old_copy_without_record_compares_the_times(window: MainWindow, bench: Path) -> None:
    """A copy of 6.43 or older has no record: the file written after the copy is newer."""
    _crash_copy(bench)
    copy = _copy(bench)
    os.utime(copy, (1_000_000_000, 1_000_000_000))
    asked: list[str] = []

    def keep(path: Path, when: str, newer: str = "") -> str:
        asked.append(newer)
        return "keep"

    window.ask_restore = keep  # type: ignore[method-assign]
    assert window.open_file(bench)
    assert asked and asked[0]
    os.utime(copy, None)
    os.utime(bench, (1_000_000_000, 1_000_000_000))
    os.utime(bench.with_name("bench.meta.yaml"), (1_000_000_000, 1_000_000_000))
    asked.clear()
    assert window.open_file(bench)
    assert asked == [""]  # it still restores as before


# ---- E2E-H-03: a rename in Design > Types --------------------------------------------------------
def test_a_types_rename_keeps_the_unsaved_edits_and_undo(window: MainWindow, bench: Path) -> None:
    assert window.open_file(bench)
    window.store.apply("Rename", lambda d: d.rename_connector("J2", "J20"))
    meta = bench.with_name("bench.meta.yaml")
    text, n = types_edit.retermination_text(meta.read_text(), "crimp", "crimp_tool")
    assert n == 2
    meta.write_text(text)  # what the Types window writes for the rename
    window.types_written()
    store = window.store
    assert "J20" in store.doc.connectors and not store.is_saved
    assert store.doc.meta.pins["J1"]["1"].termination == "crimp_tool"
    assert "rename is in your unsaved work" in window.statusBar().currentMessage()
    store.undo_stack.undo()  # the person's own edit; the rename stays
    assert "J2" in store.doc.connectors and store.is_saved
    assert store.doc.meta.pins["J1"]["1"].termination == "crimp_tool"
    assert not store.disk_changed()
    store.undo_stack.redo()
    assert window.save()
    assert "crimp_tool" in meta.read_text() and "J20" in bench.read_text()


def test_a_types_rename_keeps_a_value_the_person_changed(window: MainWindow, bench: Path) -> None:
    assert window.open_file(bench)
    window.store.apply("Termination", lambda d: set_pin_meta(d, "J1", "2", "termination", "solder"))
    meta = bench.with_name("bench.meta.yaml")
    meta.write_text(types_edit.retermination_text(meta.read_text(), "crimp", "crimp_tool")[0])
    window.types_written()
    pins = window.store.doc.meta.pins["J1"]
    assert pins["1"].termination == "crimp_tool" and pins["2"].termination == "solder"


def test_a_types_rename_with_a_changed_yml_asks(window: MainWindow, bench: Path) -> None:
    assert window.open_file(bench)
    window.store.apply("Rename", lambda d: d.rename_connector("J2", "J20"))
    _changed_on_disk(bench)
    asked: list[Path] = []
    window.ask_reload = lambda path: asked.append(path) or False  # type: ignore[method-assign]
    window.types_written()
    assert asked == [bench] and "J20" in window.store.doc.connectors


# ---- E2E-H-05: Undo of a carried rename after a save ---------------------------------------------
def test_undo_of_a_carried_rename_carries_it_back(window: MainWindow, tmp_path: Path) -> None:
    folder = tmp_path / "flatsat"
    shutil.copytree(EXAMPLES / "flatsat", folder)
    w204 = folder / "W204.yml"
    w205 = folder / "W205.meta.yaml"
    assert "mates_connector: P2" in w205.read_text()
    window.ask_carry = lambda *a, **k: True  # type: ignore[method-assign]
    assert window.open_file(w204)
    window.store.apply("Rename", lambda d: d.rename_connector("P2", "P2X"))
    assert "P2X" in window.store.doc.connectors
    window.connector_renamed("P2", "P2X")
    assert window.save()
    assert "mates_connector: P2X" in w205.read_text()
    window.store.undo_stack.undo()
    assert window.save()
    assert "mates_connector: P2X" not in w205.read_text()
    assert "mates_connector: P2" in w205.read_text()
    window.store.undo_stack.redo()
    assert window.save()
    assert "mates_connector: P2X" in w205.read_text()


# ---- E2E-H-06: the config of a first save --------------------------------------------------------
def test_a_new_harness_saved_elsewhere_drops_the_config_of_the_project(
    window: MainWindow, tmp_path: Path
) -> None:
    folder = tmp_path / "flatsat"
    shutil.copytree(EXAMPLES / "flatsat", folder)
    assert window.open_file(folder / "W204.yml")
    assert window.config_dir is not None
    assert window.new_file()
    window.add_splice()
    other = tmp_path / "other"
    other.mkdir()
    assert window.save_as(other / "new.yml")
    assert window.config_dir == window.config_next_to(other / "new.yml")
    # the new folder has none: not "the config of the new folder. Config: no config" (V645-E-06)
    assert "has no config folder: the rules now use none" in window.statusBar().currentMessage()


# ---- E2E-H-07: a read-only file gets a copy -----------------------------------------------------
def test_a_read_only_file_gets_a_copy_in_the_settings_folder(
    window: MainWindow, bench: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(commands, "can_write", lambda *_p: False)
    assert window.open_file(bench)
    assert window.store.read_only
    window.store.apply("Rename", lambda d: d.rename_connector("J1", "J10"))
    assert window.autosave_now()
    assert not _copy(bench).exists()
    copy = window.untitled.yml.with_name(window.untitled.yml.name + ".autosave")
    assert copy.is_file() and "J10" in copy.read_text()


# ---- E2E-H-10: pins whose name holds a colon -----------------------------------------------------
def test_a_pin_with_a_colon_can_be_selected_and_deleted(window: MainWindow, tmp_path: Path) -> None:
    path = tmp_path / "c.yml"
    path.write_text(
        "connectors:\n  X1:\n    pins: ['A:1', B]\n    pinlabels: [SIG, OTHER]\n"
        "  X2:\n    pins: [1, 2]\n"
    )
    assert split_id(pin_id("X1", "A:1")) == ("pin", "X1", "A:1")
    assert window.open_file(path)
    window.store.select([pin_id("X1", "A:1")])
    assert window.store.selection == [pin_id("X1", "A:1")]
    window.store.apply("Delete pin", lambda d: d.remove_pin("X1", "A:1"))
    assert "A:1" not in [str(p) for p in window.store.doc.pins("X1")]


# ---- E2E-H-11: a failed reload still asks before a save ------------------------------------------
def test_a_failed_reload_keeps_the_overwrite_question(window: MainWindow, bench: Path) -> None:
    assert window.open_file(bench)
    window.store.apply("Rename", lambda d: d.rename_connector("J1", "J10"))
    bench.write_text("connectors: [\n")  # half written by another program
    window.ask_reload = lambda path: True  # type: ignore[method-assign]
    assert not window.check_disk()
    assert window.error_box is not None and "Cannot reload" in window.error_box.text()
    assert "J10" in window.store.doc.connectors
    assert not window.check_disk()  # asked once, not at every activation
    asked: list[Path] = []
    window.ask_overwrite = lambda path: asked.append(path) or False  # type: ignore[method-assign]
    assert not window.save()
    assert asked == [bench] and bench.read_text() == "connectors: [\n"


def _box_texts(monkeypatch: pytest.MonkeyPatch, button: str = "Not now") -> list[QMessageBox]:
    """The question boxes that open: each is answered with its button `button` (else its
    last)."""
    shown: list[QMessageBox] = []

    def answer(box: QMessageBox) -> int:
        shown.append(box)
        named = [b for b in box.buttons() if b.text().replace("&", "") == button]
        (named or box.buttons())[-1].click()
        return 0

    monkeypatch.setattr(QMessageBox, "exec", answer)
    return shown


def test_a_removed_sidecar_is_worded_as_removed(
    window: MainWindow, bench: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert window.open_file(bench)
    bench.with_name("bench.meta.yaml").unlink()
    shown = _box_texts(monkeypatch)
    window.ask_reload(bench)
    assert "bench.meta.yaml was removed from the disk" in shown[0].text()


def test_the_question_of_an_older_copy_names_the_change_and_defaults_to_not_now(
    window: MainWindow, bench: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shown = _box_texts(monkeypatch)
    assert window.ask_restore(bench, "2027-01-01 10:00", "2027-01-01 11:00") == "keep"
    text = shown[0].text()
    assert "changed on disk after this copy was made" in text and "11:00" in text
    default = shown[0].defaultButton()
    assert default is not None and default.text() == "Not now"
    assert window.ask_restore(bench, "2027-01-01 10:00") == "keep"
    assert "changed on disk" not in shown[1].text()


# ---- E2E-H-12: no step for a value entered again -------------------------------------------------
def test_an_unchanged_value_makes_no_undo_step(window: MainWindow, bench: Path) -> None:
    assert window.open_file(bench)
    title = window.store.doc.data["metadata"]["title"]

    def same(doc: HarnessDoc) -> None:
        doc.data["metadata"]["title"] = title

    assert window.store.apply("Title", same) is None  # the edit's own result
    assert window.store.undo_stack.count() == 0 and window.store.is_saved
    assert "*" not in window.store.title()


# ---- E2E-H-13: the same file by another spelling -------------------------------------------------
def test_the_same_file_by_another_spelling_is_not_locked_out(
    window: MainWindow, bench: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(window_base, "LOCK_FILES", True)
    assert window.open_file(bench)
    window.ask_locked = lambda *a: pytest.fail("asked")  # type: ignore[method-assign]
    other = bench.parent / ".." / bench.parent.name / bench.name
    assert window.open_file(other)
    link = bench.with_name("link.yml")
    try:
        link.symlink_to(bench)
    except OSError:  # Windows without the right to make links
        return
    assert window.open_file(link)


# ---- E2E-H-18: names that Windows cannot hold ----------------------------------------------------
# On Windows, pathlib reads "a:" of "a:b.yml" as a drive, so that path has the name b.yml (and no
# Windows file dialog gives such a name); tests/test_e2e_batch_a.py checks the name itself there
COLON = pytest.param(
    "a:b.yml", marks=pytest.mark.skipif(sys.platform == "win32", reason="a: is a drive")
)


@pytest.mark.parametrize("name", [COLON, "trailing.yml.", "space.yml ", 'q"x.yml', "a|b"])
def test_save_as_refuses_names_windows_cannot_hold(
    window: MainWindow, tmp_path: Path, name: str
) -> None:
    window.add_splice()
    assert not window.save_as(tmp_path / name)
    assert not list(tmp_path.glob("*.yml*"))
    assert window.error_box is not None and "Windows" in window.error_box.text()
