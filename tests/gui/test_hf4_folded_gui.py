# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The System tab with a folded subsystem after the human factors audit HF4 (batch H5):
- HF4-12: a link of a bundle line to a folded box has no line of its own (`has` is False), a
  highlighted link behind the folded frame lights the bundle line and the box, and a click on
  the bundle line selects all the links it draws (its tooltip names them).
- HF4-11: the side panel of a block shows its link sums split by the drawn direction.
- HF4-04: the side panel names a line found in a name that holds another line too.
Each test fails on 6.31.0. All values are EXAMPLE data."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QPainterPath
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QGraphicsPathItem

from hds.blocks import FILE_NAME
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.block_highlight import REQUIREMENT, Highlight

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def fs(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    return folder


def _open(folder: Path, qtbot: object) -> BlockEditor:
    editor = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(editor)  # type: ignore[attr-defined]
    editor.load()
    editor.resize(1400, 900)
    editor.show()
    QApplication.processEvents()
    return editor


def _line(editor: BlockEditor, key: str) -> QGraphicsPathItem:
    items = [i for i in editor.canvas.items_of(key) if isinstance(i, QGraphicsPathItem)]
    assert items, key
    return items[0]


def test_a_bundle_line_selects_and_names_all_its_links(fs: Path, qtbot: object) -> None:
    """Fails on 6.31.0: a click selected IF-3 alone (a Delete took one link of two)."""
    editor = _open(fs, qtbot)
    canvas = editor.canvas
    assert canvas.has("interface:IF-3") and not canvas.has("interface:IF-4")
    line = _line(editor, "interface:IF-3")
    assert line.toolTip() == S.BLK_BUNDLE_TIP.format(n=2, ids="IF-3, IF-4")
    path: QPainterPath = line.path()
    canvas.centerOn(path.pointAtPercent(0.5))
    QApplication.processEvents()
    spot = canvas.mapFromScene(path.pointAtPercent(0.5))
    assert canvas.key_at(canvas.mapToScene(spot)) == "interface:IF-3"
    QTest.mouseClick(canvas.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(spot))
    QApplication.processEvents()
    assert canvas.selected == ["interface:IF-3", "interface:IF-4"]


def test_a_lit_link_behind_a_folded_frame_is_not_faint(fs: Path, qtbot: object) -> None:
    """Fails on 6.31.0: the highlight lit IF-4, which has no line, and drew all else faint."""
    path = fs / FILE_NAME
    text = path.read_text(encoding="utf-8")
    old = "- {id: IF-4, from: PCDU, to: RW1, name: 28 V power wheel, type: power, reqs: [REQ-FS-010"
    assert old in text
    path.write_text(text.replace(old, old + ", REQ-X-99"), encoding="utf-8")
    editor = _open(fs, qtbot)
    editor.set_highlight(Highlight(REQUIREMENT, requirement="REQ-X-99"))
    QApplication.processEvents()
    canvas = editor.canvas
    assert not canvas.is_faint("interface:IF-3")  # the bundle line that draws IF-4
    assert not canvas.is_faint("subsystem:AOCS")
    assert canvas.is_faint("interface:IF-1")


def test_the_side_panel_splits_the_link_sums_by_direction(fs: Path, qtbot: object) -> None:
    editor = _open(fs, qtbot)
    editor.canvas.select(["block:PCDU"])
    QApplication.processEvents()
    assert editor.properties.block_link_sums.text() == (
        "Power: from PCDU at least 30.7 W over 5 links; to PCDU to fill in over 2 links"
    )


def test_the_side_panel_names_a_line_counted_for_a_shared_name(fs: Path, qtbot: object) -> None:
    types = fs / "config" / "types.json"
    data = json.loads(types.read_text(encoding="utf-8"))
    data["interface_types"]["power"]["lines"] = ["+28V", "RTN"]
    types.write_text(json.dumps(data), encoding="utf-8")
    w103 = fs / "W103.yml"
    text = w103.read_text(encoding="utf-8").replace("RTN_CAM", "+28V_RTN")
    text = text.replace("PCDU_J4: [1, 3]", "PCDU_J4: [3]").replace("W1: [1, 2]", "W1: [2]")
    w103.write_text(text.replace("CAMERA_J1: [1, 3]", "CAMERA_J1: [3]"), encoding="utf-8")
    editor = _open(fs, qtbot)
    editor.canvas.select(["interface:IF-5"])
    QApplication.processEvents()
    shown = editor.properties.if_lines.text()
    assert "W103: RTN found; missing +28V" in shown
    assert S.BLK_CARRIES_SHARED.format(line="RTN", signal="+28V_RTN") in shown
