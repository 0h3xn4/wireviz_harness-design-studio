# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The new tasks of the SE day of the usability kit (roadmap R195) are done by keyboard only, so
their reference steps in Getting started must hold in the Workbench: Edit > Rename signal… and
File > Changes in the project since… are in their menus (Alt+E, Alt+F), their fields and buttons
come in the Tab order that the steps give, Enter lists and Space on the button writes. On a copy
of the flatsat example (EXAMPLE data); the copy is in Git with the tag review-1, as the moderator
sets it up."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QWidget

from hds.gui import strings as S
from hds.gui.main_window import MainWindow
from hds.gui.project_diff_dialog import ProjectDiffDialog
from hds.gui.signal_rename_dialog import SignalRenameDialog

ROOT = Path(__file__).resolve().parents[2]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="Git is not installed")


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=EXAMPLE", "-c", "user.email=example@example.invalid", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def copy(tmp_path: Path) -> Path:
    """A flatsat copy in Git with the tag review-1, as the SE day starts."""
    folder = tmp_path / "P01-flatsat"
    shutil.copytree(FLATSAT, folder)
    _git(folder, "init", "-q")
    _git(folder, "add", "-A")
    _git(folder, "commit", "-q", "-m", "Review 1 (EXAMPLE)")
    _git(folder, "tag", "review-1")
    return folder


def _system(window: MainWindow, folder: Path) -> None:
    assert window.open_project(folder)
    window.tabs.setCurrentWidget(window.system)


def _menu_texts(window: MainWindow, title: str) -> list[str]:
    menu = next(a for a in window.menuBar().actions() if a.text() == title).menu()
    assert menu is not None
    return [a.text() for a in menu.actions() if not a.isSeparator()]


def _tab_stops(start: QWidget, until: QWidget, most: int = 12) -> list[QWidget]:
    """The widgets that Tab reaches after `start`, up to `until`: the focus chain of Qt without
    the widgets that take no Tab (hidden, greyed, or with no Tab focus)."""
    stops: list[QWidget] = []
    w = start.nextInFocusChain()
    while w is not start and len(stops) < most:
        if (
            w.isVisible()
            and w.isEnabled()
            and w.focusPolicy() & Qt.FocusPolicy.TabFocus
            and w.window() is start.window()
        ):
            stops.append(w)
            if w is until:
                return stops
        w = w.nextInFocusChain()
    raise AssertionError(f"Tab does not reach {until!r} from {start!r}: {stops}")


def test_rename_a_signal_by_keys_as_the_se_day_says(window: MainWindow, copy: Path) -> None:
    """se_rename: Alt+E, Rename signal…; with nothing selected the cursor is in Old name; Tab
    goes to New name; Enter lists the places (in the background since R-PERF-31); Tab reaches
    Rename, and Space on it writes W202 and W203, each with its .bak."""
    _system(window, copy)
    assert "Rename signal…" in _menu_texts(window, S.MENU_EDIT)
    dialog = window.show_rename_signal()
    assert isinstance(dialog, SignalRenameDialog)
    assert dialog.focusWidget() is dialog.old  # nothing selected: the old name first
    QTest.keyClicks(dialog.old, "+BAT")
    assert _tab_stops(dialog.old, dialog.new)[-1] is dialog.new
    assert len(_tab_stops(dialog.old, dialog.new)) == 1  # the next Tab stop
    QTest.keyClicks(dialog.new, "+28V_BAT")
    QTest.keyClick(dialog.new, Qt.Key.Key_Return)  # List places
    dialog.wait()
    assert "+BAT -> +28V_BAT: 4 labels in 2 harnesses" in dialog.outcome.text()
    assert _tab_stops(dialog.new, dialog.rename_button)[-1] is dialog.rename_button
    assert dialog.rename_button.isEnabled()
    QTest.keyClick(dialog.rename_button, Qt.Key.Key_Space)
    assert dialog.wait() is True
    for name in ("W202", "W203"):
        text = (copy / f"{name}.yml").read_text(encoding="utf-8")
        assert "+28V_BAT" in text and "+BAT," not in text, name
        assert (copy / f"{name}.yml.bak").is_file(), name
    dialog.close()


