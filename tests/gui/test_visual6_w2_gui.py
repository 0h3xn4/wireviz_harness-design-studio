# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 6, batch W2: the entry a menu is on (VIS6-02), a selected link (VIS6-05) and the
item Tab walked to among the kept ones (VIS6-15) can be seen.

EXAMPLE data only (the flatsat example and an invented diagram)."""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QAction, QColor
from PySide6.QtWidgets import QApplication, QGraphicsPathItem, QGraphicsRectItem, QMenu

from hds.blocks import FILE_NAME
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.theme import apply_theme, current_theme
from hds.gui.theme.tokens import contrast

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"
THEMES = ("light", "dark")
SMALL = """\
format: 1
title: Small (EXAMPLE)
blocks:
  OBC: {type: flight, models: [FM], x: 30, y: 60, width: 150, height: 60}
  PCDU: {type: flight, models: [FM], x: 600, y: 60, width: 150, height: 60}
  Payload: {type: flight, models: [FM], x: 640, y: 300, width: 200, height: 80}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}
- {id: IF-2, from: OBC, to: Payload, name: 28 V power B, type: power}
"""


def _pump(times: int = 10) -> None:
    for _ in range(times):
        QApplication.processEvents()


def _hex(c: QColor) -> str:
    return c.name(QColor.NameFormat.HexRgb)


@pytest.fixture(params=THEMES)
def mode(request: pytest.FixtureRequest, qapp: QApplication) -> Iterator[str]:
    apply_theme(qapp, request.param)
    try:
        yield request.param
    finally:
        apply_theme(qapp, "light")


# ---- VIS6-02 ------------------------------------------------------------------------------------
def test_the_menu_entry_the_keyboard_is_on_stands_out_3_to_1(qtbot: object, mode: str) -> None:
    """VIS6-02: the active entry was the hover fill only, 1.13:1 (light) and 1.09:1 (dark); the
    entry type-ahead lands on must reach 3:1 against the menu (WCAG 1.4.11)."""
    menu = QMenu()
    qtbot.addWidget(menu)  # type: ignore[attr-defined]
    actions = [QAction(name, menu) for name in ("Open…", "Export…", "Close")]
    menu.addActions(actions)
    menu.popup(QPoint(0, 0))
    _pump()
    menu.setActiveAction(actions[1])
    _pump()
    image = menu.grab().toImage()
    ratio = image.devicePixelRatio()
    rect = menu.actionGeometry(actions[1])
    back = _hex(current_theme().color("bg.raised"))
    best = 0.0
    y = round(rect.center().y() * ratio)
    for x in range(round(rect.left() * ratio), round((rect.left() + 6) * ratio)):
        best = max(best, contrast(_hex(image.pixelColor(x, y)), back))
    assert best >= 3.0, (mode, best)
    # the label does not move when the entry becomes active: the frame takes no room
    other = menu.actionGeometry(actions[0])
    assert rect.height() == other.height()


# ---- VIS6-05, VIS6-15 ---------------------------------------------------------------------------
def _open(folder: Path, qtbot: object) -> BlockEditor:
    window = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    window.load()
    window.resize(1300, 800)
    window.show()
    _pump()
    return window


@pytest.fixture
def small(tmp_path: Path) -> Path:
    folder = tmp_path / "small"
    folder.mkdir()
    (folder / FILE_NAME).write_text(SMALL, encoding="utf-8")
    return folder


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


def _marks(window: BlockEditor) -> dict[str, list[QGraphicsRectItem | QGraphicsPathItem]]:
    return window.canvas.selection_marks


def test_a_selected_link_has_an_accent_outline_3_to_1(
    small: Path, qtbot: object, mode: str
) -> None:
    """VIS6-05: a selected link was only a 35 % accent glow, 1.7:1 against a frame fill; Tab now
    walks to the links, so the link it is on must show as clearly as a block."""
    window = _open(small, qtbot)
    window.canvas.select(["interface:IF-1"])
    marks = [m for m in _marks(window)["interface:IF-1"] if isinstance(m, QGraphicsPathItem)]
    assert marks
    theme = current_theme()
    for mark in marks:
        pen = mark.pen()
        assert pen.color().alpha() == 255 and pen.widthF() >= 2.0
        for fill in ("bg.surface", "bg.raised", "bg.hover"):  # the paper and the frame fills
            assert contrast(_hex(pen.color()), _hex(theme.color(fill))) >= 3.0, (mode, fill)


def test_the_walked_item_is_solid_and_the_kept_ones_are_dashed(small: Path, qtbot: object) -> None:
    """VIS6-15: PCDU (kept) and OBC (walked) had the same dashed frame; only the status bar
    said which one Enter edits."""
    window = _open(small, qtbot)
    canvas = window.canvas
    assert canvas.walk() == "block:OBC"
    assert canvas.keep_walked() == "block:OBC"
    assert canvas.walk() == "block:PCDU"
    assert canvas.selected == ["block:OBC", "block:PCDU"]
    marks = _marks(window)
    (walked,) = marks["block:PCDU"]
    (kept,) = marks["block:OBC"]
    assert walked.pen().style() == Qt.PenStyle.SolidLine
    assert kept.pen().style() == Qt.PenStyle.DashLine
    # the links too
    while canvas.walked != "interface:IF-1":
        canvas.walk()
    canvas.keep_walked()
    canvas.walk()
    assert canvas.walked == "interface:IF-2"
    on = [m for m in marks_of(window, "interface:IF-2") if isinstance(m, QGraphicsPathItem)]
    off = [m for m in marks_of(window, "interface:IF-1") if isinstance(m, QGraphicsPathItem)]
    assert on and all(m.pen().style() == Qt.PenStyle.SolidLine for m in on)
    assert off and all(m.pen().style() == Qt.PenStyle.DashLine for m in off)


def marks_of(window: BlockEditor, key: str) -> list[QGraphicsRectItem | QGraphicsPathItem]:
    return _marks(window).get(key, [])


def test_a_click_selection_keeps_the_dashed_frame(small: Path, qtbot: object) -> None:
    window = _open(small, qtbot)
    window.canvas.select(["block:OBC", "block:PCDU"])
    for key in ("block:OBC", "block:PCDU"):
        (mark,) = marks_of(window, key)
        assert mark.pen().style() == Qt.PenStyle.DashLine


def test_a_walked_link_into_a_folded_subsystem_says_so(flatsat: Path, qtbot: object) -> None:
    """VIS6-05: the walk reached *28 V power ADCS (PCDU to ADCS)*, whose end is inside the folded
    AOCS: the only mark was a glow on the bundled line; the status bar now says where it is."""
    window = _open(flatsat, qtbot)
    canvas = window.canvas
    said: list[str] = []
    canvas.message.connect(said.append)
    order = canvas.walk_order()
    inside = [k for k in order if k.startswith("interface:") and canvas.folded_end(k[10:])]
    assert inside
    canvas.select([order[order.index(inside[0]) - 1]])
    assert canvas.walk() == inside[0]
    link = canvas.diagram.interface(inside[0][10:])
    assert link is not None
    hidden = link.to_block if canvas.hidden(link.to_block) else link.from_block
    fold = canvas.diagram.fold_of(hidden)
    words = S.SYS_CANVAS_LINK_FOLDED.format(
        name=link.name or link.id, a=link.from_block, b=link.to_block, end=hidden, fold=fold
    )
    assert words in said[-1]
    assert any(isinstance(m, QGraphicsPathItem) for m in marks_of(window, inside[0]))
