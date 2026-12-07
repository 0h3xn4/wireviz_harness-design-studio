# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
# mypy: allow-untyped-calls, no-warn-unused-ignores
"""Render screenshots of the real Qt editor (offscreen) into docs/ux/qt for the docs and the UX review.
Files 01 to 13 show the built-in sample; 14 and up show the views and dialogs of the editor on the
flatsat example, as the Electrical / AIT engineer (project tree, Harness, Lists, Checks, Releases, engineering values, export, import
wizard, release dialog, new project, stale banner, the two Settings sections of the harness plans, the pin rows of a
connector of 4.0.0: the Devices tab and the dialog, and the fields of format 5 of 5.0.0: the Devices tab with a pin
current and a checked device, and the window Change group with where the shield ends land). Usage: python -m
tools.gui_screenshots"""

import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from PySide6.QtCore import QSettings
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication, QDialog

from harness_design_studio.gui.main_window import MainWindow
from harness_design_studio.gui.theme import ThemeManager
from harness_design_studio.resources import examples_path

OUT = Path(__file__).resolve().parents[1] / "docs" / "ux" / "qt"
CSV = (
    "Interface,Type,From unit,To unit,Redundancy\nIF-010,Primary power,PCDU,OBC,nominal\n"
    "IF-011,CAN,OBC,RW1,nominal\nIF-012,RS-422,OBC,PCDU,nominal\nIF-013,RS-423,OBC,RW1,nominal\n"
    "IF-TM-RW1,Discrete / bilevel,OBC,PCDU,nominal\nIF-014,Primary power,PCDU,GHOST,nominal\n"
)

MainWindow.start_with_sample = True  # the pictures and measurements show the sample
MainWindow.workbench_default = False  # (and the full window of 5.3.0)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication(sys.argv)
    settings = QSettings(str(Path(tempfile.mkdtemp()) / "ui.ini"), QSettings.Format.IniFormat)
    win = MainWindow(settings, ThemeManager(), first_run=False)
    win.ask_choice = lambda t, x, b: 1  # type: ignore[assignment]
    win.set_role("electrical")
    win.resize(1440, 900)
    win.show()
    win.go_to("diagram")  # (a project opens on the Next step page for the Systems engineer)

    def shot(name: str, widget: object = None) -> None:
        if widget is None:
            _settle(win)  # the check has finished, so the pictures do not depend on timing
        win.jobs.finish("")  # not the time of the last check: it differs on every run
        app.processEvents()
        (widget or win).grab().save(str(OUT / f"{name}.png"))  # type: ignore[attr-defined]
        print(name)

    def action(name: str) -> QAction:
        a = next((x for x in win.findChildren(QAction) if x.objectName() == name), None)
        assert a is not None, name
        return a

    app.processEvents()
    win.show_landing()  # the start of the program: Home, with the question of the first start
    win.home_page.show_role_question(True)
    shot("01-first-start-home")
    win.home_page.show_role_question(False)
    win.go_to("diagram")
    win.view.fit()
    shot("02-guided-main")
    action("menu-add-sensor").trigger()  # Edit > Add unit (was the Palette's button)
    action("menu-connect-power_primary").trigger()  # Edit > Connect with
    win.ctl.pick("PCDU")  # first device picked: the devices that can take the type light up
    shot("03-connect-compatible-highlight")
    win.ctl.end_connect()
    win.ctl.set_mode("expert")
    action("menu-connect-power_primary").trigger()
    shot("04-expert-connectors")
    win.ctl.end_connect()
    win.ctl.select("unit", "RW1")
    shot("05-expert-properties")
    win.ctl.set_mode("guided")
    win.ctl.redundant_copy("RW1")
    win.dock_right.show()
    win.inspector.show_tab("problems")
    shot("06-redundant-copy-and-problems")
    win.ctl.select("interface", "IF-TM-RW1")
    win.show_interfaces()
    shot("07-interface-table")
    win.left_tabs.setCurrentIndex(win.left_tabs.index_of("tree"))
    win.inspector.show_tab("inspector")

    def import_dialog(d):  # type: ignore[no-untyped-def]
        d.resize(900, 640)
        d.text.setPlainText(CSV)
        d.show()
        shot("08-import-preview", d)

    win.run_dialog = lambda d: (import_dialog(d), 0)[1]  # type: ignore[assignment,no-untyped-call]
    win.import_flow()
    win.ctl.select("unit", "OBC")

    def delete_dialog(d):  # type: ignore[no-untyped-def]
        d.show()
        shot("09-delete-impact", d)

    win.run_dialog = lambda d: (delete_dialog(d), 0)[1]  # type: ignore[assignment,misc]
    win.delete_btn.click()
    from harness_design_studio.core import checks

    f = checks.open_findings(win.ctl.project)
    cross = next(x for x in f if x.can_waive)

    def waive_dialog(d):  # type: ignore[no-untyped-def]
        d.show()
        d.text.setPlainText("short")
        d.ok.click()
        shot("10-waiver-requires-justification", d)

    win.run_dialog = lambda d: (waive_dialog(d), 0)[1]  # type: ignore[assignment,misc]
    win.waive_flow(cross)

    win.open_commands()  # the palette is an overlay over the window, not a dialog
    assert win.command_palette is not None
    win.command_palette.input.setText("conn")
    shot("11-command-palette")
    win.command_palette.dismiss()
    win.act_dark.trigger()
    shot("12-dark-theme")
    win.act_dark.trigger()
    win.scale_actions[150].trigger()
    shot("13-scale-150")
    win.scale_actions[100].trigger()
    win.ctl.release()
    views()
    wizard_and_release()
    pin_rows()
    format5()
    return 0


