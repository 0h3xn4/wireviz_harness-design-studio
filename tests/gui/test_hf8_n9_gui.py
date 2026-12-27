# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 8, batch N9 (R-HFF-56, R-HFF-57), on the flatsat example and an invented
diagram.

HF8-14 (D10): the Menu key opened the menu of empty ground (where Enter adds a block) while a
block was selected, and Shift+F10 opened nothing; Edit port…, Remove port and Straighten link were
in no menu of the menu bar. The keyboard now opens the menu of the selection, placed at it, and
the Diagram menu holds the port entries (with a chooser of the ports of the selected block) and
Straighten link.

HF8-19 (D1): Export picture… with a name typed without a suffix (`review1` and the A4 PDF type)
replaced the picture of that name with no question: the suffix came after the dialog. The System
tab now asks with its own question.

HF8-21: Highlight > Changed since… named what was removed, never what was renamed, while `blocks
diff` and the review picture said `renamed: TRX -> TRX-A`."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from conftest import make_active  # the conftest of tests/gui (its folder is on sys.path)
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QContextMenuEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QInputDialog, QMenu

from hds.blocks import FILE_NAME, Diagram, load_blocks, save_blocks
from hds.gui import block_editor_actions
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.block_highlight import CHANGED, Highlight

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"

SMALL = """\
format: 1
title: Small (EXAMPLE)
blocks:
  OBC: {type: flight, models: [FM], x: 30, y: 60, width: 150, height: 60}
  PCDU: {type: flight, models: [FM], x: 600, y: 60, width: 150, height: 60}
  Payload: {type: flight, models: [FM], x: 640, y: 300, width: 200, height: 80}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power, route: [[400, 200]]}
- {id: IF-2, from: OBC, to: Payload, name: 28 V power B, type: power}
"""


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


def _open(folder: Path, qtbot: object) -> BlockEditor:
    window = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    window.load()
    window.read_harnesses(force=True)
    window.canvas.ports = window.ports()
    window.resize(1300, 800)
    window.show()
    QApplication.processEvents()
    window.canvas.setFocus()
    return window


def _texts(menu: QMenu | None) -> list[str]:
    assert menu is not None
    return [a.text() for a in menu.actions() if not a.isSeparator()]


def _keyboard_menu(window: BlockEditor) -> QMenu | None:
    """Send the context menu event of the Menu key (its point: the middle of the canvas, over
    empty ground here) and return the menu that opened."""
    canvas = window.canvas
    point = canvas.viewport().rect().center()
    event = QContextMenuEvent(
        QContextMenuEvent.Reason.Keyboard, point, canvas.viewport().mapToGlobal(point)
    )
    QApplication.sendEvent(canvas.viewport(), event)
    return canvas.context_menu


def _close(window: BlockEditor) -> None:
    menu = window.canvas.context_menu
    if menu is not None:
        menu.close()
    QApplication.processEvents()


def _walk_to(window: BlockEditor, qtbot: object, key: str) -> None:
    for _ in range(len(window.canvas.walk_order())):
        make_active(qtbot, window)
        QTest.keyClick(window.canvas, Qt.Key.Key_Tab)
        if window.canvas.selected == [key]:
            return
    raise AssertionError(f"Tab did not reach {key}")


A = S.BLK_ACTIONS


# ---- HF8-14: the keyboard opens the menu of the selection ---------------------------------------
def test_the_menu_key_opens_the_menu_of_the_walked_block(small: Path, qtbot: object) -> None:
    """Fails before the fix: the menu of empty ground (Unit, EGSE, …)."""
    window = _open(small, qtbot)
    _walk_to(window, qtbot, "block:OBC")
    texts = _texts(_keyboard_menu(window))
    assert A["cut"][0] in texts and A["add_port"][0] in texts
    assert A["add_flight"][0] not in texts
    assert window.canvas.selected == ["block:OBC"]  # the selection stays
    # the menu stands at the block, not where the pointer happens to be
    menu = window.canvas.context_menu
    assert menu is not None
    obc = window.canvas.box_of("block:OBC")
    assert obc is not None
    box = window.canvas.mapFromScene(QRectF(obc.x, obc.y, obc.width, obc.height))
    at = window.canvas.viewport().mapFromGlobal(menu.pos())
    assert box.boundingRect().adjusted(-2, -2, 2, 2).contains(at)
    _close(window)


def test_shift_f10_opens_the_menu_of_the_walked_link(small: Path, qtbot: object) -> None:
    """Fails before the fix: Shift+F10 opened nothing."""
    window = _open(small, qtbot)
    _walk_to(window, qtbot, "interface:IF-1")
    make_active(qtbot, window)
    QTest.keyClick(window.canvas, Qt.Key.Key_F10, Qt.KeyboardModifier.ShiftModifier)
    texts = _texts(window.canvas.context_menu)
    assert A["straighten"][0] in texts and A["redundant_pair"][0] in texts
    # Add bend point needs a point of the canvas: it is in the menu of a right-click only
    assert A["add_bend"][0] not in texts
    _close(window)


def test_with_nothing_selected_the_keyboard_opens_the_ground_menu(
    small: Path, qtbot: object
) -> None:
    window = _open(small, qtbot)
    assert window.canvas.selected == []
    texts = _texts(_keyboard_menu(window))
    assert A["add_flight"][0] in texts
    _close(window)