def test_list_the_project_changes_by_keys_as_the_se_day_says(
    window: MainWindow, copy: Path, tmp_path: Path, qtbot: object
) -> None:
    """se_project: Alt+F, Changes in the project since…; Tab to Since, which holds the newest
    tag; Enter lists (in the background since PERF-02: the window says so, then the list comes);
    the outcome names the changed harnesses without a new change register row;
    Tab reaches Export…, which writes the list."""
    for name in ("W202", "W203"):
        path = copy / f"{name}.yml"
        path.write_text(
            path.read_text(encoding="utf-8").replace("+BAT,", "+28V_BAT,"), encoding="utf-8"
        )
    _system(window, copy)
    assert "Changes in the project since…" in _menu_texts(window, S.MENU_FILE)
    dialog = window.show_project_diff()
    assert isinstance(dialog, ProjectDiffDialog)
    first = dialog.folder.edit  # the first Tab stop: the focus starts in it
    assert _tab_stops(dialog, first) == [first]
    assert first.text() == str(copy)  # the project of the System tab
    # Tab twice, as the guide says: the first Tab goes to Choose… (HF10-22)
    assert _tab_stops(first, dialog.rev) == [dialog.folder.button, dialog.rev]
    assert dialog.rev.currentText() == "review-1"  # the newest tag
    line = dialog.rev.lineEdit()
    assert line is not None
    QTest.keyClick(line, Qt.Key.Key_Return)  # List changes
    qtbot.waitUntil(lambda: not dialog.busy, timeout=30000)  # type: ignore[attr-defined]
    outcome = dialog.outcome.text().replace("\u200b", "")
    assert "2 changed, 12 unchanged" in outcome
    assert "Without a new change register row: W202.yml, W203.yml" in outcome
    assert _tab_stops(dialog.rev, dialog.export_button)[-1] is dialog.export_button
    out = tmp_path / "changes-since-review-1.ods"
    assert dialog.export(out) is not None
    assert out.is_file()
    dialog.close()


# ---- R238 (HF10): the keyboard steps of the new SE tasks ---------------------------------------


def _gps_links(folder: Path) -> None:
    """The GPS of tasks 1 and 2 and the two links that se_propose draws."""
    import yaml

    path = folder / "system.blocks.yaml"
    blocks = yaml.safe_load(path.read_text(encoding="utf-8"))
    blocks["blocks"]["GPS"] = {
        "type": "flight",
        "models": ["Flatsat"],
        "subsystem": "Avionics",
        "x": 540,
        "y": 480,
        "width": 160,
        "height": 56,
    }
    blocks["interfaces"] += [
        {"id": "IF-17", "from": "GPS", "to": "OBC", "name": "RS422 GPS data", "type": "data"},
        {"id": "IF-18", "from": "PCDU", "to": "GPS", "name": "28 V power GPS", "type": "power"},
        {"id": "IF-19", "from": "GPS", "to": "OBC", "name": "PPS", "type": "discrete"},
    ]
    path.write_text(yaml.safe_dump(blocks, sort_keys=False), encoding="utf-8")


