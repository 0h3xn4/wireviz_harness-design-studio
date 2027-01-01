# SPDX-FileCopyrightText: 2027 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Speed batch C of the speed audit of 6.43.1 in the Workbench: the window thread stays free.

- SPD-01: Go to… (Ctrl+P) a second time reads no harness and makes no pin again (it held the
  window 2.2 s at 150 harnesses and 7.5 s at 400 on Windows, each time); after the System tab
  read the harnesses of a big folder, a worker makes it ready, so that the first Go to… reads
  nothing in the window thread either. The rows are those of a Go to… that reads everything.
- SPD-02: Check (Ctrl+R) on the System tab compares no harness with the diagram again while the
  status is current (1.2 s at 150 harnesses, 3.4 s at 400); the same text.
- SPD-08: the Workbench that starts with a file reads the harnesses of its project beside the
  window; the status follows, the same as after an open.

Human factors: an AIT engineer jumps to a pin many times a day (Ctrl+P, type, Enter); with the
window frozen the keys landed in the canvas or a second Ctrl+P opened the window twice. An SE
checks after each batch of changes and pressed Ctrl+R again when nothing happened for 3 s.

The projects are generated or copies of the flatsat example: EXAMPLE data."""

from __future__ import annotations

import importlib
import shutil
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

import hds.block_tie as block_tie
import hds.block_verify as block_verify
import hds.device_pins as device_pins
import hds.gui.go_to as go_to
from hds.block_verify import VerifyCache, verify
from hds.blocks import load_blocks
from hds.connection_list import load_views
from hds.gui import app as gapp
from hds.gui.harness_reading import IN_WINDOW
from hds.gui.main_window import MainWindow

ROOT = Path(__file__).resolve().parents[2]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


def _generator() -> Any:
    here = str(ROOT / "tests")
    if here not in sys.path:
        sys.path.insert(0, here)
    return importlib.import_module("project_generator")


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


@pytest.fixture
def big(tmp_path: Path) -> Path:
    """More harnesses than the System tab reads in the window thread (EXAMPLE)."""
    gen = _generator()
    folder = tmp_path / "big"
    gen.write(folder, gen.Size(blocks=16, subsystems=2, harnesses=IN_WINDOW + 6, pairs=2, open=2))
    return folder


def _rows(targets: list[go_to.Target]) -> list[tuple[object, ...]]:
    return [(t.kind, t.name, t.text, t.where, t.words, t.path, t.items, t.pin) for t in targets]


def _status(window: MainWindow, qtbot: Any) -> Any:
    editor = window.system.editor
    assert editor is not None
    qtbot.waitUntil(
        lambda: not editor.reading_harnesses() and editor.verification is not None, timeout=30000
    )
    return editor


class _Counts:
    """How often the slow parts run, patched in their modules."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.n: dict[str, int] = {}
        for module, name in (
            (go_to, "read_harness"),
            (device_pins, "project_pins"),
            (block_verify, "verify"),
            (block_verify, "view_parts"),
            (block_tie, "device_pins"),
        ):
            self._count(monkeypatch, module, name)

    def _count(self, monkeypatch: pytest.MonkeyPatch, module: Any, name: str) -> None:
        original = getattr(module, name)

        def counted(*args: Any, **kwargs: Any) -> Any:
            self.n[name] = self.n.get(name, 0) + 1
            return original(*args, **kwargs)

        monkeypatch.setattr(module, name, counted)


def _fresh_rows(window: MainWindow) -> list[tuple[object, ...]]:
    """The rows of a Go to… that reads every harness again (a new cache)."""
    window._go_to_cache = go_to.GoToCache()
    folder, rows = window.go_to_index()
    assert folder is not None
    return _rows(rows)


