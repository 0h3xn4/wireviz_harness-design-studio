# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Config folder safety in the Workbench after the 6.45.0 check (audit verify-6.45, batch F1).

V645-R-01: the Config window wrote into the folder `kinds` itself, or into a folder inside a
kind folder, and the config of every harness stopped loading. V645-R-02: a Config or Types
window left open across Save As wrote into the old project, and the new harness used the old
project's config. V645-R-06: a project with a wrong kind folder opened, and the Config window
took values, without a word."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QFileDialog

from hds.config import load_config
from hds.gui import strings as S
from hds.gui.config_dialog import ConfigDialog
from hds.gui.main_window import MainWindow


def _blank(window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str) -> Path:
    project = tmp_path / name
    project.mkdir()
    target = project / "W1.yml"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(target), ""))
    window.actions_["save"].trigger()
    assert target.is_file()
    return project


def _config(window: MainWindow) -> ConfigDialog:
    window.actions_["config"].trigger()
    dialog = window.dialogs["config"]
    assert isinstance(dialog, ConfigDialog)
    dialog.confirm = lambda *a, **k: True  # type: ignore[method-assign]
    return dialog


def _set(dialog: ConfigDialog, key: str, text: str) -> list[Path]:
    dialog.key.setCurrentText(key)
    assert dialog.key.currentText() == key
    dialog.value.setText(text)
    return dialog.set_value()


def _files(folder: Path) -> list[str]:
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*"))


# ---- V645-R-01 ------------------------------------------------------------------------------
def test_the_folder_kinds_becomes_its_config_folder_with_the_kind_chosen(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = _blank(window, tmp_path, monkeypatch, "proj") / "config"
    dialog = _config(window)
    assert _set(dialog, "plan.cover_company", "EXAMPLE Team")
    dialog.choose_kind("Flatsat")
    dialog.folder.edit.setText(str(config / "kinds"))
    # was: config/kinds/kinds/Flatsat/plan.json, and "kinds/kinds: not a kind folder"
    assert _set(dialog, "plan.cover_title", "FLATSAT") == [
        config / "kinds" / "Flatsat" / "plan.json"
    ]
    assert dialog.folder.folder() == config and dialog.chosen_kind() == "Flatsat"
    load_config(config, "Flatsat")
    dialog.unset_value()
    dialog.choose_kind(None)
    dialog.folder.edit.setText(str(config / "kinds"))
    assert _set(dialog, "plan.cover_title", "ALL") == [config / "plan.json"]
    load_config(config)


def test_a_folder_inside_a_kind_folder_is_refused_before_it_is_made(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = _blank(window, tmp_path, monkeypatch, "proj") / "config"
    dialog = _config(window)
    assert _set(dialog, "plan.cover_company", "EXAMPLE Team")
    (config / "kinds" / "Flatsat").mkdir(parents=True)
    before = _files(config)
    dialog.folder.edit.setText(str(config / "kinds" / "Flatsat" / "extra"))
    assert _set(dialog, "plan.cover_title", "X") == []
    assert "inside the kind folder kinds/Flatsat" in dialog.outcome.text()
    assert _files(config) == before  # no folder "extra" either: it alone stops the config
    load_config(config, "Flatsat")


# ---- V645-R-02 ------------------------------------------------------------------------------
def test_an_open_config_window_follows_save_as_into_another_project(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    a = _blank(window, tmp_path, monkeypatch, "A")
    dialog = _config(window)
    assert _set(dialog, "plan.cover_company", "A Team")
    assert window.config_dir == a / "config"
    b = tmp_path / "B"
    b.mkdir()
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(b / "W1.yml"), ""))
    assert window.save_as()
    QApplication.processEvents()
    assert dialog.isVisible()
    assert window.config_dir is None
    # was: the field still showed A/config, and Set wrote A/config/plan.json
    assert dialog.folder.folder() == b / "config"
    assert S.CONFIG_PROJECT_CHANGED.format(project=b) in dialog.outcome.text()
    before = (a / "config" / "plan.json").read_bytes()
    assert _set(dialog, "plan.cover_title", "MEANT FOR B") == [b / "config" / "plan.json"]
    assert (a / "config" / "plan.json").read_bytes() == before
    assert window.config_dir == b / "config"


def test_a_folder_of_another_project_does_not_become_the_config_of_the_harness(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A folder typed back into the field after the project changed is written, as the person
    asked, but the open harness does not take the other project's config without Use folder."""
    a = _blank(window, tmp_path, monkeypatch, "A")
    (a / "config").mkdir()
    b = tmp_path / "B"
    b.mkdir()
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(b / "W1.yml"), ""))
    window.config_dir = None
    assert window.save_as()
    dialog = _config(window)
    dialog.folder.edit.setText(str(a / "config"))
    assert _set(dialog, "plan.cover_title", "FOR A") == [a / "config" / "plan.json"]
    assert window.config_dir is None  # was: A/config, for the harness of B
    assert S.FOLDER_NONE_IN_USE in dialog.outcome.text()


