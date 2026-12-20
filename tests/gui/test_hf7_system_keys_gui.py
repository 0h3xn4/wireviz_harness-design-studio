# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 7, batch L5: the System tab by keyboard.

- HF7-10 (R-HFF-31): Esc in "Change the other files too?" after a rename is **Cancel**: the
  rename is taken back and nothing is written; *Only here* stays a button of its own. The same
  for each rename that asks it (a link, a port, a connector of a harness, a requirement ID).
- HF7-11 (R-HFF-32): Tab walks the links after the blocks, and Ctrl+Space keeps the walked item
  in the selection, so two blocks are linked and two links paired without a mouse.
- HF7-13 (R-HFF-33): Export picture… with a name typed without a suffix writes the file type of
  the chosen filter (the A4 PDF filter: an A4 PDF).
- HF7-23 (R-HFF-33): after Create diagram the keys go to the canvas, and the toolbar box *Type of
  a new link* does not change its value with an arrow key.
EXAMPLE data only (the flatsat, tests/fixtures/inline and invented diagrams)."""

from __future__ import annotations

import re
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest
from conftest import make_active  # the conftest of tests/gui (its folder is on sys.path)
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit, QMessageBox, QWidget

from hds.blocks import FILE_NAME, load_blocks
from hds.gui import block_editor_actions
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.carry_dialog import ask_carry
from hds.gui.main_window import MainWindow
from hds.gui.requirements_dialog import RequirementsDialog
from hds.meta import load_meta
from hds.project_rename import Plan, plan_device

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"
INLINE = Path(__file__).resolve().parents[1] / "fixtures" / "inline"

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


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


@pytest.fixture
def small(tmp_path: Path) -> Path:
    folder = tmp_path / "small"
    folder.mkdir()
    (folder / FILE_NAME).write_text(SMALL, encoding="utf-8")
    return folder


class Asked:
    """A stand-in for the question: records each question and answers `answer`."""

    def __init__(self, answer: bool | None) -> None:
        self.answer = answer
        self.asked: list[tuple[str, ...]] = []

    def __call__(self, *args: object) -> bool | None:
        self.asked.append(tuple(str(a) for a in args if not isinstance(a, Plan)))
        return self.answer


def _files(folder: Path) -> dict[str, bytes]:
    """Every file of the project folder, by its path in it."""
    return {
        str(p.relative_to(folder)): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()
    }


def _editor(folder: Path, qtbot: object) -> BlockEditor:
    editor = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(editor)  # type: ignore[attr-defined]
    editor.load()
    editor.read_harnesses(force=True)
    editor.canvas.ports = editor.ports()
    return editor


def _answer_box(monkeypatch: pytest.MonkeyPatch, press: Callable[[QMessageBox], None]) -> list[str]:
    """Answer the next message box with `press` (shown, so that Esc finds its escape button, but
    without an event loop of its own); returns the texts of its buttons."""
    seen: list[str] = []

    def answer(box: QMessageBox) -> int:
        box.show()
        seen[:] = [b.text().replace("&", "") for b in box.buttons()]
        press(box)
        box.hide()
        return 0

    monkeypatch.setattr(QMessageBox, "exec", answer)
    return seen


def _esc(box: QMessageBox) -> None:
    QTest.keyClick(box, Qt.Key.Key_Escape)


# ---- HF7-10: Esc in the carry question cancels the rename ---------------------------------------
def test_esc_after_a_block_rename_takes_it_back_and_writes_nothing(
    flatsat: Path, qtbot: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The audit case: OBC of the flatsat renamed OBC2 (6 sidecars name it), then Esc."""
    editor = _editor(flatsat, qtbot)
    before = _files(flatsat)
    editor.canvas.select(["block:OBC"])
    QApplication.processEvents()
    field = editor.properties.block_name
    field.setText("OBC2")
    buttons = _answer_box(monkeypatch, _esc)
    field.editingFinished.emit()
    assert S.CARRY_ONLY in buttons and S.CARRY_GO in buttons and len(buttons) == 3
    assert editor.diagram.block("OBC") is not None
    assert editor.diagram.block("OBC2") is None
    assert load_blocks(flatsat / FILE_NAME).block("OBC") is not None
    assert _files(flatsat) == before  # no sidecar, no diagram, no .bak written
    assert editor.undo_stack.count() == 0
    assert field.text() == "OBC"  # the field shows the name the block keeps
    assert editor.last_message == S.CARRY_CANCELLED.format(old="OBC")


