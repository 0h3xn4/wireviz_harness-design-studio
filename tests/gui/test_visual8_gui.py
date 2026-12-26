# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 8 (roadmap R192, fixes under R194): the windows of the Workbench. Each test fails
before its fix. The project is the flatsat example (EXAMPLE data).

- VIS8-01: at the start width the state line of the System tab cut its middle, where the failed
  tests and, with a highlight on, the problem counts are.
- VIS8-02: on the dark canvas the boundary frame and its subsystem name were drawn in the accent
  of the light paper, 2.9:1 against the frame fill."""

from __future__ import annotations

import re
import shutil
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication

from hds.adapter import load_harness
from hds.block_outputs import FRAME_FILLS, MARK, item_key
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.block_canvas_items import TextItem, screen
from hds.gui.block_highlight import BOUNDARY, NOT_BUILT, Highlight
from hds.gui.theme import apply_theme
from hds.ods import write_plan

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"
TABLE = "urn:oasis:names:tc:opendocument:xmlns:table:1.0"
TEXT = "urn:oasis:names:tc:opendocument:xmlns:text:1.0"
OFFICE = "urn:oasis:names:tc:opendocument:xmlns:office:1.0"


@pytest.fixture
def fs(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    return folder


def _fill(path: Path, result: str) -> None:
    """Write `result` into the Result cell of every test row of the sheet Test, as a person
    does in LibreOffice."""
    with zipfile.ZipFile(path) as z:
        items = [(i, z.read(i.filename)) for i in z.infolist()]
    xml = dict((i.filename, d) for i, d in items)["content.xml"].decode("utf-8")
    for prefix, uri in re.findall(r'xmlns:([\w-]+)="([^"]+)"', xml):
        ET.register_namespace(prefix, uri)
    root = ET.fromstring(xml)
    sheet = next(t for t in root.iter(f"{{{TABLE}}}table") if t.get(f"{{{TABLE}}}name") == "Test")
    for row in sheet.iter(f"{{{TABLE}}}table-row"):
        cells = [c for c in row if c.tag == f"{{{TABLE}}}table-cell"]
        if len(cells) > 7 and "".join(cells[6].itertext()) in ("continuity", "isolation"):
            cells[7].set(f"{{{OFFICE}}}value-type", "string")
            ET.SubElement(cells[7], f"{{{TEXT}}}p").text = result
    new = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    with zipfile.ZipFile(path, "w") as z:
        for info, data in items:
            z.writestr(info, new if info.filename == "content.xml" else data)


def _editor(folder: Path, qtbot: object, width: int = 1280) -> BlockEditor:
    window = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    window.load()
    window.resize(width, 800)
    window.show()
    QApplication.processEvents()
    return window


# ---- VIS8-01 -----------------------------------------------------------------------------------
@pytest.mark.parametrize("width", [1280, 1366])
def test_the_state_line_keeps_the_failed_tests_and_the_problems_at_the_start_width(
    fs: Path, qtbot: object, width: int
) -> None:
    for name, result in (("W101", "PASS"), ("W102", "FAIL")):
        write_plan(load_harness(fs / f"{name}.yml"), fs / f"{name}.ods")
        _fill(fs / f"{name}.ods", result)
    editor = _editor(fs, qtbot, width)
    editor.show_model.setCurrentIndex(editor.show_model.findData(""))
    editor.set_open_harness("W101.yml")
    editor.set_highlight(Highlight(NOT_BUILT))
    qtbot.waitUntil(lambda: "to fill in" in editor.counts.text(), timeout=20000)  # type: ignore[attr-defined]
    editor._update_head()
    QApplication.processEvents()
    label = editor.counts
    shown = label.shown_text()
    assert "…" not in shown, shown
    assert re.search(r"Tests: [1-9]\d* failed, \d+ passed", shown), shown
    assert re.search(r"\d+ errors?, \d+ warnings?", shown), shown
    assert shown.startswith(S.SYS_STATE_SAVED), shown
    assert editor.highlight_text() in label.text()  # gives way first, but stays in the text
    assert label.text() in label.toolTip()
    assert editor.tests_line in label.toolTip()  # whole, with the plans not counted
    assert "not exported" in editor.tests_line and "not exported" not in label.text()


# ---- VIS8-02 -----------------------------------------------------------------------------------
def _contrast(a: QColor, b: QColor) -> float:
    def lum(c: QColor) -> float:
        def ch(v: float) -> float:
            return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

        return 0.2126 * ch(c.redF()) + 0.7152 * ch(c.greenF()) + 0.0722 * ch(c.blueF())

    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_the_boundary_name_reads_on_the_frame_fill_in_both_themes(
    fs: Path, qtbot: object, qapp: QApplication, mode: str
) -> None:
    apply_theme(qapp, mode)
    try:
        editor = _editor(fs, qtbot)
        editor.set_highlight(Highlight(BOUNDARY, subsystem="Payload"))
        QApplication.processEvents()
        names = [
            item
            for item in editor.canvas.scene().items()
            if isinstance(item, TextItem) and item.text == "Payload"
        ]
        assert names, "the name of the boundary frame"
        for fill in FRAME_FILLS:
            for item in names:
                assert _contrast(item.colour, screen(fill)) >= 4.5, (mode, item.colour.name())
        frame = editor.canvas._items[item_key("subsystem", "Payload")][0]
        stroke = frame.pen().color()  # type: ignore[attr-defined]
        assert _contrast(stroke, screen(FRAME_FILLS[1])) >= 3.0, stroke.name()
        assert screen(MARK).name() == (MARK if mode == "light" else "#4c8dff")
    finally:
        apply_theme(qapp, "light")
