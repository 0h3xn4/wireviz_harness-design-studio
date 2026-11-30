# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
# mypy: disable-error-code="no-untyped-def,no-untyped-call"
"""5.2.0, pull request 4 (design sections 6.2 to 6.4): the group *Release rules* and the group
*Parts library* of Settings > Project, and the run record of the Export window. Each rule is one
undo step through its planner; a refused value shows the planner's words and changes nothing; the
rows of these settings on *All settings* link here; the run record is written only when ticked,
beside the outputs and outside the checked files."""

import pytest

pytest.importorskip("PySide6")
pytestmark = pytest.mark.gui

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication, QLineEdit  # noqa: E402

from harness_design_studio.core import templates  # noqa: E402
from harness_design_studio.core.run_record import FILE_NAME  # noqa: E402
from harness_design_studio.gui.export_dialog import ExportDialog  # noqa: E402
from harness_design_studio.gui.main_window import MainWindow  # noqa: E402
from harness_design_studio.gui.theme import ThemeManager  # noqa: E402
from tests.ux_rel import flatsat_controller, outputs_of, themed  # noqa: E402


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
    w.settings_page.show_section("project")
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


def test_the_two_switches_are_one_undo_step_each(win) -> None:
    rules = win.settings_page.release_rules
    assert not rules.distinct.isChecked() and not rules.asbuilt.isChecked()
    rules.distinct.click()
    QApplication.processEvents()
    assert _value(win, "naming", "release_distinct_roles") is True
    win.ctl.undo()
    QApplication.processEvents()
    assert _value(win, "naming", "release_distinct_roles") is None
    assert not rules.distinct.isChecked()
    rules.asbuilt.click()
    QApplication.processEvents()
    assert _value(win, "naming", "release_requires_asbuilt") is True
    rules.asbuilt.click()  # off takes the key out: the default again
    QApplication.processEvents()
    assert _value(win, "naming", "release_requires_asbuilt") is None


def test_a_tolerance_is_set_and_a_refused_one_shows_the_reason(win) -> None:
    rules = win.settings_page.release_rules
    _type(rules.cut, "10")
    assert _value(win, "generation", "asbuilt_cut_tolerance_mm") == 10.0
    assert not rules.error.isVisible()
    steps = win.ctl.history.revision
    _type(rules.strip, "-1")
    assert rules.error.isVisible() and "asbuilt_strip_tolerance_mm" in rules.error.text()
    assert _value(win, "generation", "asbuilt_strip_tolerance_mm") is None
    assert win.ctl.history.revision == steps
    _type(rules.strip, "1,5")
    assert _value(win, "generation", "asbuilt_strip_tolerance_mm") == 1.5
    _type(rules.cut, "")  # empty: not set again
    assert _value(win, "generation", "asbuilt_cut_tolerance_mm") is None


def test_the_counterpart_words_and_their_two_buttons(win) -> None:
    rules = win.settings_page.release_rules
    assert not rules.counterparts_default.isEnabled()  # the tool's table is in force already
    _type(rules.counterparts, "TX=RX, MOSI=MISO")
    assert _value(win, "naming", "signal_counterparts") == [["TX", "RX"], ["MOSI", "MISO"]]
    rules.counterparts_none.click()
    QApplication.processEvents()
    assert _value(win, "naming", "signal_counterparts") == []
    assert not rules.counterparts_none.isEnabled()
    rules.counterparts_default.click()
    QApplication.processEvents()
    assert _value(win, "naming", "signal_counterparts") is None
    _type(rules.counterparts, "TX")
    assert rules.error.isVisible() and "is not a pair of words" in rules.error.text()


def test_the_rows_of_all_settings_link_to_the_group(win) -> None:
    section = win.settings_page.all_settings
    for key in (
        "naming.release_distinct_roles",
        "naming.release_requires_asbuilt",
        "naming.signal_counterparts",
        "generation.asbuilt_cut_tolerance_mm",
        "generation.asbuilt_strip_tolerance_mm",
    ):
        row = section.rows[key]
        assert row.link is not None and row.edit is None and row.combo is None, key
    win.settings_page.show_section("all")
    section.rows["naming.release_distinct_roles"].link.click()
    assert win.settings_page.current_section() == "project"


def test_the_parts_library_is_saved_as_one_step_and_a_bad_date_is_refused(win) -> None:
    group = win.settings_page.parts_library
    assert not group.save.isEnabled()  # nothing changed yet
    group.fields["version"].setText("B")
    group.fields["version"].textEdited.emit("B")
    group.fields["date"].setText("2026-11-30")
    group.fields["date"].textEdited.emit("2026-11-30")
    assert group.save.isEnabled()
    group.save.click()
    QApplication.processEvents()
    info = win.ctl.project.library_info
    assert (info.version, info.date) == ("B", "2026-11-30")
    assert not group.error.isVisible() and not group.save.isEnabled()
    win.ctl.undo()
    QApplication.processEvents()
    assert win.ctl.project.library_info.date != "2026-11-30"
    assert group.fields["date"].text() != "2026-11-30"
    group.fields["date"].setText("30.11.2026")
    group.fields["date"].textEdited.emit("30.11.2026")
    group.save.click()
    QApplication.processEvents()
    assert group.error.isVisible() and "YYYY-MM-DD" in group.error.text()
    assert win.ctl.project.library_info.date != "30.11.2026"


def test_the_run_record_is_written_only_when_ticked(tmp_path) -> None:
    ctl = flatsat_controller(tmp_path)
    dlg = ExportDialog(ctl, themed())
    assert not dlg.run_record.isChecked() and dlg.run_record.toolTip()
    assert dlg.run() is not None
    folder = outputs_of(ctl)
    assert not (folder / FILE_NAME).exists()
    manifest = sorted(p.name for p in folder.iterdir())
    dlg.run_record.setChecked(True)
    assert dlg.run() is not None
    assert (folder / FILE_NAME).is_file()
    assert sorted(p.name for p in folder.iterdir() if p.name != FILE_NAME) == manifest
