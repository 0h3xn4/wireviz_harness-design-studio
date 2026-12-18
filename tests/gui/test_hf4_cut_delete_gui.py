# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""HF4 batch H3: Cut of a block on the System tab asks Delete's question about links that
harnesses build and names what Paste will not bring back (HF4-03); Delete and Cut name a link
that loses its redundant pair (HF4-16).

All values are EXAMPLE data (the flatsat example), not a real design."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from hds.blocks import FILE_NAME
from hds.example_copy import EXAMPLES
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.main_window import MainWindow


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    root = tmp_path / "flatsat"
    shutil.copytree(EXAMPLES / "flatsat", root)
    return root


def _editor(window: MainWindow, folder: Path) -> BlockEditor:
    assert window.open_project(folder)
    editor = window.system.editor
    assert editor is not None
    return editor


def test_cut_of_a_block_with_built_links_asks_first(window: MainWindow, flatsat: Path) -> None:
    editor = _editor(window, flatsat)
    plan = (flatsat / FILE_NAME).read_text(encoding="utf-8")
    asked: list[tuple[dict[str, list[str]], list[str], bool]] = []

    def keep(built: dict[str, list[str]], lost: list[str] = [], cut: bool = False) -> bool:  # noqa: B006
        asked.append((built, list(lost), cut))
        return False

    editor.ask_delete_built = keep  # type: ignore[method-assign]
    editor.canvas.select(["block:BOB"])
    assert editor.cut() == 0
    assert len(asked) == 1
    built, lost, cut = asked[0]
    assert cut and set(built) == {"IF-13", "IF-14"}
    assert lost == [S.SYS_PAIR_LOST.format(id="IF-12", pair="IF-14")]
    assert editor.diagram.block("BOB") is not None
    assert (flatsat / FILE_NAME).read_text(encoding="utf-8") == plan
    assert editor.last_message == S.SYS_CUT_KEPT


def test_cut_names_the_links_that_paste_does_not_bring_back(
    window: MainWindow, flatsat: Path
) -> None:
    editor = _editor(window, flatsat)
    editor.ask_delete_built = lambda *_a, **_k: True  # type: ignore[method-assign]
    editor.canvas.select(["block:BOB"])
    assert editor.cut() == 1
    assert editor.diagram.block("BOB") is None
    message = editor.last_message
    assert message.startswith("Cut BOB and 2 links (IF-13, IF-14). Paste brings them back with")
    assert "IF-12 is no longer marked as redundant (its pair IF-14 goes)." in message
    assert "Copied" not in message


def test_cut_of_a_block_without_links_says_cut(window: MainWindow, flatsat: Path) -> None:
    editor = _editor(window, flatsat)
    editor.ask_delete_built = lambda *_a, **_k: pytest.fail("asked")  # type: ignore[method-assign]
    name = editor.add_block("unit")
    assert name is not None
    editor.canvas.select([f"block:{name}"])
    assert editor.cut() == 1
    assert editor.last_message == S.SYS_CUT_DONE.format(what=name)


def test_delete_of_one_link_of_a_pair_names_the_other(window: MainWindow, flatsat: Path) -> None:
    editor = _editor(window, flatsat)
    asked: list[list[str]] = []

    def go(built: dict[str, list[str]], lost: list[str] = [], cut: bool = False) -> bool:  # noqa: B006
        asked.append(list(lost))
        return True

    editor.ask_delete_built = go  # type: ignore[method-assign]
    editor.canvas.select(["interface:IF-12"])
    assert editor.delete_selection() == 1
    line = S.SYS_PAIR_LOST.format(id="IF-14", pair="IF-12")
    assert asked == [[line]]
    assert editor.last_message == S.SYS_DELETED.format(n=1) + " " + line
    assert editor.diagram.interface("IF-14").redundant_with is None  # type: ignore[union-attr]


# ---- R87: Paste after Cut brings the links back, with their ids -------------------------------
def test_paste_after_cut_brings_the_links_back_in_one_undo_step(
    window: MainWindow, flatsat: Path
) -> None:
    editor = _editor(window, flatsat)
    editor.ask_delete_built = lambda *_a, **_k: True  # type: ignore[method-assign]
    before = editor.diagram
    editor.canvas.select(["block:BOB"])
    assert editor.cut() == 1
    assert editor.diagram.interface("IF-13") is None
    assert editor.paste() == ["BOB"]
    d = editor.diagram
    for iid in ("IF-13", "IF-14"):
        link, was = d.interface(iid), before.interface(iid)
        assert link is not None and was is not None
        assert (link.from_block, link.to_block, link.reqs) == (
            was.from_block,
            was.to_block,
            was.reqs,
        )
    assert d.redundant_partners("IF-12") == ("IF-14",)
    assert d.block("BOB").subsystem == "EGSE bench"  # type: ignore[union-attr]
    assert editor.last_message == (
        "Pasted 1 item. Links back with their IDs: IF-13, IF-14. "
        "IF-14 and IF-12 are marked as redundant again."
    )
    # written at once, and one Ctrl+Z takes the whole paste back
    assert "IF-13" in (flatsat / FILE_NAME).read_text(encoding="utf-8")
    editor.undo_stack.undo()
    assert editor.diagram.block("BOB") is None and editor.diagram.interface("IF-13") is None


def test_paste_after_cut_names_a_link_whose_block_is_gone(
    window: MainWindow, flatsat: Path
) -> None:
    editor = _editor(window, flatsat)
    editor.ask_delete_built = lambda *_a, **_k: True  # type: ignore[method-assign]
    editor.canvas.select(["block:BOB"])
    assert editor.cut() == 1
    editor.canvas.select(["block:BATSIM"])
    assert editor.delete_selection() == 1
    assert editor.paste() == ["BOB"]
    assert editor.diagram.interface("IF-13") is None
    assert editor.diagram.interface("IF-14") is not None
    assert (
        "Not back, a block at the other end is no longer in the diagram: IF-13 (BATSIM is gone)."
        in (editor.last_message)
    )


def test_paste_of_a_copy_keeps_todays_behaviour(window: MainWindow, flatsat: Path) -> None:
    editor = _editor(window, flatsat)
    count = len(editor.diagram.interfaces)
    editor.canvas.select(["block:BOB"])
    assert editor.copy() == 1
    assert editor.paste() == ["BOB 2"]
    assert len(editor.diagram.interfaces) == count
    assert editor.last_message == S.BLK_PASTED.format(n=1, s="")


def test_cut_of_a_frame_takes_what_it_holds_and_paste_moves_it_back(
    window: MainWindow, flatsat: Path
) -> None:
    editor = _editor(window, flatsat)
    editor.ask_delete_built = lambda *_a, **_k: True  # type: ignore[method-assign]
    before = editor.diagram
    inside = set(before.inside("EGSE bench"))
    editor.canvas.select(["subsystem:EGSE bench"])
    assert editor.cut() == 1 + len(inside)
    assert not inside & editor.diagram.names()  # no block of the frame stays behind
    assert editor.last_message.startswith(
        f"Cut EGSE bench (and the {len(inside)} items in it) and "
    )
    editor.paste()
    d = editor.diagram
    assert d.names() == before.names()  # no "SAS 2": the paste is a move, not a copy
    assert {i.id for i in d.interfaces} == {i.id for i in before.interfaces}