def test_propose_the_gps_harnesses_by_keys_as_the_se_day_says(qtbot: Any, copy: Path) -> None:
    """se_propose: the window starts in Goals with the goals of the team; Down, Space unticks One
    link type; End, Space ticks Inside one subsystem below the others; Ctrl+Up puts it before
    Fewest harnesses; the proposal is W108 (IF-17, IF-19) and W109 (IF-18) with IF-19 not
    judged; Enter does not create, and Tab reaches Create 2."""
    from hds.gui.block_editor import BlockEditor
    from hds.gui.proposal_dialog import ProposePanel

    _gps_links(copy)
    blocks = BlockEditor(copy, lock_files=False)
    qtbot.addWidget(blocks)
    blocks.load()
    blocks.read_harnesses()
    facts = blocks.proposal_facts()
    assert facts is not None
    dialog = ProposePanel(copy, blocks.diagram, facts, ["Flatsat", "Bench"], "Flatsat")
    qtbot.addWidget(dialog)
    dialog.show()

    def settled() -> None:
        dialog.jobs.wait()
        qtbot.waitUntil(lambda: not dialog.working.text())

    settled()
    assert dialog.focusWidget() is dialog.goals
    goals = dialog.goals

    def order() -> list[str]:
        return [goals.item(n).text() for n in range(goals.count())]

    assert order()[:4] == [
        "1. Power and signals apart",
        "2. One link type per harness",
        "3. At most N plugs per harness",
        "4. Fewest harnesses",
    ]
    for key, mods in (
        (Qt.Key.Key_Down, Qt.KeyboardModifier.NoModifier),
        (Qt.Key.Key_Space, Qt.KeyboardModifier.NoModifier),
        (Qt.Key.Key_End, Qt.KeyboardModifier.NoModifier),
        (Qt.Key.Key_Space, Qt.KeyboardModifier.NoModifier),
        (Qt.Key.Key_Up, Qt.KeyboardModifier.ControlModifier),
    ):
        QTest.keyClick(goals, key, mods)
    assert order() == [
        "1. Power and signals apart",
        "2. At most N plugs per harness",
        "3. Inside one subsystem",
        "4. Fewest harnesses",
        "One link type per harness",
    ]
    settled()
    assert dialog.proposal is not None
    assert [(r.name, list(r.links)) for r in dialog.proposal.rows] == [
        ("W108", ["IF-17", "IF-19"]),
        ("W109", ["IF-18"]),
    ]
    assert "not judged: IF-19 (discrete)" in dialog.score.text()
    QTest.keyClick(goals, Qt.Key.Key_Return)
    assert dialog.isVisible()  # Enter never creates
    assert _tab_stops(goals, dialog.ok, most=20)[-1] is dialog.ok
    assert dialog.ok.accessibleName() == "Create 2" and dialog.ok.isEnabled()
    assert QKeySequence.mnemonic(dialog.ok.text()).toString() == "Alt+C"  # HF10-14
    dialog.close_panel()


def test_the_types_window_takes_the_category_by_keys_as_the_se_day_says(
    qtbot: Any, copy: Path
) -> None:
    """se_category: four Tabs from the first field reach Section, I chooses Interface types, Tab
    reaches the table and two more Tabs Edit…; in the Edit window Tab reaches Category."""
    from hds.gui.types_dialog import EntryDialog, TypesDialog

    dialog = TypesDialog(copy, copy / "config")
    qtbot.addWidget(dialog)
    dialog.show()
    stops = _tab_stops(dialog.joint_prefix, dialog.section)
    assert len(stops) == 4
    QTest.keyClicks(dialog.section, "I")
    assert dialog.section.currentText() == "Interface types"
    assert _tab_stops(dialog.section, dialog.table) == [dialog.table]
    assert _tab_stops(dialog.table, dialog.edit_button) == [dialog.add_button, dialog.edit_button]
    rows = [dialog.table.item(n, 0).text() for n in range(dialog.table.rowCount())]
    assert "discrete" in rows
    dialog.table.setCurrentCell(rows.index("discrete"), 0)
    entry = dialog.selected()
    assert entry is not None
    edit = EntryDialog("interface_types", entry, dialog, copy / "config")
    qtbot.addWidget(edit)
    edit.show()
    assert _tab_stops(edit.text, edit.category_field)[-1] is edit.category_field
    edit.reject()
    dialog.close()


def test_the_team_standards_window_by_keys_as_the_se_day_says(qtbot: Any, copy: Path) -> None:
    """se_team_goals: in Team standards, Tab goes from the table to Change folder… and on to
    Save this config as standard…, and from the table to Apply to this config…."""
    from hds.gui.standards_dialog import StandardsDialog

    dialog = StandardsDialog(lambda: copy / "config")
    qtbot.addWidget(dialog)
    dialog.show()
    assert _tab_stops(dialog.table, dialog.folder_button) == [dialog.folder_button]
    assert _tab_stops(dialog.folder_button, dialog.save_button) == [dialog.save_button]
    assert _tab_stops(dialog.save_button, dialog.apply_button) == [dialog.apply_button]
    dialog.close()
