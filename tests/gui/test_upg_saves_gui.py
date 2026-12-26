# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R191 upgrade check, UPG-02 (R-UPG-04, R-UPG-05): a Save with no change since the file was
opened or saved writes nothing. It wrote the `.yml` again in the layout of the Workbench (one
set per wire, block style, inline comments gone), so Git showed a file that nobody changed. The
first save after a real edit still writes the whole file, as before."""

from __future__ import annotations

from pathlib import Path

import pytest

from hds.gui import strings as S
from hds.gui.main_window import MainWindow

HAND = """\
# Bench harness, written by hand
connectors:
  J1: {pincount: 2}   # bench side
  J2: {pincount: 2}
cables:
  W1: {wirecount: 2}
connections:
  -
    - J1: [1-2]
    - W1: [1-2]
    - J2: [1-2]
"""


@pytest.fixture
def hand(tmp_path: Path) -> Path:
    path = tmp_path / "hand.yml"
    path.write_text(HAND, encoding="utf-8")
    return path


def _bak(path: Path) -> Path:
    return path.with_name(path.name + ".bak")


def test_a_save_with_no_change_writes_nothing_and_says_so(window: MainWindow, hand: Path) -> None:
    assert window.open_file(hand)
    assert window.save()
    assert hand.read_text(encoding="utf-8") == HAND  # comments, flow style and the set stay
    assert not _bak(hand).exists()
    assert window.statusBar().currentMessage() == S.NOTHING_TO_SAVE.format(name="hand.yml")
    assert window.store.is_saved


def test_the_first_save_after_an_edit_writes_the_file(window: MainWindow, hand: Path) -> None:
    assert window.open_file(hand)
    window.store.apply("colour", lambda d: d.set_wire("W1", 1, colour="BU") or True)
    assert window.save()
    assert hand.read_text(encoding="utf-8") != HAND
    assert _bak(hand).read_text(encoding="utf-8") == HAND
    assert window.statusBar().currentMessage().startswith("Saved hand.yml")
    written = hand.read_bytes()
    assert window.save()  # and the reflex Ctrl+S after it writes nothing again
    assert hand.read_bytes() == written


def test_an_edit_taken_back_with_undo_is_no_change(window: MainWindow, hand: Path) -> None:
    assert window.open_file(hand)
    window.store.apply("colour", lambda d: d.set_wire("W1", 1, colour="BU") or True)
    window.store.undo_stack.undo()
    assert window.save()
    assert hand.read_text(encoding="utf-8") == HAND
    assert window.statusBar().currentMessage() == S.NOTHING_TO_SAVE.format(name="hand.yml")


def test_an_edit_still_in_progress_is_saved(window: MainWindow, hand: Path) -> None:
    """A label typed in place on the canvas, or a move, is put in at the save (R109, PR 822)."""
    assert window.open_file(hand)
    store = window.store
    store.set_pending(lambda: store.apply("colour", lambda d: d.set_wire("W1", 2, colour="RD")))
    assert window.save()
    assert hand.read_text(encoding="utf-8") != HAND
    assert window.statusBar().currentMessage().startswith("Saved hand.yml")


def test_a_file_changed_on_disk_is_not_passed_over(
    window: MainWindow, hand: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With no change here, but another program wrote the file: Save asks, as before."""
    assert window.open_file(hand)
    other = HAND.replace("J2: {pincount: 2}", "J2: {pincount: 3}")
    hand.write_text(other, encoding="utf-8")
    asked: list[Path] = []

    def ask(path: Path) -> bool:
        asked.append(path)
        return False

    monkeypatch.setattr(window, "ask_overwrite", ask)
    # the window asks to reload when it is activated (Windows does at once): keep this one
    monkeypatch.setattr(window, "ask_reload", lambda _path: False)
    window.save()
    assert asked == [hand]
    assert hand.read_text(encoding="utf-8") == other


def test_keep_mine_then_save_writes_mine(window: MainWindow, hand: Path) -> None:
    """Keep mine takes the disk as seen but the document is not what it holds: Save writes."""
    assert window.open_file(hand)
    hand.write_text(HAND.replace("J2: {pincount: 2}", "J2: {pincount: 3}"), encoding="utf-8")
    window.ask_reload = lambda _path: False  # type: ignore[method-assign]
    assert not window.check_disk()
    assert window.save()
    assert "pincount: 3" not in hand.read_text(encoding="utf-8")
    assert window.statusBar().currentMessage().startswith("Saved hand.yml")


def test_a_file_gone_from_the_disk_is_written_again(window: MainWindow, hand: Path) -> None:
    assert window.open_file(hand)
    hand.unlink()
    assert not window.check_disk()  # says it is no longer on disk
    assert window.save()
    assert hand.is_file()
    assert window.statusBar().currentMessage().startswith("Saved hand.yml")
