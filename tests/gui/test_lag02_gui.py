# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""LAG-02 (speed audit R220): opening a harness of a project redrew the whole System tab twice
and compared every harness with the diagram again, though only the halo of the open harness
changes (6-10 s in a project of 150 links). Now opening a harness changes only the halo, with
the label places of the drawing kept, and the status is read again only when a file of the
folder changed. The System tab shows exactly what a full redraw shows. The devices and values
are EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtWidgets import QApplication, QGraphicsPathItem

import hds.block_outputs.labels as labels
import hds.block_verify as block_verify
from hds.blocks import FILE_NAME
from hds.gui.block_canvas_items import KEY, TextItem
from hds.gui.block_editor import BlockEditor
from hds.gui.main_window import MainWindow

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "tests" / "fixtures" / "project"

PLAN = """\
format: 1
title: Halo test (EXAMPLE)
blocks:
  OBC: {type: flight, models: [FM, EM]}
  PCDU: {type: flight, models: [FM, EM]}
  Payload: {type: flight, models: [FM]}
  EGSE: {type: egse}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}
- {id: IF-2, from: OBC, to: PCDU, name: CAN bus, type: data}
- {id: IF-3, from: OBC, to: Payload, name: RS422 data, type: data}
- {id: IF-4, from: Payload, to: PCDU, name: 28V power, type: power}
- {id: IF-5, from: EGSE, to: OBC, name: Test UART, type: data}
"""


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    for name, head in (
        ("W001", "harness: {kind: FM}"),
        ("W003", "harness: {kind: FM, implements: [IF-3, IF-4]}"),
        ("W004", "harness: {kind: EM}"),
    ):
        meta = folder / f"{name}.meta.yaml"
        meta.write_text(head + "\n" + meta.read_text(encoding="utf-8"), "utf-8")
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    return folder


def scene_state(editor: BlockEditor) -> list[tuple[Any, ...]]:
    """Everything the System tab canvas shows, item by item in drawing order, to compare."""
    out: list[tuple[Any, ...]] = []
    for item in sorted(editor.canvas.scene().items(), key=lambda i: i.zValue()):
        common = (item.zValue(), item.opacity(), item.toolTip(), item.data(KEY))
        if isinstance(item, QGraphicsPathItem):
            path = item.path()
            points = tuple(
                (round(path.elementAt(k).x, 3), round(path.elementAt(k).y, 3))
                for k in range(path.elementCount())
            )
            pen = item.pen()
            look = (pen.color().name(), pen.widthF(), tuple(pen.dashPattern()))
            out.append(("path", points, look, item.brush().color().name(), *common))
        elif isinstance(item, TextItem):
            pos = (round(item.pos().x(), 3), round(item.pos().y(), 3))
            out.append(("text", item.text, item.font.bold(), item.colour.name(), pos, *common))
        else:
            out.append((type(item).__name__, *common))
    return out


def _system(window: MainWindow) -> BlockEditor:
    blocks = window.show_block_diagram()
    assert blocks is not None and blocks is window.system.editor
    QApplication.processEvents()
    return blocks


def _counted(monkeypatch: pytest.MonkeyPatch) -> dict[str, int]:
    """Count the label places worked out and the comparisons of the harnesses with the diagram."""
    calls = {"place": 0, "verify": 0}
    place, verify = labels._label_place, block_verify.verify

    def counted_place(*args: Any, **kwargs: Any) -> Any:
        calls["place"] += 1
        return place(*args, **kwargs)

    def counted_verify(*args: Any, **kwargs: Any) -> Any:
        calls["verify"] += 1
        return verify(*args, **kwargs)

    monkeypatch.setattr(labels, "_label_place", counted_place)
    monkeypatch.setattr(block_verify, "verify", counted_verify)
    return calls


