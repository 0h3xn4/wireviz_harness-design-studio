# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
# mypy: disable-error-code="no-untyped-def,no-untyped-call"
"""*Settings > All settings* (5.2.0, pull request 3; design section 4.3; REQ-REACH-03): one row per
setting with its object name, an edit is one undo step, a refused value keeps its error under the
field and changes nothing, *Reset* gives the default again, the links open the place of a setting
that has one, a frozen value has its editor off with the reason, the filter, and the button of the
Assumptions window. The layout at 1024 x 700 and 1440 x 900 in both themes is in
`tests/layout_cases.py` (the view `settings/all`)."""

import pytest

pytest.importorskip("PySide6")
pytestmark = pytest.mark.gui

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication, QLineEdit  # noqa: E402

from harness_design_studio.core import settings, templates  # noqa: E402
from harness_design_studio.gui import strings  # noqa: E402
from harness_design_studio.gui.all_settings import (  # noqa: E402
    SettingRow,
    SettingState,
    place_of,
)
from harness_design_studio.gui.main_window import MainWindow  # noqa: E402
from harness_design_studio.gui.theme import ThemeManager  # noqa: E402


@pytest.fixture
def win(qtbot, tmp_path):
    folder = tmp_path / "fs"
    templates.create_project(folder, "first-steps")
    w = MainWindow(QSettings(str(tmp_path / "ui.ini"), QSettings.Format.IniFormat), ThemeManager(), first_run=False)  # fmt: skip
    w.ask_choice = lambda t, x, b: 1  # type: ignore[assignment]
    qtbot.addWidget(w)
    w.resize(1440, 900)
    w.show()
    QApplication.processEvents()
    assert w.open_project(folder)
    w.set_area("settings")
    w.settings_page.show_section("all")
    w._show_segmentation()
    QApplication.processEvents()
    return w


def _type(edit: QLineEdit, text: str) -> None:
    edit.setFocus()
    edit.setText(text)
    edit.editingFinished.emit()
    QApplication.processEvents()


def _value(win, file: str, key: str) -> object:
    cfg = win.ctl.project.config.get(file)
    return cfg.values.get(key) if cfg is not None else None


def test_every_setting_has_one_row_with_its_object_name(win) -> None:
    section = win.settings_page.all_settings
    every = [*settings.SETTINGS, *settings.PLAN_SETTINGS]
    assert list(section.rows) == [s.id for s in every]
    for s in every:
        row = section.findChild(SettingRow, f"setting-{s.file}-{s.key}")
        assert row is not None, s.id
        assert (row.link is not None) == bool(place_of(s)), s.id
        assert s.range in row.range.text() and s.what in row.title.toolTip()
    linked = [s for s in every if place_of(s)]
    # 29 engineering values, 11 of Settings > Project (5 in Release rules), wire colours, 3 plans
    assert len(linked) == 44


def test_an_edit_is_one_undo_step_and_reset_gives_the_default(win) -> None:
    row = win.settings_page.all_settings.rows["naming.harness"]
    assert row.edit is not None and row.edit.text() == "W{n:03d}"
    _type(row.edit, "H{n:03d}")
    assert _value(win, "naming", "harness") == "H{n:03d}"
    assert not row.error.isVisible()
    assert win.ctl.history.next_undo_label == strings.STEP_SET_SETTING.format("naming.harness")
    win.ctl.undo()
    QApplication.processEvents()
    assert _value(win, "naming", "harness") == "W{n:03d}"
    assert row.edit.text() == "W{n:03d}"
    model = win.settings_page.all_settings.rows["model.cut_allowance_m"]
    assert model.edit is not None
    _type(model.edit, "0,25")
    assert _value(win, "model", "cut_allowance_m") == 0.25
    assert model.reset is not None and model.reset.isEnabled()
    model.reset.click()
    QApplication.processEvents()
    assert _value(win, "model", "cut_allowance_m") is None
    assert strings.ALL_SETTINGS_ORIGIN_DEFAULT in model.origin.text()


