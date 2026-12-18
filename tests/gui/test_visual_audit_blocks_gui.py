# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The block diagram findings of the visual audit (VIS-01..05, 19, 20, 24..29): the canvas of the
editor and of the System tab in light and dark, its labels, ports, fit, toolbar and texts."""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import QApplication, QLineEdit, QToolButton

from hds.block_outputs import STATE_STYLE, Rect, Text, drawing, text_width
from hds.block_verify import link_status, verify
from hds.blocks import blocks_path, load_blocks
from hds.gui.block_editor import BlockEditor
from hds.gui.block_editor_base import ElidedLabel
from hds.gui.main_window import MainWindow
from hds.gui.theme import apply_theme
from hds.vocabulary import SHIPPED

EXAMPLES = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples"


def _pump() -> None:
    for _ in range(5):
        QApplication.processEvents()


@pytest.fixture
def dark(qapp: QApplication) -> Iterator[None]:
    apply_theme(qapp, "dark")
    yield
    apply_theme(qapp, "light")


def _flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(EXAMPLES / "flatsat", folder)
    return folder


def _editor(qtbot: object, folder: Path, size: tuple[int, int] = (1280, 736)) -> BlockEditor:
    """The editor of `folder` on the System tab of a Workbench of `size` (Create diagram on a
    folder without one)."""
    window = MainWindow()
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    window.resize(*size)
    window.show()
    editor = window.create_project_diagram(folder)
    assert editor is not None and window.tabs.currentWidget() is window.system
    _pump()
    return editor


def test_the_canvas_takes_the_dark_theme(tmp_path: Path, qtbot: object, dark: None) -> None:
    """VIS-01: the canvas was a white pane in the dark window; the exported drawing stays
    white."""
    del dark
    editor = _editor(qtbot, _flatsat(tmp_path))
    paper = editor.canvas.backgroundBrush().color()
    assert paper.lightness() < 80, paper.name()
    image = editor.canvas.grab().toImage()
    corner = image.pixelColor(4, 4)
    assert corner.lightness() < 80, corner.name()
    assert drawing(load_blocks(blocks_path(tmp_path / "flatsat"))).shapes  # export: not themed


def test_no_line_label_covers_a_block(tmp_path: Path) -> None:
    """VIS-02: in the examples folder labels hid "Payload", "PCDU" and "Battery"."""
    folder = tmp_path / "examples"
    shutil.copytree(EXAMPLES, folder, ignore=shutil.ignore_patterns("project", "flatsat"))
    d = load_blocks(blocks_path(folder))
    for st in (None, link_status(verify(d, []))):
        shapes = drawing(d, st).shapes
        blocks = [s for s in shapes if isinstance(s, Rect) and (s.key or "").startswith("block:")]
        for t in shapes:
            if not (isinstance(t, Text) and (t.key or "").startswith("interface:") and t.back):
                continue
            wide = text_width(t.text, t.size)
            box = QRectF(t.x - wide / 2, t.y - t.size / 2, wide, t.size)
            for b in blocks:
                assert not box.intersects(QRectF(b.x, b.y, b.width, b.height)), (t.text, b.key)


def test_a_problem_is_not_drawn_in_the_red_of_power() -> None:
    """VIS-03: a built power link looked like a problem."""
    problem = QColor(str(STATE_STYLE["problem"][0]))
    for t in SHIPPED.interface_types:  # far apart on the colour wheel from every line colour
        colour = QColor(t.colour)
        if colour.hsvSaturation() < 60:  # a grey has no hue
            continue
        apart = abs(problem.hsvHue() - colour.hsvHue())
        assert min(apart, 360 - apart) >= 25, t.key


def test_fit_shows_the_title(tmp_path: Path, qtbot: object) -> None:
    """VIS-04: after Fit the title of the diagram was cut at the top."""
    editor = _editor(qtbot, _flatsat(tmp_path))
    canvas = editor.canvas
    canvas.fit()
    _pump()
    shown = canvas.mapToScene(canvas.viewport().rect()).boundingRect()
    title = load_blocks(blocks_path(tmp_path / "flatsat")).title
    items = [i for i in canvas.scene().items() if getattr(i, "text", None) == title]
    assert items
    assert shown.contains(items[0].sceneBoundingRect())


def test_the_add_buttons_of_the_block_types_differ(tmp_path: Path, qtbot: object) -> None:
    """VIS-05: Unit, EGSE, GSE and Facility had the same plug icon in the icon-only toolbar."""
    editor = _editor(qtbot, tmp_path)
    images = {
        k: editor.actions_[f"add_{k}"].icon().pixmap(24, 24).toImage()
        for k in ("flight", "egse", "gse", "facility")
    }
    keys = list(images)
    for a in range(len(keys)):
        for b in range(a + 1, len(keys)):
            assert images[keys[a]] != images[keys[b]], (keys[a], keys[b])


def test_a_narrow_editor_keeps_every_button(tmp_path: Path, qtbot: object) -> None:
    """VIS-05: at 900 px "New harness" went into the hidden extension menu."""
    editor = _editor(qtbot, _flatsat(tmp_path))
    editor.window().resize(900, 700)
    _pump()
    editor.fit_toolbar()
    _pump()
    extension = editor.toolbar.findChild(QToolButton, "qt_toolbar_ext_button")
    assert extension is None or not extension.isVisible()
    assert editor.toolbar.widgetForAction(editor.actions_["new_harness"]).isVisible()
    editor.window().resize(1600, 800)
    _pump()
    editor.fit_toolbar()
    assert editor.show_model.maximumWidth() > 10_000  # wide again: the choices are whole


def test_the_editor_opens_within_the_screen(tmp_path: Path, qtbot: object) -> None:
    """VIS-19: the editor opened at 1280 x 800, taller than a 1366 x 768 laptop screen. It is
    on the System tab now, with no window of its own: the Workbench with it fits the screen."""
    window = MainWindow()
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    window.show()
    editor = window.create_project_diagram(tmp_path)
    assert editor is not None and editor.window() is window
    _pump()
    screen = QGuiApplication.primaryScreen().availableGeometry()
    for w in (window, editor):
        assert w.height() <= screen.height() and w.width() <= screen.width()
    need = window.minimumSizeHint()
    assert need.height() <= 768 and need.width() <= 1366


def test_a_long_title_shows_its_start(tmp_path: Path, qtbot: object) -> None:
    """VIS-26: Properties showed the end of a long diagram title."""
    editor = _editor(qtbot, _flatsat(tmp_path))
    editor.canvas.select([])
    _pump()
    titles = [e for e in editor.findChildren(QLineEdit) if e.text() == editor.diagram.title]
    assert titles and all(e.cursorPosition() == 0 for e in titles)


def test_the_status_text_keeps_off_the_edge(tmp_path: Path, qtbot: object) -> None:
    """VIS-27: the counts ran to the right edge of the window."""
    editor = _editor(qtbot, tmp_path)
    assert editor.counts.text()
    right = editor.counts.mapTo(editor, editor.counts.rect().topRight()).x()
    assert editor.width() - 1 - right >= 8, (right, editor.width())


def test_ports_sit_on_their_block_where_their_line_ends(tmp_path: Path, qtbot: object) -> None:
    """VIS-29: a port of OBC was drawn at the CAMERA end of its line, off the OBC box, and
    crowded ports were pushed past the corner of their block."""
    editor = _editor(qtbot, _flatsat(tmp_path))
    canvas = editor.canvas
    assert canvas.ports
    for block, ports in canvas.ports.items():
        b = canvas.diagram.block(block)
        assert b is not None and b.box is not None
        if canvas.hidden(block):  # in a folded frame (AOCS, R59): no port drawn
            assert not canvas.port_places(block)
            continue
        r = QRectF(b.box.x, b.box.y, b.box.width, b.box.height).adjusted(-0.5, -0.5, 0.5, 0.5)
        for name, (pt, _side) in canvas.port_places(block).items():
            assert r.contains(pt), (block, name, pt)
        for port in ports:
            for iid in port.built[:1]:
                entry = canvas._entry(iid, block)
                place = canvas.port_places(block).get(port.connector)
                assert entry is not None and place is not None
                assert (place[0] - entry).manhattanLength() < 1.0, (block, port.connector)


def test_the_system_title_ends_in_an_ellipsis_when_cut(tmp_path: Path, qtbot: object) -> None:
    """VIS-28: the folder in the title of the System tab stopped in the middle of a letter."""
    label = ElidedLabel()
    qtbot.addWidget(label)  # type: ignore[attr-defined]
    label.setText("Flatsat with its EGSE bench (EXAMPLE)  (/a/very/long/folder/name/flatsat)")
    label.resize(120, 30)
    assert label.shown_text().endswith("…") and label.shown_text() != label.text()
    label.resize(2000, 30)
    assert label.shown_text() == label.text()


def test_the_block_check_counts_in_the_singular(tmp_path: Path) -> None:
    """VIS-24: "1 findings"."""
    folder = tmp_path / "p"
    folder.mkdir()
    (folder / "system.blocks.yaml").write_text(
        "format: 1\ntitle: T\nblocks:\n  A: {type: flight}\n  B: {type: flight}\n"
        "interfaces:\n- {id: IF-1, from: A, to: B, name: L, type: data}\n",
        encoding="utf-8",
    )
    text = verify(load_blocks(blocks_path(folder)), []).text()
    assert "1 planned interface," in text and "1 findings" not in text


def test_no_two_actions_share_an_icon() -> None:
    """VIS-25: Import used the Open icon, Devices the Library icon, three Design entries one
    icon, and Align left, Align top and Types… had none."""
    from collections import Counter

    from hds.gui.block_editor_actions import ICONS
    from hds.gui.icons import ICONS as SHAPES
    from hds.gui.window_actions import ACTION_ICONS, TAB_ACTIONS

    block = {k: v for k, v in ICONS.items() if not k.startswith("add_") or k == "add_subsystem"}
    # View > a tab shows the icon of its tab, as the tab bar does (R35): not a command icon
    commands = {k: v for k, v in ACTION_ICONS.items() if k not in TAB_ACTIONS}
    for icons in (commands, block):
        twice = [name for name, n in Counter(icons.values()).items() if n > 1]
        assert not twice, twice
        assert set(icons.values()) <= set(SHAPES)
    assert {"align_left", "align_top", "types"} <= set(ICONS)
