# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The System tab canvas keeps the items of the shapes that did not change (LAG-01, round 2): a
change in a big diagram made every item again (50 to 150 ms on 150 to 400 links, most of the
pause when a drawing made in the worker arrived). The scene after each change is the same as one
made from nothing: the same items in the same order with the same look, the faint look of a
highlight, the tooltips of a bundle, the ports, the selection and the label lifted off the bend
handles. The devices and values are EXAMPLE data (the flatsat example)."""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtWidgets import QApplication, QGraphicsPathItem

import hds.gui.block_canvas_base as canvas_base
from hds.gui.block_canvas_items import KEY, PORT, TextItem
from hds.gui.block_editor import BlockEditor
from hds.gui.block_highlight import TYPES, Highlight
from hds.gui.main_window import MainWindow
from hds.gui.theme import apply_theme

OLD = 0x7A11  # an item data key of this test only: set on the items before a change
FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


def scene_state(editor: BlockEditor) -> list[tuple[Any, ...]]:
    """Everything the canvas shows, item by item in drawing order (then by kind and place)."""
    out: list[tuple[Any, ...]] = []
    for item in editor.canvas.scene().items():
        pos = (round(item.pos().x(), 3), round(item.pos().y(), 3))
        common = (item.zValue(), item.opacity(), item.toolTip(), item.data(KEY), item.data(PORT))
        if isinstance(item, QGraphicsPathItem):
            path = item.path()
            points = tuple(
                (round(path.elementAt(k).x, 3), round(path.elementAt(k).y, 3))
                for k in range(path.elementCount())
            )
            pen = item.pen()
            look = (pen.color().name(), pen.widthF(), tuple(pen.dashPattern()), pen.style())
            out.append(("path", *common, points, look, item.brush().color().name(), pos))
        elif isinstance(item, TextItem):
            back = None if item.back is None else item.back.name()
            look = (item.font.bold(), item.font.pixelSize(), item.colour.name(), back)
            out.append(("text", *common, item.text, look, pos))
        else:
            out.append((type(item).__name__, *common, item.boundingRect().getRect(), pos))
    return sorted(out, key=repr)


def made_again(editor: BlockEditor) -> list[tuple[Any, ...]]:
    """The scene of now made from nothing (no item kept), with the same selection."""
    canvas = editor.canvas
    canvas._kept = {}
    canvas._kept_ports = {}
    request = canvas._request
    assert request is not None
    canvas._build(request.draw())
    canvas.select(list(canvas.selected), emit=False)
    return scene_state(editor)


@pytest.fixture
def flatsat(window: MainWindow, tmp_path: Path) -> Iterator[BlockEditor]:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    harness = sorted(folder.glob("*.yml"))[0]
    assert window.open_file(harness)
    editor = window.show_block_diagram()
    assert editor is not None
    QApplication.processEvents()
    yield editor
    apply_theme(QApplication.instance(), "light")  # type: ignore[arg-type]


def _check(editor: BlockEditor) -> None:
    QApplication.processEvents()
    now = scene_state(editor)
    assert now == made_again(editor)


def test_a_moved_block_keeps_the_items_of_the_rest(flatsat: BlockEditor) -> None:
    canvas = flatsat.canvas
    names = [b.name for b in flatsat.diagram.blocks]
    name, far = names[len(names) // 2], names[-1]
    request = canvas._request
    assert request is not None
    origin = request.draw().origin
    (frame,) = canvas.items_of(f"block:{far}")[:1]
    before = canvas.items_of(f"block:{name}")[0].sceneBoundingRect()
    canvas.select([f"block:{name}"])
    canvas.move_selection(10, 10)  # a block inside: the origin of the drawing stays
    QApplication.processEvents()
    request = canvas._request
    assert request is not None and request.draw().origin == origin
    assert canvas.items_of(f"block:{far}")[0] is frame  # kept, not made again
    # where it went: made again or kept and moved, whichever way the drawing came (in the
    # window or from the worker); _check proves the scene is as made from nothing (CI runs
    # 52067038038 and 52068601434 saw both)
    after = canvas.items_of(f"block:{name}")[0].sceneBoundingRect()
    assert after == before.translated(10, 10)
    _check(flatsat)


def test_a_moved_block_keeps_the_port_tabs_of_the_rest(flatsat: BlockEditor) -> None:
    """R-PERF-61: the tabs and names of the ports that are the same again stay on the scene."""
    canvas = flatsat.canvas
    blocks = [b for b in flatsat.diagram.blocks if canvas.ports.get(b.name)]
    assert len(blocks) >= 2
    name = blocks[len(blocks) // 2].name
    tabs = {key: entry[0] for key, entry in canvas.port_items.items()}
    for tab in tabs.values():
        tab.setData(OLD, True)
    canvas.select([f"block:{name}"])
    canvas.move_selection(10, 10)
    QApplication.processEvents()
    kept = [key for key, entry in canvas.port_items.items() if entry[0] is tabs.get(key)]
    assert kept and all(key[0] != name for key in kept)
    assert any(key[0] != name for key in kept)
    assert all(not canvas.port_items[key][0].data(OLD) for key in tabs if key[0] == name)
    _check(flatsat)


def test_the_scene_is_the_same_as_made_from_nothing_after_each_change(
    flatsat: BlockEditor,
) -> None:
    canvas = flatsat.canvas
    blocks = [b.name for b in flatsat.diagram.blocks]
    links = [i.id for i in flatsat.diagram.interfaces]
    _check(flatsat)
    canvas.select([f"block:{blocks[1]}"])
    canvas.move_selection(-30, 60)
    _check(flatsat)
    canvas.select([f"interface:{links[0]}"])  # a link with its bend handles and lifted label
    _check(flatsat)
    flatsat.set_highlight(Highlight(TYPES, ("power",)))  # faint items
    _check(flatsat)
    canvas.select([f"block:{blocks[2]}"])
    canvas.move_selection(20, 0)
    _check(flatsat)
    flatsat.set_highlight(None)  # the faint items are drawn full again
    _check(flatsat)
    flatsat.undo_stack.undo()
    _check(flatsat)
    flatsat.undo_stack.undo()
    _check(flatsat)
    apply_theme(QApplication.instance(), "dark")  # type: ignore[arg-type]
    _check(flatsat)
    canvas.select([f"block:{blocks[3]}"])
    canvas.move_selection(10, 10)
    _check(flatsat)
    apply_theme(QApplication.instance(), "light")  # type: ignore[arg-type]
    _check(flatsat)


def _rect(r: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    x, y, w, h = r
    return round(x, 3), round(y, 3), round(w, 3), round(h, 3)


def test_a_block_dropped_in_a_big_diagram_stays_where_it_was_dropped(
    flatsat: BlockEditor, monkeypatch: pytest.MonkeyPatch
) -> None:
    """While the drawing is made in the worker, the items of the moved block (and its ports)
    are at its new place at once; the lines follow with the drawing."""
    canvas = flatsat.canvas
    monkeypatch.setattr(canvas_base, "BACKGROUND_AFTER_S", -1.0)  # every drawing in the worker
    canvas.slow = True
    names = [b.name for b in flatsat.diagram.blocks]
    name = names[len(names) // 2]
    key = f"block:{name}"
    lines = [k for k in canvas._items if k.startswith("interface:")]

    def places(keys: list[str]) -> list[tuple[float, float, float, float]]:
        return [_rect(i.sceneBoundingRect().getRect()) for k in keys for i in canvas.items_of(k)]

    def ports(own: bool) -> list[tuple[float, float, float, float]]:
        return sorted(
            _rect(i.sceneBoundingRect().getRect())
            for i in canvas.scene().items()
            if i.data(PORT) and (tuple(i.data(PORT))[0] == name) == own
        )

    block, links, tabs, others = places([key]), places(lines), ports(True), ports(False)
    canvas.select([key])
    canvas.move_selection(30, 20)
    assert canvas.drawing_follows()
    assert places([key]) == [_rect((x + 30, y + 20, w, h)) for x, y, w, h in block]
    assert places(lines) == links  # the lines come with the drawing
    assert ports(True) == sorted(_rect((x + 30, y + 20, w, h)) for x, y, w, h in tabs)
    assert ports(False) == others
    canvas.finish_drawing()
    _check(flatsat)
    assert places([key]) == [_rect((x + 30, y + 20, w, h)) for x, y, w, h in block]
