# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Fixes of the AIT day walk on 6.41.1 (R238, audit HF10) in the Workbench: the Export window
opens at once while Graphviz `dot` does not answer (HF10-02), the head of the System tab counts
the values that only the printed plan can take apart (HF10-03) and keeps the count before the
open harness when it is short (HF10-05), and a wire end moved on the Wires tab offers to take
the signal name and the pin data of its old pin along (HF10-04, nothing moves without a yes).
All values are EXAMPLE data."""

from __future__ import annotations

import shutil
import threading
import time
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtWidgets import QApplication

from hds import dot_limit
from hds import provenance as prov
from hds.example_copy import EXAMPLES
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.block_editor_head import FILL_PART, OPEN_PART, head_shorter
from hds.gui.export_dialog import folder_state
from hds.gui.main_window import MainWindow
from hds.open_values import read_open_values

FLATSAT = EXAMPLES / "flatsat"


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    out = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, out)
    return out


# ---- HF10-02: a dot that does not answer does not freeze the Export window --------------------
def test_the_export_window_opens_at_once_while_dot_does_not_answer(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("power_lead.yml", "power_lead.meta.yaml"):
        shutil.copy(EXAMPLES / name, tmp_path / name)
    assert window.open_file(tmp_path / "power_lead.yml")
    dialog = window.show_export()
    out = tmp_path / "out"
    dialog.folder.edit.setText(str(out))
    monkeypatch.setattr(dialog, "confirm", lambda *args: True)
    assert dialog.export(wait=True)  # a provenance file to check
    dialog.close()
    # now dot hangs on `dot -V`, and the version is not known yet
    release, calls = threading.Event(), []  # type: ignore[var-annotated]

    def hung(cmd: list[str], seconds: float) -> Any:
        calls.append(seconds)
        release.wait(10)
        raise dot_limit.DotStopped(seconds)

    monkeypatch.setattr(prov, "_versions", {})
    monkeypatch.setattr(prov, "_reading", False)
    monkeypatch.setattr(prov.dot_limit, "run_limited", hung)
    try:
        start = time.monotonic()
        state = folder_state(window.store, out, window.config_dir)
        dialog = window.show_export()
        QApplication.processEvents()
        assert time.monotonic() - start < 1.0  # it froze about 75 s (HF10-02)
        assert dialog.isVisible()
        assert state.startswith(S.OUTPUTS_CURRENT.split("{")[0])  # no Graphviz said: unknown
        assert len(calls) == 1  # one `dot -V`, in the background
    finally:
        release.set()


# ---- HF10-03 and HF10-05: the values to fill in in the head -----------------------------------
def _open(folder: Path, qtbot: Any) -> BlockEditor:
    editor = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(editor)
    editor.load()
    editor.show()
    editor.show_model.setCurrentIndex(editor.show_model.findData(""))
    QApplication.processEvents()
    return editor


def test_the_head_counts_the_values_on_the_printed_plan_apart(flatsat: Path, qtbot: Any) -> None:
    found = read_open_values(flatsat)
    assert (found.values, found.on_paper) == (0, 3)
    editor = _open(flatsat, qtbot)
    want = S.BLK_TO_FILL[1].format(n=0) + " " + S.BLK_TO_FILL_PAPER.format(n=3)
    qtbot.waitUntil(lambda: want in editor.counts.text(), timeout=30000)
    assert want == "0 values to fill in (3 on the printed plan)"
    assert "printed plan" in editor.counts.toolTip()  # the tooltip says which they are


def test_a_short_head_drops_the_open_harness_before_the_count() -> None:
    parts = [("Saved", 0), ("13 values to fill in", FILL_PART), ("Open harness: W203", OPEN_PART)]
    shorter = head_shorter(parts)
    assert shorter[0] == "Saved · 13 values to fill in"  # the open harness goes first
    assert shorter[-1] == "Saved"


# ---- HF10-04: a moved wire end offers to take the pin data along ---------------------------------
def _w203(window: MainWindow, flatsat: Path) -> None:
    assert window.open_file(flatsat / "W203.yml")
    doc = window.store.doc
    assert doc.signals("PCDU_J8") == {"1": "+BAT", "3": "RTN_BAT"}
    assert (doc.wire("W1", 2).to_connector, str(doc.wire("W1", 2).to_pin)) == ("PCDU_J8", "3")


def test_moving_a_wire_end_offers_to_move_the_pin_data(
    window: MainWindow, flatsat: Path, monkeypatch: pytest.MonkeyPatch, qtbot: Any
) -> None:
    _w203(window, flatsat)
    asked: list[str] = []
    table = window.wires
    monkeypatch.setattr(
        table, "confirm_pin_data", lambda text, new, old, **_: asked.append(text) or True
    )
    assert table.edit_wire(("W1", 2), "To", "PCDU_J8:2")
    qtbot.waitUntil(lambda: bool(asked), timeout=3000)  # asked once the edit is over
    assert asked[0].startswith("W1:2 now ends on PCDU_J8:2. PCDU_J8:3 keeps the signal RTN_BAT")
    assert "role" in asked[0] and "level" in asked[0]
    doc = window.store.doc
    assert doc.signals("PCDU_J8") == {"1": "+BAT", "2": "RTN_BAT"}
    pins = doc.meta.pins["PCDU_J8"]
    assert "3" not in pins and pins["2"].role == "return" and pins["2"].level == "0V"
    assert window.statusBar().currentMessage().startswith("Moved the signal RTN_BAT")
    assert window.store.undo_stack.undoText() == "Move the pin data of PCDU_J8:3 to PCDU_J8:2"
    window.store.undo_stack.undo()  # the move of the pin data is a step of its own
    doc = window.store.doc
    assert doc.signals("PCDU_J8") == {"1": "+BAT", "3": "RTN_BAT"}
    assert str(doc.wire("W1", 2).to_pin) == "2"


def test_keep_leaves_the_pin_data_and_says_where_it_is(
    window: MainWindow, flatsat: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _w203(window, flatsat)
    table = window.wires
    monkeypatch.setattr(table, "_offer_pin_data", lambda *args: None)  # asked by the test
    assert table.edit_wire(("W1", 2), "To", "PCDU_J8:2")
    monkeypatch.setattr(table, "confirm_pin_data", lambda *args, **_: False)
    assert not table.ask_pin_data(("W1", 2), ("PCDU_J8", "3"), ("PCDU_J8", "2"))
    doc = window.store.doc
    assert doc.signals("PCDU_J8") == {"1": "+BAT", "3": "RTN_BAT"}  # nothing automatic
    assert window.statusBar().currentMessage().startswith("PCDU_J8:3 keeps the signal RTN_BAT")


def test_no_offer_when_the_new_pin_has_data_or_the_old_pin_a_wire(
    window: MainWindow, flatsat: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _w203(window, flatsat)
    table = window.wires
    key, old = ("W1", 2), ("PCDU_J8", "3")
    assert table.pin_data_offer(key, old, ("PCDU_J8", "2")) is None  # W1:2 is still on pin 3
    monkeypatch.setattr(table, "_offer_pin_data", lambda *args: None)
    assert table.edit_wire(key, "To", "PCDU_J8:2")
    assert table.pin_data_offer(key, old, ("PCDU_J8", "2")) is not None
    assert table.pin_data_offer(key, old, ("PCDU_J8", "1")) is None  # +BAT: data of its own
    other = next(c for c in window.store.doc.connectors if c != "PCDU_J8")
    assert table.pin_data_offer(key, old, (other, "1")) is None  # another connector