def test_the_diagram_menu_holds_straighten_and_the_port_entries(small: Path, qtbot: object) -> None:
    """Fails before the fix: no entry of the Diagram menu named a port or straighten."""
    window = _open(small, qtbot)
    menu = QMenu()
    window.fill_menu(menu)
    links = window.link_menu
    assert links.menuAction() in menu.actions()
    assert _texts(links) == [
        A[k][0] for k in ("link_pins", "straighten", "redundant_pair", "unpair")
    ]  # Pins of link… (R202)
    ports = window.port_menu
    assert ports.menuAction() in menu.actions()
    assert _texts(ports) == [
        A[k][0] for k in ("add_port", "edit_port", "remove_port", "device_pins")
    ]  # Pins of device… (R155)
    # greyed until a block with ports or a bent link is selected
    window.canvas.select(["block:OBC"])  # a block without a library device: no port
    assert not window.actions_["edit_port"].isEnabled()
    assert not window.actions_["remove_port"].isEnabled()
    window.canvas.select(["interface:IF-1"])
    assert window.actions_["straighten"].isEnabled()
    window.fill_menu(QMenu())  # the Diagram menu opens: it acts on the selection
    window.actions_["straighten"].trigger()
    link = window.diagram.interface("IF-1")
    assert link is not None and not link.route
    # Port and Link: no more lines than before, so it fits a laptop screen (VIS2-11)
    # (32 lines until the seven entries of the Edit menu left it: VIS7-03; 26 with Propose
    # harnesses…, R222)
    assert len([a for a in menu.actions() if not a.isSeparator()]) == 26


def test_edit_port_from_the_diagram_menu_asks_which_port(
    flatsat: Path, qtbot: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = _open(flatsat, qtbot)
    ports = [p.connector for p in window.canvas.ports.get("PCDU", ()) if p.device]
    assert len(ports) > 1
    window.canvas.select(["block:PCDU"])
    assert window.actions_["edit_port"].isEnabled()
    assert window.actions_["remove_port"].isEnabled()
    asked: list[list[str]] = []

    def pick(_parent, _title, _label, items, *_a, **_k):  # type: ignore[no-untyped-def]
        asked.append(list(items))
        return items[1], True

    monkeypatch.setattr(QInputDialog, "getItem", staticmethod(pick))
    edited: list[tuple[str, str]] = []
    window.edit_port = lambda b, c, *_a, **_k: edited.append((b, c))  # type: ignore[method-assign]
    window.fill_menu(QMenu())
    window.actions_["edit_port"].trigger()
    assert asked == [ports] and edited == [("PCDU", ports[1])]
    removed: list[tuple[str, str]] = []
    window.remove_port = lambda b, c: removed.append((b, c)) or True  # type: ignore[method-assign]
    window.actions_["remove_port"].trigger()
    assert removed == [("PCDU", ports[1])]


def test_a_right_click_port_does_not_stay_for_the_diagram_menu(
    flatsat: Path, qtbot: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The port of an earlier right-click is not the one the Diagram menu acts on."""
    window = _open(flatsat, qtbot)
    window.canvas.menu_port = ("PCDU", "J1")
    window.canvas.menu_bend = ("IF-1", 0)
    window.fill_menu(QMenu())
    assert window.canvas.menu_port is None and window.canvas.menu_bend is None


# ---- HF8-19: Export picture asks before it replaces a picture -----------------------------------
def _export(window: BlockEditor, monkeypatch: pytest.MonkeyPatch, typed: Path) -> Path | None:
    monkeypatch.setattr(
        block_editor_actions.QFileDialog,
        "getSaveFileName",
        lambda *_a, **_k: (str(typed), S.BLK_EXPORT_PDF_A4),
    )
    return window.export_picture()


def test_a_bare_name_again_asks_before_the_picture_is_replaced(
    small: Path, qtbot: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Fails before the fix: the second export replaced review1.pdf with no question."""
    window = _open(small, qtbot)
    asked: list[str] = []
    window.ask_replace_picture = lambda p: asked.append(p.name) or False  # type: ignore[method-assign]
    first = _export(window, monkeypatch, small / "review1")
    assert first == small / "review1.pdf" and asked == []
    before = first.read_bytes()
    assert _export(window, monkeypatch, small / "review1") is None
    assert asked == ["review1.pdf"]
    assert first.read_bytes() == before
    assert window.last_message == S.BLK_PICTURE_NOT_REPLACED.format(name="review1.pdf")
    # Replace writes it
    window.ask_replace_picture = lambda p: asked.append(p.name) or True  # type: ignore[method-assign]
    assert _export(window, monkeypatch, small / "review1") == first
    assert asked == ["review1.pdf", "review1.pdf"]


def test_a_typed_suffix_is_asked_by_the_dialog_only(
    small: Path, qtbot: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = _open(small, qtbot)
    (small / "review1.pdf").write_bytes(b"old")
    asked: list[str] = []
    window.ask_replace_picture = lambda p: asked.append(p.name) or False  # type: ignore[method-assign]
    assert _export(window, monkeypatch, small / "review1.pdf") == small / "review1.pdf"
    assert asked == []  # the file dialog asked about the name as typed


# ---- HF8-21: the state line of Changed since… names a rename ------------------------------------
def test_the_changed_since_line_names_the_rename(flatsat: Path, qtbot: object) -> None:
    """Fails before the fix: `Highlight: changed since v1, 1 block and 3 links outlined`."""
    old = load_blocks(flatsat / FILE_NAME)
    new: Diagram = old.rename("TRX", "TRX-A")
    save_blocks(flatsat / FILE_NAME, new)
    window = _open(flatsat, qtbot)
    window.changes_base = ("v1", old)
    window.set_highlight(Highlight(CHANGED, rev="v1"))
    text = window.highlight_text()
    assert text.endswith(S.BLK_HL_RENAMED.format(names="TRX -> TRX-A"))
    assert "removed" not in text
