# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The Export window after a change of the change register only (HF8-08; R-HFF-53): it says how
many cells that people typed into the plan besides the test results it carried over, and names
the typed cells it did not carry with the kept copy. On a copy of the flatsat example."""

from __future__ import annotations

import re
import shutil
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from hds.export import export_harness
from hds.gui import strings as S
from hds.gui.main_window import MainWindow

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"
needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")
SV003 = "- version: SV003\n  date: '2026-12-20'\n  by: EXAMPLE\n  text: typo fix (EXAMPLE)\n"
# as tests/test_hf8_register_plan.py: Workmanship Done of row 6, joint locations of rows 8, 16
BENCH = {(6, 5): "done", (8, 4): "200 mm from PCDU_J7", (16, 4): "at 200 mm"}
NS = {
    "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
}


def _q(prefix: str, name: str) -> str:
    return f"{{{NS[prefix]}}}{name}"


def set_cells(path: Path, sheet: str, cells: dict[tuple[int, int], str]) -> None:
    """Type `cells` ((row, column) from 1, as the sheet shows them) into the sheet `sheet` of
    the plan, as a person does in LibreOffice."""
    with zipfile.ZipFile(path) as z:
        items = [(i, z.read(i.filename)) for i in z.infolist()]
    xml = dict((i.filename, d) for i, d in items)["content.xml"].decode("utf-8")
    for prefix, uri in re.findall(r'xmlns:([\w-]+)="([^"]+)"', xml):
        ET.register_namespace(prefix, uri)
    root = ET.fromstring(xml)
    table = next(t for t in root.iter(_q("table", "table")) if t.get(_q("table", "name")) == sheet)
    rows = list(table.iter(_q("table", "table-row")))
    tags = (_q("table", "table-cell"), _q("table", "covered-table-cell"))
    for (r, c), text in cells.items():
        while len(rows) < r:  # a row under the last one of the plan
            rows.append(ET.SubElement(table, _q("table", "table-row")))
        row = rows[r - 1]
        assert row.get(_q("table", "number-rows-repeated")) is None
        for cell in [x for x in row if x.tag in tags]:  # one element per cell
            n = int(cell.attrib.pop(_q("table", "number-columns-repeated"), "1"))
            at = list(row).index(cell)
            for k in range(1, n):
                row.insert(at + k, ET.fromstring(ET.tostring(cell)))
        own = [x for x in row if x.tag in tags]
        while len(own) < c:
            own.append(ET.SubElement(row, _q("table", "table-cell")))
        cell = own[c - 1]
        for child in list(cell):
            cell.remove(child)
        cell.set(_q("office", "value-type"), "string")
        ET.SubElement(cell, _q("text", "p")).text = text
    new = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    with zipfile.ZipFile(path, "w") as z:
        for info, data in items:
            z.writestr(info, new if info.filename == "content.xml" else data)


@needs_dot
def test_the_window_names_the_cells_carried_and_not_carried(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    export_harness(folder / "W201.yml", folder / "out", config_dir=folder / "config")
    plan = folder / "out" / "W201.ods"
    set_cells(plan, "Workmanship", {**BENCH, (7, 6): "see bench log 12"})
    side = folder / "W201.meta.yaml"
    side.write_text(side.read_text(encoding="utf-8").replace("layout:\n", f"{SV003}layout:\n", 1))
    assert window.open_file(folder / "W201.yml")
    dialog = window.show_export()
    dialog.folder.edit.setText(str(folder / "out"))
    asked: list[object] = []
    monkeypatch.setattr(dialog, "confirm", lambda *args: asked.append(args) or True)
    result = dialog.export(wait=True)
    assert result is not None and result.plan_problems == [] and not asked
    text = dialog.outcome.text()
    assert S.EXPORT_PLAN_CARRIED_CELLS.format(name="W201.ods", n=3, sheets="Workmanship 3") in text
    assert "0 written test result" not in text
    assert result.kept is not None
    copy = result.kept.name
    assert S.EXPORT_NOT_CARRIED.format(n=1, cells="Workmanship F7", copy=copy) in text
