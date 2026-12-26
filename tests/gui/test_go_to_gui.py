# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Edit > Go to… (Ctrl+P, roadmap R76): one box that finds a harness, a block, a link, a
subsystem or a requirement ID of the project folder and goes there. The project is a copy of the
flatsat example; its devices, links and requirement IDs are EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from hds.blocks import FILE_NAME, load_blocks
from hds.gui import strings as S
from hds.gui.go_to import (
    BLOCK,
    CONNECTOR,
    HARNESS,
    LINK,
    LINK_PINS,
    PART,
    PIN,
    REQUIREMENT,
    SIGNAL,
    SUBSYSTEM,
    GoToDialog,
    Target,
    go_to_matches,
    project_targets,
)
from hds.gui.main_window import MainWindow
from hds.reqs import load_requirements

ROOT = Path(__file__).resolve().parents[2]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
ENTER = Qt.Key.Key_Return


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


def _targets(project: Path) -> list[Target]:
    diagram = load_blocks(project / FILE_NAME)
    return project_targets(project, diagram, load_requirements(project / "config"))


def _names(targets: list[Target], text: str) -> list[tuple[str, str]]:
    return [(t.kind, t.name) for t in go_to_matches(targets, text)]


def _snapshot(folder: Path) -> dict[str, bytes]:
    return {str(p.relative_to(folder)): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def _go(window: MainWindow, qtbot: object, text: str) -> GoToDialog:
    """Ctrl+P, type `text`, Enter."""
    window.activateWindow()
    dialog = window.show_go_to()
    dialog.text.setText(text)
    QTest.keyClick(dialog.text, ENTER)
    qtbot.waitUntil(lambda: not dialog.isVisible())  # type: ignore[attr-defined]
    QApplication.processEvents()
    QApplication.processEvents()
    return dialog


# ---- R-UX-60: one window over the harnesses, links, blocks, subsystems, requirements -------------
def test_the_list_holds_every_kind_of_item_of_the_project(project: Path) -> None:
    targets = _targets(project)
    kinds = {t.kind for t in targets}
    assert kinds == {HARNESS, LINK, LINK_PINS, BLOCK, SUBSYSTEM, CONNECTOR, REQUIREMENT}
    harnesses = [t.name for t in targets if t.kind == HARNESS]
    assert harnesses == sorted(p.stem for p in project.glob("*.yml"))
    diagram = load_blocks(project / FILE_NAME)
    assert {t.name for t in targets if t.kind == LINK} == {i.id for i in diagram.interfaces}
    assert {t.name for t in targets if t.kind == BLOCK} == {b.name for b in diagram.blocks}
    assert {t.name for t in targets if t.kind == SUBSYSTEM} == {s.name for s in diagram.subsystems}
    # a harness row has the title of its drawing and the links that it builds
    w101 = next(t for t in targets if t.name == "W101")
    assert "power out A" in w101.text and "IF-1, IF-2" in w101.text
    # a link row names its ends and the harness that builds it
    if1 = next(t for t in targets if t.kind == LINK and t.name == "IF-1")
    assert "PCDU ↔ OBC" in if1.text and "W101" in if1.text
    # every ID of config/requirements.csv has a row (traced, or `not traced`)
    known = load_requirements(project / "config")
    assert known is not None
    assert set(known.ids) <= {t.name for t in targets if t.kind == REQUIREMENT}


def test_ctrl_p_opens_go_to_with_no_harness_open(window: MainWindow, project: Path) -> None:
    act = window.actions_["go_to"]
    assert act.shortcut().toString() == "Ctrl+P"
    assert act.isEnabled()
    menus = [a.menu() for a in window.menuBar().actions()]
    edit = next(m for m in menus if m is not None and m.title() == S.MENU_EDIT)
    assert act in edit.actions()
    # no project yet: the window says what to open first, and lists nothing
    dialog = window.show_go_to()
    assert isinstance(dialog, GoToDialog) and dialog.isVisible()
    assert dialog.folder is None and dialog.results.topLevelItemCount() == 0
    assert dialog.folder_label.text() == S.GO_TO_NO_PROJECT
    dialog.close()
    # a block diagram open on the System tab, no harness: its folder is the project
    assert window.open_project(project)
    assert window.store.path is None
    dialog = window.show_go_to()
    assert dialog.folder == project.resolve()
    # every row but the device pins, which come once a word is typed (R155)
    typed = (PIN, SIGNAL, PART, LINK_PINS)  # listed once a word is typed (R155, R169, R182, R202)
    assert (
        dialog.results.topLevelItemCount()
        == len([t for t in dialog.all if t.kind not in typed])
        > 0
    )


# ---- R-UX-61: the filter: every word in any order and case; the named item first -----------------
def test_the_filter_takes_every_word_and_puts_the_named_item_first(project: Path) -> None:
    targets = _targets(project)
    # IF-1 is named so: it comes before IF-10 .. IF-15 that begin with it
    found = _names(targets, "if-1")
    assert found[0] == (LINK, "IF-1")
    assert (LINK, "IF-10") in found
    # a review comment "W104 / IF-6": the harness and the link, both named, before the rest
    found = _names(targets, "IF-6 w104")
    assert found[:2] == [(HARNESS, "W104"), (LINK, "IF-6")]
    # words in any order and case
    assert _names(targets, "can w104") == _names(targets, "W104 CAN")
    assert _names(targets, "nothing like this anywhere") == []
    # the block by its name before the harnesses that mention it
    assert _names(targets, "OBC")[0] == (BLOCK, "OBC")


# ---- R-UX-62: each row says where it is; the window names the project folder ---------------------
def test_rows_show_the_path_under_the_project_folder_and_no_other_copy(
    window: MainWindow, project: Path, tmp_path: Path
) -> None:
    old = tmp_path / "old-copy"
    shutil.copytree(project, old)
    (old / "W999.yml").write_text((old / "W101.yml").read_text("utf-8"), "utf-8")
    assert window.open_file(project / "W101.yml")
    dialog = window.show_go_to()
    assert dialog.folder == project.resolve()
    assert str(project.resolve()) in dialog.folder_label.text()
    assert "W999" not in {t.name for t in dialog.all}  # the old copy is never offered
    rows = {t.name: t for t in dialog.all if t.kind == HARNESS}
    assert rows["W101"].where == "W101.yml" and rows["W101"].path == project / "W101.yml"
    assert S.GO_TO_OPEN_NOW.strip() in rows["W101"].text  # the open harness says so
    assert S.GO_TO_OPEN_NOW.strip() not in rows["W102"].text
    link = next(t for t in dialog.all if t.kind == LINK)
    assert link.where == FILE_NAME
    traced = next(t for t in dialog.all if t.kind == REQUIREMENT and t.path == project / "W104.yml")
    assert traced.where == "W104.yml"
    dialog.text.setText("W102")
    first = dialog.results.topLevelItem(0)
    assert first is not None and first.text(1) == "W102.yml"
    assert first.toolTip(1) == str(project.resolve() / "W102.yml")


# ---- R-UX-63: Enter opens a harness (after the question about unsaved work) ----------------------
def test_enter_opens_the_harness_and_selects_the_item_of_a_requirement(
    window: MainWindow, project: Path, qtbot: object
) -> None:
    assert window.open_file(project / "W101.yml")
    _go(window, qtbot, "W104")
    assert window.store.path == project / "W104.yml"
    assert window.tabs.currentWidget() is window.harness_page
    # a requirement that a wire names: the harness opens with the wire selected
    targets = _targets(project)
    wire = next(t for t in targets if t.kind == REQUIREMENT and t.items and t.path is not None)
    assert window.go_to_target(project.resolve(), wire)
    assert window.store.path == wire.path
    assert set(window.store.selection) == set(wire.items)


def test_unsaved_work_is_asked_about_and_kept_on_cancel(
    window: MainWindow, project: Path, qtbot: object
) -> None:
    assert window.open_file(project / "W101.yml")
    window.store.apply("touch", lambda doc: doc.add_connector("JX", "1-2"))
    assert not window.store.is_saved
    asked: list[bool] = []

    def cancel() -> str:
        asked.append(True)
        return "cancel"

    window.ask_unsaved = cancel  # type: ignore[method-assign]
    _go(window, qtbot, "W102")
    assert asked and window.store.path == project / "W101.yml" and not window.store.is_saved


# ---- R-UX-64: Enter on a block, link or subsystem shows it on the System tab ---------------------
@pytest.mark.parametrize(("text", "key"), [("PCDU", "block:PCDU"), ("IF-8", "interface:IF-8")])
def test_enter_shows_a_block_or_a_link_on_the_system_tab(
    window: MainWindow, project: Path, qtbot: object, text: str, key: str
) -> None:
    assert window.open_file(project / "W101.yml")
    _go(window, qtbot, text)
    assert window.tabs.currentWidget() is window.system
    editor = window.system.editor
    assert editor is not None
    assert key in editor.canvas.selected
    assert window.store.path == project / "W101.yml"  # the open harness stays


def test_enter_on_a_subsystem_with_the_diagram_not_shown_yet(
    window: MainWindow, project: Path
) -> None:
    targets = _targets(project)
    sub = next(t for t in targets if t.kind == SUBSYSTEM)
    assert window.go_to_target(project.resolve(), sub)
    editor = window.system.editor
    assert editor is not None and sub.keys[0] in editor.canvas.selected


# ---- R-UX-65: a requirement that nothing names; a file that is gone; nothing is written ----------
def test_a_requirement_not_traced_opens_requirements_and_nothing_is_written(
    window: MainWindow, project: Path, qtbot: object
) -> None:
    (project / "config" / "requirements.csv").write_text(
        (project / "config" / "requirements.csv").read_text("utf-8")
        + "REQ-GOTO-999,Nothing names this one (EXAMPLE)\n",
        "utf-8",
    )
    before = _snapshot(project)
    assert window.open_project(project)
    dialog = window.show_go_to()
    dialog.text.setText("REQ-GOTO-999")
    rows = [t for t in dialog.all if t.name == "REQ-GOTO-999"]
    assert len(rows) == 1 and S.GO_TO_NOT_TRACED in rows[0].text
    assert rows[0].where == "config/requirements.csv"
    QTest.keyClick(dialog.text, ENTER)
    qtbot.waitUntil(lambda: "requirements" in window.dialogs)  # type: ignore[attr-defined]
    assert window.dialogs["requirements"].isVisible()
    window.dialogs["requirements"].close()
    for text in ("W1", "OBC", "REQ", "IF-"):
        dialog = window.show_go_to()
        dialog.text.setText(text)
        dialog.close()
    assert _snapshot(project) == before


def test_a_harness_removed_after_the_list_was_made_says_so(
    window: MainWindow, project: Path, qtbot: object
) -> None:
    assert window.open_project(project)
    dialog = window.show_go_to()
    dialog.text.setText("W207")
    (project / "W207.yml").unlink()
    QTest.keyClick(dialog.text, ENTER)
    qtbot.waitUntil(lambda: not dialog.isVisible())  # type: ignore[attr-defined]
    qtbot.waitUntil(  # type: ignore[attr-defined]
        lambda: window.statusBar().currentMessage() == S.GO_TO_GONE.format(where="W207.yml")
    )
    assert window.store.path is None