def _work_folder(name: str) -> Path:
    """A folder with a fixed name (the status bar shows the project path, so a random one would
    make the pictures differ from run to run)."""
    folder = Path(tempfile.gettempdir()) / "harness-screenshots" / name
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    return folder


def _wait(ms: int) -> None:
    """Wait while the event loop runs. A sleep (not QTest.qWait) lets the background threads have
    the interpreter lock: with qWait an export worker made hardly any progress."""
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(0.02)


def _settle(win: MainWindow, ms: int = 400, timeout: int = 30000) -> None:
    """Let timers and background jobs finish: wait until the design rule check has a current result."""
    _wait(ms)
    waited = 0
    while (win.ctl.drc_busy() or not win.ctl.drc_current) and waited < timeout:
        _wait(200)
        waited += 200
    waited = 0
    while win.toasts.isVisible() and waited < 8000:  # a message goes away after 5 s
        _wait(200)
        waited += 200
    _wait(ms)


def _grab(win: MainWindow, name: str, widget: Any = None) -> None:
    win.jobs.finish("")  # not the time of the last check: it differs on every run
    QApplication.processEvents()
    (widget or win).grab().save(str(OUT / f"{name}.png"))
    print(name)


def views() -> None:
    """Pictures 14 and up: the views and dialogs on the flatsat example."""
    from harness_design_studio.core.outputs.build import write_outputs
    from harness_design_studio.core.vcs.release import plan_release

    tmp = _work_folder("flatsat-views")
    root = examples_path()
    assert root is not None
    shutil.copytree(root / "projects" / "flatsat", tmp / "flatsat")
    settings = QSettings(str(tmp / "ui.ini"), QSettings.Format.IniFormat)
    win = MainWindow(settings, ThemeManager(), first_run=False)
    win.ask_choice = lambda t, x, b: 1  # type: ignore[assignment]
    win.set_role("electrical")
    win.resize(1440, 900)
    win.show()
    assert win.open_project(tmp / "flatsat")
    win.view.fit()
    _settle(win)

    win.ctl.select("unit", "PDU2")
    _settle(win)
    _grab(win, "14-flatsat-tree-and-inspector")
    win.go_to("harness")
    win.harness_view.select_harness("W001")
    _settle(win)
    _grab(win, "15-harness-tab")
    win.go_to("lists")
    _settle(win)
    _grab(win, "16-lists-tab")
    win.go_to("checks")
    _settle(win)
    _grab(win, "17-checks-tab")
    dialog = win.checks_panel.open_config()
    _wait(300)
    _grab(win, "18-engineering-values", dialog)
    dialog.close()

    # a design change after Generate: the chip and the banner say the plans are out of date
    win.go_to("diagram")
    win.ctl.update_unit("RW1", name="Reaction wheel 1 (renamed)")
    _settle(win, 700)
    win.view.fit()
    _grab(win, "19-plans-out-of-date")
    win.ctl.undo()
    _settle(win, 700)

    # export, then release W001: the lock and the revision show on the objects
    def export_dialog(d: QDialog) -> int:
        d.show()
        d.plans.setChecked(True)  # type: ignore[attr-defined]  # the harness plans (3.0.0)
        d.export_btn.click()  # type: ignore[attr-defined]
        waited = 0
        while d.export_result is None and waited < 30000:  # type: ignore[attr-defined]
            _wait(200)
            waited += 200
        _wait(500)
        _grab(win, "20-export-window", d)
        return 0

    win.run_dialog = export_dialog  # type: ignore[assignment]
    win.export_dialog_flow()
    folder = win.ctl.outputs_folder()
    assert folder is not None
    _plan_settings(win)
    write_outputs(win.ctl.project, folder)
    plan = plan_release(
        win.ctl.project,
        "W001",
        by="A. Engineer",
        checker="B. Reviewer",
        comment="First release for the review",
        when="2026-03-01",
        outputs_folder=folder,
        accept_placeholders="Example values for the documentation",
        accept_unapproved_parts="Example parts for the documentation",
    )
    assert plan.ok and win.ctl.apply_change(plan, "W001 released")
    write_outputs(win.ctl.project, folder)  # export again so the drawings say released
    win._outputs_epoch += 1  # (the window reads the state of the outputs again)
    _settle(win)
    win.ctl.select("unit", "PDU2")
    win.view.fit()
    _grab(win, "21-released-locks")
    win.go_to("releases")
    win.releases_panel.select_harness("W001")
    win.releases_panel.compare("W001", "A")
    _settle(win)
    _grab(win, "22-releases-tab")

    def revise_dialog(d: QDialog) -> int:
        d.show()
        d.adjustSize()
        _grab(win, "23-new-revision-dialog", d)
        return 0

    win.run_dialog = revise_dialog  # type: ignore[assignment]
    win.change_flow("revise", "W001")

    def new_project(d: QDialog) -> int:
        d.show()
        _grab(win, "24-new-project-window", d)
        return 0

    win.run_dialog = new_project  # type: ignore[assignment]
    win.new_from_example_flow()
    _settle(win)
    win.close()


