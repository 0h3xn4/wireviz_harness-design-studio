# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The question "Move the pin data too?" of a moved wire end (HF10-04) after the wrong-answer
audit of 6.42.0 (CHKK): a shield, a mate or a loop on the old pin means no offer (CHKK-01, the
shield lost its signal and role), the question says what else is on the new pin (CHKK-02), and
Keep is the default when the library gives the old pin its data (CHKK-03). All values are
EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtWidgets import QApplication

from hds.example_copy import EXAMPLES
from hds.gui import dialogs
from hds.gui import strings as S
from hds.gui.main_window import MainWindow

# X1:4 is the shield pin (SHLD, role shield). The shield of W1 lands on it, and so does the drain
# wire W2:1; moving W2:1 to X1:5 must not take SHLD and the role away from the shield.
SHIELD_S = """\
connectors:
  X1:
    pins: [1, 2, 3, 4, 5, 6]
    pinlabels: [PWR, RTN, SIG, SHLD, '', '']
  X2:
    pins: [1, 2, 3, 4]
cables:
  W1:
    wirecount: 3
    shield: true
  W2:
    wirecount: 1
connections:
  - - X1: [1, 2, 3]
    - W1: [1, 2, 3]
    - X2: [1, 2, 3]
  - - X1: [4]
    - W1: [s]
  - - X1: [4]
    - W2: [1]
    - X2: [4]
"""
SHIELD_ROLE = """\
pins:
  X1:
    "4": {role: shield}
"""
# the same, with the shield landing in the sidecar (shield_pin_a) instead of a WireViz `s`
SIDECAR_YML = SHIELD_S.replace("  - - X1: [4]\n    - W1: [s]\n", "")
SIDECAR_META = """\
wires:
  W1:
    "s": {shield_end_a: pigtail, shield_pin_a: "4"}
pins:
  X1:
    "4": {role: shield}
"""
# X1:3 (SIG) has a pin mate to X3:1 and X1:2 (RTN) a loop to X1:6, besides one wire each
MATE_LOOP = """\
connectors:
  X1:
    pins: [1, 2, 3, 4, 5, 6]
    pinlabels: [PWR, RTN, SIG, '', '', '']
    loops: [[2, 6]]
  X2:
    pins: [1, 2, 3]
  X3:
    pins: [1, 2]
cables:
  W1:
    wirecount: 3
connections:
  - - X1: [1, 2, 3]
    - W1: [1, 2, 3]
    - X2: [1, 2, 3]
  - - X1: [3]
    - -->
    - X3: [1]
"""
# W1:2 already ends on X1:2, which has no name; W1:1 moves there from X1:1 (PWR)
SHARED_NEW = """\
connectors:
  X1:
    pins: [1, 2, 3]
    pinlabels: [PWR, '', '']
  X2:
    pins: [1, 2, 3]
cables:
  W1:
    wirecount: 2
connections:
  - - X1: [1]
    - W1: [1]
    - X2: [1]
  - - X1: [2]
    - W1: [2]
    - X2: [2]
"""


def _open(window: MainWindow, folder: Path, yml: str, meta: str | None = None) -> None:
    path = folder / "h.yml"
    path.write_text(yml, encoding="utf-8")
    if meta:
        (folder / "h.meta.yaml").write_text(meta, encoding="utf-8")
    assert window.open_file(path)


def _asked(window: MainWindow, monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, bool]]:
    asked: list[tuple[str, bool]] = []

    def confirm(text: str, new: str, old: str, *, keep: bool = False) -> bool:
        asked.append((text, keep))
        return True

    monkeypatch.setattr(window.wires, "confirm_pin_data", confirm)
    return asked


@pytest.mark.parametrize(
    ("yml", "meta"),
    [(SHIELD_S, SHIELD_ROLE), (SIDECAR_YML, SIDECAR_META)],
    ids=["wireviz-shield", "sidecar-shield"],
)
def test_a_shield_on_the_old_pin_keeps_its_signal_and_role(
    window: MainWindow,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    qtbot: Any,
    yml: str,
    meta: str,
) -> None:
    _open(window, tmp_path, yml, meta)
    asked = _asked(window, monkeypatch)
    table = window.wires
    assert table.edit_wire(("W2", 1), "From", "X1:5")
    assert table.pin_data_offer(("W2", 1), ("X1", "4"), ("X1", "5")) is None
    for _ in range(3):  # an offer would come once the edit is over (a 0 ms timer)
        QApplication.processEvents()
    assert asked == []
    doc = window.store.doc
    assert doc.signals("X1")["4"] == "SHLD" and "5" not in doc.signals("X1")
    assert doc.meta.pins["X1"]["4"].role == "shield"


