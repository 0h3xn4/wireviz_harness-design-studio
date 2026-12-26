# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R175 batch K4, from the Windows NVDA run of the check pass: CHKF-14 and A11Y-85
(R-CHKF-14, R-A11Y-85).

CHKF-14: the filter `J1` of Pins of OBC… also matched the far ends (`JTAG-PROBE J1`) of other
connectors, and Export wrote 23 rows as the pins of J1, 14 of them of other connectors. A
filter that names a connector of the device alone lists that connector only, says how many
other rows name it, and `any J1` looks in every column. A11Y-85: after Go to a signal row only
"Selected: wire W1:1." confirmed the place; now the signal and its ends are said. EXAMPLE."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtWidgets import QApplication

from hds.gui import a11y, device_pins_window
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.device_pins_window import filter_connector
from hds.gui.go_to import SIGNAL
from hds.gui.main_window import MainWindow

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def fs(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    return folder


def _open(folder: Path, qtbot: Any) -> BlockEditor:
    editor = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(editor)
    editor.load()
    editor.resize(1400, 900)
    editor.show()
    QApplication.processEvents()
    return editor


# ---- CHKF-14 ---------------------------------------------------------------------------------
def test_a_connector_name_lists_that_connector_only(
    fs: Path, tmp_path: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(device_pins_window, "announce", lambda *_a: None)
    editor = _open(fs, qtbot)
    win = editor.show_device_pins("OBC")
    assert win is not None
    assert filter_connector(win.rows, "j1") == "J1"
    assert filter_connector(win.rows, "J1 3") is None and filter_connector(win.rows, "J") is None
    win.text.setText("J1")
    rows = win.rows_shown()
    assert rows and {r.box_connector for r in rows} == {"J1"}
    note = win.note.text()
    assert note.startswith(f"Only the pins of J1 ({len(rows)} rows). ")
    assert "type \u201cany J1\u201d to list them too" in note  # quoted (VIS8-04)
    win.text.setText("any J1")
    wider = win.rows_shown()
    assert len(wider) > len(rows) and {r.box_connector for r in wider} > {"J1"}
    win.text.setText("J1")
    out = win.export(tmp_path / "obc-j1.csv")
    assert out is not None
    lines = out.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1 + len(rows) and all(line.startswith("J1,") for line in lines[1:])
    title = f"{len(rows)} of {len(win.rows)} rows, only the connector J1"
    assert win.export_title().endswith(title)


# ---- A11Y-85 ---------------------------------------------------------------------------------
def test_go_to_a_signal_says_the_signal_and_its_ends(
    window: MainWindow, fs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert window.open_file(fs / "W104.yml")
    folder, targets = window.go_to_index()
    row = next(t for t in targets if t.kind == SIGNAL and t.name == "+28V_OBC")
    assert row.said == "+28V_OBC: wire W1:1 of W101, PCDU J2 1 to OBC J1 1"
    shown: list[tuple[str, bool]] = []
    show = window.show_message

    def spy(text: str) -> None:
        shown.append((text, a11y.status_said()))
        show(text)

    monkeypatch.setattr(window, "show_message", spy)
    assert window.go_to_target(folder, row)
    assert window.store.path == fs / "W101.yml"
    assert shown[-1] == (row.said, True)  # said aloud, last
    assert all(not said for text, said in shown[:-1])  # the Opened line is shown, not said
    assert window.statusBar().currentMessage() == row.said
    assert S.GO_TO_SIGNAL_SAID.count("{") == 5
