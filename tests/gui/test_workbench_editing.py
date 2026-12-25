# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Workbench editing (WP-F): Find, read-only open, Open example, recent files, the Show filter,
the part picker, Connect by signal names, the (auto) direction, delete a pin, the cable and its
shield, Show in the Check window and the last Git author in the status bar."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QComboBox, QLineEdit

from hds.block_outputs import DONE, OPEN, PROBLEM
from hds.blocks import FILE_NAME
from hds.example_copy import EXAMPLES, list_examples
from hds.gui import commands
from hds.gui.add_connector_dialog import AddConnectorDialog
from hds.gui.block_editor_base import ALL
from hds.gui.commands import DocStore, cable_id, conn_id, pin_id, wire_id
from hds.gui.dialogs import part_details
from hds.gui.edit_dialogs import ConnectDialog, ExampleDialog, FindDialog
from hds.gui.inspector import Inspector
from hds.gui.lookup import FilterOption, find_items, signal_matches, target_items
from hds.gui.main_window import MainWindow
from hds.meta import PinMeta
from hds.yaml_writer import HarnessDoc

ROOT = Path(__file__).resolve().parents[2]


def _two(window: MainWindow) -> None:
    """J1 and J2 with signals, one wire J1:1 - J2:1."""

    def edit(doc: HarnessDoc) -> None:
        doc.add_connector("J1", "1, 2, 3, 4")
        doc.add_connector("J2", "1, 2, 3, 4")
        for cid, names in (
            ("J1", ["PWR", "UART_TX", "CAN_H", ""]),
            ("J2", ["PWR", "CAN_H", "UART_RX", "X"]),
        ):
            for pin, name in zip(["1", "2", "3", "4"], names, strict=True):
                doc.set_signal(cid, pin, name)
        doc.add_wire(("J1", "1"), ("J2", "1"))

    window.store.apply("set-up", edit)


# ---- REQ-GUI-01: find, read-only ----------------------------------------------------------------
def test_find_selects_and_shows_an_item(window: MainWindow) -> None:
    _two(window)
    assert window.actions_["find"].shortcut().toString() == "Ctrl+F"
    found = find_items(window.store.doc, "can_h")
    assert [f.item for f in found] == [pin_id("J1", "3"), pin_id("J2", "2")]
    assert find_items(window.store.doc, "") == []
    assert [f.item for f in find_items(window.store.doc, "W1:1")] == [wire_id("W1", 1)]
    dialog = window.show_find()
    assert isinstance(dialog, FindDialog) and not dialog.isModal()
    dialog.text.setText("J2")
    assert dialog.results.count() >= 1
    assert dialog.results.item(0).text().startswith("Connector J2")
    dialog.results.setCurrentRow(0)
    assert dialog.show_current() == conn_id("J2")
    assert window.store.selection == [conn_id("J2")]
    assert window.tabs.currentWidget() is window.harness_page
    dialog.text.setText("no such name")
    assert "Nothing found" in dialog.note.text() and not dialog.show_button.isEnabled()


