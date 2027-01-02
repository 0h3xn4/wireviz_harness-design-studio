# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Edit > Preferences… (`hds.gui.preferences`, `hds.gui.preferences_dialog`): the preferences of
the person on this computer, saved and shown at once.

- the colour scheme (follow the system, light, dark) and the text size (100 % to 200 %) change
  the Workbench at once and are used at the next start (`apply_saved`);
- your name is the first value of *By* of a new change (not the name of the row before: a
  colleague's row then named the wrong engineer) and of *Waived by* (not the login name);
- the team standards folder is the setting of Design > Team standards… (the window follows);
- the row to learn of the start card is the setting of the Help menu;
- *Forget remembered choices* clears what other windows remember, *Restore defaults* the rest;
- nothing of it goes into a project.

Each test fails on 6.46.0 (no Preferences). All values are EXAMPLE data."""

from __future__ import annotations

import datetime
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QKeySequence
from PySide6.QtWidgets import QApplication, QLabel, QMenu

from hds.gui import preferences as pref
from hds.gui import recent
from hds.gui import strings as S
from hds.gui.change_register_dialog import ChangeRegisterDialog
from hds.gui.check_dialog import WaiveDialog
from hds.gui.commands import DocStore
from hds.gui.main_window import MainWindow
from hds.gui.manual_window import window_topic
from hds.gui.preferences_dialog import PreferencesDialog
from hds.gui.standards_dialog import StandardsDialog, standards_folder
from hds.gui.theme import apply_theme, current_theme
from hds.gui.theme.tokens import PX_PER_PT, TYPE_SCALE
from hds.gui.untitled import settings_folder
from hds.gui.window_header import HeadText

YML = """\
connectors:
  J1: {pincount: 2}
  J2: {pincount: 2}
cables:
  W1: {wirecount: 1}
connections:
  - [{J1: [1]}, {W1: [1]}, {J2: [1]}]
"""
BASE_PT = TYPE_SCALE["base"] / PX_PER_PT


@pytest.fixture(autouse=True)
def _look_back(qapp: QApplication) -> Iterator[None]:
    """The theme is one for the whole process: every test ends with the look of the others."""
    yield
    current_theme().set_text_scale(qapp, 1.0)
    apply_theme(qapp, "light")


def _open(window: MainWindow) -> PreferencesDialog:
    window.actions_["preferences"].trigger()
    QApplication.processEvents()
    dialog = window.dialogs["preferences"]
    assert isinstance(dialog, PreferencesDialog)
    return dialog


def test_edit_menu_opens_the_preferences_with_ctrl_comma(window: MainWindow) -> None:
    edit = next(m for m in window.menuBar().findChildren(QMenu) if m.title() == S.MENU_EDIT)
    act = window.actions_["preferences"]
    assert act in edit.actions()
    assert act.shortcut() == QKeySequence("Ctrl+,")
    dialog = _open(window)
    assert dialog.isVisible() and not dialog.isModal()
    assert dialog.windowTitle() == S.PREF_TITLE
    assert window_topic(dialog) == ("GETTING_STARTED.md", "start-the-workbench")
    assert _open(window) is dialog  # one window, shown again


def test_the_colour_scheme_changes_at_once_and_at_the_next_start(
    window: MainWindow, qapp: QApplication
) -> None:
    dialog = _open(window)
    assert dialog.scheme_buttons["system"].isChecked()
    assert dialog.scheme_buttons["system"].text() == S.PREF_SCHEME_SYSTEM_NOW.format(name="light")
    dialog.scheme_buttons["dark"].click()
    assert current_theme().name == "dark" and current_theme().mode == "dark"
    assert recent.settings().value(pref.SCHEME_KEY) == "dark"
    assert dialog.outcome.text() == S.PREF_OUT_SCHEME.format(scheme=S.PREF_SCHEME_DARK)
    apply_theme(qapp, "light")  # as a new start: the saved choice comes back
    pref.apply_saved(qapp)
    assert current_theme().name == "dark"
    dialog.scheme_buttons["system"].click()
    assert current_theme().mode == "system"
    assert not recent.settings().contains(pref.SCHEME_KEY)  # the default is not written


def test_the_text_size_grows_every_window_at_once(window: MainWindow, qapp: QApplication) -> None:
    dialog = _open(window)
    heading = next(w for w in dialog.findChildren(QLabel) if w.text() == S.PREF_LOOK)
    titled = [w for w in dialog.findChildren(HeadText) if w.text() == S.PREF_TITLE]
    assert titled
    before = {id(w): w.font().pointSizeF() for w in titled}
    assert qapp.font().pointSizeF() == pytest.approx(BASE_PT)
    index = dialog.text_size.findData(1.5)
    dialog.text_size.setCurrentIndex(index)
    dialog.text_size.activated.emit(index)
    QApplication.processEvents()
    assert qapp.font().pointSizeF() == pytest.approx(BASE_PT * 1.5)
    assert heading.font().pointSizeF() == pytest.approx(BASE_PT * 1.5)  # follows the app font
    assert window.menuBar().font().pointSizeF() == pytest.approx(BASE_PT * 1.5)
    for w in titled:  # the title of the header has a font of its own: it grows by 1.5 too
        assert w.font().pointSizeF() == pytest.approx(before[id(w)] * 1.5)
    assert recent.settings().value(pref.TEXT_SCALE_KEY) in (1.5, "1.5")
    assert pref.text_scale() == 1.5
    assert dialog.outcome.text() == S.PREF_OUT_TEXT_SIZE.format(percent=150)
    current_theme().set_text_scale(qapp, 1.0)
    assert heading.font().pointSizeF() == pytest.approx(BASE_PT)


def test_saved_values_that_are_not_choices_give_the_defaults() -> None:
    s = recent.settings()
    s.setValue(pref.SCHEME_KEY, "purple")
    s.setValue(pref.TEXT_SCALE_KEY, "huge")
    s.setValue(pref.NAME_KEY, "A.\nPerson\x00  ")
    assert pref.colour_scheme() == "system"
    assert pref.text_scale() == 1.0
    assert pref.your_name() == "A. Person"
    s.setValue(pref.TEXT_SCALE_KEY, 3.0)  # not one of the sizes
    assert pref.text_scale() == 1.0


def test_your_name_is_the_first_value_of_by_for_a_new_change(
    window: MainWindow, tmp_path: Path
) -> None:
    (tmp_path / "W1.yml").write_text(YML, encoding="utf-8")
    (tmp_path / "W1.meta.yaml").write_text(
        "changes:\n  - {version: SV001, date: 2026-12-01, by: EXAMPLE Colleague, text: First}\n",
        encoding="utf-8",
    )
    dialog = _open(window)
    dialog.name.setText("  EXAMPLE   Person ")
    dialog.name.editingFinished.emit()
    assert pref.your_name() == "EXAMPLE Person"
    assert dialog.name.text() == "EXAMPLE Person"
    assert dialog.outcome.text() == S.PREF_OUT_NAME.format(name="EXAMPLE Person")
    assert window.open_file(tmp_path / "W1.yml")
    window.actions_["change_register"].trigger()
    register = window.dialogs["change_register"]
    assert isinstance(register, ChangeRegisterDialog)
    register.today = lambda: datetime.date(2026, 12, 19)
    assert register.add_change("Pin 2 added") == "SV002"
    # the row before named the colleague: a new row names the person who adds it
    assert register.changes[-1].by == "EXAMPLE Person"
    rows = len(register.changes)
    assert register.edit(rows, 3, "Pin 1 moved")  # typed into the empty last row
    assert register.changes[-1].by == "EXAMPLE Person"


def test_without_a_name_a_new_change_keeps_the_name_of_the_row_before(
    window: MainWindow, tmp_path: Path
) -> None:
    (tmp_path / "W1.yml").write_text(YML, encoding="utf-8")
    (tmp_path / "W1.meta.yaml").write_text(
        "changes:\n  - {version: SV001, date: 2026-12-01, by: EXAMPLE Colleague, text: First}\n",
        encoding="utf-8",
    )
    assert pref.your_name() == ""
    assert window.open_file(tmp_path / "W1.yml")
    window.actions_["change_register"].trigger()
    register = window.dialogs["change_register"]
    assert isinstance(register, ChangeRegisterDialog)
    assert register.add_change("Pin 2 added") is not None
    assert register.changes[-1].by == "EXAMPLE Colleague"  # as before


def test_your_name_is_the_first_value_of_waived_by(
    qtbot: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pref, "login_name", lambda: "exlogin")
    finding = SimpleNamespace(rule_id="EXAMPLE", target="EXAMPLE:J1", message="EXAMPLE")
    first = WaiveDialog(DocStore(), finding)
    qtbot.addWidget(first)  # type: ignore[attr-defined]
    assert first.by.text() == "exlogin"  # no name: the login name, as before
    pref.set_your_name("EXAMPLE Person")
    second = WaiveDialog(DocStore(), finding)
    qtbot.addWidget(second)  # type: ignore[attr-defined]
    assert second.by.text() == "EXAMPLE Person"


def test_a_name_typed_and_not_left_is_kept_on_close(window: MainWindow) -> None:
    dialog = _open(window)
    dialog.name.setText("EXAMPLE Person")
    dialog.close()
    assert pref.your_name() == "EXAMPLE Person"


def test_the_team_standards_folder_is_the_one_of_the_standards_window(
    window: MainWindow, tmp_path: Path
) -> None:
    window.show_standards()
    standards = window.dialogs["standards"]
    assert isinstance(standards, StandardsDialog)
    dialog = _open(window)
    default = standards_folder()
    assert dialog.standards.text() == str(default)
    assert not dialog.standards_default.isEnabled()  # nothing chosen: the default is in use
    team = tmp_path / "team-standards"
    team.mkdir()
    dialog.ask_folder = lambda: team  # type: ignore[method-assign]
    assert dialog.change_standards()
    assert standards_folder() == team
    assert dialog.standards.text() == str(team)
    assert str(team) in standards.where.text()  # the open Team standards window follows
    assert dialog.standards_default.isEnabled()
    dialog.standards_default.click()
    assert standards_folder() == default
    assert str(default) in standards.where.text()


def test_the_row_to_learn_is_the_setting_of_the_help_menu(window: MainWindow) -> None:
    dialog = _open(window)
    learn = window.actions_["learn_row"]
    assert dialog.learn.isChecked() and learn.isChecked()
    dialog.learn.click()
    assert not learn.isChecked() and window.start_card.learn_box.isHidden()
    assert dialog.outcome.text() == S.PREF_OUT_LEARN_HIDDEN
    learn.trigger()  # Help > Example and manual on the start card: the window follows
    assert dialog.learn.isChecked()


def test_forget_remembered_choices_keeps_the_recent_files(window: MainWindow) -> None:
    s = recent.settings()
    s.setValue("export/pdf", True)
    s.setValue("pin_face/view", "partner")
    s.setValue("recent_files", ["/EXAMPLE/W1.yml"])
    dialog = _open(window)
    assert sorted(dialog.forget()) == ["export/pdf", "pin_face/view"]
    assert dialog.outcome.text() == S.PREF_OUT_FORGOT.format(n=2)
    s = recent.settings()
    assert not s.contains("export/pdf") and not s.contains("pin_face/view")
    assert s.contains("recent_files")
    assert dialog.forget() == []
    assert dialog.outcome.text() == S.PREF_OUT_FORGOT_NONE


def test_restore_defaults_says_which_name_it_cleared(
    window: MainWindow, qapp: QApplication, tmp_path: Path
) -> None:
    dialog = _open(window)
    dialog.scheme_buttons["dark"].click()
    dialog.choose_text_size(1.3)
    dialog.keep_name("EXAMPLE Person")
    dialog.ask_folder = lambda: tmp_path  # type: ignore[method-assign]
    dialog.change_standards()
    dialog.learn.click()
    recent.settings().setValue("export/pdf", True)
    dialog.restore_button.click()
    assert (pref.colour_scheme(), pref.text_scale(), pref.your_name()) == ("system", 1.0, "")
    assert current_theme().mode == "system"
    assert qapp.font().pointSizeF() == pytest.approx(BASE_PT)
    assert not recent.settings().contains("standards_folder")
    assert not window.start_card.learn_box.isHidden() and dialog.learn.isChecked()
    assert dialog.name.text() == ""
    assert recent.settings().contains("export/pdf")  # the remembered choices stay
    assert dialog.outcome.text() == S.PREF_OUT_RESTORED + S.PREF_OUT_RESTORED_NAME.format(
        name="EXAMPLE Person"
    )


def test_copy_path_copies_the_settings_folder(window: MainWindow) -> None:
    dialog = _open(window)
    assert dialog.settings.text() == str(settings_folder())
    dialog.copy_button.click()
    assert QGuiApplication.clipboard().text() == str(settings_folder())


def test_preferences_write_only_the_settings_file(window: MainWindow, tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    (project / "W1.yml").write_text(YML, encoding="utf-8")
    assert window.open_file(project / "W1.yml")
    before = sorted(p.name for p in project.iterdir())
    dialog = _open(window)
    dialog.scheme_buttons["dark"].click()
    dialog.choose_text_size(1.15)
    dialog.keep_name("EXAMPLE Person")
    dialog.learn.click()
    assert sorted(p.name for p in project.iterdir()) == before
    keys = set(recent.settings().allKeys())
    assert {pref.SCHEME_KEY, pref.TEXT_SCALE_KEY, pref.NAME_KEY} <= keys


def test_every_control_has_a_name_for_a_screen_reader(window: MainWindow) -> None:
    dialog = _open(window)
    for control in (
        dialog.text_size,
        dialog.name,
        *dialog.scheme_buttons.values(),
        dialog.learn,
        dialog.standards_button,
        dialog.copy_button,
        dialog.forget_button,
        dialog.restore_button,
    ):
        assert control.accessibleName(), control.objectName()
    assert dialog.name.accessibleName() == S.PREF_NAME
    assert dialog.text_size.accessibleName() == S.PREF_TEXT_SIZE
    assert dialog.name.focusPolicy() != Qt.FocusPolicy.NoFocus
