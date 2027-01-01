# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 10, batch C (the System tab redesign Burki said yes to, D1 and D3): one bar less
on the System tab (VIS10-02), the diagram opens at a readable zoom (VIS10-03), a head line of
short pairs (VIS10-19) and dark blocks on the dark canvas, the exports unchanged (VIS10-09).
EXAMPLE data (the flatsat example), not a real design."""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QGraphicsPathItem

from hds.block_outputs import BLOCK_STYLE, INK, MUTED, svg
from hds.blocks import load_blocks
from hds.gui.block_canvas_items import KEY, dark_block, screen
from hds.gui.block_canvas_view import OPEN_FLOOR
from hds.gui.main_window import MainWindow
from hds.gui.theme import apply_theme, current_theme
from hds.ods import results_short

ROOT = Path(__file__).resolve().parents[2]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


@pytest.fixture
def dark(qapp: QApplication) -> Iterator[None]:
    apply_theme(qapp, "dark")
    yield
    apply_theme(qapp, "light")


def _system(window: MainWindow, flatsat: Path, qtbot: object) -> None:
    assert window.open_file(flatsat / "W104.yml")
    window.tabs.setCurrentWidget(window.system)
    editor = window.system.editor
    assert editor is not None
    qtbot.waitUntil(editor.canvas.isVisible)  # type: ignore[attr-defined]
    QApplication.processEvents()


# ---- VIS10-02 -----------------------------------------------------------------------------------
def test_the_system_tab_has_its_tools_in_the_tab_bar_and_no_toolbar(
    window: MainWindow, flatsat: Path, qtbot: object
) -> None:
    _system(window, flatsat, qtbot)
    assert not window.toolbar.isVisible()  # one bar less above the diagram
    corner = window.tab_corner
    assert corner.tools.isVisible() and not window.filter_box.isVisible()
    buttons = corner.buttons()
    assert [b.defaultAction() for b in buttons] == [
        window.actions_[k] for k in ("undo", "redo", "check")
    ]
    for b in buttons:  # named for a screen reader; Check with its text, as on the toolbar
        assert b.isVisible() and b.accessibleName()
    assert buttons[2].toolButtonStyle() == buttons[2].toolButtonStyle().ToolButtonTextBesideIcon
    # the tools sit right of the last tab, inside the tabs
    bar = window.tabs.tabBar()
    last = bar.mapTo(window.tabs, bar.tabRect(bar.count() - 1).topRight()).x()
    assert corner.tools.mapTo(window.tabs, buttons[0].pos()).x() > last
    # the Undo of the corner takes back an edit of the diagram
    editor = window.system.editor
    assert editor is not None
    assert window._undo_stack() is editor.undo_stack
    # back on the Harness tab the toolbar and the Show box are there again, the tools not
    window.tabs.setCurrentWidget(window.harness_page)
    QApplication.processEvents()
    assert window.toolbar.isVisible() and window.filter_box.isVisible()
    assert not corner.tools.isVisible()


def test_the_system_tab_gives_the_canvas_the_height_of_the_toolbar(
    window: MainWindow, flatsat: Path, qtbot: object
) -> None:
    assert window.open_file(flatsat / "W104.yml")
    QApplication.processEvents()
    toolbar = window.toolbar.height()
    above = window.tabs.mapTo(window, window.tabs.rect().topLeft()).y()
    _system(window, flatsat, qtbot)
    assert window.tabs.mapTo(window, window.tabs.rect().topLeft()).y() <= above - toolbar + 1


# ---- VIS10-03 -----------------------------------------------------------------------------------
def test_the_diagram_opens_at_a_readable_zoom_and_fit_shows_it_all(
    window: MainWindow, flatsat: Path, qtbot: object
) -> None:
    window.resize(1366, 728)  # a laptop
    _system(window, flatsat, qtbot)
    editor = window.system.editor
    assert editor is not None
    canvas = editor.canvas
    canvas.fit()
    QApplication.processEvents()
    assert OPEN_FLOOR <= canvas.zoom() <= 1.0
    # the opening fit leaves the legend out: it lies below what the fit shows
    shown = canvas.fit_rect()
    legend = [
        i.sceneBoundingRect()
        for i in canvas.scene().items()
        if i.parentItem() is None
        and i.data(KEY) is None
        and getattr(i, "text", "") == "power simulator"
    ]
    assert legend and all(r.top() >= shown.bottom() for r in legend)
    # the title stays in (VIS-04)
    title = load_blocks(flatsat / "system.blocks.yaml").title
    titles = [i for i in canvas.scene().items() if getattr(i, "text", None) == title]
    assert titles and shown.contains(titles[0].sceneBoundingRect())
    # Fit to window shows the whole drawing, legend too, at whatever zoom it takes
    window.actions_["fit"].trigger()
    QApplication.processEvents()
    seen = canvas.mapToScene(canvas.viewport().rect()).boundingRect()
    assert all(seen.contains(r) for r in legend)
    assert canvas.zoom() < OPEN_FLOOR


def test_a_small_diagram_still_opens_whole(
    window: MainWindow, flatsat: Path, qtbot: object
) -> None:
    _system(window, flatsat, qtbot)  # 1440 x 900: the flatsat blocks fit above the floor
    editor = window.system.editor
    assert editor is not None
    canvas = editor.canvas
    canvas.fit()
    QApplication.processEvents()
    seen = canvas.mapToScene(canvas.viewport().rect()).boundingRect()
    assert canvas.zoom() >= OPEN_FLOOR
    assert seen.adjusted(-1, -1, 1, 1).contains(canvas.fit_rect())


# ---- VIS10-19 -----------------------------------------------------------------------------------
def test_the_head_line_is_short_pairs_with_the_details_in_the_tooltip(
    window: MainWindow, flatsat: Path, qtbot: object
) -> None:
    _system(window, flatsat, qtbot)
    editor = window.system.editor
    assert editor is not None
    qtbot.waitUntil(lambda: "links built" in editor.counts.text(), timeout=15_000)  # type: ignore[attr-defined]
    text = editor.counts.text()
    assert text.startswith("Saved · 0 errors · 0 warnings · links built ")
    assert " done, " not in text  # the whole sentence is in the tooltip
    assert "Links: " in editor.counts.toolTip() and " open, " in editor.counts.toolTip()


def test_the_short_test_results_keep_a_failed_test_first() -> None:
    assert results_short([]) == ""

    class _R:  # the fields `results_short` reads
        def __init__(self, passed: int, failed: int, total: int, judged: bool = True) -> None:
            self.counted, self.judged, self.total = True, judged, total
            self.passed, self.failed, self.written = passed, failed, passed + failed

    assert results_short([_R(16, 0, 16)]) == "tests passed 16 of 16"  # type: ignore[list-item]
    assert results_short([_R(12, 1, 40)]) == "tests failed 1, passed 12 of 40"  # type: ignore[list-item]
    rows = [_R(12, 0, 40, judged=False)]
    assert results_short(rows) == "test rows filled in 12 of 40"  # type: ignore[arg-type]


# ---- VIS10-09 -----------------------------------------------------------------------------------
def test_dark_blocks_keep_their_hue_and_readable_texts(dark: None) -> None:
    del dark
    tokens = current_theme().tokens

    def lum(c: QColor) -> float:
        def ch(v: float) -> float:
            return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

        return 0.2126 * ch(c.redF()) + 0.7152 * ch(c.greenF()) + 0.0722 * ch(c.blueF())

    def contrast(a: QColor, b: QColor) -> float:
        hi, lo = sorted((lum(a), lum(b)), reverse=True)
        return (hi + 0.05) / (lo + 0.05)

    surface = QColor(tokens["bg.surface"])
    for kind, (fill, stroke) in BLOCK_STYLE.items():
        shown = screen(fill, "block:X", fill=True)
        assert shown.lightnessF() < 0.3, kind  # no light patch on the dark paper
        assert abs(shown.hslHueF() - QColor(fill).hslHueF()) < 0.02, kind  # the type's hue
        name = screen(INK, "block:X")
        second = screen(MUTED, "block:X")
        assert contrast(name, shown) >= 7.0, kind
        assert contrast(second, shown) >= 4.5, kind
        edge = screen(stroke, "block:X")
        assert contrast(edge, shown) >= 3.0 and contrast(edge, surface) >= 3.0, kind
    # a swatch of the legend (no key) looks as the blocks do
    fill, stroke = BLOCK_STYLE["egse"]
    assert screen(fill, None, fill=True) == dark_block(fill, True)


def test_dark_blocks_on_the_canvas_and_unchanged_exports(
    flatsat: Path, qtbot: object, dark: None
) -> None:
    del dark
    from hds.gui.block_editor import BlockEditor

    editor = BlockEditor(flatsat, lock_files=False)
    qtbot.addWidget(editor)  # type: ignore[attr-defined]
    editor.load()
    editor.show()
    QApplication.processEvents()
    diagram = load_blocks(flatsat / "system.blocks.yaml")
    fill = diagram.types.block_type("obc").fill
    (box, *_) = [i for i in editor.canvas.items_of("block:OBC") if isinstance(i, QGraphicsPathItem)]
    assert box.brush().color() == dark_block(fill, True)
    # the exported picture keeps the colours of the file (light paper, the type fills)
    picture = svg(diagram)
    assert fill in picture and dark_block(fill, True).name() not in picture