def test_a_file_that_cannot_be_written_opens_read_only(
    window: MainWindow, tmp_path: Path, bench_yml: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for f in bench_yml.parent.glob("bench.*"):
        shutil.copy(f, tmp_path / f.name)
    path = tmp_path / "bench.yml"
    monkeypatch.setattr(commands, "can_write", lambda *_p: False)
    assert window.open_file(path)
    assert window.store.read_only
    assert "(read-only)" in window.windowTitle()
    assert "read-only" in window.statusBar().currentMessage()
    window.add_splice()
    asked: list[str] = []
    monkeypatch.setattr(window, "save_as", lambda p=None: asked.append("save as") or False)
    assert not window.save()  # Save is Save as
    assert asked == ["save as"]
    before = path.read_bytes()
    assert window.store.write_autosave() is False  # no autosave copy next to it
    assert path.read_bytes() == before
    # not `monkeypatch.undo()`: it would also undo the fixtures of conftest.py (the settings
    # file of the test, no lock files, no blocking boxes)
    monkeypatch.setattr(commands, "can_write", lambda *_p: True)
    monkeypatch.delattr(window, "save_as")  # the real Save as again
    copy = tmp_path / "copy.yml"
    assert window.save_as(copy)
    assert not window.store.read_only and window.store.path == copy
    assert "(read-only)" not in window.windowTitle()


def test_can_write_sees_a_read_only_file(tmp_path: Path) -> None:
    from hds.files import can_write

    f = tmp_path / "a.yml"
    f.write_text("x", encoding="utf-8")
    assert can_write(f, tmp_path / "a.meta.yaml")
    f.chmod(0o444)
    try:
        import os

        if os.access(f, os.W_OK):
            pytest.skip("this user can write any file (root)")
        assert not can_write(f)
    finally:
        f.chmod(0o644)


# ---- REQ-GUI-03: Open example --------------------------------------------------------------------
def test_the_examples_are_package_data() -> None:
    examples = list_examples()
    assert [e.name for e in examples] == [
        "power_lead",
        "signal_pair",
        "splice_ground",
        "waived_lead",
        "flatsat",  # the complete flatsat project: a folder, listed after the harnesses
        "project",  # the example project (R32)
    ]
    assert all(e.about for e in examples)
    assert all(e.meta.is_file() for e in examples if not e.project)
    assert EXAMPLES.parent.name == "hds" and (EXAMPLES / "config" / "parts.json").is_file()
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    for pattern in ("examples/*.yml", "examples/*.yaml", "examples/config/*.json"):
        assert f'"{pattern}"' in text
    shipped = {p.relative_to(EXAMPLES).as_posix() for p in EXAMPLES.rglob("*") if p.is_file()}
    # .svg: the team pictures of a config folder, config/icons/ (R36); .png: the placeholder
    # logo of the flatsat (R91); .net: the KiCad netlist of the inputs of the flatsat; .ods: its
    # materials list (R98)
    suffixes = (".yml", ".yaml", ".json", ".csv", ".svg", ".png", ".net", ".ods")
    assert all(p.endswith(suffixes) for p in shipped)


def test_open_example_copies_and_opens_it(window: MainWindow, tmp_path: Path) -> None:
    dialog = window.show_examples()
    assert isinstance(dialog, ExampleDialog) and not dialog.isModal()
    assert dialog.list.count() == 6
    assert dialog.list.item(4).text().startswith("flatsat/: ")
    assert dialog.list.item(5).text().startswith("project/: ")
    dialog.list.setCurrentRow(1)  # signal_pair
    dialog.folder.edit.clear()
    assert dialog.copy() is None and "folder" in dialog.outcome.text()
    target = tmp_path / "work"
    dialog.folder.edit.setText(str(target))
    yml = dialog.copy()
    assert yml == target / "signal_pair.yml"
    assert (target / "signal_pair.meta.yaml").is_file()
    assert (target / "config" / "emc.json").is_file()
    assert window.store.path == yml and window.config_dir == target / "config"
    assert not window.store.is_empty
    assert (EXAMPLES / "signal_pair.yml").read_bytes() == yml.read_bytes()
    # a second example goes into the same folder (the config files are the same)
    dialog = window.show_examples()
    dialog.list.setCurrentRow(0)
    dialog.folder.edit.setText(str(target))
    assert dialog.copy() == target / "power_lead.yml"
    # a file with other content stops the copy: nothing is written over
    (target / "splice_ground.yml").write_text("# mine\n", encoding="utf-8")
    dialog = window.show_examples()
    dialog.list.setCurrentRow(2)
    dialog.folder.edit.setText(str(target))
    assert dialog.copy() is None
    assert "is there already" in dialog.outcome.text()
    assert (target / "splice_ground.yml").read_text(encoding="utf-8") == "# mine\n"
    assert not (target / "splice_ground.meta.yaml").exists()


def test_open_example_copies_the_project_and_opens_its_block_diagram(
    window: MainWindow, tmp_path: Path
) -> None:
    """R32: the example project is copied whole and its block diagram opens with the status of
    all models: a built link, open links and the problem on purpose."""
    dialog = window.show_examples()
    dialog.list.setCurrentRow(5)  # project/
    target = tmp_path / "project"
    dialog.folder.edit.setText(str(target))
    path = dialog.copy()
    assert path == target / FILE_NAME
    assert sorted(p.name for p in target.glob("*.yml")) == ["W001.yml", "W002.yml", "W003.yml"]
    assert window.config_dir == target / "config"
    assert window.store.is_empty  # no harness opens: the diagram is the map
    assert window.tabs.currentWidget() is window.system
    blocks = window.system.editor
    assert blocks is not None and blocks.isVisible() and blocks.model() == ALL
    status = blocks.status
    assert status is not None
    assert {k: v.state for k, v in status.items()} == {
        "IF-1": OPEN,
        "IF-2": OPEN,
        "IF-3": OPEN,
        "IF-4": PROBLEM,
        "IF-5": DONE,
    }
    assert "example project" in window.statusBar().currentMessage()


# ---- REQ-GUI-29: recent files --------------------------------------------------------------------
def test_recent_files_on_the_start_card_and_in_the_menu(
    window: MainWindow, tmp_path: Path, bench_yml: Path, qtbot: object
) -> None:
    card = window.start_card
    assert not card.recent_list.isVisibleTo(window)
    for f in bench_yml.parent.glob("bench.*"):
        shutil.copy(f, tmp_path / f.name)
    path = tmp_path / "bench.yml"
    assert window.open_file(path)
    assert window.recent.files() == [path.resolve()]
    assert window.new_file()
    assert window.store.is_empty and window.store.path is None
    assert card.recent_list.isVisibleTo(window) and card.recent_list.count() == 1
    entries = [a.text() for a in window.recent_menu.actions() if not a.isSeparator()]
    assert entries[0].startswith("&1 bench.yml") and entries[-1] == "Clear list"
    # a new window lists the file but opens nothing (rule 7)
    other = MainWindow()
    qtbot.addWidget(other)  # type: ignore[attr-defined]
    assert other.store.is_empty and other.start_card.recent_list.count() == 1
    other.close()
    card.recent_list.setCurrentRow(0)
    window._open_recent_item(card.recent_list.item(0))
    assert window.store.path == path.resolve()
    # a file that is gone leaves the list
    gone = tmp_path / "gone.yml"
    window.recent.add(gone)
    assert not window.open_recent(gone.resolve())
    assert gone.resolve() not in window.recent.files()
    card.clear_requested.emit()  # Clear list of the menu of a row
    assert window.recent.files() == []
    assert card.recent_list.count() == 0
    entries = [a for a in window.recent_menu.actions() if not a.isSeparator()]
    assert entries[0].text() == "No recent files" and not entries[0].isEnabled()


# ---- REQ-GUI-04: the Show filter -----------------------------------------------------------------
def test_the_show_filter_fades_the_rest_and_changes_no_file(window: MainWindow) -> None:
    _two(window)
    window.store.apply("cable", lambda d: d.add_wire(("J1", "3"), ("J2", "2"), cable="C1"))
    window.store.apply(
        "role", lambda d: d.meta.pins.setdefault("J1", {}).__setitem__("1", PinMeta(role="power"))
    )
    window.store.undo_stack.setClean()
    assert window.filter_box.isVisibleTo(window)
    texts = [window.show_filter.itemText(i) for i in range(window.show_filter.count())]
    assert texts[0] == "All" and "Role: power" in texts and "Cable: C1" in texts
    canvas = window.canvas
    window.set_filter(FilterOption("connector", "J2"))
    assert canvas.faded(canvas.block("J1")) and not canvas.faded(canvas.block("J2"))
    assert not canvas.faded(canvas.wire_item("W1", 1))
    window.set_filter(FilterOption("cable", "C1"))
    assert canvas.faded(canvas.wire_item("W1", 1)) and not canvas.faded(canvas.wire_item("C1", 1))
    assert not canvas.faded(canvas.block("J1")) and not canvas.faded(canvas.block("J2"))
    window.set_filter(FilterOption("role", "power"))
    pin1, pin2 = canvas.block("J1").fields["1"][0], canvas.block("J1").fields["2"][0]
    assert not canvas.faded(pin1) and canvas.faded(pin2)
    assert window.show_filter.currentText() == "Role: power"
    window.add_splice()  # the filter stays after an edit (the canvas is drawn again)
    pin2 = canvas.block("J1").fields["2"][0]
    assert canvas.filter == FilterOption("role", "power") and canvas.faded(pin2)
    window.store.undo_stack.undo()
    assert window.store.is_saved  # the filter is not an edit
    window.set_filter(None)
    pin2 = canvas.block("J1").fields["2"][0]
    assert not canvas.faded(pin2) and not canvas.faded(canvas.block("J1"))
    window.tabs.setCurrentWidget(window.wires)
    assert not window.filter_box.isVisibleTo(window)


# ---- REQ-GUI-05: part picker ---------------------------------------------------------------------
def _config(tmp_path: Path, placeholder: bool = False) -> Path:
    folder = tmp_path / "config"
    shutil.copytree(EXAMPLES / "config", folder)
    if placeholder:
        data = json.loads((folder / "parts.json").read_text(encoding="utf-8"))
        data["placeholder"] = True
        (folder / "parts.json").write_text(json.dumps(data), encoding="utf-8")
    return folder


def test_the_part_picker_lists_reviewed_parts_only(window: MainWindow, tmp_path: Path) -> None:
    dialog = window.add_connector()
    assert isinstance(dialog, AddConnectorDialog)
    assert not dialog.form.isRowVisible(dialog.part)  # no config folder: no picker
    window.set_config_dir(_config(tmp_path / "a", placeholder=True))
    assert window.parts == {} and not dialog.form.isRowVisible(dialog.part)
    window.set_config_dir(_config(tmp_path / "b"))
    assert set(window.parts) == {"EX-CONN-F", "EX-WIRE-20"}
    assert dialog.form.isRowVisible(dialog.part)
    ids = [dialog.part.itemData(i) for i in range(dialog.part.count())]
    assert ids == ["", "EX-CONN-F"]  # a wire is not a connector part
    dialog.part.setCurrentIndex(1)
    note = dialog.part_note.text()
    assert "Fictitious 3-way female connector" in note and "Maker: EXAMPLE" in note
    assert "Approval: not recorded" in note and "contact current 5 A" in note
    dialog.name.setText("P1")
    dialog.pins.setText("3")
    assert dialog.submit() == "P1"
    assert window.store.doc.meta.connector("P1").part_id == "EX-CONN-F"
    assert "part_id" not in window.store.doc.connectors["P1"]  # the sidecar, not the .yml


def test_the_inspector_part_field_offers_the_parts(store: DocStore, tmp_path: Path) -> None:
    from hds.config import load_config, reviewed_parts

    parts = reviewed_parts(load_config(_config(tmp_path)))
    store.apply("set-up", lambda d: d.add_connector("J1", "2"))
    inspector = Inspector(store, parts=lambda: parts)
    store.select([conn_id("J1")])
    box = inspector.editors["part_id"]
    assert isinstance(box, QComboBox) and box.isEditable()
    assert [box.itemText(i) for i in range(box.count())] == ["", "EX-CONN-F"]
    box.setCurrentIndex(1)
    inspector._commit_part("part_id")
    assert store.doc.meta.connector("J1").part_id == "EX-CONN-F"
    assert inspector.part_note is not None and "Approval" in inspector.part_note.text()
    box.setEditText("OTHER-1")  # a part that is not in the list can be typed
    inspector._commit_part("part_id")
    assert store.doc.meta.connector("J1").part_id == "OTHER-1"
    assert "not in the parts list" in inspector.part_note.text()
    assert "not given" in part_details("X", {"description": "d"})
    without = Inspector(store)
    without.rebuild()
    assert isinstance(without.editors["part_id"], QLineEdit)


# ---- REQ-GUI-11: connect by signal names ---------------------------------------------------------
def test_connect_by_signal_names_is_one_undo_step(window: MainWindow) -> None:
    _two(window)
    doc = window.store.doc
    matches = signal_matches(doc, "J1", "J2")
    assert [(m.pin_a, m.pin_b, m.relation) for m in matches] == [
        ("2", "3", "counterpart"),  # UART_TX - UART_RX
        ("3", "2", "equal"),  # CAN_H; PWR has its wire already
    ]
    window.store.select([conn_id("J1")])
    assert window.connect_by_signals() is None  # two connectors are needed
    window.store.select([conn_id("J1"), conn_id("J2")])
    dialog = window.connect_by_signals()
    assert isinstance(dialog, ConnectDialog) and not dialog.isModal()
    assert dialog.tree.topLevelItemCount() == 2
    dialog.tree.topLevelItem(0).setCheckState(0, Qt.CheckState.Unchecked)
    steps = window.store.undo_stack.count()
    made = dialog.add()
    assert len(made) == 1
    assert window.store.undo_stack.count() == steps + 1
    w = window.store.doc.wire(*made[0])
    assert (w.from_connector, w.from_pin, w.to_connector, w.to_pin) == ("J1", "3", "J2", "2")
    assert dialog.tree.topLevelItemCount() == 1  # the proposal is made again
    window.store.undo_stack.undo()
    assert len(window.store.doc.wires()) == 1


# ---- REQ-GUI-19: the (auto) direction ------------------------------------------------------------
def test_the_direction_from_the_signal_name_shows_as_auto(store: DocStore) -> None:
    def edit(doc: HarnessDoc) -> None:
        doc.add_connector("J1", "2")
        doc.set_signal("J1", "1", "UART_TX")

    store.apply("set-up", edit)
    inspector = Inspector(store)
    store.select([pin_id("J1", "1")])
    box = inspector.editors["direction"]
    assert isinstance(box, QComboBox)
    assert box.currentIndex() == 0 and box.itemText(0) == "out (auto)"
    assert store.doc.meta.pin("J1", "1").direction is None  # not written
    inspector._commit_choice("direction")  # the auto entry is "not given"
    assert store.doc.meta.pin("J1", "1").direction is None
    box.setCurrentIndex(box.findText("out"))
    inspector._commit_choice("direction")  # the person states it
    assert store.doc.meta.pin("J1", "1").direction == "out"
    assert box.itemText(0) == ""
    store.select([pin_id("J1", "2")])
    assert inspector.editors["direction"].itemText(0) == ""  # type: ignore[union-attr]


# ---- REQ-HARN-02: delete a pin -------------------------------------------------------------------
def test_delete_a_pin_is_one_undo_step(window: MainWindow, monkeypatch: pytest.MonkeyPatch) -> None:
    _two(window)
    window.store.select([pin_id("J1", "4")])
    steps = window.store.undo_stack.count()
    assert window.delete_selection()
    assert window.store.doc.pins("J1") == ["1", "2", "3"]
    assert window.store.undo_stack.count() == steps + 1
    window.store.undo_stack.undo()
    assert window.store.doc.pins("J1") == ["1", "2", "3", "4"]
    # a pin with a wire: the person is asked
    answers: list[bool] = [False]
    monkeypatch.setattr(window, "ask_delete_pin_wires", lambda pins, n: answers.pop(0))
    window.store.select([pin_id("J1", "1")])
    assert not window.delete_selection()
    assert window.store.doc.pins("J1")[0] == "1" and len(window.store.doc.wires()) == 1
    answers.append(True)
    assert window.delete_selection()
    assert "1" not in window.store.doc.pins("J1") and window.store.doc.wires() == []
    assert window.store.doc.signals("J1") == {"2": "UART_TX", "3": "CAN_H"}
    window.store.undo_stack.undo()
    assert (
        window.store.doc.pins("J1") == ["1", "2", "3", "4"] and len(window.store.doc.wires()) == 1
    )
    window.store.doc.check()


# ---- REQ-WIRE-05, REQ-WIRE-07: the cable, its shield, move wires ---------------------------------
def test_move_wires_into_a_cable_and_shield_it(store: DocStore) -> None:
    def edit(doc: HarnessDoc) -> None:
        doc.add_connector("J1", "3")
        doc.add_connector("J2", "3")
        for p in ("1", "2", "3"):
            doc.add_wire(
                ("J1", p), ("J2", p), signal=f"S{p}", twisted_group="TP1" if p != "3" else None
            )

    store.apply("set-up", edit)
    inspector = Inspector(store)
    store.select([wire_id("W1", 1), wire_id("W2", 1)])
    assert inspector.cable_button is None  # two cables
    steps = store.undo_stack.count()
    assert inspector.set_value("cable", "C1")
    assert store.undo_stack.count() == steps + 1
    assert sorted(store.selection) == [wire_id("C1", 1), wire_id("C1", 2)]
    doc = store.doc
    assert doc.cables["C1"]["wirecount"] == 2 and "W1" not in doc.cables
    assert doc.wire_fields("C1", 1)["signal"] == "S1"
    assert doc.meta.wire("C1", 2).twisted_group == "TP1"
    assert inspector.cable_button is not None and inspector.cable_button.text() == "Edit cable C1"
    inspector.cable_button.click()
    assert store.selection == [cable_id("C1")]
    assert inspector.title.text() == "Cable C1"
    assert inspector.set_value("shield", "yes")
    assert store.doc.cables["C1"]["shield"] is True
    assert inspector.set_value("shield_end_a", "grounded")
    assert store.doc.meta.wire("C1", "s").shield_end_a == "grounded"
    store.doc.check()  # WireViz takes the shield, the sidecar names the shield `s`
    assert inspector.set_value("shield", "no")
    assert "shield" not in store.doc.cables["C1"] and "s" not in store.doc.meta.wires.get("C1", {})
    store.undo_stack.undo()
    assert store.doc.meta.wire("C1", "s").shield_end_a == "grounded"
    store.select([cable_id("W3")])
    assert not inspector.set_value("shield_end_b", "floating")  # no shield: refused
    assert "s" not in store.doc.meta.wires.get("W3", {})


def test_the_canvas_selects_the_wires_of_a_selected_cable(window: MainWindow) -> None:
    _two(window)
    window.store.apply("cable", lambda d: d.add_wire(("J1", "3"), ("J2", "2"), cable="C1"))
    window.store.select([cable_id("C1")])
    QApplication.processEvents()
    assert window.canvas.wire_item("C1", 1).isSelected()
    assert not window.canvas.wire_item("W1", 1).isSelected()
    assert window.store.selection == [cable_id("C1")]


# ---- REQ-DRC-04: Show in the Check window --------------------------------------------------------
def test_show_in_the_check_window_selects_the_target(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hds.gui import check_dialog

    _two(window)
    finding = SimpleNamespace(
        rule_id="r", severity="warning", target="W1:1+J2:3", message="m", requirement="q", fix=""
    )
    report = SimpleNamespace(findings=[finding], waived=[], not_checked=[])
    monkeypatch.setattr(check_dialog, "run_drc", lambda view: report)
    dialog = window.show_check()
    assert not dialog.show_button.isEnabled()
    group = dialog.tree.topLevelItem(0)
    dialog.tree.setCurrentItem(group.child(0))
    assert dialog.show_button.isEnabled()
    window.tabs.setCurrentWidget(window.wires)
    assert dialog.show_selected() == [wire_id("W1", 1), pin_id("J2", "3")]
    assert window.store.selection == [wire_id("W1", 1), pin_id("J2", "3")]
    assert window.tabs.currentWidget() is window.harness_page
    doc = window.store.doc
    assert target_items(doc, "J1+J2") == [conn_id("J1"), conn_id("J2")]
    assert target_items(doc, "power+signal") == []
    doc.meta.connectors["J1"] = doc.meta.connector("J1").__class__(part_id="P-1")
    assert target_items(doc, "P-1") == [conn_id("J1")]


# ---- REQ-VCS-01: the last Git author in the status bar -------------------------------------------
@pytest.mark.skipif(shutil.which("git") is None, reason="Git is not installed")
def test_the_status_bar_shows_the_last_git_author(
    window: MainWindow, tmp_path: Path, bench_yml: Path
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    for f in bench_yml.parent.glob("bench.*"):
        shutil.copy(f, repo / f.name)

    def git(*args: str) -> None:
        subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)

    git("init", "-q")
    git("add", ".")
    git(
        "-c", "user.name=EXAMPLE Author", "-c", "user.email=author@example.invalid",
        "commit", "-q", "-m", "EXAMPLE",
    )  # fmt: skip
    assert window.open_file(repo / "bench.yml")
    assert window.git_label.text() == "Last commit: EXAMPLE Author"
    assert "@" not in window.git_label.text()
    plain = tmp_path / "plain"
    plain.mkdir()
    shutil.copy(bench_yml, plain / "bench.yml")
    assert window.open_file(plain / "bench.yml")
    assert window.git_label.text() == ""
