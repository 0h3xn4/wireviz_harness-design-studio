# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The harnesses of a big project are read and compared with the block diagram in a worker
thread when the project opens (LAG2-01, roadmap R225: opening a project of 150 harnesses, or
starting the Workbench with a harness file of it, froze the window for 2.5 to 3.7 s on Windows,
400 harnesses 7.6 to 10 s). The System tab shows the diagram at once, the head says that the
harnesses are read, and the status follows: the one the window thread worked out before. A few
harnesses are read at once as before; whatever needs the harnesses at once waits for the worker;
a harness saved meanwhile is read again; a big diagram is drawn in the worker too and fitted when
it shows; a harness file given at start opens once the program runs. All values are EXAMPLE
data."""

from __future__ import annotations

import shutil
import threading
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

import hds.connection_list as cl
import hds.gui.harness_reading as hr
from hds import block_edit
from hds.block_verify import link_status, verify
from hds.blocks import Interface, load_blocks
from hds.connection_list import load_views
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor

PROJECT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "project"
GATE_S = 20  # a held reading gives up after this long, so a broken test fails instead of hanging


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    out = tmp_path / "project"
    shutil.copytree(PROJECT, out)
    return out


class Held:
    """`_read_view` of `hds.connection_list` held on a gate: each call says in which thread it
    ran and for which file, reads it and then waits until the gate opens (or `GATE_S`
    passed)."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.real = cl._read_view
        self.gate = threading.Event()
        self.calls: list[tuple[str, threading.Thread]] = []
        monkeypatch.setattr(cl, "_read_view", self)

    def __call__(self, path: Path) -> Any:
        self.calls.append((path.name, threading.current_thread()))
        view = self.real(path)
        self.gate.wait(GATE_S)
        return view


def _open(folder: Path, qtbot: Any) -> BlockEditor:
    editor = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(editor)
    editor.load()
    editor.show()
    return editor


def _expected(folder: Path) -> Any:
    """The status of the links of `folder` for every model, worked out here at once."""
    diagram = block_edit.placed(load_blocks(folder / "system.blocks.yaml"))
    return link_status(verify(diagram, load_views(folder)), None, None)


