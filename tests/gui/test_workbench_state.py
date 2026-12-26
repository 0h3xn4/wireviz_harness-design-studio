# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Workbench state and editing (audit batch B3): the kind and the config folder of the harness
in the Check, the Export and the part lists (AUD-07, AUD-08), lengths with their unit (AUD-03),
Save after a value that is still being typed (AUD-15), edits that change the whole cable
(AUD-16), pasted rows that wait (AUD-28), messages (AUD-29), the `W` key (AUD-30) and the Check
window (AUD-31)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QStatusTipEvent
from PySide6.QtWidgets import QApplication, QLineEdit, QMessageBox

from hds.adapter import load_harness
from hds.drc import run_drc
from hds.example_copy import EXAMPLES
from hds.gui import strings as S
from hds.gui.commands import conn_id, wire_id
from hds.gui.export_dialog import folder_state
from hds.gui.main_window import MainWindow
from hds.wires_io import COLUMNS
from hds.yaml_writer import HarnessDoc

FM_PART = "EX-FM-ONLY-01"


def _power_lead(folder: Path, kind: str | None = "FM") -> Path:
    """The example `power_lead` with its config folder in `folder`; the sidecar states `kind`.
    The config folder has a kind folder for FM: a contact derating of 1 % (EXAMPLE) and a
    parts list with one more part."""
    folder.mkdir(parents=True, exist_ok=True)
    for name in ("power_lead.yml", "power_lead.meta.yaml"):
        shutil.copy(EXAMPLES / name, folder / name)
    shutil.copytree(EXAMPLES / "config", folder / "config")
    meta = folder / "power_lead.meta.yaml"
    text = meta.read_text(encoding="utf-8")
    if kind is not None:
        meta.write_text(text + f"harness: {{kind: {kind}}}\n", encoding="utf-8")
    fm = folder / "config" / "kinds" / "FM"
    fm.mkdir(parents=True)
    derating = json.loads((folder / "config" / "derating.json").read_text(encoding="utf-8"))
    derating["contact_current_factor"] = 0.01
    (fm / "derating.json").write_text(json.dumps(derating), encoding="utf-8")
    parts = json.loads((folder / "config" / "parts.json").read_text(encoding="utf-8"))
    first = next(k for k in parts["parts"])
    parts["parts"][FM_PART] = dict(parts["parts"][first])
    (fm / "parts.json").write_text(json.dumps(parts), encoding="utf-8")
    return folder / "power_lead.yml"


def _counts(report: object) -> tuple[int, int, int]:
    findings = list(report.findings)  # type: ignore[attr-defined]
    errors = sum(1 for f in findings if f.severity == "error")
    return errors, len(findings) - errors, len(report.not_checked)  # type: ignore[attr-defined]


def _mm_cable(window: MainWindow) -> None:
    """J1 and J2, cable W1 with two wires, 300 mm long."""

    def edit(doc: HarnessDoc) -> None:
        doc.add_connector("J1", "1, 2")
        doc.add_connector("J2", "1, 2")
        doc.add_wire(("J1", "1"), ("J2", "1"), cable="W1")
        doc.add_wire(("J1", "2"), ("J2", "2"), cable="W1")
        doc.cables["W1"]["length"] = 300
        doc.cables["W1"]["length_unit"] = "mm"

    window.store.apply("set-up", edit)


# ---- AUD-07: the kind of the harness -------------------------------------------------------------
def test_the_check_uses_the_config_files_of_the_kind(window: MainWindow, tmp_path: Path) -> None:
    yml = _power_lead(tmp_path / "lead")
    assert window.open_file(yml)
    config = tmp_path / "lead" / "config"
    assert window.config_dir == config
    cli = run_drc(load_harness(yml, None, config))
    derated = [f for f in cli.findings if f.rule_id == "current-over-contact"]
    assert derated  # the 1 % contact derating of FM gives findings (warnings: above derating)
    report = window.show_check().report
    assert report is not None and _counts(report) == _counts(cli)


def test_the_part_lists_follow_the_kind(window: MainWindow, tmp_path: Path) -> None:
    yml = _power_lead(tmp_path / "lead")
    assert window.open_file(yml)
    assert FM_PART in window.parts
    window.store.select([])
    assert window.inspector.set_value("harness_kind", "EM")
    assert FM_PART not in window.parts  # EM has no kind folder: the base parts list


