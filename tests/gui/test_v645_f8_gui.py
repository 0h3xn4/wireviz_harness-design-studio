# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The Workbench side of batch F8 of the 6.45.0 check, on a copy of the flatsat example:

- V645-U-01 (R-V645U-01): the Export window carries the results of a plan that another version
  of HDS wrote over, without a question, and says that it did; when it must ask, the question
  gives the real reason that the results are not carried over.
- V645-R-04 (R-V645R-04): Compare with file… refuses a sidecar with a plain sentence instead of
  listing every part of the harness as removed.

The other version is played by this one with its version texts set to 6.43.1."""

from __future__ import annotations

import re
import shutil
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

import hds
import hds.ods.layout53.cover_notes as cover_notes
import hds.ods.odf as odf
import hds.ods.verify.checking as checking
import hds.ods.verify.other_sheets as other_sheets
from hds.export import export_harness
from hds.gui import strings as S
from hds.gui.compare_dialog import CompareDialog
from hds.gui.main_window import MainWindow

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"
needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")
OLD = "6.43.1"
OLD_NAME = f"Harness Design Studio {OLD}"
TABLE = "urn:oasis:names:tc:opendocument:xmlns:table:1.0"


def _write_results(plan: Path, results: list[str]) -> None:
    """Write `results` into the Result cells of the first tests of the plan, as a person does."""
    with zipfile.ZipFile(plan) as z:
        items = [(i, z.read(i.filename)) for i in z.infolist()]
    xml = dict((i.filename, d) for i, d in items)["content.xml"].decode("utf-8")
    for prefix, uri in re.findall(r'xmlns:([\w-]+)="([^"]+)"', xml):
        ET.register_namespace(prefix, uri)
    root = ET.fromstring(xml)
    sheet = next(t for t in root.iter(f"{{{TABLE}}}table") if t.get(f"{{{TABLE}}}name") == "Test")
    todo = list(results)
    for row in sheet.iter(f"{{{TABLE}}}table-row"):
        cells = [c for c in row if c.tag == f"{{{TABLE}}}table-cell"]
        if todo and len(cells) > 7 and "".join(cells[6].itertext()) == "continuity":
            office = re.search(r'xmlns:office="([^"]+)"', xml)
            text = re.search(r'xmlns:text="([^"]+)"', xml)
            assert office and text
            cells[7].set(f"{{{office.group(1)}}}value-type", "string")
            ET.SubElement(cells[7], f"{{{text.group(1)}}}p").text = todo.pop(0)
    assert not todo
    new = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    with zipfile.ZipFile(plan, "w") as z:
        for info, data in items:
            z.writestr(info, new if info.filename == "content.xml" else data)


def _old_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The flatsat example with W201 exported by "6.43.1" and its plan filled in (2 results)."""
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder, ignore=shutil.ignore_patterns("inputs", "logo"))
    with monkeypatch.context() as mp:
        for module, name in (
            (hds, "__version__"),
            (odf, "__version__"),
            (cover_notes, "__version__"),
            (checking, "HDS_VERSION"),
            (other_sheets, "HDS_VERSION"),
        ):
            mp.setattr(module, name, OLD)
        result = export_harness(folder / "W201.yml", folder / "out", config_dir=folder / "config")
    assert result.ok
    _write_results(folder / "out" / "W201.ods", ["PASS", "PASS"])
    return folder


@needs_dot
def test_the_export_window_carries_the_results_of_an_older_version_over(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _old_project(tmp_path, monkeypatch)
    assert window.open_file(folder / "W201.yml")
    dialog = window.show_export()
    dialog.folder.edit.setText(str(folder / "out"))
    asked: list[object] = []
    monkeypatch.setattr(dialog, "confirm", lambda *args: asked.append(args) or True)
    result = dialog.export(wait=True)
    assert result is not None and result.plan_problems == [] and not asked
    assert result.carried == 2 and result.carried_from == OLD_NAME
    now = f"Harness Design Studio {hds.__version__}"
    want = S.EXPORT_PLAN_CARRIED_VERSION.format(n=2, name="W201.ods", now=now, old=OLD_NAME)
    assert want in dialog.outcome.text()
    assert "change register" not in dialog.outcome.text()


@needs_dot
def test_the_replace_question_gives_the_real_reason(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _old_project(tmp_path, monkeypatch)
    yml = folder / "W201.yml"
    yml.write_text(yml.read_text(encoding="utf-8").replace("length: 2.5", "length: 3.5", 1))
    assert window.open_file(yml)
    dialog = window.show_export()
    text = dialog._changed_text(folder / "out", "W201", ["W201.ods"])
    reason = f"written by {OLD_NAME}; the harness changed after the export that wrote this plan"
    assert S.ASK_CHANGED_WHY.format(reason=reason) in text


def test_compare_with_file_refuses_a_sidecar(window: MainWindow, tmp_path: Path) -> None:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder, ignore=shutil.ignore_patterns("inputs", "logo"))
    assert window.open_file(folder / "W204.yml")
    dialog = window.compare_file(folder / "W204.meta.yaml")
    assert isinstance(dialog, CompareDialog) and dialog.result is None
    why = "W204.meta.yaml is the sidecar of a harness: choose the .yml file of a harness."
    assert dialog.summary.text().replace("\u200b", "") == S.COMPARE_CANNOT_RUN.format(error=why)
    assert dialog.tree.topLevelItemCount() == 0