def test_go_to_a_second_time_reads_nothing_and_lists_the_same(
    window: MainWindow, flatsat: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert window.open_project(flatsat)
    _status(window, qtbot)
    dialog = window.show_go_to()
    first = _rows(dialog.all)
    assert {"harness", "pin", "signal", "part"} <= {r[0] for r in first}
    dialog.close()
    counts = _Counts(monkeypatch)
    dialog = window.show_go_to()
    assert _rows(dialog.all) == first
    assert counts.n == {}
    dialog.close()
    assert _fresh_rows(window) == first
    # a sidecar changed: only that harness is read again, and the rows follow it
    meta = flatsat / "W102.meta.yaml"
    meta.write_text(
        meta.read_text(encoding="utf-8").replace("label:", "# (EXAMPLE)\n  label:", 1),
        encoding="utf-8",
    )
    counts.n.clear()
    dialog = window.show_go_to()
    assert counts.n.get("read_harness") == 1
    got = _rows(dialog.all)
    dialog.close()
    assert got == _fresh_rows(window)


def test_go_to_is_ready_after_the_status_of_a_big_project(
    window: MainWindow, big: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert window.open_project(big)
    _status(window, qtbot)
    job = window._go_to_warm._job
    assert job is not None  # the reading of the worker made Go to… ready
    qtbot.waitUntil(job.done.is_set, timeout=30000)
    assert job.working.is_set()
    counts = _Counts(monkeypatch)
    dialog = window.show_go_to()
    assert counts.n == {}  # nothing read, no pin worked out, in the window thread
    rows = _rows(dialog.all)
    dialog.close()
    assert rows == _fresh_rows(window)


def test_go_to_does_not_wait_for_a_worker_that_did_not_start(
    window: MainWindow, flatsat: Path, qtbot: Any
) -> None:
    assert window.open_project(flatsat)
    _status(window, qtbot)
    ran: list[int] = []
    window._go_to_warm.start(lambda: ran.append(1))
    job = window._go_to_warm._job
    assert job is not None
    dialog = window.show_go_to()  # the job is called off, the rows are made here
    assert job.off
    qtbot.waitUntil(job.done.is_set, timeout=30000)
    assert ran == [] or job.working.is_set()
    assert _rows(dialog.all) == _fresh_rows(window)
    dialog.close()


@pytest.mark.parametrize("kind", ["flatsat", "big"])
def test_check_of_the_system_tab_compares_nothing_again(
    window: MainWindow,
    kind: str,
    flatsat: Path,
    big: Path,
    qtbot: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    folder = flatsat if kind == "flatsat" else big
    assert window.open_project(folder)
    editor = _status(window, qtbot)
    window.tabs.setCurrentWidget(window.system)
    counts = _Counts(monkeypatch)
    dialog = window.show_check()
    text = editor.check_text()
    assert counts.n.get("verify", 0) == 0
    assert counts.n.get("view_parts", 0) == 0
    assert counts.n.get("device_pins", 0) == 0
    dialog.close()
    ties = editor.ties
    editor._verify = VerifyCache()  # as before: every harness compared again
    assert editor.check_text() == text
    assert editor.ties is not None and ties is not None
    assert editor.ties.lines == ties.lines
    assert [x.text() for x in editor.ties.left] == [x.text() for x in ties.left]


def test_check_follows_a_harness_saved_meanwhile(
    window: MainWindow, flatsat: Path, qtbot: Any
) -> None:
    assert window.open_project(flatsat)
    editor = _status(window, qtbot)
    before = editor.check_text()
    meta = flatsat / "W104.meta.yaml"
    text = meta.read_text(encoding="utf-8")
    data = yaml.safe_load(text)
    assert data["harness"].pop("implements")  # tied by name only now: Tie by id offers it
    meta.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    changed = editor.check_text()
    assert changed != before
    editor._verify = VerifyCache()
    assert editor.check_text() == changed
    meta.write_text(text, encoding="utf-8")
    assert editor.check_text() == before


def test_the_workbench_started_with_a_file_reads_its_project_beside(
    window: MainWindow, flatsat: Path, qtbot: Any
) -> None:
    gapp.open_first(window, flatsat / "W101.yml")
    editor = window.system.editor
    assert editor is not None
    assert window.system.beside_once is False  # once only
    assert editor.reading_harnesses()  # the 14 harnesses are read beside the window
    _status(window, qtbot)
    diagram = load_blocks(flatsat / "system.blocks.yaml")
    want = verify(diagram, load_views(flatsat)).text()
    assert editor.verification is not None
    assert editor.verification.text() == want
