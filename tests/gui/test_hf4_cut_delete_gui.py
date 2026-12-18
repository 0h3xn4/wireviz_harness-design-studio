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
    assert message.startswith("Cut BOB and 2 links (IF-13, IF-14). Paste brings back the blocks")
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
