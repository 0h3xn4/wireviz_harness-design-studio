# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""File > Retest list… (roadmap R168): one window with the filled-in plan of the open harness,
the new, changed, gone and unchanged tests of the harness in the editor against it, and Write
retest list for a new `.ods` file next to the plan. The plan is only read and nothing is carried
over (decision D2). The Export window's question over a filled plan whose tests changed names the
counts and the window. EXAMPLE values only."""

from __future__ import annotations

import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from PySide6.QtGui import QGuiApplication

from hds.adapter import load_harness
from hds.gui import strings as S
from hds.gui.main_window import MainWindow
from hds.gui.retest_dialog import RetestDialog
from hds.ods import copy_name, write_plan

THREE = """\
connectors:
  J1: {pins: [1, 2, 3, 4], pinlabels: [PWR, RTN, SIG, SPARE]}
  J2: {pins: [1, 2, 3, 4], pinlabels: [PWR, RTN, SIG, SPARE]}
cables:
  W1: {wirecount: 3, colors: [RD, BK, WH], gauge: 0.5 mm2, length: 1, length_unit: m}
connections:
  - - J1: [1-3]
    - W1: [1-3]
    - J2: [1-3]
"""
MOVED = THREE.replace("    - J2: [1-3]", "    - J2: [1, 2, 4]")
TABLE = "urn:oasis:names:tc:opendocument:xmlns:table:1.0"
TEXT = "urn:oasis:names:tc:opendocument:xmlns:text:1.0"
OFFICE = "urn:oasis:names:tc:opendocument:xmlns:office:1.0"


def _fill(path: Path, result: str) -> None:
    """Write `result` into the Result cell of every test row of the sheet Test, as a person
    does in LibreOffice (a GUI test cannot import the helper of tests/test_plan_results.py)."""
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


def _project(tmp_path: Path) -> Path:
    """W001 with its filled plan, then the far end of wire 3 moved (a rework)."""
    yml = tmp_path / "W001.yml"
    yml.write_text(THREE, encoding="utf-8")
    write_plan(load_harness(yml), tmp_path / "W001.ods")
    _fill(tmp_path / "W001.ods", "PASS")
    yml.write_text(MOVED, encoding="utf-8")
    return yml


def test_the_file_menu_has_the_entry_after_the_project_report(window: MainWindow) -> None:
    file_menu = next(m for m in window.menuBar().actions() if m.text() == S.MENU_FILE).menu()
    assert file_menu is not None
    keys = [a.objectName() for a in file_menu.actions() if not a.isSeparator()]
    assert keys[keys.index("action_project_report") + 1] == "action_retest"
    assert window.actions_["retest"].text() == "Retest list…"


def test_the_window_lists_the_tests_to_repeat_and_writes_a_new_file(
    window: MainWindow, tmp_path: Path
) -> None:
    yml = _project(tmp_path)
    plan = tmp_path / "W001.ods"
    before = plan.read_bytes()
    assert window.open_file(yml)
    window.actions_["retest"].trigger()
    dialog = window.dialogs["retest"]
    assert isinstance(dialog, RetestDialog) and dialog.isVisible() and not dialog.isModal()
    assert dialog.plan.text() == str(plan)
    assert dialog.outcome.text().replace("\u200b", "") == (
        "Against W001.ods: 1 new, 3 changed, 1 gone, 2 unchanged tests."
    )
    lines = dialog.summary.toPlainText().splitlines()
    assert lines[0].startswith("new ") and "J1.3 to J2.4" in lines[0]
    assert any(line.startswith("gone ") and '(result before: "PASS")' in line for line in lines)
    assert dialog.write_button.isEnabled() and not dialog.copy_button.isVisible()
    out = dialog.write()
    assert out is not None and out.parent == tmp_path and out.name.startswith("W001.retest-")
    assert out.is_file() and plan.read_bytes() == before  # the plan is only read
    assert "Wrote " + out.name in dialog.outcome.text().replace("\u200b", "")
    assert dialog.copy_button.isVisible()
    assert dialog.copy_path() == str(out)
    assert QGuiApplication.clipboard().text() == str(out)
    second = dialog.write()  # a new file each time, never over the first one
    assert second is not None and second != out and out.is_file()


def test_the_window_compares_the_harness_in_the_editor(window: MainWindow, tmp_path: Path) -> None:
    """The unsaved harness of the editor counts: the plan is compared with what is edited."""
    yml = tmp_path / "W001.yml"
    yml.write_text(THREE, encoding="utf-8")
    write_plan(load_harness(yml), tmp_path / "W001.ods")
    _fill(tmp_path / "W001.ods", "PASS")
    assert window.open_file(yml)
    dialog = window.show_retest()
    assert isinstance(dialog, RetestDialog)
    assert "0 new, 0 changed, 0 gone, 6 unchanged tests" in dialog.outcome.text()
    assert S.RETEST_NONE in dialog.outcome.text()


def test_an_untitled_harness_or_a_missing_plan_says_what_to_do(
    window: MainWindow, tmp_path: Path
) -> None:
    dialog = window.show_retest()
    assert isinstance(dialog, RetestDialog)
    assert dialog.outcome.text() == S.RETEST_NO_FILE and not dialog.write_button.isEnabled()
    assert dialog.write() is None
    yml = tmp_path / "W001.yml"
    yml.write_text(THREE, encoding="utf-8")
    assert window.open_file(yml)
    dialog = window.show_retest()
    assert dialog.plan.text() == str(tmp_path / "W001.ods")
    assert "no such plan; export the harness first" in dialog.outcome.text()
    assert not dialog.write_button.isEnabled()
    dialog.plan.setText("")
    dialog.compare()
    assert dialog.outcome.text() == S.RETEST_NO_PLAN
    assert not list(tmp_path.glob("*.ods"))


def test_the_export_question_names_the_counts_and_the_window(
    window: MainWindow, tmp_path: Path
) -> None:
    yml = _project(tmp_path)
    assert window.open_file(yml)
    dialog = window.show_export()
    text = dialog._changed_text(tmp_path, "W001", ["W001.ods"])
    assert (
        S.ASK_CHANGED_PLAN.format(plan="W001.ods", n=6, copy=copy_name(tmp_path / "W001.ods").name)
        in text
    )
    assert S.ASK_CHANGED_RETEST.format(counts="1 new, 3 changed, 1 gone, 2 unchanged tests") in text
