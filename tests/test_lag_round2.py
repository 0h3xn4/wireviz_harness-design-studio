# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Speed audit R220, round 2 (LAG-01, LAG-10): the scan of the project folder for the System
tab gives the same files, times and sizes as before with one listing per folder, and a drawing
that is no longer wanted stops between two lines or labels without changing the next drawing.
The devices and values are EXAMPLE data."""

from __future__ import annotations

import contextlib
import importlib.util
import shutil
import sys
from pathlib import Path

import pytest
import yaml

from hds.block_outputs import DrawingStopped, drawing, jumps, labels, stopped_when
from hds.blocks import Diagram, blocks_from_text

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"

pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
from hds.gui.block_editor_base import folder_key  # noqa: E402


def _globbed(folder: Path) -> tuple[tuple[str, int, int], ...]:
    """The key as the System tab made it before round 2: a glob per pattern, a stat per file
    (with the config of each kind of harness, CHKI-04)."""
    out = []
    names = ("*.yml", "*.meta.yaml", "*.ods", "*/*.ods", "*/*.provenance.json", "config/*.json")
    names += ("config/kinds/*/*.json",)
    for path in [p for n in names for p in sorted(folder.glob(n))]:
        with contextlib.suppress(OSError):
            st = path.stat()
            out.append((path.relative_to(folder).as_posix(), st.st_mtime_ns, st.st_size))
    return tuple(out)


def test_the_folder_key_is_the_one_of_the_globs(tmp_path: Path) -> None:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    (folder / "out").mkdir()
    (folder / "out" / "W101.ods").write_bytes(b"plan")
    (folder / "out" / "W101.provenance.json").write_text("{}", encoding="utf-8")
    (folder / "out" / "notes.txt").write_text("not a key file", encoding="utf-8")
    (folder / "b folder").mkdir()
    (folder / "b folder" / "x.ods").write_bytes(b"x")
    (folder / ".hidden.yml").write_text("connectors: {}\n", encoding="utf-8")
    (folder / "config" / "plan.json").write_text("{}", encoding="utf-8")
    key = folder_key(folder)
    assert key == _globbed(folder)
    assert ("out/W101.ods", (folder / "out" / "W101.ods").stat().st_mtime_ns, 4) in key
    assert not any(name.endswith(".txt") for name, _, _ in key)


def test_a_changed_harness_changes_the_key(tmp_path: Path) -> None:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    before = folder_key(folder)
    harness = sorted(folder.glob("*.yml"))[0]
    harness.write_text(harness.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    assert folder_key(folder) != before
    assert folder_key(folder) == _globbed(folder)


def _generated(lines: str) -> Diagram:
    spec = importlib.util.spec_from_file_location(
        "project_generator", ROOT / "tests" / "project_generator.py"
    )
    assert spec is not None and spec.loader is not None
    gen = importlib.util.module_from_spec(spec)
    sys.modules["project_generator"] = gen
    spec.loader.exec_module(gen)
    data = gen.diagram(gen.Size(blocks=20, subsystems=3, harnesses=10, pairs=0, open=20))
    data["lines"] = lines
    return blocks_from_text(Path("system.blocks.yaml"), yaml.safe_dump(data, sort_keys=False))


def _forget() -> None:
    """Drop the places and crossings kept from drawings before (as in a new Workbench)."""
    for kept in (labels._PLACED, labels._SPOTS, jumps._JUMPED, jumps._CROSSED):
        kept.clear()


@pytest.mark.parametrize("lines", ["straight", "right-angle"])
def test_a_stopped_drawing_leaves_the_next_one_as_it_is(lines: str) -> None:
    diagram = _generated(lines)
    _forget()
    expected = drawing(diagram)
    _forget()
    calls = [0]

    def after_a_few() -> bool:
        calls[0] += 1
        return calls[0] > 5

    with pytest.raises(DrawingStopped), stopped_when(after_a_few):
        drawing(diagram)
    assert calls[0] == 6  # it stopped at the first point after the check said so
    with stopped_when(lambda: False):
        assert drawing(diagram) == expected  # with the places kept from the stopped drawing


def test_the_readers_wait_while_the_person_works() -> None:
    """R-PERF-59: a reader in the background (the count, the plans) starts its next harness only
    once the person has not worked in the window for a moment; a drawing starts at once."""
    import time

    from hds.gui import fill_count

    fill_count.window_in_use(0.3)
    start = time.monotonic()
    with fill_count._window_first(waits=False):
        assert time.monotonic() - start < 0.2
    with fill_count._window_first():
        assert time.monotonic() - start >= 0.28
    fill_count.window_in_use(5.0)
    fill_count.window_waits()  # the window waits for the reader: no quiet
    start = time.monotonic()
    with fill_count._window_first():
        assert time.monotonic() - start < 0.2


def test_a_reader_that_waited_for_a_drawing_waits_for_the_window_to_show_it() -> None:
    """R-PERF-61: a reader that waited for the worker while a drawing was made starts only once
    the window had a moment to show the drawing (the reader slowed the window down meanwhile)."""
    import threading
    import time

    from hds.gui import fill_count

    fill_count.window_waits()
    entered = threading.Event()

    def reader() -> None:
        with fill_count._window_first():
            entered.set()

    worker = threading.Thread(target=reader)
    with fill_count._window_first(waits=False):  # the drawing
        worker.start()
        assert not entered.wait(0.1)  # the reader waits for the worker
        fill_count.window_in_use(0.3)  # the drawing is done: the window shows it next
        done = time.monotonic()
    assert entered.wait(10)
    assert time.monotonic() - done >= 0.25
    worker.join()


def test_an_interface_is_found_by_its_id_as_before() -> None:
    """R-PERF-61: the interface of an id is looked up in an index: the first one of an id given
    twice, None for an unknown id, and the new one after an edit."""
    from dataclasses import replace

    from hds.blocks import Diagram
    from hds.blocks.items import Interface

    a = Interface(id="IF-1", from_block="A", to_block="B")
    b = Interface(id="IF-1", from_block="B", to_block="C")
    d = Diagram(interfaces=(a, b))
    assert d.interface("IF-1") is a
    assert d.interface("IF-2") is None
    c = Interface(id="IF-2", from_block="A", to_block="C")
    assert replace(d, interfaces=(*d.interfaces, c)).interface("IF-2") is c