def _plan_settings(win: MainWindow) -> None:
    """Pictures 27 and 28 (3.0.0): Settings > Document and Settings > Harness plan with the example
    colour code taken, all example data; every change is undone afterwards."""
    from harness_design_studio.core import plan_config

    p = win.ctl.project
    before = len(win.ctl.history._undo)
    win.set_document_fields({"company": "Example Ltd", "system": "EX"})
    win.set_document_contact([("Name", "Example Reviewer"), ("E-mail", "plans@example.org")])
    win.document_flow()
    _settle(win)
    _grab(win, "27-settings-document")
    part = p.harnesses["W001"].connectors[0].part_id
    win.ctl.run("Use the example colour code", plan_config.plan_example_code(p, [part]))
    win.harness_plan_flow()
    win.settings_page.harness_plan.select_code("example")
    _settle(win)
    _grab(win, "28-settings-harness-plan")
    while len(win.ctl.history._undo) > before:
        win.ctl.undo()
    win.go_to("diagram")
    _settle(win)


def wizard_and_release() -> None:
    """The import wizard on a parts list and the release dialog with what it locks."""
    from harness_design_studio.core import templates

    tmp = _work_folder("flatsat-import")
    templates.create_project(tmp / "flatsat", "flatsat")
    templates.copy_import_templates(tmp / "my-templates")
    parts = tmp / "my-templates" / "approved-parts.csv"
    settings = QSettings(str(tmp / "ui.ini"), QSettings.Format.IniFormat)
    win = MainWindow(settings, ThemeManager(), first_run=False)
    win.set_role("electrical")
    win.resize(1440, 900)
    win.show()
    assert win.open_project(tmp / "flatsat")
    win.ask_import_file = lambda kind, filters: str(parts)
    _settle(win)

    def wizard(d: QDialog) -> int:
        d.show()
        d.resize(900, 640)
        d.load_file(str(parts))  # type: ignore[attr-defined]
        d.next()  # type: ignore[attr-defined]
        d.map_page.word_edits["approved"].setText("Approved")  # type: ignore[attr-defined]
        d.map_page.word_edits["pending"].setText("Review")  # type: ignore[attr-defined]
        d.map_page.word_edits["rejected"].setText("Rejected")  # type: ignore[attr-defined]
        d.replan()  # type: ignore[attr-defined]
        _grab(win, "25-import-wizard-columns", d)
        return 0

    win.run_dialog = wizard  # type: ignore[assignment]
    win.import_wizard_flow("parts")

    def release(d: QDialog) -> int:
        d.show()
        d.resize(560, 900)  # the offscreen screen is small; a real one gives the dialog this room
        _grab(win, "26-release-dialog", d)
        return 0

    win.run_dialog = release  # type: ignore[assignment]
    win.change_flow("release", "W001")
    _settle(win)
    win.close()


