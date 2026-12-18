# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""UX audit, file tasks (UX-FILES-01 to -08): Enter runs the main button of the file windows, the
Open example window proposes a folder and opens an example on a double-click, the path of an
export or a report goes on the clipboard, a kept copy of unsaved work is deleted only after a
question, Open and Save start in a known folder, the Config window follows its folder and a
library entry is added on a double-click."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog

from hds.gui import strings as S
from hds.gui import untitled, window_base
from hds.gui.config_dialog import ConfigDialog
from hds.gui.export_dialog import ExportDialog
from hds.gui.library_window import LibraryWindow
from hds.gui.main_window import MainWindow
from hds.gui.report_dialog import ProjectReportDialog

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
EXAMPLES = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples"
needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")


def _bench(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    for name in ("bench.yml", "bench.meta.yaml"):
        shutil.copy(FIXTURES / name, folder / name)
    return folder / "bench.yml"


@needs_dot
def test_enter_in_the_export_folder_exports_and_the_folder_path_can_be_copied(
    window: MainWindow, tmp_path: Path
) -> None:
    """UX-FILES-01, -04."""
    window.open_file(_bench(tmp_path / "lead"))
    dialog = window.show_export()
    assert isinstance(dialog, ExportDialog)
    dialog.confirm = lambda *_a: True  # type: ignore[method-assign]
    assert not dialog.copy_button.isVisible()
    out = tmp_path / "out"
    dialog.folder.edit.setText(str(out))
    QTest.keyClick(dialog.folder.edit, Qt.Key.Key_Return)
    dialog.wait()
    assert dialog.exported is not None and (out / "bench.yml").is_file()
    assert dialog.copy_button.isVisible()
    assert dialog.copy_folder() == str(out)
    assert QGuiApplication.clipboard().text() == str(out)
    assert str(out) in window.statusBar().currentMessage()


def test_enter_in_the_report_folder_writes_and_the_path_can_be_copied(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """UX-FILES-01, -04."""
    project = tmp_path / "project"
    _bench(project)
    target = tmp_path / "report.ods"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(target), ""))
    dialog = window.show_project_report()
    assert isinstance(dialog, ProjectReportDialog)
    assert not dialog.copy_button.isVisible()
    dialog.folder.edit.setText(str(project))
    QTest.keyClick(dialog.folder.edit, Qt.Key.Key_Return)
    dialog.wait()
    assert dialog.written == target and target.is_file()
    assert dialog.copy_button.isVisible()
    assert dialog.copy_path() == str(target)
    assert QGuiApplication.clipboard().text() == str(target)


def test_open_example_proposes_a_folder_and_opens_on_a_double_click(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """UX-FILES-02, -03: the folder follows the example until the person types one."""
    monkeypatch.setattr(window_base, "documents_folder", lambda: tmp_path / "docs")
    dialog = window.show_examples()
    base = tmp_path / "docs" / S.EXAMPLES_FOLDER
    assert dialog.folder.edit.text() == str(base / dialog.examples[0].name)
    dialog.list.setCurrentRow(1)
    assert dialog.folder.edit.text() == str(base / dialog.examples[1].name)
    own = tmp_path / "mine"
    dialog.folder.edit.setText(str(own))
    dialog.list.setCurrentRow(0)
    assert dialog.folder.edit.text() == str(own)  # the person's folder stays
    item = dialog.list.item(0)
    dialog.list.itemActivated.emit(item)  # a double-click or Enter
    assert window.store.path == own / "power_lead.yml"
    assert not dialog.isVisible()


def test_enter_on_an_example_copies_it(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(window_base, "documents_folder", lambda: tmp_path)
    dialog = window.show_examples()
    dialog.list.setCurrentRow(1)
    dialog.list.setFocus()
    QTest.keyClick(dialog.list, Qt.Key.Key_Return)
    assert window.store.path == tmp_path / S.EXAMPLES_FOLDER / "signal_pair" / "signal_pair.yml"


def test_a_kept_copy_is_deleted_only_after_a_question(window: MainWindow, qtbot: object) -> None:
    """UX-FILES-05: Delete next to Restore; a slip must not lose the only copy."""
    window.store.apply("add", lambda d: d.add_connector("J1", "1-3"))
    assert window.autosave_now()
    window.untitled.release()
    second = MainWindow()
    qtbot.addWidget(second)  # type: ignore[attr-defined]
    asked: list[str] = []

    def no(kept: untitled.Kept) -> bool:
        asked.append(kept.yml.name)
        return False

    second.ask_delete_kept = no  # type: ignore[method-assign]
    second.start_card.delete_kept_button.click()
    assert asked and untitled.kept_copies()
    assert second.start_card.kept_box.isVisibleTo(second)
    second.ask_delete_kept = lambda _k: True  # type: ignore[method-assign]
    second.start_card.delete_kept_button.click()
    assert untitled.kept_copies() == []


def test_open_and_save_start_in_a_known_folder(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """UX-FILES-06: not the working folder of the process."""
    monkeypatch.setattr(window_base, "documents_folder", lambda: tmp_path / "docs")
    starts: list[str] = []

    def chosen(*args: object, **_k: object) -> tuple[str, str]:
        starts.append(str(args[2]))
        return "", ""

    monkeypatch.setattr(QFileDialog, "getOpenFileName", chosen)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", chosen)
    window.store.apply("add", lambda d: d.add_connector("J1", "1-3"))
    window.save()
    assert starts[-1] == str(tmp_path / "docs" / S.DEFAULT_FILE_NAME)
    bench = _bench(tmp_path / "lead")
    window.recent.add(bench)
    window.save()
    assert starts[-1] == str(bench.parent / S.DEFAULT_FILE_NAME)  # the newest recent folder
    window.store.new(None)
    window.open_file()
    assert starts[-1] == str(bench.parent)


def test_the_config_window_shows_the_values_of_its_folder(tmp_path: Path) -> None:
    """UX-FILES-07: a folder chosen later shows its own values; Enter in Value sets."""
    dialog = ConfigDialog(None)
    dialog.key.setCurrentText("derating.max_mating_cycles")
    one = tmp_path / "one"
    shutil.copytree(EXAMPLES / "config", one)
    dialog.folder.edit.setText(str(one))
    first = dialog.value.text()
    assert first == "50"
    dialog.folder.edit.setText(str(tmp_path / "empty"))
    assert dialog.value.text() == ""
    dialog.folder.edit.setText(str(one))
    assert dialog.value.text() == first
    asked: list[str] = []
    dialog.confirm = lambda title, text, go: asked.append(text) or False  # type: ignore
    dialog.value.setText("60")
    QTest.keyClick(dialog.value, Qt.Key.Key_Return)
    assert asked and dialog.outcome.text() == S.NOTHING_WRITTEN


def test_a_double_click_on_a_library_entry_adds_it(window: MainWindow) -> None:
    """UX-FILES-08."""
    window.actions_["library"].trigger()
    dialog = window.dialogs["library"]
    assert isinstance(dialog, LibraryWindow)
    dialog.folder.edit.setText(str(FIXTURES / "library"))
    QApplication.processEvents()
    item = dialog.entries.currentItem()
    assert item is not None
    dialog.entries.itemActivated.emit(item, 0)
    assert "J1" in window.store.doc.connectors
    assert window.store.undo_stack.count() == 1
