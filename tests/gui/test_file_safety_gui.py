# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""File safety in the Workbench: the lock of an open file, a change on disk, the autosave copy
that the window offers when the file is opened, and random edit, undo, save and reload
sequences on the store."""

from __future__ import annotations

import random
import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication

from hds.files import LockInfo, autosave_paths, lock_path, write_autosave
from hds.gui import main_window
from hds.gui.commands import DocStore
from hds.gui.main_window import MainWindow
from hds.meta import PinMeta, Point
from hds.yaml_writer import DocError, HarnessDoc

FIX = Path(__file__).resolve().parents[1] / "fixtures"


@pytest.fixture
def bench(tmp_path: Path) -> Path:
    shutil.copy(FIX / "bench.yml", tmp_path / "bench.yml")
    shutil.copy(FIX / "bench.meta.yaml", tmp_path / "bench.meta.yaml")
    return tmp_path / "bench.yml"


@pytest.fixture
def locks(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(main_window, "LOCK_FILES", True)


@pytest.fixture
def second(qtbot: object) -> Iterator[MainWindow]:
    """A second Workbench window (as of a second program)."""
    win = MainWindow()
    yield win
    win.ask_unsaved = lambda: "discard"  # type: ignore[method-assign]
    win.close()
    win.deleteLater()
    QApplication.processEvents()


def _autosave(path: Path) -> Path:
    return autosave_paths(path, path.with_name(f"{path.stem}.meta.yaml"))[0]


def _crash_copy(bench: Path) -> None:
    """The autosave copy that a Workbench leaves when it ends without a save (J1 is J10)."""
    doc = HarnessDoc.load(bench)
    doc.rename_connector("J1", "J10")
    write_autosave(bench, bench.with_name("bench.meta.yaml"), doc.to_yaml(), doc.to_meta())


def _rename_j1(window: MainWindow) -> None:
    window.store.apply("Rename", lambda d: d.rename_connector("J1", "J10"))
    assert "J10" in window.store.doc.connectors


# ---- LOCK-01: a second open ------------------------------------------------------------------
def test_a_second_open_asks_first(
    window: MainWindow, second: MainWindow, bench: Path, locks: None
) -> None:
    assert window.open_file(bench)
    assert lock_path(bench).is_file()
    asked: list[LockInfo] = []

    def refuse(path: Path, holder: LockInfo) -> bool:
        asked.append(holder)
        return False

    second.ask_locked = refuse  # type: ignore[method-assign]
    assert not second.open_file(bench)
    assert second.store.path is None and len(asked) == 1
    assert "open in another Workbench" in second.statusBar().currentMessage()
    second.ask_locked = lambda path, holder: True  # type: ignore[method-assign]
    assert second.open_file(bench)  # "Open anyway" takes the lock over
    assert second.lock is not None and second.lock.holder() is None
    assert window.lock is not None and window.lock.holder() is not None


def test_the_lock_goes_with_the_file(window: MainWindow, bench: Path, locks: None) -> None:
    assert window.open_file(bench)
    _rename_j1(window)
    other = bench.with_name("other.yml")
    assert window.save_as(other)
    assert lock_path(other).is_file() and not lock_path(bench).exists()
    window.new_file()
    assert not lock_path(other).exists()
    assert window.open_file(other)
    window.close()
    assert not lock_path(other).exists()


def test_a_stale_lock_asks_nothing(
    window: MainWindow, bench: Path, locks: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    # the lock of a process of this computer that does not run any more
    lock_path(bench).write_text("pid=999999999\nhost=EXAMPLE-HOST\nsince=x\ntoken=old\n")
    monkeypatch.setattr("hds.files._host", lambda: "EXAMPLE-HOST")
    window.ask_locked = lambda *a: pytest.fail("asked")  # type: ignore[method-assign]
    assert window.open_file(bench)
    assert window.lock is not None and window.lock.holder() is None


# ---- LOCK-01: a change on disk --------------------------------------------------------------
def test_a_change_on_disk_asks_to_reload(window: MainWindow, bench: Path) -> None:
    assert window.open_file(bench)
    assert not window.check_disk()  # nothing changed
    bench.write_text(bench.read_text().replace("J2:", "J9:").replace("{J2:", "{J9:"))
    bench.with_name("bench.meta.yaml").write_text("")
    window.ask_reload = lambda path: True  # type: ignore[method-assign]
    assert window.check_disk()
    assert "J9" in window.store.doc.connectors
    assert "Reloaded bench.yml" in window.statusBar().currentMessage()


def test_keep_mine_then_save_asks_nothing(window: MainWindow, bench: Path) -> None:
    assert window.open_file(bench)
    _rename_j1(window)
    bench.write_text(bench.read_text() + "# EXAMPLE change by another program\n")
    window.ask_reload = lambda path: False  # type: ignore[method-assign]
    assert not window.check_disk()
    assert "J10" in window.store.doc.connectors
    window.ask_overwrite = lambda path: pytest.fail("asked")  # type: ignore[method-assign]
    assert window.save()


def test_a_save_over_a_changed_file_asks(window: MainWindow, bench: Path) -> None:
    assert window.open_file(bench)
    _rename_j1(window)
    changed = bench.read_text() + "# EXAMPLE change by another program\n"
    bench.write_text(changed)
    window.ask_overwrite = lambda path: False  # type: ignore[method-assign]
    assert not window.save()
    assert bench.read_text() == changed
    assert "changed on disk" in window.statusBar().currentMessage()
    window.ask_overwrite = lambda path: True  # type: ignore[method-assign]
    assert window.save()
    assert "J10" in bench.read_text()


def test_a_removed_file_is_a_message(window: MainWindow, bench: Path) -> None:
    assert window.open_file(bench)
    bench.unlink()
    window.ask_reload = lambda path: pytest.fail("asked")  # type: ignore[method-assign]
    assert not window.check_disk()
    assert "no longer on the disk" in window.statusBar().currentMessage()


def test_the_window_checks_when_it_comes_to_the_front(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[bool] = []
    monkeypatch.setattr(window, "check_disk", lambda: calls.append(True) or False)
    monkeypatch.setattr(window, "isActiveWindow", lambda: True)
    window.changeEvent(QEvent(QEvent.Type.ActivationChange))
    monkeypatch.setattr(window, "isActiveWindow", lambda: False)
    window.changeEvent(QEvent(QEvent.Type.ActivationChange))
    assert calls == [True]


# ---- ATOMIC-01 in the Workbench -------------------------------------------------------------
def test_a_disk_error_is_plain_words(
    window: MainWindow, bench: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert window.open_file(bench)
    _rename_j1(window)

    def refuse(*_a: object, **_k: object) -> bool:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr("hds.yaml_writer.atomic_write", refuse)
    assert not window.save()
    message = window.statusBar().currentMessage()
    assert "Cannot save bench.yml: You have no permission to write bench.yml" in message
    assert "Errno" not in message


# ---- JOURNAL-01: the autosave copy -----------------------------------------------------------
def test_autosave_copy_is_written_and_removed_on_save(
    window: MainWindow, bench: Path, qtbot: object
) -> None:
    assert window.open_file(bench)
    window.autosave_timer.setInterval(10)
    _rename_j1(window)
    copy = _autosave(bench)
    qtbot.waitUntil(copy.is_file, timeout=2000)  # type: ignore[attr-defined]
    assert "J10" in copy.read_text()
    assert "J10" not in bench.read_text()
    assert window.save()
    assert not copy.exists()


def test_an_untitled_harness_gets_no_copy_next_to_a_file(window: MainWindow) -> None:
    """It has no file: its copy goes to the settings folder (D16, `hds.gui.untitled`)."""
    window.add_splice()
    assert window.autosave_timer.isActive()
    assert not window.store.write_autosave()
    assert window.autosave_now() and window.untitled.yml.parent.is_dir()


def test_the_copy_is_offered_when_the_file_is_opened(window: MainWindow, bench: Path) -> None:
    _crash_copy(bench)
    asked: list[str] = []

    def restore(path: Path, when: str) -> str:
        asked.append(when)
        return "restore"

    window.ask_restore = restore  # type: ignore[method-assign]
    assert window.open_file(bench)
    assert len(asked) == 1
    assert "J10" in window.store.doc.connectors and not window.store.is_saved
    window.store.undo_stack.undo()  # one step back: the file as it is on disk
    assert "J1" in window.store.doc.connectors
    window.store.undo_stack.redo()
    assert window.save()
    assert not _autosave(bench).exists() and "J10" in bench.read_text()


def test_the_copy_can_be_kept_or_deleted(
    window: MainWindow, second: MainWindow, bench: Path
) -> None:
    _crash_copy(bench)
    window.ask_restore = lambda path, when: "keep"  # type: ignore[method-assign]
    assert window.open_file(bench)
    assert _autosave(bench).exists() and "J1" in window.store.doc.connectors
    second.ask_restore = lambda path, when: "delete"  # type: ignore[method-assign]
    assert second.open_file(bench)
    assert not _autosave(bench).exists()


def test_a_copy_like_the_file_is_removed_silently(window: MainWindow, bench: Path) -> None:
    doc = HarnessDoc.load(bench)
    write_autosave(bench, bench.with_name("bench.meta.yaml"), doc.to_yaml(), doc.to_meta())
    window.ask_restore = lambda *a: pytest.fail("asked")  # type: ignore[method-assign]
    assert window.open_file(bench)
    assert not _autosave(bench).exists()


def test_a_damaged_copy_is_a_message(window: MainWindow, bench: Path) -> None:
    _autosave(bench).write_text("connectors: [\n")
    window.ask_restore = lambda *a: pytest.fail("asked")  # type: ignore[method-assign]
    assert window.open_file(bench)
    assert "autosave copy bench.yml.autosave cannot be read" in (
        window.statusBar().currentMessage()
    )
    assert _autosave(bench).exists()


def test_discard_on_close_removes_the_copy(window: MainWindow, bench: Path) -> None:
    assert window.open_file(bench)
    _rename_j1(window)
    assert window.store.write_autosave()
    window.ask_unsaved = lambda: "discard"  # type: ignore[method-assign]
    assert window.close()
    assert not _autosave(bench).exists()


def test_the_start_stays_empty_with_a_copy_on_disk(bench: Path, qtbot: object) -> None:
    """JOURNAL-01 never restores at start-up (rule 7): the window starts empty."""
    _crash_copy(bench)
    win = MainWindow()
    assert win.store.is_empty and win.store.path is None
    win.close()
    assert _autosave(bench).exists()


# ---- SOAK-01: random edit, undo, redo, save and reload on the store -------------------------
def _edit(doc: HarnessDoc, rng: random.Random) -> None:
    conns = sorted(doc.connectors)
    op = rng.randrange(7) if conns else 0
    if op == 0 or len(conns) < 2:
        doc.add_connector(doc.next_id("J"), str(rng.randint(1, 4)))
    elif op == 1:
        a, b = rng.sample(conns, 2)
        doc.add_wire((a, rng.choice(doc.pins(a))), (b, rng.choice(doc.pins(b))))
    elif op == 2 and doc.wires():
        w = rng.choice(doc.wires())
        doc.set_wire(w.cable, w.wire, label=rng.choice(["L-EXAMPLE", ""]), colour="RD")
    elif op == 3:
        doc.rename_connector(rng.choice(conns), doc.next_id("K"))
    elif op == 4 and len(conns) > 3:
        doc.remove_connector(rng.choice(conns))
    elif op == 5:
        doc.meta.layout[rng.choice(conns)] = Point(rng.randint(0, 9), 0)
    else:
        cid = rng.choice(conns)
        doc.meta.pins.setdefault(cid, {})[rng.choice(doc.pins(cid))] = PinMeta(level="5V")


def test_random_store_sequences_stay_consistent(store: DocStore, tmp_path: Path) -> None:
    rng = random.Random(7)
    path = tmp_path / "soak.yml"
    for _ in range(400):
        action = rng.random()
        if action < 0.6:
            store.apply("edit", lambda d: _edit(d, rng))
        elif action < 0.75:
            store.undo_stack.undo()
        elif action < 0.85:
            store.undo_stack.redo()
        elif action < 0.95 and not store.is_empty:
            store.save(path)
            assert store.is_saved and not store.disk_changed()
        elif store.path is not None:
            before = (store.doc.to_yaml(), store.doc.to_meta())
            saved = store.is_saved
            store.reload()
            if saved:
                assert (store.doc.to_yaml(), store.doc.to_meta()) == before
        store.doc.check()  # WireViz reads it, and every sidecar key names an object
    while store.undo_stack.canUndo():
        store.undo_stack.undo()
        store.doc.check()


def test_a_refused_edit_changes_nothing(store: DocStore) -> None:
    store.apply("edit", lambda d: d.add_connector("J1", "2"))
    before = store.doc.to_yaml()

    def bad(doc: HarnessDoc) -> None:
        doc.add_connector("J2", "2")
        raise DocError("EXAMPLE refusal")

    assert store.apply("bad", bad) is None
    assert store.doc.to_yaml() == before
