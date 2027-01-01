# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Recreate-from-blank fixes of the Workbench (audit recreate-6.43, batches A, B and C): each
test starts in an empty folder and drives the windows as a person does.

REC-01/02 the kind of the values is chosen from the kinds of the project; REC-03 the first config
folder is proposed and used at once; REC-04 Types… of a blank project is used at once; REC-05 the
sources of parts keys and parts; REC-06 one part in Parts list…; REC-07 the project's own
workmanship processes; REC-08 Edit… of a list or mapping; REC-20 the start row comes back."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from PySide6.QtWidgets import QFileDialog

from hds.config import load_config
from hds.gui import strings as S
from hds.gui.config_dialog import ConfigDialog
from hds.gui.config_value_editor import ValueEditor, rows_of, shape_of, value_of
from hds.gui.main_window import MainWindow
from hds.gui.part_list_dialog import PartListDialog

TYPES = {
    "harness_kinds": {"Bench": {"name": "EGSE bench cable"}},
    "terminations": {"IDC": {"name": "insulation displacement", "crimped": False}},
}


def _blank(window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A blank project: an empty folder with one new harness saved in it."""
    project = tmp_path / "proj"
    project.mkdir()
    target = project / "W1.yml"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(target), ""))
    window.actions_["save"].trigger()
    assert target.is_file() and window.config_dir is None
    return project


def _config(window: MainWindow) -> ConfigDialog:
    window.actions_["config"].trigger()
    dialog = window.dialogs["config"]
    assert isinstance(dialog, ConfigDialog)
    dialog.confirm = lambda *a, **k: True  # type: ignore[method-assign]
    return dialog


def _set(dialog: ConfigDialog, key: str, text: str, source: str = "") -> list[Path]:
    dialog.key.setCurrentText(key)
    assert dialog.key.currentText() == key, f"{key} is not in the key list"
    dialog.value.setText(text)
    if source:
        assert dialog.source.isEnabled(), f"{key} has no source field"
        dialog.source.setText(source)
    return dialog.set_value()


# ---- REC-03 / REC-04: the first config folder of a blank project ---------------------------------
def test_the_first_config_folder_is_proposed_and_used_at_once(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _blank(window, tmp_path, monkeypatch)
    dialog = _config(window)
    assert dialog.folder.folder() == project / "config"  # was: an empty field
    assert S.CONFIG_PROPOSED.format(folder=project / "config") == dialog.outcome.text()
    assert _set(dialog, "plan.cover_company", "EXAMPLE Team") == [project / "config" / "plan.json"]
    assert window.config_dir == project / "config"  # was: not used until Use folder
    assert S.FOLDER_NONE_IN_USE not in dialog.outcome.text()


def test_the_project_folder_is_not_taken_for_the_config_folder_unasked(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _blank(window, tmp_path, monkeypatch)
    dialog = _config(window)
    asked: list[tuple[str, Path | None]] = []
    answers = ["cancel", "proposal", "here"]

    def ask(text: str, proposal: Path | None) -> str:
        asked.append((text, proposal))
        return answers.pop(0)

    dialog.ask_place = ask  # type: ignore[method-assign]
    dialog.folder.edit.setText(str(project))  # the natural pick: the project folder
    assert _set(dialog, "derating.contact_current_factor", "0.5") == []
    assert not (project / "derating.json").exists() and window.config_dir is None
    assert str(project) in asked[0][0] and asked[0][1] == project / "config"
    # the proposed folder: config in the project folder
    dialog.folder.edit.setText(str(project))
    assert _set(dialog, "derating.contact_current_factor", "0.5")
    assert (project / "config" / "derating.json").is_file()
    assert window.config_dir == project / "config"
    # written there anyway, when the person says so; asked once for that folder
    dialog.folder.edit.setText(str(project))
    assert _set(dialog, "derating.contact_current_factor", "0.6")
    assert (project / "derating.json").is_file()
    assert _set(dialog, "derating.contact_current_factor", "0.7")
    assert len(asked) == 3


def test_types_of_a_blank_project_are_used_by_the_open_harness(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _blank(window, tmp_path, monkeypatch)
    from hds.gui.types_dialog import TypesDialog

    monkeypatch.setattr(TypesDialog, "confirm", lambda self, lines: True)
    dialog = window.show_types()
    assert isinstance(dialog, TypesDialog)
    dialog.joint_prefix.setText("SJ")
    dialog.joint_prefix_button.click()
    assert (project / "config" / "types.json").is_file()
    assert window.config_dir == project / "config"  # was: None until the next open
    assert window.types.joint_prefix == "SJ"  # the next joint is SJ1, not S1


def test_types_of_the_system_tab_are_used_by_the_open_harness(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hds.gui.types_dialog import TypesDialog

    project = _blank(window, tmp_path, monkeypatch)
    editor = window.create_project_diagram(project)
    assert editor is not None
    monkeypatch.setattr(TypesDialog, "confirm", lambda self, lines: True)
    editor.actions_["types"].trigger()
    types = editor.types_dialog
    assert types is not None
    types.joint_prefix.setText("SJ")
    types.joint_prefix_button.click()
    assert window.config_dir == project / "config"
    assert window.types.joint_prefix == "SJ"


# ---- REC-01 / REC-02: the harness kind of the values ---------------------------------------------
def test_a_kind_folder_of_no_kind_is_refused_and_a_case_slip_is_mended(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _blank(window, tmp_path, monkeypatch)
    config = project / "config"
    dialog = _config(window)
    assert _set(dialog, "plan.cover_company", "EXAMPLE Team")
    # Bench is no kind of a blank project: the person types its folder anyway
    dialog.folder.edit.setText(str(config / "kinds" / "Bench"))
    assert _set(dialog, "plan.cover_title", "FLATSAT BENCH") == []
    assert "Bench is no harness kind" in dialog.outcome.text()
    assert not (config / "kinds").exists()
    load_config(config)  # was: "kinds/Bench: not a kind folder", for every harness
    # a case slip of a kind of the project: the window chooses the config folder and the kind
    dialog.folder.edit.setText(str(config / "kinds" / "flatsat"))
    assert _set(dialog, "plan.cover_title", "FLATSAT") == [
        config / "kinds" / "Flatsat" / "plan.json"
    ]
    assert dialog.folder.folder() == config and dialog.chosen_kind() == "Flatsat"
    assert dialog.kind.currentText() == S.CONFIG_KIND_OWN.format(kind="Flatsat")
    assert window.config_dir == config
    load_config(config)
    # Unset removes the kind file and the folders it left empty
    dialog.unset_value()
    assert not (config / "kinds").exists()
    assert dialog.kind.currentText() == "Flatsat"


def test_use_folder_on_a_kind_folder_uses_its_config_folder(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _blank(window, tmp_path, monkeypatch)
    config = project / "config"
    (config / "kinds" / "Flatsat").mkdir(parents=True)
    dialog = _config(window)
    dialog.folder.edit.setText(str(config / "kinds" / "Flatsat"))
    assert dialog.use_folder() == config
    assert window.config_dir == config  # was: the kind folder, as the config of every harness
    assert dialog.chosen_kind() == "Flatsat"
    assert S.RULES_USE_FOLDER.format(folder=config) in dialog.outcome.text()


def test_a_kind_made_in_types_is_offered_and_gets_its_own_files(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _blank(window, tmp_path, monkeypatch)
    config = project / "config"
    config.mkdir()
    (config / "types.json").write_text(json.dumps(TYPES), encoding="utf-8")
    dialog = _config(window)
    kinds = [dialog.kind.itemData(i) for i in range(dialog.kind.count())]
    assert kinds[0] is None and "Bench" in kinds
    dialog.choose_kind("Bench")
    keys = [dialog.key.itemText(i) for i in range(dialog.key.count())]
    assert not any(k.startswith("library.") for k in keys)  # no library.json in a kind
    assert _set(dialog, "plan.cover_title", "FLATSAT BENCH") == [
        config / "kinds" / "Bench" / "plan.json"
    ]
    assert _set(dialog, "plan.placeholder", "false")
    assert load_config(config, "Bench").file("plan").values()["cover_title"] == "FLATSAT BENCH"
    dialog.choose_kind(None)
    assert dialog.value.text() == ""  # the base plan.json has no cover title


# ---- REC-05 / REC-07: sources of parts keys, the project's own processes -------------------------
def test_sources_of_parts_keys_and_own_processes_are_made_in_the_window(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _blank(window, tmp_path, monkeypatch)
    config = project / "config"
    config.mkdir()
    (config / "types.json").write_text(json.dumps(TYPES), encoding="utf-8")
    dialog = _config(window)
    families = '{"Micro-D": {"match": ["M83513/*"], "ratings": {"contact_current_a": 3}}}'
    assert _set(dialog, "parts.families", families, source="EXAMPLE: data sheet")
    parts = json.loads((config / "parts.json").read_text(encoding="utf-8"))
    assert parts["_sources"] == {"families": "EXAMPLE: data sheet"}
    assert _set(dialog, "workmanship.references.IDC", "EX-WI-7", source="EXAMPLE: bench")
    work = json.loads((config / "workmanship.json").read_text(encoding="utf-8"))
    assert work["references"] == {"IDC": "EX-WI-7"}
    assert work["_sources"] == {"references.IDC": "EXAMPLE: bench"}


# ---- REC-08: a list or mapping in a table; slips named -------------------------------------------
def test_edit_sets_a_mapping_from_a_table(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _blank(window, tmp_path, monkeypatch)
    dialog = _config(window)
    dialog.key.setCurrentText("colours.signal_colours")
    assert dialog.edit_button.isEnabled()
    editor = dialog.edit_value()
    assert isinstance(editor, ValueEditor) and editor.shape == "map_list"
    assert editor.table is not None
    editor.table.item(0, 0).setText("*_P")
    editor.table.item(0, 1).setText("RD, OG")
    editor.add_row(["*_N", "BK"])
    assert editor.try_set()
    data = json.loads((project / "config" / "colours.json").read_text(encoding="utf-8"))
    assert data["signal_colours"] == {"*_P": ["RD", "OG"], "*_N": ["BK"]}
    dialog.key.setCurrentText("plan.cover_title")
    assert not dialog.edit_button.isEnabled()  # a single value: the Value field
    dialog.key.setCurrentText("emc.same_class_one_bundle")
    assert dialog.choices.stringList() == ["true", "false"]


def test_a_slip_in_a_structured_value_is_named(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _blank(window, tmp_path, monkeypatch)
    dialog = _config(window)
    assert _set(dialog, "emc.conflicting_class_pairs", '[["PWR", "DATA"]') == []
    assert "JSON: Expecting ',' delimiter, line 1, column 17" in dialog.outcome.text()
    wrong = '{"Micro-D": {"match": ["M83513/*"], "ratings": {"contact_current": 3}}}'
    assert _set(dialog, "parts.families", wrong) == []
    assert "Did you mean contact_current_a?" in dialog.outcome.text()
    # the notes with headings: JSON on several lines, the slip named before anything is set
    dialog.key.setCurrentText("plan.notes")
    editor = dialog.edit_value()
    assert isinstance(editor, ValueEditor) and editor.json_box is not None
    editor.json_box.setPlainText('[\n  "Levels",\n  {"heading": "A" "lines": ["x"]}\n]')
    assert not editor.try_set()
    assert "line 3" in editor.problem.text()


def test_the_table_shapes_of_the_keys() -> None:
    from hds.config import split_target

    def shape(target: str) -> str | None:
        return shape_of(split_target(target)[2].schema)

    assert shape("segregation.level_pairs_to_separate") == "pairs"
    assert shape("emc.shielded_signals") == "list"
    assert shape("plan.release_blockers") == "list"
    assert shape("naming.signal_map") == "map"
    assert shape("derating.bundle_factor_by_count") == "map"
    assert shape("colours.signal_colours") == "map_list"
    assert shape("plan.notes") == "json"
    assert shape("plan.result_words") == "json"
    assert shape("parts.families") == "json"
    assert shape("plan.cover_title") is None
    assert shape("derating.contact_current_factor") is None
    assert rows_of("pairs", [["28V", "3V3"]]) == [["28V", "3V3"]]
    assert value_of("map", [["1", "1"], ["2", "0.8"], ["", ""]], numbers=True) == (
        {"1": 1, "2": 0.8},
        "",
    )
    assert value_of("map", [["1", "x"]], numbers=True)[1] == S.VALUE_EDIT_NUMBER.format(
        row=1, text="x"
    )
    assert value_of("pairs", [["A", ""]])[1] == S.VALUE_EDIT_HALF.format(row=1)
    assert value_of("list", [[""]])[1] == S.VALUE_EDIT_EMPTY


# ---- REC-06: one part in Parts list… ------------------------------------------------------------
def test_a_part_is_made_changed_and_removed_in_the_parts_list(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _blank(window, tmp_path, monkeypatch)
    config = project / "config"
    dialog = _config(window)
    parts = dialog.show_part_list()
    assert isinstance(parts, PartListDialog)
    parts.confirm = lambda *a, **k: True  # type: ignore[method-assign]
    parts.new_part()
    parts.pid.setText("EX-CON-9")
    parts.texts["category"].setCurrentText("connector")  # type: ignore[union-attr]
    parts.texts["part_number"].setText("EX-9S")  # type: ignore[union-attr]
    parts.texts["approval"].setCurrentText("approved")  # type: ignore[union-attr]
    parts.ratings["contact_current_a"].setText("5")
    parts.numbers["mass_g"].setText("8,5")  # a decimal comma is read too
    parts.marks["unverified"].setChecked(True)
    parts.source.setText("EXAMPLE: data sheet")
    assert parts.save_part() == config / "parts.json"
    assert window.config_dir == config  # the first write of a blank project: used at once
    data = json.loads((config / "parts.json").read_text(encoding="utf-8"))
    assert data["parts"]["EX-CON-9"] == {
        "category": "connector",
        "part_number": "EX-9S",
        "approval": "approved",
        "ratings": {"contact_current_a": 5.0},
        "mass_g": 8.5,
        "unverified": True,
    }
    assert data["_sources"] == {"EX-CON-9": "EXAMPLE: data sheet"}
    assert S.PARTLIST_PLACEHOLDER in parts.outcome.text()
    assert parts.table.rowCount() == 1
    # change: choose the row, untick the mark after checking the data sheet
    parts.new_part()
    assert parts.choose("EX-CON-9") and parts.ratings["contact_current_a"].text() == "5"
    assert parts.source.text() == "EXAMPLE: data sheet"
    parts.marks["unverified"].setChecked(False)
    assert parts.save_part()
    rec = json.loads((config / "parts.json").read_text(encoding="utf-8"))["parts"]["EX-CON-9"]
    assert rec["unverified"] is False
    assert parts.save_part() is None  # nothing changed: nothing written, nothing asked
    assert S.PARTLIST_NO_CHANGE.format(pid="EX-CON-9") == parts.outcome.text()
    # a number that is none is refused before anything is asked
    parts.numbers["mass_g"].setText("heavy")
    assert parts.save_part() is None and "not a number" in parts.outcome.text()
    parts.numbers["mass_g"].setText("8.5")
    assert parts.remove_part() == config / "parts.json"
    data = json.loads((config / "parts.json").read_text(encoding="utf-8"))
    assert data["parts"] == {} and "_sources" not in data
    assert parts.table.rowCount() == 0 and parts.pid.text() == ""


# ---- REC-20: the row to learn of the start card comes back ---------------------------------------
def test_the_hidden_start_row_comes_back_from_the_help_menu(window: MainWindow) -> None:
    action = window.actions_["learn_row"]
    help_menu = next(m for m in window.menuBar().actions() if m.text() == S.MENU_HELP).menu()
    assert action in help_menu.actions()  # type: ignore[union-attr]
    card = window.start_card
    card.set_learn_hidden(False)
    assert action.isChecked()
    card.hide_learn_button.click()
    assert card.learn_box.isHidden() and not action.isChecked()
    action.trigger()  # was: no way back in the Workbench
    assert not card.learn_box.isHidden() and action.isChecked()
    action.trigger()
    assert card.learn_box.isHidden()
    card.set_learn_hidden(False)
