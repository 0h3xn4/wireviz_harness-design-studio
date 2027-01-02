# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The main window: empty start, menus, toolbar, files, delete, select all, the Inspector and
the dialogs."""

from __future__ import annotations

import shutil
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QFileDialog, QLineEdit, QPushButton, QToolButton

import hds
import wireviz
from hds.gui import app as gui_app
from hds.gui import strings as S
from hds.gui.add_connector_dialog import AddConnectorDialog
from hds.gui.check_dialog import CheckDialog, WaiveDialog
from hds.gui.commands import DocStore, conn_id, pin_id, wire_id
from hds.gui.dialogs import Dialog
from hds.gui.inspector import Inspector
from hds.gui.main_window import MainWindow
from hds.meta import ConnectorMeta, Point, Waiver
from hds.yaml_writer import HarnessDoc


def _two_connectors(store: DocStore) -> None:
    def edit(doc: HarnessDoc) -> None:
        doc.add_connector("J1", "1-3")
        doc.add_connector("J2", "1-3")
        doc.add_wire(("J1", "1"), ("J2", "1"))
        doc.add_wire(("J1", "2"), ("J2", "2"))

    store.apply("set-up", edit)


# ---- start ----------------------------------------------------------------------------------
def test_starts_empty_with_the_start_card(window: MainWindow) -> None:
    assert window.store.is_empty and window.store.path is None
    assert window.harness_page.currentWidget() is window.start_card
    assert window.start_card.new_button.isVisible()
    assert window.start_card.open_button.isVisible()
    assert window.file_label.text() == "Untitled"
    assert window.tabs.count() == 5
    assert window.tabs.currentWidget() is window.harness_page  # not the System tab
    assert [window.tabs.tabText(i) for i in range(5)] == [
        "System",
        "Harness",
        "Wires",
        "Pin matrix",
        "Preview",
    ]
    assert not window.actions_["undo"].isEnabled()


def test_menus_and_toolbar(window: MainWindow) -> None:
    menus = {
        a.text().replace("&", ""): [x.text() for x in a.menu().actions() if not x.isSeparator()]
        for a in window.menuBar().actions()
        if a.isVisible()  # the Diagram menu shows only with a block diagram
    }
    assert not window.diagram_menu.menuAction().isVisible()
    assert menus == {
        "File": [
            "New…",
            "Open…",
            "Open example…",
            "Open recent",
            "Import",
            "Block diagram…",
            "Close",
            "Save",
            "Save as…",
            "Export…",
            "Export project…",
            "Project report…",
            "Retest list…",
            "Changes in the project since…",
            "Compare with file…",
            "Quit",
        ],
        "Edit": [
            "Undo",
            "Redo",
            "Cut",
            "Copy",
            "Paste",
            "Delete",
            "Select all",
            "Find…",
            "Go to…",
            "Rename signal…",
            "Next connector",
            "Previous connector",
            "Preferences…",
        ],
        "Insert": [
            "Add connector",
            "Add splice",
            "Add solder joint…",
            "Connector library…",
            "Devices…",
            "Save as device…",
            "Wire",
            "Connect by signal names…",
            "Connect pins…",
            "Split wire at a splice",
            "Group into one cable",
            "Group into a bundle",
            "Ungroup cable",
        ],
        "View": [
            "System",
            "Harness",
            "Wires",
            "Pin matrix",
            "Preview",
            "Connection overview",
            "Zoom in",
            "Zoom out",
            "Fit to window",
            "Arrange blocks",
        ],
        "Design": [
            "Check ECSS rules",
            "Check against ICD…",
            "Config and parts…",
            "Types of the project…",
            "Team standards…",
            "Requirements…",
            "Parts of the project…",
            "Change register…",
        ],
        "Help": ["Find command…", "User manual", "Example and manual on the start card", "About"],
    }
    tools = [
        b.text() for b in window.toolbar.findChildren(QToolButton) if b.defaultAction() is not None
    ]
    assert tools == [
        "Undo",
        "Redo",
        "Check",
        "Export",
        "Add connector",
        "Add splice",
        "Solder joint",
        "Wire",
        "Connect pins",
        "Block diagram",
    ]


def test_add_connector_on_the_empty_window(window: MainWindow, qtbot: object) -> None:
    window.actions_["add_connector"].trigger()  # the toolbar, Ctrl+K (not on the start card)
    dialog = window.dialogs["add_connector"]
    assert isinstance(dialog, AddConnectorDialog)
    assert dialog.isVisible() and not dialog.isModal()
    assert dialog.name.text() == "J1"
    dialog.pins.setText("1-4")
    dialog.type.setText("D-sub")
    assert dialog.submit() == "J1"
    assert window.store.doc.pins("J1") == ["1", "2", "3", "4"]
    assert window.store.doc.connectors["J1"]["type"] == "D-sub"
    assert "subtype" not in window.store.doc.connectors["J1"]  # empty = not given
    assert window.harness_page.currentWidget() is window.canvas
    assert window.store.selection == [conn_id("J1")]
    assert dialog.name.text() == "J2"  # ready for the next one
    assert window.file_label.text() == "Untitled *"
    assert window.store.undo_stack.count() == 1


def test_add_connector_shows_the_problem(window: MainWindow) -> None:
    dialog = window.add_connector()
    dialog.pins.setText("1–8")  # an en dash: refused with the range to type (AUD-09)
    assert dialog.submit() is None
    assert "write it as 1-8" in dialog.note.text()
    assert window.store.is_empty and window.store.undo_stack.count() == 0
    dialog.pins.setText("2")
    dialog.name.setText("J 1")
    assert dialog.submit() is None
    assert "cannot be a name" in dialog.note.text()


def test_add_splice_and_layout(window: MainWindow) -> None:
    window.add_connector().pins.setText("2")
    window.dialogs["add_connector"].submit()  # type: ignore[attr-defined]
    window.actions_["add_splice"].trigger()
    doc = window.store.doc
    assert doc.connectors["S1"]["style"] == "simple"
    assert doc.meta.layout["J1"] != doc.meta.layout["S1"]
    assert window.store.selection == [conn_id("S1")]


def test_undo_redo_actions(window: MainWindow) -> None:
    window.add_splice()
    assert window.actions_["undo"].isEnabled()
    window.actions_["undo"].trigger()
    assert window.store.is_empty
    assert window.harness_page.currentWidget() is window.start_card
    window.actions_["redo"].trigger()
    assert "S1" in window.store.doc.connectors


def test_delete_is_one_undo_step(window: MainWindow) -> None:
    store = window.store
    _two_connectors(store)
    window.add_splice()
    count = store.undo_stack.count()
    store.select([conn_id("J1"), wire_id("W2", 1), conn_id("S1")])
    assert window.delete_selection()
    assert store.undo_stack.count() == count + 1
    assert set(store.doc.connectors) == {"J2"}
    assert store.doc.wires() == []
    assert store.selection == []
    store.undo_stack.undo()
    assert set(store.doc.connectors) == {"J1", "J2", "S1"}
    assert len(store.doc.wires()) == 2


def test_delete_with_nothing_selected(window: MainWindow) -> None:
    _two_connectors(window.store)
    window.store.select([])
    count = window.store.undo_stack.count()
    assert not window.delete_selection()
    assert window.store.undo_stack.count() == count


def test_select_all(window: MainWindow) -> None:
    _two_connectors(window.store)
    window.actions_["select_all"].trigger()
    assert window.store.selection == [
        conn_id("J1"),
        conn_id("J2"),
        wire_id("W1", 1),
        wire_id("W2", 1),
    ]


def test_wire_action_calls_the_canvas(window: MainWindow, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[int] = []
    monkeypatch.setattr(window.canvas, "start_wire", lambda: calls.append(1), raising=False)
    _two_connectors(window.store)
    window.tabs.setCurrentWidget(window.wires)
    window.actions_["wire"].trigger()
    assert calls == [1]
    assert window.tabs.currentWidget() is window.harness_page


def test_status_bar_shows_store_messages(window: MainWindow) -> None:
    window.store.apply("Add pin", lambda d: d.add_pin("J9"))
    assert "There is no connector J9" in window.statusBar().currentMessage()


# ---- files ----------------------------------------------------------------------------------
def test_save_and_open(window: MainWindow, tmp_path: Path, bench_yml: Path) -> None:
    _two_connectors(window.store)
    target = tmp_path / "lead"
    assert window.save_as(target)
    saved = tmp_path / "lead.yml"
    assert saved.is_file() and window.store.is_saved
    assert window.file_label.text() == "lead.yml"
    assert window.windowTitle().startswith("lead.yml")
    wireviz.wireviz.parse(saved, return_types="harness")

    copy = tmp_path / "bench.yml"
    shutil.copy(bench_yml, copy)
    shutil.copy(bench_yml.with_name("bench.meta.yaml"), tmp_path / "bench.meta.yaml")
    assert window.open_file(copy)
    assert set(window.store.doc.connectors) == {"J1", "J2", "S1"}
    assert window.store.doc.meta.connector("J1").part_id == "CONN-EX-01"
    assert window.store.undo_stack.count() == 0


def test_save_without_a_path_asks_for_one(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _two_connectors(window.store)
    target = str(tmp_path / "asked.yml")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (target, ""))
    window.actions_["save"].trigger()
    assert Path(target).is_file() and window.store.path == Path(target)


def test_open_dialog_cancel_and_bad_file(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: ("", ""))
    assert not window.open_file()
    bad = tmp_path / "bad.yml"
    bad.write_text("- just a list\n", encoding="utf-8")
    assert not window.open_file(bad)
    assert "Cannot open bad.yml" in window.statusBar().currentMessage()
    assert window.store.path is None


def test_unsaved_changes_ask_once(window: MainWindow, monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[str] = []

    def answer(value: str) -> None:
        def ask() -> str:
            asked.append(value)
            return value

        monkeypatch.setattr(window, "ask_unsaved", ask)

    window.add_splice()
    answer("cancel")
    assert not window.new_file()
    assert not window.store.is_empty and asked == ["cancel"]
    answer("discard")
    assert window.new_file()
    assert window.store.is_empty and asked == ["cancel", "discard"]
    window.add_splice()
    answer("cancel")
    assert not window.close()
    assert window.isVisible()
    answer("discard")
    assert window.close()
    assert asked == ["cancel", "discard", "cancel", "discard"]


def test_saved_work_asks_nothing(window: MainWindow, tmp_path: Path) -> None:
    window.add_splice()
    window.save_as(tmp_path / "s.yml")
    window.ask_unsaved = lambda: pytest.fail("asked")  # type: ignore[method-assign]
    assert window.new_file()


# ---- inspector ------------------------------------------------------------------------------
def _edit(inspector: Inspector, key: str, text: str) -> None:
    editor = inspector.editors[key]
    assert isinstance(editor, QLineEdit)
    editor.setText(text)
    editor.setModified(True)
    editor.editingFinished.emit()


def test_inspector_connector(store: DocStore) -> None:
    ins = Inspector(store)
    _two_connectors(store)
    assert "Select" in ins.title.text()
    store.select([conn_id("J1")])
    assert ins.title.text() == "Connector J1"
    assert ins.editors["type"].text() == ""  # type: ignore[union-attr]
    count = store.undo_stack.count()
    _edit(ins, "type", "D-sub")
    assert store.doc.connectors["J1"]["type"] == "D-sub"
    _edit(ins, "depth_mm", "12.5")
    assert store.doc.meta.connector("J1").depth_mm == 12.5
    assert store.undo_stack.count() == count + 2
    _edit(ins, "depth_mm", "deep")
    assert store.doc.meta.connector("J1").depth_mm == 12.5
    assert store.undo_stack.count() == count + 2
    _edit(ins, "depth_mm", "")
    assert store.doc.meta.connector("J1") == ConnectorMeta()  # empty = not given
    _edit(ins, "type", "")
    assert "type" not in store.doc.connectors["J1"]


def test_inspector_rename_connector(store: DocStore) -> None:
    ins = Inspector(store)
    _two_connectors(store)
    store.doc.meta.layout["J1"] = Point(1, 2)
    store.select([conn_id("J1")])
    _edit(ins, "id", "P7")
    assert set(store.doc.connectors) == {"P7", "J2"}
    assert {w.from_connector for w in store.doc.wires()} == {"P7"}
    assert store.selection == [conn_id("P7")]
    store.doc.check()
    _edit(ins, "id", "J2")  # taken
    assert set(store.doc.connectors) == {"P7", "J2"}
    store.undo_stack.undo()
    assert set(store.doc.connectors) == {"J1", "J2"}


def test_inspector_pin_with_a_choice(store: DocStore) -> None:
    ins = Inspector(store)
    _two_connectors(store)
    store.select([pin_id("J1", "2")])
    assert ins.title.text() == "Pin J1:2"
    _edit(ins, "signal", "CAN_H")
    assert store.doc.signals("J1") == {"2": "CAN_H"}
    box = ins.editors["direction"]
    box.setCurrentIndex(box.findText("out"))  # type: ignore[union-attr]
    box.activated.emit(box.currentIndex())  # type: ignore[union-attr]
    assert store.doc.meta.pin("J1", "2").direction == "out"
    _edit(ins, "current_a", "1.5")
    assert store.doc.meta.pin("J1", "2").current_a == 1.5
    box.setCurrentIndex(0)  # type: ignore[union-attr]
    box.activated.emit(0)  # type: ignore[union-attr]
    _edit(ins, "current_a", "")
    assert "J1" not in store.doc.meta.pins


def test_inspector_multi_wire_edit_is_one_step(store: DocStore) -> None:
    ins = Inspector(store)
    _two_connectors(store)
    store.select([wire_id("W1", 1), wire_id("W2", 1)])
    assert ins.title.text() == "2 wires"
    count = store.undo_stack.count()
    _edit(ins, "colour", "rd")
    _edit(ins, "part_id", "WIRE-EX-02")
    assert store.undo_stack.count() == count + 2
    for cable in ("W1", "W2"):
        fields = store.doc.wire_fields(cable, 1)
        assert fields["colour"] == "RD" and fields["part_id"] == "WIRE-EX-02"
        assert fields["gauge"] is None  # never filled in
    store.select([wire_id("W1", 1)])
    _edit(ins, "length", "0.8")
    store.select([wire_id("W1", 1), wire_id("W2", 1)])
    length = ins.editors["length"]
    assert isinstance(length, QLineEdit)
    assert length.text() == "" and length.placeholderText() == "(several values)"
    assert ins.editors["colour"].text() == "RD"  # type: ignore[union-attr]


def test_inspector_mixed_selection_edits_nothing(store: DocStore) -> None:
    ins = Inspector(store)
    _two_connectors(store)
    store.select([conn_id("J1"), wire_id("W1", 1)])
    assert ins.editors == {}
    assert "Select only connectors, only pins or only wires" in ins.title.text()


# ---- dialogs --------------------------------------------------------------------------------
def test_dialogs_do_not_block(window: MainWindow) -> None:
    with pytest.raises(RuntimeError):
        Dialog("x").exec()
    for show in (window.show_manual, window.show_about, window.show_config):
        d = show()
        assert d.isVisible() and not d.isModal()
        assert show() is d  # one of each
    about = window.dialogs["about"].text.text()  # type: ignore[attr-defined]
    assert hds.__version__ in about and wireviz.__version__ in about and "GPL-3.0" in about
    assert "Graphviz" in window.dialogs["help"].page.toPlainText()  # type: ignore[attr-defined]


def test_check_dialog_runs_the_rules(window: MainWindow, bench_yml: Path) -> None:
    drc = pytest.importorskip("hds.drc")
    if not hasattr(drc, "run_drc"):
        pytest.skip("hds.drc is not complete yet")
    window.open_file(bench_yml)
    dialog = window.show_check()
    assert dialog.report is not None and dialog.isVisible() and not dialog.isModal()
    assert "not checked" in dialog.summary.text()
    groups = [dialog.tree.topLevelItem(i).text(0) for i in range(dialog.tree.topLevelItemCount())]
    shown = [g.split(" (")[0] for g in groups if not g.startswith("Waivers that no longer")]
    # without a config folder, the folder blocks a release: it is listed, and can be waived
    assert shown == ["Findings", "Waived", "Config files that block a release", "Not checked"]
    assert not dialog.waive_button.isEnabled()
    window.add_splice()
    assert "changed" in dialog.summary.text()


class _FakeDrc:
    """A rule check with one warning and one error, which knows the waivers of the document."""

    def __init__(self) -> None:
        self.warning = SimpleNamespace(
            rule_id="wire-direction",
            severity="warning",
            target="W1:1",
            message="m",
            requirement="r",
            fix="Move the wire to a pin that fits (EXAMPLE).",
            waiver_reason=None,
        )
        self.error = SimpleNamespace(**{**vars(self.warning), "severity": "error"})
        self.error.rule_id = "pin-unknown"

    def run_drc(self, view: object) -> SimpleNamespace:
        waived = {(w.rule_id, w.target) for w in view.meta.waivers}  # type: ignore[attr-defined]
        found = [self.error, self.warning]
        return SimpleNamespace(
            findings=[f for f in found if (f.rule_id, f.target) not in waived],
            waived=[f for f in found if (f.rule_id, f.target) in waived],
            not_checked=[SimpleNamespace(rule_id="x", requirement="r", reason="no config")],
        )


def _select_finding(dialog: CheckDialog, severity: str) -> None:
    group = dialog.tree.topLevelItem(0)
    for i in range(group.childCount()):
        item = group.child(i)
        index = item.data(0, Qt.ItemDataRole.UserRole)
        if dialog._findings[index].severity == severity:
            dialog.tree.setCurrentItem(item)
            return
    raise AssertionError(severity)


def test_waive_a_warning_needs_a_reason(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    import hds.gui.check_dialog as check_dialog

    fake = _FakeDrc()
    monkeypatch.setattr(check_dialog, "run_drc", fake.run_drc)
    _two_connectors(window.store)
    dialog = window.show_check()
    assert "1 errors, 1 warnings, 0 waived, 1 rules not checked" in dialog.summary.text()
    _select_finding(dialog, "error")
    assert not dialog.waive_button.isEnabled()  # only a warning can be waived
    assert dialog.waive_selected() is None
    _select_finding(dialog, "warning")
    assert dialog.waive_button.isEnabled()
    waive = dialog.waive_selected()
    assert isinstance(waive, WaiveDialog) and not waive.isModal()
    count = window.store.undo_stack.count()
    waive.reason.setText("   ")
    assert not waive.submit()  # a reason is required
    assert "reason" in waive.error.text()
    assert window.store.undo_stack.count() == count
    waive.reason.setText("Accepted for a bench test (EXAMPLE).")
    waive.by.setText("")
    assert not waive.submit()  # who accepts it is required too (D13)
    waive.by.setText("A. Person (EXAMPLE)")
    assert waive.submit()
    assert window.store.undo_stack.count() == count + 1
    today = date.today().isoformat()
    assert window.store.doc.meta.waivers == [
        Waiver(
            "wire-direction",
            "W1:1",
            "Accepted for a bench test (EXAMPLE).",
            "m",  # the text of the finding it accepts
            "A. Person (EXAMPLE)",
            today,
        )
    ]
    assert "1 waived" in dialog.summary.text()
    waived = dialog.tree.topLevelItem(1)
    assert waived.child(0).text(2) == (
        f"Reason: Accepted for a bench test (EXAMPLE). (waived by A. Person (EXAMPLE) on {today})"
    )


def test_the_check_window_shows_how_to_fix_the_selected_finding(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    import hds.gui.check_dialog as check_dialog

    monkeypatch.setattr(check_dialog, "run_drc", _FakeDrc().run_drc)
    _two_connectors(window.store)
    dialog = window.show_check()
    assert dialog.fix.text() == S.SELECT_A_FINDING
    _select_finding(dialog, "warning")
    assert dialog.fix.text() == "How to fix: Move the wire to a pin that fits (EXAMPLE)."
    item = dialog.tree.currentItem()
    assert "How to fix: Move the wire" in item.toolTip(2)


def test_export_dialog(window: MainWindow, tmp_path: Path) -> None:
    _two_connectors(window.store)
    dialog = window.show_export()
    assert dialog.export(wait=True) is None
    assert "Choose a folder" in dialog.outcome.text()
    dialog.folder.edit.setText(str(tmp_path / "out"))
    result = dialog.export(wait=True)
    assert result is not None and result.ok
    assert (tmp_path / "out" / "harness.yml").is_file()
    names = {p.name for p in result.outputs}
    assert {"harness.svg", "harness.png", "harness.html", "harness.bom.tsv"} <= names
    assert {"harness.ods", "harness.drc.txt", "harness.drc.json"} <= names
    assert "Exported 7 outputs" in dialog.outcome.text()
    assert "Not done" not in dialog.outcome.text()
    assert window.store.path is None  # export does not change the file of the editor


def test_export_into_the_folder_of_the_file_saves_it(window: MainWindow, tmp_path: Path) -> None:
    _two_connectors(window.store)
    window.save_as(tmp_path / "lead.yml")
    window.add_splice()
    assert not window.store.is_saved
    dialog = window.show_export()
    assert dialog.folder.edit.text() == str(tmp_path)
    dialog.export(wait=True)
    assert window.store.is_saved
    assert "S1" in (tmp_path / "lead.yml").read_text(encoding="utf-8")
    assert "Saved lead.yml first." in dialog.outcome.text()


def test_export_writes_provenance_and_the_window_says_if_outputs_are_current(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("SOURCE_DATE_EPOCH", raising=False)
    _two_connectors(window.store)
    dialog = window.show_export()
    out = tmp_path / "out"
    dialog.folder.edit.setText(str(out))
    assert dialog.state.text() == ""  # no provenance file in the folder yet
    result = dialog.export(wait=True)
    assert result is not None and result.provenance == out / "harness.provenance.json"
    assert dialog.state.text() == "The 7 outputs in this folder are current."
    # one count in both lines (AUD-57)
    assert dialog.outcome.text().startswith("Exported 7 outputs and the provenance file to ")
    window.add_splice()  # the document of the editor is now different from the export
    assert "out of date (harness.yml: changed since the export)" in dialog.check_folder()
    (out / "harness.provenance.json").write_text("{", encoding="utf-8")
    assert "cannot be checked" in dialog.check_folder()
    dialog.folder.edit.setText(str(tmp_path / "elsewhere"))
    assert dialog.state.text() == ""


def test_export_an_empty_harness(window: MainWindow, tmp_path: Path) -> None:
    dialog = window.show_export()
    dialog.folder.edit.setText(str(tmp_path))
    assert dialog.export(wait=True) is None
    assert "empty" in dialog.outcome.text()


def test_config_dialog(window: MainWindow, tmp_path: Path) -> None:
    dialog = window.show_config()
    assert dialog.use_folder() is None
    assert "Choose a folder" in dialog.outcome.text()
    dialog.folder.edit.setText(str(tmp_path / "missing"))
    assert dialog.use_folder() is None
    assert window.config_dir is None
    folder = tmp_path / "config"
    dialog.folder.edit.setText(str(folder))
    asked: list[str] = []
    dialog.confirm = lambda _t, text, _g: asked.append(text) or True  # type: ignore[method-assign]
    written = dialog.write_profile()  # makes the folder, when the person says so
    assert len(asked) == 2 and str(folder) in asked[0]  # create the folder? write the files?
    assert written and all(p.parent == folder for p in written)
    # no folder was in use: the rules use the one just written (REC-03; before, only Use folder)
    assert window.config_dir == folder
    assert "placeholder" in dialog.outcome.text()
    for p in written:
        assert '"placeholder": true' in p.read_text(encoding="utf-8")  # nothing reviewed
    assert dialog.use_folder() == folder


def test_config_dialog_imports_parts(window: MainWindow, tmp_path: Path) -> None:
    pytest.importorskip("hds.drc.parts")
    source = tmp_path / "parts.csv"
    source.write_text("part_id,description\nWIRE-EX-01,EXAMPLE wire\n", encoding="utf-8")
    dialog = window.show_config()
    dialog.confirm = lambda *_a: True  # type: ignore[method-assign]
    dialog.folder.edit.setText(str(tmp_path / "config"))
    assert dialog.import_parts(source) is not None
    assert (tmp_path / "config" / "parts.json").is_file()
    assert dialog.outcome.text().startswith("Parts: 1 added")
    assert window.config_dir == tmp_path / "config"  # none was in use: this one now (REC-03)
    bad = tmp_path / "bad.csv"
    bad.write_text("", encoding="utf-8")
    assert dialog.import_parts(bad) is None
    assert "Cannot import" in dialog.outcome.text()


# ---- app ------------------------------------------------------------------------------------
def test_app_main(monkeypatch: pytest.MonkeyPatch, bench_yml: Path, qtbot: object) -> None:
    shown: list[MainWindow] = []
    # a file given at start opens once the program runs (LAG2-01): `exec` runs what waits, once
    monkeypatch.setattr(
        type(QApplication.instance()), "exec", lambda *a: QApplication.processEvents() or 0
    )
    real = gui_app.create_window

    def spy(path: object = None) -> MainWindow:
        w = real(path)  # type: ignore[arg-type]
        shown.append(w)
        return w

    monkeypatch.setattr(gui_app, "create_window", spy)
    assert gui_app.main([]) == 0
    assert shown[-1].store.is_empty  # never auto-loads
    assert gui_app.main([str(bench_yml)]) == 0
    assert shown[-1].store.path == bench_yml
    assert gui_app.main(["a.yml", "b.yml"]) == 2
    assert gui_app.main(["--help"]) == 0
    for w in shown:
        w.ask_unsaved = lambda: "discard"  # type: ignore[method-assign]
        w.close()


def test_buttons_have_text(window: MainWindow) -> None:
    for b in window.findChildren(QPushButton):
        assert b.text().strip()
