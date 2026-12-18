# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""HF5 batch J8 (newcomer paths and change marks) in the Workbench:

- HF5-19: a double-click on a link built for one model and open for another, while Show is all
  models or the plan, asks which: "Open W001 (FM)" or "New harness (EM)…" (it never opens the
  other model's harness without a word); the new harness then starts for the chosen model; Save
  offers the next free number of the folder (W005), not `harness.yml`;
- HF5-20: the start card for a harness in a subfolder of a project names the project folder
  above and offers no Config… or Create diagram that would make a second project there;
- HF5-27: Export picture with changes marked… since a revision that had no block diagram says
  why every item is outlined, in the status bar and in the legend.

The devices and values are EXAMPLE data."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu

from hds.block_harness import EndChoice
from hds.blocks import FILE_NAME, Diagram
from hds.gui import block_harness_commands as commands
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.main_window import MainWindow
from hds.gui.recent import RecentFiles
from hds.gui.start_card import setup_of

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "tests" / "fixtures" / "project"
FIXTURES = ROOT / "tests" / "fixtures"

PLAN = """\
format: 1
title: Newcomer (EXAMPLE)
blocks:
  OBC: {type: flight, models: [FM, EM]}
  PCDU: {type: flight, models: [FM, EM]}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}
"""


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """IF-1 is built for FM (W001) and open for EM."""
    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    meta = folder / "W001.meta.yaml"
    meta.write_text("harness: {kind: FM}\n" + meta.read_text(encoding="utf-8"), "utf-8")
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    return folder


def _editor(window: MainWindow) -> BlockEditor:
    editor = window.system.editor
    assert editor is not None
    return editor


def test_a_link_built_for_one_model_asks_open_or_new(window: MainWindow, project: Path) -> None:
    assert window.open_project(project)
    editor = _editor(window)
    assert editor.model() == ""  # Show: all models (the plan behaves the same)
    assert editor.harnesses_of("IF-1") == ["W001.yml"]
    assert editor.open_models("IF-1") == ["EM"]
    asked: list[tuple[str, list[str], list[str]]] = []
    hints: list[str | None] = []

    def choose(iid: str, names: list[str], missing: list[str]) -> tuple[str, str]:
        asked.append((iid, names, missing))
        return "new", "EM"

    def answer(
        ids: list[str], kinds: list[str], ends: list[EndChoice]
    ) -> tuple[str, list[EndChoice]] | None:
        hints.append(editor._model_hint)
        return None  # cancelled: nothing changes

    editor.choose_open_or_new = choose  # type: ignore[method-assign]
    editor.ask_new_harness = answer  # type: ignore[method-assign]
    editor.canvas.name_requested.emit("interface:IF-1")  # what a double-click sends
    assert asked == [("IF-1", ["W001.yml"], ["EM"])]
    assert hints == ["EM"]  # the new harness starts for EM, the model chosen in the menu
    assert editor._model_hint is None
    assert window.store.path is None  # W001 (the FM harness) was not opened
    # "Open W001 (FM)" opens it
    editor.choose_open_or_new = lambda iid, names, missing: ("open", "W001.yml")  # type: ignore[method-assign]
    editor.canvas.name_requested.emit("interface:IF-1")
    assert window.store.path == project / "W001.yml"
    # the same with Show: the plan
    window.tabs.setCurrentWidget(window.system)
    editor.show_model.setCurrentIndex(editor.show_model.findData(None))
    assert editor.model() is None and editor.open_models("IF-1") == ["EM"]


def test_the_menu_names_the_model_of_each_entry(
    window: MainWindow, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert window.open_project(project)
    editor = _editor(window)
    texts: list[list[str]] = []

    class Menu(QMenu):
        def exec(self, *args: object) -> object:  # type: ignore[override]
            texts.append([a.text() for a in self.actions() if not a.isSeparator()])
            return self.actions()[-1]

    monkeypatch.setattr(commands, "QMenu", Menu)
    got = editor.choose_open_or_new("IF-1", ["W001.yml"], ["EM"])
    assert texts == [
        [S.SYS_OPEN_FOR.format(name="W001", model="FM"), S.SYS_NEW_FOR.format(model="EM")]
    ]
    assert got == ("new", "EM")


def test_a_shown_model_keeps_the_plain_double_click(window: MainWindow, project: Path) -> None:
    assert window.open_project(project)
    editor = _editor(window)
    editor.show_model.setCurrentIndex(editor.show_model.findData("FM"))
    editor.show_model.activated.emit(editor.show_model.currentIndex())
    assert editor.open_models("IF-1") == []
    editor.choose_open_or_new = lambda *a: pytest.fail("no menu with a model shown")  # type: ignore[method-assign]
    editor.canvas.name_requested.emit("interface:IF-1")
    assert window.store.path == project / "W001.yml"


def test_save_offers_the_next_free_number(
    window: MainWindow, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    window.new_file()
    window.new_folder = project
    assert window.proposed_name() == "W005.yml"  # W001 to W004 are there
    offered: list[str] = []

    def save_name(*args: object, **kwargs: object) -> tuple[str, str]:
        offered.append(str(args[2]))
        return "", ""

    monkeypatch.setattr(QFileDialog, "getSaveFileName", save_name)
    window.save()
    assert offered and Path(offered[0]).name == "W005.yml"


def test_save_offers_harness_yml_without_a_numbered_series(
    window: MainWindow, tmp_path: Path
) -> None:
    folder = tmp_path / "bench"
    folder.mkdir()
    shutil.copy(FIXTURES / "bench.yml", folder / "bench.yml")
    window.new_file()
    window.new_folder = folder
    assert window.proposed_name() == S.DEFAULT_FILE_NAME


def test_a_harness_in_a_subfolder_points_to_the_project_above(
    tmp_path: Path, qtbot: object
) -> None:
    project = tmp_path / "flatsat"
    (project / "config").mkdir(parents=True)
    (project / FILE_NAME).write_text(PLAN, encoding="utf-8")
    sub = project / "harnesses"
    sub.mkdir()
    shutil.copy(FIXTURES / "bench.yml", sub / "bench.yml")
    shutil.copy(FIXTURES / "bench.meta.yaml", sub / "bench.meta.yaml")
    assert setup_of(sub).project_above == "flatsat"
    assert setup_of(project).project_above == ""
    RecentFiles().add(sub / "bench.yml")
    win = MainWindow()
    qtbot.addWidget(win)  # type: ignore[attr-defined]
    win.resize(1440, 900)
    win.show()
    QApplication.processEvents()
    card = win.start_card
    shown = {}
    for key, (_sign, label, button) in card.setup_rows.items():
        if label.parentWidget().isVisibleTo(card):  # type: ignore[union-attr]
            shown[key] = (label.text(), button is not None and button.isVisibleTo(card))
    text = S.START_SETUP_ABOVE.format(above="flatsat", folder="harnesses")
    assert shown == {"all": (text, False)}  # no Config… and no Create diagram here
    assert not (sub / "config").exists() and not (sub / FILE_NAME).exists()


def test_a_library_outside_the_folder_shows_as_written(tmp_path: Path) -> None:
    folder = tmp_path / "proj"
    (folder / "config").mkdir(parents=True)
    (tmp_path / "lib_moved").mkdir()
    (folder / "config" / "library.json").write_text(
        json.dumps({"folder": "../../lib_moved"}), encoding="utf-8"
    )
    state = setup_of(folder)
    assert state.library == "set" and state.library_text == "../../lib_moved"


def test_marks_since_a_revision_without_a_diagram_say_why(
    window: MainWindow, project: Path
) -> None:
    assert window.open_project(project)
    editor = _editor(window)
    editor.revision_diagram = lambda rev: Diagram()  # type: ignore[method-assign]
    marks = editor.marks_since("v6.0.0")
    assert marks is not None and marks.all_new
    assert window.statusBar().currentMessage() == S.BLK_HL_CHANGED_NO_FILE.format(rev="v6.0.0")