def test_a_refused_value_stays_with_its_error_and_changes_nothing(win) -> None:
    row = win.settings_page.all_settings.rows["naming.harness"]
    assert row.edit is not None
    steps = win.ctl.history.revision
    _type(row.edit, "H")
    assert row.error.isVisible() and "put {n} in it" in row.error.text()
    assert row.edit.text() == "H"  # what the person typed stays, to correct it
    assert _value(win, "naming", "harness") == "W{n:03d}"
    assert win.ctl.history.revision == steps
    _type(row.edit, "H{n:02d}")
    assert not row.error.isVisible() and _value(win, "naming", "harness") == "H{n:02d}"


def test_a_choice_and_a_flag_are_set_from_their_combo(win) -> None:
    section = win.settings_page.all_settings
    fit = section.rows["model.pin_fit_strategy"]
    assert fit.combo is not None and fit.combo.currentData() is None
    fit.combo.setCurrentIndex(fit.combo.findData("spread"))
    QApplication.processEvents()
    assert _value(win, "model", "pin_fit_strategy") == "spread"
    pyro = section.rows["segregation.forbid_pyro_with_other"]
    assert pyro.combo is not None
    pyro.combo.setCurrentIndex(pyro.combo.findData(False))
    QApplication.processEvents()
    assert _value(win, "segregation", "forbid_pyro_with_other") is False
    fit.combo.setCurrentIndex(0)  # the tool's default
    QApplication.processEvents()
    assert _value(win, "model", "pin_fit_strategy") is None


def test_the_links_open_the_place_of_the_setting(win) -> None:
    section = win.settings_page.all_settings
    page = win.settings_page
    section.rows["segmentation.mode"].link.click()
    assert page.current_section() == "project"
    page.show_section("all")
    section.rows["harness_plan.colour_rule"].link.click()
    assert page.current_section() == "harness_plan"
    section.rows["derating.bundle_derating"].link.click()
    QApplication.processEvents()
    dialog = win.checks_panel.config_dialog()
    assert dialog is not None and dialog.isVisible()
    dialog.close()


def test_a_frozen_value_has_its_editor_off_with_the_reason(qtbot) -> None:
    s = settings.setting("segregation", "forbid_pyro_with_other")
    assert s is not None
    row = SettingRow(ThemeManager(), s, "", lambda f, k, v: None, lambda p, f, k: None)
    qtbot.addWidget(row)
    why = "Harness W001 is released; make a new version to change it."
    row.show_state(SettingState(s, True, "project", False, "yes", "yes", "", why))
    assert row.combo is not None and not row.combo.isEnabled()
    assert row.reset is not None and not row.reset.isEnabled()
    assert why in row.origin.text()


def test_the_filter_finds_a_row_by_its_label_or_its_key(win) -> None:
    section = win.settings_page.all_settings
    section.filter.setText("pair")
    assert section.rows["naming.pair_suffixes"].isVisibleTo(section)
    assert not section.rows["model.length_model"].isVisibleTo(section)
    section.filter.setText("naming.wire")
    assert section.rows["naming.wire"].isVisibleTo(section)
    assert not section.rows["naming.harness"].isVisibleTo(section)
    section.filter.setText("zzz-nothing")
    assert section.none.isVisibleTo(section) and "zzz-nothing" in section.none.text()
    win.settings_page.show_setting("model.length_model")
    assert section.filter.text() == "" and section.rows["model.length_model"].isVisibleTo(section)


def test_the_assumptions_window_opens_all_settings(win) -> None:
    from harness_design_studio.gui.assumptions_dialog import AssumptionsDialog

    win.set_area("home")
    dialog = AssumptionsDialog(win, win.theme, win.ctl.project, change_settings=win.all_settings_flow)  # fmt: skip
    assert dialog.change.isVisibleTo(dialog)
    assert "Settings > All settings" in dialog.how.text()
    dialog.change.click()
    QApplication.processEvents()
    assert win.area_stack.currentWidget() is win.settings_page
    assert win.settings_page.current_section() == "all"