def test_opening_a_harness_changes_only_the_halo(
    window: MainWindow, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-43: opening a harness of the project neither compares the harnesses with the
    diagram again nor places the labels again: only the halo of its lines and their labels
    change, and the System tab then shows exactly what a full redraw shows."""
    assert window.open_file(project / "W001.yml")
    blocks = _system(window)
    assert blocks.status is not None and blocks.status["IF-1"].highlight
    calls = _counted(monkeypatch)
    assert window.open_file(project / "W003.yml")
    QApplication.processEvents()
    assert calls == {"place": 0, "verify": 0}
    assert blocks.open_harness == "W003.yml"
    status = blocks.status
    assert status is not None
    assert status["IF-3"].highlight and status["IF-4"].highlight
    assert not status["IF-1"].highlight
    assert "Open harness: W003.yml" in blocks.counts.text()
    halo = scene_state(blocks)
    labels._PLACED.clear()  # the places worked out from the start
    labels._SPOTS.clear()
    blocks._verify = block_verify.VerifyCache()
    blocks.canvas._request = None  # drawn again, not the drawing shown (LAG3-04)
    blocks._show(blocks.diagram, None)
    assert calls["verify"] == 1 and calls["place"] == len(blocks.diagram.interfaces)
    assert scene_state(blocks) == halo
    bold = {t[1] for t in halo if t[0] == "text" and t[2] and ":" in t[1]}  # not the J1 ends
    assert bold == {"RS422 data: W003", "28V power: W003"}, bold


def test_the_status_is_read_again_only_when_a_harness_file_changed(
    window: MainWindow, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-43: a harness opened or saved again with no file of the folder changed does not
    redraw the System tab; a saved change shows at once."""
    assert window.open_file(project / "W003.yml")
    blocks = _system(window)
    shows: list[object] = []
    show = blocks._show
    monkeypatch.setattr(blocks, "_show", lambda *a: (shows.append(a), show(*a)))
    blocks.harnesses_changed()
    assert shows == []
    meta = project / "W001.meta.yaml"
    meta.write_text(meta.read_text(encoding="utf-8") + "# saved again\n", encoding="utf-8")
    blocks.harnesses_changed()
    assert len(shows) == 1


def test_the_label_places_of_a_drawing_are_kept_for_the_same_input() -> None:
    """R-PERF-43: the labels of a drawing with the same lines and label texts are not placed
    again; a change of the halo only (the open harness) keeps the places, and the shapes are the
    same as those placed from the start."""
    from hds.block_outputs import DONE, LinkStatus
    from hds.block_outputs.picture import drawing
    from hds.blocks import blocks_from_text

    diagram = blocks_from_text(Path(FILE_NAME), PLAN)
    plain = {"IF-3": LinkStatus(DONE, "FM W003"), "IF-4": LinkStatus(DONE, "FM W003")}
    lit = {k: LinkStatus(v.state, v.text, True) for k, v in plain.items()}
    labels._PLACED.clear()
    first = drawing(diagram, plain)
    calls = 0
    place = labels._label_place

    def counted(*args: Any, **kwargs: Any) -> Any:
        nonlocal calls
        calls += 1
        return place(*args, **kwargs)

    with pytest.MonkeyPatch.context() as m:
        m.setattr(labels, "_label_place", counted)
        assert drawing(diagram, plain) == first
        halo = drawing(diagram, lit)
        assert calls == 0
        labels._PLACED.clear()
        labels._SPOTS.clear()
        assert drawing(diagram, lit) == halo
        assert calls == len(diagram.interfaces)
    assert halo != first  # the halo and the bold labels


def test_the_line_list_is_made_once_per_drawing(
    window: MainWindow, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-45: the head and the Tab order ask the canvas for each link whether it has a line
    of its own; the lines of the drawing are listed once per diagram for that (LAG-12: once per
    item, 80-140 ms per change on 150 links), and again once the diagram changed."""
    import hds.gui.block_canvas_base as canvas_base

    assert window.open_file(project / "W001.yml")
    blocks = _system(window)
    made: list[Any] = []
    listed = canvas_base.drawn_lines

    def counted(diagram: Any) -> Any:
        made.append(diagram)
        return listed(diagram)

    monkeypatch.setattr(canvas_base, "drawn_lines", counted)
    blocks._update_head()
    blocks._update_head()
    assert [blocks.canvas.has(f"interface:{i.id}") for i in blocks.diagram.interfaces] == [
        True
    ] * len(blocks.diagram.interfaces)
    assert len(made) <= 1
    blocks.canvas.select(["block:OBC"])
    blocks.canvas.move_selection(40, 0)
    QApplication.processEvents()
    assert made[-1] is blocks.diagram
    assert made.count(blocks.diagram) == 1