def test_the_export_state_hashes_the_config_files_of_the_kind(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    yml = _power_lead(tmp_path / "lead")
    assert window.open_file(yml)
    dialog = window.show_export()
    out = tmp_path / "out"
    dialog.folder.edit.setText(str(out))
    monkeypatch.setattr(dialog, "confirm", lambda *args: True)  # the lead has open errors
    assert dialog.export(wait=True)
    assert folder_state(window.store, out, window.config_dir).startswith(
        S.OUTPUTS_CURRENT.split("{")[0]
    )


# ---- AUD-08: the config folder -----------------------------------------------------------------
def test_open_uses_the_config_folder_next_to_the_harness(
    window: MainWindow, tmp_path: Path, bench_yml: Path
) -> None:
    yml = _power_lead(tmp_path / "lead")
    window.set_config_dir(tmp_path / "elsewhere")
    assert window.open_file(yml)
    assert window.config_dir == tmp_path / "lead" / "config"
    # the status line names it in words, not by its whole path (R216 PATHS-07)
    assert f"Config: {S.CONFIG_NEXT_TO} (kind" in window.statusBar().currentMessage()
    # a harness without a config folder next to it: none, not the folder of the one before
    assert window.open_file(bench_yml)
    assert window.config_dir is None
    assert S.NO_CONFIG_FOLDER in window.statusBar().currentMessage()
    window.set_config_dir(tmp_path / "lead" / "config")
    assert window.new_file()
    assert window.config_dir is None


def test_the_check_and_export_windows_name_the_config_folder_and_kind(
    window: MainWindow, tmp_path: Path
) -> None:
    yml = _power_lead(tmp_path / "lead")
    assert window.open_file(yml)
    folder = str(tmp_path / "lead" / "config")
    check = window.show_check()
    assert folder in check.config_line.text() and "FM" in check.config_line.text()
    export = window.show_export()
    assert folder in export.config_line.text() and "FM" in export.config_line.text()
    window.store.apply("kind", lambda d: setattr(d.meta, "harness", d.meta.harness.__class__()))
    window.show_check()
    assert S.KIND_NOT_SET in check.config_line.text()
    window.set_config_dir(None)
    window.show_export()
    # the folder next to the harness that the rules do not use is named (WALK-05)
    assert S.CONFIG_NOT_IN_USE.format(folder=folder) in export.config_line.text()


def test_the_config_window_shows_the_folder_in_use(window: MainWindow, tmp_path: Path) -> None:
    dialog = window.show_config()
    assert dialog.folder.edit.text() == ""
    yml = _power_lead(tmp_path / "lead")
    assert window.open_file(yml)
    dialog = window.show_config()
    assert dialog.folder.edit.text() == str(tmp_path / "lead" / "config")


def test_save_as_takes_the_config_folder_of_the_new_place(
    window: MainWindow, tmp_path: Path
) -> None:
    (tmp_path / "proj" / "config").mkdir(parents=True)
    window.add_splice()
    assert window.save_as(tmp_path / "proj" / "a.yml")
    assert window.config_dir == tmp_path / "proj" / "config"


# ---- AUD-03 (display): lengths with their unit -------------------------------------------------
def test_the_inspector_shows_the_length_with_its_unit(window: MainWindow, bench_yml: Path) -> None:
    _mm_cable(window)
    window.store.select([wire_id("W1", 1)])
    editor = window.inspector.editors["length"]
    assert isinstance(editor, QLineEdit)
    assert editor.text() == "300 mm"
    window.ask_unsaved = lambda: "discard"  # type: ignore[method-assign]
    assert window.open_file(bench_yml)
    window.store.select([wire_id("W1", 1)])
    editor = window.inspector.editors["length"]
    assert isinstance(editor, QLineEdit) and editor.text() == "1.2 m"


def test_the_wires_tab_shows_the_length_with_its_unit(window: MainWindow, bench_yml: Path) -> None:
    assert window.open_file(bench_yml)
    model = window.wires.model
    col = COLUMNS.index("Length")
    assert model.data(model.index(0, col)) == "1.2 m"
    # the cell to edit: the number (6.11.0) or the number with its unit (the core of B1)
    assert model.data(model.index(0, col), Qt.ItemDataRole.EditRole) in ("1.2", "1.2 m")


def test_a_length_with_a_unit_is_quoted_as_typed(window: MainWindow) -> None:
    _mm_cable(window)
    before = window.store.doc.cables["W1"]["length"]
    window.wires.edit_wire(("W1", 1), "Length", "450 mm")
    message = window.statusBar().currentMessage()
    if window.store.doc.cables["W1"]["length"] == before:  # the writer refuses a unit
        assert "'450 mm'" in message and "'450 m'" not in message
    else:  # the writer reads the unit
        assert window.store.doc.cables["W1"].get("length_unit") == "mm"


def test_a_bare_number_for_a_cable_not_in_metres_is_refused(window: MainWindow) -> None:
    _mm_cable(window)
    window.wires.edit_wire(("W1", 1), "Length", "250")
    assert window.store.doc.cables["W1"]["length"] == 300
    assert window.store.doc.cables["W1"]["length_unit"] == "mm"
    assert "mm" in window.statusBar().currentMessage()
    window.store.select([wire_id("W1", 1)])
    assert not window.inspector.set_value("length", "250")
    assert window.store.doc.cables["W1"]["length"] == 300
    # metres stay as they were: "1.5 m" and "1.5" on a cable in m
    window.store.apply("m", lambda d: d.cables["W1"].update(length=1, length_unit="m"))
    window.wires.edit_wire(("W1", 1), "Length", "1.5 m")
    assert window.store.doc.cables["W1"]["length"] == 1.5
    assert window.inspector.set_value("length", "2")
    assert window.store.doc.cables["W1"]["length"] == 2


# ---- AUD-15: Save commits the value being typed ------------------------------------------------
def test_save_takes_the_value_still_being_typed(
    window: MainWindow, tmp_path: Path, bench_yml: Path
) -> None:
    for f in bench_yml.parent.glob("bench.*"):
        shutil.copy(f, tmp_path / f.name)
    yml = tmp_path / "bench.yml"
    assert window.open_file(yml)
    window.store.select([wire_id("W1", 1)])
    editor = window.inspector.editors["signal"]
    assert isinstance(editor, QLineEdit)
    editor.setFocus()
    editor.selectAll()
    editor.insert("PWR_MAIN")  # typed, no Enter or Tab
    assert editor.isModified()
    assert window.save()
    assert "PWR_MAIN" in yml.read_text(encoding="utf-8")
    assert window.store.is_saved


def test_save_stops_when_the_value_being_typed_is_refused(
    window: MainWindow, tmp_path: Path, bench_yml: Path
) -> None:
    for f in bench_yml.parent.glob("bench.*"):
        shutil.copy(f, tmp_path / f.name)
    yml = tmp_path / "bench.yml"
    assert window.open_file(yml)
    before = yml.read_bytes()
    window.store.select([conn_id("J1")])
    window.store.apply("x", lambda d: d.set_connector("J1", type="X"))
    editor = window.inspector.editors["id"]
    assert isinstance(editor, QLineEdit)
    editor.selectAll()
    editor.insert("J2")  # J2 is taken: the rename is refused
    assert not window.save()
    assert yml.read_bytes() == before
    assert S.NOT_SAVED_EDIT.split("{")[0] in window.statusBar().currentMessage()


def test_check_and_export_take_the_value_still_being_typed(
    window: MainWindow, bench_yml: Path
) -> None:
    assert window.open_file(bench_yml)
    window.store.select([wire_id("W1", 1)])
    editor = window.inspector.editors["signal"]
    assert isinstance(editor, QLineEdit)
    editor.selectAll()
    editor.insert("PWR_CHECKED")
    window.show_check()
    assert window.store.doc.wire_fields("W1", 1)["signal"] == "PWR_CHECKED"
    editor = window.inspector.editors["signal"]
    assert isinstance(editor, QLineEdit)
    editor.selectAll()
    editor.insert("PWR_EXPORTED")
    window.show_export()
    assert window.store.doc.wire_fields("W1", 1)["signal"] == "PWR_EXPORTED"


# ---- AUD-16: a gauge or length belongs to the cable --------------------------------------------
def test_a_cable_field_says_that_it_changes_the_whole_cable(
    window: MainWindow, bench_yml: Path
) -> None:
    assert window.open_file(bench_yml)
    window.store.select([wire_id("C1", 1)])
    form = window.inspector.scroll_area.widget().layout()
    labels = [
        form.itemAt(i, form.ItemRole.LabelRole).widget().text()
        for i in range(form.rowCount())
        if form.itemAt(i, form.ItemRole.LabelRole) is not None
        and form.itemAt(i, form.ItemRole.LabelRole).widget() is not None
    ]
    assert S.CABLE_FIELD_LABEL.format(label="Gauge", cable="C1") in labels
    assert S.CABLE_FIELD_LABEL.format(label="Length", cable="C1") in labels
    assert window.inspector.set_value("gauge", "20 AWG")
    message = window.statusBar().currentMessage()
    assert "C1" in message and "2 wires" in message
    assert "C1" in window.store.undo_stack.undoText()
    window.wires.edit_wire(("C1", 2), "Gauge", "22 AWG")
    message = window.statusBar().currentMessage()
    assert "C1" in message and "2 wires" in message
    assert "C1" in window.store.undo_stack.undoText()


# ---- AUD-28: pasted rows that wait ---------------------------------------------------------------
def test_rows_that_wait_are_not_lost_without_a_question(
    window: MainWindow, bench_yml: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert window.open_file(bench_yml)
    assert not window.wires.paste_text("From,To\nJ1:1,J2:9\nJ1:2,J2:2\n")
    assert window.store.is_saved and window.wires.waiting_rows() == 2
    asked: list[int] = []
    monkeypatch.setattr(window, "ask_waiting_rows", lambda n: asked.append(n) or False)
    assert not window.confirm_discard()
    assert asked == [2]
    assert window.tabs.currentWidget() is window.wires
    # the reason is a text, not only a tooltip and a colour
    assert "J2" in window.wires.problem_text.text()
    assert window.wires.problem_text.isVisible()
    monkeypatch.setattr(window, "ask_waiting_rows", lambda n: True)
    assert window.confirm_discard()


def test_save_says_that_rows_wait(window: MainWindow, tmp_path: Path, bench_yml: Path) -> None:
    for f in bench_yml.parent.glob("bench.*"):
        shutil.copy(f, tmp_path / f.name)
    assert window.open_file(tmp_path / "bench.yml")
    window.add_splice()
    assert not window.wires.paste_text("From,To\nJ1:1,J2:9\n")
    assert window.save()
    assert "1" in window.statusBar().currentMessage()
    assert S.SAVED_ROWS_WAIT.split("{")[0][:20] in window.statusBar().currentMessage()


# ---- AUD-29: messages ----------------------------------------------------------------------------
def test_actions_have_no_status_tips_and_a_hover_keeps_the_message(window: MainWindow) -> None:
    assert all(not a.statusTip() for a in window.actions_.values())
    window.show_message("Something important.")
    QApplication.sendEvent(window, QStatusTipEvent(""))
    assert window.statusBar().currentMessage() == "Something important."


def test_a_successful_edit_clears_an_old_error(window: MainWindow) -> None:
    window.show_message("Cannot do that.")
    QApplication.processEvents()
    window.add_splice()
    assert window.statusBar().currentMessage() != "Cannot do that."


def test_open_and_save_failures_show_a_box(window: MainWindow, tmp_path: Path) -> None:
    bad = tmp_path / "bad.yml"
    bad.write_text("connectors: [", encoding="utf-8")
    assert not window.open_file(bad)
    assert window.error_box is not None and window.error_box.isVisible()
    assert not window.error_box.isModal() or window.error_box.windowModality() != (
        Qt.WindowModality.ApplicationModal
    )
    assert "bad.yml" in window.error_box.text()
    assert window.error_box.icon() == QMessageBox.Icon.Warning
    window.error_box.close()
    window.add_splice()
    folder = tmp_path / "file.yml"
    folder.mkdir()  # a folder cannot be written as a file
    assert not window.save_as(folder)
    assert window.error_box is not None and window.error_box.isVisible()


# ---- AUD-30: the W key ---------------------------------------------------------------------------
def test_the_wire_key_acts_on_the_canvas_only(window: MainWindow) -> None:
    act = window.actions_["wire"]
    assert act.shortcutContext() == Qt.ShortcutContext.WidgetWithChildrenShortcut
    assert act in window.canvas.actions()


# ---- AUD-31: the Check window --------------------------------------------------------------------
def test_the_check_window_is_large_enough_and_greys_stale_findings(
    window: MainWindow, tmp_path: Path
) -> None:
    yml = _power_lead(tmp_path / "lead", kind=None)
    assert window.open_file(yml)
    dialog = window.show_check()
    assert dialog.width() >= 640 and dialog.height() >= 400
    header = dialog.tree.header()
    for column in (0, 1):  # the rule names and targets are not cut off
        assert header.sectionSize(column) >= dialog.tree.sizeHintForColumn(column)
    # select a warning, then change the harness: the list is stale, Waive is off
    group = dialog.tree.topLevelItem(0)
    warning = next(
        group.child(i)
        for i in range(group.childCount())
        if dialog._findings[group.child(i).data(0, Qt.ItemDataRole.UserRole)].severity == "warning"
    )
    dialog.tree.setCurrentItem(warning)
    assert dialog.waive_button.isEnabled()
    window.store.apply("x", lambda d: d.set_connector("J1", type="X"))
    assert not dialog.waive_button.isEnabled()
    assert not dialog.tree.isEnabled()
    assert dialog.waive_selected() is None
    dialog.run()
    assert dialog.tree.isEnabled()
