# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Roadmap R167, words that YAML reads as something else (Workbench part, R-YAML-06 to
R-YAML-08).

When the Workbench opens a harness whose files write such words (a relay label `NO`, a pin
`010`), it shows one note that lists them, with *Quote them* and *Not now*: never a block, the
file is open behind it either way. *Quote them* writes the same files with those words in quotes
(a pin `010` as `10`) and nothing else changed, keeps the files before as `.bak`, and is one undo
step. *Not now* changes nothing, and Check lists the words as `yaml-reads-as`. EXAMPLE data
only."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtWidgets import QMessageBox

from hds.drc import run_drc
from hds.gui import commands, file_commands
from hds.gui.dialogs import MessageBox, document_view
from hds.gui.main_window import MainWindow
from hds.gui.yaml_words_note import MAX_LINES, ask_quote_words, words_lines
from hds.yaml_words import harness_words

RELAY = """\
connectors:
  X1:
    pinlabels: [COM, NO, NC, A, B]
  X2:
    pins: [01, 02, 010, 4, 5]
cables:
  W1:
    wirecount: 5
connections:
  - - X1: [1, 2, 3, 4, 5]
    - W1: [1, 2, 3, 4, 5]
    - X2: [01, 02, 010, 4, 5]
"""
SIDECAR = "connectors:\n  X1: {part_id: 0123}\n"


@pytest.fixture
def relay(tmp_path: Path) -> Path:
    path = tmp_path / "relay.yml"
    path.write_text(RELAY, encoding="utf-8")
    path.with_name("relay.meta.yaml").write_text(SIDECAR, encoding="utf-8")
    return path


def _answer(monkeypatch: pytest.MonkeyPatch, answer: bool) -> list[tuple[str, int, bool]]:
    asked: list[tuple[str, int, bool]] = []

    def ask(_parent: object, name: str, words: list[object], read_only: bool) -> bool:
        asked.append((name, len(words), read_only))
        return answer

    monkeypatch.setattr(file_commands, "ask_quote_words", ask)
    return asked