def test_the_question_answers_cancel_only_here_and_change_them_too(
    flatsat: Path, qtbot: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    parent = QWidget()
    qtbot.addWidget(parent)  # type: ignore[attr-defined]
    plan = plan_device(flatsat, "OBC", "OBC2")
    assert not plan.empty

    def click(text: str) -> Callable[[QMessageBox], None]:
        def press(box: QMessageBox) -> None:
            button = next(b for b in box.buttons() if b.text().replace("&", "") == text)
            button.click()

        return press

    _answer_box(monkeypatch, _esc)
    assert ask_carry(parent, plan, "OBC", "OBC2", "why") is None
    _answer_box(monkeypatch, click(S.CARRY_ONLY))
    assert ask_carry(parent, plan, "OBC", "OBC2", "why") is False
    _answer_box(monkeypatch, click(S.CARRY_GO))
    assert ask_carry(parent, plan, "OBC", "OBC2", "why") is True
    # a change that is on disk already (Save as): no Cancel, Esc leaves the other files
    buttons = _answer_box(monkeypatch, _esc)
    assert ask_carry(parent, plan, "OBC", "OBC2", "why", cancel=False) is False
    assert len(buttons) == 2


def test_cancel_after_a_link_rename_keeps_its_name(flatsat: Path, qtbot: object) -> None:
    for f in flatsat.glob("*.meta.yaml"):  # tied by interface names only
        f.write_text(re.sub(r"\n  implements: \[[^\]]*\]", "", f.read_text("utf-8")), "utf-8")
    editor = _editor(flatsat, qtbot)
    before = _files(flatsat)
    asked = Asked(None)
    editor.ask_carry = asked  # type: ignore[method-assign]
    editor.canvas.select(["interface:IF-8"])
    QApplication.processEvents()
    editor.properties.if_name.setText("RS422 TM/TC nominal")
    editor.properties.if_name.editingFinished.emit()
    assert asked.asked
    link = editor.diagram.interface("IF-8")
    assert link is not None and link.name == "RS422 TM/TC"
    assert editor.properties.if_name.text() == "RS422 TM/TC"
    assert _files(flatsat) == before
    assert editor.last_message == S.CARRY_CANCELLED.format(old="RS422 TM/TC")


def test_cancel_after_a_port_rename_keeps_the_port(flatsat: Path, qtbot: object) -> None:
    editor = _editor(flatsat, qtbot)
    editor.ask_make_library = lambda _f: True  # type: ignore[method-assign]
    before = _files(flatsat)
    editor.ask_carry = Asked(None)  # type: ignore[method-assign]
    assert editor.edit_port("PCDU", "J2", name="J2A") is None
    assert _files(flatsat) == before
    assert editor.last_message == S.CARRY_CANCELLED.format(old="J2")


def _rename_connector(window: MainWindow, old: str, new: str) -> None:
    from hds.gui.commands import conn_id

    window.store.select([conn_id(old)])
    QApplication.processEvents()
    editor = window.inspector.editors["id"]
    assert isinstance(editor, QLineEdit)
    editor.setText(new)
    editor.setModified(True)
    editor.editingFinished.emit()


def test_cancel_after_a_connector_rename_takes_it_back(window: MainWindow, tmp_path: Path) -> None:
    project = tmp_path / "inline"
    shutil.copytree(INLINE, project)
    window.ask_carry = Asked(None)  # type: ignore[method-assign]
    assert window.open_file(project / "W010.yml")
    _rename_connector(window, "P5", "P6")
    assert "P5" in window.store.doc.connectors and "P6" not in window.store.doc.connectors
    assert window.store.is_saved
    assert window.statusBar().currentMessage() == S.CARRY_CANCELLED.format(old="P5")
    rec = load_meta(project / "W011.meta.yaml").connectors["J5"]
    assert (rec.mates_harness, rec.mates_connector) == ("W010", "P5")


def test_cancel_after_a_requirement_rename_writes_nothing(
    window: MainWindow, flatsat: Path
) -> None:
    window.open_file(flatsat / "W102.yml")
    dialog = window.show_requirements()
    assert isinstance(dialog, RequirementsDialog)
    QApplication.processEvents()
    before = _files(flatsat)
    rows = [list(r) for r in dialog.rows]
    dialog.ask_carry = Asked(None)  # type: ignore[method-assign]
    row = [r[0] for r in dialog.rows].index("REQ-FS-010")
    assert not dialog.edit(row, 0, "REQ-FS-012")
    assert dialog.rows == rows
    assert _files(flatsat) == before
    assert dialog.outcome.text() == S.REQS_CARRY_CANCELLED.format(rid="REQ-FS-010")


# ---- HF7-11: two blocks and two links selected by keyboard --------------------------------------
def _open(folder: Path, qtbot: object) -> BlockEditor:
    window = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    window.load()
    window.resize(1300, 800)
    window.show()
    QApplication.processEvents()
    window.canvas.setFocus()
    return window


def _key(window: BlockEditor, qtbot: object, key: Qt.Key, mods: Qt.KeyboardModifier) -> None:
    make_active(qtbot, window)  # right before the key: on Windows another process may take it
    QTest.keyClick(window.canvas, key, mods)


TAB = (Qt.Key.Key_Tab, Qt.KeyboardModifier.NoModifier)
KEEP = (Qt.Key.Key_Space, Qt.KeyboardModifier.ControlModifier)
LINK = (
    Qt.Key.Key_L,
    Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier,
)


def test_tab_ctrl_space_tab_and_ctrl_shift_l_add_one_link(small: Path, qtbot: object) -> None:
    window = _open(small, qtbot)
    _key(window, qtbot, *TAB)
    assert window.canvas.selected == ["block:OBC"]
    _key(window, qtbot, *KEEP)
    assert window.last_message == S.BLK_KEPT.format(name="OBC", n=1)
    _key(window, qtbot, *TAB)
    assert window.canvas.selected == ["block:OBC", "block:PCDU"]
    assert window.last_message == S.BLK_WALKED_WITH.format(name="PCDU", at=2, of=5, n=2)
    _key(window, qtbot, *LINK)
    new = window.diagram.interface("IF-3")
    assert new is not None and (new.from_block, new.to_block) == ("OBC", "PCDU")
    assert len(window.diagram.interfaces) == 3


def test_tab_walks_the_links_after_the_blocks_and_then_moves_on(small: Path, qtbot: object) -> None:
    window = _open(small, qtbot)
    seen = []
    for _ in range(5):
        _key(window, qtbot, *TAB)
        seen.append(window.canvas.selected)
    assert seen == [
        ["block:OBC"],
        ["block:PCDU"],
        ["block:Payload"],
        ["interface:IF-1"],
        ["interface:IF-2"],
    ]
    assert window.canvas.hasFocus()
    _key(window, qtbot, *TAB)  # after the last item the focus moves on (A11Y-05)
    QApplication.processEvents()
    assert not window.canvas.hasFocus()
    name = S.SYS_CANVAS_LINK.format(name="28 V power B", a="OBC", b="Payload")
    assert window.last_message == S.SYS_LEFT_LAST.format(name=name)


def test_two_links_become_a_redundant_pair_by_keyboard(small: Path, qtbot: object) -> None:
    window = _open(small, qtbot)
    for _ in range(4):
        _key(window, qtbot, *TAB)
    link = S.SYS_CANVAS_LINK.format(name="28 V power", a="OBC", b="PCDU")
    assert window.last_message == S.BLK_WALKED_LINK.format(name=link, at=4, of=5)
    _key(window, qtbot, *KEEP)
    _key(window, qtbot, *TAB)
    assert window.canvas.selected == ["interface:IF-1", "interface:IF-2"]
    act = window.actions_["redundant_pair"]
    assert act.isEnabled()
    act.trigger()
    assert "IF-2" in window.diagram.redundant_partners("IF-1")


def test_ctrl_space_again_takes_the_item_out_and_esc_starts_again(
    small: Path, qtbot: object
) -> None:
    window = _open(small, qtbot)
    _key(window, qtbot, *TAB)
    _key(window, qtbot, *KEEP)
    _key(window, qtbot, *TAB)
    _key(window, qtbot, *KEEP)
    assert window.canvas.kept == ["block:OBC", "block:PCDU"]
    _key(window, qtbot, *KEEP)  # on a kept item: out of the selection
    assert window.canvas.selected == ["block:OBC"]
    assert window.last_message == S.BLK_UNKEPT.format(name="PCDU", n=1)
    _key(window, qtbot, *TAB)  # goes on from PCDU
    assert window.canvas.selected == ["block:OBC", "block:Payload"]
    _key(window, qtbot, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier)
    assert window.canvas.selected == []
    _key(window, qtbot, *TAB)  # Esc, then Tab: the first block, alone
    assert window.canvas.selected == ["block:OBC"]
    window.canvas.select(["block:PCDU"])  # a click: the keyboard selection starts again
    assert window.canvas.kept == [] and window.canvas.walked is None


def test_ctrl_space_keeps_a_clicked_block_and_says_when_nothing_is_selected(
    small: Path, qtbot: object
) -> None:
    window = _open(small, qtbot)
    _key(window, qtbot, *KEEP)
    assert window.last_message == S.BLK_KEEP_NONE
    window.canvas.select(["block:PCDU"])
    _key(window, qtbot, *KEEP)
    _key(window, qtbot, *TAB)
    assert window.canvas.selected == ["block:PCDU", "block:Payload"]


def test_the_refusals_name_the_keyboard_way(small: Path, qtbot: object) -> None:
    window = _open(small, qtbot)
    window.canvas.select(["block:OBC"])
    assert "Ctrl+Space" in window.actions_["link_selected"].toolTip()
    assert window.link_selected() is None
    assert "Ctrl+Space" in window.last_message and "Ctrl+click" in window.last_message
    assert not window.mark_redundant()
    assert "Ctrl+Space" in window.last_message and "Ctrl+click" in window.last_message
    window.canvas.select([])  # the keys are the description while nothing is selected
    assert "Ctrl+Space" in window.canvas.accessibleDescription()
    keep = window.actions_["keep_selected"]
    assert keep.shortcut().toString() == "Ctrl+Space"
    assert keep.shortcutContext() == Qt.ShortcutContext.WidgetWithChildrenShortcut


# ---- HF7-13: a bare name gets the suffix of the chosen filter -----------------------------------
@pytest.mark.parametrize(
    ("picked", "suffix", "paper"),
    [
        (S.BLK_EXPORT_PDF_A4, ".pdf", "A4"),
        (S.BLK_EXPORT_PDF_A3, ".pdf", "A3"),
        (S.BLK_EXPORT_PNG, ".png", None),
        (S.BLK_EXPORT_SVG, ".svg", None),
    ],
)
def test_a_bare_picture_name_gets_the_suffix_of_the_chosen_filter(
    small: Path,
    qtbot: object,
    monkeypatch: pytest.MonkeyPatch,
    picked: str,
    suffix: str,
    paper: str | None,
) -> None:
    window = _editor(small, qtbot)
    monkeypatch.setattr(
        block_editor_actions.QFileDialog,
        "getSaveFileName",
        lambda *_a, **_k: (str(small / "review_board"), picked),
    )
    out = window.export_picture()
    assert out == small / f"review_board{suffix}"
    assert out.is_file()
    assert not (small / "review_board.svg").exists() or suffix == ".svg"
    if paper is not None:
        assert f"({paper} landscape" in window.last_message


def test_a_typed_suffix_still_wins_over_the_filter(
    small: Path, qtbot: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = _editor(small, qtbot)
    monkeypatch.setattr(
        block_editor_actions.QFileDialog,
        "getSaveFileName",
        lambda *_a, **_k: (str(small / "board.png"), S.BLK_EXPORT_PDF_A4),
    )
    assert window.export_picture() == small / "board.png"


# ---- HF7-23: after Create diagram the keys go to the canvas -------------------------------------
def test_create_diagram_puts_the_focus_on_the_canvas(
    window: MainWindow, tmp_path: Path, qtbot: object
) -> None:
    folder = tmp_path / "new"
    folder.mkdir()
    assert window.open_project(folder)
    window.tabs.setCurrentWidget(window.system)
    window.system.note_button.setFocus()
    QApplication.processEvents()
    assert window.system.create_diagram()
    editor = window.system.editor
    assert editor is not None
    QApplication.processEvents()
    assert window.focusWidget() is editor.canvas


def test_an_arrow_key_does_not_change_the_type_of_a_new_link(small: Path, qtbot: object) -> None:
    window = _open(small, qtbot)
    box = window.link_type
    box.setCurrentIndex(0)
    before = box.currentData()
    for key in (Qt.Key.Key_Down, Qt.Key.Key_Up, Qt.Key.Key_End):
        QTest.keyClick(box, key)
        box.hidePopup()
    assert box.currentData() == before