def pin_rows() -> None:
    """Pictures 29 and 30 (4.0.0, the row layout of a connector): the Devices tab of a connector
    whose part has rows (the row Pin rows and the column Pin row) and the dialog Pin rows of it.
    The rows are an example of the form, not the face of a real Micro-D (the tool ships none)."""
    from harness_design_studio.core.row_layout import parse_text

    tmp = _work_folder("flatsat-rows")
    root = examples_path()
    assert root is not None
    shutil.copytree(root / "projects" / "flatsat", tmp / "flatsat")
    settings = QSettings(str(tmp / "ui.ini"), QSettings.Format.IniFormat)
    win = MainWindow(settings, ThemeManager(), first_run=False)
    win.ask_choice = lambda t, x, b: 1  # type: ignore[assignment]  # (close without saving)
    win.set_role("electrical")
    win.resize(1440, 900)
    win.show()
    assert win.open_project(tmp / "flatsat")
    cid = "MTQ1-J01"
    part = win.ctl.project.connectors[cid].part_id
    assert win.ctl.set_row_layout(parse_text("1–5 / 6–9"), part=part)
    _settle(win)
    win.dock_left.hide()  # (the tab needs the width: the card and the pin table side by side)
    win.dock_right.hide()
    win.go_to("devices")
    win.devices_view.select_connector(cid)
    _settle(win)
    _grab(win, "29-devices-pin-rows")

    def rows_dialog(d: QDialog) -> int:
        d.show()
        d.rows_edit.setPlainText("1–5\n6–9 10")  # type: ignore[attr-defined]  # (a mistake shown)
        _wait(300)
        _grab(win, "30-pin-rows-dialog", d)
        return 0

    win.run_dialog = rows_dialog  # type: ignore[assignment]
    win.pin_rows_flow("connector", cid)
    win.ctl.undo()
    _settle(win)
    win.close()


def format5() -> None:
    """Pictures 31 and 32 (5.0.0, format 5, design of 5.0.0 section 18, pull request 7): the
    Devices tab of a device with a current on two pins and a check (the column Current (A) and the
    line *Checked by … on … against …*), and the window *Change group* of a shielded pair Generate
    made, with *Lands on pin* and *Backshell* under each end. The currents, the check and the ICD
    are an example of the form on the flatsat example, undone afterwards."""
    tmp = _work_folder("flatsat-format5")
    root = examples_path()
    assert root is not None
    shutil.copytree(root / "projects" / "flatsat", tmp / "flatsat")
    settings = QSettings(str(tmp / "ui.ini"), QSettings.Format.IniFormat)
    win = MainWindow(settings, ThemeManager(), first_run=False)
    win.ask_choice = lambda t, x, b: 1  # type: ignore[assignment]  # (close without saving)
    win.set_role("electrical")
    win.resize(1440, 900)
    win.show()
    assert win.open_project(tmp / "flatsat")
    cid = "MTQ1-J01"
    assert win.ctl.set_pin(cid, "1", current_a=1.5)
    assert win.ctl.set_pin(cid, "2", current_a=1.5)
    assert win.ctl.set_device_checked("MTQ1", "A. Example", "2026-11-23", "ICD-MTQ Issue 2")
    _settle(win)
    win.dock_left.hide()  # (the tab needs the width: the card and the pin table side by side)
    win.dock_right.hide()
    win.go_to("devices")
    win.devices_view.select_connector(cid)
    _settle(win)
    _grab(win, "31-devices-current-and-check")
    for _ in range(3):
        win.ctl.undo()
    win.dock_left.show()
    win.show_harness_view()
    view = win.harness_view
    assert view.select_harness("W002")
    view.refresh()
    _settle(win)
    group = next(s for s in win.ctl.project.harnesses["W002"].shields if s.id == "W002-S12")
    view.edit_wire(sorted(group.wire_ids)[0])
    _settle(win)

    def change_group(d: QDialog) -> int:
        d.show()
        shell = d.shells["a"]  # type: ignore[attr-defined]
        shell.setCurrentIndex(shell.count() - 1)  # Add a backshell…
        _wait(300)
        _grab(win, "32-change-group-places", d)
        return 0

    view.wire_editor.run_dialog = change_group  # type: ignore[assignment,method-assign]
    view.wire_editor.change_group()
    _settle(win)
    win.close()


if __name__ == "__main__":
    raise SystemExit(main())