def test_a_mate_or_a_loop_on_the_old_pin_means_no_offer(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _open(window, tmp_path, MATE_LOOP)
    monkeypatch.setattr(window.wires, "_offer_pin_data", lambda *args: None)
    table = window.wires
    assert table.edit_wire(("W1", 3), "From", "X1:4")
    assert table.pin_data_offer(("W1", 3), ("X1", "3"), ("X1", "4")) is None  # the mate
    assert table.edit_wire(("W1", 2), "From", "X1:5")
    assert table.pin_data_offer(("W1", 2), ("X1", "2"), ("X1", "5")) is None  # the loop
    assert table.edit_wire(("W1", 1), "From", "X1:4")
    assert table.pin_data_offer(("W1", 1), ("X1", "1"), ("X1", "4")) is not None  # PWR: alone


def test_the_question_says_what_else_is_on_the_new_pin(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, qtbot: Any
) -> None:
    _open(window, tmp_path, SHARED_NEW)
    asked = _asked(window, monkeypatch)
    assert window.wires.edit_wire(("W1", 1), "From", "X1:2")
    qtbot.waitUntil(lambda: bool(asked), timeout=3000)
    text, keep = asked[0]
    assert "W1:2 also ends on X1:2 and is then read as PWR too." in text
    assert "W1:1 also" not in text  # the moved wire is not named as another
    assert not keep  # a plain connector: Move stays the default
    assert text.endswith(S.PIN_DATA_MOVE_TEXT.partition("\n\n")[2].format(new="X1:2"))


def test_no_note_when_nothing_else_is_on_the_new_pin(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, qtbot: Any
) -> None:
    _open(window, tmp_path, SHARED_NEW)
    asked = _asked(window, monkeypatch)
    assert window.wires.edit_wire(("W1", 1), "From", "X1:3")
    qtbot.waitUntil(lambda: bool(asked), timeout=3000)
    text, keep = asked[0]
    assert text == S.PIN_DATA_MOVE_TEXT.format(
        cable="W1", wire=1, new="X1:3", old="X1:1", what="the signal PWR"
    )
    assert not keep


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    out = tmp_path / "flatsat"
    shutil.copytree(EXAMPLES / "flatsat", out)
    return out


def test_keep_is_the_default_when_the_library_gives_the_old_pin_its_data(
    window: MainWindow, flatsat: Path, monkeypatch: pytest.MonkeyPatch, qtbot: Any
) -> None:
    """W203 PCDU_J8 mates the PCDU, whose library entry PCDU:J8 has RTN_BAT on pin 3: the wire
    moves to cavity 2, but the box keeps RTN_BAT on its pin 3 (CHKK-03)."""
    assert window.open_file(flatsat / "W203.yml")
    shown: list[tuple[str, str, str]] = []

    def exec_(box: Any) -> int:
        shown.append((box.text(), box.defaultButton().text(), box.escapeButton().text()))
        return 0

    monkeypatch.setattr(dialogs.MessageBox, "exec", exec_)
    assert window.wires.edit_wire(("W1", 2), "To", "PCDU_J8:2")
    qtbot.waitUntil(lambda: bool(shown), timeout=3000)
    text, default, escape = shown[0]
    assert "The library entry PCDU:J8 gives PCDU_J8:3 this data, and PCDU still has it" in text
    assert default == escape == S.PIN_DATA_MOVE_KEEP.format(old="PCDU_J8:3")
    doc = window.store.doc  # no button clicked: kept
    assert doc.signals("PCDU_J8") == {"1": "+BAT", "3": "RTN_BAT"}


def test_move_stays_the_default_on_a_connector_of_no_library_entry(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, qtbot: Any
) -> None:
    _open(window, tmp_path, SHARED_NEW)
    shown: list[str] = []
    monkeypatch.setattr(
        dialogs.MessageBox, "exec", lambda box: shown.append(box.defaultButton().text()) or 0
    )
    assert window.wires.edit_wire(("W1", 1), "From", "X1:3")
    qtbot.waitUntil(lambda: bool(shown), timeout=3000)
    assert shown == [S.PIN_DATA_MOVE_GO.format(new="X1:3")]


def test_a_library_entry_that_gives_the_pin_nothing_leaves_move_the_default(
    window: MainWindow, flatsat: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`library_sections` of PCDU_J8 has `pin 1` and `pin 3` only: pin 2 has no data of the
    entry. A sidecar with no sections cannot tell, so the entry counts."""
    from dataclasses import replace

    assert window.open_file(flatsat / "W203.yml")
    table = window.wires
    assert table._library_gives("PCDU_J8", "3") == "PCDU:J8"
    assert table._library_gives("PCDU_J8", "2") is None
    doc = window.store.doc
    rec = doc.meta.connectors["PCDU_J8"]
    doc.meta.connectors["PCDU_J8"] = replace(rec, library_sections=())
    assert table._library_gives("PCDU_J8", "2") == "PCDU:J8"
    doc.meta.connectors["PCDU_J8"] = replace(rec, library=None, library_sections=())
    assert table._library_gives("PCDU_J8", "3") is None
