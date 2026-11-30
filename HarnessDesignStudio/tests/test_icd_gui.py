# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
# mypy: disable-error-code="no-untyped-def,no-untyped-call"
"""The interface control document in the Export window (5.3.0): the check box *Include the interface
control document (PDF)*, its place in the tree of documents, the file it writes, and the box that
follows the last export of the folder."""

import shutil
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
pytestmark = pytest.mark.gui

from harness_design_studio.core import features  # noqa: E402
from harness_design_studio.gui import export_docs, strings  # noqa: E402
from harness_design_studio.gui.controller import EditorController  # noqa: E402
from harness_design_studio.gui.export_dialog import ExportDialog  # noqa: E402
from harness_design_studio.resources import examples_path  # noqa: E402
from tests.test_accessibility import unnamed  # noqa: E402
from tests.ux_rel import app, outputs_of, themed  # noqa: E402


def controller(tmp_path: Path) -> EditorController:
    root = examples_path()
    assert root is not None
    folder = tmp_path / "full-connectors"
    shutil.copytree(root / "projects" / "full-connectors", folder)
    ctl = EditorController(drc_delay_ms=600_000)
    ctl.open_path(folder)
    return ctl


def test_the_export_window_writes_the_icd_when_it_is_ticked(qtbot, tmp_path: Path) -> None:
    app()
    ctl = controller(tmp_path)
    dlg = ExportDialog(ctl, themed())
    qtbot.addWidget(dlg)
    box = dlg.findChild(type(dlg.icd), "export-icd")
    assert box is dlg.icd and box.text() == strings.EXP_ICD and not box.isChecked()
    assert box.accessibleName() == strings.EXP_ICD_NAME and box.toolTip() == strings.EXP_ICD_TIP
    assert unnamed(dlg) == []
    assert ("system", "sys_icd") not in dlg.checked_documents()
    box.setChecked(True)  # the planned tree gets the document
    assert ("system", "sys_icd") in dlg.checked_documents()
    res = dlg.run()
    assert res is not None
    doc = next(f for f in res.files if f.rel == "system/icd.pdf")
    assert doc.doc.key == export_docs.ICD_DOC.key and doc.doc.label == strings.DOC_ICD
    assert (outputs_of(ctl) / "system" / "icd.pdf").read_bytes().startswith(b"%PDF-1.7")
    # a window opened later starts ticked; unticked, the export takes the document out
    later = ExportDialog(ctl, themed())
    qtbot.addWidget(later)
    assert later.icd.isChecked()
    later.icd.setChecked(False)
    assert later.run() is not None
    assert not (outputs_of(ctl) / "system" / "icd.pdf").exists()


def test_the_feature_is_registered_with_its_command_and_its_place() -> None:
    entry = features.feature("icd")
    assert entry is not None
    assert entry.commands == ("icd", "export --icd") and "widget:export-icd" in entry.editor
    assert "write_icd" in entry.api and not entry.gaps
    assert features.open_gaps() == {}