# ---- R-YAML-06: Quote them --------------------------------------------------------------------
def test_quote_them_writes_the_quotes_keeps_bak_and_is_one_undo_step(
    window: MainWindow, relay: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked = _answer(monkeypatch, True)
    assert window.open_file(relay)
    assert asked == [("relay.yml", 4, False)]
    yml = relay.read_text(encoding="utf-8")
    assert yml == RELAY.replace("COM, NO,", "COM, 'NO',").replace(" 010,", " 10,")
    assert relay.with_name("relay.meta.yaml").read_text(encoding="utf-8") == SIDECAR.replace(
        "0123", "'0123'"
    )
    assert relay.with_name("relay.yml.bak").read_text(encoding="utf-8") == RELAY
    assert relay.with_name("relay.meta.yaml.bak").read_text(encoding="utf-8") == SIDECAR
    store = window.store
    assert store.doc.signals("X1")["2"] == "NO"
    assert store.is_saved and store.yaml_words == ()
    assert "Quoted 4 words in relay.yml" in window.statusBar().currentMessage()  # VIS8-10
    assert store.undo_stack.count() == 1
    store.undo_stack.undo()  # the document as it was read before, not saved
    assert "2" not in store.doc.signals("X1") or store.doc.signals("X1")["2"] != "NO"
    assert not store.is_saved


def test_the_quoted_file_draws_the_label_and_the_pin(
    window: MainWindow, relay: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _answer(monkeypatch, True)
    window.open_file(relay)
    view = document_view(window.store, None)
    assert view.connector("X1").signals["2"] == "NO"
    assert "10" in view.connector("X2").pins
    assert not [f for f in run_drc(view).findings if f.rule_id == "yaml-reads-as"]


def test_quote_them_keeps_the_line_ends_of_a_windows_file(
    window: MainWindow, relay: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    relay.write_bytes(RELAY.replace("\n", "\r\n").encode("utf-8"))
    _answer(monkeypatch, True)
    window.open_file(relay)
    want = RELAY.replace("COM, NO,", "COM, 'NO',").replace(" 010,", " 10,")
    assert relay.read_bytes() == want.replace("\n", "\r\n").encode("utf-8")


# ---- R-YAML-07: Not now, a read-only file, a file without such words ---------------------------
def test_not_now_changes_nothing_and_check_lists_the_words(
    window: MainWindow, relay: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked = _answer(monkeypatch, False)
    assert window.open_file(relay)
    assert len(asked) == 1
    assert relay.read_text(encoding="utf-8") == RELAY
    assert not relay.with_name("relay.yml.bak").exists()
    assert window.store.undo_stack.count() == 0 and window.store.is_saved
    view = document_view(window.store, None)
    found = [f.target for f in run_drc(view).findings if f.rule_id == "yaml-reads-as"]
    assert sorted(found) == ["X1", "X1", "X2", "X2"]


def test_a_read_only_file_gets_the_note_without_quote_them(
    window: MainWindow, relay: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(commands, "can_write", lambda *_files: False)
    asked = _answer(monkeypatch, False)
    window.open_file(relay)
    assert asked == [("relay.yml", 4, True)]
    assert relay.read_text(encoding="utf-8") == RELAY


def test_a_file_without_such_words_asks_nothing(
    window: MainWindow, relay: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    relay.write_text(RELAY.replace("COM, NO,", "COM, 'NO',").replace("010", "10"), "utf-8")
    relay.with_name("relay.meta.yaml").write_text("connectors:\n  X1: {part_id: P1}\n", "utf-8")
    asked = _answer(monkeypatch, True)
    window.open_file(relay)
    assert asked == []


def test_a_save_notes_the_words_of_the_file_written(
    window: MainWindow, relay: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """After Not now and a save, the file holds the words as the file wrote them, in quotes
    (R175, CHKF-04: before, it held `false` and the contact name NO was gone); the pin `010`
    is written as the pin 8 that the harness used. No word is left to note."""
    _answer(monkeypatch, False)
    window.open_file(relay)
    window.store.save()
    assert "pinlabels: [COM, 'NO', NC, A, B]" in relay.read_text(encoding="utf-8")
    assert "'0123'" in relay.with_name("relay.meta.yaml").read_text(encoding="utf-8")
    assert window.store.yaml_words == ()


# ---- R-YAML-08: the note -----------------------------------------------------------------------
def _clicking(text: str | None, seen: list[list[str]]) -> object:
    def run(box: QMessageBox) -> int:
        seen.append([b.text() for b in box.buttons()])
        for b in box.buttons():
            if b.text() == text:
                b.click()
        return 0

    return run


def test_the_note_lists_the_words_and_offers_quote_them(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[list[str]] = []
    texts: list[str] = []
    monkeypatch.setattr(MessageBox, "exec", _clicking("&Quote them", seen))
    monkeypatch.setattr(MessageBox, "setText", lambda box, t: texts.append(t))
    words = harness_words(RELAY, "relay.yml")
    assert ask_quote_words(window, "relay.yml", words, False)
    assert seen == [["&Quote them", "Not now"]]
    # short: Quote them writes the quotes (VIS8-10)
    assert "X1 pinlabels: NO is read as false; Quote them writes 'NO'</td>" in texts[0]
    monkeypatch.setattr(MessageBox, "exec", _clicking("Not now", seen))
    assert not ask_quote_words(window, "relay.yml", words, False)


def test_the_note_of_a_read_only_file_has_ok_only(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[list[str]] = []
    monkeypatch.setattr(MessageBox, "exec", _clicking("OK", seen))
    assert not ask_quote_words(window, "relay.yml", harness_words(RELAY), True)
    assert seen == [["OK"]]


def test_the_note_lists_at_most_a_dozen_words() -> None:
    text = "connectors:\n  X1:\n    pinlabels: [" + ", ".join(["NO"] * 20) + "]\n"
    lines = words_lines(harness_words(text)).splitlines()
    assert len(lines) == MAX_LINES + 1
    assert lines[-1] == "… and 8 more (Check lists them all)"
