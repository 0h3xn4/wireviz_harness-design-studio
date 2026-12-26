# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""UX audit of the Check windows (UX-CHECK-01 to -11, R-UX-01 to R-UX-09): the list checks again
after an edit and keeps its place, a double-click or Enter shows a finding, a waiver can be
removed, the Workbench checks a saved harness as `drc` does, and the config files that block a
release can be waived."""

from __future__ import annotations

import shutil
from pathlib import Path

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QTreeWidgetItem

from hds.adapter import load_harness
from hds.drc import run_drc
from hds.gui import dialogs
from hds.gui import strings as S
from hds.gui.check_dialog import CheckDialog
from hds.gui.main_window import MainWindow
from hds.meta import Waiver

EXAMPLES = Path(dialogs.__file__).resolve().parents[1] / "examples"


def _examples(tmp_path: Path) -> Path:
    folder = tmp_path / "ex"
    shutil.copytree(EXAMPLES, folder, ignore=shutil.ignore_patterns("flatsat", "project"))
    return folder


def _group(dialog: CheckDialog, title: str) -> QTreeWidgetItem:
    tree = dialog.tree
    for i in range(tree.topLevelItemCount()):
        item = tree.topLevelItem(i)
        if item is not None and item.text(0).startswith(title.split(" (")[0]):
            return item
    raise AssertionError(f"no group {title}")


def _rows(group: QTreeWidgetItem) -> list[QTreeWidgetItem]:
    return [c for c in (group.child(i) for i in range(group.childCount())) if c is not None]


def _open(window: MainWindow, yml: Path) -> CheckDialog:
    assert window.open_file(yml)
    dialog = window.show_check()
    dialog.wait()  # a harness whose config sets pdf_min_text_mm is drawn first (CHKH-03)
    return dialog


# ---- UX-CHECK-01, -11 (R-UX-01): checks again after an edit, keeps the place -------------------
def test_an_edit_checks_again_and_keeps_the_selected_finding(
    window: MainWindow, tmp_path: Path, qtbot: object
) -> None:
    dialog = _open(window, _examples(tmp_path) / "waived_lead.yml")
    findings = _group(dialog, S.GROUP_FINDINGS)
    rows = _rows(findings)
    j2 = next(r for r in rows if r.text(0).endswith("part-number-missing") and r.text(1) == "J2")
    dialog.tree.setCurrentItem(j2)
    # an edit elsewhere: the list greys for a moment, then is current with J2 still selected
    window.store.apply("x", lambda d: d.set_connector("J1", pn="123"))
    assert dialog.stale and dialog.summary.text() == S.CHECK_RUNNING
    assert dialog.waive_selected() is None  # nothing is waived on an old text
    qtbot.waitUntil(lambda: not dialog.stale, timeout=3000)  # type: ignore[attr-defined]
    assert dialog.tree.isEnabled()
    current = dialog.tree.currentItem()
    assert current is not None and (current.text(1), current.isSelected()) == ("J2", True)
    assert dialog.waive_button.isEnabled()
    # fix the selected finding: the next finding of the group is selected
    window.store.apply("y", lambda d: d.set_connector("J2", pn="456"))
    qtbot.waitUntil(lambda: not dialog.stale, timeout=3000)  # type: ignore[attr-defined]
    current = dialog.tree.currentItem()
    assert current is not None and current.parent() is _group(dialog, S.GROUP_FINDINGS)
    assert current.text(1) != "J2"


def test_a_slow_check_waits_for_check_again(window: MainWindow, tmp_path: Path) -> None:
    dialog = _open(window, _examples(tmp_path) / "waived_lead.yml")
    dialog.recheck.seconds = 2.5  # as a very large harness takes
    window.store.apply("x", lambda d: d.set_connector("J1", pn="123"))
    assert dialog.stale and not dialog.recheck.timer.isActive()
    assert dialog.summary.text() == S.CHECK_STALE_SLOW.format(seconds=2.5)
    dialog.run_button.click()
    assert not dialog.stale


def test_a_closed_window_does_not_check(window: MainWindow, tmp_path: Path) -> None:
    dialog = _open(window, _examples(tmp_path) / "waived_lead.yml")
    dialog.close()
    window.store.apply("x", lambda d: d.set_connector("J1", pn="123"))
    assert dialog.stale and not dialog.recheck.timer.isActive()
    window.show_check()  # opening checks again
    assert not dialog.stale


# ---- UX-CHECK-02 (R-UX-02): double-click and Enter show the finding ---------------------------
def test_double_click_and_enter_show_the_finding(window: MainWindow, tmp_path: Path) -> None:
    dialog = _open(window, _examples(tmp_path) / "waived_lead.yml")
    assert dialog.tree.hasFocus() or dialog.focusWidget() is dialog.tree
    item = next(r for r in _rows(_group(dialog, S.GROUP_FINDINGS)) if r.text(1) == "J2")
    dialog.tree.scrollToItem(item)
    centre = dialog.tree.visualItemRect(item).center()
    QTest.mouseClick(dialog.tree.viewport(), Qt.MouseButton.LeftButton, pos=centre)
    QTest.mouseDClick(dialog.tree.viewport(), Qt.MouseButton.LeftButton, pos=centre)
    assert window.store.selection == ["conn:J2"]
    window.store.select([])
    before = dialog.report
    QTest.keyClick(dialog.tree, Qt.Key.Key_Return)
    assert window.store.selection == ["conn:J2"]
    assert dialog.report is before  # Enter pressed no button ("Check again")
    assert not dialog.run_button.autoDefault()
    QTest.mouseClick(dialog.tree.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(1, 1))


# ---- UX-CHECK-03 (R-UX-03): a waiver can be removed, in one undo step -------------------------
def test_a_waiver_can_be_removed_and_undone(window: MainWindow, tmp_path: Path) -> None:
    dialog = _open(window, _examples(tmp_path) / "waived_lead.yml")
    waived = _group(dialog, S.GROUP_WAIVED)
    assert waived.childCount() == 1
    assert not dialog.unwaive_button.isEnabled()
    dialog.tree.setCurrentItem(waived.child(0))
    assert dialog.unwaive_button.isEnabled() and dialog.show_button.isEnabled()
    assert not dialog.waive_button.isEnabled()
    before = len(window.store.doc.meta.waivers)
    assert dialog.remove_waiver()
    assert len(window.store.doc.meta.waivers) == before - 1
    assert window.statusBar().currentMessage().startswith("Removed the waiver of pair-untwisted")
    assert _group(dialog, S.GROUP_WAIVED).childCount() == 0
    assert any(r.text(0).endswith("pair-untwisted") for r in _rows(_group(dialog, "Findings")))
    # Ctrl+Z in the Check window brings it back (one step)
    undo = QKeySequence(QKeySequence.StandardKey.Undo)
    shortcut = next(k for k in dialog.findChildren(QShortcut) if k.key() == undo)
    shortcut.activated.emit()  # a key press needs an active window, which xcb may not give
    assert len(window.store.doc.meta.waivers) == before
    dialog.run()
    assert _group(dialog, S.GROUP_WAIVED).childCount() == 1


def test_a_waiver_that_no_longer_applies_can_be_removed(window: MainWindow, tmp_path: Path) -> None:
    yml = _examples(tmp_path) / "waived_lead.yml"
    assert window.open_file(yml)
    stray = Waiver("part-number-missing", "J9", "gone", "old text", "A. Person", "2026-01-01")
    window.store.apply("w", lambda d: d.meta.waivers.append(stray))
    dialog = window.show_check()
    group = _group(dialog, S.GROUP_NO_LONGER)
    row = next(r for r in _rows(group) if r.text(1) == "J9")
    dialog.tree.setCurrentItem(row)
    assert dialog.remove_waiver()
    assert stray not in window.store.doc.meta.waivers


# ---- UX-CHECK-07, -08 (R-UX-04): waiving again replaces the old waiver, with a message --------
def test_waiving_a_changed_finding_replaces_the_old_waiver(
    window: MainWindow, tmp_path: Path
) -> None:
    yml = _examples(tmp_path) / "waived_lead.yml"
    assert window.open_file(yml)
    old = Waiver("part-number-missing", "J2", "ok", "an older text", "A. Person", "2026-01-01")
    window.store.apply("w", lambda d: d.meta.waivers.append(old))
    dialog = window.show_check()
    row = next(r for r in _rows(_group(dialog, S.GROUP_FINDINGS)) if r.text(1) == "J2")
    dialog.tree.setCurrentItem(row)
    waive = dialog.waive_selected()
    assert waive is not None and waive.focusWidget() is waive.reason
    waive.reason.setText("bought as a set")
    waive.by.setText("B. Person")
    assert waive.submit()
    mine = [w for w in window.store.doc.meta.waivers if w.target == "J2"]
    assert [w.reason for w in mine] == ["bought as a set"]
    message = window.statusBar().currentMessage()
    assert message == S.WAIVED_REPLACED.format(rule="part-number-missing", target="J2")
    assert dialog.tree.isEnabled() and dialog.tree.currentItem() is not None


# ---- UX-CHECK-04 (R-UX-05): the Workbench checks a saved harness as `drc` does ----------------
def test_the_check_of_a_saved_harness_is_the_one_of_drc(window: MainWindow, tmp_path: Path) -> None:
    folder = tmp_path / "flatsat"
    shutil.copytree(EXAMPLES / "flatsat", folder)
    yml = folder / "W101.yml"
    dialog = _open(window, yml)
    cli = run_drc(load_harness(yml, config_dir=folder / "config"))
    gui = dialog.report
    assert gui is not None
    assert [n.rule_id for n in gui.not_checked] == [n.rule_id for n in cli.not_checked]
    assert [(f.rule_id, f.target) for f in gui.findings] == [
        (f.rule_id, f.target) for f in cli.findings
    ]
    assert not any("not saved" in n.reason for n in gui.not_checked)
    assert gui.harness == "W101"


def test_an_untitled_harness_says_why_it_has_no_config(window: MainWindow) -> None:
    window.store.new()
    dialog = window.show_check()
    assert S.NO_CONFIG_UNTITLED in dialog.config_line.text()


# ---- UX-CHECK-06 (R-UX-06): a config file that blocks a release can be waived -----------------
def test_a_placeholder_config_file_can_be_waived_and_unwaived(
    window: MainWindow, tmp_path: Path
) -> None:
    dialog = _open(window, _examples(tmp_path) / "waived_lead.yml")
    assert "placeholder config files: 1" in dialog.release_line.text()
    group = _group(dialog, S.GROUP_CONFIG_BLOCKERS)
    dialog.tree.setCurrentItem(group.child(0))
    assert dialog.waive_button.isEnabled() and not dialog.show_button.isEnabled()
    waive = dialog.waive_selected()
    assert waive is not None
    waive.reason.setText("lab lead, colours not reviewed")
    assert waive.submit()
    assert dialog.release_line.text() == S.RELEASE_NONE
    w = window.store.doc.meta.waivers[-1]
    assert (w.rule_id, w.target) == ("config-placeholder", "config/colours.json")
    row = next(r for r in _rows(_group(dialog, S.GROUP_WAIVED)) if r.text(0) == w.rule_id)
    dialog.tree.setCurrentItem(row)
    assert dialog.remove_waiver()
    assert "placeholder config files: 1" in dialog.release_line.text()