def test_many_harnesses_are_read_beside_the_window(
    folder: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-67: with more harnesses than `IN_WINDOW`, the System tab shows the diagram at once
    without the status, the harnesses are read in another thread while the window goes on with
    its events, the head says that they are read, and then the lines get the status that the
    window thread worked out before."""
    monkeypatch.setattr(hr, "IN_WINDOW", 0)
    held = Held(monkeypatch)
    editor = _open(folder, qtbot)
    assert editor.status is None and editor.reading_harnesses()
    assert S.BLK_STATUS_READING in editor.counts.text()
    qtbot.waitUntil(lambda: bool(held.calls), timeout=5000)  # the first harness is being read
    fired: list[bool] = []
    QTimer.singleShot(0, lambda: fired.append(True))
    qtbot.waitUntil(lambda: bool(fired), timeout=2000)  # the window is not held by the reading
    assert held.calls[0][1] is not threading.main_thread()
    held.gate.set()
    qtbot.waitUntil(lambda: editor.status is not None, timeout=20000)
    calls = list(held.calls)
    assert sorted(name for name, _ in calls) == ["W001.yml", "W002.yml", "W003.yml"]
    assert all(thread is not threading.main_thread() for _, thread in calls)
    assert not editor.reading_harnesses()
    assert S.BLK_STATUS_READING not in editor.counts.text()
    assert editor.status == _expected(folder)


def test_a_few_harnesses_are_read_at_once_as_before(
    folder: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-67: a folder of at most `IN_WINDOW` harnesses (the example project of the Workbench
    has 14) is read at once in the window thread: the status is there when the tab shows."""
    assert hr.IN_WINDOW >= 14
    held = Held(monkeypatch)
    held.gate.set()
    editor = _open(folder, qtbot)
    assert not editor.reading_harnesses()
    assert editor.status == _expected(folder)
    assert held.calls and all(thread is threading.main_thread() for _, thread in held.calls)


def test_what_needs_the_harnesses_at_once_waits_for_the_worker(
    folder: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-67: a command that needs the harnesses while the worker reads them (a double-click
    on a line, the pins of a block) waits for the worker and gets what it read; nothing is read
    twice."""
    monkeypatch.setattr(hr, "IN_WINDOW", 0)
    held = Held(monkeypatch)
    real_waits = hr.window_waits

    def waits() -> None:  # the window thread waits for the worker: the reading may go on
        held.gate.set()
        real_waits()

    monkeypatch.setattr(hr, "window_waits", waits)
    editor = _open(folder, qtbot)
    assert editor.reading_harnesses()
    verification = editor.harness_verification()
    assert verification is not None and not editor.reading_harnesses()
    qtbot.waitUntil(lambda: editor.status is not None, timeout=20000)
    assert len(held.calls) == 3
    assert all(thread is not threading.main_thread() for _, thread in held.calls)
    diagram = block_edit.placed(load_blocks(folder / "system.blocks.yaml"))
    assert verification == verify(diagram, load_views(folder))
    assert editor.status == _expected(folder)


def test_a_harness_saved_while_the_worker_reads_is_read_again(
    folder: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-67: a harness saved while the worker read the folder is read again when the
    status is shown (only that one), and the status is the one of the new file."""
    monkeypatch.setattr(hr, "IN_WINDOW", 0)
    held = Held(monkeypatch)
    editor = _open(folder, qtbot)
    qtbot.waitUntil(lambda: bool(held.calls), timeout=5000)  # W001.yml is read, the worker waits
    yml = folder / "W001.yml"
    yml.write_text(yml.read_text(encoding="utf-8") + "\n# saved again\n", encoding="utf-8")
    held.gate.set()
    qtbot.waitUntil(lambda: editor.status is not None, timeout=20000)
    calls = [name for name, _ in held.calls]
    assert calls.count("W001.yml") == 2 and len(calls) == 4
    assert editor.status == _expected(folder)


def test_a_big_diagram_is_drawn_in_the_worker_when_it_opens(
    folder: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-68: the first drawing of a diagram of more than `FIRST_BESIDE` links is made in
    the worker of the canvas (1.5 s for 400 links in a Linux container), and the view shows the
    whole drawing once it is there."""
    import hds.gui.block_file_commands as bfc

    diagram = load_blocks(folder / "system.blocks.yaml")
    assert len(diagram.interfaces) > 1
    monkeypatch.setattr(bfc, "FIRST_BESIDE", len(diagram.interfaces) - 1)
    fits: list[bool] = []
    editor = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(editor)
    real_fit = editor.canvas.fit
    monkeypatch.setattr(editor.canvas, "fit", lambda: fits.append(True) or real_fit())
    editor.load()
    assert editor.canvas.drawing_follows() and not fits
    with qtbot.waitSignal(editor.canvas.drawn, timeout=20000):
        pass
    assert fits == [True]
    assert editor.canvas.has("interface:" + diagram.interfaces[0].id)


def test_a_small_diagram_is_drawn_at_once_as_before(folder: Path, qtbot: Any) -> None:
    """R-PERF-68: the example diagram (16 links) is drawn when it opens, as before."""
    editor = _open(folder, qtbot)
    assert not editor.canvas.drawing_follows()
    first: Interface = editor.diagram.interfaces[0]
    assert editor.canvas.has("interface:" + first.id)
    QApplication.processEvents()


def test_the_reader_lets_the_window_go_first_before_each_harness(
    folder: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-101: before each harness the reader in the background waits while the window
    paints or was used a moment ago (`fill_count.after_window`), as the drawing of the canvas
    does between two lines: a switch back to the System tab soon after a 400-harness project
    opened took 0.35-0.4 s beside the reading (LAG3-01), 26-42 ms with the wait."""
    import hds.gui.fill_count as fc

    monkeypatch.setattr(hr, "IN_WINDOW", 0)
    reads: list[str] = []
    real_read, real_after = cl._read_view, fc.after_window
    waits: list[tuple[int, threading.Thread]] = []

    def read(path: Path) -> Any:
        reads.append(path.name)
        return real_read(path)

    def after(stopped: Any) -> bool:
        waits.append((len(reads), threading.current_thread()))
        return real_after(stopped)

    monkeypatch.setattr(cl, "_read_view", read)
    monkeypatch.setattr(fc, "after_window", after)
    editor = _open(folder, qtbot)
    qtbot.waitUntil(lambda: editor.status is not None, timeout=20000)
    assert sorted(reads) == ["W001.yml", "W002.yml", "W003.yml"]
    before_each = [count for count, thread in waits if thread is not threading.main_thread()]
    assert before_each[:3] == [0, 1, 2]
    assert editor.status == _expected(folder)


def test_a_few_very_big_harnesses_are_read_beside_the_window(
    folder: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-120: a folder of few harnesses whose `.yml` files hold more than
    `IN_WINDOW_BYTES` in all is read in the worker too (LAG4-02: 14 harnesses of 800 to 2,000
    wires, 1.1 MB, held the window 3.1 s on a Windows runner), and the lines get the status
    that the window thread worked out before."""
    assert hr.IN_WINDOW >= 3  # the three harnesses of the example are few by their number
    yml = sum((folder / f"W00{n}.yml").stat().st_size for n in (1, 2, 3))
    monkeypatch.setattr(hr, "IN_WINDOW_BYTES", yml - 1)
    held = Held(monkeypatch)
    editor = _open(folder, qtbot)
    assert editor.status is None and editor.reading_harnesses()
    held.gate.set()
    qtbot.waitUntil(lambda: editor.status is not None, timeout=20000)
    assert all(thread is not threading.main_thread() for _, thread in held.calls)
    assert editor.status == _expected(folder)


def test_which_folders_are_read_beside_by_number_and_size() -> None:
    """R-PERF-120: more than `IN_WINDOW` harnesses, or more than `IN_WINDOW_BYTES` of them, are
    read beside; other files of the folder count for neither; the example project (14 harnesses,
    24 KB) is read at once."""
    flatsat = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"
    from hds.gui.block_editor_base import folder_key

    assert not hr.many_harnesses(folder_key(flatsat))
    big = hr.IN_WINDOW_BYTES // 14 + 1
    assert hr.many_harnesses(tuple((f"H{n:03}.yml", 0, big) for n in range(14)))
    assert not hr.many_harnesses(tuple((f"H{n:03}.yml", 0, big - 2) for n in range(14)))
    others = (("system.blocks.yaml", 0, 10**7), ("H001.meta.yaml", 0, 10**7))
    assert not hr.many_harnesses((("H001.yml", 0, 100), *others))
    many = tuple((f"H{n:03}.yml", 0, 10) for n in range(hr.IN_WINDOW + 1))
    assert hr.many_harnesses(many)


def _changed(folder: Path) -> None:
    """W001.yml saved again (its text, so it is read again) and W003 taken out of the folder
    (the status of its links changes)."""
    yml = folder / "W001.yml"
    yml.write_text(yml.read_text(encoding="utf-8") + "\n# saved again\n", encoding="utf-8")
    (folder / "W003.yml").unlink()
    (folder / "W003.meta.yaml").unlink(missing_ok=True)


def test_a_harness_saved_in_a_big_project_is_read_beside_the_window(
    folder: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-127: after a harness of a big project is saved, the harnesses are read and
    compared in the worker, as when the project opened (LAG4-04: the window held 0.65-1.1 s
    after a save of one of 400 harnesses on a Windows runner); the window goes on, the old
    status stays until the new one comes, and the new one is the status that the window thread
    works out."""
    monkeypatch.setattr(hr, "IN_WINDOW", 0)
    held = Held(monkeypatch)
    held.gate.set()
    editor = _open(folder, qtbot)
    qtbot.waitUntil(lambda: editor.status is not None and not editor.reading_harnesses())
    before = editor.status
    _changed(folder)
    expected = _expected(folder)  # (read here, at once)
    assert expected != before
    held.gate.clear()
    held.calls.clear()
    editor.harnesses_changed()
    assert editor.reading_harnesses() and editor.status == before
    qtbot.waitUntil(lambda: bool(held.calls), timeout=5000)
    fired: list[bool] = []
    QTimer.singleShot(0, lambda: fired.append(True))
    qtbot.waitUntil(lambda: bool(fired), timeout=2000)  # the window is not held by the reading
    held.gate.set()
    qtbot.waitUntil(lambda: not editor.reading_harnesses() and editor.status != before)
    assert [name for name, _ in held.calls] == ["W001.yml"]  # only the changed one
    assert all(thread is not threading.main_thread() for _, thread in held.calls)
    assert editor.status == expected
    editor.harnesses_changed()  # nothing changed since: nothing is read
    assert not editor.reading_harnesses() and editor.status == expected


def test_a_harness_saved_in_a_small_project_is_read_at_once_as_before(
    folder: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-127: a project of few harnesses is read again at once after a save: the new status
    is there when the save is done."""
    held = Held(monkeypatch)
    held.gate.set()
    editor = _open(folder, qtbot)
    assert not editor.reading_harnesses() and editor.status is not None
    _changed(folder)
    editor.harnesses_changed()
    assert not editor.reading_harnesses()
    assert editor.status == _expected(folder)


def test_a_command_right_after_a_save_in_a_big_project_waits_for_the_new_reading(
    folder: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-127 (PR919-01): right after New harnesses… wrote a harness in a big project, while
    the worker reads the harnesses again, the head says that the status follows (without the
    counts of before), and what needs the harnesses waits for the worker: New harnesses… offers
    the link no more, a double-click opens the new harness and a delete warns about it. With the
    comparison of before it offered the link again (a second file for it)."""
    monkeypatch.setattr(hr, "IN_WINDOW", 0)
    held = Held(monkeypatch)
    held.gate.set()
    editor = _open(folder, qtbot)
    qtbot.waitUntil(lambda: editor.status is not None and not editor.reading_harnesses())
    rows = editor.batch_rows_for(None, None)
    one = next(r for r in rows if r.tick)
    held.gate.clear()
    real_waits = hr.window_waits

    def waits() -> None:  # the window thread waits for the worker: the reading may go on
        held.gate.set()
        real_waits()

    monkeypatch.setattr(hr, "window_waits", waits)
    made = editor.new_harnesses(rows=[r if r is one else replace(r, tick=False) for r in rows])
    assert [p.name for p in made] == [f"{one.name}.yml"]
    assert editor.reading_harnesses()
    editor._update_head()
    assert S.BLK_STATUS_READING in editor.counts.text()
    assert " done, " not in editor.counts.text()  # the counts of before are not shown
    link = editor.diagram.interface(one.interface)
    assert link is not None
    block = [f"block:{link.from_block}"]
    during = (editor.batch_rows_for(None, None), editor.harnesses_of(link.id))
    assert not editor.reading_harnesses()  # it waited for the worker
    built = editor.built_links(block)
    again = {r.interface: r for r in during[0]}[link.id]
    assert not again.tick and again.built  # built now: not offered again
    qtbot.waitUntil(lambda: S.BLK_STATUS_READING not in editor.counts.text())
    # the answers of the status that the worker read, as once the status shows
    assert during == (editor.batch_rows_for(None, None), editor.harnesses_of(link.id))
    assert built == editor.built_links(block)
