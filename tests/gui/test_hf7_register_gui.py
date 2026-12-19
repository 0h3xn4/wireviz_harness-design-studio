# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The Export window and the change register (HF7-01, HF7-04, HF7-05; R-HFF-23 to R-HFF-25):
its result says when the harness changed while the register did not, when the written results
were carried into the new plan, and which register rows name nothing of the harness. On a copy
of the flatsat example (W201 has the register SV001, SV002)."""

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
from hds.ods import written_results

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"
needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")
SV003 = "- version: SV003\n  date: '2026-12-20'\n  by: EXAMPLE\n  text: W1 longer (EXAMPLE)\n"


def _q(ns: str, tag: str) -> str:
    uri = {
        "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
        "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
        "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
    }[ns]
    return f"{{{uri}}}{tag}"


def edit_test_sheet(path: Path, results: list[str]) -> None:
    """Write `results` into the *Result* cells of the first tests of the plan, as a person does
    in LibreOffice (as `edit_test_sheet` of tests/test_plan_results.py)."""
    with zipfile.ZipFile(path) as z:
        items = [(i, z.read(i.filename)) for i in z.infolist()]
    xml = dict((i.filename, d) for i, d in items)["content.xml"].decode("utf-8")
    for prefix, uri in re.findall(r'xmlns:([\w-]+)="([^"]+)"', xml):
        ET.register_namespace(prefix, uri)
    root = ET.fromstring(xml)
    sheet = next(t for t in root.iter(_q("table", "table")) if t.get(_q("table", "name")) == "Test")
    todo = list(results)
    for row in sheet.iter(_q("table", "table-row")):
        cells = [c for c in row if c.tag == _q("table", "table-cell")]
        if todo and len(cells) > 7 and "".join(cells[6].itertext()) in ("continuity", "isolation"):
            cells[7].set(_q("office", "value-type"), "string")
            ET.SubElement(cells[7], _q("text", "p")).text = todo.pop(0)
    assert not todo, "fewer tests than results"
    new = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    with zipfile.ZipFile(path, "w") as z:
        for info, data in items:
            z.writestr(info, new if info.filename == "content.xml" else data)


def _work(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    export_harness(folder / "W201.yml", folder / "out", config_dir=folder / "config")
    return folder


def _edit(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def _export(window: MainWindow, folder: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    assert window.open_file(folder / "W201.yml")
    dialog = window.show_export()
    dialog.folder.edit.setText(str(folder / "out"))
    asked: list[object] = []
    monkeypatch.setattr(dialog, "confirm", lambda *args: asked.append(args) or True)
    result = dialog.export(wait=True)
    assert result is not None and result.plan_problems == []
    assert not any(a[0] == S.ASK_CHANGED_TITLE for a in asked)  # type: ignore[index]
    return dialog.outcome.text()


@needs_dot
def test_the_window_says_the_register_has_no_new_row(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _work(tmp_path)
    _edit(folder / "W201.yml", "    length: 2.5\n", "    length: 3.5\n")
    text = _export(window, folder, monkeypatch)
    assert "W201 changed since SV002 was exported, but the change register has no new row" in text


@needs_dot
def test_the_window_carries_the_results_over_without_asking(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _work(tmp_path)
    edit_test_sheet(folder / "out" / "W201.ods", ["PASS", "PASS"])
    _edit(folder / "W201.meta.yaml", "layout:\n", f"{SV003}  sheets: W201, CON_NOPE\nlayout:\n")
    text = _export(window, folder, monkeypatch)
    assert S.EXPORT_PLAN_CARRIED.format(n=2, name="W201.ods") in text
    assert S.EXPORT_REGISTER_ROW.format(text="SV003: CON_NOPE is not a sheet of this plan") in text
    assert written_results(folder / "out" / "W201.ods") == 2