def test_an_open_types_window_follows_save_as_into_another_project(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hds.gui.types_dialog import TypesDialog

    monkeypatch.setattr(TypesDialog, "confirm", lambda self, lines: True)
    a = _blank(window, tmp_path, monkeypatch, "A")
    types = window.show_types()
    assert isinstance(types, TypesDialog)
    b = tmp_path / "B"
    b.mkdir()
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(b / "W1.yml"), ""))
    assert window.save_as()
    QApplication.processEvents()
    assert types.isVisible()
    assert types.folder == b and types.config_dir == b / "config"  # was: A and A/config
    assert S.TYPES_PROJECT_CHANGED.format(project=b) in types.outcome.text()
    types.joint_prefix.setText("SJ")
    types.joint_prefix_button.click()
    assert (b / "config" / "types.json").is_file()
    assert not (a / "config").exists()  # was: A/config/types.json
    assert window.config_dir == b / "config"
    assert window.types.joint_prefix == "SJ"


def test_a_types_window_with_a_typed_prefix_stays_on_its_project_and_says_so(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hds.gui.types_dialog import TypesDialog

    monkeypatch.setattr(TypesDialog, "confirm", lambda self, lines: True)
    a = _blank(window, tmp_path, monkeypatch, "A")
    types = window.show_types()
    assert isinstance(types, TypesDialog)
    types.joint_prefix.setText("AJ")  # typed for A, not set yet (HF7-07)
    b = tmp_path / "B"
    b.mkdir()
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(b / "W1.yml"), ""))
    assert window.save_as()
    assert types.folder == a
    assert S.TYPES_OTHER_PROJECT.format(project=b, folder=a) == types.outcome.text()
    types.joint_prefix_button.click()
    assert (a / "config" / "types.json").is_file()
    assert window.config_dir is None  # was: A/config, for the harness of B
    assert window.types.joint_prefix != "AJ"


# ---- V645-R-06 ------------------------------------------------------------------------------
def test_a_project_with_a_wrong_kind_folder_says_so_and_takes_no_value(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = tmp_path / "proj"
    config = project / "config"
    (config / "kinds" / "Bench").mkdir(parents=True)  # as 6.43.1 made it (REC-01)
    (config / "plan.json").write_text(json.dumps({"placeholder": True}), encoding="utf-8")
    harness = project / "W1.yml"
    harness.write_text("connectors:\n  X1:\n    pincount: 2\n", encoding="utf-8")
    assert window.open_file(harness)
    # was: "Opened W1.yml. Config: config next to the harness" and nothing more
    status = window.statusBar().currentMessage()
    assert "Opened W1.yml" in status and "kinds/Bench: not a kind folder" in status
    dialog = _config(window)
    assert "cannot be read" in dialog.outcome.text()
    assert "kinds/Bench: not a kind folder" in dialog.outcome.text()
    before = (config / "plan.json").read_bytes()
    assert _set(dialog, "plan.cover_title", "X") == []  # was: written, and never read
    assert "Nothing was written" in dialog.outcome.text()
    assert (config / "plan.json").read_bytes() == before
