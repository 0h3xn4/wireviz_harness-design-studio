# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The harness kind in the Workbench (sidecar `harness.kind`): File > New… and "New harness…" of
the start card open ONE small dialog with the kind (FM, EM, TVAC or not set); the new harness
gets it. The Inspector (nothing selected) changes it later: one undo step, and "not set" removes
the key. The Workbench shows no dialog at start-up (rule 7). The `.yml` stays pure WireViz.
EXAMPLE data only."""

from __future__ import annotations

import copy
import io
from contextlib import redirect_stdout
from pathlib import Path

import pytest
import yaml
from PySide6.QtWidgets import QApplication, QComboBox

from hds.gui import strings as S
from hds.gui.edit_dialogs import NewHarnessDialog
from hds.gui.inspector_fields import ADD_TYPE
from hds.gui.main_window import MainWindow
from hds.meta import KINDS
from hds.yaml_writer import HarnessDoc
from wireviz import wireviz


def _harness(doc: HarnessDoc) -> None:
    doc.add_connector("J1", "1-2")
    doc.add_connector("J2", "1-2")
    doc.add_wire(("J1", "1"), ("J2", "1"))


def _new(window: MainWindow) -> NewHarnessDialog:
    window.actions_["new"].trigger()
    dialog = window.dialogs["new"]
    assert isinstance(dialog, NewHarnessDialog)
    return dialog


def _choose(box: QComboBox, value: str) -> None:
    index = box.findData(value)
    assert index >= 0, value
    box.setCurrentIndex(index)
    box.activated.emit(index)


def test_no_dialog_at_start(qtbot: object) -> None:
    window = MainWindow()
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    window.show()
    QApplication.processEvents()
    assert window.store.is_empty and window.dialogs == {}
    assert window.store.doc.meta.harness.kind is None
    assert window.start_card.new_button.isVisible()


def test_file_new_asks_the_kind_in_one_dialog(window: MainWindow, tmp_path: Path) -> None:
    dialog = _new(window)
    assert dialog.isVisible() and not dialog.isModal()
    assert dialog.windowTitle() == S.NEW_TITLE
    texts = [dialog.kind.itemText(i) for i in range(dialog.kind.count())]
    assert texts == [
        S.NOT_SET,
        "FM: flight model harness",
        "EM: EM, test or standalone harness",
        "QM: qualification model harness",
        "Flatsat: flatsat harness",
        "TVAC: thermal vacuum test harness",
    ]
    assert dialog.chosen() is None
    dialog.kind.setCurrentIndex(dialog.kind.findData("TVAC"))
    assert dialog.submit()
    assert not dialog.isVisible()
    store = window.store
    assert store.doc.meta.harness.kind == "TVAC"
    assert store.is_empty and store.is_saved and store.undo_stack.count() == 0
    assert window.harness_page.currentWidget() is window.start_card
    store.apply("set-up", _harness)
    path = tmp_path / "tvac.yml"
    assert window.save_as(path)
    side = yaml.safe_load(path.with_name("tvac.meta.yaml").read_text(encoding="utf-8"))
    assert side["harness"] == {"kind": "TVAC"}
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert set(data) == {"connectors", "cables", "connections"}  # no key of the kind
    with redirect_stdout(io.StringIO()):
        harness = wireviz.parse(copy.deepcopy(data), return_types="harness")
    assert set(harness.connectors) == {"J1", "J2"}
    again = _new(window)  # each new harness starts with "not set"
    assert again is dialog and again.chosen() is None
    assert again.submit() and window.store.doc.meta.harness.kind is None


def test_the_start_card_button_opens_the_same_dialog(window: MainWindow) -> None:
    window.start_card.new_button.click()
    dialog = window.dialogs["new"]
    assert isinstance(dialog, NewHarnessDialog) and dialog.isVisible()
    dialog.kind.setCurrentIndex(dialog.kind.findData("FM"))
    assert dialog.submit() and window.store.doc.meta.harness.kind == "FM"


def test_cancel_of_the_unsaved_question_keeps_the_work(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    window.store.apply("set-up", _harness)
    monkeypatch.setattr(window, "ask_unsaved", lambda: "cancel")
    dialog = _new(window)
    dialog.kind.setCurrentIndex(dialog.kind.findData("EM"))
    assert not dialog.submit()
    assert dialog.isVisible() and "J1" in window.store.doc.connectors
    monkeypatch.setattr(window, "ask_unsaved", lambda: "discard")
    assert dialog.submit() and window.store.is_empty
    assert window.store.doc.meta.harness.kind == "EM"


def test_the_inspector_changes_the_kind_in_one_undo_step(window: MainWindow) -> None:
    store = window.store
    store.apply("set-up", _harness)
    store.undo_stack.clear()
    store.select([])
    QApplication.processEvents()
    box = window.inspector.editors["harness_kind"]
    assert isinstance(box, QComboBox)
    assert box.accessibleName() == S.FIELD_LABELS["harness_kind"]
    # the last entry opens the Types window at Harness kinds (REC-17)
    assert [box.itemData(i) for i in range(box.count())] == ["", *KINDS, ADD_TYPE]
    assert box.currentIndex() == 0 and box.currentText() == S.NOT_SET
    _choose(box, "FM")
    assert store.doc.meta.harness.kind == "FM"
    assert store.undo_stack.count() == 1
    assert store.undo_stack.undoText() == S.UNDO_SET_FIELD.format(label="harness kind")
    _choose(box, "")  # not set: the key goes
    assert store.doc.meta.harness.kind is None and store.doc.to_meta() is None
    store.undo_stack.undo()
    assert store.doc.meta.harness.kind == "FM" and box.currentData() == "FM"
    store.undo_stack.undo()
    assert store.doc.meta.harness.kind is None and box.currentIndex() == 0
    store.undo_stack.redo()
    assert box.currentText() == "FM: flight model harness"
